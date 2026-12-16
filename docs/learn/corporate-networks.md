# Corporate networks: why some things just don't connect

**TL;DR** — Office and home networks let you connect **out** to the internet but don't let the internet connect **in** to you. Corporate networks add a **proxy** that every outgoing request must go through, and often **TLS inspection**, which breaks certificate checks until you trust the company's certificate authority.

## Inbound vs. outbound

- **Outbound**: your laptop starts a connection to a server (opening a website, calling an API). Normally allowed.
- **Inbound**: someone on the internet starts a connection to your laptop. Normally impossible, because:
  - **NAT** (network address translation): your laptop has a private address (e.g. `10.x.x.x`, `192.168.x.x`) shared behind one public address. The router doesn't know which device an unsolicited incoming connection is for.
  - **Firewalls** drop unsolicited incoming traffic on purpose.
- Replies to your own outbound connections do come back in — that's how a WebSocket can push to you (see [realtime-delivery.md](realtime-delivery.md)).

Consequence: a webhook can't reach a laptop. Tunnels (ngrok) work around this by having the laptop connect *out* to the tunnel service, which then forwards inbound traffic — and are therefore often blocked by corporate policy.

## DMZ

A network zone for servers that *must* accept connections from the internet (public websites, webhook receivers), separated from the internal network by firewalls. Putting a new service there means a security review, because it's an entry point for attackers.

## HTTP proxy

In many companies, outgoing traffic must go through a **proxy server** that applies policy (blocked sites, logging). Programs find it through environment variables: `HTTPS_PROXY`, `HTTP_PROXY`, `NO_PROXY` (hosts that skip the proxy, e.g. `localhost`). Most HTTP libraries (Python `httpx`/`requests`, Node with extra setup) read these.

## TLS inspection ("man in the middle", done on purpose)

HTTPS encrypts traffic so only you and the server can read it. The server proves its identity with a **certificate** signed by a **certificate authority (CA)** that your computer trusts.

To inspect HTTPS traffic, a corporate proxy decrypts it and re-encrypts it with a certificate signed by the **company's own CA**. Browsers on managed work laptops trust that CA (IT installs it), but many programs use their own list of trusted CAs and fail with `CERTIFICATE_VERIFY_FAILED` / `unable to get local issuer certificate`.

The fix is to tell each runtime about the company CA bundle (a `.pem` file), never to turn verification off:

| Runtime | Setting |
|---|---|
| Python (`ssl`, `httpx`) | `SSL_CERT_FILE=/path/to/ca-bundle.pem` |
| Python `requests` | `REQUESTS_CA_BUNDLE=...` |
| Node.js / Electron | `NODE_EXTRA_CA_CERTS=...` |
| curl | `--cacert` or `CURL_CA_BUNDLE` |
| git | `git config http.sslCAInfo ...` |

## Browsers and `localhost`

A web page served from a public HTTPS site generally can't call `http://localhost:...` on your machine:
- **Mixed content**: an HTTPS page loading plain-HTTP resources is blocked (browsers make some exceptions for `localhost`).
- **Private Network Access** (Chrome): public sites are restricted from sending requests to private/local addresses, to stop websites from attacking devices on your network.

That's why a Webex Embedded App (a page hosted on a public server) can't simply read a database inside a desktop app.

## In this project

- Polling is the default because it's outbound-only (decision D-2).
- `.env.example`: commented-out `HTTPS_PROXY` and `SSL_CERT_FILE`.
- The UI binds to `localhost` only, because it has no login and shows private messages.

## Go deeper

"NAT traversal", "private IP ranges RFC 1918", "forward proxy vs. reverse proxy", "TLS handshake and certificate chain", "PAC file proxy auto-config", "Chrome Private Network Access".
