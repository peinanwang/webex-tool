# Learn

Concept notes written while building this project, for growing breadth and depth as an engineer. Each note explains the idea in plain words, shows the trade-offs, and points to where it appears in this repo.

Template for a new note: **TL;DR** → the concepts → trade-offs (a table if useful) → *In this project* → *Go deeper* (search terms). Key terms may carry a Chinese translation in brackets.

## Index

| Note | What it covers | Added |
|---|---|---|
| [realtime-delivery.md](realtime-delivery.md) | Polling (轮询), long polling, webhooks (回调), WebSockets (长连接), SSE; push vs. pull | 2026-12-16 |
| [corporate-networks.md](corporate-networks.md) | Inbound vs. outbound, NAT, firewalls, DMZ, HTTP proxies, TLS inspection and CA bundles, browser limits on `localhost` | 2026-12-16 |
| [oauth-for-desktop-apps.md](oauth-for-desktop-apps.md) | OAuth 2.0 roles and flow, access vs. refresh tokens, scopes, public vs. confidential clients, PKCE | 2026-12-16 |
| [desktop-apps.md](desktop-apps.md) | Electron vs. Tauri vs. native, sidecar processes, packaging, code signing, auto-update, enterprise distribution; update: locking a local web UI to the app window | 2026-12-16, 2026-12-31 |
| [data-on-device.md](data-on-device.md) | Encryption at rest, SQLCipher, OS keychains, retention, data minimization, legal hold / e-discovery | 2026-12-16 |
| [local-storage-sizing.md](local-storage-sizing.md) | How much disk a local message store needs, how to estimate it, retention, SQLite `VACUUM` | 2026-12-30 |
| [sandboxes-and-fakes.md](sandboxes-and-fakes.md) | What the UI sandbox really is: temp data, a cut-off external service, an injection point; fakes, stubs, mocks | 2026-12-30 |
| [search-and-rag.md](search-and-rag.md) | Full-text search (FTS5), embeddings, hybrid search, RAG, citations; update: AI-expanded keyword search; then FTS5 with porter stemming and BM25 (D-26) | 2026-12-16, 2026-12-31 |
| [sqlite-in-production.md](sqlite-in-production.md) | Is SQLite enough when every user runs the app locally? Why yes; what production needs (encryption, file location, upgrades, packaging) | 2026-12-31 |
