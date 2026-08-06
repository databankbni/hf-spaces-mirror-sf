# TikTok production readiness (Phase 4C)

This document is the Phase 4C implementation and verification record for
TikTok. It covers the Phase 4A Login Kit foundation, Phase 4B Direct Post video
publishing, and Phase 4C analytics and hardening. It does not cover X,
LinkedIn, Telegram, WhatsApp, or any Phase 5 work.

The official TikTok documentation and endpoint contracts referenced here were
reviewed on 2026-07-31. Passing mocked tests proves MediaRouter behavior against
those contracts; it does not prove that a particular TikTok application has
been approved or that live provider behavior is available to that application.

## Architecture

```text
frontend / REST / MCP / TypeScript SDK / Python SDK / n8n
                              |
                         SocialService
              / accounts / jobs / analytics / scheduler
                              |
       OAuthService -- TokenService -- SocialProviderAdapter
                              |
                         TikTokProvider
                              |
 Login Kit / Display API / official Content Posting API / upload host
```

TikTok remains inside `/v1/social` and the existing SocialService architecture.
Provider-specific logic is confined to the adapter and typed target metadata.
SocialPost, SocialTarget, SocialJob, MediaAsset, MediaVariant, scheduler,
RetryService, idempotency, AuditService, MCP, n8n, and both SDKs remain shared.

## OAuth, scopes, and account connection

The confidential web flow uses TikTok Login Kit v2. MediaRouter creates a
cryptographically random, expiring, single-use state bound to provider,
workspace, user, and exact backend redirect URI. The callback consumes state
atomically before code exchange. A wrong provider, workspace, redirect,
expired state, or replay cannot reach token exchange. TikTok's current web
Login Kit contract does not define PKCE for this confidential-client flow;
MediaRouter does not send undocumented mobile/desktop PKCE fields.

OAuth authorization is deliberately separated by purpose:

| Purpose | Scopes requested |
|---|---|
| connection | `user.info.basic` |
| publishing | `user.info.basic`, `video.publish` |
| analytics | `user.info.basic`, `video.list` |

Normal connection and publishing never silently request `video.list`.
Analytics returns
`TIKTOK_ANALYTICS_ADDITIONAL_AUTHORIZATION_REQUIRED` with the required scope
when the connected credential lacks it. Publishing similarly requires an
explicit publishing authorization.

The callback discovers the account with official `/v2/user/info/` and persists
TikTok `open_id` as the stable application-scoped identity. Duplicate
workspace/provider/external-ID connections are prevented by the shared unique
constraint. Reconnect updates that identity; disconnect uses the official
revoke endpoint and invalidates local credentials.

## Token handling and redaction

TokenService is the only credential persistence and retrieval layer. It stores
access/refresh tokens, expiry, and granted scopes; handles provider-reported
rotation; and maps an unusable token to `SOCIAL_REAUTH_REQUIRED`.

Credentials are excluded from public Pydantic views. Recursive sanitization is
applied before provider metadata, raw analytics, and audit metadata are
persisted or returned. Structured log formatting redacts sensitive keys and
credential-shaped strings, including bearer and query/form token forms. n8n
also sanitizes provider/SDK errors before returning Continue On Fail output.
Tokens and client secrets must never be copied into frontend environment
variables, browser storage, MCP arguments/results, SDK objects, or n8n
credentials.

## Publishing and media validation

Direct Post is fail-closed behind `TIKTOK_DIRECT_POST_ENABLED`. Enabling the
flag does not grant TikTok product access or application approval. A complete
publish uses only the current official endpoints:

1. `/v2/post/publish/creator_info/query/` for creator-specific options;
2. `/v2/post/publish/video/init/` with `FILE_UPLOAD`;
3. sequential ranged `PUT` requests to TikTok's validated upload host; and
4. `/v2/post/publish/status/fetch/` for reconciliation.

The service verifies workspace ownership of account, post, target, job, asset,
and selected variant before touching the provider. Fresh FFprobe output is
validated for readable file, MIME/container, codec, duration, frame rate,
dimensions, finite aspect ratio, size, and optional audio codec. MediaRouter
does not silently alter media. Callers may create a compatible MediaVariant
through the existing FFmpeg/template pipeline and publish that owned variant.

Large video is streamed in TikTok-compliant sequential chunks; it is never
loaded into one application-wide buffer. The durable encrypted provider state
tracks initialization, publish ID, upload session, byte plan, and committed
offset.

## Scheduling and status reconciliation

TikTok native scheduling is not advertised. The shared MediaRouter scheduler
stores canonical UTC and the supplied IANA timezone, then starts the same
Direct Post workflow when due.

Official publishing statuses normalize as follows:

| TikTok | MediaRouter |
|---|---|
| `PROCESSING_UPLOAD`, `PROCESSING_DOWNLOAD`, `SEND_TO_USER_INBOX` | `PROCESSING` |
| `PUBLISH_COMPLETE` | `PUBLISHED` |
| `FAILED` | `FAILED` |
| unknown/invalid/unqueryable publish ID | `UNAVAILABLE` |

`publish_id` remains the private reconciliation identifier. When TikTok returns
public post IDs after completion, they are stored separately as safe provider
metadata. TikTok currently exposes no supported delete endpoint for this
workflow, so `delete_post=false` and MediaRouter never fabricates deletion.

## Analytics

With explicit `video.list` consent, the adapter calls the official Display API:

```text
POST https://open.tiktokapis.com/v2/video/query/
```

Queries are limited to public TikTok video IDs owned by the authorized user.
MediaRouter normalizes only provider-returned `view_count`, `like_count`,
`comment_count`, and `share_count` into `social_post_metrics`. Safe original
fields are retained in `raw_metrics` JSONB. Missing values remain missing; no
metric is inferred or fabricated. The analytics service resolves the public
video ID produced by status reconciliation and does not mistake the private
`publish_id` for a Display API video ID.

Analytics capability is available only when the adapter implementation and
backend configuration exist. Per-account execution additionally checks the
stored `video.list` grant and returns a structured unavailable response when
additional authorization is required.

## Retries and idempotency

HTTP 429, 500, 502, 503, 504, and network timeouts are transient and use the
shared bounded backoff/attempt policy. Ordinary 400, invalid metadata/media,
unsupported operations, and permission failures fail immediately. A 401 gets
one TokenService refresh/retry path and then requires reauthorization; there is
no infinite retry loop.

The request idempotency key and payload fingerprint identify one logical post
and job. The same key and same payload returns that operation. The same key and
a different payload returns `SOCIAL_IDEMPOTENCY_CONFLICT`. Worker retries and
restarts reuse the original job.

Before TikTok initialization, the worker durably records an encrypted
`tiktok_init_started` marker. After initialization, it persists the publish ID
and upload recovery state before proceeding. On restart it reconciles/resumes
the existing operation. If TikTok may have accepted initialization but the ID
could not be persisted, MediaRouter fails closed instead of submitting again;
TikTok offers no client idempotency key or lookup-by-client-key endpoint that
could safely prove otherwise.

## RLS and service-role boundary

All service methods require the caller's workspace and all repositories scope
queries to it. Tests cover cross-workspace access to TikTok accounts, posts,
targets, jobs, media assets, and analytics. Unauthorized access is normalized
as not found/invalid and never yields another tenant's identifiers or metrics.

Production must apply the additive Postgres migrations and RLS policies. A
service-role connection bypasses database RLS by design and therefore belongs
only in trusted backend workers; it must never be exposed to REST clients,
frontend code, SDKs, MCP clients, or n8n. SQLite tests validate service-layer
workspace enforcement but are not a substitute for a live Postgres RLS test.

## MCP, n8n, SDKs, and frontend

MCP exposes the existing generic tools, including `social.get_analytics`, and
enforces social scopes before executing actions. It contains no TikTok token or
publishing implementation.

The n8n Social node discovers providers/accounts/capabilities dynamically,
supports single items, batches, per-item idempotency, and Continue On Fail, and
uses only the MediaRouter API key. Continue On Fail retains original item JSON
and adds a redacted normalized error. TikTok credentials never enter node
configuration or output.

The TypeScript and Python SDKs keep `client.social` as the canonical surface
for provider discovery, accounts, posts, jobs, schedules, publish options, and
analytics. Typed TikTok metadata adds no credential properties.

The frontend reads account and capability data from the backend. It supports
explicit publishing/analytics authorization, account reconnect/disconnect,
creator-specific privacy/options, validation errors, publish/schedule status
polling, retry display, and analytics rendering. It does not keep a static
TikTok capability table or provider token in browser storage.

## Deployment and TikTok approval

Required backend configuration:

```dotenv
TIKTOK_CLIENT_KEY=
TIKTOK_CLIENT_SECRET=
TIKTOK_REDIRECT_URI=https://api.example.com/v1/social/accounts/tiktok/callback
TIKTOK_DIRECT_POST_ENABLED=false
TIKTOK_UPLOAD_CHUNK_BYTES=10000000
TIKTOK_REQUEST_TIMEOUT_SECONDS=60
TIKTOK_PROCESSING_POLL_SECONDS=30
SOCIAL_OAUTH_ENCRYPTION_KEY=
RUN_TIKTOK_INTEGRATION_TESTS=false
```

Production additionally requires a TikTok developer application with Login
Kit, Content Posting API Direct Post approval, the approved redirect/domain and
legal URLs, reviewed scope use, compliant UX/branding/content disclosures, and
approved test or production creators. The application must separately justify
`video.publish` and `video.list`. An unaudited client may be restricted to test
users or private posts. Environment variables configure MediaRouter; they do
not confer TikTok approval.

The Docker contract exposes and starts the API on `PORT=7860`. Normal CI must
leave live tests disabled. A dedicated live test run additionally requires
`TIKTOK_TEST_ACCESS_TOKEN`, `TIKTOK_TEST_VIDEO_PATH`, explicit
`TIKTOK_TEST_ALLOW_PUBLISH=true`, and the granted-scope declaration. The smoke
test creates only a `SELF_ONLY` post because the official API does not provide
the implemented deletion capability.

## Optional live integration

Run only against a dedicated approved application and test creator:

```bash
RUN_TIKTOK_INTEGRATION_TESTS=true \
TIKTOK_TEST_ALLOW_PUBLISH=true \
TIKTOK_TEST_GRANTED_SCOPES='user.info.basic video.publish video.list' \
pytest -q tests/test_tiktok_production.py
```

The opt-in suite verifies account discovery, creator options, actual media
upload, terminal status, and analytics when `video.list` is granted. The normal
test suite never requires live credentials or provider traffic.

## Known limitations and risks

- Direct Post and live account behavior depend on TikTok review and account
  eligibility; a configuration flag cannot validate either.
- No official deletion capability is implemented or advertised.
- No native TikTok scheduling is implemented or advertised.
- Photo/draft posting is outside the implemented capability set.
- Analytics is limited to the four official Display API video counters and
  requires public IDs plus explicit `video.list` consent.
- TikTok provides no client idempotency key for Direct Post initialization, so
  the ambiguous acceptance window is handled fail-closed and may require
  operator investigation.
- Provider API changes, application review status, quotas, moderation, and
  regional restrictions remain external operational risks.

## Final Phase 4 audit (2026-07-31)

| Area | Classification | Evidence / limitation |
|---|---|---|
| Phase 4A OAuth/account discovery implementation | PASS | Official v2 endpoints, single-use bound state, TokenService, duplicate prevention, mocked security tests |
| Phase 4B Direct Post implementation | PASS | Official init/chunk/status workflow, validation, durable recovery, mocked publishing tests |
| Analytics implementation | PASS | Official `video/query`, explicit `video.list`, normalized persistence tests |
| Token/output/log/audit redaction | PASS | Recursive schema/persistence/log/n8n redaction tests |
| Service-layer workspace isolation | PASS | Account/post/target/job/asset/analytics cross-workspace tests |
| PostgreSQL RLS runtime | NOT VERIFIED | No live Postgres/Supabase service-role/RLS environment supplied |
| OAuth live consent and invalid-code behavior | NOT VERIFIED | Mocked contract/security coverage exists; no dedicated live TikTok credentials supplied |
| Idempotency/restart/retry logic | PASS | Same/different key, bounded retry matrix, timeout and fail-closed recovery coverage |
| MCP contract/scope enforcement | PASS | Generic tool registration and pre-execution scope test |
| n8n | PASS | 6 tests, TypeScript lint, build, and package dry-run |
| TypeScript SDK | PASS | 6 tests, type check, build, and package dry-run |
| Python SDK | PASS | 6 tests and Python compilation |
| Frontend | PASS | 70 tests, zero-warning lint, type check, and optimized production build |
| Backend full suite in target Python 3.10/Linux | NOT VERIFIED | Current host is Android/Python 3.14 and cannot resolve/build the pinned production dependency set |
| Live TikTok publish/status/analytics | NOT VERIFIED | Opt-in suite exists; credentials and application approval were not supplied |
| Docker image/runtime health check | NOT VERIFIED | Docker is unavailable on the validation host; Dockerfile uses port 7860 |
| YouTube/Meta and media-tool runtime regression | WARNING | Shared code is compilation/client-test covered, but full backend and Docker runtime gates remain unavailable on this host |

There are no known code-level Phase 4 blockers from the checks that completed.
However, Phase 4 must **not** be called production-ready or fully certified
until the critical NOT VERIFIED items—live TikTok, target-runtime backend,
Postgres RLS, and Docker—pass in the deployment environment.
