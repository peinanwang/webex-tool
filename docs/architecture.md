# Architecture

Everything needed to understand this system — or rebuild it from scratch in another codebase — in one file. For the reasons behind each choice see [decisions.md](decisions.md); for the step-by-step build order see [PLAN.md](PLAN.md).

## 1. What it does

**Webex Assist** is a personal assistant for Webex that runs on the user's (**A**'s) computer (D-20). It keeps a local copy of A's new messages and lets A ask about them in plain words: summaries (any period, person, space), search, a written answer, "what do I still owe". A's **rules** decide what happens to each incoming message (D-21, [rule-precedence.md](rule-precedence.md)):

- **Notify** (`category='high'`) — a desktop notification right away.
- **Mute** / no rule (`category='regular'`) — stored quietly. Exception: with no matching rule, an @mention of A notifies.
- **Self** — A's own messages outside the assistant space; stored for context only.
- **Auto-reply** — separate from the category: an automatic answer sent as A, with an optional end time (D-22).

There is no focus mode (D-22): notifications follow the rules at all times. A chats with the assistant in the **desktop window** (Electron, D-20) and, optionally, in a private Webex space (the "Webex Assistant" space, `ASSISTANT_SPACE=on`, D-23) — the same conversation in both places. Guardrails and privacy controls are in §8.

## 2. Constraints that shaped the design

| Constraint | Consequence |
|---|---|
| Must work on a **restricted corporate network**: no inbound connections, no tunnels, bots may be blocked, HTTPS proxy with TLS inspection | **Polling** by default (outbound only). No bot: all Webex calls use A's own OAuth **integration** login. Proxy + CA bundle via `.env` |
| An integration acts **as A**, and Webex never notifies you about your own messages | Alerts = a **desktop notification** (plus a post in the assistant space if it's on) |
| A's messages must stay on A's computer (D-20) | SQLite on the laptop; the UI only opens in the desktop app (token lock, §10); messages go to the LLM only when A asks for a summary or an answer, minus excluded spaces, redacted (§8) |
| The app only sees messages from when it started (no history backfill) | Questions about earlier periods fetch the missing part from Webex on demand (`shared/history.py`), kept 24 hours |
| Every post we make as A shows up when we poll | Record each posted id in `app_posts` and skip it, or we'd reply to ourselves forever |
| Webex API can't mute, block, or suppress notifications | A mutes spaces / uses DND in the Webex client; we only decide what to *alert* about |
| Webhook payloads contain only ids | Always `GET /v1/messages/{id}` for the text |
| Non-technical teammates edit wording | **All** user-facing text and LLM prompts live in `templates/` |
| The LLM may be a weaker model behind an OpenAI-compatible gateway | Chat Completions + `tools` only; structured output by forced tool call; slash commands work with no LLM |

## 3. Processes

Two processes share one SQLite database (WAL mode). They never talk to each other directly. More pictures (the whole system on one computer, what goes to the AI, the message flow, a chat question step by step): [diagrams.md](diagrams.md).

```mermaid
flowchart LR
    W["Webex<br/>colleagues message A"]
    FA["Webex Assistant space<br/>(created by A; only A in it)"]
    subgraph L["listener/ — always-on app (FastAPI)"]
        direction TB
        P["Poller (or webhook)"] --> PM["process_message"]
        PM --> T["Triage<br/>most specific rule → @mention → AI (opt.) → stored"]
        PM --> AG["Agent<br/>LLM + tools"]
        T --> N["Notifier<br/>(notify)"]
        SC["Scheduler<br/>retention"]
        API["/api + SSE + serves ui/"]
    end
    TOOLS["shared/tools.py<br/>one tool registry"]
    TPL["templates/<br/>all wording + prompts"]
    DB[("SQLite<br/>messages · rules · auto_replies<br/>summaries · chat_messages · chat_topics · kv · app_posts")]
    LLM["LLM<br/>(OpenAI API or any compatible gateway)"]
    DESK["Desktop notification<br/>(macOS; Windows supported)"]
    HIST["Webex history<br/>(fetched on demand)"]
    UI["Desktop window (desktop/ + ui/)<br/>Chat · Summaries · Rules · Docs"]
    MCP["mcp_server/<br/>(Claude Code / Copilot)"]

    W -- "poll every 0.5–2s" --> P
    FA -. "A's chat turns (optional)" .-> P
    N -. "post as A (optional)" .-> FA
    N --> DESK
    AG -- "reply as A" --> FA
    AG <--> LLM
    AG --> TOOLS
    API --> TOOLS
    MCP --> TOOLS
    TOOLS <--> DB
    PM --> DB
    TOOLS -- "older periods" --> HIST
    UI <--> API
    N & AG -. render .-> TPL
```

1. **`listener/`** — the always-on FastAPI app. The desktop app (`desktop/`) starts it; for development, `python -m listener` → http://localhost:8000 (binds to localhost only). It finds new messages, runs the pipeline, the agent, the retention job, the JSON API, Server-Sent Events, and serves the built UI (`ui/dist`).
2. **`mcp_server/`** — an MCP server over stdio so Claude Code / Copilot can call the same tools (a dev and test bench). Never `print()` there: stdout is the MCP channel.

## 4. Code map

| Piece | Code | Job |
|---|---|---|
| Entry point | `listener/main.py`, `listener/__main__.py` | Start-up: login check, find the assistant space (if `ASSISTANT_SPACE=on`; posts "online"/"offline"), start poller/webhook, scheduler, API; the `desktop_only` middleware (token lock) |
| Poller | `listener/poller.py` | `GET /v1/rooms?sortBy=lastactivity`, then `GET /v1/messages?roomId=` for rooms active since their cursor. Per-room cursor in `kv`, dedupe by id, first run starts at "now" (no history backfill). Honors `Retry-After` on HTTP 429 |
| Webhook (home only) | `listener/webhook.py` | Verifies `X-Spark-Signature` (HMAC-SHA1 with the webhook secret); re-registers on start because free ngrok URLs change |
| Pipeline | `listener/pipeline.py` → `process_message()`, `store_fetched()` | The one path every live message takes (see §5); `store_fetched` stores an older message fetched on demand (rules set its category; never notifies or auto-replies) |
| Assistant bridge | `listener/assistant.py` | A's message in the assistant space → chat topic check → agent reply (in a background thread) → posted back; questions sent while the app was off get a "late answer" note |
| Triage rules | `shared/rules.py` | Pure functions, unit-tested: which rules match, most specific wins (`LEVEL`: sender 1 > space 2 > keyword 3 > mention 4; mute wins a tie) |
| Search | `shared/search.py`, `db.search_messages_fts` | Local full-text search (SQLite FTS5, D-26): messages with any of the terms (each a phrase), English word forms match, accents ignored, ranked by how many terms matched, then BM25, then date; `/search` takes `from:` `in:` and a period; a `LIKE` scan if FTS5 is missing |
| History fetch | `shared/history.py` | `ensure(start, space, sender)`: for periods before the app started, page back through `GET /v1/messages?before=` for up to `FETCH_MAX_SPACES` spaces × `FETCH_MAX_PAGES` pages; remembers per room how far back it has (`kv fetched_from:<roomId>`); never raises |
| Privacy | `shared/privacy.py` | Excluded spaces (`EXCLUDED_SPACES` + `kv excluded_spaces`), redaction of emails / phone numbers / 6+ digit numbers, the "sent to the AI" sources line |
| Chat topics | `shared/topics.py` | Which turns the AI remembers: the current topic; a new one after `TOPIC_MAX_TURNS` follow-ups, `TOPIC_MAX_MINUTES`, or `/new` |
| AI triage | `shared/triage_ai.py` | For messages no rule matched; prompt `templates/prompts/triage.md`; returns `None` on LLM failure so triage never blocks |
| Notifier | `shared/notifier.py`, `shared/desktop_notify.py` | `NOTIFY_CHANNELS`: `desktop` (`osascript` on macOS — text passed as arguments, never pasted into the script; `win11toast` on Windows; `electron` = an SSE event for the desktop app) and `assistant_space` (post as A, if the space is on) |
| Agent | `shared/agent.py` | Slash commands first (no LLM), else the tool-calling loop with the current topic's turns; `OFF_TOPIC` answers become a fixed reply |
| LLM adapter | `shared/llm.py` | The only file importing `openai`. `chat()` (with tools, no parallel tool calls) and `extract()` (structured output via a forced tool call). Usage caps: `request()` counts one user request however many calls it makes; `LimitReached` when `AI_MAX_PER_HOUR` / `AI_MAX_PER_DAY` is used up (counters in `kv ai_calls:<hour>` / `<day>`); live triage runs `uncounted()` |
| Tools | `shared/tools.py` | The single registry (see §7) |
| Summaries | `shared/summary.py` | Any period, optional person / space filter. Excluded spaces left out, at most `AI_MAX_MESSAGES` newest, text redacted; LLM writes JSON (`templates/prompts/summarize.md`), `templates/summary/summary.md` renders it with the filters and the sources line |
| Email | `shared/emailer.py` | `send()` → outbox backend: `.eml` + `.html` in `data/outbox/` ("Email me" on a summary) |
| Scheduler | `listener/scheduler.py` | APScheduler: retention at start and hourly (live messages older than `RETENTION_DAYS`, fetched ones older than `FETCHED_TTL_HOURS`). The end-of-day summary was removed (D-23) |
| Assistant space | `shared/assistant_space.py` | Find the space by `ASSISTANT_SPACE_TITLE` (only if `ASSISTANT_SPACE=on`); post with the header template; record ids in `app_posts` |
| Webex client | `shared/webex_client.py` | httpx wrapper: auth header, auto refresh of OAuth tokens, 429 handling, `post_lock` |
| Templates | `shared/templates.py` | Sandboxed Jinja2; reads `TEMPLATES_DIR` on each render (edits apply without restart) |
| UI API | `listener/api.py` | JSON endpoints under `/api` (status incl. AI usage, messages, rules + preview, profile, auto-replies, chat + topics, summaries + downloads, docs pages, templates) |
| Live updates | `shared/events.py`, `listener/events.py` | In-process event bus → `GET /api/events` as Server-Sent Events |
| DB | `shared/db.py` | Schema, migrations (keep `kv`!), all queries; one short-lived connection per call |
| Logging | `shared/log.py` | `log()` to stderr — never `print()` (shared code also runs inside the MCP server) |
| Scripts | `scripts/` | `login.py` (OAuth), `reset_demo.py`, `seed_rules.py`, `setup_assistant_space.py`, `eval_triage.py`, `eval_assistant.py`, `ui_sandbox.py` (real app on a fake use-case world, incl. fake Webex history; `scenarios` lists the demo), `send_test_messages.py` (end-to-end test with real accounts) |
| UI | `ui/` | React + Vite + TypeScript + Tailwind; hash router; all labels in `ui/src/copy.ts` |

## 5. Message flow: `process_message(message_id)`

```
1. id already in messages?            → stop ("duplicate")
2. id in app_posts (we posted it)?    → stop ("skipped:own-post")
3. fetch text: GET /v1/messages/{id}  (unless the poller already has it)
4. in the assistant space?
     from A   → agent replies         ("assistant")
     not A    → ignore
5. from A, elsewhere                  → store category=self, reason=self ("self")
6. everyone else → triage (D-21, rule-precedence.md):
     a. enabled rules that match → the most specific level wins: sender > space > keyword > mention;
        at that level a mute rule beats a notify rule; then the oldest rule
     b. no rule, A @mentioned (or @all)  → high   (reason "default:mention")
     c. AI_TRIAGE=on (default off, D-18) → AI decides with reason "ai: …" (fills gaps only; excluded spaces skipped)
     d. otherwise                        → regular (reason "default")
   store row (category, reason, decided_by, source='live')
7. category=high                      → notify (desktop + assistant space if on), set notified_at
8. an active auto-reply matches?      → post it as A into the sender's space (shared/auto_reply.py; guards below)
9. publish an SSE event               → UI updates live
```

Rules always beat defaults and AI. Older messages fetched for a question go through `store_fetched()` instead: rules set their category, but they never notify or get an auto-reply.

## 6. Data model (SQLite, `data/focus.db`)

| Table | Holds | Key columns |
|---|---|---|
| `kv` | Settings and state | OAuth tokens + refresh token, A's personId, per-room poll cursors, `poll_started_at` (what's local starts here), `fetched_from:<roomId>`, `excluded_spaces`, `ai_calls:<hour>` / `<day>`, `current_topic_id`, focus profile, assistant space id, webhook id |
| `messages` | Every message seen (not the assistant space) | `id` (Webex id = dedupe key), `room_id/title/type`, `person_id/email/name`, `text`, `created` (Webex UTC string, compares as text), `mentioned_me`, `category` (`high` = notified / `regular` = stored / `self`), `reason`, `decided_by` (`rule`/`default`/`ai`/`self`), `source` (`live` / `fetched`), `notified_at`, `feedback`, `focus_on` (legacy) |
| `messages_fts` | FTS5 full-text index over `messages.text` (no copy of the text; triggers keep it in step; rebuilt at every start; tokenizer `porter unicode61 remove_diacritics 2`) | `rowid` = `messages.rowid` |
| `rules` | A's rules | `category` (`high`/`regular`), `match_type` (`sender`/`space`/`keyword`/`mention`/`topic`), `value` (keyword rules: alternatives separated by `,` `，` `、` `|`), `enabled`, `label` (readable name, e.g. the topic), `source` (`''` user / `profile`) |
| `focus_sessions` | Legacy (focus mode was removed, D-22); kept so old databases open | |
| `app_posts` | Ids of every message we posted as A | `webex_message_id` |
| `chat_messages` | The assistant conversation (shared by Webex space and UI) | `role` (`user`/`assistant`/`notice`), `text`, `source` (`webex`/`ui`/`system`), `cards_json`, `topic_id` |
| `chat_topics` | Chat topics (the sidebar's past chats; what the AI remembers) | `title` (first question), `started_at`, `ai_turns` |
| `auto_replies` | Automatic answers sent as A | `match_type` (`direct_or_mention`/`sender`/`space`/`keyword`), `value`, `reply`, `until` (UTC end time, `''` = none), `enabled`, `focus_only` (legacy) |
| `auto_reply_log` | Every auto-reply sent (for the cooldown) | `auto_reply_id`, `room_id`, `person_email`, `message_id` (answered), `sent_at` |
| `summaries` | Saved summaries | `kind` (`on_demand`; legacy `focus_session`/`end_of_day`), period, `scope` (`held` = not notified only / `all`), `filters` (JSON: sender, space), `data_json` (LLM output), `markdown` (rendered), `delivered_to` |

## 7. Tools (one registry)

Defined once in `shared/tools.py` with `@tool`; used by the agent (as OpenAI tool specs), the MCP server, and the UI API. Each returns `{"data": …, "display": <rendered template>}` (plus optional UI `cards`). Descriptions are short with an example, for weaker models.

Status: `get_status` · Rules: `list_rules`, `add_rule`, `set_rule_enabled`, `delete_rule` (needs `confirm`), `test_rule` · Watches (notify keyword/topic rules): `list_watches`, `watch`, `unwatch` · Messages: `search_messages` (local, fetches older history), `answer_from_messages` (AI answer from the matches), `pending_replies`, `find_contacts`, `find_spaces`, `mark_message`, `get_triage_stats` · Summaries: `summarize` (hours / start–end, sender, space), `list_summaries`, `get_summary`, `email_summary` · Auto-replies: `list_auto_replies`, `add_auto_reply` (with `until`), `set_auto_reply_enabled`, `delete_auto_reply` · Privacy: `get_privacy`, `set_space_excluded` · Profile: `get_focus_profile`, `set_focus_profile` (saves the text and proposes rules), `apply_focus_profile` (saves the proposal), `explain_focus_profile`.

Slash commands (no LLM): `/status`, `/summary [3h|today|held|all]`, `/search words`, `/pending`, `/rules`, `/rule on|off|delete N`, `/watch [word]`, `/unwatch word`, `/topic subject`, `/profile [text|explain|apply]`, `/autoreply [[HH:MM] text | on|off|delete N]`, `/privacy`, `/exclude space`, `/include space`, `/new`, `/ping`, `/help`. Full catalog: [ai-tools.md](ai-tools.md). Use cases: [USE_CASES.md](USE_CASES.md).

## 8. AI pieces

- **Agent loop** (`shared/agent.py`): system prompt from `templates/prompts/assistant.md` → `llm.chat()` with tool specs and the current topic's turns → run each tool call → feed results back → repeat until a text answer (bounded by `AGENT_MAX_STEPS`). The final answer passes through `templates/chat/answer.md`. The whole loop is one request for the usage caps.
- **Guardrails** (D-23): off-topic questions → the model answers `OFF_TOPIC` → `templates/chat/off_topic.md`; usage caps (`AI_MAX_PER_HOUR`=20, `AI_MAX_PER_DAY`=100) → `templates/chat/ai_limit.md`; chat topics (5 follow-ups / 30 minutes) → `templates/chat/topic_new.md`; at most `AI_MAX_MESSAGES`=200 messages per request.
- **Search and answers**: the AI turns a question into words (`search_messages(words=…)`, key terms and synonyms in English) and `shared/search.py` finds them locally — no message goes to the AI (🟡). `answer_from_messages` sends only the matches (privacy-filtered, redacted, capped) to `llm.extract()` with `templates/prompts/answer.md` → `{answer, cited}` → `templates/chat/search_answer.md` with the sources line (🔴). Both fetch older history first when the period starts before `poll_started_at`; so does `summarize`.
- **Privacy** (`shared/privacy.py`): every path that sends messages to the AI (summaries, answers, live triage) drops excluded spaces and redacts the text, and the result says how many messages from which spaces were sent.
- **Keywords from plain language** (`shared/profile_rules.py`, prompt `templates/prompts/keywords.md`): a topic becomes one keyword rule with many alternatives and a `label`; the focus profile becomes a proposal `{groups[{label, keywords}], people[{name, email}], spaces[{name, title}]}` kept in `kv` (`profile_pending`) until A confirms; then it replaces all `source='profile'` rules. Names are resolved against people and spaces already seen in `messages`. One AI call at set-up; matching is in `shared/rules.py` with no AI (decision D-18).
- **Auto-replies** (`shared/auto_reply.py`, no AI): after a message from someone else is stored, the oldest enabled auto-reply that matches (`direct_or_mention` = a 1:1 message or an @mention; or sender / space / keyword like rules) is posted **as A** with `user_send` into that space, rendered by `templates/notify/auto_reply.md` ("🤖 **Auto-reply**: …"), and a notice goes to the assistant space. Guards: never for A's own messages or in the assistant space; never answer a message starting with "🤖" (stops two users' apps answering each other); not after its `until` end time (`/autoreply 18:00 …`, parsed by `shared/timeutil.parse_until`); at most one per person per space every `AUTO_REPLY_COOLDOWN_HOURS` (default 4); never for fetched (old) messages; the reply never quotes the message; failures are logged and never stop the pipeline. Tools: `list_auto_replies`, `add_auto_reply`, `set_auto_reply_enabled`, `delete_auto_reply`; quick command `/autoreply [[HH:MM] text | on|off|delete N]`; Rules page section; API `/api/auto-replies`.
- **Summary files** (`shared/export.py`): the summary Markdown as plain text or `.docx` (python-docx), served by `GET /api/summaries/{id}/download?format=txt|md|docx`.
- **Profile live triage** (optional, `AI_TRIAGE=on`, off by default; `shared/triage_ai.py`): only for messages no rule matched (it fills gaps, D-21). Inputs are A's **profile** (plain-language "what matters to me"), A's past **corrections** as examples, and **topic rules**; the message text is redacted and excluded spaces are skipped. Output via `llm.extract()`: `{category, reason}`. Not counted in the usage caps. `TRIAGE_MODEL` can be a smaller model.
- **Summaries**: `llm.extract()` returns structured JSON; the template owns the layout.
- **Evaluation**: `scripts/eval_triage.py` (accuracy vs. A's feedback), `scripts/eval_assistant.py` (which tools the model picks for ~30 phrases), `scripts/send_test_messages.py` (sends the messy cases in `scripts/test_messages.yaml` as B and C with their personal access tokens, then reads A's DB by message id and reports captured / category / expected; Webex message ids are the same for every member of a space).

## 9. Templates

`templates/notify/` (alerts), `templates/chat/` (every chat reply, incl. `space_post.md` — the "🤖 **Webex Assistant**" header that tells server posts apart from A's own), `templates/summary/` (summary + email), `templates/prompts/` (every LLM prompt), `templates/ui/` (`locked.html`, the page a browser gets when the desktop lock is on). Each file starts with a comment listing its placeholders; `templates/samples.yaml` has sample data for each; `pytest` renders all of them. The template API (`/api/templates`, with preview and validation) remains; the UI tab for it was removed (D-20).

## 10. Web UI

React + Vite + TS + Tailwind in `ui/`, built to `ui/dist`, served by the listener and shown in the desktop app's window (D-20). Tabs: **Chat** (past chats sidebar from `/api/topics`, "New chat", quick-command chips, cards under replies), **Summaries** (new summary: last 3/8/24 hours, 7 days or dates, optional person / space; read, regenerate, download, email), **Rules** (Notify / Mute rules with "affects N of today's messages" preview, toggle, delete; try a message; profile; auto-replies with end time), **Docs** (`docs/USER_GUIDE.md`, `docs/USE_CASES.md`, `docs/rule-precedence.md` via `/api/docs/{guide|use-cases|rules}`). The top bar shows today's counts, polling health, and AI usage. Live updates over SSE (`/api/events`).

**Desktop-only lock:** when `APP_TOKEN` is set (the Electron app sets a random one each start and adds `X-App-Token` to every request of its window), the `desktop_only` middleware in `listener/main.py` answers every other request with 403 and `templates/ui/locked.html`; `/health` and `/webhook` stay open. Without `APP_TOKEN` (terminal, tests, sandbox) nothing is locked.

## 11. Configuration (`.env`, see `.env.example`)

| Area | Keys |
|---|---|
| Webex login | `WEBEX_CLIENT_ID`, `WEBEX_CLIENT_SECRET`, `WEBEX_REDIRECT_URI`, `WEBEX_SCOPES` |
| Getting messages | `LISTENER_MODE` (`polling`/`webhook`), `POLL_INTERVAL`, `PUBLIC_URL`, `WEBHOOK_SECRET` |
| Alerts | `NOTIFY_CHANNELS`, `DESKTOP_NOTIFIER`, `UI_URL` |
| Assistant space | `ASSISTANT_SPACE` (off), `ASSISTANT_SPACE_TITLE`, `ASSISTANT_NAME` |
| AI | `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL`, `AI_TRIAGE` (off), `TRIAGE_MODEL` |
| Limits (D-23) | `AI_MAX_PER_HOUR` (20), `AI_MAX_PER_DAY` (100), `AI_MAX_MESSAGES` (200), `DEFAULT_DAYS_BACK` (7), `TOPIC_MAX_TURNS` (5), `TOPIC_MAX_MINUTES` (30) |
| Privacy | `EXCLUDED_SPACES`, `REDACT` (on) |
| History fetch | `FETCH_MAX_SPACES` (5), `FETCH_MAX_PAGES` (5), `FETCHED_TTL_HOURS` (24) |
| Email | `EMAIL_TO` |
| Auto-replies | `AUTO_REPLY_COOLDOWN_HOURS` |
| Desktop | `APP_TOKEN` (set by the desktop app; locks the UI to its window) |
| Storage | `DB_PATH`, `TEMPLATES_DIR`, `RETENTION_DAYS` (7; delete live messages older than N days; 0 = keep) |
| Network | `HTTPS_PROXY`, `SSL_CERT_FILE` |

## 12. Adapting to another environment

Environment-specific parts are isolated so moving the system only touches these places:

| Concern | Default here | Where to change |
|---|---|---|
| LLM | OpenAI API, direct | `.env`: `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `LLM_MODEL`; only `shared/llm.py` if the gateway needs special auth or another SDK |
| Email | Outbox folder | A new backend in `shared/emailer.py` + `EMAIL_BACKEND` |
| Desktop alert | macOS `osascript` | `.env`: `DESKTOP_NOTIFIER` (`win11toast` on Windows; `electron` when the desktop app shows them) |
| Getting messages | Polling | `.env`: `LISTENER_MODE`, `POLL_INTERVAL`; a new mode only needs to call `process_message()` |
| Network | Direct | `.env`: `HTTPS_PROXY`, `SSL_CERT_FILE` |
| Alert channels | `assistant_space,desktop` | `.env`: `NOTIFY_CHANNELS` |

**Rebuild order** (each step testable on its own; see [PLAN.md](PLAN.md) phases): DB + config → OAuth login + Webex client → polling + pipeline + rules (most specific wins) → templates + desktop notifier → tool registry (+ MCP) → agent + slash commands → summaries, search, history fetch, privacy → guardrails (caps, topics) → UI (chat, summaries, rules, docs, SSE) → desktop app + lock → optional: assistant space, live triage.

## 13. Minimal version (`mini/`)

A standard-library-only version of the core loop (~600 lines, no `pip install`), kept as it was before the Webex Assist redefinition (D-23): polling → rules → @mention → optional AI triage → focus-mode alerts (assistant-space post + desktop notification) → slash commands and summaries in the assistant space. Personal access token instead of OAuth; wording and prompts in `mini/text.toml` instead of Jinja templates; no UI, tool-calling agent, MCP, or email. It's the smallest working slice of this design and a starting point for rebuilding the rest in the order above. Setup and a file-by-file map to the full app: [mini/README.md](../mini/README.md).

## 14. Desktop app prototype (`desktop/`)

An Electron shell around the full app (one file, `desktop/main.js`). It spawns `python -m listener` as a child process (a "sidecar") with `DESKTOP_NOTIFIER=electron`, shows the built UI (`ui/dist`) in a window, and keeps a tray icon. With that notifier, `shared/desktop_notify.show()` publishes a `desktop_alert` event `{title, body, url}` on the SSE bus instead of calling the OS; the Electron process reads `GET /api/events` and shows a native notification (click → opens `url`'s `#/…` route in the window). It also passes a random `APP_TOKEN` and adds it to every request (`session.webRequest.onBeforeSendHeaders`), so the UI only opens in its window (§10). If a server already answers `/health` on the port, the app reuses it. Labels: `desktop/copy.json`. Storage is still `data/focus.db`; `RETENTION_DAYS` (default 7) deletes old messages, and `FETCHED_TTL_HOURS` fetched ones (at startup and hourly, `listener/scheduler.py`). Measured size: about 0.8 KB per message. Not done: packaging, signing, bundled Python, encryption, WebSocket. Setup: [desktop/README.md](../desktop/README.md).

## 15. Where it could go next

A per-user desktop app (local encrypted storage, Webex SDK WebSocket instead of polling, one org-wide integration) is the proposed production direction — not built. See decision D-12 and [discussions/2026-12-16-production-direction.md](discussions/2026-12-16-production-direction.md).
