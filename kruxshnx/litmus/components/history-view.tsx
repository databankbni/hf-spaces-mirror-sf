'use client';

import * as React from 'react';
import Link from 'next/link';
import { toast } from 'sonner';
import {
  ArrowDownRight,
  ArrowUpRight,
  Minus,
  Trash2,
  Video,
  History as HistoryIcon,
} from 'lucide-react';

import { createClient } from '@/lib/supabase/client';
import { deleteLocalRun, getLocalRuns } from '@/lib/local-store';
import { computeDelta, type SavedRunSummary } from '@/lib/history';
import { cn, hostLabel, scoreBand } from '@/lib/utils';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { TrendChart } from '@/components/trend-chart';

const BAND_COLOR: Record<string, string> = {
  good: 'text-severity-pass',
  'needs-work': 'text-severity-warning',
  poor: 'text-severity-error',
};

function DeltaBadge({ value }: { value: number }) {
  if (value === 0) {
    return (
      <span className="inline-flex items-center text-xs text-muted-foreground">
        <Minus className="h-3 w-3" />0
      </span>
    );
  }
  const up = value > 0;
  return (
    <span
      className={cn(
        'inline-flex items-center text-xs font-medium',
        up ? 'text-severity-pass' : 'text-severity-error',
      )}
    >
      {up ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
      {up ? '+' : ''}
      {value}
    </span>
  );
}

function ScoreCell({ value, delta }: { value: number; delta: number | null }) {
  return (
    <div className="flex items-center gap-1.5">
      <span className={cn('font-mono text-sm tabular-nums', BAND_COLOR[scoreBand(value)])}>
        {value}
      </span>
      {delta !== null ? <DeltaBadge value={delta} /> : null}
    </div>
  );
}

export function HistoryView() {
  const [runs, setRuns] = React.useState<SavedRunSummary[] | null>(null);
  const [authed, setAuthed] = React.useState(false);
  const [selectedUrl, setSelectedUrl] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    const supabase = createClient();
    if (supabase) {
      const {
        data: { user },
      } = await supabase.auth.getUser();
      if (user) {
        setAuthed(true);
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
    setAuthed(false);
    setRuns(getLocalRuns());
  }, []);

  React.useEffect(() => {
    void load();
  }, [load]);

  // Group + default the selected site to the most-tested one.
  const sites = React.useMemo(() => {
    const counts = new Map<string, number>();
    for (const r of runs ?? []) counts.set(r.url, (counts.get(r.url) ?? 0) + 1);
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([url, count]) => ({ url, count }));
  }, [runs]);

  React.useEffect(() => {
    if (selectedUrl === null && sites.length > 0) setSelectedUrl(sites[0]?.url ?? null);
  }, [sites, selectedUrl]);

  async function handleDelete(id: string) {
    if (authed) {
      try {
        await fetch(`/api/runs?id=${encodeURIComponent(id)}`, { method: 'DELETE' });
      } catch {
        toast.error('Could not delete that run.');
        return;
      }
    } else {
      deleteLocalRun(id);
    }
    toast.success('Run deleted');
    void load();
  }

  if (runs === null) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-64 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (runs.length === 0) {
    return (
      <Card className="flex flex-col items-center gap-3 p-10 text-center">
        <HistoryIcon className="h-8 w-8 text-muted-foreground" />
        <p className="text-muted-foreground">No saved runs yet.</p>
        <Button asChild>
          <Link href="/test">Run your first test</Link>
        </Button>
      </Card>
    );
  }

  const siteRuns = runs
    .filter((r) => r.url === selectedUrl)
    .sort((a, b) => b.testedAt - a.testedAt);
  const chronological = [...siteRuns].sort((a, b) => a.testedAt - b.testedAt);

  return (
    <div className="space-y-6">
      <div
        className={cn(
          'rounded-md border px-4 py-2 text-sm',
          authed
            ? 'border-severity-pass/30 bg-severity-pass/5 text-muted-foreground'
            : 'border-border bg-muted/40 text-muted-foreground',
        )}
      >
        {authed ? (
          'Synced to your account.'
        ) : (
          <>
            Saved locally on this device.{' '}
            <Link href="/login" className="font-medium text-primary hover:underline">
              Sign in
            </Link>{' '}
            to sync across devices.
          </>
        )}
      </div>

      {sites.length > 1 ? (
        <div className="flex flex-wrap gap-2">
          {sites.map((s) => (
            <button
              key={s.url}
              type="button"
              onClick={() => setSelectedUrl(s.url)}
              className={cn(
                'min-h-11 rounded-md border px-3 py-1.5 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2',
                s.url === selectedUrl
                  ? 'border-primary bg-primary/10 text-foreground'
                  : 'border-border text-muted-foreground hover:bg-accent',
              )}
            >
              {hostLabel(s.url)}{' '}
              <span className="font-mono text-xs text-muted-foreground">({s.count})</span>
            </button>
          ))}
        </div>
      ) : null}

      {chronological.length >= 2 ? (
        <Card className="p-5">
          <h2 className="mb-4 text-sm font-medium">
            Trend for <span className="font-mono">{hostLabel(selectedUrl ?? '')}</span>
          </h2>
          <TrendChart runs={chronological} />
        </Card>
      ) : (
        <Card className="p-5 text-sm text-muted-foreground">
          Run <span className="font-mono">{hostLabel(selectedUrl ?? '')}</span> again to see a trend
          over time.
        </Card>
      )}

      <Card className="overflow-hidden">
        <div className="grid grid-cols-[1fr_auto_auto_auto_auto] items-center gap-3 border-b border-border bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
          <span>When</span>
          <span className="text-center">Perf</span>
          <span className="text-center">A11y</span>
          <span className="text-center">SEO</span>
          <span />
        </div>
        {siteRuns.map((run, i) => {
          const older = siteRuns[i + 1];
          const delta = computeDelta(run, older);
          return (
            <div
              key={run.id}
              className="grid grid-cols-[1fr_auto_auto_auto_auto] items-center gap-3 border-b border-border px-4 py-3 text-sm last:border-b-0"
            >
              <div className="flex items-center gap-2">
                <span>{new Date(run.testedAt).toLocaleString()}</span>
                {run.videoUrl ? (
                  <Video className="h-3.5 w-3.5 text-primary" aria-label="Has session video" />
                ) : null}
              </div>
              <ScoreCell value={run.performance} delta={delta?.performance ?? null} />
              <ScoreCell value={run.accessibility} delta={delta?.accessibility ?? null} />
              <ScoreCell value={run.seo} delta={delta?.seo ?? null} />
              <Button
                variant="ghost"
                size="icon"
                aria-label="Delete run"
                onClick={() => handleDelete(run.id)}
              >
                <Trash2 className="h-4 w-4 text-muted-foreground" />
              </Button>
            </div>
          );
        })}
      </Card>
    </div>
  );
}
