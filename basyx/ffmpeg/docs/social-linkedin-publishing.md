# LinkedIn publishing (Phase 6B)

This document describes MediaRouter's LinkedIn member and organization
publishing implementation. Phase 6B uses the existing `/v1/social` REST,
SocialService, worker, scheduler, TokenService, MCP, SDK, and n8n contracts. It
does not add a LinkedIn-specific transport and does not implement Telegram or
WhatsApp.

## Official API baseline

The implementation was verified against LinkedIn's official documentation on
2026-08-01 and pins Marketing API version `202607`:

```http
Linkedin-Version: 202607
X-Restli-Protocol-Version: 2.0.0
```

It uses only these official endpoints:

```text
POST   https://api.linkedin.com/rest/posts
GET    https://api.linkedin.com/rest/posts/{url-encoded post URN}
DELETE https://api.linkedin.com/rest/posts/{url-encoded post URN}
POST   https://api.linkedin.com/rest/images?action=initializeUpload
POST   https://api.linkedin.com/rest/videos?action=initializeUpload
POST   https://api.linkedin.com/rest/videos?action=finalizeUpload
GET    https://api.linkedin.com/rest/videos/{url-encoded video URN}
```

The Images and Videos APIs replace the legacy Assets API for new upload
initialization. MediaRouter does not scrape LinkedIn or use an unofficial API.

Official references:

- [Posts API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api?view=li-lms-2026-07)
- [Images API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/images-api?view=li-lms-2026-07)
- [Videos API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api?view=li-lms-2026-07)
- [Video specifications](https://www.linkedin.com/help/lms/answer/a424737/video-ads-advertising-specifications)
- [Organization roles](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/organization-access-control-by-role?view=li-lms-2026-07)
- [Community Management access](https://learn.microsoft.com/en-us/linkedin/marketing/increasing-access?view=li-lms-2026-07)

## Configuration and approval gate

```dotenv
LINKEDIN_CLIENT_ID=
LINKEDIN_CLIENT_SECRET=
LINKEDIN_REDIRECT_URI=https://api.example.com/v1/social/accounts/linkedin/callback
LINKEDIN_PUBLISHING_ENABLED=false
LINKEDIN_REQUEST_TIMEOUT_SECONDS=60
LINKEDIN_MEDIA_PROCESSING_POLL_SECONDS=5
LINKEDIN_MEDIA_PROCESSING_TIMEOUT_SECONDS=600
```

`LINKEDIN_CLIENT_SECRET` is backend-only. Enable
`LINKEDIN_PUBLISHING_ENABLED` only after LinkedIn has approved the application's
required Community Management products and write permissions. With the flag
disabled, the registry exposes the Phase 6A connection/discovery foundation but
does not advertise text, image, video, link, scheduling, or deletion.

LinkedIn app approval is separate from implementation. A production app must:

1. configure the exact redirect URI and verified application/company Page;
2. obtain the product access that grants the required member or organization
   write permission;
3. satisfy Community Management development/standard-tier and App Review
   requirements that apply to its use case;
4. obtain organization consent from a member with an approved publishing role;
5. enable the MediaRouter gate only after the approved production application
   is deployed.

## Explicit OAuth scopes

Connection scopes remain `openid profile`. Publishing elevation is an explicit
OAuth action and is account-type-specific:

| Account type | Publishing scope | Additional discovery scope |
|---|---|---|
| `linkedin_member` | `w_member_social` | none |
| `linkedin_organization` | `w_organization_social` | `rw_organization_admin` |

MediaRouter never requests both write scopes simply because one is needed. An
organization token does not imply member publishing permission, and a member
token does not imply organization permission. Organization discovery verifies
an approved administrator role before the account can be selected. LinkedIn
also documents `CONTENT_ADMIN` and `DIRECT_SPONSORED_CONTENT_POSTER` for some
organization operations; MediaRouter's Phase 6A discovery remains deliberately
restricted to approved `ADMINISTRATOR` connections.

Restricted read scopes such as `r_member_social` are not silently added. If an
approved deployment grants a documented read scope independently, MediaRouter
can reconcile the returned Posts lifecycle. Otherwise a successful `201` and
`x-restli-id` are the authoritative creation confirmation.

## Supported post types

Capabilities are backend-driven and are exposed only when the approval gate is
enabled:

| Type | Member | Organization | Contract |
|---|---:|---:|---|
| Text | yes | yes | typed commentary |
| Single image | yes | yes | one owned JPG, PNG, or GIF |
| Video | yes | yes | one owned validated MP4 |
| Link/article | yes | yes | explicit source, title, description; optional owned thumbnail |
| Multi-image | no | no | not implemented in Phase 6B |
| Document, poll, reshare | no | no | not implemented in Phase 6B |

LinkedIn's Posts API does not scrape article URLs. A link post must supply
`source`, `title`, and `description`. If a MediaRouter image asset is supplied,
it is uploaded and used as the article `thumbnail`; MediaRouter never invents
preview data.

All provider metadata is typed. Unknown fields, caller-supplied author URNs,
provider media URNs, arbitrary distribution targets, dark-post fields, and raw
provider payloads are rejected.

## REST, SDK, MCP, and n8n usage

Create a member text post:

```http
POST /v1/social/posts
Idempotency-Key: unique-logical-request
Content-Type: application/json

{
  "publish_mode": "now",
  "targets": [{
    "social_account_id": "<workspace-owned-account-id>",
    "caption": {"commentary": "Production update"},
    "linkedin": {
      "post_type": "text",
      "commentary": "Production update",
      "visibility": "PUBLIC",
      "is_reshare_disabled_by_author": false
    }
  }]
}
```

Create an organization link post:

```json
{
  "publish_mode": "now",
  "targets": [{
    "social_account_id": "<organization-account-id>",
    "caption": {"commentary": "Read the release notes"},
    "linkedin": {
      "post_type": "link",
      "commentary": "Read the release notes",
      "link": {
        "source": "https://example.com/releases/1",
        "title": "Release 1",
        "description": "Production release notes"
      }
    }
  }]
}
```

For image/video posts, include `media_asset_id` and choose `post_type: image`
or `post_type: video`. The TypeScript SDK exports `LinkedInPostMetadata` and
`LinkedInLinkMetadata`; the Python SDK exports the equivalent `TypedDict`
contracts. Both continue to use `client.social`.

The existing MCP tools (`social.list_providers`, `social.get_capabilities`,
`social.list_accounts`, `social.create_post`, `social.publish_post`,
`social.schedule_post`, and `social.get_job`) reach the same SocialService.
The MediaRouter Social n8n node uses the generic typed post JSON, supports
single/batch execution, Continue On Fail, and idempotency, and stores only the
MediaRouter API credential—not LinkedIn credentials.

## Media validation

Every publish resolves the asset through its workspace, confirms immutable
size/readability, reruns FFprobe, and validates MIME/container/codec/duration/
dimensions/aspect ratio before any provider call. MediaRouter never silently
changes media. A caller can create a compatible `MediaVariant` through the
existing FFmpeg/template pipeline and publish that registered output.

Image rules from the official Images API:

- JPG, PNG, or GIF;
- fewer than 36,152,320 pixels;
- at most 250 GIF frames;
- decodable dimensions and a codec matching the registered MIME type;
- optional alt text is limited to 4,086 characters.

Video rules from LinkedIn's current Videos API/specification:

- MP4 container;
- 75 KB through 500 MB for this feed publishing implementation (the generic
  Videos initialization schema describes an absolute 5 GB ceiling, but the
  linked feed/video specification is stricter);
- 3 seconds through 30 minutes;
- H.264 or VP8 video;
- frame rate greater than zero and below 30 FPS;
- supported 16:9, 1:1, 4:5, or 9:16 dimension ranges;
- AAC/MPEG-4 audio below 64 kHz when audio is present.

Incompatible input returns `SOCIAL_MEDIA_INVALID`. Conversion is intentionally
outside the adapter and continues to use MediaRouter's existing FFmpeg and
template services.

## Upload and job lifecycle

Images use initialize-upload followed by a streamed PUT. The current official
Images documentation delegates binary transfer to the Assets upload contract,
which requires the OAuth bearer header for the image PUT. That header is built
in memory from TokenService and is never persisted.

Videos use initialize-upload, ordered inclusive byte-range PUTs, ETag capture,
and finalize-upload. Video PUT URLs do not receive the OAuth token. Files are
read in bounded chunks and are never loaded fully into memory. Signed upload
URLs, the opaque upload token, completed part ETags, and the provider submission
marker are stored only in encrypted `SocialJob.provider_state_encrypted`; they
never appear in REST, frontend, MCP, SDK, n8n, logs, or audit payloads.

The shared state machine remains:

```text
QUEUED -> PREPARING -> PROCESSING -> UPLOADING -> PUBLISHING -> PUBLISHED
                                                   |              |
                                                RETRYING        terminal
                                                   |
                                                 FAILED
```

When an explicitly granted read scope permits video GET, the worker polls
`PROCESSING`/`WAITING_UPLOAD` until `AVAILABLE`, maps `PROCESSING_FAILED` to
`SOCIAL_MEDIA_INVALID`, heartbeats its lease, and observes a bounded timeout.
With write-only consent it follows the documented initialize/upload/finalize/
create sequence without silently requesting a restricted read permission.

## Scheduling

LinkedIn native scheduling is not advertised. `scheduled_publish` means the
existing MediaRouter scheduler stores the canonical UTC instant, preserves the
user's IANA timezone, and creates the normal LinkedIn job when due:

```text
MediaRouter schedule -> due job -> LinkedIn media upload -> Posts API
```

## Status and deletion

On a confirmed creation, LinkedIn returns `201` and an `x-restli-id` share or
UGC Post URN. MediaRouter persists that URN and the official feed URL. When a
documented read scope is present, Posts lifecycle values normalize as follows:

| LinkedIn | MediaRouter |
|---|---|
| `PUBLISHED` | `PUBLISHED` |
| `PUBLISH_REQUESTED`, `PROCESSING`, `DRAFT` | `PROCESSING` |
| `PUBLISH_FAILED` | `FAILED` |
| HTTP 404 | `DELETED` |
| unknown state | `UNAVAILABLE` |

Deletion uses the URL-encoded persisted URN and official Posts `DELETE`. The
operation is workspace/account scoped before TokenService is called. LinkedIn
documents Posts deletion as idempotent; MediaRouter accepts `204` (and an
already-absent `404`) without fabricating an external success payload.

## Retry and error normalization

The shared bounded RetryService handles 429, 500, 502, 503, 504, and transport
timeouts. Invalid content/media, unsupported operations, and permission errors
fail immediately. A 401 performs the existing single refresh/reauthorization
path; if LinkedIn did not issue an approved partner refresh token, the account
requires explicit reauthorization.

| Provider condition | MediaRouter error |
|---|---|
| expired/revoked credential | `SOCIAL_REAUTH_REQUIRED` |
| missing scope/role | `SOCIAL_PERMISSION_DENIED` |
| rate limit | `SOCIAL_RATE_LIMITED` |
| invalid upload/media | `SOCIAL_MEDIA_INVALID` |
| invalid post metadata | `SOCIAL_PUBLISH_FAILED` |
| temporary/network error | retryable provider error |

Provider response bodies, request tokens, upload URLs, and application secrets
are never included in client-facing exceptions.

## Idempotency and ambiguous outcomes

MediaRouter's request fingerprint, workspace-scoped Idempotency-Key, one target
job, encrypted provider state, worker lease recovery, and bounded retry logic
ensure one logical operation for repeated client/worker requests. Reusing a key
with a different payload returns `SOCIAL_IDEMPOTENCY_CONFLICT`.

The current official Posts API does **not** document a caller-controlled
idempotency key or an exact lookup by client request ID. Therefore MediaRouter
persists `linkedin_post_submission_attempted=true` before sending `POST
/rest/posts`:

- a definite 4xx rejection clears the marker when a corrected/re-authorized
  retry is safe;
- a timeout, HTTP 408, or 5xx retains it because LinkedIn might have accepted
  the post;
- recovery never submits a second post while that outcome is ambiguous.

Without an external URN there is no exact provider object to query. MediaRouter
does not guess by scanning an author feed because concurrent identical posts
could be misidentified. The job retries bounded reconciliation and then fails
closed, preserving the no-duplicate guarantee. This is a production limitation
of the official API contract, not a fabricated success. Operational review in
LinkedIn is required for the rare ambiguous outcome.

## Security and tenancy

- TokenService is the only credential reader.
- LinkedIn client secrets and tokens are backend-only.
- OAuth scopes are elevated only after explicit publishing authorization.
- All account, post, target, job, asset, schedule, and delete lookups include
  `workspace_id`; Postgres RLS remains additive defense in depth.
- Provider state is encrypted and absent from job views.
- Upload URLs are restricted to HTTPS LinkedIn/`licdn.com` hosts to prevent
  provider-response SSRF.
- Image uploads receive OAuth only where the official contract requires it;
  video signed URLs never receive the bearer token.
- Audit records contain IDs and normalized error codes, never credentials or
  signed provider upload state.

## Limitations

- Publishing requires LinkedIn product approval and the fail-closed operator
  flag; configuration alone does not grant provider entitlement.
- Multi-image, document, poll, reshare, targeted/dark/sponsored post fields,
  captions, custom video thumbnails, and analytics are outside Phase 6B.
- Native LinkedIn scheduling is not claimed.
- Restricted read scopes are not silently requested. Provider lifecycle/video
  polling is available only when those permissions were explicitly granted.
- Ambiguous Posts creation cannot be automatically resolved to a URN because
  LinkedIn exposes neither caller idempotency nor exact client-request lookup;
  MediaRouter blocks duplicate resubmission and reports the unresolved job.
