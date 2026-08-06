# Social Automation Phase 1 production-readiness audit

Audit date: 2026-07-30. This is an evidence-based audit of the Phase 1
foundation; it does not certify any real social-provider publishing adapter.

## Overall result: NOT PRODUCTION-READY FOR MULTI-USER SOCIAL PUBLISHING

The bounded-domain design, application-level tenant predicates, OAuth state
handling, rate-limit scopes, retry policy, and token response boundaries are in
place. The deployment cannot be certified because PostgreSQL/RLS and Docker
could not be run in this environment, and because the pre-existing platform
does not yet have authoritative workspace membership or media-asset ownership
tables.

## Evidence and results

| Area | Result | Evidence / limitation |
|---|---|---|
| Python source syntax | PASS | `python -m compileall -q app tests sdk/python/media_platform sdk/python/tests main.py` |
| Python static checks | PASS | `pyflakes`, `isort --check-only`, and `pycodestyle --ignore=E501,W503` on social code and tests |
| OAuth callback contract | PASS | callback URI is backend-owned, HTTPS-only outside localhost, state is random/expiring/single-use, and OpenAPI now correctly marks callback auth as state-based |
| OAuth adversarial cases | WARNING | tests cover replay, expiry, wrong provider, malformed state, and PKCE storage; cannot run without backend test dependencies or provider adapter |
| Token response/logging boundary | PASS (static) | token fields are absent from REST/MCP/SDK/frontend/n8n social output models and structured social logs do not receive token values |
| Token isolation | WARNING | repository now joins the owning account and filters workspace; PostgreSQL RLS execution remains unverified |
| API key/scopes | PASS (static) | central `ScopePolicy` assigns social scopes and MCP tools independently require the same scopes |
| Workspace A/B service isolation | WARNING | service tests cover account/post/job/token/analytics read and mutation denial; cannot run here and does not replace PostgreSQL RLS testing |
| PostgreSQL migrations 0001–0003 | BLOCKER | no PostgreSQL-compatible server, client, or disposable `SOCIAL_TEST_DATABASE_URL` was available |
| Foreign keys, constraints, indexes, JSONB, timestamps | WARNING | present in migration source; runtime PostgreSQL execution is required to validate SQL and existing-schema compatibility |
| RLS policies | BLOCKER | source inspection shows tenant policies and `WITH CHECK` clauses, but isolation was not verified using a non-owner role |
| Idempotent post/job creation | WARNING | unique tenant keys, request fingerprints, and race recovery exist; no live database/process-restart test was possible |
| External exactly-once publishing | BLOCKER | a retained idempotency key can only provide exactly-once effects once each real provider adapter forwards/enforces its platform-specific idempotency semantics |
| Job transitions/retry classification | PASS (static) | transition validation and explicit 429/5xx/network retry matrix exist; 401 refresh is limited to attempt one |
| Worker crash recovery | WARNING | stale active jobs are reclaimed after `SOCIAL_JOB_STALE_AFTER_SECONDS`; requires a live worker/database crash-recovery test |
| Scheduling | PASS (static) | aware future timestamps, IANA zones, UTC normalization, cancellation, and concurrent unique-schedule handling are implemented |
| REST endpoint authorization matrix | WARNING | central middleware/static policy checked; full API matrix requires executable backend dependencies |
| MCP boundary | PASS (static) | social tools call `SocialService`, use `auth_context`, and expose response schemas only |
| SDK/n8n boundary | PASS (static) | SDKs use REST and n8n uses the TypeScript SDK; neither contains provider transport logic |
| Frontend secret boundary/CORS | PASS (static) | browser uses same-origin `/api/backend` BFF, `connect-src 'self'`, and server-only `MEDIAROUTER_*_API_TOKEN`; no frontend social credential is public |
| Frontend tests/build | PASS | Typecheck, lint, tests (68/68), and Next production build completed before this backend-only audit amendment |
| TypeScript SDK | PASS | lint, tests (3/3), and build completed |
| Python SDK | PASS | `unittest discover` passed (3/3) |
| n8n community node | PASS | lint, tests (3/3), and build completed; upstream `n8n-workflow` source-map warnings only |
| Backend pytest suite | BLOCKER | current host has no `pytest`, SQLAlchemy, asyncpg, or Pydantic installed |
| Docker build/startup | BLOCKER | current host has neither Docker nor Podman |

## Audit remediation performed

- OAuth initiation now requires `SOCIAL_OAUTH_REDIRECT_BASE_URL`; caller input
  must match `https://<backend>/v1/social/accounts/<provider>/callback` exactly.
- OAuth callback query fields are bounded and format-validated. The public-path
  exemption now only matches the exact callback route, and OpenAPI declares
  that callback as state-authenticated rather than bearer-authenticated.
- Schedules reject past and naive timestamps, validate IANA zones, normalize to
  UTC, and recover from a concurrent unique-schedule insert race.
- Token repository get/save/revoke operations additionally constrain through
  `social_accounts.workspace_id`, protecting SQLite and privileged database
  roles in addition to RLS.
- Stale worker claims are retried or failed after a configurable lease timeout
  while retaining the same provider idempotency key.
- Social readiness now requires the complete Phase 1 table set rather than only
  `social_accounts`; it reports missing tables without attempting migration.
- `0002_social_rls.sql` has explicit child-table `WITH CHECK` policies.
  `0003_social_integrity_postgres.sql` adds `updated_at` triggers, state checks,
  and triggers that reject cross-workspace relationship links.

## Migration review

Apply the files in numeric order in a controlled deployment transaction:

1. `app/social/migrations/0001_social_foundation_postgres.sql`
2. `app/social/migrations/0002_social_rls.sql`
3. `app/social/migrations/0003_social_integrity_postgres.sql`

They are additive and transactional. They create JSONB columns, intentional
indexes, foreign keys, uniqueness constraints, RLS policies, and integrity
triggers. Do not set `SOCIAL_AUTO_MIGRATE=true` in production; the application
uses it only for local SQLite/test metadata creation and does not execute SQL
migrations at normal startup.

The audit could not execute the SQL against PostgreSQL. In particular, do not
assume a table owner proves RLS: use a non-owner application role with table
grants, set `app.workspace_id` transaction-locally, and prove Workspace A cannot
read or write Workspace B rows and child rows.

## Required database validation script

Use a disposable PostgreSQL/Supabase project only, never production data.

1. Apply 0001, 0002, then 0003 and inspect `pg_constraint`, `pg_indexes`, and
   `pg_trigger` for each social table.
2. Create two workspaces and a non-owner application role. Within separate
   transactions call `set_config('app.workspace_id', 'workspace-a', true)` and
   `set_config('app.workspace_id', 'workspace-b', true)`.
3. Create account/post/target/job/token-reference/metric data in both tenants.
   Attempt select, update, delete, and insert cross-links from each tenant.
4. Verify policy `USING` and `WITH CHECK` reject all cross-tenant actions,
   including tokens, capabilities, post media, schedules, metrics, and attempts.
5. Exercise duplicate post/job idempotency keys with equal and unequal request
   fingerprints; run concurrent schedule creates; simulate a stale active job.
6. Run the PostgreSQL-gated integration test suite using
   `SOCIAL_TEST_DATABASE_URL` and a database role that cannot bypass RLS.

## Security findings

### BLOCKER — tenant identity is an API-key identifier

Phase 1 uses `AuthContext.api_key_id` for both `workspace_id` and `user_id`.
That protects different API keys from one another, but a shared role key used
by several frontend users is a shared social tenant. Before enabling
multi-user/social production publishing, introduce authoritative `users`,
`workspaces`, `workspace_members`, and asset ownership; resolve the workspace
server-side from the authenticated human principal/API key association.

### BLOCKER — media asset ownership cannot be enforced yet

The existing media engine has no durable workspace-aware asset repository.
`social_posts.media_asset_id` is therefore an opaque reference. Before real
publishing, create/integrate the authoritative media asset table and enforce:

- the creator/user owns or can access the asset;
- the asset belongs to the resolved workspace;
- a variant belongs to the source asset and the same workspace;
- post media references inherit the post tenant;
- provider worker fetches use an authorized, durable asset locator.

### WARNING — callback completion UX

OAuth provider callbacks terminate on the Hugging Face backend and return the
safe account representation. This keeps client secrets server-only, but a
production UI should issue a short-lived server-side completion ticket and
redirect to an allow-listed Vercel frontend completion page. Do not accept
arbitrary frontend redirect URLs.

### WARNING — trusted worker database role

Schedulers claim jobs without a tenant setting by design. The worker database
credential must be a trusted role that can process cross-tenant due work; a
browser-facing or RLS-restricted role will not work for this path. Document and
test the exact Supabase/Postgres role before deployment.

## Environment review

Backend secrets are not declared with public names. Provider credentials,
Supabase service-role key, `SOCIAL_OAUTH_ENCRYPTION_KEY`, and server API tokens
remain backend-only. The frontend example exposes URLs and feature flags only;
it uses `MEDIAROUTER_*` (without `NEXT_PUBLIC_`) for server-side backend keys.

For social production, set:

```env
SOCIAL_DATABASE_URL=postgresql+asyncpg://...
SOCIAL_AUTO_MIGRATE=false
SOCIAL_OAUTH_ENCRYPTION_KEY=<32-or-more-random-bytes>
SOCIAL_OAUTH_REDIRECT_BASE_URL=https://<hugging-face-backend>
SUPABASE_VAULT_ENABLED=true
```

Do not configure any optional provider credential until its adapter and provider
review are complete. Application startup must still work without them; social
operations will truthfully report unavailable/foundation capabilities.

## Docker and deployment

The Dockerfile targets Python 3.10, port 7860, and copies `app/`, so all social
migrations ship in the image. Docker was unavailable on this Android/Termux
host, so the following remains mandatory before release:

```sh
docker build -t mediarouter-social-audit:local .
docker run --rm -p 7860:7860 \
  -e AUTH_ENABLED=false \
  -e SOCIAL_AUTO_MIGRATE=false \
  -e SOCIAL_ENABLED=true \
  mediarouter-social-audit:local
curl -fsS http://127.0.0.1:7860/health
```

Confirm startup succeeds without optional social provider credentials, no
database schema is created/mutated by the social service, and existing media
routes retain their previous behavior.

## Phase 2 prerequisites

1. A disposable PostgreSQL/Supabase CI database and non-owner RLS test role.
2. Successful execution of every migration and Workspace A/B isolation test.
3. Native workspace, membership, and asset/variant ownership integration.
4. Container build/startup verification on Python 3.10.
5. Provider-specific security review before each adapter: OAuth scopes,
   redirect registration, PKCE, token exchange, refresh/revocation, upload,
   provider idempotency, webhook signature validation, rate limits, and error
   redaction.
6. A controlled OAuth callback completion redirect to the Vercel application.
7. Live API/MCP/n8n/SDK contract tests against the deployed OpenAPI schema.
