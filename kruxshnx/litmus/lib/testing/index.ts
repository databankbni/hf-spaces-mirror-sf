import type {
  Category,
  CheckResult,
  EngineResult,
  RunnerArtifacts,
  RunOptions,
  TestReport,
} from './types';
import { runSession } from './runner';
import { evaluatePerformance } from './performance';
import { evaluateAccessibility } from './accessibility';
import { checkBrokenLinks, evaluateSeo } from './seo';

/**
 * Run one engine defensively: if it throws, degrade gracefully to a zero-score
 * result with a single explanatory check, so the other categories still render.
 */
export function safeEngine(category: Category, run: () => EngineResult): EngineResult {
  try {
    return run();
  } catch {
    return {
      category,
      checks: [
        {
          id: `${category}/engine-error`,
          category,
          status: 'fail',
          severity: 'error',
          title: `${category} checks could not be completed`,
          explanation:
            'This engine hit an unexpected error on this page. The other categories above are unaffected.',
        },
      ],
      score: { category, score: 0, contributions: [] },
    };
  }
}

export type { RunnerArtifacts } from './types';
export { runSession } from './runner';
export { RunError, isRunError } from './run-error';

/** Full result of a test run: the spec `TestReport` plus the raw artifacts. */
export interface RunTestResult {
  /** The persisted/shareable report (videoUrl is attached later by storage). */
  report: TestReport;
  /** Raw runner artifacts — video path, screenshots, timeline, network, etc. */
  artifacts: RunnerArtifacts;
  /**
   * True when at least one dynamic, video-linkable check failed. Storage uses
   * this to decide whether keeping the session video is worthwhile.
   */
  hasDynamicFailure: boolean;
}

/**
 * Orchestrate a full test: drive the runner, run the three engines, compute
 * transparent scores, and tag dynamic failures with their video moment. Returns
 * a spec-shaped {@link TestReport} alongside the raw artifacts.
 *
 * Throws {@link RunError} for honest, categorised failures (invalid/unreachable/
 * blocked/timeout). A single engine never throws — engines are pure over the
 * collected data.
 */
export async function runTest(url: string, options: RunOptions = {}): Promise<RunTestResult> {
  const emit = options.onProgress;
  const artifacts = await runSession(url, options);

  emit?.({ type: 'progress', engine: 'performance', status: 'running' });
  const performance = safeEngine('performance', () => evaluatePerformance(artifacts.performance));
  emit?.({ type: 'progress', engine: 'performance', status: 'done' });

  emit?.({ type: 'progress', engine: 'accessibility', status: 'running' });
  const accessibility = safeEngine('accessibility', () =>
    evaluateAccessibility(artifacts.accessibility, artifacts.device),
  );
  emit?.({ type: 'progress', engine: 'accessibility', status: 'done' });

  emit?.({ type: 'progress', engine: 'seo', status: 'running' });
  const brokenLinks = await checkBrokenLinks(artifacts.seo.links);
  const consoleErrorCount = artifacts.console.filter((msg) => msg.type === 'error').length;
  const seo = safeEngine('seo', () =>
    evaluateSeo(artifacts.seo, {
      brokenLinks,
      jsErrorCount: artifacts.pageErrors.length,
      consoleErrorCount,
    }),
  );
  emit?.({ type: 'progress', engine: 'seo', status: 'done' });

  const checks: CheckResult[] = [...performance.checks, ...accessibility.checks, ...seo.checks];
  const hasDynamicFailure = tagDynamicFailures(checks, artifacts);

  const report: TestReport = {
    url: artifacts.requestedUrl,
    testedAt: artifacts.startedAt,
    scores: [performance.score, accessibility.score, seo.score],
    checks,
    meta: {
      finalUrl: artifacts.finalUrl,
      statusCode: artifacts.statusCode,
      durationMs: artifacts.durationMs,
      device: artifacts.device,
    },
  };

  return { report, artifacts, hasDynamicFailure };
}

/**
 * Attach `videoTimestampMs` to dynamic failures that have a real on-screen
 * moment — a layout shift, or a JavaScript crash. Static failures (missing alt,
 * missing meta) are deliberately left untagged: they link to evidence, not video.
 * Mutates the given checks in place; returns whether any tag was applied.
 */
export function tagDynamicFailures(checks: CheckResult[], artifacts: RunnerArtifacts): boolean {
  let tagged = false;

  const cls = checks.find((c) => c.id === 'perf/cls');
  if (cls && cls.status !== 'pass' && artifacts.layoutShifts.length > 0) {
    const largest = [...artifacts.layoutShifts].sort((a, b) => b.value - a.value)[0];
    if (largest) {
      cls.videoTimestampMs = largest.timestampMs;
      tagged = true;
    }
  }

  const jsErrors = checks.find((c) => c.id === 'seo/js-errors');
  if (jsErrors && jsErrors.status === 'fail' && artifacts.pageErrors.length > 0) {
    const first = artifacts.pageErrors[0];
    if (first) {
      jsErrors.videoTimestampMs = first.timestampMs;
      tagged = true;
    }
  }

  return tagged;
}
