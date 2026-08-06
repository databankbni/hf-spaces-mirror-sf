import { describe, expect, it } from 'vitest';

import type {
  AccessibilityData,
  CheckResult,
  PerformanceMetrics,
  RunnerArtifacts,
  SeoData,
} from '@/lib/testing/types';
import { bandLowerIsBetter, buildEngineResult, scoreCategory } from '@/lib/testing/score';
import { evaluatePerformance } from '@/lib/testing/performance';
import { evaluateAccessibility } from '@/lib/testing/accessibility';
import { evaluateSeo, type SeoExtras } from '@/lib/testing/seo';
import { safeEngine, tagDynamicFailures } from '@/lib/testing/index';

// ── fixtures ─────────────────────────────────────────────────────────────────

function goodPerf(overrides: Partial<PerformanceMetrics> = {}): PerformanceMetrics {
  return {
    ttfb: 100,
    fcp: 800,
    lcp: 1500,
    cls: 0.01,
    tbt: 50,
    domContentLoaded: 900,
    load: 1400,
    totalBytes: 500_000,
    requestCount: 20,
    renderBlockingCount: 0,
    renderBlockingResources: [],
    ...overrides,
  };
}

function goodA11y(overrides: Partial<AccessibilityData> = {}): AccessibilityData {
  return {
    lang: 'en',
    hasMainLandmark: true,
    images: [
      {
        selector: 'img',
        src: 'a.png',
        hasAlt: true,
        altText: 'A',
        isDecorative: false,
        width: 10,
        height: 10,
      },
    ],
    headings: [
      { level: 1, text: 'Title', selector: 'h1' },
      { level: 2, text: 'Sub', selector: 'h2' },
    ],
    formFields: [
      { selector: 'input', type: 'text', hasLabel: true, hasAccessibleName: true, name: 'q' },
    ],
    contrastSamples: [
      {
        selector: 'p',
        text: 'hi',
        foreground: '#000000',
        background: '#ffffff',
        ratio: 21,
        fontSizePx: 16,
        bold: false,
        isLargeText: false,
      },
    ],
    ariaIssues: [],
    positiveTabindexCount: 0,
    hasSkipLink: true,
    documentTitle: 'A descriptive title',
    smallTapTargets: [],
    tapTargetCount: 6,
    unnamedInteractive: [],
    namedInteractiveCount: 4,
    ...overrides,
  };
}

function goodSeo(overrides: Partial<SeoData> = {}): SeoData {
  return {
    title: 'A good descriptive page title',
    titleLength: 29,
    metaDescription: 'x'.repeat(120),
    metaDescriptionLength: 120,
    canonical: 'https://a.com/',
    hasViewportMeta: true,
    viewportContent: 'width=device-width, initial-scale=1',
    robotsMeta: null,
    h1Count: 1,
    headings: [],
    structuredData: [{ types: ['WebPage'], valid: true, raw: '{}' }],
    ogTitle: 'A',
    ogImage: 'https://a.com/og.png',
    links: [],
    isHttps: true,
    responseHeaders: {
      'strict-transport-security': 'max-age=63072000',
      'content-security-policy': "default-src 'self'",
      'x-content-type-options': 'nosniff',
      'x-frame-options': 'DENY',
      'referrer-policy': 'no-referrer',
    },
    hasManifest: false,
    manifestHref: null,
    themeColor: null,
    hasServiceWorker: false,
    ...overrides,
  };
}

function goodExtras(overrides: Partial<SeoExtras> = {}): SeoExtras {
  return {
    brokenLinks: { checked: 5, broken: [], skipped: false },
    jsErrorCount: 0,
    consoleErrorCount: 0,
    ...overrides,
  };
}

const statusOf = (checks: CheckResult[], id: string): string | undefined =>
  checks.find((c) => c.id === id)?.status;

// ── score.ts ─────────────────────────────────────────────────────────────────

describe('scoreCategory', () => {
  it('is 100 when every check passes', () => {
    const result = scoreCategory('seo', [
      { weight: 1, check: { id: 'a', status: 'pass' } as CheckResult },
      { weight: 1, check: { id: 'b', status: 'pass' } as CheckResult },
    ]);
    expect(result.score).toBe(100);
  });

  it('gives a fail zero credit and a warn half credit', () => {
    expect(
      scoreCategory('seo', [
        { weight: 1, check: { id: 'a', status: 'pass' } as CheckResult },
        { weight: 1, check: { id: 'b', status: 'fail' } as CheckResult },
      ]).score,
    ).toBe(50);
    expect(
      scoreCategory('seo', [
        { weight: 1, check: { id: 'a', status: 'pass' } as CheckResult },
        { weight: 1, check: { id: 'b', status: 'warn' } as CheckResult },
      ]).score,
    ).toBe(75);
  });

  it('weights heavier checks more and exposes each contribution', () => {
    const result = scoreCategory('seo', [
      { weight: 3, check: { id: 'heavy', status: 'fail' } as CheckResult },
      { weight: 1, check: { id: 'light', status: 'pass' } as CheckResult },
    ]);
    expect(result.score).toBe(25); // light = 1/4 * 100
    const heavy = result.contributions.find((c) => c.checkId === 'heavy');
    expect(heavy?.contribution).toBe(0);
    expect(heavy?.weight).toBe(3);
  });

  it('ignores weight-0 informational checks in the score', () => {
    const result = scoreCategory('seo', [
      { weight: 1, check: { id: 'a', status: 'pass' } as CheckResult },
      { weight: 0, check: { id: 'info', status: 'fail' } as CheckResult },
    ]);
    expect(result.score).toBe(100);
  });
});

describe('bandLowerIsBetter', () => {
  it('bands on good / needs-improvement cutoffs', () => {
    expect(bandLowerIsBetter(1, 2, 4)).toBe('pass');
    expect(bandLowerIsBetter(3, 2, 4)).toBe('warn');
    expect(bandLowerIsBetter(5, 2, 4)).toBe('fail');
  });
});

describe('buildEngineResult', () => {
  it('returns checks plus a matching transparent score', () => {
    const result = buildEngineResult('performance', [
      { weight: 1, check: { id: 'x', status: 'pass' } as CheckResult },
    ]);
    expect(result.category).toBe('performance');
    expect(result.checks).toHaveLength(1);
    expect(result.score.score).toBe(100);
  });
});

// ── performance.ts ───────────────────────────────────────────────────────────

describe('evaluatePerformance', () => {
  it('scores a fast page 100 with all passes', () => {
    const result = evaluatePerformance(goodPerf());
    expect(result.score.score).toBe(100);
    expect(result.checks.every((c) => c.status === 'pass')).toBe(true);
  });

  it('fails Core Web Vitals on a slow page', () => {
    const result = evaluatePerformance(
      goodPerf({ lcp: 6000, cls: 0.5, tbt: 1200, totalBytes: 5_000_000 }),
    );
    expect(statusOf(result.checks, 'perf/lcp')).toBe('fail');
    expect(statusOf(result.checks, 'perf/cls')).toBe('fail');
    expect(statusOf(result.checks, 'perf/tbt')).toBe('fail');
    expect(statusOf(result.checks, 'perf/page-weight')).toBe('fail');
    expect(result.score.score).toBeLessThan(60);
  });

  it('reports real measured values and thresholds', () => {
    const lcp = evaluatePerformance(goodPerf({ lcp: 1500 })).checks.find(
      (c) => c.id === 'perf/lcp',
    );
    expect(lcp?.measuredValue).toBe('1.50 s');
    expect(lcp?.threshold).toBe('< 2.5 s');
  });
});

// ── accessibility.ts ─────────────────────────────────────────────────────────

describe('evaluateAccessibility', () => {
  it('scores a clean page 100', () => {
    expect(evaluateAccessibility(goodA11y()).score.score).toBe(100);
  });

  it('fails missing alt text and cites the element + WCAG criterion', () => {
    const result = evaluateAccessibility(
      goodA11y({
        images: [
          {
            selector: 'img.hero',
            src: 'hero.jpg',
            hasAlt: false,
            altText: null,
            isDecorative: false,
            width: 100,
            height: 100,
          },
        ],
      }),
    );
    const check = result.checks.find((c) => c.id === 'a11y/img-alt');
    expect(check?.status).toBe('fail');
    expect(check?.evidence).toContain('img.hero');
    expect(check?.reference).toContain('1.1.1');
  });

  it('fails unlabeled form fields and missing language', () => {
    const result = evaluateAccessibility(
      goodA11y({
        formFields: [
          {
            selector: 'input#x',
            type: 'email',
            hasLabel: false,
            hasAccessibleName: false,
            name: null,
          },
        ],
        lang: null,
      }),
    );
    expect(statusOf(result.checks, 'a11y/form-labels')).toBe('fail');
    expect(statusOf(result.checks, 'a11y/document-lang')).toBe('fail');
  });

  it('warns on skipped heading levels', () => {
    const result = evaluateAccessibility(
      goodA11y({
        headings: [
          { level: 1, text: 'A', selector: 'h1' },
          { level: 3, text: 'B', selector: 'h3' },
        ],
      }),
    );
    expect(statusOf(result.checks, 'a11y/heading-order')).toBe('warn');
  });

  it('weights tap targets on mobile but treats them as informational on desktop', () => {
    const data = goodA11y({
      smallTapTargets: [{ selector: 'a.btn', width: 20, height: 20, text: 'x' }],
      tapTargetCount: 6,
    });
    const mobile = evaluateAccessibility(data, 'mobile');
    const desktop = evaluateAccessibility(data, 'desktop');
    expect(mobile.score.contributions.find((c) => c.checkId === 'a11y/tap-targets')?.weight).toBe(
      1.5,
    );
    expect(desktop.score.contributions.find((c) => c.checkId === 'a11y/tap-targets')?.weight).toBe(
      0,
    );
    expect(statusOf(mobile.checks, 'a11y/tap-targets')).toBe('warn');
    // Desktop score is unaffected by the (weight-0) tap-target finding.
    expect(desktop.score.score).toBe(100);
  });

  it('fails links/buttons with no accessible name and cites the element', () => {
    const result = evaluateAccessibility(
      goodA11y({
        unnamedInteractive: [{ selector: 'a.icon-link', tag: 'a' }],
        namedInteractiveCount: 3,
      }),
    );
    const check = result.checks.find((c) => c.id === 'a11y/link-button-name');
    expect(check?.status).toBe('warn');
    expect(check?.evidence).toContain('a.icon-link');
    expect(check?.reference).toContain('4.1.2');
  });

  it('leaves static checks untagged (no video moment)', () => {
    const result = evaluateAccessibility(
      goodA11y({
        images: [
          {
            selector: 'img',
            src: 'a.jpg',
            hasAlt: false,
            altText: null,
            isDecorative: false,
            width: 1,
            height: 1,
          },
        ],
      }),
    );
    expect(result.checks.every((c) => c.videoTimestampMs === undefined)).toBe(true);
  });
});

// ── seo.ts ───────────────────────────────────────────────────────────────────

describe('evaluateSeo', () => {
  it('scores a clean page 100', () => {
    expect(evaluateSeo(goodSeo(), goodExtras()).score.score).toBe(100);
  });

  it('fails missing title, HTTP, and missing viewport', () => {
    const result = evaluateSeo(
      goodSeo({ title: null, isHttps: false, hasViewportMeta: false, viewportContent: null }),
      goodExtras(),
    );
    expect(statusOf(result.checks, 'seo/title')).toBe('fail');
    expect(statusOf(result.checks, 'seo/https')).toBe('fail');
    expect(statusOf(result.checks, 'seo/viewport')).toBe('fail');
  });

  it('fails on many broken links and surfaces the first', () => {
    const result = evaluateSeo(
      goodSeo(),
      goodExtras({
        brokenLinks: {
          checked: 10,
          broken: [
            { url: 'https://a.com/x', status: 404 },
            { url: 'https://a.com/y', status: 500 },
            { url: 'https://a.com/z', status: 404 },
          ],
          skipped: false,
        },
      }),
    );
    const check = result.checks.find((c) => c.id === 'seo/broken-links');
    expect(check?.status).toBe('fail');
    expect(check?.evidence).toContain('404');
  });

  it('fails the JS-error check when a page error occurred', () => {
    const result = evaluateSeo(goodSeo(), goodExtras({ jsErrorCount: 2 }));
    expect(statusOf(result.checks, 'seo/js-errors')).toBe('fail');
  });

  it('adds a PWA check only when the site shows PWA intent, weighted 0', () => {
    const without = evaluateSeo(goodSeo(), goodExtras());
    expect(without.checks.find((c) => c.id === 'seo/pwa')).toBeUndefined();

    const withPwa = evaluateSeo(
      goodSeo({ hasManifest: true, hasServiceWorker: true, themeColor: '#0C1110' }),
      goodExtras(),
    );
    const pwa = withPwa.checks.find((c) => c.id === 'seo/pwa');
    expect(pwa?.status).toBe('pass');
    // Informational (weight 0) — does not change the score.
    expect(withPwa.score.score).toBe(100);
  });

  it('weights broken-links at 0 when there were no links to check', () => {
    const result = evaluateSeo(
      goodSeo(),
      goodExtras({ brokenLinks: { checked: 0, broken: [], skipped: true } }),
    );
    const contribution = result.score.contributions.find((c) => c.checkId === 'seo/broken-links');
    expect(contribution?.weight).toBe(0);
  });
});

// ── orchestrator: video tagging ──────────────────────────────────────────────

function makeArtifacts(overrides: Partial<RunnerArtifacts> = {}): RunnerArtifacts {
  return {
    requestedUrl: 'https://a.com/',
    runDir: '/tmp/litmus-runs/test',
    device: 'desktop',
    finalUrl: 'https://a.com/',
    statusCode: 200,
    isHttps: true,
    durationMs: 1000,
    startedAt: 0,
    recordingStartedAt: 0,
    viewport: { width: 1366, height: 768 },
    html: '',
    performance: goodPerf(),
    network: [],
    console: [],
    pageErrors: [],
    layoutShifts: [],
    accessibility: goodA11y(),
    seo: goodSeo(),
    timeline: [],
    videoPath: null,
    ...overrides,
  };
}

describe('safeEngine', () => {
  it('passes a successful engine result straight through', () => {
    const ok = buildEngineResult('seo', [
      { weight: 1, check: { id: 'x', status: 'pass' } as CheckResult },
    ]);
    expect(safeEngine('seo', () => ok)).toBe(ok);
  });

  it('degrades to a zero score + explanatory check when an engine throws', () => {
    const result = safeEngine('performance', () => {
      throw new Error('boom');
    });
    expect(result.score.score).toBe(0);
    expect(result.checks).toHaveLength(1);
    expect(result.checks[0]?.id).toBe('performance/engine-error');
    expect(result.checks[0]?.status).toBe('fail');
  });
});

describe('tagDynamicFailures', () => {
  it('tags a failing CLS check with the largest layout-shift moment', () => {
    const checks: CheckResult[] = [
      {
        id: 'perf/cls',
        category: 'performance',
        status: 'fail',
        severity: 'error',
        title: '',
        explanation: '',
      },
    ];
    const tagged = tagDynamicFailures(
      checks,
      makeArtifacts({
        layoutShifts: [
          { timestampMs: 500, value: 0.05 },
          { timestampMs: 1200, value: 0.3 },
        ],
      }),
    );
    expect(tagged).toBe(true);
    expect(checks[0]?.videoTimestampMs).toBe(1200);
  });

  it('tags a failing JS-error check with the first error moment', () => {
    const checks: CheckResult[] = [
      {
        id: 'seo/js-errors',
        category: 'seo',
        status: 'fail',
        severity: 'error',
        title: '',
        explanation: '',
      },
    ];
    tagDynamicFailures(
      checks,
      makeArtifacts({ pageErrors: [{ message: 'boom', timestampMs: 800 }] }),
    );
    expect(checks[0]?.videoTimestampMs).toBe(800);
  });

  it('does not tag passing or static checks', () => {
    const checks: CheckResult[] = [
      {
        id: 'perf/cls',
        category: 'performance',
        status: 'pass',
        severity: 'info',
        title: '',
        explanation: '',
      },
      {
        id: 'a11y/img-alt',
        category: 'accessibility',
        status: 'fail',
        severity: 'error',
        title: '',
        explanation: '',
      },
    ];
    tagDynamicFailures(checks, makeArtifacts({ layoutShifts: [{ timestampMs: 100, value: 0.2 }] }));
    expect(checks[0]?.videoTimestampMs).toBeUndefined();
    expect(checks[1]?.videoTimestampMs).toBeUndefined();
  });
});
