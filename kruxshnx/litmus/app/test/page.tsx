import type { Metadata } from 'next';

import { Workspace } from '@/components/workspace';

export const metadata: Metadata = {
  title: 'Test a website',
  description:
    'Run real performance, accessibility, and SEO checks on any URL — with a session video of exactly what happened.',
};

export default function TestPage({ searchParams }: { searchParams: { url?: string } }) {
  const url = typeof searchParams.url === 'string' ? searchParams.url : '';

  return (
    <div className="container max-w-5xl py-8 md:py-10">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">Test a website</h1>
        <p className="mt-1 text-muted-foreground">
          Paste a URL to run real headless-browser checks. No signup required.
        </p>
      </header>
      <Workspace initialUrl={url} />
    </div>
  );
}
