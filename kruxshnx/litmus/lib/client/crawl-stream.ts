import type { RunDevice, TestReport } from '@/lib/testing/types';

export interface CrawlPage {
  url: string;
  report: TestReport;
}

export type CrawlEvent =
  | { type: 'plan'; total: number }
  | { type: 'page-start'; index: number; total: number; url: string }
  | { type: 'page-done'; index: number; total: number; url: string; report: TestReport }
  | {
      type: 'page-error';
      index: number;
      total: number;
      url: string;
      code?: string;
      message?: string;
    }
  | { type: 'done' }
  | { type: 'error'; code: string; message: string };

export class CrawlError extends Error {
  readonly code: string;
  constructor(code: string, message: string) {
    super(message);
    this.name = 'CrawlError';
    this.code = code;
  }
}

/**
 * Stream a multi-page crawl, invoking `onEvent` for each page as it completes,
 * and resolving with all successful page results.
 */
export async function runCrawlStream(
  url: string,
  opts: {
    device?: RunDevice;
    maxPages?: number;
    onEvent?: (event: CrawlEvent) => void;
    signal?: AbortSignal;
  } = {},
): Promise<CrawlPage[]> {
  const response = await fetch('/api/crawl', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, device: opts.device ?? 'desktop', maxPages: opts.maxPages }),
    signal: opts.signal,
  });

  const contentType = response.headers.get('content-type') ?? '';
  if (!contentType.includes('ndjson')) {
    let code = 'internal';
    let message = 'The crawl request failed. Please try again.';
    try {
      const json = (await response.json()) as { code?: string; error?: string };
      code = json.code ?? code;
      message = json.error ?? message;
    } catch {
      /* keep defaults */
    }
    throw new CrawlError(code, message);
  }
  if (!response.body) throw new CrawlError('internal', 'No response body received.');

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  const pages: CrawlPage[] = [];

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newline = buffer.indexOf('\n');
    while (newline >= 0) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      newline = buffer.indexOf('\n');
      if (!line) continue;
      const event = JSON.parse(line) as CrawlEvent;
      opts.onEvent?.(event);
      if (event.type === 'page-done') pages.push({ url: event.url, report: event.report });
      else if (event.type === 'error') throw new CrawlError(event.code, event.message);
    }
  }

  return pages;
}
