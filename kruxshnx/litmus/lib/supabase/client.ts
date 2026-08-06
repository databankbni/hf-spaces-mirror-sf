import { createBrowserClient } from '@supabase/ssr';

import { SUPABASE_ANON_KEY, SUPABASE_URL } from './config';

/**
 * Browser Supabase client (anon key + RLS). Returns null when Supabase is not
 * configured so the app degrades gracefully to anonymous-only mode. Query rows
 * are typed at the call sites (see `lib/supabase/types.ts`).
 */
export function createClient() {
  if (!SUPABASE_URL || !SUPABASE_ANON_KEY) return null;
  return createBrowserClient(SUPABASE_URL, SUPABASE_ANON_KEY);
}
