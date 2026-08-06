import { NextResponse } from 'next/server';

import { createClient } from '@/lib/supabase/server';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/**
 * OAuth / magic-link callback. Exchanges the `code` for a session, then redirects
 * to `next` (defaults to the history page). On failure, returns to /login with an
 * honest error flag.
 */
/**
 * Resolve `next` to a SAME-ORIGIN relative path, defeating open-redirects
 * (e.g. `//evil.com`, which resolves to a different origin).
 */
function safeNextPath(rawNext: string | null, origin: string): string {
  if (!rawNext) return '/history';
  try {
    const dest = new URL(rawNext, origin);
    if (dest.origin === origin) return `${dest.pathname}${dest.search}`;
  } catch {
    /* fall through */
  }
  return '/history';
}

export async function GET(request: Request): Promise<NextResponse> {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get('code');
  const next = safeNextPath(searchParams.get('next'), origin);

  if (code) {
    const supabase = createClient();
    if (supabase) {
      const { error } = await supabase.auth.exchangeCodeForSession(code);
      if (!error) {
        return NextResponse.redirect(`${origin}${next}`);
      }
    }
  }

  return NextResponse.redirect(`${origin}/login?error=auth`);
}
