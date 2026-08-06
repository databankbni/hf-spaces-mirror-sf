import type { Metadata } from 'next';

import { HistoryView } from '@/components/history-view';

export const metadata: Metadata = {
  title: 'History',
  description: 'Your saved audit runs and score trends over time.',
};

export default function HistoryPage() {
  return (
    <div className="container max-w-4xl py-8 md:py-10">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">History</h1>
        <p className="mt-1 text-muted-foreground">
          Re-test a site over time and watch the scores trend. Each run is timestamped — live sites
          change, so scores vary between runs.
        </p>
      </header>
      <HistoryView />
    </div>
  );
}
