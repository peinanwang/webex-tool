# Architecture

Everything needed to understand this system — or rebuild it from scratch in another codebase — in one file. For the reasons behind each choice see [decisions.md](decisions.md); for the step-by-step build order see [PLAN.md](PLAN.md).

## 1. What it does

Keeps Webex quiet while the user (**A**) focuses. Every incoming message is triaged:

- **High** — notify A now (only while focus mode is on).
- **Regular** — held quietly for a summary.
- **Self** — A's own messages outside the assistant space; stored for context only.

A controls everything by chatting with an **AI assistant**, in a private Webex space (the "Webex Assistant" space) or in a local **web UI** — the same conversation in both places. Summaries are made on demand, when focus is turned off, and at end of day (mock-emailed to an outbox folder).

## 2. Constraints that shaped the design

| Constraint | Consequence |
|---|---|
| Must work on a **restricted corporate network**: no inbound connections, no tunnels, bots may be blocked, HTTPS proxy with TLS inspection | **Polling** by default (outbound only). No bot: all Webex calls use A's own OAuth **integration** login. Proxy + CA bundle via `.env` |
| An integration acts **as A**, and Webex never notifies you about your own messages | Alerts = a post in the assistant space (the record) **plus a desktop notification** (the real alert) |
| Every post we make as A shows up when we poll | Record each posted id in `app_posts` and skip it, or we'd reply to ourselves forever |
| Webex API can't mute, block, or suppress notifications | A mutes spaces / uses DND in the Webex client; we only decide what to *alert* about |
| Webhook payloads contain only ids | Always `GET /v1/messages/{id}` for the text |
| Non-technical teammates edit wording | **All** user-facing text and LLM prompts live in `templates/` |
| The LLM may be a weaker model behind an OpenAI-compatible gateway | Chat Completions + `tools` only; structured output by forced tool call; slash commands work with no LLM |

## 3. Processes

Two processes share one SQLite database (WAL mode). They never talk to each other directly.

```mermaid
flowchart LR
    W["Webex<br/>colleagues message A"]
    FA["Webex Assistant space<br/>(created by A; only A in it)"]
    subgraph L["listener/ — always-on app (FastAPI)"]
        direction TB
        P["Poller (or webhook)"] --> PM["process_message"]
        PM --> T["Triage<br/>rules → @mention → AI (opt.) → regular"]
        PM --> AG["Agent<br/>LLM + tools"]
        T --> N["Notifier<br/>(only if focus on + high)"]
        SC["Scheduler<br/>23:59 summary"]
        API["/api + SSE + serves ui/"]
    end
    TOOLS["shared/tools.py<br/>one tool registry"]
    TPL["templates/<br/>all wording + prompts"]
    DB[("SQLite<br/>messages · rules · focus_sessions<br/>summaries · chat_messages · kv · app_posts")]
    LLM["LLM<br/>(OpenAI API or any compatible gateway)"]
    DESK["Desktop notification<br/>(macOS; Windows supported)"]
    MAIL["Email outbox<br/>data/outbox/*.eml (mock)"]
    UI["Web UI (ui/)<br/>Assistant · Triage · Rules<br/>Summaries · Templates"]
    MCP["mcp_server/<br/>(Claude Code / Copilot)"]

    W -- "poll every 0.5–2s" --> P
    FA -- "A's chat turns" --> P
    N -- "post as A" --> FA
    N --> DESK
    AG -- "reply as A" --> FA
    AG <--> LLM
    AG --> TOOLS
    API --> TOOLS
    MCP --> TOOLS
    TOOLS <--> DB
    PM --> DB
    SC --> MAIL
    UI <--> API
    N & AG & SC -. render .-> TPL
```

1. **`listener/`** — the always-on FastAPI app. Start with `python -m listener` → http://localhost:8000 (binds to localhost only: no login, private data). It finds new messages, runs the pipeline, the agent, the scheduler, the JSON API, Server-Sent Events, and serves the built UI (`ui/dist`).
2. **`mcp_server/`** — an MCP server over stdio so Claude Code / Copilot can call the same tools (a dev and test bench). Never `print()` there: stdout is the MCP channel.

## 4. Code map

| Piece | Code | Job |
|---|---|---|
| Entry point | `listener/main.py`, `listener/__main__.py` | Start-up: login check, find the assistant space, start poller/webhook, scheduler, API |
| Poller | `listener/poller.py` | `GET /v1/rooms?sortBy=lastactivity`, then `GET /v1/messages?roomId=` for rooms active since their cursor. Per-room cursor in `kv`, dedupe by id, first run starts at "now" (no history backfill). Honors `Retry-After` on HTTP 429 |
| Webhook (home only) | `listener/webhook.py` | Verifies `X-Spark-Signature` (HMAC-SHA1 with the webhook secret); re-registers on start because free ngrok URLs change |
| Pipeline | `listener/pipeline.py` → `process_message()` | The one path every message takes (see §5) |
| Assistant bridge | `listener/assistant.py` | A's message in the assistant space → agent reply (in a background thread) → posted back |
| Triage rules | `shared/rules.py` | Pure functions, unit-tested: which rules match, precedence |
| AI triage | `shared/triage_ai.py` | For messages no rule matched; prompt `templates/prompts/triage.md`; returns `None` on LLM failure so triage never blocks |
| Focus mode | `shared/focus.py` | On/off flag in `kv`, `focus_sessions` rows; turning off triggers a session summary |
| Notifier | `shared/notifier.py`, `shared/desktop_notify.py` | `NOTIFY_CHANNELS`: `assistant_space` (post as A) and `desktop` (`osascript` on macOS — text passed as arguments, never pasted into the script; `win11toast` on Windows) |
| Agent | `shared/agent.py` | Slash commands first (no LLM), else the tool-calling loop. History from `chat_messages` |
| LLM adapter | `shared/llm.py` | The only file importing `openai`. `chat()` (with tools, no parallel tool calls) and `extract()` (structured output via a forced tool call) |
| Tools | `shared/tools.py` | The single registry (see §7) |
| Summaries | `shared/summary.py` | LLM writes JSON (`templates/prompts/summarize.md`), `templates/summary/summary.md` renders it |
| Email | `shared/emailer.py` | `send()` → outbox backend: `.eml` + `.html` in `data/outbox/` |
| Scheduler | `listener/scheduler.py` | APScheduler: end-of-day summary at `EOD_TIME` (only if `EOD_ENABLED=on`, default off); `catch_up()` at start for missed days (max 3); retention job |
| Assistant space | `shared/assistant_space.py` | Find the space by `ASSISTANT_SPACE_TITLE`; post with the header template; record ids in `app_posts` |
| Webex client | `shared/webex_client.py` | httpx wrapper: auth header, auto refresh of OAuth tokens, 429 handling, `post_lock` |
| Templates | `shared/templates.py` | Sandboxed Jinja2; reads `TEMPLATES_DIR` on each render (edits apply without restart) |
| UI API | `listener/api.py` | JSON endpoints under `/api` (status, focus, messages, feedback, rules + preview, focus profile, chat, summaries, templates) |
| Live updates | `shared/events.py`, `listener/events.py` | In-process event bus → `GET /api/events` as Server-Sent Events |
| DB | `shared/db.py` | Schema, migrations (keep `kv`!), all queries; one short-lived connection per call |
| Logging | `shared/log.py` | `log()` to stderr — never `print()` (shared code also runs inside the MCP server) |
| Scripts | `scripts/` | `login.py` (OAuth), `reset_demo.py`, `seed_rules.py`, `setup_assistant_space.py`, `run_eod.py`, `eval_triage.py`, `eval_assistant.py`, `ui_sandbox.py` (real app on fake data), `send_test_messages.py` (end-to-end test with real accounts) |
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
6. everyone else → triage:
     a. enabled rules that match → highest category wins (high > regular; ties → oldest rule)
     b. no rule, A @mentioned (or @all)  → high   (reason "default:mention")
     c. AI_TRIAGE=on (default off, D-18) → AI decides with reason "ai: …" (legacy topic rules judged here)
     d. otherwise                        → regular (reason "default")
   store row (category, reason, decided_by, focus_on)
7. category=high AND focus on         → notify (assistant space post + desktop), set notified_at
8. an enabled auto-reply matches?     → post it as A into the sender's space (shared/auto_reply.py; guards below)
9. publish an SSE event               → UI updates live
```

Rules always beat defaults and AI: a `regular` space rule silences @mentions there unless a `high` mention rule exists.

## 6. Data model (SQLite, `data/focus.db`)

| Table | Holds | Key columns |
|---|---|---|
| `kv` | Settings and state | OAuth tokens + refresh token, A's personId, per-room poll cursors, focus on/off, focus profile, assistant space id, webhook id |
| `messages` | Every message seen (not the assistant space) | `id` (Webex id = dedupe key), `room_id/title/type`, `person_id/email/name`, `text`, `created` (Webex UTC string, compares as text), `mentioned_me`, `category` (`high`/`regular`/`self`), `reason`, `decided_by` (`rule`/`default`/`ai`/`self`), `focus_on`, `notified_at`, `feedback` (`correct`/`should_be_high`/`should_be_regular`) |
| `rules` | A's rules | `category` (`high`/`regular`), `match_type` (`sender`/`space`/`keyword`/`mention`/`topic`), `value` (keyword rules: alternatives separated by `,` `，` `、` `|`), `enabled`, `label` (readable name, e.g. the topic), `source` (`''` user / `profile`) |
| `focus_sessions` | Each focus on→off stretch | `started_at`, `ended_at` (NULL while running), `summary_id` |
| `app_posts` | Ids of every message we posted as A | `webex_message_id` |
| `chat_messages` | The assistant conversation (shared by Webex space and UI) | `role` (`user`/`assistant`/`notice`), `text`, `source` (`webex`/`ui`/`system`), `cards_json` |
| `auto_replies` | Automatic answers sent as A | `match_type` (`direct_or_mention`/`sender`/`space`/`keyword`), `value`, `reply`, `focus_only`, `enabled` |
| `auto_reply_log` | Every auto-reply sent (for the cooldown) | `auto_reply_id`, `room_id`, `person_email`, `message_id` (answered), `sent_at` |
| `summaries` | Saved summaries | `kind` (`on_demand`/`focus_session`/`end_of_day`), period, `scope` (`held` = regular only / `all`), `data_json` (LLM output), `markdown` (rendered), `delivered_to` |

## 7. Tools (one registry)

Defined once in `shared/tools.py` with `@tool`; used by the agent (as OpenAI tool specs), the MCP server, and the UI API. Each returns `{"data": …, "display": <rendered template>}` (plus optional UI `cards`). Descriptions are short with an example, for weaker models.

Focus: `get_focus_status`, `set_focus_mode` · Rules: `list_rules`, `add_rule`, `set_rule_enabled`, `delete_rule` (needs `confirm`), `test_rule` · Watches (high keyword/topic rules): `list_watches`, `watch`, `unwatch` · Lookup: `find_contacts`, `find_spaces`, `search_messages` · Triage: `get_triage_stats`, `mark_message` · Summaries: `summarize`, `list_summaries`, `get_summary`, `email_summary` · Profile: `get_focus_profile`, `set_focus_profile` (saves the text and proposes rules), `apply_focus_profile` (saves the proposal), `explain_focus_profile`.

Slash commands (no LLM): `/focus` `/mode [on|off]`, `/rules`, `/rule on|off|delete N`, `/watch [word]`, `/unwatch word`, `/topic subject`, `/profile [text|explain|apply]`, `/autoreply [text | on|off|delete N]`, `/summary`, `/help`. Full catalog: [ai-tools.md](ai-tools.md).

## 8. AI pieces

- **Agent loop** (`shared/agent.py`): system prompt from `templates/prompts/assistant.md` → `llm.chat()` with tool specs → run each tool call → feed results back → repeat until a text answer (bounded). The final answer passes through `templates/chat/answer.md`.
- **Keywords from plain language** (`shared/profile_rules.py`, prompt `templates/prompts/keywords.md`): a topic becomes one keyword rule with many alternatives and a `label`; the focus profile becomes a proposal `{groups[{label, keywords}], people[{name, email}], spaces[{name, title}]}` kept in `kv` (`profile_pending`) until A confirms; then it replaces all `source='profile'` rules. Names are resolved against people and spaces already seen in `messages`. One AI call at set-up; matching is in `shared/rules.py` with no AI (decision D-18).
- **Auto-replies** (`shared/auto_reply.py`, no AI): after a message from someone else is stored, the oldest enabled auto-reply that matches (`direct_or_mention` = a 1:1 message or an @mention; or sender / space / keyword like rules) is posted **as A** with `user_send` into that space, rendered by `templates/notify/auto_reply.md` ("🤖 **Auto-reply**: …"), and a notice goes to the assistant space. Guards: never for A's own messages or in the assistant space; never answer a message starting with "🤖" (stops two users' apps answering each other); `focus_only` ones need focus on; at most one per person per space every `AUTO_REPLY_COOLDOWN_HOURS` (default 4); the reply never quotes the message; failures are logged and never stop the pipeline. Tools: `list_auto_replies`, `add_auto_reply`, `set_auto_reply_enabled`, `delete_auto_reply`; quick command `/autoreply [text | on|off|delete N]`; Rules page section; API `/api/auto-replies`.
- **Summary files** (`shared/export.py`): the summary Markdown as plain text or `.docx` (python-docx), served by `GET /api/summaries/{id}/download?format=txt|md|docx`.
- **AI triage** (optional, `AI_TRIAGE=on`; `shared/triage_ai.py`): inputs are A's **focus profile** (plain-language "what matters to me"), A's past **corrections** as examples, and **topic rules**. Output via `llm.extract()`: `{category, reason}`. `TRIAGE_MODEL` can be a smaller model.
- **Summaries**: `llm.extract()` returns structured JSON; the template owns the layout.
- **Evaluation**: `scripts/eval_triage.py` (accuracy vs. A's feedback), `scripts/eval_assistant.py` (which tools the model picks for ~30 phrases), `scripts/send_test_messages.py` (sends the messy cases in `scripts/test_messages.yaml` as B and C with their personal access tokens, then reads A's DB by message id and reports captured / category / expected; Webex message ids are the same for every member of a space).

## 9. Templates

`templates/notify/` (alerts), `templates/chat/` (every chat reply, incl. `space_post.md` — the "🤖 **Webex Assistant**" header that tells server posts apart from A's own), `templates/summary/` (summary + email), `templates/prompts/` (every LLM prompt). Each file starts with a comment listing its placeholders; `templates/samples.yaml` has sample data for each; `pytest` renders all of them; the UI's Templates tab edits them with preview and validation.

## 10. Web UI

React + Vite + TS + Tailwind in `ui/`, built to `ui/dist` and served by the listener. Tabs: **Assistant** (the mirrored chat), **Triage** (today's messages, reasons, corrections), **Rules** (add with "affects N of today's messages" preview, toggle, delete; focus profile), **Summaries** (read, regenerate, email), **Templates** (editor). Live updates over SSE (`/api/events`). Design notes: [ui.md](ui.md).

## 11. Configuration (`.env`, see `.env.example`)

| Area | Keys |
|---|---|
| Webex login | `WEBEX_CLIENT_ID`, `WEBEX_CLIENT_SECRET`, `WEBEX_REDIRECT_URI`, `WEBEX_SCOPES` |
| Getting messages | `LISTENER_MODE` (`polling`/`webhook`), `POLL_INTERVAL`, `PUBLIC_URL`, `WEBHOOK_SECRET` |
| Alerts | `NOTIFY_CHANNELS`, `ASSISTANT_SPACE_TITLE`, `ASSISTANT_NAME`, `DESKTOP_NOTIFIER`, `UI_URL` |
| AI | `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL`, `AI_TRIAGE`, `TRIAGE_MODEL` |
| Summaries | `EOD_ENABLED`, `EOD_TIME`, `EOD_SCOPE`, `EMAIL_TO` |
| Auto-replies | `AUTO_REPLY_COOLDOWN_HOURS` |
| Storage | `DB_PATH`, `TEMPLATES_DIR`, `RETENTION_DAYS` (delete messages older than N days; 0 = keep) |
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

**Rebuild order** (each step testable on its own; see [PLAN.md](PLAN.md) phases): DB + config → OAuth login + Webex client → polling + pipeline + rules → templates + notifier + assistant space → tool registry (+ MCP) → agent + slash commands → summaries + scheduler + outbox → UI (triage, rules) → UI (chat, summaries, SSE) → AI triage → template editor.

## 13. Minimal version (`mini/`)

A standard-library-only version of the core loop (~600 lines, no `pip install`): polling → rules → @mention → optional AI triage → focus-mode alerts (assistant-space post + desktop notification) → slash commands and summaries in the assistant space. Personal access token instead of OAuth; wording and prompts in `mini/text.toml` instead of Jinja templates; no UI, tool-calling agent, MCP, or email. It's the smallest working slice of this design and a starting point for rebuilding the rest in the order above. Setup and a file-by-file map to the full app: [mini/README.md](../mini/README.md).

## 14. Desktop app prototype (`desktop/`)

An Electron shell around the full app (one file, `desktop/main.js`). It spawns `python -m listener` as a child process (a "sidecar") with `DESKTOP_NOTIFIER=electron`, shows the built UI (`ui/dist`) in a window, and keeps a tray icon. With that notifier, `shared/desktop_notify.show()` publishes a `desktop_alert` event `{title, body, url}` on the SSE bus instead of calling the OS; the Electron process reads `GET /api/events` and shows a native notification (click → opens `url`'s `#/…` route in the window). The tray toggles focus with `POST /api/focus` and follows `focus_changed` events. If a server already answers `/health` on the port, the app reuses it. Labels: `desktop/copy.json`. Storage is still `data/focus.db`; `RETENTION_DAYS` deletes old messages (at startup and daily at 03:17, `listener/scheduler.py`). Measured size: about 0.8 KB per message. Not done: packaging, signing, bundled Python, encryption, WebSocket. Setup: [desktop/README.md](../desktop/README.md).

## 15. Where it could go next

A per-user desktop app (local encrypted storage, Webex SDK WebSocket instead of polling, one org-wide integration) is the proposed production direction — not built. See decision D-12 and [discussions/2026-12-16-production-direction.md](discussions/2026-12-16-production-direction.md).
