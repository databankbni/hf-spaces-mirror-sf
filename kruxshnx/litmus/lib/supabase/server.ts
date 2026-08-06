import { createServerClient, type CookieOptions } from '@supabase/ssr';
import { cookies } from 'next/headers';

import { SUPABASE_ANON_KEY, SUPABASE_URL } from './config';

type CookieToSet = { name: string; value: string; options: CookieOptions };

/**
 * Server Supabase client bound to the request cookies (anon key + RLS). Use in
 * Server Components, Route Handlers, and Server Actions. Returns null when
 * Supabase is not configured.
 *
 * The `setAll` may throw when called from a Server Component (cookies are
 * read-only there) — that's expected and safe, since the middleware refreshes
 * the session cookie on every request.
 */
export function createClient() {
  if (!SUPABASE_URL || !SUPABASE_ANON_KEY) return null;
  const cookieStore = cookies();

  return createServerClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
    cookies: {
      getAll() {
        return cookieStore.getAll();
      },
      setAll(cookiesToSet: CookieToSet[]) {
        try {
          for (const { name, value, options } of cookiesToSet) {
            cookieStore.set(name, value, options);
          }
        } catch {
          /* called from a Server Component — middleware handles the refresh */
        }
      },
    },
  });
}
