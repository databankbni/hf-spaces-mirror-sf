/** Create (or reset) a confirmed test user and print its credentials. */
import { readFileSync } from 'node:fs';
import { createClient } from '@supabase/supabase-js';

function loadEnv(file: string): void {
  for (const line of readFileSync(file, 'utf8').split('\n')) {
    const m = /^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/.exec(line);
    if (m && m[1] && process.env[m[1]] === undefined) process.env[m[1]] = (m[2] ?? '').trim();
  }
}
loadEnv('.env.local');

const admin = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL ?? '',
  process.env.SUPABASE_SERVICE_ROLE_KEY ?? '',
  { auth: { persistSession: false, autoRefreshToken: false } },
);

const email = 'litmus-tester@example.com';
const password = 'Litmus-Tester-123456';

async function main(): Promise<void> {
  // Remove any existing one first (look it up by listing).
  const { data: list } = await admin.auth.admin.listUsers();
  const existing = list?.users.find((u) => u.email === email);
  if (existing) await admin.auth.admin.deleteUser(existing.id).catch(() => {});

  const { data, error } = await admin.auth.admin.createUser({
    email,
    password,
    email_confirm: true,
  });
  if (error) throw error;
  console.log('created confirmed user:', data.user?.id);
  console.log('EMAIL=', email);
  console.log('PASSWORD=', password);
}

main().catch((e) => {
  console.error('FAILED:', e);
  process.exit(1);
});
