'use client';

import * as React from 'react';
import { AlertTriangle, ArrowRight, Globe, Loader2 } from 'lucide-react';

import { normalizeUrl } from '@/lib/utils';
import { Button } from '@/components/ui/button';

/**
 * URL input with inline validation. Normalises input (adds https://) before
 * handing a clean URL to the parent to run.
 */
export function UrlBar({
  defaultValue = '',
  onSubmit,
  pending,
}: {
  defaultValue?: string;
  onSubmit: (url: string) => void;
  pending: boolean;
}) {
  const [value, setValue] = React.useState(defaultValue);
  const [error, setError] = React.useState<string | null>(null);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalized = normalizeUrl(value);
    if (!normalized) {
      setError('Enter a valid URL, e.g. example.com');
      return;
    }
    setError(null);
    onSubmit(normalized);
  }

  return (
    <form onSubmit={handleSubmit} className="w-full">
      <div className="flex flex-col gap-2 sm:flex-row">
        <div className="relative flex-1">
          <Globe className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="text"
            inputMode="url"
            autoComplete="url"
            placeholder="example.com"
            aria-label="Website URL to test"
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? 'url-error' : undefined}
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              if (error) setError(null);
            }}
            disabled={pending}
            className="h-12 w-full rounded-md border border-input bg-popover pl-9 pr-4 font-mono text-sm text-foreground shadow-sm outline-none ring-offset-background placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-60"
          />
        </div>
        <Button
          type="submit"
          size="lg"
          className="h-12 w-full shrink-0 sm:w-auto"
          disabled={pending}
        >
          {pending ? (
            <>
              <Loader2 className="animate-spin" /> Running…
            </>
          ) : (
            <>
              Run tests <ArrowRight />
            </>
          )}
        </Button>
      </div>
      {error ? (
        <div
          id="url-error"
          role="alert"
          className="mt-2 flex items-center gap-2 rounded-md border border-severity-error/30 bg-severity-error/5 px-3 py-2 text-sm text-severity-error"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      ) : null}
    </form>
  );
}
