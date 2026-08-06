# X production readiness (Phase 5C)

Phase 5C adds official X public-post analytics, hardens and validates the
existing X OAuth/publishing boundary, supplies opt-in live integration tests,
and records an evidence-based certification result. It does not implement
LinkedIn, Telegram, WhatsApp, or any Phase 6 capability.

This contract was re-verified on 2026-08-01 against the official X API. The
live schema at [api.x.com/2/openapi.json](https://api.x.com/2/openapi.json)
reported version `2.167`. Relevant official documentation:

- [OAuth 2.0 Authorization Code with PKCE](https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code)
- [Get my User](https://docs.x.com/x-api/users/get-my-user)
- [Create Post](https://docs.x.com/x-api/posts/create-post)
- [Get Post by ID](https://docs.x.com/x-api/posts/get-post-by-id)
- [Delete Post](https://docs.x.com/x-api/posts/post-delete-by-post-id)
- [Media upload](https://docs.x.com/x-api/media/introduction)
- [X API access and pricing](https://docs.x.com/x-api/getting-started/pricing)

Only official `api.x.com` and `x.com/i/oauth2/authorize` endpoints are used.
There is no scraping, unofficial API, OAuth 1.0a fallback, or legacy v1.1 media
transport.

## Architecture

```text
frontend / REST / MCP / TypeScript SDK / Python SDK / n8n
                              |
                         SocialService
                / OAuth / publish / analytics
                              |
       OAuthService -- TokenService -- AnalyticsService
                              |
                       SocialPublisher
                              |
                          XProvider
                              |
                     official X API v2
```

All public operations remain under `/v1/social`. The provider adapter owns X
protocol details, while the existing services retain tenant checks, state,
credential access, scheduling, durable jobs, retry, idempotency, audit, and
metrics persistence. MCP, n8n, both SDKs, and the frontend contain no X token
or X API client.

## OAuth, scopes, and token management

MediaRouter uses the shared OAuth state system. State is random, expiring,
single-use, and bound to provider, workspace, initiating user, PKCE verifier,
and the exact backend-owned redirect URI. X OAuth 2.0 requires S256 PKCE in
this implementation. Provider mismatch, replay, expiry, redirect mismatch,
missing verifier, rejected verifier, and invalid authorization code fail
closed.

The normal connection requests:

| Scope | Purpose |
|---|---|
| `tweet.read` | Account/post reads and public post analytics |
| `users.read` | Authenticated account discovery |
| `offline.access` | Official refresh-token lifecycle |

Publishing is a separate explicit authorization purpose and requests
`tweet.write` and `media.write`. Phase 5C analytics does **not** expand OAuth
consent: it uses `tweet.read`, which is already present in the normal
connection. The adapter never requests `non_public_metrics`, `organic_metrics`,
or `promoted_metrics` and does not infer them.

TokenService is the only component that retrieves X credentials. It encrypts
the local payload or uses the existing Supabase Vault integration, records
expiry/scopes/token type, preserves an official refresh token during rotation,
and marks revoked credentials unusable. A rejected, expired, missing, or
revoked credential becomes `SOCIAL_REAUTH_REQUIRED`. Only one refresh-first
retry is allowed for a 401; there is no infinite refresh loop.

Tokens, refresh tokens, client secrets, authorization headers, OAuth codes,
and confidential provider state are excluded from REST models, frontend
payloads/browser storage, MCP results, n8n output, SDK models, exceptions,
structured logs, provider metadata, and audit records. Server-owned job
recovery state is encrypted separately and omitted from `SocialJobView`.

## Text and media publishing

Phase 5B remains the publishing implementation. It accepts strict Pydantic
metadata for text and replies, validates provider IDs, and rejects unknown X
payload fields. Text-only posts call official `POST /2/tweets`.

A workspace-owned MediaAsset/MediaVariant is re-probed at worker time before
upload. MIME, codec, container, dimensions, duration, aspect ratio, frame rate,
file size, pixel format, scan type, and audio compatibility are checked without
silently modifying the file. Compatible variants continue to come from the
shared FFmpeg/template pipeline.

JPEG, PNG, and WEBP use bounded one-shot v2 media upload. Animated GIF and MP4
video use initialize, streamed chunk append, finalize, and processing-status
endpoints. Large media is not loaded wholly into memory. The current request
model exposes one attachment even though X may permit more photos; capability
metadata reports the implemented limit, not the provider maximum.

## Scheduling and lifecycle

X native scheduling is not implemented or advertised. MediaRouter stores an
offset-aware input as canonical UTC, preserves its IANA timezone, and queues
the existing job when due.

The shared worker uses:

```text
QUEUED -> PREPARING -> PROCESSING -> UPLOADING -> PUBLISHING -> PUBLISHED
                                      |              |
                                      +-> RETRYING <-+
                                              |
                                            FAILED
```

Retries retain one logical post, target, and job. Encrypted upload offsets,
media identity, and the pre-submit marker survive worker restart.

## Status reconciliation and deletion

`GET /2/tweets/{id}` is normalized as:

| Provider response | Status |
|---|---|
| Valid post resource | `PUBLISHED` |
| 404 after a known external ID | `DELETED` |
| Successful response without a usable resource | `UNAVAILABLE` |
| Permanent job/provider rejection | `FAILED` |

Provider metadata passes through the recursive credential redactor. Deletion
uses official `DELETE /2/tweets/{id}` only after tenant-scoped post, target,
account, external-ID, and capability validation. A 200 response must explicitly
confirm `data.deleted=true`; 404 is idempotent already-deleted success.

X does not accept a MediaRouter idempotency key. Before Create Post, the worker
durably records submission time, text/reply identity, and uploaded media keys.
If X accepts a request but the response or database commit is lost, recovery
uses the authenticated user's official timeline and matches the exact bounded
identity. An uncertain empty/lagging read fails closed and retries
reconciliation; it never blindly submits another post.

## Analytics

Phase 5C implements only public metrics returned by official
`GET /2/tweets/{id}` with:

```text
tweet.fields=author_id,created_at,public_metrics
expansions=attachments.media_keys
media.fields=media_key,type,public_metrics
```

Normalization is presence-based:

| X public value | `social_post_metrics` |
|---|---|
| `impression_count` | `impressions` |
| `like_count` | `likes` |
| `reply_count` | `comments` |
| `retweet_count` | `shares` |
| one returned media `view_count` | `views` |
| post `created_at` | `published_at` |

`quote_count`, `bookmark_count`, and returned media public metrics remain in
sanitized `raw_metrics` JSONB. Quote count is not added to shares, missing
fields are not converted to zero, and multiple media view counters are not
summed or guessed. Missing public metrics or a post unavailable to the
authorized account returns a structured unavailable result and creates no
fabricated snapshot.

Analytics capability is advertised only when X OAuth is fully configured and
the account's TokenService scope metadata contains `tweet.read`. Account-level
aggregate analytics are not represented by the existing post-target metrics
model and remain unavailable rather than being fabricated.

## Retries and error normalization

| Provider outcome | MediaRouter result | Retry |
|---|---|---|
| 429 | `SOCIAL_RATE_LIMITED` | bounded |
| 500, 502, 503, 504, timeout | temporary provider failure | bounded |
| 401 / revoked token | `SOCIAL_REAUTH_REQUIRED` | one refresh-first attempt |
| 403 / insufficient scope | `SOCIAL_PERMISSION_DENIED` | no |
| 400 invalid metadata | `SOCIAL_PUBLISH_FAILED` | no |
| invalid media | `SOCIAL_MEDIA_INVALID` | no |
| unavailable access-tier operation | `SOCIAL_CAPABILITY_UNSUPPORTED` | no |

Backoff and the attempt ceiling come from the shared RetryService. Provider
response bodies are not reflected into public exceptions.

## Idempotency and RLS

`(workspace_id, Idempotency-Key)` constraints and request fingerprints return
the same logical post/job for the same payload and
`SOCIAL_IDEMPOTENCY_CONFLICT` for a changed payload. Worker retries do not
create new jobs.

Application queries scope accounts, posts, targets, jobs, media assets, and
metrics to the authenticated workspace. PostgreSQL RLS is enabled for parent
tables and child resources. Migration `0004_youtube_media_assets.sql` already
adds `USING` and `WITH CHECK` isolation to the later-added
`social_media_assets`; migration `0002_social_rls.sql` protects
`social_post_metrics` through its owning post. Trusted cross-workspace worker
operations are confined to explicitly named backend-only repository methods.
The production database role and service-role policy must still be proven
against a real non-owner PostgreSQL role before certification.

## MCP, n8n, SDKs, and frontend

The common MCP surface supports X through SocialService:

- `social.list_providers`
- `social.get_capabilities`
- `social.list_accounts`
- `social.create_post`
- `social.publish_post`
- `social.schedule_post`
- `social.get_job`
- `social.get_analytics`

Each tool uses the central API-key authentication, scope policy, and workspace
context. X credentials are not MCP arguments or results.

The MediaRouter Social n8n node dynamically discovers providers/accounts and
passes typed post JSON to `client.social`. It supports text, image/video asset
references, publish, schedule, batch, Continue On Fail, and item-specific
idempotency keys. Its only credential is a MediaRouter API credential; provider
failures are redacted.

TypeScript and Python SDKs continue to expose `client.social`. Their generic
analytics models retain normalized fields and `raw_metrics`. No SDK includes
X transport or credential fields.

The frontend consumes backend provider capabilities and metrics. It renders X
accounts, capability-driven text/media/reply controls, schedules, job polling,
retry/error state, reconnect/disconnect, and normalized analytics without
static X entitlement assumptions. Provider tokens never enter browser state or
storage.

## Deployment and X access requirements

Backend-only configuration:

```dotenv
X_CLIENT_ID=
X_CLIENT_SECRET=
X_REDIRECT_URI=https://api.example.com/v1/social/accounts/x/callback
X_PUBLISHING_ENABLED=false
X_UPLOAD_CHUNK_BYTES=5242880
X_REQUEST_TIMEOUT_SECONDS=60
X_MEDIA_PROCESSING_POLL_SECONDS=5
X_MEDIA_PROCESSING_TIMEOUT_SECONDS=300
RUN_X_INTEGRATION_TESTS=false
```

`X_PUBLISHING_ENABLED` is an operator fail-closed assertion, not an entitlement
probe. Set it to true only after the X Developer Console confirms OAuth 2.0
Web App configuration, exact callback, Read and Write permission, `tweet.write`
and `media.write` authorization, media endpoint availability, current API
credits/billing, and applicable policy compliance. Environment variables alone
do not grant API access.

The container starts Uvicorn on `0.0.0.0:7860`; production must expose
`PORT=7860`, use the target Python/Linux image, apply migrations in order, use
HTTPS, and leave `SOCIAL_AUTO_MIGRATE=false`. Secrets belong in the deployment
secret store, never a committed `.env`.

## Optional live integration

Normal CI keeps live traffic disabled. Use a dedicated account and explicit
cleanup consent:

```bash
RUN_X_INTEGRATION_TESTS=true \
X_LIVE_TEST_ALLOW_PUBLISH=true \
X_LIVE_TEST_DELETE=true \
X_LIVE_TEST_ACCESS_TOKEN='<dedicated token>' \
pytest -q tests/test_x_live.py
```

Optional `X_LIVE_TEST_REFRESH_TOKEN` verifies official refresh. A fresh
`X_LIVE_TEST_AUTHORIZATION_CODE` must be paired with its
`X_LIVE_TEST_PKCE_VERIFIER` to exercise live code exchange. An optional
`X_LIVE_TEST_MEDIA_PATH` adds real image/video upload. The suite discovers the
account, creates text and optional media posts, reconciles status, reads public
analytics where returned, and deletes every created test post. Tokens are never
printed. Missing credentials produce a skip classified as **NOT VERIFIED**,
not PASS.

## Known limitations and risks

- X access, pricing, credits, quotas, and endpoint entitlement can change
  independently of a MediaRouter deployment.
- Live browser consent, publish, media, analytics, and delete behavior require
  a dedicated approved X project and remain external to mocked verification.
- Only public post metrics are implemented. Restricted non-public, organic,
  promoted, account-level, and ads metrics are unavailable.
- One X attachment is exposed by the current MediaRouter request model.
- Quote posting, polls, communities, edit, native scheduling, and multi-photo
  creation are not advertised.
- Timeline-based uncertain-submit reconciliation is fail-closed and can require
  operator investigation during provider read-after-write lag.
- PostgreSQL RLS, the trusted worker role, Docker startup, and native media
  binaries require deployment-environment verification.

## Final Phase 5 audit — 2026-08-01

The classifications below distinguish code/mocked contract evidence from live
provider and target-runtime certification. Phase 5 is **not certified
production-ready** while critical items remain NOT VERIFIED.

| Area | Classification | Evidence / limitation |
|---|---|---|
| Official X API v2 contract | PASS | Live official OpenAPI `2.167` and current endpoint documentation checked on 2026-08-01; no unofficial endpoint |
| Phase 5A OAuth/account implementation | PASS | Existing bound-state, PKCE, duplicate, discovery, invalid-code, redirect, and token tests; source compiles |
| Phase 5B text/media publishing implementation | PASS | Typed text/reply, one-shot/chunked media, validation, job, scheduling, delete, and recovery tests exist; source compiles |
| Phase 5C public analytics implementation | WARNING | Public-only request, normalization, unavailable behavior, sanitization, and persistence tests were added and source compiles; backend pytest could not execute on this host |
| Token/output/log/audit boundary | WARNING | Static access audit confirms TokenService is the only credential repository consumer and client suites expose no provider fields; backend redaction tests could not execute here |
| Service workspace isolation | NOT VERIFIED | Account/post/target/job/asset/analytics denial tests were added, but backend pytest and a production database were unavailable |
| PostgreSQL RLS runtime | NOT VERIFIED | Policies cover assets and metrics in migration source; no disposable non-owner PostgreSQL/Supabase role was supplied |
| OAuth live consent/revocation | NOT VERIFIED | Adversarial mocked coverage exists; no dedicated live X authorization grant was supplied |
| Live text/media/status/analytics/delete | NOT VERIFIED | Opt-in suite exists; credentials, project approval, credits, and destructive consent were not supplied |
| Idempotency and provider-success recovery | PASS | Same/different key and fail-closed uncertain Create Post tests prevent blind resubmission |
| Retry safety | WARNING | 429/5xx/timeout/401/403/400 matrix and bounded 401 refresh tests exist; this host could not execute backend pytest |
| Status reconciliation | WARNING | PUBLISHED/DELETED/UNAVAILABLE and credential-safe metadata tests exist; this host could not execute backend pytest |
| MCP runtime validation | NOT VERIFIED | Registration/scope/workspace/redaction test exists but backend runtime dependencies are absent on this host |
| n8n | PASS | 10/10 tests, TypeScript lint, build, and npm package dry-run passed |
| TypeScript SDK | PASS | 9/9 tests, type check, build, and npm package dry-run passed |
| Python SDK | PASS | 9/9 unittests and source compilation passed; wheel build is NOT VERIFIED because the stripped host lacks `build` |
| Frontend | PASS | 73/73 tests, zero-warning lint, type check, and optimized production build passed |
| Python source compilation | PASS | `compileall`/`py_compile` passed across backend, tests, and Python SDK using host Python 3.14 |
| Backend pytest/runtime | NOT VERIFIED | Backend dependencies, including pytest, were intentionally removed from the Termux host; they were not silently reinstalled |
| Docker image and `PORT=7860` health | NOT VERIFIED | Docker/Podman is unavailable on the current validation host; Dockerfile/static contract still requires review |
| YouTube, Meta, TikTok and media-tool compatibility | WARNING | No architecture was replaced and shared client suites/source compilation cover regressions; provider/backend/media-binary runtime remains unavailable here |

No executed check produced a FAIL and there is no identified code-level
BLOCKER in the implemented scope. However, the NOT VERIFIED live-provider,
PostgreSQL RLS, backend-runtime/MCP, Python wheel, and Docker gates prevent a
production-readiness claim and prevent marking the entire Phase 5
certification checklist complete.
