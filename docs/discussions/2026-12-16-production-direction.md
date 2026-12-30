# 2026-12-16 — From POC to a product people could actually use

**Type:** direction discussion (no code changed). **Decisions:** D-12, D-13, D-14 in [../decisions.md](../decisions.md).

## Starting point

After a demo of the POC (focus mode, AI triage, summaries, assistant chat, web UI), viewers raised questions about whether it could go to production:

1. **Central data store.** Is it safe and practical to store an enterprise's messages in one database? How long would they stay?
2. **AI reads every message.** Even with an in-house model, the team running it could potentially see all conversations. *(Parked for now: D-13.)*
3. **Cost-effectiveness.** One LLM call per message that no rule catches, plus summaries and chat.
4. **The usual AI questions:** guardrails, accuracy, quality assurance.

Things the current design already gets right: rules run before AI (so many messages never reach the LLM); each user works with their own login (no org-wide admin feed); a feedback + eval loop exists; slash commands work with no LLM.

## The idea: a desktop app for every employee (~100k users)

Requirements from the owner:
- Most users can't set up an environment, so setup must be "install, then log in".
- A UI to manage past summaries and rules.
- UI and database run **locally**, packaged as an installable desktop app (Electron or similar).
- Goal: **AI + Webex = measurable productivity improvement.**

### Answers worked out

**How does the Webex client store chats?** As far as we know: it keeps an **encrypted local cache** of recent messages and fetches older ones from the cloud as you scroll. Keys come from Webex's key service (KMS; some enterprises run it on-premises with Hybrid Data Security). Third-party apps can't read that cache, so our app must use the REST API / SDK with the user's own token.

**Does every user copy a client id from the developer portal?** No. Register **one** org-wide integration; ship its client id inside the app; users click "Log in with Webex" (OAuth). Each user still gets their own token and sees only their own messages. A desktop app can't hide a client secret, so use **PKCE** (to confirm: Q2). The org admin may need to approve the integration.

**Can we use a Webex Embedded App?** Not as phase 1. An embedded app is a web page served from a **public HTTPS server**, shown in a space or meeting sidebar. A page like that can't reliably reach a database on the user's laptop (browsers block public pages from calling `localhost`), so it needs a central server — the thing we're trying to avoid. Keep the chat in the "Webex Assistant" space and the management UI in the desktop app.

**Can a desktop app use webhooks?** No. A webhook needs Webex to *call in* to a public URL; a laptop behind a firewall has none. The integration only solves *login*, not *receiving*. Options:

| Option | Verdict |
|---|---|
| Webhook → central relay server → desktop app | Works, but needs an internet-facing endpoint (heavy security review) and the relay still sees metadata (who messaged whom, when). Only worth it if a central service exists anyway |
| **WebSocket via the Webex JS SDK** (`webex.messages.listen()`) | **Preferred.** Outbound connection (passes firewalls like normal browsing), real-time, no wasted requests at 100k users, no server. The Webex app itself receives messages this way |
| Polling | Keep as the fallback (low frequency, active rooms only) and for the POC |

Recommended combination: WebSocket for live messages · REST catch-up on start / wake / reconnect (the existing per-room cursors) · low-frequency polling if WebSocket is blocked. The pipeline already funnels everything through `process_message()`, so a `websocket` listener mode is a contained change.

### Proposed architecture (D-12)

```
User's laptop (one per person; data stays here, except calls to the LLM gateway)
┌─────────────────────────────────────────────────────────┐
│ Desktop app (Electron): tray icon + native notifications │
│  ├ "Log in with Webex" (one org integration + PKCE)      │
│  ├ Webex JS SDK WebSocket listener; REST catch-up        │
│  ├ Local encrypted SQLite (SQLCipher), key in the OS     │
│  │   keychain; retention limit (e.g. 30 days)            │
│  ├ Triage / summaries / search (current Python code as a │
│  │   sidecar process, or ported to TypeScript)           │
│  └ Current React UI                                      │
└─────────────────────────────────────────────────────────┘
        │ user's own token                │
        ▼                                 ▼
    Webex cloud                    LLM gateway
```

- **No central database.** Each person stores only messages they can already see, on their own device, encrypted, deleted after the retention period.
- **Minimal-storage option:** store only message ids + triage results, not text; fetch text from Webex when needed. Trade-off: chat search (below) needs an index, so it needs text or embeddings — make it opt-in.
- **Why Electron:** the official Webex JS SDK runs in it directly (needed for the WebSocket). Tauri is lighter but can't use that SDK.
- **Distribution:** enterprise software center / MDM, code signing, auto-update, security review (Q5).

## Use-case brainstorm

Principle: use **only the user's own data** (no central store) and **don't duplicate** the vendor's built-in AI assistant (Q1).

| # | Use case | Value | Effort | How to measure |
|---|---|---|---|---|
| 1 | Focus mode + triage (built) | High | Done | Notifications per day ↓, missed-urgent rate |
| 2 | "What did I miss" summaries (built) | High | Done | Usage, time spent catching up |
| 3 | **Ask my Webex**: "what was the latest on project X?" | Very high | Medium | Time to find an answer vs. manual search |
| 4 | **Owed-replies tracker**: questions to me I haven't answered; things I promised ("I'll send it tomorrow") | Very high | Low | Reply time, missed replies |
| 5 | Meeting prep brief: recent chat related to attendees and topic | High | Medium (Meetings API) | Prep time |
| 6 | Meeting load report: hours, recurring meetings without agendas | Medium | Low | Meeting hours |
| 7 | Space clean-up hints: "300 msgs/week, you never read it — mute or leave?" | Medium | Low | Noise ↓ |
| 8 | Back-from-vacation / new-joiner catch-up for a space | Medium | Low (reuses summaries) | Ramp-up time |
| 9 | Weekly status draft from my own messages | Medium | Low | Time writing reports |
| 10 | "This was already answered" hints for repeated questions | High | Medium | Repeat questions ↓ |

Suggested order: 1 + 2 (built) → **4** (cheapest, easiest to measure, strong story: "no more forgotten replies") → **3** (the most impressive demo) → 5.

### Is "Ask my Webex" (use case 3) feasible?

Yes. Webex has no full-text search API for regular users, so build a local index:
1. **Backfill:** `GET /v1/messages?roomId=…&before=…` per space for the last N days (only spaces the user is still in).
2. **Index:** SQLite FTS5 for keywords + embeddings for meaning (hybrid search).
3. **Answer:** give the top matches to the LLM; it must **cite sources** (sender, time, link to the message) and say "not found" when nothing matches.
4. It's an upgrade of the existing `search_messages` tool, in the same registry.

Risk: an index means storing text → encryption and retention must be agreed first (Q3).

## Proving "measurable improvement"

A pilot: 50–200 users for 4 weeks; week 1 records only (baseline), focus features off.

- **Noise:** notifications per person per day; spaces muted or left.
- **Safety:** missed-urgent rate (Triage "should be High" marks), triage accuracy.
- **Speed:** reply time to urgent messages (must not get worse); open owed replies.
- **Time saved:** time to find an answer (task test); time spent catching up.
- **Adoption:** weekly active users, summary open rate, retention.
- **Self-reported:** weekly survey on focus time.

Real numbers from the pilot replace the illustrative cost figures used in the demo.

## Next steps

- Answer the open questions Q1–Q5 in [decisions.md](../decisions.md).
- Optional spike: a ~30-line Node script testing `webex.messages.listen()` behind a corporate proxy (Q4).
- Pick the first new use case (owed-replies tracker or Ask my Webex) and prototype it in the POC.
- The POC itself keeps polling.

## Concepts covered (see `learn/`)

[Real-time delivery](../learn/realtime-delivery.md) · [OAuth for desktop apps](../learn/oauth-for-desktop-apps.md) · [Corporate networks](../learn/corporate-networks.md) · [Desktop apps](../learn/desktop-apps.md) · [Data on the device](../learn/data-on-device.md) · [Search and RAG](../learn/search-and-rag.md)
