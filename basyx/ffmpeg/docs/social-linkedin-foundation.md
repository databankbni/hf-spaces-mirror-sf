# LinkedIn social foundation (Phase 6A)

Phase 6A connects LinkedIn members and explicitly authorized LinkedIn
organizations through the existing MediaRouter SocialService, OAuthService,
TokenService, account repository, REST API, MCP discovery, SDKs, n8n node, RLS,
audit, and frontend. It does not publish posts, upload media, retrieve
analytics, schedule posts, or delete LinkedIn content.

This implementation was checked against the official LinkedIn documentation
on 2026-08-01. The pinned Marketing API version is `202607`. Versioned LinkedIn
REST requests include both required headers:

```http
Linkedin-Version: 202607
X-Restli-Protocol-Version: 2.0.0
```

LinkedIn retires Marketing API versions. Review the official version lifecycle
before each deployment and update the adapter and its contract tests together;
do not change the header without verifying response compatibility.

## Official API surface

MediaRouter uses only these official endpoints in Phase 6A:

```text
GET  https://www.linkedin.com/oauth/v2/authorization
POST https://www.linkedin.com/oauth/v2/accessToken
GET  https://api.linkedin.com/v2/userinfo
GET  https://api.linkedin.com/rest/organizationAcls
GET  https://api.linkedin.com/rest/organizations/{organization_id}
```

The OIDC discovery document is published at
`https://www.linkedin.com/oauth/.well-known/openid-configuration`.

Official references:

- [Marketing API versioning](https://learn.microsoft.com/en-us/linkedin/marketing/versioning)
- [Sign in with LinkedIn using OpenID Connect](https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2)
- [Authorization code flow](https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow)
- [Getting API access](https://learn.microsoft.com/en-us/linkedin/shared/authentication/getting-access)
- [Organization access control by role](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/organization-access-control-by-role?view=li-lms-2026-07)
- [Organization lookup API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/organizations/organization-lookup-api?view=li-lms-2026-07)
- [Community Management access tiers](https://learn.microsoft.com/en-us/linkedin/marketing/increasing-access?view=li-lms-2026-07)
- [Posts API for future Phase 6B evaluation](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api?view=li-lms-2026-07)

The official Posts, Images, and Videos APIs were evaluated for architecture
planning only. They are not called and their capabilities are not advertised
in Phase 6A. Analytics permissions and endpoints are likewise intentionally
out of scope.

## Developer application setup

1. Create or select an application in the LinkedIn Developer Portal and
   associate it with the correct company Page when LinkedIn requires one.
2. Add the **Sign in with LinkedIn using OpenID Connect** product. This enables
   the `openid` and `profile` scopes used for member identity discovery.
3. Under the application's Auth settings, register this exact callback URL:

   ```text
   https://<api-host>/v1/social/accounts/linkedin/callback
   ```

   The scheme, host, port, path, and trailing slash behavior must match
   `LINKEDIN_REDIRECT_URI` exactly. Production callbacks must use HTTPS.
4. Add all production domains to the application configuration and keep the
   application owner, privacy policy, terms, and verified company association
   current.
5. To discover organizations, request access to the **Community Management
   API** and obtain the tier appropriate to the deployment. Development access
   is restricted and intended for testing. Standard/production access requires
   LinkedIn approval.
6. Ensure each test or production member is an approved application user where
   development-mode restrictions apply. The member must also hold an approved
   `ADMINISTRATOR` role on every Page that should be discovered.
7. Store the client secret only in the backend secret manager. Never add it to
   frontend, n8n, SDK, MCP, or browser configuration.

LinkedIn product access and member Page roles are independent. A successful
member login does not prove organization access and never grants organization
publishing by itself.

## Environment variables

```dotenv
LINKEDIN_CLIENT_ID=
LINKEDIN_CLIENT_SECRET=
LINKEDIN_REDIRECT_URI=https://api.example.com/v1/social/accounts/linkedin/callback
```

All three values are required before the provider reports `available: true`.
`LINKEDIN_CLIENT_SECRET` is a backend credential. Do not use a public frontend
environment prefix or put it in a client-side deployment configuration.

Production social deployments must also configure the existing shared values,
including `SOCIAL_DATABASE_URL` and `SOCIAL_OAUTH_ENCRYPTION_KEY` (or approved
Supabase Vault storage), and apply every SQL migration through
`0006_linkedin_oauth_account_type.sql`.

## OAuth and scopes

MediaRouter uses the existing OAuthService. The flow is:

```text
authenticated workspace request
  -> expiring, random, single-use OAuth state
  -> LinkedIn authorization
  -> exact backend callback
  -> atomic provider/state/expiry/replay validation
  -> server-side authorization-code exchange
  -> TokenService credential storage
  -> member or organization discovery
  -> workspace-bound SocialAccount records
```

State is bound to the authenticated workspace, initiating user, provider,
redirect URI, requested account type, and exact requested scopes. A callback
cannot choose a broader account type or scope set than the request that created
its state.

Normal member connection requests only:

```text
openid profile
```

Organization discovery is a separate, explicit account-type authorization:

```text
openid profile rw_organization_admin
```

MediaRouter never silently adds `rw_organization_admin`. The frontend derives
the member and organization connection choices from backend `account_types`,
and API/SDK callers request `account_type: linkedin_organization` explicitly.

Email is not requested, needed, or persisted. The optional OIDC `email` scope
is deliberately excluded.

LinkedIn's official OIDC metadata and authorization-code documentation did not
advertise a supported PKCE challenge method at implementation time. The
adapter therefore does not invent PKCE parameters. Secure state, short expiry,
single-use consumption, user/workspace/provider binding, and exact redirect
validation remain mandatory. If LinkedIn officially adds PKCE, enable it only
after updating the provider contract and security tests.

## Member accounts

`GET /v2/userinfo` supplies the authenticated identity. MediaRouter persists:

- OIDC `sub` as the stable external account ID;
- account type `linkedin_member`;
- display name and HTTPS picture when supplied;
- safe profile-name/locale metadata;
- connection status.

The pairwise OIDC subject is the identity key. A display name is never used as
an identifier. Provider tokens and the optional email value are never placed in
account metadata.

## Organization accounts

Organization discovery queries approved administrator ACLs with:

```http
GET /rest/organizationAcls?q=roleAssignee&role=ADMINISTRATOR&state=APPROVED
```

Pagination is bounded, organization URNs are validated, duplicate IDs are
discarded, and every ID is resolved with the versioned official organization
lookup endpoint. MediaRouter persists:

- the numeric organization ID as the stable external account ID;
- account type `linkedin_organization`;
- localized organization name;
- vanity name when returned;
- a genuine HTTPS playable-stream logo URL when returned;
- the organization URN, approved role, parent member ID, version, and safe
  asset metadata.

A Digital Media Asset URN is not fabricated into an image URL. It remains safe
provider metadata unless LinkedIn returns a real HTTPS playable-stream URL.

Newly discovered organizations are stored as `pending`; their shared user
credential is stored independently for each account only through TokenService.
The authenticated user selects one or more pending accounts through the generic
workspace-scoped endpoint:

```http
POST /v1/social/accounts/select
Content-Type: application/json

{"account_ids":["<pending-social-account-uuid>"]}
```

Selection is idempotent for an already connected account. A disconnected,
errored, revoked, or foreign-workspace account cannot be selected. Concurrent
or repeated discovery reuses the unique
`(workspace_id, provider, external_account_id)` record and does not duplicate
the account. An existing connected organization is not demoted to pending when
rediscovered.

If the application lacks Community Management approval, the token lacks
`rw_organization_admin`, the member lacks an approved administrator role, or
LinkedIn rejects organization access, MediaRouter returns a structured social
permission error. It does not treat the member token as organization authority.

## Token lifecycle and security

The authorization code and client secret are exchanged only by the backend.
TokenService is the only supported credential storage/read boundary. Tokens
are encrypted with the shared social OAuth cipher or stored in the configured
server-side Vault; they never appear in REST responses, frontend state, browser
storage, MCP results, SDK objects, n8n output, account metadata, audit metadata,
or application log fields.

LinkedIn access-token expiry uses the official `expires_in` value. General
LinkedIn applications must reconnect when the access token expires and receive
`SOCIAL_REAUTH_REQUIRED`. Programmatic refresh tokens are available only to
approved Marketing Developer Platform partners. MediaRouter attempts refresh
only when LinkedIn actually returned a refresh token; it never fabricates a
refresh flow. LinkedIn did not document a general OAuth revocation endpoint for
this flow, so disconnect immediately revokes and removes local TokenService
access without fabricating provider revocation success.

## REST, frontend, MCP, n8n, and SDK behavior

LinkedIn remains inside `/v1/social`. No provider-specific REST architecture is
introduced.

- `GET /v1/social/providers` reports LinkedIn configuration and discovery-only
  capabilities.
- `POST /v1/social/accounts/linkedin/connect` starts member or explicit
  organization OAuth.
- `GET /v1/social/accounts/linkedin/callback` uses the existing protected state
  callback.
- `GET /v1/social/accounts` returns member, pending organization, and connected
  organization records without credentials.
- `POST /v1/social/accounts/select` connects workspace-owned pending candidates.
- Existing reconnect and disconnect endpoints apply unchanged.

The frontend renders backend-provided account types and capabilities, offers
separate dynamic connection actions when multiple account types exist, lists
discovered organizations, and selects pending accounts. It contains no static
LinkedIn account or capability data.

MCP `social.list_providers`, `social.get_capabilities`, and
`social.list_accounts` recognize LinkedIn through SocialService. The n8n Social
node and TypeScript/Python SDKs use the same generic provider, account-type,
account-list, and connection contracts. No LinkedIn credential is accepted by
these clients.

## Capabilities and Phase 6A limitations

The provider reports `implementation_status: implemented` only for OAuth and
account discovery. Account types are exactly:

```text
linkedin_member
linkedin_organization
```

All of these remain unavailable in Phase 6A:

- member or organization publishing;
- text, image, video, document, article, or multi-image posting;
- media upload;
- direct or draft publishing;
- MediaRouter or native scheduling;
- post status reconciliation;
- deletion;
- member or organization analytics.

Future publishing requires explicit evaluation and approval for scopes such as
`w_member_social` and `w_organization_social`, plus current Posts/Images/Videos
API behavior and Page role checks. Analytics may require distinct restricted
permissions. Those scopes must not be added to the Phase 6A connection flow.

## Verification and production approval checklist

- Apply migration `0006_linkedin_oauth_account_type.sql`.
- Configure the exact HTTPS callback and all three LinkedIn environment values.
- Confirm OIDC product access for member discovery.
- Confirm Community Management API tier approval before advertising
  organization discovery to production users.
- Confirm dedicated test members have the expected Page administrator roles.
- Run mocked Phase 6A tests in normal CI.
- Perform a dedicated live OAuth/member/organization discovery check with an
  approved application before declaring the integration production-verified.
- Recheck LinkedIn API version support and approval terms before deployment.

Mocked tests verify URL/scope construction, no undocumented PKCE, state expiry
and replay protection, provider/workspace/redirect binding, safe code exchange,
OIDC member identity, versioned administrator discovery, duplicate prevention,
pending selection, tenant isolation, encrypted token persistence, reauth rules,
and discovery-only capabilities. Mocked tests do not prove LinkedIn has granted
the production application or Page roles; that remains an operator-controlled
live verification.
