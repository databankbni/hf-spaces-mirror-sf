'use client';

import { Monitor, Smartphone } from 'lucide-react';

import type { RunDevice } from '@/lib/testing/types';
import { cn } from '@/lib/utils';

/**
 * Live preview of what the headless test browser is actually rendering, fed by
 * real JPEG frames streamed over CDP screencast during the run. Framed as a
 * phone for mobile runs, a browser pane for desktop.
 */
export function LivePreview({
  frameUrl,
  device,
  caption,
}: {
  frameUrl: string | null;
  device: RunDevice;
  caption?: string;
}) {
  const isMobile = device === 'mobile';

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-card">
      <div className="flex items-center justify-between border-b border-border px-4 py-2">
        <div className="flex items-center gap-2 text-sm font-medium">
          {isMobile ? (
            <Smartphone className="h-4 w-4 text-primary" />
          ) : (
            <Monitor className="h-4 w-4 text-primary" />
          )}
          Live preview
        </div>
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-severity-error">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-severity-error opacity-70" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-severity-error" />
          </span>
          LIVE
        </span>
      </div>

      <div className="flex items-center justify-center bg-black/90 p-3">
        <div
          className={cn(
            'relative overflow-hidden bg-neutral-900',
            isMobile
              ? 'aspect-[393/851] w-[min(232px,60vw)] rounded-[1.6rem] border-4 border-neutral-800'
              : 'aspect-[1366/768] max-h-[50vh] w-full rounded-md border border-neutral-800',
          )}
        >
          {frameUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={frameUrl}
              alt="Live preview of the page being tested"
              className="h-full w-full object-cover object-top"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center px-4 text-center text-xs text-neutral-500">
              <span className="animate-pulse">Connecting to the test browser…</span>
            </div>
          )}
        </div>
      </div>

      {caption ? <p className="px-4 py-2 text-xs text-muted-foreground">{caption}</p> : null}
    </div>
  );
}
