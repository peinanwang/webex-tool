# 2026-12-30 — Desktop app prototype

## Question

Can the D-12 direction (per-user desktop app, messages stored locally, AI through a remote LLM) be shown working quickly? And will local storage get too big over time?

## Concluded

- **Build an Electron shell around the existing Python app** (`desktop/`) instead of rewriting. The app spawns `python -m listener`, shows the same UI in a window, adds a tray icon, and shows alerts as native notifications. Decision D-16.
- **Alerts:** a new notifier mode, `DESKTOP_NOTIFIER=electron`, publishes a `desktop_alert` event on the existing SSE stream; Electron listens and shows the notification. No new API.
- **Storage is not a concern.** Measured ~0.8 KB per message; ~100 MB a year for a busy user. Added `RETENTION_DAYS` to cap it anyway. Concept note: [learn/local-storage-sizing.md](../learn/local-storage-sizing.md).

## Still open

- Packaging: bundle Python (PyInstaller sidecar) or port the backend to Node.
- Encrypted database (SQLCipher) with the key in the OS keychain.
- WebSocket (Webex JS SDK) instead of polling.
- Code signing and enterprise distribution.

## Next steps

1. Run `desktop/` against real accounts on macOS: login from the tray, alerts, focus toggle from the tray.
2. Decide the packaging route (above).

---

# 2026-12-30 (later) — LLM usage and search over local messages

## Where the LLM is used today

- **No LLM:** rules (sender, space, keyword, mention), the @mention default, slash commands, focus on/off, alerts, the Triage and Rules pages, keyword search (`search_messages`: SQL `LIKE` on sender / space / text / date).
- **LLM:** AI triage (only if `AI_TRIAGE=on`, only for messages no rule decided and that don't @mention A), `topic` rules, chat in plain language, summaries, `explain_focus_profile`.
- Gap: AI triage also runs while focus is **off**, when nothing would be notified. One call per message, roughly 1–1.5k input tokens (prompt + focus profile + up to 10 corrected examples).

## Ideas to cut triage tokens (not built)

1. Run AI triage only while focus is on (when off, store as `regular`, undecided).
2. Cheap pre-filters before the AI: very short or emoji-only messages, "ok/thanks", automated notifications → `regular`.
3. A cheaper model just for triage (`TRIAGE_MODEL` already exists).
4. Batch several waiting messages into one call when it's busy.
5. Turn repeated corrections into rules ("you marked Dana as High 4 times; make it a rule?"), so over time more messages are decided by rules.

## Search ("what did X say about Y in that group?", "how did people discuss Z?")

- Today: the assistant can already call `search_messages` (substring match) and answer from the results. Limits: exact substring only (misses synonyms and other wordings), defaults to today, at most 100 results, and only messages stored since the app first started (no history).
- Proposed: (1) SQLite **FTS5** full-text index — local, free, fast, no AI; (2) optional **history backfill** from the Webex API for chosen spaces; (3) **RAG**: find the top 20–50 matching messages locally, send only those to the LLM, answer with citations (links to the messages); (4) later, embeddings for meaning-based search. Tokens are spent only per question, on the few retrieved messages, never on the whole history. See [learn/search-and-rag.md](../learn/search-and-rag.md).

### Follow-up: AI-led search is the point

Plain keyword search adds nothing (the Webex client already has it). The value is an assistant you ask in plain language that **looks things up for you**. Agreed shape ("agentic search"): the AI plans and the database finds.

1. The AI turns the question into several local searches: synonyms, both Chinese and English wordings, the people and spaces involved, a time range.
2. Local tools do the finding (cheap, private): full-text search (FTS5), and "show the messages around this one" for context.
3. The AI reads only those results, searches again if needed, then answers with links to the messages it used.

Why not hand the whole history to the AI: too many tokens, it doesn't fit the context window, and more data would leave the device. Per question this costs a few tool calls, roughly 5–20k tokens. Works on GPT-4-class models (simple tools, one call at a time).

To build: FTS5 index; improved `search_messages` (several terms, any period, more results); new `get_conversation(message_id)` for context; a prompt section on how to search; an answer template with links; optional history backfill for chosen spaces (otherwise there's little to search).

### Follow-up: compliance of sending messages to the LLM

Yes, it is a compliance question, but **not a new one**: AI triage and summaries already send message text to the LLM. AI search sends *less* than AI triage: only the few messages found for a question the user asked, not every message as it arrives. Searching also gives no extra access: the user only searches what they can already read.

What decides it is mostly outside the app: whether the LLM gateway is approved for this kind of data (no retention, no training on it, logging, region). That's open question Q7 (and D-13 parks LLM concerns until then).

Controls the app can add, whatever the answer:

- **Excluded spaces**: a list of spaces whose messages are never sent to the AI (still stored and searchable locally, by keyword only).
- **Opt-in per feature**: AI triage, AI summaries, and AI search can each be switched off; rules and keyword search still work.
- **Send less**: only the text, sender name, and time of the top N results; no IDs, emails, or attachments.
- **Redaction** before sending: email addresses, phone numbers, long digit strings (account / card numbers).
- **Transparency**: every AI answer lists the messages it was given ("sources sent to AI"), and a local log records what was sent and when.
- **Retention** covers that log too.

### Decided: keyword-first (D-18)

The user chose to drop per-message AI: rules and keywords decide; the AI only helps set them up (topics and the focus profile become keywords) and answers when asked. No daily summary; summaries on request for any period, downloadable as text or Word. Built the same day.

## Next steps

1. AI-led search over local messages (FTS5 + agent-planned queries + answers with links), with excluded spaces and a "sources sent to AI" list.
2. Try keyword-first triage with real accounts: `python -m scripts.send_test_messages` (expect the AI-only cases to fall to Regular unless the profile's keywords cover them).

---

# 2026-12-30 (later) — Auto-replies (idea, not built)

**Question:** can the app send an automatic reply when someone writes to the user (e.g. while focus is on, or when a message matches a rule)?

**Feasible.** The integration already posts as the user (`spark:messages_write`, used for the assistant space). An auto-reply is one more `POST /v1/messages` into the sender's space (`parentId` to reply in the thread). Webex itself has no auto-reply API; its status message is only shown, not sent.

Design sketch:
- A rule gets an optional action "auto-reply with template X" (wording in `templates/`, placeholders like the sender's name and when focus ends). Default trigger: focus on + a 1:1 message or an @mention. Never every group message.
- The reply is sent **as the user**, so it starts with a clear marker (e.g. "🤖 Auto-reply") and never quotes the incoming text.
- Loop and spam guards: our posts are already skipped (`app_posts`); at most one auto-reply per person per focus session (or per N hours); never answer a message that itself starts with the auto-reply marker (two users' apps would otherwise ping-pong).
- Not in the assistant space. Arrives within one poll interval.
- Open: whether automated messages sent as a person are acceptable under the organization's policy.

**Next:** user to decide whether to build it before or after AI-led search.

**Update:** built the same day, before search (decision D-19). PR #1 (everything up to D-18) was merged into `v2` first; auto-replies are on their own branch.
