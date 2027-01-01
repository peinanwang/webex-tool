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
- **Q7** May chat message content be sent to the approved LLM gateway, and under what conditions (data classes allowed, spaces excluded, redaction, logging, who reviews)? Applies to AI triage, summaries, and AI search alike. *(2026-12-30)*
- **Q8** Are automated replies sent as a person (auto-replies, D-19) allowed by the organization's messaging policy? *(2026-12-30)*
- **Q10** Can the assistant open a web app registered as a Webex Embedded App (open it in our window, post a card with a button, add a space tab through an API, or make the Webex client open it)? Parked. *(2026-12-31)*

## Log

### D-1 · 2026-10-21 · Superseded by D-27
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

### D-15 · 2026-12-16 · Superseded by D-27
**Add a minimal version in `mini/`: standard library only, personal access token, slash commands, optional AI.**
*Why:* a version that runs anywhere Python 3.11 runs (no package installs, works behind a proxy with a CA bundle), small enough to read in one sitting and to rebuild from. The full app stays the reference design.
*Trade-offs:* the token expires after ~12 h; no UI, no natural-language rule changes; wording in `mini/text.toml` (TOML, not Jinja) to avoid a dependency.

### D-16 · 2026-12-30 · Active
**First step toward D-12: an Electron desktop app (`desktop/`) that wraps the existing Python app as a sidecar.** Messages stay in local SQLite; only AI calls go to the remote LLM. Alerts become native notifications from the app (`DESKTOP_NOTIFIER=electron` → `desktop_alert` SSE event). New `RETENTION_DAYS` setting bounds storage.
*Why:* proves the "everything local, LLM remote" shape quickly with no rewrite: the UI, triage, and tools are reused as-is. Storage is not a problem: about 0.8 KB per message, roughly 100 MB a year for a busy user, less with retention.
*Alternatives:* rewrite the backend in Node inside Electron (one runtime, easier packaging, but a full rewrite); Tauri (smaller, but Rust and a less familiar stack).
*Still open:* bundling Python (PyInstaller) or moving to Node; encrypted DB; WebSocket instead of polling; packaging and signing. Details: [discussions/2026-12-30-desktop-prototype.md](discussions/2026-12-30-desktop-prototype.md).

### D-17 · 2026-12-30 · Active
**No local models (Ollama). The LLM is always a remote OpenAI-compatible endpoint:** the OpenAI API directly for development, an OpenAI-compatible gateway elsewhere, set with `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `LLM_MODEL`.
*Why:* small local models handled tool calling poorly in a trial, and local models may not be allowed where the app runs. The Ollama code was reverted (commit ecef99a).

### D-18 · 2026-12-30 · Active
**Keyword-first: no AI reads incoming messages by default. The AI runs only when the user talks to the assistant.** `AI_TRIAGE` and `EOD_ENABLED` default to off.
- Rules (sender, space, keyword, @mention) decide every message. A keyword rule may list alternatives; Latin terms match whole words.
- The AI helps *set up* rules: a topic becomes keywords once; the focus profile becomes a proposal of keyword groups, people, and spaces that the user confirms.
- Summaries are made when the user asks (any period) and when focus mode ends, not on a daily schedule; each can be downloaded as `.txt` or Word.
- Search (next): the AI decides what to search, local full-text search finds it (see the 2026-12-30 discussion).
*Why:* per-message AI is the main cost at enterprise scale and sends every message to the LLM; keywords are free, instant, private, and predictable. A daily summary per user is a fixed cost nobody asked for.
*Trade-off:* keywords miss messages phrased in ways nobody listed. Mitigations: the AI proposes many variants (both languages), the user can add words, and `AI_TRIAGE=on` brings back per-message AI where cost allows.

### D-19 · 2026-12-30 · Active
**Auto-replies, sent as the user through the integration, with strict guards.** Default trigger: a 1:1 message or an @mention while focus is on. Optional sender / space / keyword triggers, and "always" (not only during focus).
*Guards:* every reply starts with "🤖" and the app never answers a message that starts with it (two users of the app would otherwise answer each other forever); one reply per person per space every `AUTO_REPLY_COOLDOWN_HOURS` (4); never in the assistant space or to the user's own messages; never quotes the incoming message; no AI.
*Why:* Webex has no auto-reply of its own (its status message is only displayed), and a short "I'm focusing until 3pm" answer reduces follow-up pings. The marker makes clear it wasn't typed by the person.
*Open:* whether automated messages sent as a person are allowed by an organization's policy (Q8).

### D-20 · 2026-12-31 · Active
**Webex Assist is a desktop app only. All data stays on the user's own computer.** No web version, no remote database (not even an internal one). The desktop window keeps a small set of views, drawn with the same React code: **Chat** (with a sidebar of past conversations), **Summaries** (read past ones, download), **Rules** (view and edit by hand, including auto-replies), and **Docs** (how to use the app, rendered from Markdown). The Triage and Templates pages are removed; wording still lives in `templates/` files, edited by developers. The local server only answers the desktop window (browser access is closed).
*Why:* chat history is sensitive; a user such as an executive should keep it on their own laptop only. One way in (the desktop app) is also simpler to explain, approve, and support.
*Note:* Electron draws its window with web technology, so the UI code stays in `ui/`; only the "open it in a browser" path goes away.
*Supersedes:* the "Web UI" parts of the v2 plan (Phases 8, 9 and 11 views that are removed).

### D-21 · 2026-12-31 · Active
**Rule actions are notify / mute / auto-reply, and the most specific rule wins: person > space > keyword > the default @mention alert; at the same level, mute wins.** Messages that match no rule are stored only (an @mention notifies by default). Profile live triage stays behind a switch (off by default) and only judges messages no rule matched (option A): it never overrides a rule, never sees muted messages, and never changes rules by itself. Full description and scenarios: [rule-precedence.md](rule-precedence.md).
*Why:* "mute always wins" hides a manager posting in a muted space; "notify always wins" makes mute useless. "More specific wins" gives the expected result in every scenario we listed and fits in one sentence.
*Supersedes:* the v2 precedence "high > regular" (CLAUDE.md "Triage semantics", D-18 ordering). High / Regular become notify / stored.

### D-22 · 2026-12-31 · Active
**No focus mode and no "away" switch. Auto-replies can have an end time instead.** Example: "visiting a client until 6 pm: answer every 1:1 message and @mention with …" creates an auto-reply that stops by itself at 18:00. It can target one person, a space, a keyword, or all 1:1 messages and @mentions. Coming back is up to the user ("what happened in the last 3 hours?"); nothing is summarized automatically.
*Why:* the user's real case is being away from Webex (client visit, offline event), not a focus switch. Webex has no message auto-reply (its Out of Office status comes from Outlook / Google automatic replies and is only displayed), and its status cannot be set through the API (People API status is read-only), so the app cannot change the Webex status.
*Supersedes:* focus mode (Phase 3), the focus-off summary (Phase 7), and the "focus only" auto-reply condition in D-19.

### D-23 · 2026-12-31 · Active
**Webex Assist defaults (answers to Q9).**
- **Search:** the AI turns the question into words (both languages); SQLite full-text search (FTS5) finds and ranks matches locally and lists them with links; message text goes to the AI only when the user asks for a written answer.
- **History fetch:** messages fetched on demand from Webex are kept 1 day (`FETCHED_TTL_HOURS=24`); live messages 7 days (`RETENTION_DAYS=7`).
- **Limits:** 20 AI calls per hour, 100 per day; at most 200 messages sent per request; 7 days back by default; a chat topic ends after 5 follow-ups or 30 minutes (a "New chat" starts one too).
- **Privacy:** excluded spaces never go to the AI; emails, phone numbers and long numbers are redacted before sending; every AI answer says how many messages from which spaces were sent; AI usage is shown in the window.
- **The "Webex Assistant" space** is an optional second chat window, **off by default** (`ASSISTANT_SPACE=on` turns it on). It works from Webex on a phone while the laptop app runs. When on, the app posts "online" / "offline" notes, answers `/ping`, and answers questions sent while it was offline, marked as late. Exception to D-20: what the app posts there (answers, summaries, alert notes) is stored by Webex like any Webex message.
- **Window:** Chat (sidebar of chat topics, "New chat"), Summaries, Rules, Docs (user guide and use cases).
- **Removed:** the 23:59 end-of-day summary. **Kept as is:** the MCP server (developer tool) and `mini/`.
- **Name:** "Webex Assist" in the product; the repository keeps its name.
*Supersedes:* Q9 (removed from open questions).


### D-24 · 2026-12-31 · Superseded by D-26
**Search uses SQL `LIKE` plus word scoring, not SQLite FTS5 (refines D-23's search line).**
The AI turns the question into words (both languages); `shared/search.py` finds messages containing any of them and ranks them by how many they contain, then by date. Latin-script words match as whole words (optional plural), Chinese as substrings: the same matcher as keyword rules.
*Why:* FTS5's default tokenizer doesn't split Chinese, and the trigram tokenizer misses 2-character words like 报税. At one user's volume (7 days, a few thousand messages) a scan takes milliseconds. *Next step if data grows:* FTS5 (trigram) for 3+ character terms, `LIKE` for shorter ones.

### D-25 · 2026-12-31 · Active
**The UI only opens in the desktop app; summaries fetch older history like searches do.**
- The Electron app starts the server with a random `APP_TOKEN` and adds it as `X-App-Token` to every request of its window; the server answers anything else with 403 and a short page. No token (terminal, sandbox, tests) = no lock.
- `summarize` fetches the missing part from Webex too when its period starts before the app started (same limits as search).
*Why:* D-20 says the data is only visible in the app; a browser tab on `localhost` would bypass that. A per-start secret needs no login screen. Summaries of "two weeks ago" should work the same as searches.

### D-26 · 2026-12-31 · Active
**The product is English-first (French may come later); search uses SQLite's full-text index (FTS5). Supersedes D-24.**
- Messages, prompts and examples assume English. French may be added later; nothing else is planned.
- `messages_fts` is an FTS5 index over `messages.text` (external content, kept in step by triggers, rebuilt at every start). Tokenizer `porter unicode61 remove_diacritics 2`: English word forms match each other (release / released / releasing), accents are ignored (impôts = impots). Each AI-picked term is a quoted phrase; results are ranked by BM25 (more terms and rarer terms first), then newest.
- Keyword rules keep their own matcher (`shared/rules.py`: whole words, optional plural) for now; making rules match word forms like search does is a later step.
- Ranking: first by how many of the terms a message contains, then BM25, then newest (BM25 alone ranked a single rare word above a message with two of the terms).
- Fallback: if a SQLite build has no FTS5, search scans with `LIKE` as in D-24.
*Why:* D-24 avoided FTS5 only because its tokenizers miss Chinese words. With English (and French) that problem is gone, and a ready-made index gives word forms, phrase matching and better ranking for free. Porter is an English stemmer: French words get accent folding and whole-word matching, but not French word forms (that would need a French tokenizer if French becomes important).

### D-27 · 2026-12-31 · Active
**Remove the MCP server (`mcp_server/`) and the minimal version (`mini/`). Supersedes D-1 and D-15; D-8 now means "one tool registry shared by the agent and the UI API".**
*Why:* neither is part of the product. The MCP server was a test bench for the tools before the in-app assistant existed; the assistant, the sandbox and the tests now cover that. `mini/` still had focus mode (removed in D-22) and would need a second copy of every change. Fewer parts make the repository easier to take to another machine and to understand. Both are in the git history if ever needed.

### D-28 · 2027-01-01 · Proposed (built on branch `claude/fix-privacy-and-missed-messages`, waiting for review)
**Tool results that contain message text are shown by the app and never returned to the model.**
- `search_messages`, `pending_replies`, `mark_message` and `answer_from_messages` return a `for_ai` part: a one-line note (how many messages, the words searched) and up to 5 opaque message ids. The model gets only that; the app shows `display` itself.
- `chat_messages.ai_text` stores the same note, so later questions in the chat don't send the listed messages either. This also covers `/search` and `/pending`.
- Corrected messages used as AI examples now follow the excluded-spaces and redaction rules.
*Why:* the tool loop sent every result back to the model. A plain-language search therefore sent the found messages, unredacted and including excluded spaces, while the reply said "nothing was sent to the AI". This broke D-23.
*Trade-off:* the model can't comment on a list it didn't read. A question that needs the text goes through `answer_from_messages`, which filters, redacts, and says what was sent.
*Alternatives:* redact the results and still send them (simpler, but search would no longer be 🟡).

### D-29 · 2027-01-01 · Proposed (same branch)
**Polling reads everything since the cursor, retries failures, and never auto-replies to old messages.**
- It pages back until it reaches the space's cursor (limit: about 5,000 messages per space, with a warning in the log), and asks for all rooms when more than 50 were active.
- The cursor moves one message at a time. A failed message is retried on the next pass and skipped after 5 attempts.
- Auto-replies only answer messages less than 10 minutes old (`MAX_AGE_MINUTES`).
*Why:* only the newest 50 messages per space were read after a break, and the cursor then jumped past the rest. Reading all of them would also have sent late auto-replies to everyone who wrote while the laptop was off.
