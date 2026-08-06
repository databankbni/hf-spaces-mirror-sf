import 'server-only';

import { createClient } from '@/lib/supabase/server';
import type { TestReport } from '@/lib/testing/types';

export interface SharedReport {
  id: string;
  report: TestReport;
  url: string;
  videoUrl: string | null;
  viewCount: number;
}

/** Fetch a public shared report by id (RLS allows public read). */
export async function getSharedReport(id: string): Promise<SharedReport | null> {
  const supabase = createClient();
  if (!supabase) return null;
  const { data } = await supabase
    .from('shared_reports')
    .select('id, report, url, video_url, view_count')
    .eq('id', id)
    .maybeSingle();
  if (!data) return null;
  return {
    id: data.id,
    report: data.report as TestReport,
    url: data.url,
    videoUrl: data.video_url,
    viewCount: data.view_count,
  };
}

/** Increment a shared report's view count via the security-definer RPC. */
export async function bumpViewCount(id: string): Promise<void> {
  const supabase = createClient();
  if (!supabase) return;
  await supabase.rpc('increment_share_view_count', { share_id: id });
}
