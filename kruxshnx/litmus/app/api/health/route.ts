import { NextResponse } from 'next/server';

import { isSupabaseConfigured } from '@/lib/storage';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/**
 * Liveness + capability probe. Reports whether durable storage (Supabase) is
 * wired up; the app still runs anonymously without it.
 */
export function GET(): NextResponse {
  return NextResponse.json({
    status: 'ok',
    service: 'litmus',
    supabase: isSupabaseConfigured(),
    time: new Date().toISOString(),
  });
}
