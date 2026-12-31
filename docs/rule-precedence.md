# Rules: actions and precedence (Webex Assist)

**The rule in one line:** the most specific rule wins: **person > space > keyword > the default @mention alert**. Between rules at the same level, **mute wins**. No AI is involved; the same message always gives the same result.

Decided 2026-12-31 (decision D-21). Every change to triage code must follow this page; if the behavior has to change, add a new decision first and then update this page.

## Actions

A rule matches an incoming message and does one thing:

| Action | What happens | Typical use |
|---|---|---|
| **Notify** | A desktop notification (and a note in the "Webex Assistant" space) | "Tell me when Bob writes", "anything about outage" |
| **Mute** | Nothing: no notification. The message is still stored, searchable, and included in summaries | An exception: "but not from the monitoring bot" |
| **Auto-reply** | Answers the sender as the user, with fixed text the user wrote, marked "🤖" | "Visiting a client until 6 pm, I'll reply tonight" |

Auto-reply is decided **separately** from notify/mute: a message can both notify and get an auto-reply. Auto-reply has its own guards (cooldown, never answer a 🤖 message, optional end time); see D-19 and D-22.

A message that matches **no rule** is stored only, with no notification, except that an **@mention of the user notifies by default**.

## Precedence (notify vs. mute)

Rules are grouped by what they match, most specific first:

| Level | Matches | Example |
|---|---|---|
| 1 (highest) | **Person** (sender email) | Notify Bob · Mute Dave |
| 2 | **Space** (space title) | Mute "Random" · Notify "Incidents" |
| 3 | **Keyword** | Notify "outage" · Mute "outage drill" |
| 4 (lowest) | **Default:** the user is @mentioned (or @all) | (built in; a "notify when I'm @mentioned" rule sits here too) |

How a message is decided:

1. Find all enabled notify/mute rules that match.
2. Take the matches at the **highest level** that has any. Ignore lower levels.
3. At that level: if any of them is **mute** → mute. Otherwise → notify.
4. If nothing matched: @mention → notify; otherwise stored only.
5. Only then, and only if **profile live triage** is on, the AI judges the messages that are still "stored only" (option A: the AI only fills gaps; it never overrides a rule, never sees muted messages, and never changes rules by itself).

## Scenarios (also for the demo)

| # | Situation | Result | Why |
|---|---|---|---|
| 1 | Notify keyword "outage"; mute Dave (a monitoring bot that posts "outage" all day). Dave posts "outage on staging" | Muted | Person (1) beats keyword (3) |
| 2 | Mute space "Random"; notify Bob (manager). Bob posts in Random | Notified | Person (1) beats space (2) |
| 3 | Mute the company-wide space where people use @all | Muted | Space (2) beats the default @mention (4) |
| 4 | Mute Carol (very chatty). Carol @mentions the user directly | Muted | Person (1) beats the default @mention (4). Muting a person really mutes them |
| 5 | Mute the announcements space; notify keyword "outage". An announcement mentions an outage | Muted | Space (2) beats keyword (3): that space is noise. Want it? Add a notify rule for the person who posts, or remove the mute |
| 6 | Notify keyword "outage"; mute keyword "outage drill". Message: "outage drill at 3pm" | Muted | Same level (3): mute wins |

Every notification and every stored message records **which rule decided** (`reason`, e.g. `rule#4 sender=dave@…`), so a user who sees an unexpected result knows which rule to change.

## Why this design

- **Mute always wins** fails scenario 2 (a muted space hides the manager). **Notify always wins** (the earlier v2 behavior) makes mute useless in scenarios 1, 3, 4 and 6.
- "More specific wins" matches what people expect in all six scenarios and fits in one sentence.
- It is deterministic and local: no AI reads messages to decide, and rules can be tested with "try a message".

## Not in scope

- Ordering by rule age or a manual priority number (more to explain, no scenario needs it).
- Time-based rules (quiet hours) and batched alerts: later.
