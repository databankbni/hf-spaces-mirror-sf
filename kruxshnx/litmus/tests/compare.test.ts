import { describe, expect, it } from 'vitest';

import type { CheckResult, CheckStatus, TestReport } from '@/lib/testing/types';
import { diffReports } from '@/lib/compare';

function check(id: string, status: CheckStatus): CheckResult {
  return {
    id,
    category: 'performance',
    status,
    severity: status === 'pass' ? 'info' : 'error',
    title: id,
    explanation: '',
  };
}

function report(scores: [number, number, number], checks: CheckResult[]): TestReport {
  return {
    url: 'https://a.com/',
    testedAt: 0,
    scores: [
      { category: 'performance', score: scores[0], contributions: [] },
      { category: 'accessibility', score: scores[1], contributions: [] },
      { category: 'seo', score: scores[2], contributions: [] },
    ],
    checks,
    meta: { finalUrl: 'https://a.com/', statusCode: 200, durationMs: 1000, device: 'desktop' },
  };
}

describe('diffReports', () => {
  it('computes category deltas', () => {
    const diff = diffReports(report([60, 70, 80], []), report([81, 70, 75], []));
    const perf = diff.categories.find((c) => c.category === 'performance');
    const seo = diff.categories.find((c) => c.category === 'seo');
    expect(perf).toMatchObject({ before: 60, after: 81, delta: 21 });
    expect(seo?.delta).toBe(-5);
  });

  it('classifies improved, regressed, and unchanged checks', () => {
    const before = report([0, 0, 0], [check('x', 'fail'), check('y', 'pass'), check('z', 'warn')]);
    const after = report([0, 0, 0], [check('x', 'pass'), check('y', 'fail'), check('z', 'warn')]);
    const diff = diffReports(before, after);
    const byId = new Map(diff.checks.map((c) => [c.id, c.change]));
    expect(byId.get('x')).toBe('improved');
    expect(byId.get('y')).toBe('regressed');
    expect(byId.get('z')).toBe('unchanged');
    expect(diff.improvedCount).toBe(1);
    expect(diff.regressedCount).toBe(1);
  });

  it('marks added and removed checks', () => {
    const diff = diffReports(
      report([0, 0, 0], [check('old', 'pass')]),
      report([0, 0, 0], [check('new', 'pass')]),
    );
    const byId = new Map(diff.checks.map((c) => [c.id, c.change]));
    expect(byId.get('old')).toBe('removed');
    expect(byId.get('new')).toBe('added');
  });

  it('sorts regressions first', () => {
    const before = report([0, 0, 0], [check('a', 'pass'), check('b', 'pass')]);
    const after = report([0, 0, 0], [check('a', 'pass'), check('b', 'fail')]);
    const diff = diffReports(before, after);
    expect(diff.checks[0]?.id).toBe('b');
    expect(diff.checks[0]?.change).toBe('regressed');
  });
});
