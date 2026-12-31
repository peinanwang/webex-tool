# Verify plan: Webex Assist with real Webex accounts

A hands-on checklist from the user's side: **who sends what, and what you should see.** Tick the boxes. Each section names its use case in [USE_CASES.md](USE_CASES.md). For a run with no Webex at all, use the sandbox (`python -m scripts.ui_sandbox`, then `scenarios`). The v2 checklist (with focus mode) is archived in [archive/v2/VERIFY.md](archive/v2/VERIFY.md).

**Who's who:** **A** = you (runs Webex Assist, owns the integration) · **B** = your manager · **C** = a noisy colleague.
**Spaces:** A↔B, A↔C, **Team** (A, B, C), **Random** (A, C), and optionally **Webex Assistant** (A only).
**Timing:** new messages show up 2–5 seconds after they're sent. **AI answers vary:** where this plan quotes the assistant, the meaning should match, not the words.

## 0. Setup

- [ ] `pip install -r requirements.txt`, `cp .env.example .env`, fill in the Webex integration and `OPENAI_API_KEY`.
- [ ] `python -m scripts.login` (your browser opens; log in as A).
- [ ] `(cd ui && npm install && npm run build)` and `(cd desktop && npm install)`.
- [ ] `python -m scripts.reset_demo` (no rules, empty history).
- [ ] Start: `cd desktop && npm start`. The window opens on Chat. → The top bar shows "Listening".
- [ ] Have B and C each send A one message (e.g. "morning!") so the app knows them by name.

## 1. Desktop only (D-20, D-25)

- [ ] While the desktop app runs, open http://localhost:8000 in Chrome → "Webex Assist opens in its own window" (403).
- [ ] Tray icon → Open brings the window back; closing the window keeps the app (and notifications) running.

## 2. No rules yet (UC-6)

- [ ] C sends A (1:1) `lunch at 12?` → no notification; Chat `/status` → 1 stored.
- [ ] C in Team: `@A can you check the build?` → desktop notification (with no rules, @mentions notify).

## 3. Rules by chatting (UC-6, 7, 8)

- [ ] Chat: `notify me when <B's first name> writes` → a 🔔 Notify rule for B's email. B sends `call at 3?` → notification.
- [ ] Chat: `watch for the word outage` → a Notify keyword rule. C in Team: `outage on staging` → notification.
- [ ] Chat: `mute <C's first name>` → a 🔕 Mute rule for C. C in Team: `another outage alert` → **no** notification (a person rule beats a keyword).
- [ ] Chat: `mute Random`. C in Random: `@A cake!` → no notification (a space rule beats the @mention default).
- [ ] B in Random: `@A urgent` → notification (a person rule beats a space rule).
- [ ] Rules tab: the rules are listed; toggle one off → its messages stop notifying; "Try a message" explains why.

## 4. Catch up and summaries (UC-1, 2)

- [ ] Chat: `what happened in the last 3 hours?` → a summary grouped by space, with "N notified you · N without a notification" and a "Sent to the AI: …" line.
- [ ] Chat: `what did <B> say today?` → a summary of B only (header shows the filter).
- [ ] Summaries tab → New summary → Last 24 hours, space `Team` → Create → it appears in the list; **Word** downloads a `.docx`.
- [ ] Without an AI key (or `/summary 3h`): a plain list of the latest messages instead of a written summary.

## 5. Search and answers (UC-3, 4)

- [ ] Chat: `who talked about the outage?` → matching messages, "nothing was sent to the AI".
- [ ] `/search outage, 宕机` → the same without the AI.
- [ ] Chat: `so what happened with the outage?` → a short answer, "Based on:" messages, and "Sent to the AI: N messages from …".

## 6. Older history (UC-5)

- [ ] Ask about a period before you first started the app, e.g. `what was discussed in Team two weeks ago?` → "Fetched N older messages from Webex (Team)", then the answer.
- [ ] Ask again → no new fetch (it remembers how far back it has).
- [ ] The fetched messages never notified and never got an auto-reply.

## 7. Auto-reply until a time (UC-9)

- [ ] Chat: `/autoreply 18:00 Visiting a client, I'll reply tonight.` (or say it in words).
- [ ] B sends A a 1:1 message → B sees "🤖 **Auto-reply**: …" from A within seconds. B sends again → no second reply (4-hour cooldown).
- [ ] After 18:00 (or set a time 2 minutes ahead) → no more auto-replies; Rules tab shows "(ended)".

## 8. Waiting on me (UC-10)

- [ ] C sends A (1:1) `can you review my doc?` → `/pending` lists it. Reply to C in Webex → `/pending` no longer lists it.

## 9. Privacy (UC-11)

- [ ] `/exclude Random` → 🔒. A summary covering Random says "N from excluded spaces left out".
- [ ] C sends a message with an email address and a phone number, then `so what did C send?` → the answer works, and the footer says emails and phone numbers were hidden (the AI only got `[email]` / `[phone]`; `tests/test_search_history.py` checks the exact text sent).
- [ ] `/privacy` → excluded spaces, redaction on, today's AI requests.

## 10. Guardrails (UC-13)

- [ ] `what's the weather in Paris?` → "I can only help with your Webex messages…".
- [ ] Ask 6 follow-up questions → the 7th starts with "🆕 New topic". "New chat" starts one any time; past chats are in the sidebar.
- [ ] Set `AI_MAX_PER_HOUR=2`, restart, ask 3 questions → the 3rd says the hourly limit is reached; `/status` still works.

## 11. From the phone (UC-14, optional)

- [ ] `.env`: `ASSISTANT_SPACE=on`; in Webex create a space named exactly "Webex Assistant" with only you; restart → "🟢 Webex Assist is online" appears there.
- [ ] From Webex on the phone, in that space: `/ping` → "🟢 Online: last checked Webex N s ago". Ask `what happened in the last hour?` → the answer appears there and in the desktop Chat tab.
- [ ] Quit the app → "⚪ offline". Ask something from the phone, start the app → the answer comes, marked "⏱️ Late answer".

## Troubleshooting

- **"Not polling" in the top bar:** the Webex token may have expired: tray → Log in to Webex.
- **No desktop notification:** macOS → System Settings → Notifications → allow Electron (or Script Editor when running `python -m listener` with `DESKTOP_NOTIFIER=osascript`).
- **AI answers fail:** `python -m shared.llm "say hi"` checks the key, model and network. Quick commands keep working.
- **Corporate network:** `HTTPS_PROXY` and `SSL_CERT_FILE` in `.env`.
