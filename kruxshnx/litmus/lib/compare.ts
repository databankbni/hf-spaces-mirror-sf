import type { Category, CheckStatus, TestReport } from '@/lib/testing/types';

const RANK: Record<CheckStatus, number> = { fail: 0, warn: 1, pass: 2 };
const CATEGORIES: Category[] = ['performance', 'accessibility', 'seo'];

/** How a single check changed between two runs. */
export type DiffChange = 'improved' | 'regressed' | 'unchanged' | 'added' | 'removed';

export interface CheckDiff {
  id: string;
  title: string;
  category: Category;
  before: CheckStatus | null;
  after: CheckStatus | null;
  beforeValue?: string;
  afterValue?: string;
  change: DiffChange;
}

export interface CategoryDelta {
  category: Category;
  before: number;
  after: number;
  delta: number;
}

export interface ReportDiff {
  categories: CategoryDelta[];
  checks: CheckDiff[];
  improvedCount: number;
  regressedCount: number;
}

function scoreOf(report: TestReport, category: Category): number {
  return report.scores.find((s) => s.category === category)?.score ?? 0;
}

const CHANGE_ORDER: Record<DiffChange, number> = {
  regressed: 0,
  improved: 1,
  added: 2,
  removed: 3,
  unchanged: 4,
};

/**
 * Diff two reports (before → after): per-category score deltas and a per-check
 * change list, sorted regressions-first so the most important changes lead.
 */
export function diffReports(before: TestReport, after: TestReport): ReportDiff {
  const beforeChecks = new Map(before.checks.map((c) => [c.id, c]));
  const afterChecks = new Map(after.checks.map((c) => [c.id, c]));
  const ids = new Set([...beforeChecks.keys(), ...afterChecks.keys()]);

  const checks: CheckDiff[] = [];
  let improvedCount = 0;
  let regressedCount = 0;

  for (const id of ids) {
    const b = beforeChecks.get(id);
    const a = afterChecks.get(id);
    const ref = a ?? b;
    if (!ref) continue;

    let change: DiffChange;
    if (!b) change = 'added';
    else if (!a) change = 'removed';
    else {
      const delta = RANK[a.status] - RANK[b.status];
      change = delta > 0 ? 'improved' : delta < 0 ? 'regressed' : 'unchanged';
    }
    if (change === 'improved') improvedCount += 1;
    if (change === 'regressed') regressedCount += 1;

    checks.push({
      id,
      title: ref.title,
      category: ref.category,
      before: b?.status ?? null,
      after: a?.status ?? null,
      beforeValue: b?.measuredValue,
      afterValue: a?.measuredValue,
      change,
    });
  }

  checks.sort(
    (x, y) =>
      CHANGE_ORDER[x.change] - CHANGE_ORDER[y.change] || x.category.localeCompare(y.category),
  );

  const categories: CategoryDelta[] = CATEGORIES.map((category) => ({
    category,
    before: scoreOf(before, category),
    after: scoreOf(after, category),
    delta: scoreOf(after, category) - scoreOf(before, category),
  }));

  return { categories, checks, improvedCount, regressedCount };
}
