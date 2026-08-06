-- YouTube Phase 2: durable, tenant-scoped references to MediaRouter outputs
-- plus confidential durable state for resumable Google upload sessions.
-- This migration is additive and does not rewrite Phase 1 records.

begin;

create table if not exists social_media_assets (
  id text primary key default gen_random_uuid()::text,
  workspace_id text not null,
  request_id text not null,
  filename text not null,
  mime_type text not null,
  file_size bigint not null,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  constraint uq_social_media_asset_workspace_output unique (workspace_id, request_id, filename)
);
create index if not exists ix_social_media_assets_workspace_id on social_media_assets(workspace_id);

alter table social_media_assets enable row level security;
drop policy if exists social_workspace_isolation on social_media_assets;
create policy social_workspace_isolation on social_media_assets
  using (workspace_id = current_setting('app.workspace_id', true))
  with check (workspace_id = current_setting('app.workspace_id', true));

alter table social_jobs add column if not exists provider_state_encrypted text;

commit;
