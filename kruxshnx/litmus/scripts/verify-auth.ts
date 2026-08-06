/** Diagnose Supabase auth: email confirmation, password sign-in, OAuth providers. */
import { readFileSync } from 'node:fs';
import { createClient } from '@supabase/supabase-js';

function loadEnv(file: string): void {
  try {
    for (const line of readFileSync(file, 'utf8').split('\n')) {
      const m = /^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/.exec(line);
      if (m && m[1] && process.env[m[1]] === undefined) process.env[m[1]] = (m[2] ?? '').trim();
    }
  } catch {
    /* none */
  }
}
loadEnv('.env.local');

const url = process.env.NEXT_PUBLIC_SUPABASE_URL ?? '';
const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? '';
const secretKey = process.env.SUPABASE_SERVICE_ROLE_KEY ?? '';

const anon = createClient(url, anonKey, { auth: { persistSession: false } });
const admin = createClient(url, secretKey, {
  auth: { persistSession: false, autoRefreshToken: false },
});

async function main(): Promise<void> {
  const stamp = Date.now().toString(36);
  const pass = 'Litmus-Test-123456';

  // 1. Email sign-up → does it return a session, or require confirmation?
  const email1 = `litmus-auth-${stamp}@example.com`;
  const { data: su, error: suErr } = await anon.auth.signUp({ email: email1, password: pass });
  console.log(
    'signUp           :',
    suErr
      ? `ERROR ${suErr.message}`
      : `session=${Boolean(su.session)} confirmedAt=${su.user?.email_confirmed_at ?? su.user?.confirmed_at ?? 'null'}`,
  );

  // 2. Sign in right after sign-up (fails if email confirmation is required)
  const { data: si1, error: si1Err } = await anon.auth.signInWithPassword({
    email: email1,
    password: pass,
  });
  console.log(
    'signIn(new)      :',
    si1Err ? `ERROR ${si1Err.message}` : `session=${Boolean(si1.session)}`,
  );

  // 3. Sign in for an admin-confirmed user (isolates confirmation from credentials)
  const email2 = `litmus-auth2-${stamp}@example.com`;
  const { data: au } = await admin.auth.admin.createUser({
    email: email2,
    password: pass,
    email_confirm: true,
  });
  const { data: si2, error: si2Err } = await anon.auth.signInWithPassword({
    email: email2,
    password: pass,
  });
  console.log(
    'signIn(confirmed):',
    si2Err ? `ERROR ${si2Err.message}` : `session=${Boolean(si2.session)}`,
  );

  // 4. OAuth providers — generate URL without redirecting (errors if disabled)
  for (const provider of ['google', 'github'] as const) {
    const { data, error } = await anon.auth.signInWithOAuth({
      provider,
      options: { skipBrowserRedirect: true, redirectTo: 'http://localhost:3000/api/auth/callback' },
    });
    console.log(
      `oauth ${provider.padEnd(7)}  :`,
      error ? `ERROR ${error.message}` : data?.url ? 'enabled (url generated)' : 'no url',
    );
  }

  // cleanup
  if (su.user) await admin.auth.admin.deleteUser(su.user.id).catch(() => {});
  if (au?.user) await admin.auth.admin.deleteUser(au.user.id).catch(() => {});
}

main().catch((e) => {
  console.error('FAILED:', e);
  process.exit(1);
});
