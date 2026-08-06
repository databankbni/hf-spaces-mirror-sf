import { readFile, stat } from 'node:fs/promises';

import { localVideoPath } from '@/lib/storage';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/**
 * Stream a locally-stored session clip (the fallback used when Supabase Storage
 * is not configured). Honours HTTP Range requests so the player can seek to a
 * failure's timestamp — essential for the deep-link feature. Durable clips are
 * served directly from Supabase's CDN and never hit this route.
 */
export async function GET(
  request: Request,
  { params }: { params: { id: string } },
): Promise<Response> {
  const filePath = localVideoPath(params.id);
  if (!filePath) return new Response('Not found', { status: 404 });

  let size: number;
  try {
    const info = await stat(filePath);
    if (!info.isFile()) return new Response('Not found', { status: 404 });
    size = info.size;
  } catch {
    return new Response('Not found', { status: 404 });
  }

  const buffer = await readFile(filePath);
  const range = request.headers.get('range');

  const baseHeaders: Record<string, string> = {
    'Content-Type': 'video/webm',
    'Accept-Ranges': 'bytes',
    'Cache-Control': 'private, max-age=3600',
  };

  if (range) {
    const match = /bytes=(\d*)-(\d*)/.exec(range);
    const start = match && match[1] ? parseInt(match[1], 10) : 0;
    const end = match && match[2] ? parseInt(match[2], 10) : size - 1;
    if (Number.isNaN(start) || start >= size || start < 0) {
      return new Response('Range Not Satisfiable', {
        status: 416,
        headers: { 'Content-Range': `bytes */${size}` },
      });
    }
    const safeEnd = Math.min(end, size - 1);
    const slice = buffer.subarray(start, safeEnd + 1);
    return new Response(slice, {
      status: 206,
      headers: {
        ...baseHeaders,
        'Content-Range': `bytes ${start}-${safeEnd}/${size}`,
        'Content-Length': String(slice.byteLength),
      },
    });
  }

  return new Response(buffer, {
    status: 200,
    headers: { ...baseHeaders, 'Content-Length': String(size) },
  });
}
