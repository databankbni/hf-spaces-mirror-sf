import type { ProgressEvent, RunDevice, TestReport } from '@/lib/testing/types';

/** Session payload that accompanies the report (mirrors the API route). */
export interface RunSession {
  durableVideo: boolean | null;
  hasDynamicFailure: boolean;
  viewport: { width: number; height: number };
  consoleErrors: { text: string; timestampMs: number }[];
  layoutShifts: { timestampMs: number; value: number }[];
}

export interface RunResult {
  id: string;
  report: TestReport;
  session: RunSession;
}

/** A live preview frame ready for an <img> src. */
export interface PreviewFrameClient {
  dataUrl: string;
  timestampMs: number;
}

type StreamLine =
  | ProgressEvent
  | { type: 'frame'; data: string; timestampMs: number }
  | ({ type: 'report' } & RunResult)
  | { type: 'error'; code: string; message: string };

/** A categorised, user-safe error from a streaming run. */
export class TestRunError extends Error {
  readonly code: string;
  constructor(code: string, message: string) {
    super(message);
    this.name = 'TestRunError';
    this.code = code;
  }
}

/**
 * POST a URL to the streaming test endpoint and consume the NDJSON progress
 * events, resolving with the final result. Calls `onProgress` for each progress
 * line; throws {@link TestRunError} on an error line or non-stream error response.
 */
export async function runTestStream(
  url: string,
  opts: {
    device?: RunDevice;
    onProgress?: (event: ProgressEvent) => void;
    onFrame?: (frame: PreviewFrameClient) => void;
    signal?: AbortSignal;
  } = {},
): Promise<RunResult> {
  const response = await fetch('/api/test?stream=1', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, device: opts.device ?? 'desktop' }),
    signal: opts.signal,
  });

  const contentType = response.headers.get('content-type') ?? '';
  if (!contentType.includes('ndjson')) {
    // Rate-limit / validation errors come back as a JSON body.
    let code = 'internal';
    let message = 'The request failed. Please try again.';
    try {
      const json = (await response.json()) as { code?: string; error?: string };
      code = json.code ?? code;
      message = json.error ?? message;
    } catch {
      /* keep defaults */
    }
    throw new TestRunError(code, message);
  }

  if (!response.body) throw new TestRunError('internal', 'No response body received.');

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let result: RunResult | null = null;

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newlineIndex = buffer.indexOf('\n');
    while (newlineIndex >= 0) {
      const line = buffer.slice(0, newlineIndex).trim();
      buffer = buffer.slice(newlineIndex + 1);
      newlineIndex = buffer.indexOf('\n');
      if (!line) continue;
      const event = JSON.parse(line) as StreamLine;
      if (event.type === 'progress') {
        opts.onProgress?.(event);
      } else if (event.type === 'frame') {
        opts.onFrame?.({
          dataUrl: `data:image/jpeg;base64,${event.data}`,
          timestampMs: event.timestampMs,
        });
      } else if (event.type === 'report') {
        result = { id: event.id, report: event.report, session: event.session };
      } else if (event.type === 'error') {
        throw new TestRunError(event.code, event.message);
      }
    }
  }

  if (!result) throw new TestRunError('internal', 'The test ended without a result.');
  return result;
}
