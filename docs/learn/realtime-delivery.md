# Real-time delivery: polling, webhooks, WebSockets, SSE

**TL;DR** — There are two basic ways to learn that something changed on a server: **pull** (you keep asking) or **push** (it tells you). Push needs an open path *to* you. Webhooks open that path by having the server call your public URL; WebSockets open it by having *you* connect out and keep the line open. Behind a firewall, only the "you connect out" kinds work.

## The four patterns

**Polling (轮询)** — the client asks "anything new?" every N seconds.
- Simple, works anywhere you can make an outgoing HTTPS request.
- Wasteful: most requests return nothing. Latency is up to N seconds. At scale (100k clients × every 2 s = 50k requests/second) you hit rate limits (HTTP 429).

**Long polling** — the client asks, and the server *holds the request open* until there is news (or a timeout), then the client asks again. Fewer empty responses than polling; still one request per event. An older technique that predates WebSockets.

**Webhook (回调 / callback)** — you register a URL with the service; when an event happens, the service sends an HTTP `POST` to that URL.
- Efficient and real-time.
- Requires a **public HTTPS endpoint** that the service can reach. A laptop at home or in an office has none (see [corporate-networks.md](corporate-networks.md)); tunnels like ngrok fake one but are often blocked.
- Must verify that the call really came from the service: a shared secret and an HMAC signature header (Webex: `X-Spark-Signature`).
- If your server is down, events are lost unless the service retries.

**WebSocket (长连接)** — the client opens one HTTP connection and "upgrades" it to a two-way channel (`wss://` when encrypted) that stays open. Either side can send at any time.
- The connection is **outgoing** from the client, so it passes firewalls like normal browsing, yet the server can push in real time.
- Costs: you must handle reconnects, heartbeats (pings that detect dead connections), and catch-up for what you missed while disconnected.
- Chat apps (including the Webex app) receive messages this way.

**Server-Sent Events (SSE)** — a one-way cousin of WebSockets: the client makes a normal HTTP request and the server keeps streaming `data:` lines down it. Simpler than WebSockets, built into browsers (`EventSource`), reconnects automatically. Good when only the server needs to push.

## Comparison

| | Who starts the connection | Needs a public URL? | Real-time? | Cost at scale |
|---|---|---|---|---|
| Polling | Client, repeatedly | No | Up to N s late | High (many empty requests) |
| Long polling | Client, once per event | No | Yes | Medium |
| Webhook | **Server** | **Yes** | Yes | Low |
| WebSocket | Client, once | No | Yes | Low (one idle connection each) |
| SSE | Client, once | No | Yes (server → client only) | Low |

Rule of thumb: **whoever starts the connection must be able to reach the other side.** Servers on the internet are reachable; laptops behind firewalls are not.

## In this project

- `listener/poller.py`: polling Webex (the default; works on restricted networks).
- `listener/webhook.py`: webhook mode for home use with ngrok; verifies `X-Spark-Signature`.
- `listener/events.py` + `ui/src/useEvents.ts`: **SSE** from our server to the web UI, for live updates.
- A production desktop app would use the Webex JS SDK's WebSocket (`webex.messages.listen()`) plus REST catch-up. See decision D-12.
- All modes feed the same `process_message()`, so the delivery method is swappable.

## Go deeper

"WebSocket handshake Upgrade header", "heartbeat ping pong", "exponential backoff reconnect", "at-least-once delivery and idempotency" (why we dedupe by message id), "HMAC signature verification", "EventSource API".
