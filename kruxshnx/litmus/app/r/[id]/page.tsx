import type { Metadata } from 'next';
import { notFound } from 'next/navigation';

import { bumpViewCount, getSharedReport } from '@/lib/share-server';
import { hostLabel } from '@/lib/utils';
import { PublicReport } from '@/components/public-report';

export const dynamic = 'force-dynamic';

export async function generateMetadata({ params }: { params: { id: string } }): Promise<Metadata> {
  const shared = await getSharedReport(params.id);
  if (!shared) return { title: 'Report not found' };
  const host = hostLabel(shared.url);
  return {
    title: `${host} — audit report`,
    description: `A Litmus performance, accessibility & SEO audit of ${host}, with a session video.`,
    openGraph: {
      title: `${host} — Litmus audit`,
      description: `Performance, accessibility & SEO scores for ${host}.`,
      images: [{ url: `/r/${params.id}/og`, width: 1200, height: 630 }],
    },
    twitter: {
      card: 'summary_large_image',
      title: `${host} — Litmus audit`,
      description: `Performance, accessibility & SEO scores for ${host}.`,
      images: [`/r/${params.id}/og`],
    },
  };
}

export default async function ReportPage({ params }: { params: { id: string } }) {
  const shared = await getSharedReport(params.id);
  if (!shared) notFound();

  // Count this view (non-blocking, via the security-definer RPC).
  await bumpViewCount(params.id);

  return (
    <div className="container max-w-5xl py-8 md:py-10">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">
          {hostLabel(shared.url)}
        </h1>
        <p className="mt-1 text-muted-foreground">
          A read-only Litmus audit — performance, accessibility &amp; SEO, with a session video.
        </p>
      </header>
      <PublicReport report={shared.report} viewCount={shared.viewCount + 1} />
    </div>
  );
}
