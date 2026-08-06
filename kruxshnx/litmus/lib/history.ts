import type { Category, TestReport } from '@/lib/testing/types';

/** A compact, list-friendly summary of a saved run. */
export interface SavedRunSummary {
  id: string;
  url: string;
  /** Epoch ms. */
  testedAt: number;
  performance: number;
  accessibility: number;
  seo: number;
  videoUrl?: string;
  /** Where it's stored: browser localStorage vs. the user's Postgres rows. */
  source: 'local' | 'remote';
}

/** Score-delta between two runs of the same site. */
export interface RunDelta {
  performance: number;
  accessibility: number;
  seo: number;
}

/** Read one category's 0–100 score out of a report. */
export function scoreOf(report: TestReport, category: Category): number {
  return report.scores.find((s) => s.category === category)?.score ?? 0;
}

/** Build a summary from a full report. */
export function summaryFromReport(
  id: string,
  report: TestReport,
  source: 'local' | 'remote',
  videoUrl?: string,
): SavedRunSummary {
  return {
    id,
    url: report.url,
    testedAt: report.testedAt,
    performance: scoreOf(report, 'performance'),
    accessibility: scoreOf(report, 'accessibility'),
    seo: scoreOf(report, 'seo'),
    videoUrl,
    source,
  };
}

/** Compute the score delta of `current` relative to `previous`. */
export function computeDelta(
  current: Pick<SavedRunSummary, 'performance' | 'accessibility' | 'seo'>,
  previous: Pick<SavedRunSummary, 'performance' | 'accessibility' | 'seo'> | undefined,
): RunDelta | null {
  if (!previous) return null;
  return {
    performance: current.performance - previous.performance,
    accessibility: current.accessibility - previous.accessibility,
    seo: current.seo - previous.seo,
  };
}
