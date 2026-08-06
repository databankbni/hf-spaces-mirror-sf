# TikTok foundation and OAuth

Phase 4A adds TikTok Login Kit account connection to the existing MediaRouter
Social Automation architecture. It uses TikTok's official v2 web OAuth and
Display API endpoints. It does not add Content Posting, upload, scheduling,
post status, deletion, or TikTok publishing capabilities.

Phase 4B now adds approval-gated Direct Post video publishing without changing
this foundation. See [TikTok publishing](social-tiktok-publishing.md). The
statements below describe the intentionally narrower Phase 4A capability set.

The implementation was checked on 2026-07-31 against TikTok's current official
documentation:

- [Login Kit for Web](https://developers.tiktok.com/doc/login-kit-web)
- [OAuth user access token management](https://developers.tiktok.com/doc/oauth-user-access-token-management)
- [Get User Info](https://developers.tiktok.com/doc/tiktok-api-v2-get-user-info)
- [Scopes overview](https://developers.tiktok.com/doc/scopes-overview)
- [Content Posting API overview](https://developers.tiktok.com/doc/content-posting-api-get-started)

## Architecture

```text
frontend / REST / MCP / TypeScript SDK / Python SDK / n8n
                              |
                        SocialService
                              |
                         OAuthService
                     / state      \ account
              OAuthStateService   AccountService
                     |                 |
              encrypted verifier   TokenService
                              \       /
                         TikTokProvider
                              |
                    Official TikTok APIs
```

TikTok remains a normal provider in `/v1/social`. There is no TikTok-specific
REST, MCP, SDK, or n8n business layer.

## Backend configuration

Configure these values only in the backend environment:

```dotenv
TIKTOK_CLIENT_KEY=
TIKTOK_CLIENT_SECRET=
TIKTOK_REDIRECT_URI=https://api.example.com/v1/social/accounts/tiktok/callback
SOCIAL_OAUTH_ENCRYPTION_KEY=
```

`TIKTOK_CLIENT_SECRET` and every user token are server credentials. Do not use
`NEXT_PUBLIC_` variables for them and do not copy them into browser, MCP, SDK,
or n8n configuration. `SOCIAL_OAUTH_ENCRYPTION_KEY` must contain at least 32
bytes of unpredictable material for encrypted OAuth state and the local
development token store. Production Supabase deployments may use the existing
Vault-backed TokenService configuration.

`TIKTOK_REDIRECT_URI` must be the exact HTTPS callback registered with TikTok.
MediaRouter accepts only its existing callback path:

```text
/v1/social/accounts/tiktok/callback
```

TikTok requires the same redirect URI during authorization and token exchange.
MediaRouter validates it as backend-owned and does not let a frontend request
replace it. HTTP is accepted only for localhost development by the shared OAuth
validation policy.

## TikTok developer application setup

1. Create or select an application in the TikTok for Developers portal.
2. Add the **Login Kit** product and add a **Web** platform.
3. Register the exact `TIKTOK_REDIRECT_URI` shown above. Configure the public
   website/domain, terms of service URL, privacy policy URL, and application
   branding required by TikTok.
4. Request and obtain access to `user.info.basic`. A normal Phase 4A connection
   requests only this scope.
5. Add the dedicated development/test TikTok accounts allowed by the portal and
   complete a consent flow before testing account discovery.
6. Submit the application, product, scope usage, redirect/domain configuration,
   and requested evidence for TikTok review before allowing production users.

TikTok development applications and unreviewed products can be limited to
approved test users. Availability in the developer portal does not imply that
an app has production approval. Content Posting API access and the
`video.publish`/`video.upload` scopes are separate products and are not requested
or implemented in Phase 4A.

## OAuth flow

1. An authenticated workspace calls
   `POST /v1/social/accounts/tiktok/connect`.
2. OAuthService creates a cryptographically random, expiring state record bound
   to the provider, workspace, initiating user, and exact redirect URI.
3. The frontend navigates to TikTok's official
   `https://www.tiktok.com/v2/auth/authorize/` URL.
4. TikTok returns an authorization code to the common MediaRouter callback.
5. OAuthStateService atomically consumes the state. Invalid, expired, reused,
   or wrong-provider state is rejected before any token exchange.
6. The backend exchanges the code at
   `https://open.tiktokapis.com/v2/oauth/token/` using its client secret.
7. The backend discovers the authenticated user at
   `https://open.tiktokapis.com/v2/user/info/`.
8. AccountService upserts the workspace-owned SocialAccount and TokenService
   stores the returned access/refresh credentials.

TikTok's current web Login Kit contract does not define PKCE parameters for a
confidential web client. Its token documentation requires `code_verifier` only
for mobile and desktop applications. MediaRouter therefore uses its existing
server-side state protections for the web flow and does not send undocumented
PKCE fields to TikTok. Other providers continue using PKCE through the same
OAuth architecture where their official web flow supports it.

## Account identity and connection lifecycle

MediaRouter uses TikTok `open_id` as the stable provider identity because it is
the user identifier scoped to the TikTok application/client. A connected
SocialAccount stores:

- provider `tiktok`;
- account type `creator`;
- external account ID (`open_id`);
- display name and avatar when TikTok returns them;
- safe provider metadata containing `tiktok_open_id` and, when returned,
  `tiktok_union_id`; and
- the normal connected/reauthorization/disconnected status.

The base `user.info.basic` scope does not provide `username`; MediaRouter leaves
that field absent instead of silently requesting `user.info.profile` or
fabricating a handle. Reconnecting the same `open_id` in one workspace updates
the existing account and credentials. The database uniqueness constraint
prevents duplicate workspace/provider/external-ID connections, including
concurrent callbacks. The same TikTok identity may be connected independently
to a different workspace without crossing tenant boundaries.

Access tokens currently expire after the provider-reported `expires_in` period
(TikTok documents 24 hours) and are refreshed server-side with the returned
refresh token (documented as valid for up to 365 days). TikTok can rotate the
refresh token; TokenService persists the new response atomically. Provider
rejection, revocation, or an expired/missing refresh token becomes
`SOCIAL_REAUTH_REQUIRED`. Disconnect calls TikTok's official OAuth revoke
endpoint, then revokes local credentials and marks the account disconnected.

## Capabilities and clients

Provider and account data is returned dynamically by the backend. With valid
client configuration, TikTok is `implemented` and available for OAuth/account
discovery. The following publishing flags remain false:

- video/image upload;
- direct or draft publishing;
- provider or MediaRouter scheduling;
- publish status reconciliation; and
- post deletion.

Consequently `social.create_post`, `social.publish_post`, and
`social.schedule_post` cannot target TikTok in Phase 4A. MCP, both SDKs, n8n,
and the frontend can discover TikTok, inspect its capabilities, start the
common OAuth connection, list the connected identity, reconnect it, and
disconnect it without receiving provider credentials.

## Security and operational limitations

TokenService is the only credential persistence/retrieval layer. Provider
secrets and tokens are absent from public schemas, REST responses, frontend
state/storage, MCP results, n8n output, SDK models, audit metadata, and normal
logs. TikTok errors are normalized without returning provider descriptions or
request payloads that could contain credentials or authorization codes.

Workspace-scoped repositories and existing Postgres RLS protect account and
token records. The public callback accepts no workspace/user input; it derives
both from the single-use state record. A callback for another provider cannot
consume TikTok state.

Phase 4A is mock-testable without TikTok credentials. An actual browser consent
flow remains dependent on a configured, reviewed TikTok application and an
eligible development/test or production user. No live OAuth result should be
reported as verified merely because the three TikTok environment variables are
present.
