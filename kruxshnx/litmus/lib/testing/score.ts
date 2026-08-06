import type {
  Category,
  CategoryScore,
  CheckStatus,
  EngineResult,
  ScoreContribution,
  Severity,
  WeightedCheck,
} from './types';

/**
 * Credit a check earns toward its category score: a pass earns full credit, a
 * warn earns half (a soft problem still costs points), a fail earns nothing.
 */
export function statusCredit(status: CheckStatus): number {
  if (status === 'pass') return 1;
  if (status === 'warn') return 0.5;
  return 0;
}

/** Map a check status to its display severity. */
export function severityForStatus(status: CheckStatus): Severity {
  if (status === 'fail') return 'error';
  if (status === 'warn') return 'warning';
  return 'info';
}

/**
 * Compute a transparent 0–100 category score from weighted checks. Each check's
 * `contribution` is the exact number of points it added (out of 100), so the UI
 * can show *why* the score is what it is — never a mystery number.
 *
 * Checks with weight 0 are purely informational: they display but don't move the
 * score.
 */
export function scoreCategory(category: Category, weighted: WeightedCheck[]): CategoryScore {
  const totalWeight = weighted.reduce((sum, w) => sum + w.weight, 0);

  if (totalWeight <= 0) {
    return {
      category,
      score: 0,
      contributions: weighted.map((w) => ({
        checkId: w.check.id,
        weight: w.weight,
        passed: w.check.status === 'pass',
        contribution: 0,
      })),
    };
  }

  let rawScore = 0;
  const contributions: ScoreContribution[] = weighted.map(({ check, weight }) => {
    const max = (weight / totalWeight) * 100;
    const contribution = max * statusCredit(check.status);
    rawScore += contribution;
    return {
      checkId: check.id,
      weight,
      passed: check.status === 'pass',
      contribution: Math.round(contribution * 10) / 10,
    };
  });

  return {
    category,
    score: Math.round(rawScore),
    contributions,
  };
}

/** Bundle a category's checks + transparent score into an `EngineResult`. */
export function buildEngineResult(category: Category, weighted: WeightedCheck[]): EngineResult {
  return {
    category,
    checks: weighted.map((w) => w.check),
    score: scoreCategory(category, weighted),
  };
}

/**
 * Band a "lower is better" metric into a check status using "good" and
 * "needs-improvement" thresholds (e.g. Core Web Vitals).
 */
export function bandLowerIsBetter(
  value: number,
  good: number,
  needsImprovement: number,
): CheckStatus {
  if (value <= good) return 'pass';
  if (value <= needsImprovement) return 'warn';
  return 'fail';
}
