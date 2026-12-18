# Decisions

One numbered entry per decision. Newest at the bottom. Never edit the meaning of an old entry: if a decision changes, add a new entry and mark the old one **Superseded by D-n**.

Format: `D-n · date · status` — the decision, then *Why* and (if useful) *Alternatives*.

## Open questions

Questions nobody can answer yet. When one is answered, remove it here and add a decision below.

- **Q1** Is a vendor AI assistant (Cisco's built-in Webex AI Assistant) available to the target users, and which features does it already cover? Avoid building what it already does. *(2026-12-16)*
- **Q2** Can one organization-wide Webex integration be approved by the org admin (Control Hub), with which scopes? Does it support PKCE login for a desktop app? *(2026-12-16)*
- **Q3** What do compliance rules require for messages cached on a laptop: encryption, retention period, legal hold / e-discovery? *(2026-12-16)*
- **Q4** Does the Webex JS SDK WebSocket (`webex.messages.listen()`) connect through a corporate proxy with TLS inspection? Is there a limit on SDK "devices" per user? *(2026-12-16)*
- **Q5** How is a desktop app distributed and approved in an enterprise (software center / MDM, code signing, security review)? *(2026-12-16)*
- **Q6** Is polling at 2 s safe from HTTP 429 over a full day? *(2026-10-25)*

## Log

### D-1 · 2026-10-21 · Active
**Build our own MCP server instead of using Webex's hosted one.**
*Why:* full control over tools and the demo; works on personal accounts. See [webex-mcp-analysis.md](webex-mcp-analysis.md).

### D-2 · 2026-10-25 · Active
**Polling is the default way to get messages; webhook only for home use.**
*Why:* a laptop on a restricted corporate network has no public URL, so webhooks (and tunnels like ngrok) can't reach it. Polling only makes outgoing requests.
*Note:* for a production desktop app, see D-12.

### D-3 · 2026-10-25 · Active
**No bot. Everything goes through the user's own integration login; alerts are posted as the user into a private "Webex Assistant" space, plus a desktop notification.**
*Why:* bots can be blocked by org policy, and Webex never notifies you about your own posts, so the desktop notification is the real alert and the space is the record.

### D-4 · 2026-10-25 · Active
**Two categories: `high` (notify now) and `regular` (held for a summary); `self` for the user's own messages. Precedence high > regular; rules always beat defaults and AI.**
*Why:* simple to explain; missing an urgent message costs more than one extra ping.

### D-5 · 2026-10-25 · Active
**All user-facing text and every LLM prompt lives in `templates/`.**
*Why:* a non-technical teammate must be able to change the wording without touching code.

### D-6 · 2026-10-25 · Active
**One LLM adapter (`shared/llm.py`) using OpenAI Chat Completions + `tools`, with a configurable base URL; built to work on weaker models.**
*Why:* the most widely supported API shape, so any OpenAI-compatible gateway can be plugged in. No agent framework, so the loop stays readable.

### D-7 · 2026-10-25 · Active
**Email is mocked as an outbox folder (`data/outbox/*.eml` + `.html`).**
*Why:* real delivery (SMTP / Microsoft Graph) depends on the environment; it goes behind `shared/emailer.send()` later.

### D-8 · 2026-10-25 · Active
**One tool registry (`shared/tools.py`) shared by the in-app agent, the MCP server, and the UI API.**
*Why:* no duplicated logic; every tool returns `{"data", "display"}`.

### D-9 · 2026-10-26 · Active
**Start with no rules.** @mentions are High by default and AI triage decides the rest; the user creates rules by chatting or in the UI.

### D-10 · 2026-10-26 · Active
**The assistant space is created by the user by hand and found by title (`ASSISTANT_SPACE_TITLE`); the server never creates spaces. Every server post carries a template header.**

### D-11 · 2026-10-26 · Active
**macOS desktop alerts use `osascript`** (terminal-notifier is blocked by recent macOS). Windows uses `win11toast`.

### D-12 · 2026-12-16 · Proposed (direction, not built)
**Production direction: a per-user desktop app, not a central server.** Each user installs an app (Electron is the lead candidate) that logs in with one org-wide Webex integration, receives messages over the Webex JS SDK **WebSocket**, catches up over REST after downtime, stores data in a **local encrypted** database with a retention limit, and calls an approved LLM gateway.
*Why:* answers the main compliance worry (no central store of everyone's messages; each person only keeps what they can already see, on their own device). WebSocket is outbound-only like polling but real-time and cheap at scale.
*Alternatives:* webhook + central relay server (needs an internet-facing endpoint and still sees metadata); central server with a database (the compliance problem); Webex Embedded App (needs a hosted HTTPS server, can't reach a local database).
*Scope:* the POC keeps polling. Details: [discussions/2026-12-16-production-direction.md](discussions/2026-12-16-production-direction.md).

### D-13 · 2026-12-16 · Active
**LLM data-handling concerns are parked for now.** Assume an approved LLM gateway exists; revisit later.

### D-14 · 2026-12-16 · Active
**Docs are the project's memory across sessions and surfaces.** Rules in [README.md](README.md): discussions in `discussions/`, decisions here, concepts in `learn/`, the full system in `architecture.md`. The repo is public: never name the employer or any real organization (a hackathon origin may be mentioned).

### D-15 · 2026-12-16 · Active
**Add a minimal version in `mini/`: standard library only, personal access token, slash commands, optional AI.**
*Why:* a version that runs anywhere Python 3.11 runs (no package installs, works behind a proxy with a CA bundle), small enough to read in one sitting and to rebuild from. The full app stays the reference design.
*Trade-offs:* the token expires after ~12 h; no UI, no natural-language rule changes; wording in `mini/text.toml` (TOML, not Jinja) to avoid a dependency.

### D-16 · 2026-12-18 · Active
**One boolean, `USE_LOCAL_LLM`, switches all AI calls between the remote API and a local Ollama model** (full app and `mini/`).
*Why:* lets the AI run with no data leaving the machine and no API key; Ollama's OpenAI-compatible API means the same code path (only URL, key, model, timeouts change).
*Handling small-model limits:* `extract()` adds a plain-JSON fallback prompt and parses JSON from text when the model ignores the forced tool call; no `parallel_tool_calls` for Ollama; longer timeouts; `localhost` added to `NO_PROXY` so a corporate proxy doesn't catch local calls. Setup: [ollama.md](ollama.md).
