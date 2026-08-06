import type { CheckResult, EngineResult, PerformanceMetrics, WeightedCheck } from './types';
import { bandLowerIsBetter, buildEngineResult, severityForStatus } from './score';
import { formatBytes, formatMs } from '@/lib/utils';

/*
 * Core Web Vitals + load thresholds, aligned to web.dev's published "good" /
 * "needs improvement" cutoffs. INP needs real user interaction, so for an
 * automated load we use Total Blocking Time (TBT) as the responsiveness proxy
 * and say so honestly in the check explanation.
 */
const CWV = {
  lcp: { good: 2500, ni: 4000 },
  cls: { good: 0.1, ni: 0.25 },
  tbt: { good: 200, ni: 600 },
  fcp: { good: 1800, ni: 3000 },
  ttfb: { good: 800, ni: 1800 },
  load: { good: 3000, ni: 6000 },
  pageWeight: { good: 1_500_000, ni: 3_000_000 },
  requests: { good: 50, ni: 100 },
  renderBlocking: { good: 0, ni: 3 },
} as const;

const REF = 'https://web.dev/articles/vitals';

/**
 * Evaluate real performance metrics into explained checks + a transparent 0–100
 * score. `videoTimestampMs` is left unset here — the orchestrator tags dynamic
 * failures (e.g. layout shift) with their video moment.
 */
export function evaluatePerformance(perf: PerformanceMetrics): EngineResult {
  const loadValue = perf.load > 0 ? perf.load : perf.domContentLoaded;
  const weighted: WeightedCheck[] = [];

  const add = (weight: number, check: CheckResult): void => {
    weighted.push({ check, weight });
  };

  // LCP
  {
    const status = bandLowerIsBetter(perf.lcp, CWV.lcp.good, CWV.lcp.ni);
    add(3, {
      id: 'perf/lcp',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Largest Contentful Paint (LCP)',
      explanation:
        'LCP marks when the largest visible element finishes rendering — a proxy for when the page looks loaded. Aim for under 2.5 s.',
      measuredValue: formatMs(perf.lcp),
      threshold: '< 2.5 s',
      reference: REF,
    });
  }

  // CLS — dynamic; the orchestrator may attach a video timestamp.
  {
    const status = bandLowerIsBetter(perf.cls, CWV.cls.good, CWV.cls.ni);
    add(3, {
      id: 'perf/cls',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Cumulative Layout Shift (CLS)',
      explanation:
        'CLS measures unexpected layout movement during load. Shifting content makes people lose their place or mis-click. Aim for under 0.1.',
      measuredValue: perf.cls.toFixed(3),
      threshold: '< 0.1',
      reference: REF,
    });
  }

  // TBT (INP proxy)
  {
    const status = bandLowerIsBetter(perf.tbt, CWV.tbt.good, CWV.tbt.ni);
    add(2, {
      id: 'perf/tbt',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Total Blocking Time (TBT)',
      explanation:
        'TBT sums how long the main thread was blocked during load — a stand-in for interaction responsiveness (INP) when there is no real user input. Aim for under 200 ms.',
      measuredValue: formatMs(perf.tbt),
      threshold: '< 200 ms',
      reference: REF,
    });
  }

  // FCP
  {
    const status = bandLowerIsBetter(perf.fcp, CWV.fcp.good, CWV.fcp.ni);
    add(1.5, {
      id: 'perf/fcp',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'First Contentful Paint (FCP)',
      explanation:
        'FCP marks when the first text or image is painted — the first sign to a visitor that the page is loading. Aim for under 1.8 s.',
      measuredValue: formatMs(perf.fcp),
      threshold: '< 1.8 s',
      reference: REF,
    });
  }

  // TTFB
  {
    const status = bandLowerIsBetter(perf.ttfb, CWV.ttfb.good, CWV.ttfb.ni);
    add(1, {
      id: 'perf/ttfb',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Time to First Byte (TTFB)',
      explanation:
        'TTFB is how long the server took to send the first byte of the document — slow TTFB delays everything after it. Aim for under 0.8 s.',
      measuredValue: formatMs(perf.ttfb),
      threshold: '< 0.8 s',
      reference: REF,
    });
  }

  // Load time
  {
    const status = bandLowerIsBetter(loadValue, CWV.load.good, CWV.load.ni);
    add(1.5, {
      id: 'perf/load-time',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Page load time',
      explanation:
        'Total time until the load event fired (or DOMContentLoaded if the page never fully settled). Faster loads keep visitors from leaving.',
      measuredValue: formatMs(loadValue),
      threshold: '< 3 s',
    });
  }

  // Page weight
  {
    const status = bandLowerIsBetter(perf.totalBytes, CWV.pageWeight.good, CWV.pageWeight.ni);
    add(1.5, {
      id: 'perf/page-weight',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Total page weight',
      explanation:
        'The combined transfer size of everything the page downloaded. Heavy pages cost mobile data and load slowly. Aim for under 1.5 MB.',
      measuredValue: formatBytes(perf.totalBytes),
      threshold: '< 1.5 MB',
      evidence: `${perf.requestCount} requests transferred`,
    });
  }

  // Request count
  {
    const status = bandLowerIsBetter(perf.requestCount, CWV.requests.good, CWV.requests.ni);
    add(1, {
      id: 'perf/requests',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Number of requests',
      explanation:
        'Each request adds connection overhead. Fewer, bundled requests generally load faster. Aim for under 50.',
      measuredValue: `${perf.requestCount}`,
      threshold: '< 50',
    });
  }

  // Render-blocking resources
  {
    const status = bandLowerIsBetter(
      perf.renderBlockingCount,
      CWV.renderBlocking.good,
      CWV.renderBlocking.ni,
    );
    add(1.5, {
      id: 'perf/render-blocking',
      category: 'performance',
      status,
      severity: severityForStatus(status),
      title: 'Render-blocking resources',
      explanation:
        'Synchronous CSS/JS in the document head blocks the first paint until they download and run. Defer or async non-critical resources.',
      measuredValue: `${perf.renderBlockingCount}`,
      threshold: '0',
      evidence:
        perf.renderBlockingResources.length > 0
          ? perf.renderBlockingResources.slice(0, 3).join('\n')
          : undefined,
    });
  }

  return buildEngineResult('performance', weighted);
}
