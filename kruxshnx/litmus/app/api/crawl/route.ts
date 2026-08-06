import { NextResponse } from 'next/server';

import { runCrawl, type CrawlEvent } from '@/lib/testing/crawl';
import { isRunError } from '@/lib/testing/run-error';
import type { RunDevice } from '@/lib/testing/types';
import { apiError, logError } from '@/lib/errors';
import { clientKeyFromRequest, rateLimit } from '@/lib/rate-limit';
import { normalizeUrl } from '@/lib/utils';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export const maxDuration = 300;

const CRAWL_RATE_LIMIT = Number(process.env.LITMUS_CRAWL_RATE_LIMIT) || 3;
const CRAWL_WINDOW_MS = Number(process.env.LITMUS_CRAWL_RATE_WINDOW_MS) || 120_000;
const MAX_PAGES = 5;

/**
 * Crawl a site: audit the entry URL + a sample of its internal pages, streaming
 * each page's result as NDJSON. Works anonymously, rate-limited (crawls are heavy).
 */
export async function POST(request: Request): Promise<NextResponse | Response> {
  const limit = rateLimit(`crawl:${clientKeyFromRequest(request)}`, {
    limit: CRAWL_RATE_LIMIT,
    windowMs: CRAWL_WINDOW_MS,
  });
  if (!limit.allowed) {
    return apiError(429, 'rate-limited', 'Too many crawls. Please wait a moment and try again.', {
      'Retry-After': String(limit.retryAfterSec),
    });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return apiError(400, 'invalid-body', 'Request body must be valid JSON.');
  }

  const record = typeof body === 'object' && body !== null ? (body as Record<string, unknown>) : {};
  const url = record.url;
  if (typeof url !== 'string' || !normalizeUrl(url)) {
    return apiError(400, 'invalid-url', "That doesn't look like a valid website URL.");
  }
  const device: RunDevice = record.device === 'mobile' ? 'mobile' : 'desktop';
  const maxPages = Math.max(2, Math.min(Number(record.maxPages) || MAX_PAGES, MAX_PAGES));

  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const send = (obj: unknown) => controller.enqueue(encoder.encode(`${JSON.stringify(obj)}\n`));
      try {
        await runCrawl(url, { device, maxPages, onEvent: (event: CrawlEvent) => send(event) });
        send({ type: 'done' });
      } catch (error) {
        if (isRunError(error)) {
          send({ type: 'error', code: error.code, message: error.message });
        } else {
          logError('api.crawl.failed', error);
          send({
            type: 'error',
            code: 'internal',
            message: 'Something went wrong crawling this site. Please try again.',
          });
        }
      } finally {
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      'Content-Type': 'application/x-ndjson; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Accel-Buffering': 'no',
    },
  });
}
