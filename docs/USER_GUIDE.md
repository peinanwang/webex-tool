# Webex Assist: user guide

Webex Assist is a personal assistant for Webex that runs on your computer. It reads your new Webex messages as they arrive, keeps a copy **on this computer only**, and lets you ask about them in plain words. Your rules decide who notifies you, who stays quiet, and who gets an automatic answer.

## The window

| Tab | What it's for |
|---|---|
| 💬 **Chat** | Ask anything about your messages. Past chats are on the left; **New chat** starts fresh. |
| 📄 **Summaries** | Every summary you made. **New summary**: pick a period (last 3 hours, 8, 24, 7 days, or dates), optionally one person or one space. Download as text or Word. |
| ⚙️ **Rules** | Your rules (🔔 Notify / 🔕 Mute), auto-replies, "try a message", and your profile. Edit everything by hand here. |
| 📘 **Docs** | This guide, the use cases, and how rules decide. |

The bar at the top shows today's counts, whether Webex is being checked ("Listening"), and today's AI requests against the daily limit.

## Ask in plain words

- "what happened in the last 3 hours?" · "what did the Tax App space talk about this week?" · "what did Bob say?"
- "who talked about the tax app progress?" → the matching messages, found on this computer
- "so what's the status?" → a short written answer from those messages
- "what do I still need to answer?"
- "notify me when Erin writes" · "mute Random" · "watch for the word outage"
- "I'm visiting a client until 6pm, tell people I'll reply tonight"
- "never send the HR space to the AI" · "what do you send to the AI?"

Each answer says what it did. If it changed a rule, the rule shows in the reply and on the Rules page.

## Quick commands

Instant, they work without the AI, and nothing goes to the AI.

| Command | What it does |
|---|---|
| `/summary` · `/summary 3h` · `/summary today` | Summary of the last 7 days · last 3 hours · today (this one uses the AI if available) |
| `/search tax app, taxation` | Find messages with any of these words. Narrow it: `from:carol`, `in:"Tax App"`, `3h` / `2d` / `3w`, `today` |
| `/summary from:bob 2w` | Summary of one person or space (`in:Random`) over a period |
| `/pending` | 1:1 messages and @mentions you haven't answered |
| `/status` | Today at a glance |
| `/rules` · `/rule off 3` · `/rule on 3` · `/rule delete 3` | List, pause, resume, delete rules |
| `/watch outage` · `/unwatch outage` | Notify me when a message contains this word |
| `/autoreply 18:00 <text>` · `/autoreply` · `/autoreply off 1` | Auto-reply until 18:00 · list · pause |
| `/profile <text>` · `/profile apply` | Describe what matters; the AI suggests rules; save them |
| `/privacy` · `/exclude HR` · `/include HR` | What goes to the AI · never send a space · allow it again |
| `/new` · `/ping` · `/help` | New chat · is the app running? · help |

## How rules decide

Rules have an action: **🔔 Notify** (a desktop notification right away) or **🔕 Mute** (stored quietly). Messages no rule matches are stored quietly too, except @mentions of you, which notify.

When several rules match, **the most specific one wins**: a rule about a **person** beats one about a **space**, which beats a **keyword**, which beats **@mention**. At the same level, Mute wins. So "watch for outage" plus "mute Monitor Bot" means: everyone's "outage" notifies you, except the bot's. Details: Docs → How rules decide.

Auto-replies are separate: when one matches, it answers as you, starting with 🤖, at most once per person per space every 4 hours, until its end time.

## What stays on this computer, and what goes to the AI

- All messages, rules, chats and summaries are stored **on this computer** (`data/focus.db`). Live messages are kept 7 days; older messages fetched for a question, 24 hours.
- **Nothing goes to the AI** for rules, notifications, auto-replies, searches, `/pending`, or any quick command.
- **Only your words go to the AI** when it picks search words, writes a rule, or suggests rules from your profile.
- **Messages go to the AI** only when you ask for a summary or a written answer, and only the matching ones (at most 200). Excluded spaces are left out; emails, phone numbers and long numbers are hidden. Each such answer ends with what was sent.
- The window only opens in the app, not in a web browser.

## Limits

- 20 AI requests an hour, 100 a day (one question = one request). Quick commands always work.
- A chat topic keeps 5 follow-ups or 30 minutes; then it starts fresh, so mention the details again.
- Questions about older periods fetch from Webex at most 5 spaces × 500 messages; name one space to go further back.
- The assistant only helps with Webex. It can't send messages for you (except your auto-replies), set your Webex status, or mute spaces inside Webex.

## From your phone (optional)

If the "Webex Assistant" space is turned on, the same chat also works there, from Webex on any device, while the app runs on your computer. It posts "🟢 online" / "⚪ offline"; `/ping` tells you whether it's running; questions sent while it was off are answered later, marked "Late answer". What the app posts in that space is stored by Webex.
