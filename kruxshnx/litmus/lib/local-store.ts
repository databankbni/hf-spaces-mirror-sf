import type { TestReport } from '@/lib/testing/types';
import { type SavedRunSummary, summaryFromReport } from '@/lib/history';

/**
 * Anonymous run history, persisted in the browser's localStorage. This is the
 * degraded-mode store for users who aren't signed in — their runs never leave
 * the device. Capped to the most recent runs to stay within storage limits.
 */
const KEY = 'litmus.runs.v1';
const MAX_RUNS = 50;

interface LocalRun extends SavedRunSummary {
  report: TestReport;
}

function read(): LocalRun[] {
  if (typeof window === 'undefined') return [];
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as LocalRun[]) : [];
  } catch {
    return [];
  }
}

function write(runs: LocalRun[]): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(KEY, JSON.stringify(runs.slice(0, MAX_RUNS)));
  } catch {
    /* quota exceeded or unavailable — drop silently */
  }
}

/** Save (or replace) a run locally; returns the stored summary. */
export function saveLocalRun(id: string, report: TestReport, videoUrl?: string): SavedRunSummary {
  const summary = summaryFromReport(id, report, 'local', videoUrl);
  const run: LocalRun = { ...summary, report };
  const runs = read().filter((r) => r.id !== id);
  runs.unshift(run);
  write(runs);
  return summary;
}

/** All locally-saved run summaries, newest first. */
export function getLocalRuns(): SavedRunSummary[] {
  return read().map((r) => ({
    id: r.id,
    url: r.url,
    testedAt: r.testedAt,
    performance: r.performance,
    accessibility: r.accessibility,
    seo: r.seo,
    videoUrl: r.videoUrl,
    source: 'local' as const,
  }));
}

/** The full report for a locally-saved run, if present. */
export function getLocalRun(id: string): TestReport | undefined {
  return read().find((r) => r.id === id)?.report;
}

/** Delete one locally-saved run. */
export function deleteLocalRun(id: string): void {
  write(read().filter((r) => r.id !== id));
}

/** Clear all locally-saved runs. */
export function clearLocalRuns(): void {
  write([]);
}
