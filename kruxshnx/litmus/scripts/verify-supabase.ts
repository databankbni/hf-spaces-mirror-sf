/**
 * Phase 6 verification against a live Supabase project. Confirms: tables exist,
 * the storage bucket exists, the new-user trigger auto-creates a profile, RLS
 * isolates one user's runs from another, anonymous shares + the view-count RPC
 * work. Creates and then deletes throwaway test users/rows.
 *
 *   npx tsx scripts/verify-supabase.ts
 */
import { readFileSync } from 'node:fs';
import { createClient } from '@supabase/supabase-js';

// Load .env.local into process.env (tsx doesn't do this automatically).
function loadEnv(file: string): void {
  try {
    for (const line of readFileSync(file, 'utf8').split('\n')) {
      const m = /^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/.exec(line);
      if (m && m[1] && process.env[m[1]] === undefined) process.env[m[1]] = (m[2] ?? '').trim();
    }
  } catch {
    /* no env file */
  }
}
loadEnv('.env.local');

const url = process.env.NEXT_PUBLIC_SUPABASE_URL ?? '';
const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? '';
const secretKey = process.env.SUPABASE_SERVICE_ROLE_KEY ?? '';

if (!url || !anonKey || !secretKey) {
  console.error('❌ Missing Supabase env in .env.local');
  process.exit(1);
}

const admin = createClient(url, secretKey, {
  auth: { persistSession: false, autoRefreshToken: false },
});
const newAnon = () => createClient(url, anonKey, { auth: { persistSession: false } });

async function main(): Promise<void> {
  // 1. Tables exist
  for (const table of ['profiles', 'runs', 'shared_reports'] as const) {
    const { error } = await admin.from(table).select('*').limit(1);
    if (error)
      throw new Error(`table "${table}" not reachable — did the migration run? (${error.message})`);
    console.log(`✓ table ${table} exists`);
  }

  // 2. Storage bucket
  const { data: bucket, error: bucketErr } = await admin.storage.getBucket('session-videos');
  if (bucketErr) throw new Error(`bucket session-videos missing: ${bucketErr.message}`);
  console.log(`✓ bucket session-videos exists (public=${bucket?.public})`);

  // 3. Create two throwaway users
  const stamp = Date.now().toString(36);
  const pass = 'Litmus-test-123456';
  const emailA = `litmus-a-${stamp}@example.com`;
  const emailB = `litmus-b-${stamp}@example.com`;
  const { data: a, error: aErr } = await admin.auth.admin.createUser({
    email: emailA,
    password: pass,
    email_confirm: true,
  });
  const { data: b, error: bErr } = await admin.auth.admin.createUser({
    email: emailB,
    password: pass,
    email_confirm: true,
  });
  if (aErr || bErr || !a.user || !b.user) {
    throw new Error(`admin.createUser failed: ${aErr?.message ?? ''} ${bErr?.message ?? ''}`);
  }
  console.log(`✓ created users A=${a.user.id.slice(0, 8)} B=${b.user.id.slice(0, 8)}`);

  // 4. Profile auto-created by trigger
  const { data: profA } = await admin
    .from('profiles')
    .select('id, username')
    .eq('id', a.user.id)
    .maybeSingle();
  if (!profA) throw new Error('profile for user A was NOT auto-created by the trigger');
  console.log(`✓ profile trigger fired (username="${profA.username}")`);

  // 5. RLS: user A inserts a run, only A can read it
  const clientA = newAnon();
  const { error: signInA } = await clientA.auth.signInWithPassword({
    email: emailA,
    password: pass,
  });
  if (signInA) throw new Error(`sign in A failed: ${signInA.message}`);
  const { data: run, error: runErr } = await clientA
    .from('runs')
    .insert({
      user_id: a.user.id,
      url: 'https://example.com',
      results: { ok: true },
      performance_score: 100,
      accessibility_score: 96,
      seo_score: 85,
    })
    .select('id')
    .single();
  if (runErr || !run) throw new Error(`user A insert run failed: ${runErr?.message}`);
  const { data: ownRuns } = await clientA.from('runs').select('id');
  console.log(`✓ user A inserted + reads own run (sees ${ownRuns?.length ?? 0})`);

  const clientB = newAnon();
  await clientB.auth.signInWithPassword({ email: emailB, password: pass });
  const { data: bSeesA } = await clientB.from('runs').select('id').eq('user_id', a.user.id);
  if ((bSeesA?.length ?? 0) > 0) throw new Error('🔥 RLS FAILURE: user B can read user A runs!');
  console.log(`✓ RLS isolates runs (user B sees ${bSeesA?.length ?? 0} of A's)`);

  // 6. Anonymous share insert + public read + view-count RPC
  const anon = newAnon();
  const shareId = `t${stamp}`;
  const { error: shareErr } = await anon
    .from('shared_reports')
    .insert({ id: shareId, user_id: null, url: 'https://example.com', report: { ok: true } });
  if (shareErr) throw new Error(`anon share insert failed: ${shareErr.message}`);
  const { data: publicRead } = await anon
    .from('shared_reports')
    .select('id, view_count')
    .eq('id', shareId)
    .maybeSingle();
  if (!publicRead) throw new Error('public read of shared report failed');
  const { error: rpcErr } = await anon.rpc('increment_share_view_count', { share_id: shareId });
  if (rpcErr) throw new Error(`view-count RPC failed: ${rpcErr.message}`);
  const { data: afterBump } = await anon
    .from('shared_reports')
    .select('view_count')
    .eq('id', shareId)
    .maybeSingle();
  console.log(
    `✓ anon share insert + public read + view-count RPC (count=${afterBump?.view_count})`,
  );

  // 7. Cleanup
  await admin.from('shared_reports').delete().eq('id', shareId);
  await admin.auth.admin.deleteUser(a.user.id);
  await admin.auth.admin.deleteUser(b.user.id);
  console.log('✓ cleaned up test users + rows');

  console.log(
    '\n✅ Phase 6 verified: schema, RLS isolation, profile trigger, anon shares, RPC, storage bucket.',
  );
}

main().catch((error) => {
  console.error('\n❌', error instanceof Error ? error.message : error);
  process.exit(1);
});
