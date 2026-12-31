# What the AI assistant can do

A talks to **Webex Assist** in plain language, in the desktop window's **Chat** tab or (optionally) the Webex **Webex Assistant** space (same conversation). The assistant is an LLM (OpenAI API, or any OpenAI-compatible gateway) with the **tools** below. A tool is a Python function the model can ask us to run. The model picks the tool and fills in its arguments, we run it, and the model writes the answer from the result.

The same tools are exposed to Claude Code / Copilot through the MCP server. That gives us a free test bench before the in-app agent exists (Phase 5), and power users get the same features from their IDE.

Code: `shared/tools.py` (registry), `shared/agent.py` (chat loop), `mcp_server/server.py` (MCP adapter).

## Tool catalog

✏️ = changes data. ⚠️ = the assistant confirms with A before calling it. 🟢 / 🟡 / 🔴 = what the AI sees (see [USE_CASES.md](USE_CASES.md)): 🟢 the tool itself needs no AI; 🔴 it sends messages to the AI. Every tool called from chat is 🟡 (the AI reads A's words to pick it).

### Status

| Tool | What it does | A might say |
|---|---|---|
| `get_status()` 🟢 | Today at a glance: notified, stored, rules and auto-replies on, AI ready | "How's today looking?" |

### Rules

| Tool | What it does | A might say |
|---|---|---|
| `list_rules()` | All rules in plain English, with id and on/off state | "What are my rules?" |
| `add_rule(category, match_type, value)` ✏️ | `category`: `high` = **Notify**, `regular` = **Mute**. `match_type`: `sender`, `space`, `keyword`, `mention`, or `topic`. The most specific rule wins: sender > space > keyword > mention ([rule-precedence.md](rule-precedence.md)) | "Notify me when Bob writes" · "Mute Random" · "Monitor Bot says outage all day, mute it" |
| `set_rule_enabled(rule_id, enabled)` ✏️ | Pause or resume a rule without deleting it | "Pause the 'urgent' rule" |
| `delete_rule(rule_id)` ✏️⚠️ | Remove a rule | "Delete the rule about Random" |
| `test_rule(text, sender, space, mentioned)` 🟢 | Dry run: would a message like this notify, and why? Nothing is stored | "If C says 'server down' in Team Chat, would I get pinged?" |
| `find_contacts(query)` | Name → email, from people who have messaged A (with a Webex People API fallback) | used automatically by "notify me when **Bob** writes" |
| `find_spaces(query)` | Partial name → space title, from spaces we've seen | used automatically by "mute **the design channel**" |

### Messages & triage

| Tool | What it does | A might say |
|---|---|---|
| `search_messages(words, sender, space, hours, start, end, limit, fetch_older)` 🟢 | Local search: `words` are comma-separated alternatives the AI picks (synonyms; word forms match by themselves); best matches first (SQLite FTS5, BM25). Periods before the app started are fetched from Webex first. Nothing goes to the AI | "Who talked about the tax app progress?" · "What did C say today?" |
| `answer_from_messages(question, words, sender, space, hours, start, end)` 🔴 | A short written answer from the matching messages, with the messages it used and what was sent to the AI | "So what's the status of the release?" |
| `pending_replies(days)` 🟢 | 1:1 messages and @mentions with no reply from A in that space since | "What do I still need to answer?" |
| `get_triage_stats(start, end)` | Counts per category, how many A has reviewed, and accuracy based on A's corrections | "How accurate was triage today?" |
| `mark_message(message_id, label)` ✏️ | Feedback: `correct`, `should_be_high`, `should_be_regular`. Feeds the Triage tab and AI triage examples | "That message from C was actually important" |

### Summaries

| Tool | What it does | A might say |
|---|---|---|
| `summarize(hours, start, end, sender, space, scope)` ✏️🔴 | A summary of any period (default the last 7 days; `hours=3` = the last 3 hours), optionally one person or one space. `scope`: `all` (default) or `held` (only messages that didn't notify). Fetches older history if needed. Saved to the DB, downloadable | "What happened in the last 3 hours?" · "What did Bob say this week?" · "Summarize the Tax App space" |
| `list_summaries(kind, limit)` | Past summaries | "Show me last week's summaries" |
| `get_summary(summary_id)` | One saved summary | "Show summary 3" |
| `email_summary(summary_id)` ✏️ | "Email" a saved summary to A. For now this writes an `.eml` + `.html` to `data/outbox/` (mock); real delivery comes later | "Email me that" |

### Privacy

| Tool | What it does | A might say |
|---|---|---|
| `get_privacy()` 🟢 | What goes to the AI: excluded spaces, redaction, today's AI usage and limits | "What do you send to the AI?" |
| `set_space_excluded(space, excluded)` ✏️🟢 | Never send a space's messages to the AI (still stored and searchable), or allow it again | "Never send the HR space to the AI" |

### What I pay attention to (profile, keywords, topics) and auto-replies

| Tool | What it does | A might say |
|---|---|---|
| `get_focus_profile()` | The focus profile text, watched keywords and topics, and how many corrections the AI has learned from | "What am I paying attention to?" |
| `set_focus_profile(text)` ✏️ | Save the focus profile (what's urgent, in A's words) and show the keyword / people / space rules the AI proposes from it. Nothing is saved until `apply_focus_profile` | "Outages and anything from Bob are urgent; social chat isn't" |
| `apply_focus_profile()` ✏️ | Save the proposed rules (they replace earlier profile rules; A's own rules stay) | "Yes, save them" |
| `explain_focus_profile()` | The **AI's own reading**: what it will interrupt A for, what can wait, and what it learned from A's corrections | "What do you think is important to me?" |
| `list_watches()` | Watched keywords (whole words) and topics (each a list of keywords) | "What words am I watching?" |
| `watch(text, kind)` ✏️ | Always notify A about a keyword (`kind="keyword"`, whole word) or a subject (`kind="topic"`: the AI turns it into keywords once). Same as a Notify keyword rule | "Watch for the word outage" · "Keep me posted on the Q3 launch" |
| `unwatch(text)` ✏️ | Stop watching that keyword or topic | "Stop watching outage" |
| `list_auto_replies()` | My auto-replies (automatic answers sent as me) | "What are my auto-replies?" |
| `add_auto_reply(reply, match_type, value, until)` ✏️ | Answer people automatically as me: 1:1 messages and @mentions by default, or a sender / space / keyword. `until`: `18:00` or `2026-12-31` (empty = until turned off) | "Visiting a client until 6pm, tell people I'll reply tonight" |
| `set_auto_reply_enabled(auto_reply_id, enabled)` ✏️ | Pause or resume an auto-reply | "Pause auto-reply 1" |
| `delete_auto_reply(auto_reply_id)` ✏️ | Delete an auto-reply | "Stop the auto-reply" |

## Slash commands (no LLM needed)

These run instantly and deterministically, even if the LLM is down or out of quota. That makes them handy for the demo and for people who prefer commands. Command names ignore case. The text after a command is used exactly as typed (so `/profile …` saves your words verbatim). Defined in `SLASH_COMMANDS` in `shared/agent.py`.

| Command | Same as |
|---|---|
| `/help` | Lists what the assistant can do (`templates/chat/help.md`) |
| `/status` | `get_status()` |
| `/search <words> [from:x] [in:"space"] [3h\|2d\|3w\|today]` | `search_messages(words=…, sender, space, hours, start)` |
| `/pending` | `pending_replies()` |
| `/privacy` · `/exclude <space>` · `/include <space>` | `get_privacy()` · `set_space_excluded(space)` · `set_space_excluded(space, false)` |
| `/new` | Start a new chat topic (the "New chat" button) |
| `/ping` | "🟢 Online: last checked Webex N s ago" (for the Webex Assistant space on a phone) |
| `/profile` | `get_focus_profile()`: profile, keywords, topics, corrections |
| `/profile <your words>` | `set_focus_profile(<your words>)`, saved word for word, then shows the proposed rules |
| `/profile apply` | `apply_focus_profile()` |
| `/autoreply` · `/autoreply <text>` · `/autoreply 18:00 <text>` · `/autoreply on\|off\|delete N` | `list_auto_replies()` · `add_auto_reply(text)` · `add_auto_reply(text, until="18:00")` · `set_auto_reply_enabled` / `delete_auto_reply` |
| `/profile explain` | `explain_focus_profile()` (needs the AI; without it, shows the profile as written) |
| `/watch` · `/watch <word>` · `/unwatch <word>` | `list_watches()` · `watch(word)` · `unwatch(word)` |
| `/topic <subject>` | `watch(subject, kind="topic")` |
| `/rules` | `list_rules()` |
| `/rule off N` · `/rule on N` · `/rule delete N` | `set_rule_enabled(N, ...)` · `delete_rule(N, confirm=true)`. Explicit, so there's no "are you sure?" |
| `/summary` · `/summary 3h` · `/summary today` · `/summary held` | `summarize()` (last 7 days) · `summarize(hours=3)` · `summarize(start=today)` · `summarize(scope="held")` |

## How a chat turn works

```
A types in the Webex Assistant space ──► poller sees A's message in that space
                                          │ (not one we posted ourselves: app_posts check)
                                          ▼
                               starts with "/"? ── yes ──► run tool ─► render template ─┐
                                          │ no                                          │
                                          ▼                                             │
   new topic? (5 follow-ups / 30 min)  ·  AI cap left? (20/hour, 100/day)               │
             LLM(system prompt + this topic's turns + tool list)                        │
                 ├─ asks for a tool ─► run it ─► result (data + rendered text) ─► LLM   │
                 │        (repeat, up to AGENT_MAX_STEPS = 5)                           │
                 └─ final answer ─► templates/chat/answer.md ───────────────────────────┤
                                                                                        ▼
                         post reply into the space as A (integration), record its id in app_posts,
                         save both turns in chat_messages, push to the UI (Phase 9)
```

## How responses stay template-driven

Every response is written from a template in `templates/` (see [Phase 4](phases/phase-4-templates-relay.md) and [Phase 11](phases/phase-11-template-editor.md)):

1. **Tool results.** Each tool returns `{"data": ..., "display": "<rendered template>"}`. The system prompt tells the model to reply with `display` as-is when it answers the request (for example, the rules list or "rule added"). So rule lists, confirmations, and errors look the same every time.
2. **Free-form answers** ("what did C say?") are written by the model, guided by the tone and persona in `templates/prompts/assistant.md`, and wrapped by `templates/chat/answer.md` (for example, to add a footer).
3. **Summaries.** The model returns structured JSON (headline, highlights, per-space points, action items). `templates/summary/summary.md` controls the layout. The email uses `summary/email_subject.txt`, `summary/email_body.html`, and `summary/email_body.txt`.
4. **Notifications.** `templates/notify/assistant_post.md` (the post in the Webex Assistant space) and `notify/desktop_title.txt` / `desktop_body.txt` (the desktop notification).

## Guardrails

- **Scope:** questions that aren't about Webex get a fixed reply (`templates/chat/off_topic.md`; the model answers `OFF_TOPIC`).
- **Usage caps:** `AI_MAX_PER_HOUR`=20, `AI_MAX_PER_DAY`=100; one question = one request however many tool steps; quick commands never count (`templates/chat/ai_limit.md`).
- **Chat topics:** the AI sees only the current topic's turns; a new topic starts after 5 follow-ups, 30 minutes, or `/new`.
- **Message cap:** at most `AI_MAX_MESSAGES`=200 messages per summary or answer.

## What the assistant will not do

- Send or reply to messages on A's behalf, except the auto-replies A set up
- Set A's Webex status, mute or unmute Webex spaces, or set Do Not Disturb (no Webex API for this)
- Delete messages, or change anything in Webex besides auto-replies and posts in the Webex Assistant space (if on)
- Send messages from excluded spaces to the AI
