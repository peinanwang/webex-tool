# OAuth 2.0 for desktop apps

**TL;DR** — OAuth lets an app act on your behalf without ever seeing your password. You log in on the provider's own page, approve what the app may do (**scopes**), and the app gets a **token**. Apps that run on users' machines can't keep a secret, so they use **PKCE** to prove that the app finishing the login is the one that started it.

## The roles

| Role | In this project |
|---|---|
| Resource owner | The user (A) |
| Client | Our app (registered in Webex as an **integration**) |
| Authorization server | Webex's login and consent pages |
| Resource server | The Webex REST API |

## The authorization code flow

1. The app opens the browser at the provider's authorize URL with its `client_id`, `redirect_uri`, `scope`, and a random `state`.
2. The user logs in and clicks *Accept*.
3. The provider redirects the browser to `redirect_uri?code=...&state=...` (in our POC: `http://localhost:8000/oauth/callback`).
4. The app checks `state` (protects against forged redirects) and exchanges the one-time `code` for tokens at the token endpoint.
5. The app calls the API with `Authorization: Bearer <access_token>`.

## Tokens

- **Access token**: short-lived key for API calls (Webex: hours to days).
- **Refresh token**: long-lived; trades for a new access token without the user logging in again. Treat it like a password.
- **Scopes**: what the token may do, e.g. `spark:messages_read`. Ask for the least you need; admins review scopes before approving an app.

## Confidential vs. public clients

- A **confidential client** runs on a server and can keep a `client_secret` hidden.
- A **public client** (desktop app, mobile app, single-page web app) ships its code to users. Anything inside it, including a "secret", can be extracted. So the secret proves nothing.

## PKCE ("pixie")

Proof Key for Code Exchange protects public clients:
1. Before step 1, the app makes a random `code_verifier` and sends only its hash, the `code_challenge`.
2. In step 4, it sends the original `code_verifier`.
3. The provider hashes it and compares. Someone who intercepted the `code` doesn't have the verifier, so the code is useless to them.

## How the code gets back to a desktop app (redirect options)

The provider never connects to your computer. It tells **your browser** where to go next (the redirect URI), and the app catches that. Three standard ways (RFC 8252, "OAuth 2.0 for Native Apps"):

| Way | Redirect URI | How the app catches it | Notes |
|---|---|---|---|
| Loopback (本机回环) | `http://127.0.0.1:<port>/callback` | A tiny web server on this computer for a few seconds | What this POC does (port 8000). Used by many CLIs. The provider must accept the URI; a fixed port can be taken by another program, so real apps use a random port if the provider allows any port on loopback |
| Custom URL scheme | `myapp://callback` | The OS opens the app, which reads the URL | Common in desktop apps (registered by the installer). No port to clash |
| Device code | (none) | The app shows a short code; you type it in a browser on any device | For devices with no browser; only if the provider supports it |

**QR-code login** (some chat apps' desktop versions) is a fourth pattern, for a *first-party* app whose phone app is already logged in: the desktop shows a QR code holding a one-time session id and keeps asking the server (long polling) "has this session been approved?"; you scan it with the logged-in phone app and confirm; the server marks the session approved and the desktop's waiting request returns a login token. It's like device code in reverse (the trusted device approves the new one). It isn't available to a third-party app like ours: we must use the provider's OAuth.

Not a webhook: a webhook is the provider's **server** calling yours (needs an address reachable from the internet). In every way above, only your own browser and app talk to each other, and all calls to the provider go outward, so firewalls and NAT don't matter.

## One integration for everyone

An integration is just the app's identity (`client_id`). One registration can serve any number of users: each user logs in and gets **their own** token, limited to what *they* can see. Users never touch the developer portal. In an enterprise, the org admin may have to allow the integration first.

## In this project

- `scripts/login.py`: the authorization code flow with a local callback server (plus a `--paste` fallback).
- Tokens and the refresh token live in the `kv` table; `shared/webex_client.py` refreshes automatically.
- The POC uses a `client_secret` from `.env` (fine for a personal POC). A distributed desktop app would use PKCE (open question Q2).

## Go deeper

"RFC 6749 authorization code grant", "RFC 7636 PKCE", "OAuth state parameter CSRF", "token storage in OS keychain", "OpenID Connect vs OAuth" (login identity vs. API access).
