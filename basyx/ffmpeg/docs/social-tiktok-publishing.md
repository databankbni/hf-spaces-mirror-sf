# TikTok publishing (Phase 4B)

Phase 4B adds production-oriented TikTok video Direct Post support to the
existing MediaRouter social pipeline. It does not add a TikTok-specific REST,
MCP, SDK, n8n, job, scheduler, token, or media architecture. Analytics and the
final audit are implemented separately by Phase 4C; see
[TikTok production readiness](social-tiktok-production-readiness.md).

The implementation was checked on 2026-07-31 against TikTok's official
documentation:

- [Content Posting API overview](https://developers.tiktok.com/doc/content-posting-api-get-started)
- [Direct Post](https://developers.tiktok.com/doc/content-posting-api-reference-direct-post)
- [Query Creator Info](https://developers.tiktok.com/doc/content-posting-api-reference-query-creator-info)
- [Media transfer guide](https://developers.tiktok.com/doc/content-posting-api-media-transfer-guide)
- [Get post status](https://developers.tiktok.com/doc/content-posting-api-reference-get-video-status)
- [Content Posting API UX guidelines](https://developers.tiktok.com/doc/content-posting-api-ux-guidelines)

Only official `open.tiktokapis.com` Content Posting endpoints and TikTok-issued
HTTPS upload URLs are used. MediaRouter does not scrape TikTok and does not use
legacy or unofficial endpoints.

## Architecture and workflow

```text
frontend / REST / MCP / SDK / n8n
                 |
            SocialService
                 |
       durable SocialJob + scheduler
                 |
            SocialPublisher
                 |
           TikTokProvider
                 |
  creator_info/query -> video/init -> chunked PUT -> status/fetch
```

For every publish, the backend:

1. verifies the workspace owns the account, post, target, job, and media asset;
2. obtains the token only through TokenService and checks the explicitly
   granted `video.publish` scope;
3. resolves the existing MediaAsset/MediaVariant and runs FFprobe validation;
4. queries current creator privacy, interaction, and duration options;
5. initializes one `FILE_UPLOAD` Direct Post session;
6. streams sequential byte ranges to the trusted TikTok upload URL;
7. stores the `publish_id` and recovery state in encrypted SocialJob state;
8. polls TikTok publish status until it is published or fails; and
9. persists only safe external identifiers and provider status metadata.

TikTok starts processing after the last upload chunk. There is no fabricated
second “publish” endpoint in the adapter.

## Application approval and configuration

Direct Post is disabled by default:

```dotenv
TIKTOK_CLIENT_KEY=
TIKTOK_CLIENT_SECRET=
TIKTOK_REDIRECT_URI=https://api.example.com/v1/social/accounts/tiktok/callback
TIKTOK_DIRECT_POST_ENABLED=false
TIKTOK_UPLOAD_CHUNK_BYTES=10000000
TIKTOK_REQUEST_TIMEOUT_SECONDS=60
TIKTOK_PROCESSING_POLL_SECONDS=30
SOCIAL_OAUTH_ENCRYPTION_KEY=
```

`TIKTOK_CLIENT_SECRET`, OAuth tokens, upload URLs, and
`SOCIAL_OAUTH_ENCRYPTION_KEY` are backend-only. Do not use `NEXT_PUBLIC_`
variables or n8n credentials for them.

Before setting `TIKTOK_DIRECT_POST_ENABLED=true`, the operator must:

1. add the TikTok Content Posting API product to the same developer app used
   by Login Kit;
2. request and receive Direct Post access and the `video.publish` scope;
3. provide the domain, redirect, privacy policy, terms, UX, and video evidence
   required by TikTok review;
4. use approved sandbox/test creators during development; and
5. verify the app's audit status and production posting restrictions in the
   TikTok developer portal.

An unaudited client is restricted by TikTok (including private-only posting and
test-user limitations). Setting the flag does not grant provider approval. The
backend still rejects missing scope or creator options with a structured error.

A normal account connection continues to request only `user.info.basic`. The
user or client must explicitly start OAuth with
`authorization_purpose=publishing`; only that flow requests `video.publish`.
The frontend exposes this as **Enable publishing**. Scope elevation is never
silent.

## Capabilities

When `TIKTOK_DIRECT_POST_ENABLED=false`, TikTok remains an OAuth/account
foundation and all publishing flags are false. When it is true, backend
capabilities advertise:

- video and video upload;
- Direct Post;
- provider status reconciliation; and
- MediaRouter scheduling (`scheduled_publish=true`,
  `native_scheduling=false`).

Image/photo posting, draft upload/inbox posting, native scheduling, and
deletion remain unavailable. Phase 4C adds official Display API video analytics
behind explicit `video.list` authorization. MediaRouter never reports deletion
success because the current Direct Post workflow has no supported deletion
endpoint.
The frontend, MCP, SDKs, and n8n use these backend capability values rather
than keeping a separate TikTok capability table.

## Typed post metadata and creator options

The generic target accepts a typed `tiktok` object:

```json
{
  "social_account_id": "account-id",
  "caption": { "caption": "Rendered by MediaRouter" },
  "tiktok": {
    "title": "Rendered by MediaRouter",
    "privacy_level": "SELF_ONLY",
    "disable_comment": false,
    "disable_duet": false,
    "disable_stitch": false,
    "brand_content_toggle": false,
    "brand_organic_toggle": false,
    "is_aigc": false,
    "music_usage_confirmed": true
  }
}
```

Before initialization the UI and automation clients can call:

```http
GET /v1/social/accounts/{account_id}/publish-options
```

This returns current creator privacy choices, disabled interactions, maximum
duration, and safe creator display data. The privacy value must be one of the
returned choices. MediaRouter forces an interaction to remain disabled when
creator settings require it, rejects paid partnership content with non-public
visibility, validates the cover timestamp, and requires explicit Music Usage
Confirmation. The confirmation is persisted as MediaRouter policy evidence
but is not sent as an undocumented TikTok API field.

TikTok titles are limited to 2,200 UTF-16 code units. Paid partnership,
own-brand promotion, and AI-generated-content declarations are explicit
booleans; no value is inferred from the caption.

## Media requirements

MediaRouter validates the actual file and fresh FFprobe output before any
provider initialization. Supported Direct Post video is restricted to:

- MIME/container: MP4, MOV, or WebM;
- video codec: H.264, H.265/HEVC, VP8, or VP9;
- frame rate: 23 through 60 FPS;
- dimensions: width and height each 360 through 4096 pixels;
- duration: positive and no more than the lesser of 10 minutes and the current
  creator-specific maximum;
- size: positive and no more than the lesser of 4 GB and
  `MAX_UPLOAD_SIZE`; and
- optional audio: AAC, MP3, Opus, or Vorbis when an audio stream is present.

TikTok's current contract constrains dimensions rather than publishing a
separate allowed-aspect-ratio list. MediaRouter validates a finite positive
aspect ratio but does not invent narrower ratios. It never silently edits the
source. An incompatible source returns `SOCIAL_MEDIA_INVALID`; callers may use
the existing FFmpeg/template pipeline (for example the existing `tiktok_hd`
template), register the resulting variant, and publish that owned variant.

The provider never reads a large video into one application-wide buffer.
`FILE_UPLOAD` uses sequential chunks. Normal chunks are 5–64 MB, the final
chunk can be up to 128 MB, files below 5 MB are sent whole, and the plan is
limited to 1,000 chunks. Intermediate upload responses are `206`; completion
is `201`.

## Jobs, retries, status, and idempotency

The shared state machine remains:

```text
QUEUED -> PREPARING -> PROCESSING -> UPLOADING -> PUBLISHING -> PUBLISHED
                                    \-> RETRYING --------------/
                                    \-> FAILED
```

TikTok statuses normalize as follows:

| TikTok status | MediaRouter status |
|---|---|
| `PROCESSING_UPLOAD`, `PROCESSING_DOWNLOAD`, `SEND_TO_USER_INBOX` | `PROCESSING` |
| `PUBLISH_COMPLETE` | `PUBLISHED` |
| `FAILED` | `FAILED` |
| unknown or invalid publish ID | `UNAVAILABLE` |

Provider processing polls do not increment the publish attempt count. A job
uses one logical idempotency key across retries and restarts. The post and job
unique constraints make repeated identical requests return the existing
logical publish; reusing the key with a different payload returns
`SOCIAL_IDEMPOTENCY_CONFLICT`.

Before initialization, the worker durably records an encrypted
`tiktok_init_started` marker. After TikTok returns a `publish_id`, it stores the
ID, trusted upload URL, byte plan, and uploaded offset in the same encrypted
state. If the worker restarts, it queries status and resumes that session. If
TikTok may have accepted initialization but the ID could not be made durable,
MediaRouter refuses to initialize again. This fail-closed case requires
operator investigation but guarantees that recovery does not create a second
post when TikTok offers no client idempotency key or lookup-by-client-key API.

HTTP `429`, `500`, `502`, `503`, `504`, and transport timeouts are transient.
Retries use the existing bounded backoff and job attempt limit. Chunk delivery
timeouts and 5xx responses query the official status endpoint before another
PUT. Invalid metadata/media, permission errors, unsupported operations, and
ordinary 400 responses fail without retry. Authentication failure goes through
the existing one-refresh TokenService/OAuthService path; an unusable refresh
token becomes `SOCIAL_REAUTH_REQUIRED`. There is no infinite retry path.

## Scheduling

TikTok Direct Post currently has no implemented native scheduling field.
MediaRouter stores the requested aware timestamp in canonical UTC, preserves
the supplied IANA timezone, and queues the same Direct Post workflow when its
shared scheduler claims the row. Clients must interpret
`native_scheduling=false` literally.

## Error normalization

| Condition | MediaRouter error |
|---|---|
| expired/revoked authentication | `SOCIAL_REAUTH_REQUIRED` |
| missing scope/creator permission | `SOCIAL_PERMISSION_DENIED` |
| provider rate limit | `SOCIAL_RATE_LIMITED` |
| invalid file/container/codec/range | `SOCIAL_MEDIA_INVALID` |
| transient provider/network failure | retryable `SOCIAL_PROVIDER_UNAVAILABLE` |
| invalid metadata/spam-policy rejection | `SOCIAL_PUBLISH_FAILED` |
| application not approved/enabled | `SOCIAL_CAPABILITY_UNSUPPORTED` or `SOCIAL_PERMISSION_DENIED` |

Provider response bodies, tokens, client secrets, upload URLs, and refresh
tokens are not returned in errors, logs, audit events, jobs, SDK models, MCP
results, n8n output, or frontend storage.

## REST, MCP, SDK, n8n, and frontend

All transports keep the existing `/v1/social` contract. The MCP tools
`social.list_providers`, `social.get_capabilities`, `social.list_accounts`,
`social.create_post`, `social.publish_post`, `social.schedule_post`, and
`social.get_job` route through SocialService with no TikTok credentials or
provider business logic.

TypeScript and Python expose typed TikTok target metadata and publish options
through `client.social`. The n8n Social node keeps generic create/publish/
schedule operations, supports item-by-item execution, batch input,
Continue On Fail, and idempotency, and obtains providers/accounts dynamically.
Its connection operation has an explicit Publishing authorization purpose.
The frontend lists only connected accounts whose backend capabilities allow
publishing, fetches creator options per TikTok account, renders current privacy
and interaction controls, supports draft/now/MediaRouter schedule modes, polls
jobs, and displays normalized errors.

## Verification boundary

Mocked tests cover media and metadata validation, official endpoint shapes,
streamed upload, status normalization, error classes, approval gating, scope
authorization, durable duplicate prevention, the shared job lifecycle,
idempotency, and workspace isolation. Existing YouTube/Meta code paths are not
replaced.

Live TikTok OAuth and posting require a dedicated approved app and test creator
and are not part of normal CI. Phase 4B implementation or passing mock tests
must not be described as TikTok production certification. Phase 4C's audit
retains live provider, target-runtime backend, Postgres RLS, and Docker checks
as NOT VERIFIED until they run in an eligible deployment environment.
