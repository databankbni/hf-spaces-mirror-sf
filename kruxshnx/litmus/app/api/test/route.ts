import { NextResponse } from 'next/server';

import { isRunError, runTest } from '@/lib/testing/index';
import type { PreviewFrame, ProgressEvent, RunDevice, TestReport } from '@/lib/testing/types';
import { apiError, logError, toApiError } from '@/lib/errors';
import { clientKeyFromRequest, rateLimit } from '@/lib/rate-limit';
import { discardRunArtifacts, pruneExpiredLocalVideos, storeSessionVideo } from '@/lib/storage';
import { genShortId, normalizeUrl } from '@/lib/utils';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export const maxDuration = 120;

const RATE_LIMIT = Number(process.env.LITMUS_TEST_RATE_LIMIT) || 5;
const RATE_WINDOW_MS = Number(process.env.LITMUS_TEST_RATE_WINDOW_MS) || 60_000;
const FAILURE_ONLY_VIDEO = process.env.LITMUS_VIDEO_FAILURE_ONLY === 'true';

interface SessionPayload {
  durableVideo: boolean | null;
  hasDynamicFailure: boolean;
  viewport: { width: number; height: number };
  consoleErrors: { text: string; timestampMs: number }[];
  layoutShifts: { timestampMs: number; value: number }[];
}

export interface TestApiResponse {
  id: string;
  report: TestReport;
  session: SessionPayload;
}

/** Run the test, store the clip, and assemble the API payload. */
async function runAndStore(
  url: string,
  id: string,
  device: RunDevice,
  callbacks: {
    onProgress?: (event: ProgressEvent) => void;
    onFrame?: (frame: PreviewFrame) => void;
  } = {},
): Promise<TestApiResponse> {
  const { report, artifacts, hasDynamicFailure } = await runTest(url, { device, ...callbacks });

  const keepVideo = !FAILURE_ONLY_VIDEO || hasDynamicFailure;
  const stored = keepVideo ? await storeSessionVideo(artifacts.videoPath, id) : null;
  if (stored) report.videoUrl = stored.url;

  const session: SessionPayload = {
    durableVideo: stored ? stored.durable : null,
    hasDynamicFailure,
    viewport: artifacts.viewport,
    consoleErrors: artifacts.console
      .filter((c) => c.type === 'error')
      .slice(0, 20)
      .map((c) => ({ text: c.text, timestampMs: c.timestampMs })),
    layoutShifts: artifacts.layoutShifts.slice(0, 20),
  };

  await discardRunArtifacts(artifacts);
  void pruneExpiredLocalVideos();

  return { id, report, session };
}

/**
 * Run a full, real test on a user-submitted URL. Works anonymously, rate-limited
 * per client. With `?stream=1` it streams NDJSON progress events followed by a
 * final `{type:'report', …}` line; otherwise it returns the JSON payload.
 */
export async function POST(request: Request): Promise<NextResponse | Response> {
  const limit = rateLimit(clientKeyFromRequest(request), {
    limit: RATE_LIMIT,
    windowMs: RATE_WINDOW_MS,
  });
  if (!limit.allowed) {
    return apiError(
      429,
      'rate-limited',
      'Too many test runs. Please wait a moment and try again.',
      {
        'Retry-After': String(limit.retryAfterSec),
      },
    );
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
    return apiError(
      400,
      'invalid-url',
      "That doesn't look like a valid website URL. Try something like example.com.",
    );
  }
  const device: RunDevice = record.device === 'mobile' ? 'mobile' : 'desktop';

  const id = genShortId(10);
  const wantsStream = new URL(request.url).searchParams.get('stream') === '1';

  if (wantsStream) {
    const encoder = new TextEncoder();
    const stream = new ReadableStream<Uint8Array>({
      async start(controller) {
        const send = (obj: unknown) =>
          controller.enqueue(encoder.encode(`${JSON.stringify(obj)}\n`));
        try {
          const payload = await runAndStore(url, id, device, {
            onProgress: (event) => send(event),
            onFrame: (frame) => send({ type: 'frame', ...frame }),
          });
          send({ type: 'report', ...payload });
        } catch (error) {
          if (isRunError(error)) {
            send({ type: 'error', code: error.code, message: error.message });
          } else {
            logError('api.test.stream_failed', error);
            send({
              type: 'error',
              code: 'internal',
              message: 'Something went wrong running this test. Please try again.',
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

  try {
    const payload = await runAndStore(url, id, device);
    return NextResponse.json(payload, {
      headers: {
        'X-RateLimit-Limit': String(limit.limit),
        'X-RateLimit-Remaining': String(limit.remaining),
      },
    });
  } catch (error) {
    return toApiError('api.test.run_failed', error);
  }
}
