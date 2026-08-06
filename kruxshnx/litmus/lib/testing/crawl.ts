import { rm } from 'node:fs/promises';

import type { LinkInfo, RunDevice, TestReport } from './types';
import { runTest } from './index';
import { isRunError } from './run-error';
import { structuredLog } from '@/lib/errors';

// The crawl API route caps at maxDuration=300s; stay comfortably under it so a
// final NDJSON event always gets a chance to send before the platform would
// kill the request. PER_PAGE_MARGIN_MS is a worst-case single-page budget (nav
// timeout + settle + scroll + network-idle waits).
const CRAWL_BUDGET_MS = 260_000;
const PER_PAGE_MARGIN_MS = 40_000;

const FILE_EXT =
  /\.(pdf|jpe?g|png|gif|webp|svg|zip|mp4|webm|mp3|wav|docx?|xlsx?|pptx?|csv|txt|xml|json|rss)$/i;

/**
 * Pick up to `limit` distinct same-origin page URLs to crawl, drawn from the
 * entry page's links (in DOM order, so navigation links come first). Skips the
 * entry path, file downloads, and duplicate paths (ignoring hash/trailing slash).
 */
export function pickInternalPages(links: LinkInfo[], entryUrl: string, limit: number): string[] {
  let entryPath = '/';
  try {
    entryPath = new URL(entryUrl).pathname.replace(/\/+$/, '') || '/';
  } catch {
    /* keep default */
  }

  const seen = new Set<string>([entryPath]);
  const out: string[] = [];

  for (const link of links) {
    if (out.length >= limit) break;
    if (!link.internal) continue;
    let url: URL;
    try {
      url = new URL(link.resolved);
    } catch {
      continue;
    }
    if (url.protocol !== 'http:' && url.protocol !== 'https:') continue;
    if (FILE_EXT.test(url.pathname)) continue;
    const path = url.pathname.replace(/\/+$/, '') || '/';
    if (seen.has(path)) continue;
    seen.add(path);
    out.push(`${url.origin}${url.pathname}${url.search}`);
  }

  return out;
}

export interface CrawlPageResult {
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
    };

async function cleanup(runDir: string): Promise<void> {
  await rm(runDir, { recursive: true, force: true }).catch(() => undefined);
}

/**
 * Audit the entry page, discover its internal links, and audit up to `maxPages`
 * total — surfacing each page's scores. Crawl pages skip video recording for
 * speed and storage cost. The entry page failing throws (honest); a sub-page
 * failing is skipped.
 */
export async function runCrawl(
  entryUrl: string,
  options: { device?: RunDevice; maxPages?: number; onEvent?: (event: CrawlEvent) => void } = {},
): Promise<CrawlPageResult[]> {
  const onEvent = options.onEvent ?? (() => undefined);
  const maxPages = Math.max(1, Math.min(options.maxPages ?? 5, 8));
  const device = options.device ?? 'desktop';
  const crawlStart = Date.now();

  onEvent({ type: 'page-start', index: 0, total: maxPages, url: entryUrl });
  const first = await runTest(entryUrl, { device, recordVideo: false });
  await cleanup(first.artifacts.runDir);

  const results: CrawlPageResult[] = [{ url: first.report.url, report: first.report }];
  const pages = pickInternalPages(
    first.artifacts.seo.links,
    first.artifacts.finalUrl,
    maxPages - 1,
  );
  const total = 1 + pages.length;

  onEvent({ type: 'plan', total });
  onEvent({ type: 'page-done', index: 0, total, url: first.report.url, report: first.report });

  for (let i = 0; i < pages.length; i += 1) {
    const url = pages[i];
    if (!url) continue;
    if (Date.now() - crawlStart > CRAWL_BUDGET_MS - PER_PAGE_MARGIN_MS) {
      structuredLog('warn', 'crawl.budget_exceeded', {
        crawled: results.length,
        remaining: pages.length - i,
      });
      break;
    }
    onEvent({ type: 'page-start', index: i + 1, total, url });
    try {
      const result = await runTest(url, { device, recordVideo: false });
      await cleanup(result.artifacts.runDir);
      results.push({ url: result.report.url, report: result.report });
      onEvent({
        type: 'page-done',
        index: i + 1,
        total,
        url: result.report.url,
        report: result.report,
      });
    } catch (error) {
      const code = isRunError(error) ? error.code : 'internal';
      const message = isRunError(error) ? error.message : 'This page could not be tested.';
      structuredLog('warn', 'crawl.page_failed', {
        url,
        code,
        detail: isRunError(error) ? error.internalDetail : String(error),
      });
      onEvent({ type: 'page-error', index: i + 1, total, url, code, message });
    }
  }

  return results;
}
