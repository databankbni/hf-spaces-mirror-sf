# X foundation and OAuth (Phase 5A)

Phase 5A connects X user accounts through the existing MediaRouter social
architecture. It uses only the official X API and adds no provider-specific
REST, MCP, SDK, n8n, token, job, or frontend business layer. It does not
implement post creation, media upload, scheduling, deletion, or analytics.

> This document describes the Phase 5A authorization baseline. Phase 5B now
> implements publishing and Phase 5C implements public analytics and production
> validation; see [social-x-publishing.md](social-x-publishing.md) and
> [social-x-production-readiness.md](social-x-production-readiness.md).

The implementation was verified on 2026-07-31 against the current official X
documentation:

- [OAuth 2.0 Authorization Code Flow with PKCE](https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code)
- [Authenticated User Quickstart](https://docs.x.com/x-api/users/lookup/quickstart/authenticated-lookup)
- [Get my User](https://docs.x.com/x-api/users/get-my-user)
- [About the X API](https://docs.x.com/x-api/getting-started/about-x-api)
- [Getting Access](https://docs.x.com/x-api/getting-started/getting-access)
- [Pricing](https://docs.x.com/x-api/getting-started/pricing)
- [Create Post](https://docs.x.com/x-api/posts/create-post)
- [Upload Media](https://docs.x.com/x-api/media/upload-media)

X API v2 is the recommended/current API for new applications. The official
OpenAPI document was version `2.166` at verification time. OAuth 2.0 user
authorization is supported by v2; v1.1 is legacy and is not used by Phase 5A.
Phase 5C re-verified the live schema as version `2.167` on 2026-08-01.

## Architecture

```text
frontend / REST / MCP / TypeScript SDK / Python SDK / n8n
                              |
                         SocialService
                              |
                         OAuthService
                   / state          \ account
          OAuthStateService          AccountService
                   |                       |
          encrypted PKCE verifier      TokenService
                        \               /
                            XProvider
                                |
             official X OAuth 2.0 and X API v2
```

The existing `/v1/social` routes remain canonical. The generic frontend and
automation clients discover X availability, capabilities, and accounts from
the backend provider registry.

## Backend configuration

Configure all three values in the backend environment:

```dotenv
X_CLIENT_ID=
X_CLIENT_SECRET=
X_REDIRECT_URI=https://api.example.com/v1/social/accounts/x/callback
SOCIAL_OAUTH_ENCRYPTION_KEY=
```

`X_CLIENT_SECRET` is a server credential. Never prefix it with `NEXT_PUBLIC_`,
place it in browser storage, put it in an n8n credential, pass it through MCP,
or embed it in either SDK. `SOCIAL_OAUTH_ENCRYPTION_KEY` must contain at least
32 bytes of unpredictable material when the local encrypted token store is
used. Production Supabase deployments may use the existing Vault-backed
TokenService configuration.

The callback must match `X_REDIRECT_URI` exactly:

```text
https://<backend-host>/v1/social/accounts/x/callback
```

HTTPS is mandatory outside localhost development. User information, query
parameters, fragments, embedded credentials, alternate paths, and trailing
slashes are rejected. A REST caller cannot replace the server-configured URI.

## X Developer Console setup

1. Sign in at [console.x.com](https://console.x.com), accept the Developer
   Agreement, and create or select an App.
2. Enable OAuth 2.0 in the App authentication settings.
3. Select a confidential application type such as **Web App** or **Automated
   App or bot**. Native and single-page applications are public clients and do
   not match MediaRouter's backend-secret deployment.
4. Register the exact `X_REDIRECT_URI`. Configure the required website,
   organization, terms, privacy-policy, and application-use information.
5. Enable only `tweet.read`, `users.read`, and `offline.access` for Phase 5A.
6. Save the OAuth 2.0 Client ID and Client Secret immediately and store them in
   backend secrets. Regenerating credentials invalidates the old values.
7. Purchase/configure the API credits and spending controls required by the
   current pay-per-usage plan, then confirm the App can call `GET /2/users/me`.

The official pricing model is pay per use and can change. At verification time,
user reads were charged per returned user resource. The Developer Console and
current pricing page are authoritative for cost, quotas, credits, endpoint
availability, and enterprise requirements.

## OAuth and PKCE flow

1. An authenticated workspace calls `POST /v1/social/accounts/x/connect`.
2. OAuthService validates the backend-owned redirect and creates a random,
   expiring state bound to `x`, the workspace, initiating user, and redirect.
3. MediaRouter creates a high-entropy PKCE verifier, encrypts it with the state
   record, and sends only its S256 challenge to
   `https://x.com/i/oauth2/authorize`.
4. X authenticates the user and returns a short-lived authorization code.
5. The common callback atomically consumes state before token exchange. A
   replay, expiration, provider mismatch, or invalid state fails closed.
6. The server exchanges the code at
   `https://api.x.com/2/oauth2/token`, authenticating the confidential client
   with HTTP Basic authentication and sending the original PKCE verifier.
7. The adapter calls `GET https://api.x.com/2/users/me` with user context.
8. AccountService upserts the workspace-owned SocialAccount, and TokenService
   stores the returned credentials, expiry, scopes, and token type.

X documents a 30-second authorization-code lifetime. Callbacks should therefore
be exchanged immediately. State lifetime is an outer MediaRouter protection;
it does not extend X's code lifetime.

## Scopes and token lifecycle

Phase 5A requests exactly:

| Scope | Reason |
|---|---|
| `tweet.read` | Declared by the official `GET /2/users/me` OAuth contract |
| `users.read` | Read the authenticated user identity |
| `offline.access` | Receive a refresh token for durable server operation |

The normal connection does not request `tweet.write` or `media.write`. The
official API currently exposes `POST /2/tweets` for post creation and
`POST /2/media/upload` plus chunked media endpoints, but those scopes and
workflows belong to Phase 5B and are deliberately unavailable in Phase 5A.

X access tokens last two hours by default. With `offline.access`, X issues a
refresh token. OAuthService refreshes through the official token endpoint and
TokenService atomically stores provider-rotated credentials. A missing,
expired, revoked, or rejected refresh credential becomes
`SOCIAL_REAUTH_REQUIRED`; MediaRouter does not invent another refresh method.
Disconnect revokes the long-lived refresh token when present through
`POST https://api.x.com/2/oauth2/revoke`, then revokes local credentials and
marks the account disconnected.

## Account identity and persistence

The adapter persists:

- stable numeric X user ID as `external_account_id`;
- username and display name;
- profile image URL when present;
- provider `x`, account type `user`, and normal connection status; and
- safe provider metadata such as account creation time, verified/protected
  flags, description, and `x_user_id`.

The X user ID—not username—is the provider identity because usernames can
change. The database uniqueness constraint prevents duplicate
workspace/provider/external-ID connections, including concurrent callbacks.
The same X identity may be connected separately to another workspace, while
workspace-scoped queries and RLS prevent cross-tenant access.

## Capabilities and clients

With valid client ID, secret, and redirect configuration, X is `implemented`
and available for OAuth/account discovery. Phase 5A reports all publishing,
media, scheduling, deletion, and analytics flags as false. It exposes no
publishing or analytics scope elevation metadata.

The frontend automatically renders **Connect X**, the discovered account,
connection status, reconnect, and disconnect from backend data. MCP, n8n, and
both SDKs see the same provider/account contract through SocialService. None of
those clients contains an X credential or X-specific OAuth implementation.

## Security and limitations

TokenService is the only credential access layer. Access tokens, refresh
tokens, authorization codes, client secrets, and HTTP Authorization headers
are excluded from REST schemas, provider metadata, audit records, logs,
frontend state/storage, MCP, n8n, and SDK results. Provider error descriptions
are not reflected to clients.

Mocked tests cover official endpoints, confidential-client authentication,
S256 PKCE, state validity/expiry/replay/provider binding, redirect mismatch,
invalid code normalization, account discovery, duplicate prevention, encrypted
token persistence, workspace isolation, and capability discovery.

Actual browser consent and API access still depend on the X App's current
status, credits, policies, rate limits, and regional/account eligibility.
Merely adding environment variables does not grant API access. Quote posting
and other enterprise-only/currently restricted operations are irrelevant to
Phase 5A and are not advertised.

Phase 5B additionally keeps publishing fail-closed behind
`X_PUBLISHING_ENABLED=false`. OAuth and account discovery do not require that
gate; set it to `true` only after verifying current write/media entitlement in
the X Developer Console.
