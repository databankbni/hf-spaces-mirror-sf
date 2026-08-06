import type {
  CheckResult,
  CheckStatus,
  EngineResult,
  LinkInfo,
  SeoData,
  WeightedCheck,
} from './types';
import { buildEngineResult, severityForStatus } from './score';
import { isProbablyPrivateHost } from './ssrf';
import { truncate } from '@/lib/utils';

/** Result of a capped, best-effort broken-link probe. */
export interface BrokenLinkResult {
  /** How many links were actually probed. */
  checked: number;
  /** Links that responded with a 4xx/5xx status (network errors are NOT counted). */
  broken: { url: string; status: number }[];
  /** True when no links were probed (e.g. none on the page). */
  skipped: boolean;
}

/** Extra signals the SEO engine folds in beyond the static DOM data. */
export interface SeoExtras {
  brokenLinks: BrokenLinkResult;
  /** Count of uncaught page errors (JS crashes) observed during the run. */
  jsErrorCount: number;
  /** Count of console.error messages observed during the run. */
  consoleErrorCount: number;
}

const SECURITY_HEADERS = [
  'strict-transport-security',
  'content-security-policy',
  'x-content-type-options',
  'x-frame-options',
  'referrer-policy',
] as const;

/**
 * Probe a capped sample of links (internal first) for 4xx/5xx responses. Uses
 * HEAD, falling back to GET when a server rejects HEAD. Network errors/timeouts
 * are treated as "unverified" — NOT reported as broken — to avoid false alarms
 * from servers that block automated HEAD requests.
 */
export async function checkBrokenLinks(
  links: LinkInfo[],
  options: { limit?: number; timeoutMs?: number } = {},
): Promise<BrokenLinkResult> {
  const limit = options.limit ?? 12;
  const timeoutMs = options.timeoutMs ?? 6000;

  const seen = new Set<string>();
  const targets: string[] = [];
  // Prioritise internal links — the site's own broken links matter most.
  const ordered = [...links].sort((a, b) => Number(b.internal) - Number(a.internal));
  for (const link of ordered) {
    if (targets.length >= limit) break;
    if (seen.has(link.resolved)) continue;
    seen.add(link.resolved);
    let host = '';
    try {
      host = new URL(link.resolved).hostname;
    } catch {
      continue;
    }
    // SSRF: never probe links that point at private/internal addresses.
    if (isProbablyPrivateHost(host)) continue;
    targets.push(link.resolved);
  }

  const broken: { url: string; status: number }[] = [];
  await Promise.all(
    targets.map(async (url) => {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        let response = await fetch(url, {
          method: 'HEAD',
          redirect: 'follow',
          signal: controller.signal,
        });
        if (response.status === 405 || response.status === 501) {
          response = await fetch(url, {
            method: 'GET',
            redirect: 'follow',
            signal: controller.signal,
          });
        }
        if (response.status >= 400) broken.push({ url, status: response.status });
      } catch {
        /* network error / timeout — unverifiable, not counted as broken */
      } finally {
        clearTimeout(timer);
      }
    }),
  );

  return { checked: targets.length, broken, skipped: targets.length === 0 };
}

/**
 * Evaluate SEO + best-practice signals into explained checks + a transparent
 * score. The JS-error check is dynamic — the orchestrator may tag it with the
 * video moment a crash occurred.
 */
export function evaluateSeo(seo: SeoData, extras: SeoExtras): EngineResult {
  const weighted: WeightedCheck[] = [];
  const add = (weight: number, check: CheckResult): void => {
    weighted.push({ check, weight });
  };

  // ── Title tag ────────────────────────────────────────────────────────────
  {
    const title = (seo.title ?? '').trim();
    let status: CheckStatus;
    if (!title) status = 'fail';
    else if (title.length < 10 || title.length > 65) status = 'warn';
    else status = 'pass';
    add(2, {
      id: 'seo/title',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Title tag is present and well-sized',
      explanation:
        'The <title> is the clickable headline in search results and the most important on-page SEO signal. Aim for a descriptive 10–65 characters.',
      measuredValue: title ? `${title.length} chars` : 'missing',
      threshold: '10–65 chars',
      evidence: title ? truncate(title, 70) : undefined,
      reference: 'https://developers.google.com/search/docs/appearance/title-link',
    });
  }

  // ── Robots noindex ───────────────────────────────────────────────────────
  {
    const robots = seo.robotsMeta ?? '';
    const hasNoindex = /noindex/i.test(robots);
    const status: CheckStatus = hasNoindex ? 'fail' : 'pass';
    add(3, {
      id: 'seo/robots-noindex',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Page is not excluded from search results',
      explanation:
        'A <meta name="robots" content="noindex"> tells search engines to drop this page from their index entirely — often left over from a staging environment by mistake. If this page should be found, remove it.',
      measuredValue: robots ? truncate(robots, 60) : 'none',
      threshold: 'no "noindex"',
    });
  }

  // ── Meta description ─────────────────────────────────────────────────────
  {
    const desc = (seo.metaDescription ?? '').trim();
    let status: CheckStatus;
    if (!desc) status = 'warn';
    else if (desc.length < 50 || desc.length > 165) status = 'warn';
    else status = 'pass';
    add(1, {
      id: 'seo/meta-description',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Meta description is present and well-sized',
      explanation:
        'The meta description is the snippet shown under your title in search results. A compelling 50–160 characters improves click-through.',
      measuredValue: desc ? `${desc.length} chars` : 'missing',
      threshold: '50–160 chars',
      reference: 'https://developers.google.com/search/docs/appearance/snippet',
    });
  }

  // ── Single H1 ────────────────────────────────────────────────────────────
  {
    const status: CheckStatus = seo.h1Count === 1 ? 'pass' : 'warn';
    add(1, {
      id: 'seo/h1',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Page has exactly one H1',
      explanation:
        'A single, descriptive H1 communicates the page topic to search engines and users. Zero or multiple H1s muddy the page hierarchy.',
      measuredValue: `${seo.h1Count} H1(s)`,
      threshold: 'exactly 1',
    });
  }

  // ── Mobile viewport ──────────────────────────────────────────────────────
  {
    const hasDeviceWidth = Boolean(
      seo.viewportContent && /width\s*=\s*device-width/i.test(seo.viewportContent),
    );
    const disablesZoom = Boolean(
      seo.viewportContent &&
      (/user-scalable\s*=\s*no/i.test(seo.viewportContent) ||
        /maximum-scale\s*=\s*1(\.0*)?\b/i.test(seo.viewportContent)),
    );
    let status: CheckStatus;
    if (!seo.hasViewportMeta) status = 'fail';
    else if (!hasDeviceWidth || disablesZoom) status = 'warn';
    else status = 'pass';
    add(2, {
      id: 'seo/viewport',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Mobile-friendly viewport is set',
      explanation: disablesZoom
        ? 'The viewport meta disables pinch-to-zoom (user-scalable=no or maximum-scale=1), which blocks low-vision users from zooming in — a WCAG 2.1 SC 1.4.4 (Resize Text) failure. Let users zoom.'
        : 'A <meta name="viewport" content="width=device-width…"> makes the page scale correctly on phones. Without it, mobile users see a zoomed-out desktop layout — and Google ranks mobile-first.',
      measuredValue: seo.hasViewportMeta ? truncate(seo.viewportContent ?? '', 50) : 'missing',
      threshold: 'width=device-width, zoom enabled',
      reference: disablesZoom ? 'WCAG 2.1 SC 1.4.4 Resize Text (AA)' : undefined,
    });
  }

  // ── HTTPS ────────────────────────────────────────────────────────────────
  {
    const status: CheckStatus = seo.isHttps ? 'pass' : 'fail';
    add(2, {
      id: 'seo/https',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Served over HTTPS',
      explanation:
        'HTTPS encrypts traffic, is a confirmed ranking signal, and is required for many modern browser features. Browsers flag plain HTTP as "Not secure".',
      measuredValue: seo.isHttps ? 'https' : 'http',
      threshold: 'https',
    });
  }

  // ── Security headers (best practice) ─────────────────────────────────────
  {
    const present = SECURITY_HEADERS.filter((h) => Boolean(seo.responseHeaders[h]));
    const missing = SECURITY_HEADERS.filter((h) => !seo.responseHeaders[h]);
    let status: CheckStatus;
    if (present.length >= 4) status = 'pass';
    else if (present.length >= 2) status = 'warn';
    else status = 'fail';
    add(1, {
      id: 'seo/security-headers',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Important security headers are set',
      explanation:
        'Headers like Strict-Transport-Security, Content-Security-Policy, X-Content-Type-Options, X-Frame-Options and Referrer-Policy harden the site against common attacks.',
      measuredValue: `${present.length}/${SECURITY_HEADERS.length} present`,
      threshold: '≥ 4 present',
      evidence: missing.length > 0 ? `Missing: ${missing.join(', ')}` : undefined,
    });
  }

  // ── Structured data ──────────────────────────────────────────────────────
  {
    const invalid = seo.structuredData.filter((d) => !d.valid);
    let status: CheckStatus;
    if (seo.structuredData.length === 0) status = 'warn';
    else if (invalid.length > 0) status = 'warn';
    else status = 'pass';
    const types = seo.structuredData.flatMap((d) => d.types);
    add(0.5, {
      id: 'seo/structured-data',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Structured data (JSON-LD) is present',
      explanation:
        'Schema.org structured data helps search engines understand your content and can unlock rich results (stars, FAQs, breadcrumbs).',
      measuredValue:
        seo.structuredData.length === 0
          ? 'none'
          : `${seo.structuredData.length} block(s)${types.length ? `: ${types.slice(0, 4).join(', ')}` : ''}`,
      threshold: 'present & valid',
    });
  }

  // ── PWA installability (only when the site shows PWA intent) ─────────────
  if (seo.hasManifest || seo.hasServiceWorker || seo.themeColor) {
    const signals = [seo.hasManifest, seo.hasServiceWorker, Boolean(seo.themeColor)];
    const present = signals.filter(Boolean).length;
    const status: CheckStatus = present === 3 ? 'pass' : 'warn';
    const missing = [
      !seo.hasManifest && 'manifest',
      !seo.hasServiceWorker && 'service worker',
      !seo.themeColor && 'theme-color',
    ].filter(Boolean);
    // Informational (weight 0): never penalises non-PWA or partial-PWA sites.
    add(0, {
      id: 'seo/pwa',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Installable as a PWA',
      explanation:
        'A Progressive Web App can be installed to the home screen and work offline. That needs a web app manifest, a registered service worker, and a theme colour.',
      measuredValue: present === 3 ? 'installable' : `${present}/3 signals`,
      threshold: 'manifest + service worker + theme-color',
      evidence: missing.length > 0 ? `Missing: ${missing.join(', ')}` : undefined,
    });
  }

  // ── Open Graph tags (best practice) ──────────────────────────────────────
  {
    const hasOgTitle = Boolean(seo.ogTitle && seo.ogTitle.trim());
    const hasOgImage = Boolean(seo.ogImage && seo.ogImage.trim());
    const present = [hasOgTitle, hasOgImage].filter(Boolean).length;
    const status: CheckStatus = present === 2 ? 'pass' : 'warn';
    const missing = [!hasOgTitle && 'og:title', !hasOgImage && 'og:image'].filter(Boolean);
    add(0.5, {
      id: 'seo/open-graph',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Open Graph tags are present',
      explanation:
        'og:title and og:image control how this page looks when shared on social media, Slack, or iMessage. Without them, shared links show a generic or blank preview.',
      measuredValue: present === 2 ? 'present' : `${present}/2 present`,
      threshold: 'og:title + og:image',
      evidence: missing.length > 0 ? `Missing: ${missing.join(', ')}` : undefined,
      reference: 'https://ogp.me/',
    });
  }

  // ── Canonical ────────────────────────────────────────────────────────────
  {
    const status: CheckStatus = seo.canonical ? 'pass' : 'warn';
    add(0.5, {
      id: 'seo/canonical',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Canonical URL is declared',
      explanation:
        'A <link rel="canonical"> tells search engines which URL is the authoritative one, preventing duplicate-content dilution.',
      measuredValue: seo.canonical ? truncate(seo.canonical, 60) : 'missing',
      threshold: 'present',
    });
  }

  // ── Broken links ─────────────────────────────────────────────────────────
  {
    const { broken, checked, skipped } = extras.brokenLinks;
    let status: CheckStatus;
    if (skipped) status = 'pass';
    else if (broken.length === 0) status = 'pass';
    else if (broken.length <= 2) status = 'warn';
    else status = 'fail';
    const first = broken[0];
    add(skipped ? 0 : 1.5, {
      id: 'seo/broken-links',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'Links are not broken',
      explanation:
        'Broken links (4xx/5xx) frustrate visitors and waste crawl budget. A capped sample of on-page links was probed; servers that block automated requests are reported as unverified, not broken.',
      measuredValue: skipped ? 'no links to check' : `${broken.length} broken / ${checked} checked`,
      threshold: '0 broken',
      evidence: first ? `HTTP ${first.status} — ${truncate(first.url, 60)}` : undefined,
    });
  }

  // ── JavaScript errors (best practice, dynamic) ───────────────────────────
  {
    let status: CheckStatus;
    if (extras.jsErrorCount > 0) status = 'fail';
    else if (extras.consoleErrorCount > 0) status = 'warn';
    else status = 'pass';
    add(1.5, {
      id: 'seo/js-errors',
      category: 'seo',
      status,
      severity: severityForStatus(status),
      title: 'No JavaScript errors during load',
      explanation:
        'Uncaught JavaScript errors can break interactive features and content that search engines try to render. Console errors are a softer warning sign.',
      measuredValue: `${extras.jsErrorCount} page error(s), ${extras.consoleErrorCount} console error(s)`,
      threshold: '0 errors',
    });
  }

  return buildEngineResult('seo', weighted);
}
