# Webex Assist

Personal POC (it started as "Webex Focus"): a personal assistant for Webex that runs on the user's computer (D-20). It keeps a local copy of new messages; the user asks about them in a **desktop window** (Chat · Summaries · Rules · Docs), or optionally in a private Webex "Webex Assistant" space: summaries (any period, person, space), search, written answers, "what do I still owe". **Rules** decide **Notify** / **Mute** (most specific wins) and **auto-replies** (with an end time). There is **no focus mode** (D-22). Use cases for demos and reports: `docs/USE_CASES.md`.

Full phased plan: @docs/PLAN.md. AI tool catalog: `docs/ai-tools.md`. Use cases: `docs/USE_CASES.md`. User guide (Docs tab): `docs/USER_GUIDE.md`. Original requirements: `docs/new_requirements.md`.

## Docs are the memory between sessions

I work on this repo from many places (Claude Code on phone, desktop, web, VS Code). **Start every session with `docs/README.md`**: it says what to read first (`docs/decisions.md`, the newest `docs/discussions/` file) and what must be written down before the session ends (discussions, decisions, architecture changes, concept notes in `docs/learn/`). This repo is **public**: follow the "Rules for public content" there.

@docs/README.md

**Status:** Webex Assist (D-20…D-25) is built on top of v2 (Phases 3–11 of PLAN.md). The desktop app (`desktop/`, `npm start`) starts the server; for development `python -m listener` (http://localhost:8000, unlocked). Try it without Webex: `python -m scripts.ui_sandbox` (+ `scenarios`). User-level checks: `docs/VERIFY.md`. Tests: `pytest` (no Webex/OpenAI needed; tests use a temp DB, never `data/focus.db`).

## Project context

- Built and tested on personal free Webex accounts. It must also run on a **restricted corporate network** (no bot, no ngrok, proxy + TLS inspection).
- This repo is the single home for everything: Python app, MCP server, templates, web UI (`ui/`), and docs.
- A non-technical teammate will edit the product's wording, so **all user-facing text lives in `templates/`**.
- Keep environment-specific parts (LLM endpoint, email delivery, network, notifier) behind the swap points in `docs/architecture.md` ("Adapting to another environment"). `docs/architecture.md` must stay complete enough to rebuild the system from it alone.
- LLM: OpenAI API, direct, with an API key. It must also work through any OpenAI-compatible gateway, possibly with an older (GPT-4 class) model, so code must work on weaker models (see Conventions).
- Demo machine: **macOS**. Windows desktop notifications should also work.
- Email is **mocked**: "Email me" on a summary writes `.eml` + `.html` to `data/outbox/`. Real delivery is added later behind `shared/emailer.send()`.
- **Privacy (D-23):** messages go to the LLM only for summaries and written answers (and live triage if turned on), never from excluded spaces, redacted, at most `AI_MAX_MESSAGES`, and the answer says what was sent. Mark features 🟢 local / 🟡 AI sees only the user's words / 🔴 messages go to the AI.

## How to work with me

I'm new to FastAPI, MCP, webhooks, LLM tool calling, React, and SSE (comfortable with Python and general software engineering). So:

- Before writing code that introduces one of these concepts, explain it in a few sentences: what it is, why we need it here, and how the pieces connect.
- Work in small steps; after each step, tell me how to run and verify it myself.
- Add short comments where FastAPI/MCP/webhook/LLM behavior isn't obvious (e.g., why we re-fetch messages, why we skip our own posts).
- Prefer simple, readable code over clever abstractions — this is a POC I need to understand and demo. No agent frameworks; the tool-calling loop is our own short code.
- When I hit a concept question mid-build, answer it before continuing.

## Architecture (two processes, one SQLite DB)

- `listener/` — the always-on app (FastAPI). Finds new messages (`LISTENER_MODE`: `polling` default, `webhook` for home), and every message goes through one `process_message()`:
  - skip ids in `app_posts` (messages we posted ourselves)
  - A's message in the Webex Assistant space → the agent (`listener/assistant.py`)
  - A's message elsewhere → store as `self`
  - everything else → triage → store → notify if `high` → auto-reply as A if an active one matches (`shared/auto_reply.py`: marker "🤖", cooldown, `until` end time; never to own messages or 🤖 messages)
  - Older messages fetched on demand (`shared/history.py`) go through `store_fetched()`: rules set the category, never notify or auto-reply, deleted after `FETCHED_TTL_HOURS`.
  - Also hosts `api.py` (JSON for the UI), `events.py` (SSE), `scheduler.py` (retention, hourly), the `desktop_only` token lock, and serves `ui/dist`.
- `mcp_server/` — MCP over stdio for Claude Code / Copilot. A thin adapter that registers every tool from `shared/tools.py`. Never `print()` there — stdout is the MCP channel.
- `shared/` — `db.py`, `webex_client.py`, `rules.py` (pure), `notifier.py`, `templates.py`, `tools.py` (the one tool registry), `llm.py` (the only file that imports `openai`; usage caps), `agent.py`, `summary.py`, `search.py` (local word search), `history.py` (on-demand history fetch), `privacy.py` (excluded spaces, redaction), `topics.py` (chat topics), `auto_reply.py`, `profile_rules.py`, `emailer.py` (outbox mock), `export.py`, `desktop_notify.py`, `triage_ai.py`, `assistant_space.py`, `events.py` (SSE bus), `log.py` (stderr logging).
- `templates/` — Jinja2 files for every response (`notify/`, `chat/`, `summary/`) and every LLM prompt (`prompts/`), plus `samples.yaml` and a README for non-technical editors.
- `ui/` — React + Vite + TypeScript + Tailwind, shown in the desktop window. Tabs: Chat (past chats sidebar), Summaries, Rules, Docs (renders `docs/USER_GUIDE.md`, `docs/USE_CASES.md`, `docs/rule-precedence.md`).
- `scripts/` — `login.py`, `seed_rules.py`, `reset_demo.py`, `setup_assistant_space.py`, `eval_triage.py`, `eval_assistant.py`, `ui_sandbox.py` (fake use-case world incl. fake Webex history; `scenarios`), `send_test_messages.py` (sends `test_messages.yaml` as B and C, then checks how each was triaged).
- `mini/` — a separate, standard-library-only minimal version (kept as is, still has focus mode) (polling + rules + focus alerts + slash commands; wording in `mini/text.toml`). Keep it small and dependency-free; see `mini/README.md`.
- `desktop/` — Electron app: starts `python -m listener` as a child process with a random `APP_TOKEN` (the UI then only opens in its window, D-25), tray icon, native alerts via the `desktop_alert` SSE event (`DESKTOP_NOTIFIER=electron`). Labels in `desktop/copy.json`; see `desktop/README.md`.
- `data/focus.db` (SQLite, WAL mode). `docs/` — plan, phases, design notes. `docs/archive/v1/` — superseded v1 phases.

## Stack

Python 3.11+, FastAPI, uvicorn, httpx, official `mcp` SDK **v2** (`from mcp.server.mcpserver import MCPServer` — v1's `FastMCP` was renamed; same `@mcp.tool()` / `@mcp.prompt()` decorators), SQLite, Jinja2 (sandboxed), `openai` SDK (Chat Completions + `tools`; `OPENAI_BASE_URL` configurable), APScheduler, Electron (desktop window), desktop notifications (`osascript` on macOS, the chosen mode; `win11toast` on Windows; terminal-notifier optional, blocked by recent macOS), stdlib `email` for the outbox. Frontend: React + Vite + TS + Tailwind, SSE for live updates. ngrok only for webhook mode at home.

## Webex facts (don't re-discover these)

- No API can block delivery, suppress a push notification, or mute a space. The user mutes spaces or uses DND in the Webex client.
- **No bot.** A bot can be blocked by network/org policy, so the project has no bot code: everything goes through A's integration login, and ngrok/webhooks can't reach the laptop → polling.
- **Integration posts are sent as A, and Webex never notifies you about your own messages.** Alerts are therefore **desktop notifications** (plus a post in the Webex Assistant space if it's on).
- **No message auto-reply and no way to set your status through the API** (People API status is read-only). Our auto-replies are ordinary messages posted as A (D-22).
- **No public full-text search API.** Older messages are paged with `GET /v1/messages?roomId=&before=&max=` per space (`shared/history.py`).
- Every message we post as A is recorded in `app_posts`. The pipeline skips those ids, otherwise polling would treat our replies as A's chat input (loop).
- The Webex Assistant space is optional (`ASSISTANT_SPACE=on`, default off, D-23), **created by A by hand** (only A in it); the server finds it by title (`ASSISTANT_SPACE_TITLE`) and never creates spaces. What we post there is stored by Webex. Everything posted there is sent as A, so every server post is wrapped by `templates/chat/space_post.md` (a "🤖 **Webex Assistant**" header) to tell it apart from A's own messages. A's own messages carry no header.
- Webhook payloads contain IDs only → always `GET /v1/messages/{id}` with the user's token for text.
- Webhook registered with A's OAuth token fires for all spaces A is in (webhook mode, home only).
- Auto-replies are posted as A with the same integration (`spark:messages_write`, already needed for the assistant space). Webex has no auto-reply API of its own; its status message is only displayed.
- Messages sent by A outside the assistant space: store with `category='self'`, `reason='self'` — never triage or notify them; they exist so summaries show both sides.
- No history backfill at start: the DB only has messages since the listener first started (`kv poll_started_at`). Questions about earlier periods fetch the missing part on demand (D-23). Polling catches up on restart because cursors persist; webhook mode loses messages while down.
- Personal access tokens expire in ~12h; use integration OAuth + refresh token (stored in `kv`; migrations must keep `kv`).
- Free ngrok URL changes on restart → listener deletes and re-registers its webhook on startup.
- Polling: `GET /v1/rooms?sortBy=lastactivity`, then `GET /v1/messages?roomId=` for rooms active since their cursor (per-room cursor in `kv`, dedupe by id, first run starts at "now"). 500 ms worked in a field test; default `POLL_INTERVAL=2`; the client honors `Retry-After` on 429.
- Corporate network: outbound calls may need `HTTPS_PROXY`; TLS inspection causes `CERTIFICATE_VERIFY_FAILED` → point `SSL_CERT_FILE` at the corporate CA bundle. This applies to the LLM API too.
- Webhook signature: verify `X-Spark-Signature` (HMAC-SHA1 of body with webhook secret).

## Triage semantics (D-21; read `docs/rule-precedence.md` before changing triage)

Rule actions: **Notify** (`category='high'`) or **Mute** (`category='regular'`). Match types: sender, space, keyword, mention-of-A (and legacy `topic`, judged by AI triage).
Order: matching rules → **the most specific level wins: sender > space > keyword > mention**; at that level **mute beats notify**; then the oldest rule. No rule matched → @mention of A → `high` → profile live triage (only if `AI_TRIAGE=on`; **default off**; it only fills gaps) → `regular` (stored quietly).
So "watch outage" + "mute Monitor Bot" = everyone's outage notifies except the bot's; a muted space also silences @mentions there unless a person rule says otherwise.
**Keyword-first (D-18):** no AI reads incoming messages by default. The AI turns a topic (`/topic`) or the profile into keyword rules once (`shared/profile_rules.py`; `apply_focus_profile` confirms). A keyword rule's value may list alternatives (`outage, incident | prod down`); terms match whole words (optional plural). Search uses SQLite FTS5 instead (D-26: word forms match, ranked by BM25).
There are **no rules by default** (`scripts/reset_demo.py` clears them). Rule logic lives in `shared/rules.py` (pure, unit-tested; `tests/test_rule_precedence.py` has the scenarios).

Message `category`: `high` (notified), `regular` (stored), `self`. Each row also stores `reason` (e.g. `rule#2 sender=…`, `default:mention`, `ai: reports an outage`), `decided_by` (`rule`/`default`/`ai`/`self`), `source` (`live`/`fetched`), `notified_at`, and `feedback`.

## Summaries, search, guardrails

- Summaries: any period (default the last `DEFAULT_DAYS_BACK`=7 days; `hours=3` for "the last 3 hours"), optional `sender` / `space`. Scopes: `all` (default) or `held` (only messages that didn't notify). Kind `on_demand` only (focus-session and 23:59 summaries were removed). Download as `.txt` / `.docx`.
- Language: English first, maybe French later (D-26).
- Search: the AI picks words → SQLite FTS5 index `messages_fts` locally (`shared/search.py`, 🟡). `answer_from_messages` sends only the matches to the AI (🔴). Searches and summaries fetch older history first if needed.
- Guardrails (D-23): off-topic → fixed reply; `AI_MAX_PER_HOUR`=20 / `AI_MAX_PER_DAY`=100 (one question = one request; quick commands never count); a chat topic keeps 5 follow-ups / 30 minutes; `AI_MAX_MESSAGES`=200.
- Retention: live messages `RETENTION_DAYS`=7, fetched ones `FETCHED_TTL_HOURS`=24.

## Test accounts

A = filtered user (owns the integration), B = "important" sender, C = noisy sender.
Spaces: A↔B, A↔C, group A+B+C, and A's private "Webex Assistant" space.

## Conventions

- Secrets only in `.env` (gitignored); `.env.example` committed.
- **No user-facing text in Python or React code.** Notifications, chat replies, summaries, emails, and LLM prompts come from `templates/` (UI labels from `ui/src/copy.ts`). Every template has a header comment listing its placeholders and an entry in `templates/samples.yaml`; `pytest` renders all of them.
- Every tool lives in `shared/tools.py` and returns `{"data": ..., "display": <rendered template>}`. The agent, the MCP server, and the UI API all call these same functions — never duplicate tool logic.
- Deterministic paths first: slash commands and rules must work with no LLM available.
- **Label use cases.** Every user-facing feature belongs to a use case in `docs/USE_CASES.md` (with its 🟢/🟡/🔴 mark, sandbox steps, and covering test); tests say in their docstring which use case they demonstrate.
- Weak-model friendly: use Chat Completions + `tools` (no newer OpenAI-only APIs), get structured output via a forced tool call (`llm.extract`), keep tool descriptions short with an example, and no parallel tool calls.
- Shared code logs with `shared.log.log()` (stderr), never `print()`: it also runs inside the MCP server.
- Desktop notification text is passed to `osascript` as arguments, never pasted into the script (message text is untrusted).
- The UI binds to localhost only and, in the desktop app, only opens in its window (`APP_TOKEN` lock, D-25).
- Work phase by phase; finish each phase's checkpoint before starting the next. Add a dated line to the PLAN.md status log when a phase finishes or a decision changes.
