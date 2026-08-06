import { NextResponse } from 'next/server';
import type { User } from '@supabase/supabase-js';

import { createClient } from '@/lib/supabase/server';
import type { TestReport } from '@/lib/testing/types';
import { computeDelta, scoreOf, summaryFromReport, type SavedRunSummary } from '@/lib/history';
import { apiError, logError } from '@/lib/errors';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

// Infer the concrete client type (don't annotate SupabaseClient<Database> — its
// v2 generic signature won't match and collapses row types to `never`).
type ServerClient = NonNullable<ReturnType<typeof createClient>>;

async function resolveUser(): Promise<{ supabase: ServerClient | null; user: User | null }> {
  const supabase = createClient();
  if (!supabase) return { supabase: null, user: null };
  const {
    data: { user },
  } = await supabase.auth.getUser();
  return { supabase, user };
}

/**
 * List the signed-in user's saved runs (RLS-scoped, newest first), or — with
 * `?id=` — return one run's full report for comparison.
 */
export async function GET(request: Request): Promise<NextResponse> {
  const { supabase, user } = await resolveUser();
  if (!supabase) return apiError(503, 'supabase-unavailable', 'Sync is unavailable.');
  if (!user) return apiError(401, 'unauthorized', 'Sign in to view your saved history.');

  const id = new URL(request.url).searchParams.get('id');
  if (id) {
    const { data, error } = await supabase
      .from('runs')
      .select('results')
      .eq('id', id)
      .maybeSingle();
    if (error) {
      logError('api.runs.get', error);
      return apiError(500, 'internal', 'Could not load that run.');
    }
    if (!data) return apiError(404, 'not-found', 'Run not found.');
    return NextResponse.json({ report: data.results as TestReport });
  }

  const { data, error } = await supabase
    .from('runs')
    .select('id, url, tested_at, performance_score, accessibility_score, seo_score, video_url')
    .order('tested_at', { ascending: false })
    .limit(200);

  if (error) {
    logError('api.runs.list', error);
    return apiError(500, 'internal', 'Could not load your runs.');
  }

  const runs: SavedRunSummary[] = (data ?? []).map((r) => ({
    id: r.id,
    url: r.url,
    testedAt: new Date(r.tested_at).getTime(),
    performance: Number(r.performance_score ?? 0),
    accessibility: Number(r.accessibility_score ?? 0),
    seo: Number(r.seo_score ?? 0),
    videoUrl: r.video_url ?? undefined,
    source: 'remote',
  }));

  return NextResponse.json({ runs });
}

/** Save a completed run to the signed-in user's history; returns delta vs. the
 *  previous run of the same site. */
export async function POST(request: Request): Promise<NextResponse> {
  const { supabase, user } = await resolveUser();
  if (!supabase) return apiError(503, 'supabase-unavailable', 'Sync is unavailable.');
  if (!user) return apiError(401, 'unauthorized', 'Sign in to save runs.');

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return apiError(400, 'invalid-body', 'Request body must be valid JSON.');
  }

  const report = (body as { report?: TestReport }).report;
  const videoUrl = (body as { videoUrl?: string }).videoUrl;
  if (!report || !Array.isArray(report.scores) || typeof report.url !== 'string') {
    return apiError(400, 'invalid-report', 'Missing or malformed report.');
  }

  // Previous run of the same site (for the delta) — fetched before inserting.
  const { data: prevRows } = await supabase
    .from('runs')
    .select('performance_score, accessibility_score, seo_score')
    .eq('url', report.url)
    .order('tested_at', { ascending: false })
    .limit(1);

  const { data: inserted, error } = await supabase
    .from('runs')
    .insert({
      user_id: user.id,
      url: report.url,
      tested_at: new Date(report.testedAt).toISOString(),
      performance_score: scoreOf(report, 'performance'),
      accessibility_score: scoreOf(report, 'accessibility'),
      seo_score: scoreOf(report, 'seo'),
      results: report,
      video_url: videoUrl ?? null,
    })
    .select('id')
    .single();

  if (error || !inserted) {
    logError('api.runs.insert', error);
    return apiError(500, 'internal', 'Could not save this run.');
  }

  const summary = summaryFromReport(inserted.id, report, 'remote', videoUrl);
  const prevRow = prevRows?.[0];
  const previous = prevRow
    ? {
        performance: Number(prevRow.performance_score ?? 0),
        accessibility: Number(prevRow.accessibility_score ?? 0),
        seo: Number(prevRow.seo_score ?? 0),
      }
    : undefined;

  return NextResponse.json({ id: inserted.id, summary, delta: computeDelta(summary, previous) });
}

/** Delete one of the signed-in user's runs (RLS enforces ownership). */
export async function DELETE(request: Request): Promise<NextResponse> {
  const { supabase, user } = await resolveUser();
  if (!supabase) return apiError(503, 'supabase-unavailable', 'Sync is unavailable.');
  if (!user) return apiError(401, 'unauthorized', 'Sign in to manage your runs.');

  const id = new URL(request.url).searchParams.get('id');
  if (!id) return apiError(400, 'missing-id', 'Missing run id.');

  const { error } = await supabase.from('runs').delete().eq('id', id);
  if (error) {
    logError('api.runs.delete', error);
    return apiError(500, 'internal', 'Could not delete this run.');
  }
  return NextResponse.json({ ok: true });
}
