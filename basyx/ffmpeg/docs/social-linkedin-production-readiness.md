# LinkedIn production readiness (Phase 6C)

Phase 6C adds official LinkedIn post analytics, security and tenancy
hardening, optional live integration coverage, client validation, and an
evidence-based certification record for Phase 6A/6B. It does not implement
Telegram, WhatsApp, or Phase 7.

The official documentation below was re-checked on 2026-08-02. MediaRouter
pins LinkedIn Marketing API version `202607` and sends
`Linkedin-Version: 202607` plus `X-Restli-Protocol-Version: 2.0.0` to
versioned REST endpoints.

- [Marketing API versioning](https://learn.microsoft.com/en-us/linkedin/marketing/versioning)
- [Authorization code flow](https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow)
- [OpenID Connect](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2)
- [Organization access by role](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/organization-access-control-by-role?view=li-lms-2026-07)
- [Posts API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api?view=li-lms-2026-07)
- [Images API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/images-api?view=li-lms-2026-07)
- [Videos API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api?view=li-lms-2026-07)
- [Member post statistics](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/members/post-statistics?view=li-lms-2026-07)
- [Organization share statistics](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/share-statistics?view=li-lms-2026-07)
- [Community Management access](https://learn.microsoft.com/en-us/linkedin/marketing/increasing-access?view=li-lms-2026-07)

Only official `linkedin.com/oauth` and `api.linkedin.com` endpoints are used.
There is no scraping, unofficial API, browser automation, or legacy fallback.

## Architecture

```text
frontend / REST / MCP / TypeScript SDK / Python SDK / n8n
                              |
                         SocialService
             / accounts / publish / jobs / analytics
                              |
       OAuthService -- TokenService -- AnalyticsService
                              |
                       SocialPublisher
                              |
                      LinkedInProvider
                              |
        official OIDC / Marketing REST / upload hosts
```

Every public operation remains under `/v1/social`. The adapter owns LinkedIn
protocol details. Existing services continue to own state, tokens, workspace
authorization, jobs, scheduling, retry, idempotency, audit, metrics, and media
ownership. MCP, n8n, both SDKs, and the frontend contain no LinkedIn API client
or LinkedIn credential.

## OAuth, scopes, and account connection

MediaRouter reuses the shared OAuth state store. State is cryptographically
random, expiring, single-use, and bound to provider, workspace, initiating
user, requested account type, requested scopes, and exact backend redirect
URI. It is consumed atomically before code exchange.

LinkedIn's documented confidential-web authorization flow and OIDC metadata
do not advertise PKCE as of `202607`, so MediaRouter does not send an
undocumented challenge or verifier. Provider mismatch, replay, expiry,
redirect mismatch, invalid code, denied consent, and account-type switching
still fail closed through the common OAuth architecture.

Authorization is explicit by purpose and account type:

| Account type / purpose | Requested scopes |
|---|---|
| member connection | `openid profile` |
| organization discovery | `openid profile rw_organization_admin` |
| member publishing | connection scopes plus `w_member_social` |
| organization publishing | organization scopes plus `w_organization_social` |
| member analytics | connection scopes plus `r_member_postAnalytics` |
| organization analytics | organization scopes; `rw_organization_admin` is the documented statistics permission |

Publishing and analytics scopes are never silently appended to an ordinary
connection. The UI and clients initiate a new OAuth request with
`authorization_purpose=publishing` or `analytics` and an explicit account
type.

The member is discovered through official `GET /v2/userinfo` and persisted
with stable OIDC `sub`. Email is not persisted. Organization connection uses
the approved `organizationAcls` finder and Organizations API, requires an
approved administrator relationship, and persists numeric ID, vanity name,
safe logo, roles, and parent member. Discovered organizations remain pending
until the workspace explicitly selects them.

A member token is never assumed to authorize an organization. Organization
publishing validates both the stored write scope and an approved role. The
workspace/provider/account-type/external-ID constraint prevents duplicates.

## Token management and security

TokenService is the only credential persistence and retrieval layer. It stores
encrypted local payloads or Supabase Vault references, expiry, type, scopes,
revocation state, and a refresh token only when an approved LinkedIn partner
application receives one. Missing, expired, revoked, or rejected credentials
become `SOCIAL_REAUTH_REQUIRED`. A 401 receives at most one refresh-first
attempt.

Access tokens, refresh tokens, client secrets, authorization codes/headers,
and confidential recovery state are excluded from REST, frontend/browser
storage, MCP, n8n, SDK models, exceptions, structured logs, provider metadata,
`raw_metrics`, and audit records. Provider-controlled values pass through
recursive sensitive-key and credential-text redaction. Encrypted job recovery
state is omitted from public job views.

## Publishing and media

Phase 6B accepts strict typed metadata for member or organization text, one
JPG/PNG/GIF image, one compatible MP4 video, or one link/article. Link metadata
is caller supplied; MediaRouter does not scrape or fabricate previews.

Before upload, the worker re-checks account/asset ownership and re-probes the
MediaAsset or MediaVariant. It validates readability, registered size, MIME,
container, codec, dimensions, pixel count, GIF frames, duration, frame rate,
video size, and audio compatibility. It never silently alters media. Compatible
variants continue to come from the existing FFmpeg/template pipeline.

Images use official initialize-upload and a streamed PUT. Videos use
initialize upload, provider byte ranges, streamed part PUTs, persisted ETags,
finalize upload, and bounded processing polling. Upload hosts, URL expiry, and
byte ranges are validated; large files are not loaded wholly into memory.

Posts API creation validates the returned `x-restli-id` URN before persistence.
Safe external URL, author URN, content type, version, status source, and
timestamps may be retained.

## Scheduling, lifecycle, status, and deletion

LinkedIn native scheduling is not advertised. MediaRouter stores canonical UTC,
preserves the IANA timezone, and starts the durable job when due.

```text
QUEUED -> PREPARING -> PROCESSING -> UPLOADING -> PUBLISHING -> PUBLISHED
                                      |              |
                                      +-> RETRYING <-+
                                              |
                                            FAILED
```

With an explicitly authorized read scope, Posts API lifecycle states normalize
as follows:

| LinkedIn | MediaRouter |
|---|---|
| `PUBLISHED` | `PUBLISHED` |
| `PUBLISH_REQUESTED`, `PROCESSING`, `DRAFT` | `PROCESSING` |
| `PUBLISH_FAILED` | `FAILED` |
| 404 for a persisted URN | `DELETED` |
| unknown lifecycle | `UNAVAILABLE` |

Without a read scope, MediaRouter does not expand consent. A validated 201
acknowledgement remains the status source. Deletion calls the official Posts
DELETE only after workspace, post, target, account, external URN, capability,
and authorization checks; 404 is idempotent already-deleted success.

## Analytics

Phase 6C separates member and organization analytics and only normalizes
documented provider values.

### Member posts

With explicit `r_member_postAnalytics`, MediaRouter calls official
`GET /rest/memberCreatorPostAnalytics` with `q=entity`, the share/UGC URN,
`aggregation=TOTAL`, and each of `IMPRESSION`, `MEMBERS_REACHED`, `REACTION`,
`COMMENT`, and `RESHARE`.

| LinkedIn | `social_post_metrics` |
|---|---|
| `IMPRESSION` | `impressions` |
| `REACTION` | `likes` |
| `COMMENT` | `comments` |
| `RESHARE` | `shares` |
| `MEMBERS_REACHED` | sanitized `raw_metrics.members_reached` |

The member API does not document an omitted requested entity as zero. Missing,
malformed, duplicated, negative, or mismatched totals are unavailable rather
than fabricated.

### Organization posts

With documented `rw_organization_admin`, MediaRouter calls official
`GET /rest/organizationalEntityShareStatistics`, scoped to the organization
URN and exact share or UGC-post URN.

| LinkedIn | `social_post_metrics` |
|---|---|
| `impressionCount` | `impressions` |
| `likeCount` | `likes` |
| `commentCount` | `comments` |
| `shareCount` | `shares` |
| `engagement` | `engagement_rate` |
| `clickCount` | sanitized `raw_metrics.click_count` |

LinkedIn documents omitted requested organization share elements as zero
statistics; the adapter follows that provider semantic and preserves the safe
raw response. Organization and post identities must match before persistence.

Snapshots are stored in `social_post_metrics`; safe provider-specific values
remain in `raw_metrics` JSONB. Account-level aggregate analytics are not
represented by the current model and remain structured unavailable.

## Retries, idempotency, and uncertain outcomes

| Outcome | Result | Retry |
|---|---|---|
| 429 | `SOCIAL_RATE_LIMITED` | bounded |
| 500/502/503/504/timeout | temporary provider failure | bounded |
| 401 / revoked token | `SOCIAL_REAUTH_REQUIRED` | one refresh-first attempt |
| 403 | `SOCIAL_PERMISSION_DENIED` | no |
| 400 invalid content | `SOCIAL_PUBLISH_FAILED` | no |
| invalid media | `SOCIAL_MEDIA_INVALID` | no |
| unavailable access | `SOCIAL_CAPABILITY_UNSUPPORTED` | no |

RetryService owns backoff and attempt ceilings. One logical post/job survives
retry and restart. `(workspace_id, Idempotency-Key)` and request fingerprints
return the same operation for the same payload and
`SOCIAL_IDEMPOTENCY_CONFLICT` for a changed payload.

LinkedIn Posts exposes no caller idempotency key or exact lookup by a
MediaRouter request ID. A submission marker is durably persisted before create.
If acceptance is uncertain, automatic resubmission is blocked: MediaRouter
fails closed and never guesses from an author feed. This prevents a duplicate,
but exact recovery of a lost external URN may require operator investigation.

## RLS and trusted backend operations

Repositories scope accounts, member/organization identities, posts, targets,
jobs, assets, and analytics to the authenticated workspace. Unauthorized
selection, reads, writes, publishing, scheduling, deletion, and metrics fail.

Migration `0002_social_rls.sql` protects parent tables and account/post/job
children, including `social_post_metrics`. Migration
`0004_youtube_media_assets.sql` adds matching policies to
`social_media_assets`. Trusted unscoped repository calls are explicitly named
and used only by scheduler/worker paths after the authoritative workspace is
known. A service/owner role can bypass RLS and must remain backend-only.

Phase 6C adds no migration. Production must apply migrations `0001` through
`0006` in order. SQLite service tests do not replace non-owner PostgreSQL RLS
verification.

## MCP, n8n, SDKs, and frontend

LinkedIn uses the generic MCP tools: `social.list_providers`,
`social.get_capabilities`, `social.list_accounts`, `social.create_post`,
`social.publish_post`, `social.schedule_post`, `social.get_job`, and
`social.get_analytics`. Central API-key scopes and workspace context are
enforced before SocialService runs.

The n8n Social node dynamically discovers LinkedIn/account types and forwards
member/organization posts, asset IDs, publish, schedule, analytics, batches,
Continue On Fail, and idempotency through `client.social`. Its only credential
is a MediaRouter API key.

The TypeScript and Python SDKs keep `client.social`, typed LinkedIn post
metadata, generic accounts/jobs/schedules, normalized metrics, account-specific
analytics scopes, and safe raw metrics. Neither exposes provider credentials.

The frontend is backend-capability driven. It supports account discovery and
selection, explicit publishing/analytics authorization, reconnect/disconnect,
post fields, scheduling, polling/errors, and analytics including engagement
rate. It has no static LinkedIn entitlement assumptions.

## Deployment and LinkedIn approval

```dotenv
LINKEDIN_CLIENT_ID=
LINKEDIN_CLIENT_SECRET=
LINKEDIN_REDIRECT_URI=https://api.example.com/v1/social/accounts/linkedin/callback
LINKEDIN_PUBLISHING_ENABLED=false
LINKEDIN_REQUEST_TIMEOUT_SECONDS=60
LINKEDIN_MEDIA_PROCESSING_POLL_SECONDS=5
LINKEDIN_MEDIA_PROCESSING_TIMEOUT_SECONDS=600
RUN_LINKEDIN_INTEGRATION_TESTS=false
```

`LINKEDIN_PUBLISHING_ENABLED` is a fail-closed operator assertion, not an
entitlement probe. Variables configure MediaRouter; they do not grant LinkedIn
products, scopes, roles, or production approval.

Production requires a LinkedIn Developer application with the correct company
page association, Products, exact HTTPS redirect, legal/privacy URLs,
Community Management access tier, reviewed member/organization scope use,
organization administrator relationships, and compliant UX/content.
Restricted member analytics and organization publishing/reporting may require
separate approval.

Deploy with authentication enabled, production PostgreSQL/Supabase, explicit
migrations, `SOCIAL_AUTO_MIGRATE=false`, HTTPS, backend secret storage, and
trusted worker/service-role isolation. Docker exposes, starts, and
health-checks Uvicorn on `PORT=7860`.

## Optional live integration

Normal CI leaves provider traffic disabled. Use dedicated accounts and
explicit create/delete consent:

```bash
RUN_LINKEDIN_INTEGRATION_TESTS=true \
LINKEDIN_LIVE_TEST_ACCESS_TOKEN='<dedicated token>' \
LINKEDIN_LIVE_TEST_GRANTED_SCOPES='openid profile w_member_social r_member_social r_member_postAnalytics' \
LINKEDIN_LIVE_TEST_ACCOUNT_TYPE=linkedin_member \
LINKEDIN_LIVE_TEST_ALLOW_PUBLISH=true \
LINKEDIN_LIVE_TEST_DELETE=true \
pytest -q tests/test_linkedin_live.py
```

For organizations, set `linkedin_organization`,
`LINKEDIN_LIVE_TEST_ORGANIZATION_ID`, and the actually granted organization
scopes. `LINKEDIN_LIVE_TEST_MEDIA_PATH` adds image/video upload. A fresh
`LINKEDIN_LIVE_TEST_AUTHORIZATION_CODE` adds live code exchange. Missing
credentials, approval, scopes, media, code, or consent produce **NOT VERIFIED**
skips, never PASS. Created posts are deleted in `finally` blocks.

## Known limitations and risks

- Product approval, access tier, roles, quotas, moderation, and API version
  support can change independently of deployment.
- LinkedIn does not document PKCE for this confidential-web flow.
- Member analytics requires restricted `r_member_postAnalytics`.
- Organization statistics require administrator authorization and use
  LinkedIn's documented rolling reporting window.
- Account aggregates, multi-image/document/poll/newsletter/sponsored content,
  ads analytics, native scheduling, comments, and reactions are unavailable.
- The current request model exposes one media attachment.
- An accepted Posts request whose URN is lost is duplicate-safe but cannot be
  matched exactly with the current official API.
- Live provider, target Python/Linux, native media, PostgreSQL RLS, and Docker
  remain deployment-environment gates.

## Final Phase 6 audit — 2026-08-02

Phase 6 is **not certified production-ready** while critical items remain NOT
VERIFIED.

| Area | Classification | Evidence / limitation |
|---|---|---|
| Official LinkedIn API contract | PASS | Current official versioning, publishing, media, and analytics docs returned successfully on 2026-08-02; adapter pins `202607` |
| Phase 6A OAuth/discovery implementation | PASS | Bound state, OIDC, scopes, invalid-code, duplicate, organization-selection, and redirect tests exist; source compiles |
| Phase 6B publishing implementation | PASS | Typed member/organization text/image/video/link, upload, scheduling, delete, idempotency, and errors are implemented; source compiles |
| Member analytics | WARNING | Official endpoint, totals, strict validation, persistence, and no-fabricated-zero tests added; backend pytest cannot run on this stripped host |
| Organization analytics | WARNING | Official endpoint, permission, identity, normalization, engagement, and raw JSONB tests added; backend pytest cannot run here |
| Token/output/log/audit security | WARNING | Static audit keeps retrieval behind TokenService and all client suites expose no credentials; backend tests cannot run here |
| Service workspace isolation | NOT VERIFIED | Cross-workspace tests exist for accounts/posts/targets/jobs/assets/analytics; backend dependencies are absent |
| PostgreSQL RLS/service role | NOT VERIFIED | Policies cover source tables; no non-owner PostgreSQL/Supabase role supplied |
| Live OAuth/discovery/publish/status/analytics/delete | NOT VERIFIED | Opt-in harness exists; no dedicated approved credentials or consent supplied |
| Idempotency/provider-success recovery | WARNING | Duplicate keys and fail-closed uncertain-create logic prevent blind resubmission; LinkedIn offers no exact client-ID lookup |
| Retry safety | WARNING | 429/5xx/timeout/401/403/400 and attempt-ceiling tests exist; backend pytest unavailable |
| Status reconciliation | WARNING | PROCESSING/PUBLISHED/FAILED/DELETED/UNAVAILABLE tests exist; backend pytest unavailable |
| MCP runtime/scope enforcement | NOT VERIFIED | Generic registration/scope test exists; backend runtime dependencies are absent |
| n8n | PASS | 15/15 tests, lint, build, and npm package dry-run passed |
| TypeScript SDK | PASS | 12/12 tests, typecheck, build, and npm package dry-run passed |
| Python SDK | WARNING | 13/13 unittests and source compilation passed; wheel build NOT VERIFIED because `setuptools.build_meta`/`build` are absent |
| Frontend | PASS | 77/77 tests, zero-warning lint, typecheck, optimized production build, 46 generated pages |
| Python source compilation | PASS | Backend, tests, live harness, and Python SDK compile on host Python 3.14 |
| Backend pytest/Ruff/target runtime | NOT VERIFIED | Pydantic, SQLAlchemy, HTTPX, FastAPI, pytest, Ruff, and Black were intentionally removed and not reinstalled |
| Docker and `PORT=7860` health | NOT VERIFIED | Docker/Podman unavailable; Dockerfile statically exposes/starts/health-checks 7860 |
| FFmpeg/yt-dlp/faster-whisper runtime | NOT VERIFIED | Binaries/modules absent from the stripped host; deployment files are unchanged |
| YouTube/Meta/TikTok/X compatibility | WARNING | Architecture is unchanged and compilation/client suites pass; full backend/provider regression cannot run here |

No executed validation produced a FAIL and no code-level BLOCKER was found.
The NOT VERIFIED live-provider, backend, PostgreSQL RLS, MCP, Python wheel,
native-media, and Docker gates prevent full Phase 6 certification. Phase 7 has
not begun.
