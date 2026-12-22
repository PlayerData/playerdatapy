# Authentication

PlayerData API uses **OAuth 2.0**. Two grant types depending on integration.

## Choosing a grant type

**1. Do you need to write data — create sessions, update athletes, run any mutation?**

Yes → **Authorisation Code Grant**. Client credentials are read-only and cannot run mutations under any configuration.

**2. Does a user sign in, or is this an unattended server job?**

Unattended and read-only → **Client Credentials Grant**. Anything user-facing → **Authorisation Code Grant**.

| | Authorisation Code | Client Credentials |
|---|---|---|
| Interactive sign-in | Required | None |
| Reads | Yes | Yes |
| Writes (mutations) | Yes | **No** |
| Access scoped by | Club staff membership of the signed-in user | Organisation access granted to the service account |
| Refresh token | Issued | Not issued — re-run the flow |
| Redirect URI | Must be pre-approved | Not used |

Both have a prerequisite that is easy to miss, and each has its own:

- **Authorisation Code** — the signed-in user must be **staff on the target club**. Authenticating successfully tells you nothing about whether you can see a given club's data.
- **Client Credentials** — the service account must have been **granted organisation access by PlayerData**. This cannot be self-served; contact `support@playerdata.com` to have an organisation added to your credentials.

Diagnosing a failure of either check: [Troubleshooting](faq.md#troubleshooting).

## Endpoints

| Purpose | URL |
|---------|-----|
| GraphQL API | `https://app.playerdata.co.uk/api/graphql` |
| OAuth Authorisation | `https://app.playerdata.co.uk/oauth/authorize` |
| OAuth Token/Refresh | `https://app.playerdata.co.uk/oauth/token` |
| Sign Out | `https://app.playerdata.co.uk/api/auth/identities/sign_out` |

## Grant types

**Authorisation Code Grant** — user-based access.

- Interactive sign-in
- Access mirrors what user sees in PlayerData app
- Read **and** write (queries + mutations)
- Redirect URIs must be pre-approved

**Client Credentials Grant** — server-to-server.

- No user sign-in, Client ID + Secret
- **Read-only** (queries only)
- Org-level data access
- Service account must be granted org access

## Permissions

Under the **Authorisation Code Grant**, data access is governed by **club staff membership**: to access a club's data, the authenticated user must be listed as staff for that club. If missing, contact the club administrator.

**Client Credentials Grant** uses organisation-level access — service accounts must be explicitly granted org access by PlayerData.

## Tokens

- Authorisation Code Grant: refresh tokens issued — renew via `refresh_token` grant
- Client Credentials Grant: no refresh token — re-run flow for new token
- Refresh proactively before expiry

## Flows in `playerdatapy`

Four OAuth2 flows supported via `playerdatapy.gqlauth.AuthenticationType`:

| Flow | Use case |
|------|----------|
| `AUTHORISATION_CODE_FLOW` (default) | Confidential clients with a secret |
| `AUTHORISATION_CODE_FLOW_PCKE` | Public clients, no secret |
| `CLIENT_CREDENTIALS_FLOW` | Backend-to-backend |
| `DEVICE_FLOW` | Headless machines with no local browser — user approves on another device |

Both authorisation code flows send an S256 PKCE challenge; `AUTHORISATION_CODE_FLOW` also sends the client secret on the token exchange.

Contact `support@playerdata.com` to request credentials.

## Client credentials — raw HTTP

```bash
curl -X POST https://app.playerdata.co.uk/oauth/token \
  -d "grant_type=client_credentials" \
  -d "client_id=$CLIENT_ID" \
  -d "client_secret=$CLIENT_SECRET"
```

Response:

```json
{
  "access_token": "eyJ...",
  "token_type": "Bearer",
  "expires_in": 7200
}
```

Use the `access_token` as `Authorization: Bearer <token>` on subsequent requests.

## Client credentials — Python SDK

```python
from playerdatapy.playerdata_api import PlayerDataAPI
from playerdatapy.gqlauth import AuthenticationType

api = PlayerDataAPI(
    client_id="...",
    client_secret="...",
    authentication_type=AuthenticationType.CLIENT_CREDENTIALS_FLOW,
)
```

The SDK persists tokens to disk. See [Python SDK → Authentication](reference/authentication/GraphqlAuth.md).

## Authorisation Code flow — Python SDK (PKCE)

```python
from playerdatapy.gqlauth import GraphqlAuth, AuthenticationType

auth = GraphqlAuth(
    client_id="...",
    type=AuthenticationType.AUTHORISATION_CODE_FLOW_PCKE,
)
```

SDK opens a browser, captures the redirect, exchanges code → token, stores it. Override the storage path with `token_file=`.

## Device flow — Python SDK

For headless machines with no local browser. The SDK requests a code, prints a URL and short user code to approve in a browser on any device, and polls until a token is issued.

```python
from playerdatapy.gqlauth import GraphqlAuth, AuthenticationType

auth = GraphqlAuth(
    client_id="...",
    type=AuthenticationType.DEVICE_FLOW,
)
```

Confidential clients must also pass `client_secret="..."` — it is sent on both the device-code request and each token poll. Public clients omit it.

The token (including a refresh token) is stored to disk like the other flows; override the path with `token_file=`.

## Token refresh — Python SDK

The SDK refreshes tokens automatically when it has a refresh token. A rejected refresh raises `RefreshFailedError`. For your own `httpx.AsyncClient`, pass `auth.httpx_auth`:

```python
async with httpx.AsyncClient(auth=auth.httpx_auth) as http:
    ...
```

## Authorisation Code flow — manual (any language)

1. Send the user to:
   ```
   https://app.playerdata.co.uk/oauth/authorize
     ?response_type=code
     &client_id=$CLIENT_ID
     &redirect_uri=$REDIRECT_URI
   ```
2. Receive the `code` parameter on your registered redirect URI.
3. Exchange for tokens (confidential client — include `client_secret`):
   ```bash
   curl -X POST https://app.playerdata.co.uk/oauth/token \
     -d "grant_type=authorization_code" \
     -d "code=$CODE" \
     -d "client_id=$CLIENT_ID" \
     -d "client_secret=$CLIENT_SECRET" \
     -d "redirect_uri=$REDIRECT_URI"
   ```
   For public clients, omit `client_secret`.
4. Refresh later:
   ```bash
   curl -X POST https://app.playerdata.co.uk/oauth/token \
     -d "grant_type=refresh_token" \
     -d "refresh_token=$REFRESH_TOKEN" \
     -d "client_id=$CLIENT_ID"
   ```

## Pointing at a different environment

By default the SDK talks to production (`https://app.playerdata.co.uk`). To target a preview or staging environment, pass `base_url` — it sets both the GraphQL endpoint (`<base_url>/api/graphql`) and the OAuth endpoints (`<base_url>/oauth/token`, `<base_url>/oauth/authorize`):

```python
from playerdatapy.playerdata_api import PlayerDataAPI

api = PlayerDataAPI(
    client_id="...",
    base_url="https://preview.playerdata.co.uk",
)
```

If you'd rather not touch the call site, set environment variables instead — they supply the defaults when `base_url` is omitted:

| Variable | Overrides | Default |
|----------|-----------|---------|
| `PLAYERDATA_BASE_URL` | API + OAuth base URL | `https://app.playerdata.co.uk` |
| `PLAYERDATA_GRAPHQL_URL` | GraphQL endpoint only | `<PLAYERDATA_BASE_URL>/api/graphql` |

An explicit `base_url=` argument always wins over the environment variables.

## Env vars (used in examples)

```bash
export CLIENT_ID=your_client_id
export CLIENT_SECRET=your_client_secret
export CLUB_ID=your_club_id
```
