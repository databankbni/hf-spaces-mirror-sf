'use client';

import * as React from 'react';
import { toast } from 'sonner';
import {
  Waypoints,
  Loader2,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  TriangleAlert,
} from 'lucide-react';

import type { Category, RunDevice } from '@/lib/testing/types';
import {
  runCrawlStream,
  CrawlError,
  type CrawlEvent,
  type CrawlPage,
} from '@/lib/client/crawl-stream';
import { scoreOf } from '@/lib/history';
import { cn, hostLabel, scoreBand } from '@/lib/utils';
import { Card } from '@/components/ui/card';
import { UrlBar } from '@/components/url-bar';
import { DeviceToggle } from '@/components/device-toggle';
import { ResultsDashboard } from '@/components/results-dashboard';

const BAND_COLOR: Record<string, string> = {
  good: 'text-severity-pass',
  'needs-work': 'text-severity-warning',
  poor: 'text-severity-error',
};
const CATEGORIES: { key: Category; label: string }[] = [
  { key: 'performance', label: 'Perf' },
  { key: 'accessibility', label: 'A11y' },
  { key: 'seo', label: 'SEO' },
];

function pathOf(url: string): string {
  try {
    const u = new URL(url);
    return (u.pathname || '/') + (u.search || '');
  } catch {
    return url;
  }
}

function Score({ value }: { value: number }) {
  return (
    <span className={cn('font-mono text-sm tabular-nums', BAND_COLOR[scoreBand(value)])}>
      {value}
    </span>
  );
}

export function CrawlRunner({ initialUrl = '' }: { initialUrl?: string }) {
  const [phase, setPhase] = React.useState<'idle' | 'running' | 'done' | 'error'>('idle');
  const [device, setDevice] = React.useState<RunDevice>('desktop');
  const [pages, setPages] = React.useState<CrawlPage[]>([]);
  const [progress, setProgress] = React.useState<{
    index: number;
    total: number;
    url: string;
  } | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [expanded, setExpanded] = React.useState<string | null>(null);
  const [skipped, setSkipped] = React.useState<{ url: string; message: string }[]>([]);

  const run = React.useCallback(
    async (url: string) => {
      setPhase('running');
      setPages([]);
      setError(null);
      setExpanded(null);
      setSkipped([]);
      setProgress({ index: 0, total: 5, url });
      try {
        await runCrawlStream(url, {
          device,
          maxPages: 5,
          onEvent: (event: CrawlEvent) => {
            if (event.type === 'page-start')
              setProgress({ index: event.index, total: event.total, url: event.url });
            else if (event.type === 'plan')
              setProgress((p) => (p ? { ...p, total: event.total } : p));
            else if (event.type === 'page-done')
              setPages((prev) => [...prev, { url: event.url, report: event.report }]);
            else if (event.type === 'page-error')
              setSkipped((prev) => [
                ...prev,
                { url: event.url, message: event.message ?? 'This page could not be tested.' },
              ]);
          },
        });
        setPhase('done');
        setProgress(null);
      } catch (err) {
        setError(
          err instanceof CrawlError ? err.message : 'Something went wrong crawling this site.',
        );
        setPhase('error');
        toast.error(err instanceof CrawlError ? err.message : 'Crawl failed.');
      }
    },
    [device],
  );

  const pending = phase === 'running';
  const host = pages[0] ? hostLabel(pages[0].url) : '';

  // Weakest page per category.
  const worst = CATEGORIES.map(({ key, label }) => {
    let min: { url: string; score: number } | null = null;
    for (const p of pages) {
      const s = scoreOf(p.report, key);
      if (!min || s < min.score) min = { url: p.url, score: s };
    }
    return { key, label, ...min };
  });

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div className="flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">Test as</span>
          <DeviceToggle value={device} onChange={setDevice} disabled={pending} />
        </div>
        <UrlBar defaultValue={initialUrl} onSubmit={run} pending={pending} />
        <p className="text-xs text-muted-foreground">
          Crawls the URL plus up to 4 of its internal pages and ranks the worst offenders.
        </p>
      </div>

      {phase === 'running' && progress ? (
        <Card className="flex items-center gap-3 p-4 text-sm">
          <Loader2 className="h-4 w-4 animate-spin text-primary" />
          <span>
            Crawling page <span className="font-mono">{progress.index + 1}</span> of{' '}
            <span className="font-mono">{progress.total}</span> —{' '}
            <span className="font-mono text-muted-foreground">{pathOf(progress.url)}</span>
          </span>
        </Card>
      ) : null}

      {phase === 'error' && error ? (
        <Card
          role="alert"
          className="flex flex-col items-start gap-3 border-severity-error/30 bg-severity-error/5 p-5"
        >
          <div className="flex items-center gap-2 font-medium text-severity-error">
            <AlertTriangle className="h-5 w-5" /> Couldn&apos;t crawl this site
          </div>
          <p className="text-sm text-muted-foreground">{error}</p>
        </Card>
      ) : null}

      {skipped.length > 0 ? (
        <Card className="flex flex-col gap-2 border-severity-warning/30 bg-severity-warning/5 p-4 text-sm">
          <div className="flex items-center gap-2 font-medium text-severity-warning">
            <TriangleAlert className="h-4 w-4" />
            {skipped.length} page{skipped.length > 1 ? 's' : ''} skipped
          </div>
          <ul className="space-y-1">
            {skipped.map((s) => (
              <li key={s.url} className="min-w-0 text-muted-foreground">
                <span className="font-mono text-xs">{pathOf(s.url)}</span> — {s.message}
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {pages.length > 0 ? (
        <div className="space-y-4">
          {/* Worst offenders */}
          {phase === 'done' && pages.length > 1 ? (
            <Card className="p-4">
              <div className="mb-2 flex items-center gap-2 text-sm font-medium">
                <TriangleAlert className="h-4 w-4 text-severity-warning" /> Weakest pages
              </div>
              <div className="grid gap-2 sm:grid-cols-3">
                {worst.map((w) => (
                  <div key={w.key} className="text-sm">
                    <span className="text-muted-foreground">{w.label}: </span>
                    {w.url ? (
                      <span className="font-mono">
                        {pathOf(w.url)} (<Score value={w.score ?? 0} />)
                      </span>
                    ) : (
                      '—'
                    )}
                  </div>
                ))}
              </div>
            </Card>
          ) : null}

          {/* Page table */}
          <Card className="overflow-hidden">
            <div className="grid grid-cols-[1fr_auto_auto_auto_auto] items-center gap-3 border-b border-border bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
              <span>{host ? `${host} — page` : 'Page'}</span>
              {CATEGORIES.map((c) => (
                <span key={c.key} className="w-8 text-center sm:w-10">
                  {c.label}
                </span>
              ))}
              <span className="w-5" />
            </div>
            {pages.map((page) => {
              const open = expanded === page.url;
              return (
                <div key={page.url}>
                  <button
                    type="button"
                    onClick={() => setExpanded(open ? null : page.url)}
                    className="grid min-h-11 w-full grid-cols-[1fr_auto_auto_auto_auto] items-center gap-3 border-b border-border px-4 py-3 text-left text-sm transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring focus-visible:ring-offset-2"
                  >
                    <span className="truncate font-mono text-xs">{pathOf(page.url)}</span>
                    {CATEGORIES.map((c) => (
                      <span key={c.key} className="w-8 text-center sm:w-10">
                        <Score value={scoreOf(page.report, c.key)} />
                      </span>
                    ))}
                    {open ? (
                      <ChevronDown className="h-4 w-4 text-muted-foreground" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-muted-foreground" />
                    )}
                  </button>
                  {open ? (
                    <div className="border-b border-border bg-muted/20 p-4">
                      <ResultsDashboard report={page.report} />
                    </div>
                  ) : null}
                </div>
              );
            })}
          </Card>
        </div>
      ) : phase === 'idle' ? (
        <Card className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
          <Waypoints className="h-7 w-7" />
          Enter a URL to crawl the site and compare its pages.
        </Card>
      ) : null}
    </div>
  );
}
