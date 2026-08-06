import { chromium, devices, type Browser, type CDPSession, type Page } from 'playwright';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { randomUUID } from 'node:crypto';

import type {
  ConsoleMessageInfo,
  LayoutShiftEvent,
  NetworkRequestInfo,
  PageErrorInfo,
  PerformanceMetrics,
  RunnerArtifacts,
  RunOptions,
  SeoData,
  TimelineStep,
} from './types';
import { collectPageData, installPerfObservers, readPerf } from './collectors';
import { RunError, blockedError, classifyNavigationError } from './run-error';
import { assertPublicUrl } from './ssrf';
import { normalizeUrl } from '@/lib/utils';

const DEFAULT_VIEWPORT = { width: 1366, height: 768 } as const;
// Pixel 5 descriptor: 393×851, mobile UA, touch, 2.75 DPR.
const MOBILE_DEVICE = devices['Pixel 5'];
const MOBILE_VIEWPORT = MOBILE_DEVICE?.viewport ?? { width: 393, height: 851 };
const MOBILE_CPU_THROTTLE = 4;
const SETTLE_MS = 1200;
const LOAD_STATE_TIMEOUT_MS = 15000;
const NETWORK_IDLE_TIMEOUT_MS = 5000;
const MAX_NETWORK_ENTRIES = 1000;
const MAX_PREVIEW_FRAMES = 90;
const SCROLL_STEPS = 12;
const SCROLL_STEP_DELAY_MS = 200;
const SCROLL_SETTLE_MS = 450;

/**
 * Walk the page top→bottom (then back to top) so the session video shows the
 * whole page, lazy-loaded content/images render before the engines inspect the
 * DOM, and scroll-triggered shifts/animations are captured.
 */
async function autoScroll(page: Page): Promise<void> {
  await page
    .evaluate(
      async ({ steps, delay }: { steps: number; delay: number }) => {
        const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
        const docHeight = () =>
          Math.max(document.body?.scrollHeight ?? 0, document.documentElement.scrollHeight);
        const vh = window.innerHeight || 768;
        let y = 0;
        for (let i = 0; i < steps; i += 1) {
          const max = docHeight() - vh;
          if (max <= 0 || y >= max) break;
          y = Math.min(y + Math.round(vh * 0.85), max);
          window.scrollTo(0, y);
          await sleep(delay);
        }
        await sleep(delay * 2);
        window.scrollTo(0, 0);
        await sleep(delay);
      },
      { steps: SCROLL_STEPS, delay: SCROLL_STEP_DELAY_MS },
    )
    .catch(() => {
      /* scrolling is best-effort */
    });
}

function envInt(name: string, fallback: number): number {
  const value = Number(process.env[name]);
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

const DEFAULT_NAV_TIMEOUT_MS = envInt('LITMUS_NAV_TIMEOUT_MS', 30000);
const DEFAULT_TMP_DIR = process.env.LITMUS_RUN_TMP_DIR
  ? path.resolve(process.env.LITMUS_RUN_TMP_DIR)
  : path.join(os.tmpdir(), 'litmus-runs');

function mapConsoleType(type: string): ConsoleMessageInfo['type'] {
  switch (type) {
    case 'log':
    case 'info':
    case 'warning':
    case 'error':
    case 'debug':
      return type;
    default:
      return 'other';
  }
}

function lowerHeaders(headers: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(headers)) out[key.toLowerCase()] = value;
  return out;
}

const round = (n: number): number => Math.round(n);

/**
 * Drive one real headless-Chromium session against a user-submitted URL: record
 * the session to video, capture timestamped performance data, and collect the
 * rendered DOM for the accessibility + SEO engines. Returns raw artifacts; the
 * engines + scoring + storage layer on top.
 *
 * Failures are reported honestly via {@link RunError} — we never try to defeat
 * bot-detection or bypass blocks.
 *
 * @param rawUrl  The user-submitted URL (will be normalised).
 * @param options Navigation timeout, video recording, and tmp-dir overrides.
 */
export async function runSession(
  rawUrl: string,
  options: RunOptions = {},
): Promise<RunnerArtifacts> {
  const normalized = normalizeUrl(rawUrl);
  if (!normalized) {
    throw new RunError(
      'invalid-url',
      "That doesn't look like a valid website URL. Try something like example.com.",
    );
  }
  // SSRF guard: refuse private/internal/metadata addresses before we touch the URL.
  await assertPublicUrl(normalized);

  const device = options.device ?? 'desktop';
  const isMobile = device === 'mobile';
  const viewport = isMobile ? MOBILE_VIEWPORT : { ...DEFAULT_VIEWPORT };
  const navTimeoutMs = options.navTimeoutMs ?? DEFAULT_NAV_TIMEOUT_MS;
  const recordVideo = options.recordVideo ?? true;
  const tmpRoot = options.tmpDir ? path.resolve(options.tmpDir) : DEFAULT_TMP_DIR;
  const runDir = path.join(tmpRoot, randomUUID());
  const videoDir = path.join(runDir, 'video');
  await mkdir(videoDir, { recursive: true });

  const startedAt = Date.now();
  const consoleMessages: ConsoleMessageInfo[] = [];
  const pageErrors: PageErrorInfo[] = [];
  const network: NetworkRequestInfo[] = [];
  const progress = (status: 'queued' | 'running' | 'done' | 'failed', detail: string): void =>
    options.onProgress?.({ type: 'progress', engine: 'runner', status, detail });

  let browser: Browser | null = null;

  try {
    progress('running', `Launching ${isMobile ? 'mobile' : 'desktop'} browser`);
    try {
      browser = await chromium.launch({
        headless: true,
        args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
      });
    } catch (error) {
      const raw = error instanceof Error ? error.message : String(error);
      throw new RunError(
        'browser-launch-failed',
        'The audit browser failed to start on the server. This is usually transient — please try again in a moment.',
        raw,
      );
    }

    // Video recording begins at context creation — anchor the timeline here.
    const recordingStartedAt = Date.now();
    const context = await browser.newContext({
      viewport,
      ...(isMobile
        ? {
            userAgent: MOBILE_DEVICE?.userAgent,
            deviceScaleFactor: MOBILE_DEVICE?.deviceScaleFactor,
            isMobile: MOBILE_DEVICE?.isMobile,
            hasTouch: MOBILE_DEVICE?.hasTouch,
          }
        : {}),
      ...(recordVideo ? { recordVideo: { dir: videoDir, size: viewport } } : {}),
    });
    // Some bundlers (esbuild/tsx via keepNames) rewrite functions to call a
    // `__name(fn, "...")` helper. When Playwright serialises a function into the
    // page, that helper is undefined there. Inject a no-op polyfill as a raw
    // string (never transpiled) before any function-based init script runs.
    await context.addInitScript({
      content: 'globalThis.__name = globalThis.__name || function (fn) { return fn; };',
    });
    await context.addInitScript(installPerfObservers);

    const page = await context.newPage();
    page.setDefaultNavigationTimeout(navTimeoutMs);

    page.on('console', (msg) => {
      consoleMessages.push({
        type: mapConsoleType(msg.type()),
        text: msg.text().slice(0, 500),
        timestampMs: Math.max(0, Date.now() - recordingStartedAt),
      });
    });
    page.on('pageerror', (error) => {
      pageErrors.push({
        message: error.message.slice(0, 500),
        timestampMs: Math.max(0, Date.now() - recordingStartedAt),
      });
    });
    page.on('requestfinished', (request) => {
      if (network.length >= MAX_NETWORK_ENTRIES) return;
      void (async () => {
        try {
          const response = await request.response();
          const sizes = await request.sizes().catch(() => null);
          const bytes = sizes
            ? Math.max(0, (sizes.responseBodySize || 0) + (sizes.responseHeadersSize || 0))
            : 0;
          network.push({
            url: request.url(),
            resourceType: request.resourceType(),
            status: response ? response.status() : 0,
            bytes,
            renderBlocking: false,
          });
        } catch {
          /* request torn down — ignore */
        }
      })();
    });

    // Mobile realism + live preview, both via a Chromium CDP session.
    let cdp: CDPSession | null = null;
    if (isMobile || options.onFrame) {
      cdp = await context.newCDPSession(page).catch(() => null);
    }
    if (cdp && isMobile) {
      // Slow the CPU so mobile Core Web Vitals reflect a mid-range phone.
      await cdp
        .send('Emulation.setCPUThrottlingRate', { rate: MOBILE_CPU_THROTTLE })
        .catch(() => {});
    }
    if (cdp && options.onFrame) {
      let frameCount = 0;
      const session = cdp;
      session.on('Page.screencastFrame', (params) => {
        if (frameCount < MAX_PREVIEW_FRAMES) {
          options.onFrame?.({
            data: params.data,
            timestampMs: Math.max(0, Date.now() - recordingStartedAt),
          });
          frameCount += 1;
          void session
            .send('Page.screencastFrameAck', { sessionId: params.sessionId })
            .catch(() => {});
          if (frameCount === MAX_PREVIEW_FRAMES) {
            void session.send('Page.stopScreencast').catch(() => {});
          }
        }
      });
      await session
        .send('Page.startScreencast', {
          format: 'jpeg',
          quality: 50,
          maxWidth: 720,
          maxHeight: 720,
          everyNthFrame: 1,
        })
        .catch(() => {});
    }

    // Navigate. domcontentloaded resolves on virtually any reachable page; we
    // then *try* for the load event but don't fail the run if it never fires
    // (some pages hold connections open indefinitely).
    progress('running', 'Loading page');
    let response;
    try {
      response = await page.goto(normalized, {
        waitUntil: 'domcontentloaded',
        timeout: navTimeoutMs,
      });
    } catch (error) {
      throw classifyNavigationError(error, normalized);
    }
    if (!response) {
      throw new RunError('navigation-failed', "The browser couldn't load this URL.");
    }

    const statusCode = response.status();
    if (statusCode === 401 || statusCode === 403 || statusCode === 429) {
      throw blockedError(statusCode, normalized);
    }

    const responseHeaders = lowerHeaders(response.headers());
    const finalUrl = page.url();
    const isHttps = finalUrl.startsWith('https:');

    await page
      .waitForLoadState('load', { timeout: Math.min(navTimeoutMs, LOAD_STATE_TIMEOUT_MS) })
      .catch(() => {
        /* load never fired — proceed with what we have */
      });
    await page.waitForLoadState('networkidle', { timeout: NETWORK_IDLE_TIMEOUT_MS }).catch(() => {
      /* still active — proceed */
    });
    await page.waitForTimeout(SETTLE_MS);

    // Read load-time Core Web Vitals BEFORE scrolling (so CLS/LCP reflect the
    // initial load, not scroll-triggered movement).
    const perf = await page.evaluate(readPerf);

    // Walk the whole page: records it in the video + loads lazy content for the
    // accessibility/SEO engines to inspect.
    progress('running', 'Scrolling through the page');
    await autoScroll(page);
    await page.waitForTimeout(SCROLL_SETTLE_MS);

    // Collect the (now fully-loaded) DOM.
    progress('running', 'Capturing metrics & DOM');
    const dom = await page.evaluate(collectPageData);
    const hasServiceWorker = await page
      .evaluate(async () => {
        try {
          const regs = await navigator.serviceWorker?.getRegistrations?.();
          return Array.isArray(regs) && regs.length > 0;
        } catch {
          return false;
        }
      })
      .catch(() => false);
    const html = await page.content();

    const screenshotPath = path.join(runDir, 'loaded.png');
    await page.screenshot({ path: screenshotPath }).catch(() => {
      /* screenshot is best-effort */
    });

    // Let any in-flight request handlers drain before reading the network list.
    await page.waitForTimeout(150);

    const renderBlockingSet = new Set(dom.renderBlockingResources);
    const networkList: NetworkRequestInfo[] = network.slice(0, MAX_NETWORK_ENTRIES).map((n) => ({
      ...n,
      renderBlocking: renderBlockingSet.has(n.url),
    }));
    const totalBytes = networkList.reduce((sum, n) => sum + n.bytes, 0);

    const performance: PerformanceMetrics = {
      ttfb: round(perf.ttfb),
      fcp: round(perf.fcp),
      lcp: round(perf.lcp),
      cls: Math.round(perf.cls * 1000) / 1000,
      tbt: round(perf.tbt),
      domContentLoaded: round(perf.domContentLoaded),
      load: round(perf.load),
      totalBytes,
      requestCount: networkList.length,
      renderBlockingCount: dom.renderBlockingResources.length,
      renderBlockingResources: dom.renderBlockingResources.slice(0, 20),
    };

    // Convert page-relative shift times to video-relative time for deep-linking.
    const recordOffset = perf.timeOrigin - recordingStartedAt;
    const layoutShifts: LayoutShiftEvent[] = perf.layoutShifts.map((shift) => ({
      timestampMs: Math.max(0, round(recordOffset + shift.startTime)),
      value: Math.round(shift.value * 1000) / 1000,
    }));

    const timeline: TimelineStep[] = [
      {
        id: 'loaded',
        label: 'Page loaded',
        timestampMs: Math.max(0, Date.now() - recordingStartedAt),
        screenshotPath,
      },
    ];

    const seo: SeoData = { ...dom.seo, isHttps, responseHeaders, hasServiceWorker };

    // Stop the live preview stream before tearing down.
    if (cdp) {
      await cdp.send('Page.stopScreencast').catch(() => {});
      await cdp.detach().catch(() => {});
    }

    // Finalise the video: close the context, then resolve its path.
    progress('running', 'Finalising session video');
    const video = page.video();
    await context.close();
    let videoPath: string | null = null;
    if (recordVideo && video) {
      videoPath = await video.path().catch(() => null);
    }
    progress('done', 'Session complete');

    return {
      requestedUrl: normalized,
      runDir,
      device,
      finalUrl,
      statusCode,
      isHttps,
      durationMs: Date.now() - startedAt,
      startedAt,
      recordingStartedAt,
      viewport,
      html,
      performance,
      network: networkList,
      console: consoleMessages,
      pageErrors,
      layoutShifts,
      accessibility: dom.accessibility,
      seo,
      timeline,
      videoPath,
    };
  } finally {
    if (browser) await browser.close().catch(() => undefined);
  }
}
