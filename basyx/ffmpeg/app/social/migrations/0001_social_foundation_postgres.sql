-- MediaRouter Social Automation foundation (PostgreSQL / Supabase)
-- Apply with the normal deployment migration process. Application startup
-- intentionally does not mutate production schema.

begin;
create extension if not exists pgcrypto;

create table if not exists social_accounts (
  id text primary key default gen_random_uuid()::text,
  workspace_id text not null,
  provider text not null check (provider in ('youtube','facebook','instagram','tiktok','x','linkedin','telegram','whatsapp')),
  account_type text not null,
  external_account_id text not null,
  username text,
  display_name text,
  avatar_url text,
  status text not null default 'pending',
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  last_synced_at timestamptz,
  constraint uq_social_account_workspace_provider_external unique (workspace_id, provider, external_account_id)
);
create index if not exists ix_social_accounts_workspace_id on social_accounts(workspace_id);
create index if not exists ix_social_accounts_provider_status on social_accounts(provider, status);

create table if not exists social_account_tokens (
  id text primary key default gen_random_uuid()::text,
  social_account_id text not null references social_accounts(id) on delete cascade,
  access_token_secret_id text,
  refresh_token_secret_id text,
  encrypted_payload text,
  expires_at timestamptz,
  scopes jsonb not null default '[]'::jsonb,
  token_type text,
  last_refreshed_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint uq_social_account_token unique (social_account_id),
  constraint ck_social_token_storage check (
    encrypted_payload is not null or access_token_secret_id is not null or revoked_at is not null
  )
);
create index if not exists ix_social_account_tokens_expires_at on social_account_tokens(expires_at);

create table if not exists social_account_capabilities (
  id text primary key default gen_random_uuid()::text,
  social_account_id text not null references social_accounts(id) on delete cascade,
  capability text not null,
  enabled boolean not null default false,
  metadata jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  constraint uq_social_account_capability unique (social_account_id, capability)
);
create index if not exists ix_social_account_capabilities_account on social_account_capabilities(social_account_id);

create table if not exists media_variants (
  id text primary key default gen_random_uuid()::text,
  workspace_id text not null,
  source_asset_id text not null,
  asset_reference text,
  template_id text,
  platform text,
  width integer,
  height integer,
  duration_seconds double precision,
  codec text,
  container text,
  bitrate bigint,
  file_size bigint,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists ix_media_variants_workspace_source on media_variants(workspace_id, source_asset_id);
create index if not exists ix_media_variants_platform on media_variants(platform);

create table if not exists social_campaigns (
  id text primary key default gen_random_uuid()::text,
  workspace_id text not null,
  name text not null,
  description text,
  status text not null default 'draft',
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists ix_social_campaigns_workspace_id on social_campaigns(workspace_id);

create table if not exists social_posts (
  id text primary key default gen_random_uuid()::text,
  workspace_id text not null,
  campaign_id text references social_campaigns(id) on delete set null,
  media_asset_id text not null,
  source_variant_id text references media_variants(id) on delete set null,
  status text not null default 'draft',
  publish_mode text not null default 'draft' check (publish_mode in ('now','schedule','draft')),
  idempotency_key text,
  request_fingerprint char(64),
  metadata jsonb not null default '{}'::jsonb,
  created_by text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  published_at timestamptz,
  constraint uq_social_posts_workspace_idempotency unique (workspace_id, idempotency_key)
);
create index if not exists ix_social_posts_workspace_created on social_posts(workspace_id, created_at desc);
create index if not exists ix_social_posts_status on social_posts(status);

create table if not exists social_post_targets (
  id text primary key default gen_random_uuid()::text,
  social_post_id text not null references social_posts(id) on delete cascade,
  social_account_id text not null references social_accounts(id) on delete restrict,
  provider text not null,
  status text not null default 'draft',
  caption jsonb not null default '{}'::jsonb,
  platform_metadata jsonb not null default '{}'::jsonb,
  external_post_id text,
  external_url text,
  error_code text,
  error_message text,
  published_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint uq_social_post_target unique (social_post_id, social_account_id)
);
create index if not exists ix_social_post_targets_post on social_post_targets(social_post_id);
create index if not exists ix_social_post_targets_account on social_post_targets(social_account_id);
create index if not exists ix_social_post_targets_status on social_post_targets(status);

create table if not exists social_post_media (
  id text primary key default gen_random_uuid()::text,
  social_post_id text not null references social_posts(id) on delete cascade,
  media_variant_id text references media_variants(id) on delete set null,
  media_asset_id text,
  position integer not null default 0,
  kind text not null default 'video',
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists ix_social_post_media_post on social_post_media(social_post_id);

create table if not exists social_schedules (
  id text primary key default gen_random_uuid()::text,
  social_post_id text not null references social_posts(id) on delete cascade,
  scheduled_at timestamptz not null,
  timezone text not null,
  status text not null default 'scheduled',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint uq_social_schedule_post unique (social_post_id)
);
create index if not exists ix_social_schedules_due on social_schedules(status, scheduled_at);

create table if not exists social_jobs (
  id text primary key default gen_random_uuid()::text,
  workspace_id text not null,
  social_post_id text not null references social_posts(id) on delete cascade,
  social_post_target_id text references social_post_targets(id) on delete cascade,
  provider text,
  status text not null default 'queued',
  attempt_count integer not null default 0,
  max_attempts integer not null default 5,
  next_attempt_at timestamptz,
  idempotency_key text,
  error_code text,
  error_message text,
  payload jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  completed_at timestamptz,
  updated_at timestamptz not null default now(),
  constraint uq_social_jobs_workspace_idempotency unique (workspace_id, idempotency_key)
);
create index if not exists ix_social_jobs_workspace_status on social_jobs(workspace_id, status);
create index if not exists ix_social_jobs_next_attempt on social_jobs(status, next_attempt_at);
create index if not exists ix_social_jobs_post on social_jobs(social_post_id);

create table if not exists social_job_attempts (
  id text primary key default gen_random_uuid()::text,
  social_job_id text not null references social_jobs(id) on delete cascade,
  attempt_number integer not null,
  status text not null,
  error_code text,
  error_message text,
  provider_request_id text,
  started_at timestamptz not null default now(),
  completed_at timestamptz,
  constraint uq_social_job_attempt_number unique (social_job_id, attempt_number)
);
create index if not exists ix_social_job_attempts_job on social_job_attempts(social_job_id, attempt_number);

create table if not exists oauth_states (
  id text primary key default gen_random_uuid()::text,
  state text not null unique,
  provider text not null,
  workspace_id text not null,
  user_id text,
  redirect_uri text not null,
  code_verifier_encrypted text,
  expires_at timestamptz not null,
  used_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists ix_oauth_states_expires_at on oauth_states(expires_at);
create index if not exists ix_oauth_states_workspace on oauth_states(workspace_id);

create table if not exists social_webhook_events (
  id text primary key default gen_random_uuid()::text,
  provider text not null,
  event_type text not null,
  external_event_id text not null,
  workspace_id text,
  payload jsonb not null default '{}'::jsonb,
  received_at timestamptz not null default now(),
  processed_at timestamptz,
  status text not null default 'received',
  error_message text,
  constraint uq_social_webhook_provider_external unique (provider, external_event_id)
);
create index if not exists ix_social_webhook_events_status on social_webhook_events(status);
create index if not exists ix_social_webhook_events_received on social_webhook_events(received_at);

create table if not exists social_post_metrics (
  id text primary key default gen_random_uuid()::text,
  social_post_id text not null references social_posts(id) on delete cascade,
  social_post_target_id text references social_post_targets(id) on delete cascade,
  provider text not null,
  views bigint,
  impressions bigint,
  likes bigint,
  comments bigint,
  shares bigint,
  engagement_rate double precision,
  published_at timestamptz,
  retrieved_at timestamptz not null default now(),
  raw_metrics jsonb not null default '{}'::jsonb
);
create index if not exists ix_social_post_metrics_target_retrieved on social_post_metrics(social_post_target_id, retrieved_at desc);

create table if not exists social_audit_events (
  id text primary key default gen_random_uuid()::text,
  workspace_id text not null,
  api_key_id text,
  event_type text not null,
  provider text,
  social_account_id text,
  social_post_id text,
  social_job_id text,
  request_id text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists ix_social_audit_events_workspace_created on social_audit_events(workspace_id, created_at desc);
create index if not exists ix_social_audit_events_type on social_audit_events(event_type);

commit;
