'use client';

import * as React from 'react';
import { useRouter } from 'next/navigation';
import { ArrowRight, Loader2 } from 'lucide-react';

import { Button } from '@/components/ui/button';

/**
 * Hero URL entry — the primary action on the landing page. On submit it routes
 * to the testing workspace with the URL pre-filled. Lightweight client-side
 * normalisation only; the real validation + run happen in the workspace.
 */
export function HeroUrlForm() {
  const router = useRouter();
  const [value, setValue] = React.useState('');
  const [pending, setPending] = React.useState(false);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = value.trim();
    if (!trimmed) return;
    const withScheme = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
    setPending(true);
    router.push(`/test?url=${encodeURIComponent(withScheme)}`);
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex w-full max-w-xl flex-col gap-2 sm:flex-row"
      aria-label="Test a website"
    >
      <label htmlFor="hero-url" className="sr-only">
        Website URL
      </label>
      <input
        id="hero-url"
        type="text"
        inputMode="url"
        autoComplete="url"
        placeholder="example.com"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        className="h-12 flex-1 rounded-md border border-input bg-popover px-4 font-mono text-sm text-foreground shadow-sm outline-none ring-offset-background placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
      />
      <Button type="submit" size="lg" className="h-12 w-full shrink-0 sm:w-auto" disabled={pending}>
        {pending ? (
          <Loader2 className="animate-spin" />
        ) : (
          <>
            Run tests <ArrowRight />
          </>
        )}
      </Button>
    </form>
  );
}
