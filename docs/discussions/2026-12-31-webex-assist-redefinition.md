# 2026-12-31 · Redefining the product as "Webex Assist"

**Conclusion so far:** the product becomes **Webex Assist**: a desktop assistant for Webex that the user controls by chatting. It replaces Webex's own notifications (the user can turn those off) with rule-based alerts, auto-replies, summaries, and search. Work is **local first**: the AI mostly understands what the user asks and picks an action; message content goes to the AI only for summaries, written answers, and optional live triage. Desktop only, data on the laptop only (decision D-20). **Nothing is built yet**: the feature list below waits for the user's go-ahead and the answers in Q9.

## What changes

- **No focus mode.** "Coming back from focus" just means the user asks "what happened in the last 3 hours?". Removed: the focus switch, `/mode`, the automatic focus-off summary, `focus_sessions`, the 23:59 daily summary.
- **High / Regular becomes rule actions.** A rule matches (sender, space, keyword, @mention; no AI at match time) and does one action: **notify**, **ignore**, or **auto-reply**. Auto-replies merge into rules.
- **A light "away" switch** replaces focus mode for auto-replies only (it doesn't affect notifications).
- **Profile** stays one block of text per user, set and read through chat. By default it is **not** used on incoming messages. It can suggest keyword rules (once, the user confirms). AI live triage that uses it is a separate switch, off by default.

## Features

Legend: 🟢 local only · 🟡 AI sees only what the user typed to the assistant (or their own profile), never Webex messages · 🔴 Webex message content is sent to the AI.

| # | Feature | Where it runs | State |
|---|---|---|---|
| 1 | Chat control (slash commands work without AI) | 🟡 (commands 🟢) | exists, to adapt |
| 2 | Summary by period / person / space; default and cap: last 7 days | 🔴 (no-AI fallback 🟢) | exists, to adapt |
| 3 | Search: AI picks words 🟡 → local search 🟢 → list results; a written answer only on request 🔴 | 🟡 / 🟢 / 🔴 | new |
| 4 | Fetch older history on demand from Webex for the needed spaces and period; fetched messages expire after about a day | 🟢 | new |
| 5 | Rule matching on every message | 🟢 | exists |
| 6 | Rule actions: notify / ignore / auto-reply | 🟢 | to change |
| 7 | Create rules by chatting (names resolved locally) | 🟡 | exists, to adapt |
| 8 | Auto-replies (fixed text, 🤖 marker, cooldown) | 🟢 | exists (D-19) |
| 9 | "Away" switch for auto-replies | 🟢 | new |
| 10 | Profile: set and view by chat | 🟡 | exists |
| 11 | Profile → suggested keyword rules | 🟡 | exists |
| 12 | Profile live triage (off by default) | 🔴 | exists as `AI_TRIAGE` |
| 13 | Desktop window, tray, notifications | 🟢 | exists |
| 14 | Pending replies: @mentions and 1:1 questions not yet answered | 🟢 | proposed |
| 15 | Download summaries (txt / Word) | 🟢 | exists |
| 16 | Privacy settings: excluded spaces, redaction, sources sent to AI, usage | 🟢 | proposed |
| later | Send a message as the user from chat (with confirmation) 🟡 · AI draft replies (never sent automatically) 🔴 · reminders and follow-ups · batched alerts, quiet hours · open web apps (Q10) | | later |

## Fetching history (features 2–4)

Possible with the REST API: `GET /v1/messages?roomId=&before=&max=` pages back through a space; `/v1/messages/direct?personEmail=` for 1:1; `mentionedPeople=me`. As far as we know there is no public full-text search API, so search must run on a local copy. Plan for a question such as "progress on the tax app last month": the AI turns it into a period, words, and likely spaces (space titles matched locally); the app checks which periods it already has per space and fetches only the gaps; local search narrows to the matching messages; only those go to the AI, and the answer links to them. Fetching many spaces over a long period takes many requests (rate limits), so it is capped.

## Guardrails

1. **Scope:** the assistant only handles Webex tasks; anything else gets a fixed template reply. Answers about messages must come from messages found locally, with links; "not found" instead of guessing.
2. **Usage caps:** AI calls per hour and per day; at most N messages (about 20k tokens) per request, otherwise ask the user to narrow it; 7 days back by default; usage shown in the window. Slash commands have no cap.
3. **Follow-ups:** questions about the same set of messages for about 5 turns or 30 minutes; then a new topic starts. Chat memory keeps only the last few turns of text. A new subject triggers a new local search.
4. **Privacy:** excluded spaces never go to the AI; emails, phone numbers and long numbers are redacted; each answer lists what was sent; a local log of what was sent.
5. **Prompt injection:** the AI that can call tools sees only the user's words, never message text; the AI that reads message text (summaries, answers) has no tools. Anything with side effects (send as the user, new auto-reply, delete a rule) needs confirmation; auto-replies send only text the user wrote.
6. **History fetch caps:** at most N spaces and M pages per request, a timeout, and an honest "only fetched back to <date>".

## Use cases brainstormed

Smarter alerts (VIPs, keywords, mute, batching, quiet hours) · catching up ("what happened in the last 3 hours / this week in a space / from a person") · not missing replies (pending list, "remind me to answer Bob") · answering for the user (auto-replies, quick replies, drafts) · controlling Webex by chat (send a message, share a summary) · status and calendar (later) · handover after a holiday.

## Follow-up the same day (user's comments)

- **Search:** semantic search would need embeddings (send every message to the AI, or a local model, ruled out by D-17). Proposed instead: the AI expands the question into words (both languages) 🟡, SQLite full-text search (FTS5) finds and ranks them 🟢, and a written answer from the top results only on request 🔴. Precise for named things (projects, people, spaces); can miss vague ideas. Not yet confirmed by the user.
- **Mute kept** as an exception rule ("listen for outage, but not from Dave"). Precedence decided: most specific wins (D-21, [rule-precedence.md](../rule-precedence.md)).
- **No away switch:** auto-replies get an optional end time; no automatic summary on return (D-22). Webex has no message auto-reply and its status can't be set by API.
- **Live triage:** option A, the AI only fills gaps (D-21).

## Open (at that point)

Q9 (five confirmations) and Q10 (Embedded Apps, parked) in [decisions.md](../decisions.md#open-questions).

## Later the same day: decided and built

- The user accepted all recommendations (D-23; Q9 closed) and asked to build everything, labeling the **use case** of every feature in the docs and the test data, for reports and demos.
- Built on branch `claude/webex-assist`, in five commits: rules by specificity + focus removal; search, history fetch, filtered summaries, privacy; guardrails (caps, topics, off-topic, `/pending`, `/ping`, optional assistant space); the desktop window (Chat · Summaries · Rules · Docs) with a desktop-only lock; sandbox, use cases, and docs.
- Two refinements while building: search uses `LIKE` + scoring instead of FTS5 because FTS misses 2-character Chinese words (D-24); summaries fetch older history too, and the UI only opens in the desktop app (D-25).
- Where each use case lives: [USE_CASES.md](../USE_CASES.md) (14 use cases, each with what to say, the 🟢/🟡/🔴 mark, sandbox steps, and the covering test). The sandbox world (Tax App project, manager Erin, noisy Monitor Bot, HR, Random, three weeks of fake Webex history) is in `scripts/ui_sandbox.py`; `python -m scripts.ui_sandbox scenarios` lists the demo.

## Still open

Q10 (Embedded Apps, parked), Q7 (may message content go to the LLM gateway; the privacy controls are built either way), Q8 (auto-replies as a person), and the deployment questions Q1–Q6 in [decisions.md](../decisions.md#open-questions).

## Next

The user tries the sandbox and the desktop app at home, then checks [VERIFY.md](../VERIFY.md) with real accounts. After that, one pull request from `claude/webex-assist` into `v2` (D-23). Possible later: a "what was sent to the AI" local log, encryption at rest, the AI usage view in the window as a chart.

## Later still: search language (D-26)

- Question: why no FTS5? Answer: only because FTS5's tokenizers miss Chinese words (no spaces; trigram needs 3+ characters); the data is small enough for a scan, and the scan shared the keyword-rule matcher.
- The user: the product is **English only**, maybe French later. Use the ready-made search (FTS5) directly; other rule refinements come later.
- Done: `messages_fts` (porter stemmer, accent folding), BM25 ranking, phrase per term, `LIKE` fallback; Chinese examples replaced by English/French. Open: keyword rules still use their own matcher (no word forms); French word forms would need a French tokenizer.

## Later still: is SQLite enough in production?

- Question: if everyone installs the app on their own computer, does SQLite hold up?
- Answer: yes; each user has their own small file, SQLite's ideal case. The real production work is encryption (SQLCipher + keychain), keeping the file in the local app folder (not synced or network folders), safe automatic migrations, and bundling a known SQLite build. Explained in [learn/sqlite-in-production.md](../learn/sqlite-in-production.md). No decision needed; these items join the production list (D-12, D-20).
