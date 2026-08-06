# Meta social production-readiness audit

Status date: 2026-07-31. This is a Phase 3C hardening and analytics audit of
the code currently checked out. It is deliberately evidence-based: it does
not certify functionality that is absent from this checkout or has not been
run against a dedicated Meta test app.

## Architecture

All social transports use `SocialService`. REST, MCP, SDKs, n8n, the frontend,
scheduler, retry worker, audit service, account repository, and token service
remain shared. Meta analytics calls use official Graph API requests only:

```text
REST / MCP / SDK / n8n / frontend
              -> SocialService -> AnalyticsService
              -> TokenService -> Meta Graph API v25.0
              -> social_post_metrics + safe raw_metrics
```

`META_GRAPH_API_VERSION` defaults to `v25.0`, which was the latest version
shown by the official Meta documentation reviewed for this work. The URL is
constructed from that configuration; no version is hard-coded in the adapter.

## Analytics implemented in this phase

Facebook Page post analytics use the official Page-post object fields and
insights request. Only returned values are normalized: impressions,
video-views, reactions/likes, comments, shares, engagement and click fields
when present. Empty fields are not converted to zero.

Instagram Professional post analytics first reads the media's
`media_product_type`, then queries only its documented metrics:

- Reels: views, reach, likes, comments, shares, saves.
- Feed video: views plus reach, likes, comments, shares, saves.
- Feed image: reach, likes, comments, shares, saves.
- Album/per-item insight data: unavailable. The implementation does not invent
  a carousel aggregate.

Meta can return an empty data set when insights do not exist or are delayed;
this is recorded as unavailable rather than zero. `raw_metrics` retains the
safe provider response used for normalization; it is not a fabricated schema.

Account-level endpoints report authorization readiness only. The existing
`social_post_metrics` model is post-target scoped, so Page/profile aggregates
are not squeezed into an unrelated row.

## Permissions and OAuth

Normal account connection does not request analytics permissions. A client
must explicitly send `authorization_purpose: "analytics"` while reconnecting.
The explicit scope sets are:

- Facebook Page: `pages_read_engagement`, `read_insights`
- Instagram Professional: `instagram_basic`, `instagram_manage_insights`

Before a Graph analytics request, `AnalyticsService` checks the scopes stored
by `TokenService`. Missing scopes return
`META_ANALYTICS_ADDITIONAL_AUTHORIZATION_REQUIRED`, with the missing scope
names but never a credential. Existing OAuth state handling remains random,
short-lived, single-use, provider-bound, workspace-bound, redirect-bound, and
PKCE-backed where the provider supports it.

Production Meta application setup still needs a developer app, Facebook Login,
the app's exact server-side callback URI, HTTPS App Domains, valid test users,
and appropriate App Review approval. Meta's permissions and allowed metrics
can vary by login product, account type, region, and app review status. Use a
dedicated test Page and Professional account before requesting production
access.

## Token and tenant security

`TokenService` is the only supported credential store/reader. The Meta Graph
client sends `Authorization: Bearer` rather than putting access tokens in query
strings. Provider errors are mapped to fixed safe messages:

- authentication -> `SOCIAL_REAUTH_REQUIRED`
- permission -> `SOCIAL_PERMISSION_DENIED`
- rate limit -> `SOCIAL_RATE_LIMITED`
- 5xx / transient Graph failure -> retryable provider-unavailable error

Public account, job, media, post-target, analytics, and audit serialization
recursively strips token-, secret-, authorization-, cookie-, password-,
credential-, and API-key-like fields. This is defense in depth; it does not
relax the rule that access tokens must live only in encrypted TokenService
storage (or the configured vault).

Tenant lookups for accounts, posts, jobs, assets, schedules, tokens, and
analytics are workspace-scoped. Postgres RLS migrations use the transaction
local `app.workspace_id`; service-role access is backend-only and must never
be exposed to the browser, SDK, MCP, or n8n.

## Publishing, scheduling, status, and deletion

This checkout does not contain the claimed Phase 3A Meta OAuth/discovery or
Phase 3B Meta publishing code. Its Facebook and Instagram adapters are still
registered-only and explicitly have no publish, container/reconciliation,
delete, native-schedule, Reel, or carousel implementation. Therefore this
phase does not advertise or certify those capabilities. The existing YouTube
worker remains unchanged.

The shared job state machine, idempotency keys, retry classification, durable
provider state, UTC scheduling, and audit path exist. They have not been
validated for Meta because there is no Meta publishing implementation in this
checkout. In particular, Meta provider-success/database-failure reconciliation
cannot be certified until a durable Meta external-ID/container state is added.

## Transport clients

The existing `/v1/social` analytics routes, `social.get_analytics` MCP tool,
Python `client.social`, TypeScript `client.social`, n8n Social node, and
frontend analytics page continue to use `SocialService`. Type definitions now
include analytics unavailable reasons, explicit required scopes, normalized
metric fields, and the opt-in analytics connection purpose. No Meta access
token is accepted or emitted by any of these clients.

The frontend reads provider capabilities from the backend and renders the
normalized metric values and unavailable reasons. It makes no static claim
that Meta analytics is granted.

## Optional live test

Normal CI uses mocked Graph API tests only. To run the non-publishing Page
post-insights smoke test, set:

```text
RUN_META_INTEGRATION_TESTS=true
META_TEST_PAGE_ACCESS_TOKEN=<dedicated test token>
META_TEST_PAGE_POST_ID=<dedicated test post>
```

The test is skipped, not passed, when that opt-in and the dedicated values are
absent. Browser OAuth, Page discovery, Professional-account discovery,
Facebook publishing, Instagram publishing, Reels, carousel, status
reconciliation, scheduling, and deletion require the missing Phase 3A/3B
implementation plus a dedicated test application; they are **NOT VERIFIED**.
Never use a personal production account or token in CI logs.

## App Review and deployment checklist

- Configure `META_APP_ID`, `META_APP_SECRET`, and `META_GRAPH_API_VERSION` on
  the backend only. Legacy `META_CLIENT_ID`/`META_CLIENT_SECRET` remain
  supported during migration.
- Keep `META_APP_SECRET`, page tokens, user tokens, vault credentials, and
  service-role credentials out of browser variables and build-time frontend
  configuration.
- Register the exact `https://<api-origin>/v1/social/accounts/<provider>/callback`
  URI and App Domain before testing OAuth.
- Add only reviewed Meta products and permissions. Use the explicit analytics
  reconnect for analytics scopes; do not broaden normal publishing consent.
- Document tester roles, data-deletion instructions, privacy policy, screencast
  evidence, and least-privilege rationale for App Review.
- Apply all social migrations, enable RLS on Postgres, and limit migration,
  vault, and service-role credentials to backend workers.
- Monitor rate-limit/re-authentication events without logging provider
  responses, authorization headers, callback codes, or tokens.

## Final Phase 3 audit

| Area | Status | Evidence / limitation |
| --- | --- | --- |
| Graph API analytics transport | NOT VERIFIED | Mock coverage was added for v25.0 URL, bearer header, safe error mapping, Facebook and Reel normalization, but the host cannot run the Python suite. |
| Analytics permission gating | NOT VERIFIED | Explicit reconnect and stored-scope checks were implemented; backend tests could not run on this host. |
| Token output/audit redaction | NOT VERIFIED | Public account/job/analytics/audit serializers were hardened, but their new backend test is unrun. |
| Workspace isolation | NOT VERIFIED | Tenant-scoped repositories and existing coverage are present; backend and Meta-specific RLS tests were not run. |
| OAuth state and redirect controls | NOT VERIFIED | State replay/expiry/provider mismatch and backend-owned redirect tests exist but were not run. |
| Retry classification | NOT VERIFIED | Generic 429/5xx/network and bounded-401 coverage exists but was not run. |
| Facebook OAuth and Page discovery | BLOCKER | Not implemented in this checkout. |
| Instagram Professional OAuth/discovery | BLOCKER | Not implemented in this checkout. |
| Facebook image/video publishing | BLOCKER | Not implemented in this checkout. |
| Instagram image/video/Reels/carousel publishing | BLOCKER | Not implemented in this checkout. |
| Meta container status reconciliation | BLOCKER | Not implemented in this checkout. |
| Meta schedule/delete/idempotent recovery | BLOCKER | Cannot be tested without Meta publishing implementation. |
| MCP/n8n/SDK Meta end-to-end | NOT VERIFIED | Shared APIs are typed, but Meta accounts cannot be connected/published here. |
| Frontend Meta end-to-end | NOT VERIFIED | It is backend-driven, but missing connection/publishing phases prevent validation. |
| Live Meta integration | NOT VERIFIED | Opt-in test has no dedicated credentials in this environment. |
| YouTube regression | WARNING | Source paths were preserved; full suite must be run in a dependency-complete CI environment. |
| Docker and package production builds | NOT VERIFIED | Must be run in dependency-complete CI; not a certification. |

Phase 3 is **not production-ready** and cannot be marked complete from this
checkout. The Meta foundation and publishing blockers must be supplied and
verified before Phase 4 may begin.
