'use client';

import {
  Activity,
  Accessibility,
  Search,
  Clock,
  ExternalLink,
  Monitor,
  Smartphone,
} from 'lucide-react';

import type { Category, CategoryScore, CheckResult, TestReport } from '@/lib/testing/types';
import { cn, formatMs, hostLabel } from '@/lib/utils';
import { Card } from '@/components/ui/card';
import { CheckResultRow } from '@/components/check-result';
import { ScoreGauge } from '@/components/score-gauge';

const CATEGORY_META: Record<Category, { label: string; Icon: typeof Activity }> = {
  performance: { label: 'Performance', Icon: Activity },
  accessibility: { label: 'Accessibility', Icon: Accessibility },
  seo: { label: 'SEO & best practices', Icon: Search },
};

const ORDER: Category[] = ['performance', 'accessibility', 'seo'];

function ContributionBreakdown({
  score,
  titles,
}: {
  score: CategoryScore;
  titles: Map<string, string>;
}) {
  const max = Math.max(...score.contributions.map((c) => c.weight), 1);
  return (
    <ul className="w-full space-y-1.5">
      {score.contributions.map((c) => (
        <li key={c.checkId} className="flex items-center gap-2 text-xs">
          <span
            className={cn(
              'h-1.5 w-1.5 shrink-0 rounded-full',
              c.passed
                ? 'bg-severity-pass'
                : c.contribution > 0
                  ? 'bg-severity-warning'
                  : 'bg-severity-error',
            )}
            aria-hidden="true"
          />
          <span className="min-w-0 flex-1 truncate text-muted-foreground">
            {titles.get(c.checkId) ?? c.checkId}
          </span>
          <span className="h-1 w-10 overflow-hidden rounded-full bg-border" aria-hidden="true">
            <span
              className="block h-full bg-primary/70"
              style={{ width: `${(c.weight / max) * 100}%` }}
            />
          </span>
          <span className="w-10 shrink-0 text-right font-mono tabular-nums text-foreground">
            +{c.contribution.toFixed(1)}
          </span>
        </li>
      ))}
    </ul>
  );
}

/**
 * The results centrepiece: three transparent score gauges with their
 * contribution breakdowns (showing *why* each score is what it is), then the
 * full list of explained checks grouped by category.
 */
export function ResultsDashboard({
  report,
  onWatch,
  videoSlot,
}: {
  report: TestReport;
  onWatch?: (timestampMs: number) => void;
  /** When provided, the check list and this node sit side-by-side (sticky). */
  videoSlot?: React.ReactNode;
}) {
  const titles = new Map<string, string>(report.checks.map((c) => [c.id, c.title]));
  const checksByCategory = new Map<Category, CheckResult[]>();
  for (const check of report.checks) {
    const list = checksByCategory.get(check.category) ?? [];
    list.push(check);
    checksByCategory.set(check.category, list);
  }
  const scoreByCategory = new Map<Category, CategoryScore>(
    report.scores.map((s) => [s.category, s]),
  );

  const checksList = ORDER.map((category) => {
    const checks = checksByCategory.get(category) ?? [];
    const { label, Icon } = CATEGORY_META[category];
    const score = scoreByCategory.get(category);
    return (
      <Card key={category} className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-border bg-muted/30 px-4 py-3">
          <div className="flex items-center gap-2 font-medium">
            <Icon className="h-4 w-4 text-primary" />
            {label}
          </div>
          <span className="font-mono text-sm tabular-nums text-muted-foreground">
            {score ? `${score.score}/100` : '—'}
          </span>
        </div>
        <div className="px-4">
          {checks.map((check) => (
            <CheckResultRow key={check.id} check={check} onWatch={onWatch} />
          ))}
        </div>
      </Card>
    );
  });

  return (
    <div className="space-y-6">
      {/* Meta header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 text-sm">
        <div className="min-w-0">
          <div className="flex items-center gap-2 font-medium">
            <span className="truncate">{hostLabel(report.url)}</span>
            <a
              href={report.meta.finalUrl}
              target="_blank"
              rel="noreferrer"
              className="text-primary hover:underline"
              aria-label="Open tested URL"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>
          <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1 rounded bg-muted px-1.5 py-0.5 not-italic text-foreground">
              {report.meta.device === 'mobile' ? (
                <Smartphone className="h-3 w-3" />
              ) : (
                <Monitor className="h-3 w-3" />
              )}
              {report.meta.device === 'mobile' ? 'Mobile' : 'Desktop'}
            </span>
            HTTP {report.meta.statusCode} · {formatMs(report.meta.durationMs)}
          </div>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Clock className="h-3.5 w-3.5" />
          <span
            suppressHydrationWarning
            title="Live sites change between runs, so scores can vary — that's why runs are timestamped."
          >
            {new Date(report.testedAt).toLocaleString()}
          </span>
        </div>
      </div>

      {/* Gauges + contribution breakdowns */}
      <div className="grid gap-4 md:grid-cols-3">
        {ORDER.map((category) => {
          const score = scoreByCategory.get(category);
          if (!score) return null;
          return (
            <Card key={category} className="flex flex-col items-center gap-4 p-5">
              <ScoreGauge score={score.score} label={CATEGORY_META[category].label} />
              <ContributionBreakdown score={score} titles={titles} />
            </Card>
          );
        })}
      </div>

      {/* Grouped check list (left) + optional sticky video (right) */}
      {videoSlot ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="min-w-0 space-y-4">{checksList}</div>
          <div className="lg:sticky lg:top-20 lg:self-start">{videoSlot}</div>
        </div>
      ) : (
        <div className="space-y-4">{checksList}</div>
      )}
    </div>
  );
}
