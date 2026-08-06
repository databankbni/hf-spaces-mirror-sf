# Supabase setup (Phase 6)

Litmus works fully anonymously without Supabase. Supabase adds **accounts, saved history, and owned shared reports**. Follow these steps once to enable them.

## 1. Create a project

1. Go to <https://supabase.com> → **New project** (the free tier is enough).
2. Pick a name and a strong database password, choose a region near you, and create it.
3. Wait for the project to finish provisioning.

## 2. Run the migration

1. In the Supabase dashboard, open **SQL Editor → New query**.
2. Paste the entire contents of [`supabase/migrations/0001_init.sql`](../supabase/migrations/0001_init.sql) and click **Run**.
3. This creates `profiles`, `runs`, `shared_reports` with **Row Level Security**, the new-user trigger, the view-count RPC, and the public **`session-videos`** storage bucket.

Verify under **Table Editor** that the three tables exist, and under **Storage** that the `session-videos` bucket exists and is **public**.

## 3. Get your keys

In **Project Settings → API**, copy:

- **Project URL** → `NEXT_PUBLIC_SUPABASE_URL`
- **anon / public** key → `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- **service_role** key → `SUPABASE_SERVICE_ROLE_KEY` ⚠️ **server-only secret — never expose it client-side or commit it.**

## 4. Fill `.env.local`

Create `.env.local` in the project root (copy from `.env.example`) and set:

```bash
NEXT_PUBLIC_SITE_URL=http://localhost:3000
NEXT_PUBLIC_SUPABASE_URL=https://YOUR-PROJECT.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
```

Restart `npm run dev` after editing env vars.

## 5. Configure auth providers

In **Authentication → Providers**:

- **Email** — enabled by default. For quick local testing you may disable "Confirm email".
- **Google** — enable it, then create an OAuth client at
  <https://console.cloud.google.com/apis/credentials> and paste the client ID + secret.
- **GitHub** — enable it, then create an OAuth app at
  <https://github.com/settings/developers> and paste the client ID + secret.

### Redirect URLs

In **Authentication → URL Configuration**:

- **Site URL**: `http://localhost:3000` (and your production URL when deployed).
- **Redirect URLs**: add `http://localhost:3000/api/auth/callback` (and the production equivalent).

For Google/GitHub OAuth apps, set the **authorized redirect URI** to your Supabase callback:
`https://YOUR-PROJECT.supabase.co/auth/v1/callback`.

## 6. Verify

- `GET /api/health` should report `"supabase": true`.
- Visit `/login`, sign in with each provider, and confirm you land on `/history`.
- In Supabase **Table Editor → profiles**, confirm a row was auto-created for your user.
- RLS check: a second user must not be able to read the first user's `runs`.

Once these pass, history, comparison, and owned shares are live. Production deployment (Phase 13) reuses the same env vars on your container host.
