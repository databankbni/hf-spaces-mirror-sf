-- Tenant isolation policies for the social bounded domain.
-- The API starts each Postgres transaction with:
--   set_config('app.workspace_id', '<authorized workspace>', true)
-- Supabase service-role workers bypass RLS. Never expose that credential.

begin;

do $$
declare
  table_name text;
begin
  foreach table_name in array array[
    'social_accounts', 'media_variants', 'social_campaigns', 'social_posts',
    'social_jobs', 'social_webhook_events', 'social_audit_events'
  ] loop
    execute format('alter table %I enable row level security', table_name);
    execute format('drop policy if exists social_workspace_isolation on %I', table_name);
    execute format(
      'create policy social_workspace_isolation on %I using (workspace_id = current_setting(''app.workspace_id'', true)) with check (workspace_id = current_setting(''app.workspace_id'', true))',
      table_name
    );
  end loop;
end $$;

-- OAuth states are never a user-facing resource. The provider callback has no
-- authenticated workspace context, so its random, expiring, single-use state
-- token is the isolation boundary. Enabling RLS here would reject a valid
-- callback before it can atomically consume that state.
alter table oauth_states disable row level security;

alter table social_account_tokens enable row level security;
drop policy if exists social_token_workspace_isolation on social_account_tokens;
create policy social_token_workspace_isolation on social_account_tokens
using (exists (
  select 1 from social_accounts a
  where a.id = social_account_tokens.social_account_id
    and a.workspace_id = current_setting('app.workspace_id', true)
)) with check (exists (
  select 1 from social_accounts a
  where a.id = social_account_tokens.social_account_id
    and a.workspace_id = current_setting('app.workspace_id', true)
));

alter table social_account_capabilities enable row level security;
drop policy if exists social_capability_workspace_isolation on social_account_capabilities;
create policy social_capability_workspace_isolation on social_account_capabilities
using (exists (
  select 1 from social_accounts a
  where a.id = social_account_capabilities.social_account_id
    and a.workspace_id = current_setting('app.workspace_id', true)
)) with check (exists (
  select 1 from social_accounts a
  where a.id = social_account_capabilities.social_account_id
    and a.workspace_id = current_setting('app.workspace_id', true)
));

do $$
declare
  table_name text;
begin
  foreach table_name in array array[
    'social_post_targets', 'social_post_media', 'social_schedules', 'social_post_metrics'
  ] loop
    execute format('alter table %I enable row level security', table_name);
    execute format('drop policy if exists social_post_child_isolation on %I', table_name);
    execute format(
      'create policy social_post_child_isolation on %I using (exists (select 1 from social_posts p where p.id = %I.social_post_id and p.workspace_id = current_setting(''app.workspace_id'', true))) with check (exists (select 1 from social_posts p where p.id = %I.social_post_id and p.workspace_id = current_setting(''app.workspace_id'', true)))',
      table_name, table_name, table_name
    );
  end loop;
end $$;

alter table social_job_attempts enable row level security;
drop policy if exists social_job_attempt_workspace_isolation on social_job_attempts;
create policy social_job_attempt_workspace_isolation on social_job_attempts
using (exists (
  select 1 from social_jobs j
  where j.id = social_job_attempts.social_job_id
    and j.workspace_id = current_setting('app.workspace_id', true)
)) with check (exists (
  select 1 from social_jobs j
  where j.id = social_job_attempts.social_job_id
    and j.workspace_id = current_setting('app.workspace_id', true)
));

commit;

-- Reversal (intentionally explicit; execute only during a controlled rollback):
-- ALTER TABLE <table> DISABLE ROW LEVEL SECURITY; DROP POLICY ...;
-- This migration never drops customer data.
