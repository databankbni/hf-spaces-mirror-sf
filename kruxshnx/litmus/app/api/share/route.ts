import { NextResponse } from 'next/server';

import { createClient } from '@/lib/supabase/server';
import type { TestReport } from '@/lib/testing/types';
import { apiError, logError } from '@/lib/errors';
import { clientKeyFromRequest, rateLimit } from '@/lib/rate-limit';
import { genShortId } from '@/lib/utils';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const SHARE_RATE_LIMIT = 20;
const SHARE_WINDOW_MS = 60_000;

/**
 * Snapshot a report into a public, read-only share. Works anonymously (RLS allows
 * inserts with a null user_id); signed-in users own their shares.
 */
export async function POST(request: Request): Promise<NextResponse> {
  const limit = rateLimit(`share:${clientKeyFromRequest(request)}`, {
    limit: SHARE_RATE_LIMIT,
    windowMs: SHARE_WINDOW_MS,
  });
  if (!limit.allowed) {
    return apiError(429, 'rate-limited', 'Too many shares. Please wait a moment.', {
      'Retry-After': String(limit.retryAfterSec),
    });
  }

  const supabase = createClient();
  if (!supabase) {
    return apiError(503, 'supabase-unavailable', 'Sharing is unavailable right now.');
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return apiError(400, 'invalid-body', 'Request body must be valid JSON.');
  }

  const report = (body as { report?: TestReport }).report;
  if (!report || !Array.isArray(report.scores) || typeof report.url !== 'string') {
    return apiError(400, 'invalid-report', 'Missing or malformed report.');
  }

  const {
    data: { user },
  } = await supabase.auth.getUser();

  const id = genShortId(8);
  const { error } = await supabase.from('shared_reports').insert({
    id,
    user_id: user?.id ?? null,
    report,
    url: report.url,
    video_url: report.videoUrl ?? null,
  });

  if (error) {
    logError('api.share.insert', error);
    return apiError(500, 'internal', 'Could not create the share link.');
  }

  return NextResponse.json({ id, path: `/r/${id}` });
}

/** Fetch a shared report by id (public). */
export async function GET(request: Request): Promise<NextResponse> {
  const id = new URL(request.url).searchParams.get('id');
  if (!id) return apiError(400, 'missing-id', 'Missing share id.');

  const supabase = createClient();
  if (!supabase) return apiError(503, 'supabase-unavailable', 'Sharing is unavailable.');

  const { data, error } = await supabase
    .from('shared_reports')
    .select('id, report, url, video_url, view_count, created_at')
    .eq('id', id)
    .maybeSingle();

  if (error) {
    logError('api.share.get', error);
    return apiError(500, 'internal', 'Could not load that report.');
  }
  if (!data) return apiError(404, 'not-found', 'Shared report not found.');

  return NextResponse.json({
    report: data.report as TestReport,
    url: data.url,
    videoUrl: data.video_url,
    viewCount: data.view_count,
  });
}
