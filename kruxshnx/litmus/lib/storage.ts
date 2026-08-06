import { createClient, type SupabaseClient } from '@supabase/supabase-js';
import { copyFile, mkdir, readdir, rm, stat } from 'node:fs/promises';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';

import type { RunnerArtifacts } from '@/lib/testing/types';
import { structuredLog } from '@/lib/errors';

const BUCKET = process.env.LITMUS_VIDEO_BUCKET ?? 'session-videos';
const EXPIRY_DAYS = (() => {
  const n = Number(process.env.LITMUS_VIDEO_EXPIRY_DAYS);
  return Number.isFinite(n) && n > 0 ? n : 7;
})();
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL;
const SERVICE_KEY = process.env.SUPABASE_SERVICE_ROLE_KEY;

/** Stable, server-local directory for clips served via /api/video when Supabase
 *  is not configured. Distinct from the runner's throwaway temp dir. */
const LOCAL_VIDEO_DIR = path.resolve(
  process.env.LITMUS_RUN_TMP_DIR ?? path.join(os.tmpdir(), 'litmus-runs'),
  'public-videos',
);

let cachedClient: SupabaseClient | null = null;

/** True when server-side Supabase credentials are present. */
export function isSupabaseConfigured(): boolean {
  return Boolean(SUPABASE_URL && SERVICE_KEY);
}

/** Lazily build a service-role Supabase client (server-only, bypasses RLS). */
function getServiceClient(): SupabaseClient | null {
  if (!isSupabaseConfigured()) return null;
  if (!cachedClient) {
    cachedClient = createClient(SUPABASE_URL as string, SERVICE_KEY as string, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
  }
  return cachedClient;
}

/** Reference to a stored session clip. */
export interface StoredVideo {
  /** Servable URL (Supabase public URL, or a local /api/video/{id} path). */
  url: string;
  /** True for durable object storage; false for the ephemeral local fallback. */
  durable: boolean;
}

function sanitizeId(id: string): string {
  return id.replace(/[^a-z0-9-]/gi, '').slice(0, 64);
}

/**
 * Persist a session video and return a servable URL, or null if there is no
 * video / nothing to keep.
 *
 * Durable path: upload to Supabase Storage and return its public URL. Fallback:
 * copy into a server-local directory served by `/api/video/{id}` (ephemeral —
 * fine for the anonymous demo; durable storage backs saved/shared runs).
 */
export async function storeSessionVideo(
  localPath: string | null,
  id: string,
): Promise<StoredVideo | null> {
  if (!localPath) return null;
  const safeId = sanitizeId(id);
  if (!safeId) return null;

  const client = getServiceClient();
  if (client) {
    try {
      const data = await readFile(localPath);
      const objectKey = `${safeId}.webm`;
      const { error } = await client.storage.from(BUCKET).upload(objectKey, data, {
        contentType: 'video/webm',
        upsert: true,
      });
      if (error) throw error;
      const { data: pub } = client.storage.from(BUCKET).getPublicUrl(objectKey);
      structuredLog('info', 'video.stored', { durable: true, bucket: BUCKET, id: safeId });
      return { url: pub.publicUrl, durable: true };
    } catch (error) {
      structuredLog('warn', 'video.store_failed', {
        message: error instanceof Error ? error.message : String(error),
      });
      // Fall through to the local fallback so the run still has a video.
    }
  }

  try {
    await mkdir(LOCAL_VIDEO_DIR, { recursive: true });
    await copyFile(localPath, path.join(LOCAL_VIDEO_DIR, `${safeId}.webm`));
    structuredLog('info', 'video.stored', { durable: false, id: safeId });
    return { url: `/api/video/${safeId}`, durable: false };
  } catch (error) {
    structuredLog('warn', 'video.local_store_failed', {
      message: error instanceof Error ? error.message : String(error),
    });
    return null;
  }
}

/** Resolve the local path for a locally-stored clip (used by the video route). */
export function localVideoPath(id: string): string | null {
  const safeId = sanitizeId(id);
  return safeId ? path.join(LOCAL_VIDEO_DIR, `${safeId}.webm`) : null;
}

/** Best-effort removal of a run's throwaway temp directory. */
export async function discardRunArtifacts(
  artifacts: Pick<RunnerArtifacts, 'runDir'>,
): Promise<void> {
  try {
    await rm(artifacts.runDir, { recursive: true, force: true });
  } catch {
    /* best-effort cleanup */
  }
}

/**
 * Prune locally-stored clips older than the expiry window. Called opportunistically
 * by the test route; Supabase-side TTL is handled by a scheduled job (v2).
 */
export async function pruneExpiredLocalVideos(): Promise<number> {
  const cutoff = Date.now() - EXPIRY_DAYS * 24 * 60 * 60 * 1000;
  let removed = 0;
  try {
    const entries = await readdir(LOCAL_VIDEO_DIR);
    await Promise.all(
      entries.map(async (name) => {
        const full = path.join(LOCAL_VIDEO_DIR, name);
        try {
          const info = await stat(full);
          if (info.mtimeMs < cutoff) {
            await rm(full, { force: true });
            removed += 1;
          }
        } catch {
          /* ignore individual file errors */
        }
      }),
    );
  } catch {
    /* directory may not exist yet */
  }
  return removed;
}
