import type { Metadata } from 'next';

import { ComparisonView } from '@/components/comparison-view';

export const metadata: Metadata = {
  title: 'Compare',
  description:
    'Compare two runs of the same site (before/after), or pit your site against a competitor side-by-side.',
};

export default function ComparePage() {
  return (
    <div className="container max-w-4xl py-8 md:py-10">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">Compare</h1>
        <p className="mt-1 text-muted-foreground">
          See what changed between two runs of your site, or measure up against a competitor.
        </p>
      </header>
      <ComparisonView />
    </div>
  );
}
