import { type NextRequest } from 'next/server';

import { updateSession } from '@/lib/supabase/middleware';

/** Refresh the Supabase session on each request (no-op without Supabase). */
export async function middleware(request: NextRequest) {
  return updateSession(request);
}

export const config = {
  matcher: [
    /*
     * Run on all paths except static assets, the icon, and media files —
     * including API routes, so server clients see a fresh session cookie.
     */
    '/((?!_next/static|_next/image|favicon.ico|icon.svg|.*\\.(?:svg|png|jpg|jpeg|gif|webp|webm|mp4|ico)$).*)',
  ],
};
