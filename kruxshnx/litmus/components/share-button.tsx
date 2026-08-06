'use client';

import * as React from 'react';
import { toast } from 'sonner';
import { Check, Loader2, Share2 } from 'lucide-react';

import type { TestReport } from '@/lib/testing/types';
import { Button } from '@/components/ui/button';

/**
 * Snapshot the current report into a public /r/{id} link and copy it to the
 * clipboard. Works anonymously.
 */
export function ShareButton({ report }: { report: TestReport }) {
  const [state, setState] = React.useState<'idle' | 'sharing' | 'done'>('idle');

  async function share() {
    setState('sharing');
    try {
      const res = await fetch('/api/share', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ report }),
      });
      if (!res.ok) {
        const json = (await res.json().catch(() => ({}))) as { error?: string };
        throw new Error(json.error ?? 'Could not create a share link.');
      }
      const { path } = (await res.json()) as { path: string };
      const url = `${window.location.origin}${path}`;
      try {
        await navigator.clipboard.writeText(url);
      } catch {
        /* clipboard may be blocked — the toast still shows the link */
      }
      setState('done');
      toast.success('Share link copied to clipboard', { description: url });
      window.setTimeout(() => setState('idle'), 2500);
    } catch (error) {
      setState('idle');
      toast.error(error instanceof Error ? error.message : 'Could not create a share link.');
    }
  }

  return (
    <Button variant="outline" size="sm" onClick={share} disabled={state === 'sharing'}>
      {state === 'sharing' ? (
        <Loader2 className="animate-spin" />
      ) : state === 'done' ? (
        <Check />
      ) : (
        <Share2 />
      )}
      {state === 'done' ? 'Link copied' : 'Share'}
    </Button>
  );
}
