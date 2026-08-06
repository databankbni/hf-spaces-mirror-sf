# YouTube publishing

MediaRouter Phase 2 implements YouTube as the first production provider through the shared SocialService path:

```text
REST / MCP / SDK / n8n / Next.js → SocialService → SocialPublisher → YouTubeProvider → YouTube Data API v3
```

No client integration talks to Google directly and no Google credential is sent to the browser, MCP, SDK, or n8n.

## Google Cloud setup

1. Create or choose a Google Cloud project owned by the deployment operator.
2. Enable **YouTube Data API v3** for that project.
3. Configure an OAuth consent screen. While the app is in Testing, add every staging channel owner under **Test users**. Production use must complete Google’s required verification/publishing process for the selected scope.
4. Create a **Web application** OAuth client.
5. Add this exact authorized redirect URI (replace the origin):

   ```text
   https://api.example.com/v1/social/accounts/youtube/callback
   ```

   The origin is `SOCIAL_OAUTH_REDIRECT_BASE_URL`; it must be HTTPS except for localhost development. It is backend-owned and cannot be replaced by a browser request.
6. Configure only backend secrets:

   ```env
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   SOCIAL_OAUTH_REDIRECT_BASE_URL=https://api.example.com
   SOCIAL_OAUTH_ENCRYPTION_KEY=<at-least-32-random-bytes>
   YOUTUBE_UPLOAD_CHUNK_BYTES=8388608
   YOUTUBE_MAX_CONCURRENT_UPLOADS=2
   YOUTUBE_REQUEST_TIMEOUT_SECONDS=60
   YOUTUBE_PROCESSING_POLL_SECONDS=30
   ```

Do not put `GOOGLE_CLIENT_SECRET` in Vercel, `NEXT_PUBLIC_*`, n8n credentials, SDK options, source control, or logs. `GOOGLE_CLIENT_ID` is also kept backend-side because it is coupled to the configured callback policy.

## OAuth and accounts

Click **Connect YouTube** in the Social Accounts UI or call `POST /v1/social/accounts/youtube/connect`. MediaRouter requests exactly:

```text
https://www.googleapis.com/auth/youtube.upload
```

The authorization request includes `access_type=offline` and PKCE S256. State is random, single-use, expiring, provider-bound, workspace-bound, user-bound, and bound to the exact backend callback URI. The callback exchanges the code server-side, stores credentials using TokenService (Supabase Vault when enabled, otherwise Fernet encryption), and discovers the authenticated channel through `channels.list(mine=true)`.

The stable external identity is the YouTube channel ID, never an email. Reauthorizing an already connected channel refreshes its credentials and metadata instead of creating a duplicate connection in that workspace. A channel can still be connected independently in a different workspace.

## Preparing media

Social publishing uses registered outputs from the existing MediaRouter media pipeline. After a normal FFmpeg/template/media operation has returned a request ID and filename, register it once:

```http
POST /v1/social/assets
Content-Type: application/json

{"request_id":"<MediaRouter-output-UUID>","filename":"video.mp4"}
```

This additive, tenant-scoped asset reference proves the file originated from MediaRouter and lets the worker resolve it without accepting arbitrary paths or URLs. It stores no copy of the video. Outputs still follow the configured cleanup lifecycle; register and publish before expiry or use durable output storage.

Before every upload MediaRouter verifies workspace ownership, file readability, video media type, file size, FFprobe container, codec, duration, and dimensions. It never silently transcodes or modifies a source. Create a compatible MediaRouter variant first when validation reports an unsupported container or codec.

## Typed post metadata

YouTube targets use a `youtube` object, not arbitrary provider JSON:

```json
{
  "media_asset_id": "<registered-social-asset-id>",
  "publish_mode": "draft",
  "targets": [{
    "social_account_id": "<youtube-account-id>",
    "youtube": {
      "title": "My video",
      "description": "Description",
      "tags": ["media", "automation"],
      "category_id": "22",
      "privacy_status": "unlisted",
      "made_for_kids": false,
      "notify_subscribers": true
    }
  }]
}
```

`made_for_kids` is required; MediaRouter never guesses a policy-sensitive audience declaration. Categories are constrained to the YouTube Data API IDs implemented by the schema. Native `scheduled_publish_at`, when supplied, must be a future UTC-offset timestamp and uses `private` visibility as required by YouTube.

## Publishing, status, scheduling, and deletion

`POST /v1/social/posts/{post_id}/publish` accepts an `Idempotency-Key` and returns `202 Accepted` with durable job representations. The scheduler/worker performs:

```text
QUEUED → PREPARING → PROCESSING → UPLOADING → PUBLISHING → PUBLISHED
```

Uploads use the official resumable `videos.insert` protocol. Video bytes are read from disk in configurable chunks; large files are never loaded in full. The resumable session URI is encrypted in durable job state and is excluded from REST, MCP, SDK, n8n, and frontend payloads. Interrupted uploads query/resume the session where possible.

As soon as YouTube returns a video ID, MediaRouter stores the external ID and watch URL before status reconciliation. If a process dies after Google accepted an upload, a recovered job reconciles that ID/session rather than uploading again. A timeout is never interpreted as a failed upload.

`videos.list` reconciles `processing`, `published`, `failed`, `unavailable`, and `deleted` outcomes. Upload completion alone does not mark a job published. To schedule through MediaRouter, create a post with `publish_mode: "schedule"`, an aware future timestamp, and IANA timezone; the durable scheduler dispatches it at the canonical UTC instant while retaining the original timezone. `scheduled_publish_at` is the explicitly requested native YouTube scheduling option.

Deleting an externally published Social Post invokes the authorized YouTube `videos.delete` call before removing the local post. Tenant-scoped account/post checks prevent cross-workspace deletion.

## Retries, quotas, and analytics

Network failures and 429/500/502/503/504 are retryable with the existing bounded exponential backoff. A 401 performs one refresh and one retry; another unauthorized result marks the account `reauth_required` and returns `SOCIAL_REAUTH_REQUIRED`. Permission errors normalize to `SOCIAL_PERMISSION_DENIED`; generic rate limits normalize to `SOCIAL_RATE_LIMITED`; quota reasons such as `quotaExceeded` normalize to `SOCIAL_PROVIDER_QUOTA_EXCEEDED`.

`YOUTUBE_MAX_CONCURRENT_UPLOADS` limits worker upload concurrency. Google API quota remains a Google Cloud project setting; monitor it in Cloud Console.

Post analytics use `videos.list(part=statistics,snippet,status)` and persist only returned values (`viewCount`, `likeCount`, and `commentCount`) in `social_post_metrics`, retaining `raw_metrics`. Channel-level YouTube Analytics reporting is intentionally **unavailable** because it requires additional authorization not included in the upload flow. MediaRouter never silently adds an analytics scope.

## Troubleshooting

| Symptom | Action |
|---|---|
| `SOCIAL_PROVIDER_UNAVAILABLE` during connect | Set both Google client variables and a valid backend redirect base URL. |
| Google shows redirect mismatch | Copy the exact callback URI from this document into the OAuth client, including `/v1/social/accounts/youtube/callback`. |
| No channel discovered | Ensure the Google user owns or manages a YouTube channel and is a consent-screen test user when the app is in Testing. |
| `SOCIAL_REAUTH_REQUIRED` | Use **Reconnect** and complete Google consent; do not paste a token into MediaRouter. |
| `SOCIAL_MEDIA_INVALID` | Register a readable MediaRouter video output and create a compatible FFmpeg/template variant. |
| Job remains `publishing` | YouTube is processing the video; the worker will poll at `YOUTUBE_PROCESSING_POLL_SECONDS`. |
| `SOCIAL_PROVIDER_QUOTA_EXCEEDED` | Wait for/reset or increase the Google Cloud API quota; retries cannot override provider quota. |

## Live verification

Normal CI mocks Google. The optional destructive integration test is enabled only when all of the following are supplied for a staging channel:

```env
RUN_YOUTUBE_INTEGRATION_TESTS=true
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
YOUTUBE_LIVE_TEST_ACCESS_TOKEN=...
YOUTUBE_LIVE_TEST_REFRESH_TOKEN=... # optional: also verifies refresh
YOUTUBE_LIVE_TEST_MEDIA_PATH=/absolute/path/to/staging-video.mp4
YOUTUBE_LIVE_TEST_DELETE=true
```

The token must come from a human-completed staging OAuth connection. The test discovers the channel, performs the resumable upload, reconciles initial processing/published state, retrieves video statistics, and deletes its test video in `finally`. It will skip rather than upload when cleanup is not explicitly enabled. No staging Google credentials were supplied with this change, so live OAuth/upload/status/analytics/delete verification is **NOT VERIFIED**.
