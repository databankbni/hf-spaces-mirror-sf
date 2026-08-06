-- ─────────────────────────────────────────────────────────────────────────────
-- Litmus initial schema: profiles, runs, shared_reports.
-- Row Level Security is enabled on EVERY user-owned table. The anon key is only
-- safe because of these policies. The service-role key (server-only) bypasses RLS.
-- Run this in the Supabase SQL Editor (or via the Supabase CLI) once per project.
-- ─────────────────────────────────────────────────────────────────────────────

create extension if not exists pgcrypto;

-- ── profiles ─────────────────────────────────────────────────────────────────
-- 1:1 with auth.users. Auto-created by a trigger on sign-up.
create table if not exists public.profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  username    text,
  avatar_url  text,
  created_at  timestamptz not null default now()
);

alter table public.profiles enable row level security;

drop policy if exists "profiles_select_own" on public.profiles;
create policy "profiles_select_own"
  on public.profiles for select
  using (auth.uid() = id);

drop policy if exists "profiles_insert_own" on public.profiles;
create policy "profiles_insert_own"
  on public.profiles for insert
  with check (auth.uid() = id);

drop policy if exists "profiles_update_own" on public.profiles;
create policy "profiles_update_own"
  on public.profiles for update
  using (auth.uid() = id)
  with check (auth.uid() = id);

-- ── runs ─────────────────────────────────────────────────────────────────────
-- Saved test runs. Owner-only. Anonymous runs are NOT stored here (they live
-- client-side); user_id is nullable only to keep the column flexible.
create table if not exists public.runs (
  id                  uuid primary key default gen_random_uuid(),
  user_id             uuid references auth.users (id) on delete cascade,
  url                 text not null,
  tested_at           timestamptz not null default now(),
  performance_score   numeric,
  accessibility_score numeric,
  seo_score           numeric,
  results             jsonb not null,
  video_url           text,
  created_at          timestamptz not null default now()
);

create index if not exists runs_user_tested_idx on public.runs (user_id, tested_at desc);
create index if not exists runs_user_url_tested_idx on public.runs (user_id, url, tested_at);

alter table public.runs enable row level security;

drop policy if exists "runs_select_own" on public.runs;
create policy "runs_select_own"
  on public.runs for select
  using (auth.uid() = user_id);

drop policy if exists "runs_insert_own" on public.runs;
create policy "runs_insert_own"
  on public.runs for insert
  with check (auth.uid() = user_id);

drop policy if exists "runs_delete_own" on public.runs;
create policy "runs_delete_own"
  on public.runs for delete
  using (auth.uid() = user_id);

-- ── shared_reports ───────────────────────────────────────────────────────────
-- Public-by-id snapshots for /r/{id}. Anonymous shares are allowed (user_id null).
create table if not exists public.shared_reports (
  id          text primary key,
  user_id     uuid references auth.users (id) on delete set null,
  report      jsonb not null,
  url         text not null,
  video_url   text,
  view_count  int not null default 0,
  created_at  timestamptz not null default now()
);

create index if not exists shared_reports_user_idx on public.shared_reports (user_id);

alter table public.shared_reports enable row level security;

-- Anyone may read a shared report by id (these are public links).
drop policy if exists "shared_select_public" on public.shared_reports;
create policy "shared_select_public"
  on public.shared_reports for select
  using (true);

-- Only the owner, or an anonymous creator (user_id null), may insert.
drop policy if exists "shared_insert_owner_or_anon" on public.shared_reports;
create policy "shared_insert_owner_or_anon"
  on public.shared_reports for insert
  with check (auth.uid() = user_id or user_id is null);

-- Only the owner may delete their share.
drop policy if exists "shared_delete_owner" on public.shared_reports;
create policy "shared_delete_owner"
  on public.shared_reports for delete
  using (auth.uid() = user_id);

-- View-count bump via a SECURITY DEFINER RPC so anonymous viewers can increment
-- without any write access to the table.
create or replace function public.increment_share_view_count(share_id text)
returns void
language sql
security definer
set search_path = public
as $$
  update public.shared_reports set view_count = view_count + 1 where id = share_id;
$$;

grant execute on function public.increment_share_view_count(text) to anon, authenticated;

-- ── new-user trigger ─────────────────────────────────────────────────────────
-- Auto-create a profile row whenever a new auth user is created.
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, username, avatar_url)
  values (
    new.id,
    coalesce(
      new.raw_user_meta_data ->> 'user_name',
      new.raw_user_meta_data ->> 'full_name',
      new.raw_user_meta_data ->> 'name',
      split_part(coalesce(new.email, ''), '@', 1)
    ),
    new.raw_user_meta_data ->> 'avatar_url'
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ── storage: session-videos bucket ───────────────────────────────────────────
-- Public-read bucket for session clips. Writes happen via the server-only
-- service-role key, which bypasses RLS — no write policy needed for the app.
insert into storage.buckets (id, name, public)
values ('session-videos', 'session-videos', true)
on conflict (id) do nothing;

drop policy if exists "session_videos_public_read" on storage.objects;
create policy "session_videos_public_read"
  on storage.objects for select
  using (bucket_id = 'session-videos');
