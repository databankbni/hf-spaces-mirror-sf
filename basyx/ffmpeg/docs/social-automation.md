# MediaRouter Social Automation

## Scope and architecture

Phase 1 added a bounded `app/social/` domain without changing the existing media pipeline. Phase 2 implements YouTube through that domain:

```text
Upload / URL → validation → FFmpeg / yt-dlp / Whisper → template → asset
                                                                  │
                                                                  ▼
media variant → social post → independent targets → durable jobs → provider adapter
```

REST, MCP, workers, the TypeScript/Python SDKs, n8n, and the Next.js application are thin transports over the same `SocialService` domain facade. Provider-specific calls belong only in `app/social/providers/`.

All eight requested providers are registered. YouTube reports `implementation_status: implemented` and is `available` only when its backend Google client configuration is present. The remaining providers report `implementation_status: registered`, no publishing capabilities, and remain unimplemented. `available: false` distinguishes unavailable deployment configuration from implemented source code; no provider returns fake success.

## Provider model

| Provider | Connection | Account identity | Platform capabilities represented | Phase 1 adapter |
|---|---|---|---|---|
| YouTube | OAuth + PKCE | Channel ID | video upload/publish/status/delete and video statistics | Implemented |
| Facebook | Meta OAuth | Facebook Page | none exposed until implementation | Registered |
| Instagram | Meta OAuth | Professional Account | none exposed until implementation | Registered |
| TikTok | OAuth | Creator | none exposed until implementation | Registered |
| X | OAuth 2 | User | none exposed until implementation | Registered |
| LinkedIn | OAuth | Member or organization | none exposed until implementation | Registered |
| Telegram | Bot token | Bot/channel | none exposed until implementation | Registered |
| WhatsApp | Business API | Business account/phone number | none exposed until implementation | Registered |

Capabilities describe what a platform/account type can support. `available` describes whether MediaRouter has a working adapter. Consumers must evaluate both.

## Authentication, tenancy, and scopes

All `/v1/social` routes except the provider callback use the existing API-key middleware. Required scopes are:

- `social:accounts:read`, `social:accounts:write`
- `social:posts:read`, `social:posts:write`, `social:posts:publish`
- `social:schedules:read`, `social:schedules:write`
- `social:analytics:read`

The callback cannot send an API key. It is authorized by a cryptographically random, expiring, atomic single-use OAuth state record. Workspace/user values are loaded from that server-side record and are never trusted from callback query parameters.

The current backend has no durable human-user, profile, or workspace-membership database. It uses the authenticated API-key ID as its tenant/workspace boundary. Phase 2 adds a durable, workspace-scoped reference to existing MediaRouter output files for social publishing; it does not replace a future authoritative general asset service. Every account, post, job, output reference, campaign, and analytics query applies this boundary.

## OAuth and token security

OAuth state stores provider, tenant, initiating principal, exact callback URI, encrypted PKCE verifier, expiry, creation, and use time. Consumption is a conditional database update, so replay fails even under concurrent callbacks. When `SOCIAL_OAUTH_REDIRECT_BASE_URL` is configured, caller-supplied redirect URIs must match the server callback exactly.

Only `TokenService` may access provider credentials. In Supabase Vault mode, `social_account_tokens` stores Vault UUID references, expiry, scopes, type, and refresh/revocation timestamps. Access and refresh tokens stay in Vault. Local development can use a Fernet-encrypted payload protected by `SOCIAL_OAUTH_ENCRYPTION_KEY`; plaintext storage is never supported. Token values are absent from schemas, REST/MCP/SDK responses, audit metadata, and logs.

Apply migrations with a Supabase service-role database connection. RLS policies read the transaction-local `app.workspace_id`, which is set for every tenant-scoped account, token, post, job, and analytics operation. OAuth state is intentionally not a user-readable RLS resource: a provider callback has no user session, so its cryptographically random, expiring, atomic single-use state is its isolation boundary. Scheduler workers still require a trusted service role for cross-tenant claims; never expose that credential to a browser.

## Database migrations

Apply in order:

1. `app/social/migrations/0001_social_foundation_postgres.sql`
2. `app/social/migrations/0002_social_rls.sql`
3. `app/social/migrations/0003_social_integrity_postgres.sql`
4. `app/social/migrations/0004_youtube_media_assets.sql`

The first migration is additive and creates accounts/token references/capabilities, media variants, posts/targets/media, schedules, campaigns, jobs/attempts, OAuth state, webhook events, metrics, and social audit events with deliberate indexes and uniqueness constraints. The second enables tenant policies. The third adds database-owned `updated_at` maintenance and rejects cross-workspace relationship links. None drops customer data. At startup the service verifies that the complete Phase 1 table set exists but never applies SQL migrations itself. `SOCIAL_AUTO_MIGRATE=true` is for tests/local SQLite only and must remain false in production.

The Phase 2 migration is additive. It adds `social_media_assets` to bind a workspace to an already-published MediaRouter output and encrypted `provider_state_encrypted` on jobs for resumable upload session state. It does not create duplicate users, profiles, workspaces, or memberships.

## Job lifecycle, retries, and idempotency

Validated job transitions are:

```text
DRAFT → SCHEDULED → QUEUED → PREPARING → PROCESSING → UPLOADING → PUBLISHING → PUBLISHED
                                      ↘ RETRYING ↗                    ↘ FAILED
                         any active state → CANCELLED
```

Workers claim rows with `FOR UPDATE SKIP LOCKED` and change state in the claim transaction. Attempts are unique per job. Retryable failures are network errors and 429/500/502/503/504; 400, 403, media validation, capability, policy, and account-disconnect failures are terminal. A 401 attempts one refresh before requiring reauthorization. Backoff is immediate, 10 seconds, 30 seconds, 2 minutes, then 10 minutes, with jitter.

Post creation and publication accept `Idempotency-Key`. Keys are unique per tenant; a replay with the same payload returns the original object/jobs, while reuse with a different payload returns `SOCIAL_IDEMPOTENCY_CONFLICT`. Each target has its own job and state, so mixed outcomes become `partial_success` rather than failing successful targets. An active job abandoned by a process restart is reclaimed after `SOCIAL_JOB_STALE_AFTER_SECONDS`; the same provider idempotency key is retained for the retry.

Schedules require offset-aware timestamps plus a valid IANA timezone. The canonical instant is stored in UTC and the original timezone is retained.

## REST API

```text
GET    /v1/social/providers
GET    /v1/social/providers/{provider}/capabilities
GET    /v1/social/assets
POST   /v1/social/assets
GET    /v1/social/accounts
GET    /v1/social/accounts/{account_id}
POST   /v1/social/accounts/{provider}/connect
GET    /v1/social/accounts/{provider}/callback
POST   /v1/social/accounts/{account_id}/refresh
DELETE /v1/social/accounts/{account_id}
POST   /v1/social/posts
GET    /v1/social/posts
GET    /v1/social/posts/{post_id}
DELETE /v1/social/posts/{post_id}
POST   /v1/social/posts/{post_id}/publish
POST   /v1/social/posts/{post_id}/schedule
POST   /v1/social/posts/{post_id}/cancel
GET    /v1/social/jobs
GET    /v1/social/jobs/{job_id}
GET    /v1/social/accounts/{account_id}/analytics
GET    /v1/social/posts/{post_id}/analytics
```

OpenAPI contains typed Pydantic request/response schemas. Social errors use the standard nested error object and request ID.

## MCP, SDK, n8n, and frontend

MCP registers `social.list_providers`, `social.get_capabilities`, `social.list_media_assets`, `social.register_media_asset`, `social.list_accounts`, `social.get_account`, `social.create_post`, `social.publish_post`, `social.schedule_post`, `social.cancel_post`, `social.get_post`, `social.get_job`, and `social.get_analytics`. Each calls `SocialService` and requires both MCP transport access and the appropriate social scope.

The official SDKs expose `client.social` with provider/account/post/schedule/job/analytics operations. Typed X targets use `XPostMetadata` and may omit `media_asset_id` for text-only posts. The n8n `MediaRouter Social` node consumes this SDK only; it contains no provider HTTP client. Dynamic provider/account options, batch items, idempotency keys, and Continue On Fail follow existing node conventions.

The authenticated Next.js routes are `/social`, `/social/accounts`, `/social/posts`, `/social/calendar`, `/social/campaigns`, and `/social/analytics`. Provider/account/post state comes through the session-aware BFF. Provider credentials never use `NEXT_PUBLIC_*`.

## Environment

Required for production social persistence:

```env
SOCIAL_DATABASE_URL=postgresql+asyncpg://...
SOCIAL_AUTO_MIGRATE=false
SOCIAL_JOB_STALE_AFTER_SECONDS=900
SOCIAL_OAUTH_ENCRYPTION_KEY=<32+ random bytes>
SOCIAL_OAUTH_REDIRECT_BASE_URL=https://api.example.com
SUPABASE_VAULT_ENABLED=true
```

Provider credentials are backend-only: `GOOGLE_CLIENT_ID/SECRET`, `META_CLIENT_ID/SECRET`, `TIKTOK_CLIENT_KEY/SECRET`, `LINKEDIN_CLIENT_ID/SECRET`, `X_CLIENT_ID/SECRET`, `TELEGRAM_BOT_TOKEN`, and `WHATSAPP_CLIENT_ID/SECRET`. Provider callback values such as `TIKTOK_REDIRECT_URI`, `X_REDIRECT_URI`, and `LINKEDIN_REDIRECT_URI` are also backend configuration. Add only the providers being configured. Never place these values in frontend environment variables.

## Deployment and implemented providers

Hugging Face continues to bind `PORT=7860`; the social worker is CPU-light and introduces no GPU requirement. Missing social schema/provider configuration logs a clear warning and leaves existing media endpoints operational. Basic startup does not require Supabase.

YouTube Phase 2 implements token exchange, channel discovery, upload, publish/status reconciliation, deletion, and video statistics. X Phase 5B implements official X API v2 text/reply, image, GIF, video, MediaRouter scheduling, status reconciliation, idempotency recovery, and deletion. See [social-youtube.md](social-youtube.md) and [social-x-publishing.md](social-x-publishing.md) for provider setup, media requirements, metadata, retries, scheduling, quotas, limitations, and live-test status. AI caption/hashtag generation, campaign automation, advanced analytics, content intelligence, reposting, and AI video generation remain out of scope.
