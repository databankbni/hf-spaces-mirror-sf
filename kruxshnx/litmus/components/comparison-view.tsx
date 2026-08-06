'use client';

import * as React from 'react';
import {
  ArrowRight,
  ArrowUpRight,
  ArrowDownRight,
  Minus,
  Loader2,
  GitCompare,
  Swords,
  Trophy,
  AlertTriangle,
} from 'lucide-react';
import { toast } from 'sonner';

import type { Category, CheckStatus, TestReport } from '@/lib/testing/types';
import { createClient } from '@/lib/supabase/client';
import { getLocalRun, getLocalRuns } from '@/lib/local-store';
import type { SavedRunSummary } from '@/lib/history';
import { diffReports, type DiffChange } from '@/lib/compare';
import { runTestStream, TestRunError, type RunResult } from '@/lib/client/run-stream';
import { cn, hostLabel, normalizeUrl, scoreBand } from '@/lib/utils';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import { ScoreGauge } from '@/components/score-gauge';

const BAND_COLOR: Record<string, string> = {
  good: 'text-severity-pass',
  'needs-work': 'text-severity-warning',
  poor: 'text-severity-error',
};

const STATUS_DOT: Record<CheckStatus, string> = {
  pass: 'bg-severity-pass',
  warn: 'bg-severity-warning',
  fail: 'bg-severity-error',
};

const CHANGE_META: Record<DiffChange, { label: string; className: string }> = {
  improved: { label: 'Improved', className: 'text-severity-pass' },
  regressed: { label: 'Regressed', className: 'text-severity-error' },
  unchanged: { label: 'Unchanged', className: 'text-muted-foreground' },
  added: { label: 'New', className: 'text-severity-info' },
  removed: { label: 'Removed', className: 'text-muted-foreground' },
};

function runLabel(run: SavedRunSummary): string {
  return `${hostLabel(run.url)} · ${new Date(run.testedAt).toLocaleString()} (P${run.performance}/A${run.accessibility}/S${run.seo})`;
}

async function loadReport(run: SavedRunSummary): Promise<TestReport | null> {
  if (run.source === 'local') return getLocalRun(run.id) ?? null;
  try {
    const res = await fetch(`/api/runs?id=${encodeURIComponent(run.id)}`);
    if (res.ok) {
      const json = (await res.json()) as { report: TestReport };
      return json.report;
    }
  } catch {
    /* ignore */
  }
  return null;
}

function DeltaArrow({ value }: { value: number }) {
  if (value === 0) return <Minus className="h-3.5 w-3.5 text-muted-foreground" />;
  return value > 0 ? (
    <ArrowUpRight className="h-3.5 w-3.5 text-severity-pass" />
  ) : (
    <ArrowDownRight className="h-3.5 w-3.5 text-severity-error" />
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Before / after
// ─────────────────────────────────────────────────────────────────────────────

function BeforeAfter({ runs }: { runs: SavedRunSummary[] }) {
  const [beforeId, setBeforeId] = React.useState<string>(runs[1]?.id ?? '');
  const [afterId, setAfterId] = React.useState<string>(runs[0]?.id ?? '');
  const [pair, setPair] = React.useState<{ before: TestReport; after: TestReport } | null>(null);
  const [loading, setLoading] = React.useState(false);

  React.useEffect(() => {
    const before = runs.find((r) => r.id === beforeId);
    const after = runs.find((r) => r.id === afterId);
    if (!before || !after || before.id === after.id) {
      setPair(null);
      return;
    }
    let active = true;
    setLoading(true);
    void Promise.all([loadReport(before), loadReport(after)]).then(([b, a]) => {
      if (!active) return;
      setPair(b && a ? { before: b, after: a } : null);
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [beforeId, afterId, runs]);

  const diff = pair ? diffReports(pair.before, pair.after) : null;

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm">
          <span className="mb-1 block text-muted-foreground">Before</span>
          <select
            value={beforeId}
            onChange={(e) => setBeforeId(e.target.value)}
            className="h-10 w-full rounded-md border border-input bg-popover px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {runLabel(r)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-muted-foreground">After</span>
          <select
            value={afterId}
            onChange={(e) => setAfterId(e.target.value)}
            className="h-10 w-full rounded-md border border-input bg-popover px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {runLabel(r)}
              </option>
            ))}
          </select>
        </label>
      </div>

      {loading ? <Skeleton className="h-40 w-full" /> : null}

      {!loading && beforeId === afterId ? (
        <Card className="p-5 text-sm text-muted-foreground">
          Pick two different runs to compare.
        </Card>
      ) : null}

      {!loading && diff ? (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-3">
            {diff.categories.map((c) => (
              <Card key={c.category} className="p-4">
                <div className="text-xs capitalize text-muted-foreground">{c.category}</div>
                <div className="mt-1 flex items-center gap-2 font-mono text-lg tabular-nums">
                  <span className={BAND_COLOR[scoreBand(c.before)]}>{c.before}</span>
                  <ArrowRight className="h-4 w-4 text-muted-foreground" />
                  <span className={BAND_COLOR[scoreBand(c.after)]}>{c.after}</span>
                  <span
                    className={cn(
                      'ml-auto inline-flex items-center text-sm font-medium',
                      c.delta > 0
                        ? 'text-severity-pass'
                        : c.delta < 0
                          ? 'text-severity-error'
                          : 'text-muted-foreground',
                    )}
                  >
                    <DeltaArrow value={c.delta} />
                    {c.delta > 0 ? '+' : ''}
                    {c.delta}
                  </span>
                </div>
              </Card>
            ))}
          </div>

          <div className="flex gap-4 text-sm">
            <span className="text-severity-pass">▲ {diff.improvedCount} improved</span>
            <span className="text-severity-error">▼ {diff.regressedCount} regressed</span>
          </div>

          <Card className="overflow-hidden">
            {diff.checks.map((check) => (
              <div
                key={check.id}
                className="flex items-center gap-3 border-b border-border px-4 py-2.5 text-sm last:border-b-0"
              >
                <span className="min-w-0 flex-1 truncate">{check.title}</span>
                <div className="flex items-center gap-1.5">
                  {check.before ? (
                    <span className={cn('h-2 w-2 rounded-full', STATUS_DOT[check.before])} />
                  ) : (
                    <span className="text-xs text-muted-foreground">—</span>
                  )}
                  <ArrowRight className="h-3 w-3 text-muted-foreground" />
                  {check.after ? (
                    <span className={cn('h-2 w-2 rounded-full', STATUS_DOT[check.after])} />
                  ) : (
                    <span className="text-xs text-muted-foreground">—</span>
                  )}
                </div>
                <span
                  className={cn(
                    'w-24 shrink-0 text-right text-xs font-medium',
                    CHANGE_META[check.change].className,
                  )}
                >
                  {CHANGE_META[check.change].label}
                </span>
              </div>
            ))}
          </Card>
        </div>
      ) : null}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Competitor
// ─────────────────────────────────────────────────────────────────────────────

type SideState = { phase: 'idle' | 'running' | 'done' | 'error'; result: RunResult | null };

function Scorecard({ report }: { report: TestReport }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-2">
      {(['performance', 'accessibility', 'seo'] as Category[]).map((cat) => {
        const score = report.scores.find((s) => s.category === cat)?.score ?? 0;
        return <ScoreGauge key={cat} score={score} label={cat} size={104} />;
      })}
    </div>
  );
}

function Competitor() {
  const [urlA, setUrlA] = React.useState('');
  const [urlB, setUrlB] = React.useState('');
  const [a, setA] = React.useState<SideState>({ phase: 'idle', result: null });
  const [b, setB] = React.useState<SideState>({ phase: 'idle', result: null });

  const running = a.phase === 'running' || b.phase === 'running';

  async function compare() {
    const na = normalizeUrl(urlA);
    const nb = normalizeUrl(urlB);
    if (!na || !nb) {
      toast.error('Enter two valid URLs to compare.');
      return;
    }
    setA({ phase: 'running', result: null });
    setB({ phase: 'running', result: null });
    const run = (url: string, set: React.Dispatch<React.SetStateAction<SideState>>) =>
      runTestStream(url)
        .then((result) => set({ phase: 'done', result }))
        .catch((err) => {
          set({ phase: 'error', result: null });
          toast.error(err instanceof TestRunError ? err.message : 'A run failed.');
        });
    await Promise.all([run(na, setA), run(nb, setB)]);
  }

  const sides: { url: string; setUrl: (v: string) => void; state: SideState; label: string }[] = [
    { url: urlA, setUrl: setUrlA, state: a, label: 'Your site' },
    { url: urlB, setUrl: setUrlB, state: b, label: 'Competitor' },
  ];

  const winner = (cat: Category): 'a' | 'b' | null => {
    if (a.phase !== 'done' || b.phase !== 'done' || !a.result || !b.result) return null;
    const sa = a.result.report.scores.find((s) => s.category === cat)?.score ?? 0;
    const sb = b.result.report.scores.find((s) => s.category === cat)?.score ?? 0;
    return sa === sb ? null : sa > sb ? 'a' : 'b';
  };

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2">
        {sides.map((s, i) => (
          <Input
            key={i}
            placeholder={i === 0 ? 'your-site.com' : 'competitor.com'}
            aria-label={s.label}
            value={s.url}
            onChange={(e) => s.setUrl(e.target.value)}
            disabled={running}
            className="font-mono"
          />
        ))}
      </div>
      <Button onClick={compare} disabled={running}>
        {running ? <Loader2 className="animate-spin" /> : <Swords />}
        Compare sites
      </Button>

      {a.phase !== 'idle' || b.phase !== 'idle' ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {sides.map((s, i) => (
            <Card key={i} className="p-5">
              <div className="mb-3 flex items-center gap-2">
                <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                  {s.label}
                </span>
                {s.state.result ? (
                  <span className="truncate font-mono text-sm">
                    {hostLabel(s.state.result.report.url)}
                  </span>
                ) : null}
              </div>
              {s.state.phase === 'running' ? (
                <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Testing…
                </div>
              ) : null}
              {s.state.phase === 'error' ? (
                <div
                  role="alert"
                  className="flex h-32 items-center justify-center gap-2 text-sm text-severity-error"
                >
                  <AlertTriangle className="h-4 w-4" /> Couldn&apos;t test this URL
                </div>
              ) : null}
              {s.state.phase === 'done' && s.state.result ? (
                <Scorecard report={s.state.result.report} />
              ) : null}
            </Card>
          ))}
        </div>
      ) : null}

      {a.phase === 'done' && b.phase === 'done' ? (
        <Card className="p-4">
          <div className="mb-2 text-sm font-medium">Category winners</div>
          <div className="grid grid-cols-1 gap-1.5 text-sm sm:grid-cols-3 sm:gap-2">
            {(['performance', 'accessibility', 'seo'] as Category[]).map((cat) => {
              const w = winner(cat);
              return (
                <div key={cat} className="flex min-w-0 items-center gap-1.5">
                  <span className="shrink-0 capitalize text-muted-foreground">{cat}:</span>
                  {w ? (
                    <span className="inline-flex min-w-0 items-center gap-1 font-medium text-primary">
                      <Trophy className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{w === 'a' ? 'You' : 'Competitor'}</span>
                    </span>
                  ) : (
                    <span className="text-muted-foreground">Tie</span>
                  )}
                </div>
              );
            })}
          </div>
        </Card>
      ) : null}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────

export function ComparisonView() {
  const [tab, setTab] = React.useState<'runs' | 'sites'>('runs');
  const [runs, setRuns] = React.useState<SavedRunSummary[] | null>(null);

  React.useEffect(() => {
    void (async () => {
      const supabase = createClient();
      if (supabase) {
        const {
          data: { user },
        } = await supabase.auth.getUser();
        if (user) {
          try {
            const res = await fetch('/api/runs');
            if (res.ok) {
              const json = (await res.json()) as { runs: SavedRunSummary[] };
              setRuns(json.runs);
              return;
            }
          } catch {
            /* fall back to local */
          }
        }
      }
      setRuns(getLocalRuns());
    })();
  }, []);

  const tabs = [
    { key: 'runs', label: 'Before / after', Icon: GitCompare },
    { key: 'sites', label: 'Competitor', Icon: Swords },
  ] as const;

  return (
    <div className="space-y-6">
      <div className="inline-flex rounded-md border border-border bg-card p-0.5">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            aria-pressed={tab === t.key}
            className={cn(
              'inline-flex min-h-11 items-center gap-1.5 rounded px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2',
              tab === t.key
                ? 'bg-primary/15 text-primary'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <t.Icon className="h-4 w-4" />
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'runs' ? (
        runs === null ? (
          <Skeleton className="h-40 w-full" />
        ) : runs.length < 2 ? (
          <Card className="p-6 text-sm text-muted-foreground">
            You need at least two saved runs to compare. Run a site a couple of times from the{' '}
            <a href="/test" className="text-primary hover:underline">
              testing workspace
            </a>
            .
          </Card>
        ) : (
          <BeforeAfter runs={runs} />
        )
      ) : (
        <Competitor />
      )}
    </div>
  );
}
