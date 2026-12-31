# Use cases

What Webex Assist is for, one situation at a time. Use this page for the report and the demo. Each use case lists what to say, what you should see, how much the AI sees, where to try it, and which test covers it.

**AI marks**

- 🟢 **Local**: no AI. Works with no AI key, and nothing leaves the computer.
- 🟡 **AI sees only your words**: the AI reads what you typed (to pick words, write a rule, or choose a tool), never your messages.
- 🔴 **Messages go to the AI**: the matching messages are sent to the AI (excluded spaces left out, emails, phone numbers and long numbers hidden). The answer says what was sent.

**Try them** in the sandbox (fake people, no Webex): `python -m scripts.ui_sandbox`, then open http://localhost:8765. `python -m scripts.ui_sandbox scenarios` prints this list in short.
**The sandbox world:** you work on the **Tax App** project. Erin is your manager, Bob the PM, Carol an engineer, Dana in HR, and "Monitor Bot" posts alerts all day. Spaces: Tax App, Random, All Company, HR, and 1:1 chats. Three days of messages are on the computer; older ones (up to three weeks back) are only in the fake Webex.
**Sandbox rules already set:** notify for Erin · notify for @mentions · notify for "outage, prod down" · mute Monitor Bot · mute Random · HR excluded from the AI.

## The use cases at a glance

Who uses what, grouped by goal. Colors: 🟢 local · 🟡 the AI sees only your words · 🔴 matching messages go to the AI. More pictures (architecture, privacy, message flow, a chat question step by step): [diagrams.md](diagrams.md).

```mermaid
flowchart TB
    USER(["👤 You"])
    COLL(["👥 Colleagues"])
    PHONE(["📱 You, on the phone"])

    subgraph CATCH["Catch up"]
        direction TB
        UC1(["1 · Catch up after a meeting 🔴"])
        UC2(["2 · One person or one space 🔴"])
        UC5(["5 · Older history 🟢"])
    end
    subgraph FIND["Find and answer"]
        direction TB
        UC3(["3 · Find messages 🟡"])
        UC4(["4 · A written answer 🔴"])
        UC10(["10 · What do I still owe? 🟢"])
    end
    subgraph NOISE["Control the noise"]
        direction TB
        UC12(["12 · Describe what matters, get rules 🟡"])
        UC6(["6 · Notify me about what matters 🟢"])
        UC7(["7 · Mute one noisy sender 🟢"])
        UC8(["8 · Mute a noisy space 🟢"])
    end
    subgraph AWAY["While I'm away"]
        direction TB
        UC9(["9 · Auto-reply until a time 🟢"])
        UC14(["14 · Use it from the phone"])
    end
    subgraph SAFE["Trust (applies to everything with 🔴)"]
        direction TB
        UC11(["11 · Keep a space away from the AI 🟢"])
        UC13(["13 · Guardrails 🟢"])
    end

    USER --> CATCH & FIND & NOISE & AWAY & SAFE
    PHONE --> UC14
    COLL -->|"messages are sorted by"| NOISE
    COLL -->|"get answers from"| UC9
    UC1 -.->|"may fetch"| UC5
    UC3 -.->|"then"| UC4
    UC12 -.->|"creates"| UC6
    UC6 -.->|"exception"| UC7

    classDef green fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef yellow fill:#fef9c3,stroke:#ca8a04,color:#713f12
    classDef red fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    classDef actor fill:#f3f4f6,stroke:#6b7280,color:#111827
    class UC5,UC6,UC7,UC8,UC9,UC10,UC11,UC13 green
    class UC3,UC12 yellow
    class UC1,UC2,UC4 red
    class USER,COLL,PHONE actor
```

## The list

| # | Use case | Say (plain words) | Or a quick command | AI |
|---|---|---|---|---|
| 1 | Catch up after a meeting | "what happened in the last 3 hours?" | `/summary 3h` | 🔴 |
| 2 | One person or one space | "what did Bob say this week?" | `/summary` + Summaries page filters | 🔴 |
| 3 | Find messages | "who talked about the tax app progress?" | `/search tax app, taxation` | 🟡 / 🟢 |
| 4 | A written answer | "so what's the status of the release?" | | 🔴 |
| 5 | Older history | "what did the Tax App space discuss two weeks ago?" | | 🟢 fetch |
| 6 | Notify me about what matters | "notify me when Erin writes" | `/watch outage` | 🟡 / 🟢 |
| 7 | Mute one noisy sender | "Monitor Bot says outage all day, mute it" | Rules page | 🟡 / 🟢 |
| 8 | Mute a noisy space | "mute Random" | Rules page | 🟡 / 🟢 |
| 9 | Auto-reply until a time | "visiting a client until 6pm, tell people I'll reply tonight" | `/autoreply 18:00 …` | 🟡 / 🟢 |
| 10 | What do I still owe? | "what do I still need to answer?" | `/pending` | 🟢 |
| 11 | Keep a space away from the AI | "never send the HR space to the AI" | `/exclude HR` · `/privacy` | 🟢 |
| 12 | Describe what matters, get rules | "I lead the tax app launch; outages and anything from Erin are urgent" | `/profile …` then `/profile apply` | 🟡 |
| 13 | Guardrails | "what's the weather?" · many follow-ups | `/new` | 🟢 |
| 14 | Use it from the phone | (in the Webex Assistant space) | `/ping` | as above |

---

## 1. Catch up after a meeting 🔴

*Situation:* you were in a 3-hour workshop. You don't want to scroll through every space.
**Say:** "what happened in the last 3 hours?" **Or:** `/summary 3h` (also `/summary today`, `/summary` = last 7 days).
**You see:** a summary grouped by space: what needs you, decisions, then the rest. Its header shows how many messages notified you and how many didn't. The last line says what was sent to the AI. Links to download it as a text or Word file.
**Sandbox:** Carol's "QA found two blockers", Erin's "decide on Jan 15 in standup", Bob's client question, "prod down for 5 minutes". Without an AI key, you get a plain list of the latest messages instead.
**Tests:** `tests/test_search_history.py::test_summary_filters_and_privacy`, `tests/test_tools.py` (summaries).

## 2. One person or one space 🔴

*Situation:* before a 1:1 with Bob, or before the Tax App standup.
**Say:** "what did Bob say this week?" · "summarize the Tax App space". **Or:** Summaries page → New summary → period + person / space.
**You see:** the same summary, filtered. The header shows the filter ("👤 bob", "# Tax App").
**Tests:** `test_summary_filters_and_privacy` (sender filter), `tests/test_api.py::test_summary_with_filters`.

## 3. Find messages 🟡 / 🟢

*Situation:* "someone mentioned the tax app schedule, who was it?"
**Say:** "who talked about the tax app progress?" The AI only turns your question into words to look for, key terms and synonyms: `tax app, taxation, progress, release` 🟡. The search itself uses SQLite's full-text index: "release" also finds "released", accents don't matter, best matches first (messages with more of the words, then rarer words, then newest). **Or:** `/search tax app, taxation, release` 🟢, narrowed with `from:carol`, `in:"Tax App"`, `3h` / `2d` / `3w` or `today` (also fetches older history), e.g. `/search budget in:"Tax App" 3w`. Test: `tests/test_search_history.py`.
**You see:** the matching messages, best matches first (the more of the words a message has, the higher), with who, where and when. "Nothing was sent to the AI."
**Why not semantic search?** It would need every message sent to an AI service (embeddings) or a local model (ruled out, D-17). Asking the AI for synonyms gets most of the benefit with no message leaving the computer. See D-26.
**Tests:** `test_search_scores_by_words_matched_and_handles_chinese`, `test_search_tool_lists_locally_and_says_nothing_was_sent`.

## 4. A written answer 🔴

*Situation:* after the search, you want the answer, not ten messages.
**Say:** "so what's the status of the tax app release?"
**You see:** 1–5 sentences ("The release may slip to Jan 15: QA found two blockers (Carol); Erin wants to decide in tomorrow's standup"), the messages it used, and "Sent to the AI: 6 messages from Tax App; emails, phone numbers and long numbers hidden".
**Tests:** `test_answer_sends_only_matches_redacted_and_says_so` (only matching messages go out, redacted, excluded spaces left out).

## 5. Older history 🟢 (fetch)

*Situation:* the app has only been running for three days, but you ask about two weeks ago.
**Say:** "what did the Tax App space discuss two weeks ago?" (or any search or summary that starts before the app did).
**You see:** "Fetched 7 older messages from Webex (Tax App)", then the answer. Fetched messages are kept 24 hours (`FETCHED_TTL_HOURS`), never notify, never get auto-replies. At most 5 spaces × 5 pages of 100 per question; if it stops early it says so ("name one space to go further back").
**Sandbox:** "Budget for the tax app launch is approved" (10 days ago), "We picked PostgreSQL" (14 days ago).
**Tests:** `test_search_fetches_older_messages_once`, `test_fetch_stops_at_the_page_cap`, `test_fetched_messages_expire`.

## 6. Notify me about what matters 🟡 / 🟢

*Situation:* only your manager and real incidents should interrupt you.
**Say:** "notify me when Erin writes" · "watch for the word outage" 🟡 (the AI writes the rule). **Or:** `/watch outage, prod down` 🟢, or the Rules page.
**You see:** the rule, in plain words. From then on, matching messages trigger a desktop notification (no AI: rules run locally).
**Sandbox:** `python -m scripts.ui_sandbox say erin "can you join the 3pm call?"` → notified. `say carol "prod down for EU users" --space "Tax App"` → notified (keyword).
**Tests:** `tests/test_rule_precedence.py` (scenario 2: manager in a muted space still notifies), `tests/test_keyword_rules.py`.

## 7. Mute one noisy sender 🟡 / 🟢

*Situation:* you watch for "outage", but Monitor Bot says "outage" fifty times a day.
**Say:** "Monitor Bot says outage all day, mute it". **Or:** Rules page → Mute when the sender is …
**You see:** a 🔕 Mute rule. A person rule beats a keyword rule, so the bot stays quiet while Carol's "prod down" still notifies you. ([rule-precedence.md](rule-precedence.md): person > space > keyword > @mention.)
**Sandbox:** `say monitor "outage: disk 91% on build-02" --space "Tax App"` → muted (stored, no notification).
**Tests:** `tests/test_rule_precedence.py::test_scenario_1_mute_a_noisy_person_even_for_a_watched_keyword`.

## 8. Mute a noisy space 🟡 / 🟢

*Situation:* Random is fun, but not during work.
**Say:** "mute Random".
**You see:** a 🔕 Mute rule for the space. An @mention there is muted too (a space rule is more specific than the @mention rule). To still hear mentions there, add a person rule for the people who matter.
**Sandbox:** `say dana "who took my stapler" --space Random --mention` → muted.
**Tests:** `tests/test_rules.py::test_space_mute_beats_a_mention_rule`.

## 9. Auto-reply until a time 🟡 / 🟢

*Situation:* you're at a client all afternoon.
**Say:** "I'm visiting a client until 6pm, tell people I'll reply tonight" 🟡. **Or:** `/autoreply 18:00 Visiting a client today, I'll reply tonight.` 🟢
**You see:** the auto-reply and what people will see ("🤖 **Auto-reply**: …"). It answers 1:1 messages and @mentions, as you, at most once per person per space every 4 hours, and stops at 18:00 by itself. Webex itself has no message auto-reply, and its status can't be set through the API (D-22).
**Sandbox:** after `/autoreply 18:00 …`, `say dana "…" --space Random --mention` prints `[would send to room-Random] 🤖 Auto-reply …` in the sandbox terminal.
**Tests:** `tests/test_auto_reply.py` (end time, cooldown, never to 🤖 messages or your own).

## 10. What do I still owe? 🟢

*Situation:* end of the day, did I leave anyone waiting?
**Say:** "what do I still need to answer?" **Or:** `/pending`.
**You see:** 1:1 messages and @mentions with no reply from you in that space since. Auto-replies don't count as answers.
**Sandbox:** Bob's "review the release notes", Carol's "@You QA found two blockers", Erin's "status by Friday".
**Tests:** `tests/test_guardrails.py::test_pending_replies`.

## 11. Keep a space away from the AI 🟢

*Situation:* the HR space must never go to an AI service.
**Say:** "never send the HR space to the AI". **Or:** `/exclude HR` · `/include HR` · `/privacy` (what goes to the AI, and today's AI usage).
**You see:** 🔒 HR will never be sent to the AI. It's still stored and searchable on the computer. Summaries and answers say "N from excluded spaces left out".
**Tests:** `test_answer_sends_only_matches_redacted_and_says_so`, `test_summary_filters_and_privacy`, `test_privacy_commands`, `test_redaction`.

## 12. Describe what matters, get rules 🟡

*Situation:* you don't want to think in rules.
**Say:** `/profile I lead the tax app launch; outages and anything from Erin are urgent`.
**You see:** suggested rules (keywords in both languages, people, spaces). `/profile apply` saves them. From then on, matching is local: the AI read only your sentence, once. (Optional: `AI_TRIAGE=on` lets the AI also judge messages no rule matched. Off by default, and it then reads those messages 🔴.)
**Tests:** `tests/test_keyword_rules.py`.

## 13. Guardrails 🟢

*Situation:* keep the assistant on task and the AI bill small.
- Off-topic ("what's the weather?") → "I can only help with your Webex messages…".
- A chat topic keeps 5 follow-ups or 30 minutes, then starts fresh (old turns aren't sent to the AI again). "New chat" or `/new` starts one any time; past chats stay in the sidebar.
- At most 20 AI requests an hour and 100 a day (one question = one request, however many steps). Quick commands always work.
- At most 200 messages go to the AI per request; the summary says when it was cut.
**Tests:** `tests/test_guardrails.py`.

## 14. Use it from the phone

*Situation:* you're away from the laptop, and it's running.
Turn on the Webex Assistant space (`ASSISTANT_SPACE=on`, and a space with that name that only you are in). Type the same questions there, from Webex on the phone. The app posts "🟢 online" when it starts and "⚪ offline" when it quits; `/ping` answers if it's running; questions sent while it was off are answered when it starts, marked "Late answer". What the app posts there is stored by Webex (D-23).
**Not in the sandbox** (needs real Webex). **Tests:** `test_ping_and_late_answers`.
