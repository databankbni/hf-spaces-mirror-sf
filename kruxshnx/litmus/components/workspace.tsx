'use client';

import * as React from 'react';
import { FileSearch, Waypoints } from 'lucide-react';

import { cn } from '@/lib/utils';
import { TestRunner } from '@/components/test-runner';
import { CrawlRunner } from '@/components/crawl-runner';

const MODES = [
  { key: 'single', label: 'Single page', Icon: FileSearch },
  { key: 'crawl', label: 'Crawl site', Icon: Waypoints },
] as const;

/** Testing workspace: switch between a single-page audit and a multi-page crawl. */
export function Workspace({ initialUrl = '' }: { initialUrl?: string }) {
  const [mode, setMode] = React.useState<'single' | 'crawl'>('single');

  return (
    <div className="space-y-5">
      <div className="inline-flex rounded-md border border-border bg-card p-0.5">
        {MODES.map((m) => (
          <button
            key={m.key}
            type="button"
            onClick={() => setMode(m.key)}
            aria-pressed={mode === m.key}
            className={cn(
              'inline-flex min-h-11 items-center gap-1.5 rounded px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2',
              mode === m.key
                ? 'bg-primary/15 text-primary'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <m.Icon className="h-4 w-4" />
            {m.label}
          </button>
        ))}
      </div>

      {mode === 'single' ? (
        <TestRunner initialUrl={initialUrl} />
      ) : (
        <CrawlRunner initialUrl={initialUrl} />
      )}
    </div>
  );
}
