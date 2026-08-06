-- LinkedIn member/organization discovery needs the requested identity type to
-- remain bound to the existing expiring, single-use OAuth state. This is an
-- additive migration and contains no credential material.

begin;

alter table oauth_states
  add column if not exists requested_account_type text;

alter table oauth_states
  add column if not exists requested_scopes jsonb not null default '[]'::jsonb;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'ck_oauth_states_requested_account_type_length'
  ) then
    alter table oauth_states
      add constraint ck_oauth_states_requested_account_type_length
      check (
        requested_account_type is null
        or char_length(requested_account_type) between 1 and 64
      );
  end if;
  if not exists (
    select 1 from pg_constraint
    where conname = 'ck_oauth_states_requested_scopes_array'
  ) then
    alter table oauth_states
      add constraint ck_oauth_states_requested_scopes_array
      check (jsonb_typeof(requested_scopes) = 'array');
  end if;
end;
$$;

commit;
