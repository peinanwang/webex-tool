# Docs: start here

This folder is the project's memory. Sessions happen on different surfaces (Claude Code on the phone, the desktop, the web, the VS Code extension), and none of them remembers the others. **Anything that should survive a session must be written here.**

## Read first (every session)

1. `CLAUDE.md` (repo root): how the code is built and the rules for working on it. Loaded automatically.
2. [`decisions.md`](decisions.md): what has been decided and why, plus the **open questions**. Read this before proposing a direction, so you don't re-open a settled question.
3. The newest file in [`discussions/`](discussions/): where the last conversation stopped and what comes next.

Then read only what the task needs:

| Need | Read |
|---|---|
| How the system works / rebuild it elsewhere | [`architecture.md`](architecture.md) |
| Phases, status, status log | [`PLAN.md`](PLAN.md) and [`phases/`](phases/) |
| **Rule actions and precedence** (who gets notified, mute, auto-reply) | [`rule-precedence.md`](rule-precedence.md) |
| The AI assistant's tools | [`ai-tools.md`](ai-tools.md) |
| The web UI | [`ui.md`](ui.md) |
| Hands-on checks with real accounts | [`VERIFY.md`](VERIFY.md), demo script in [`DEMO.md`](DEMO.md) |
| Concepts explained (networking, OAuth, desktop apps, search, …) | [`learn/`](learn/) |
| The smallest working version (start here to rebuild) | [`../mini/README.md`](../mini/README.md) |
| The desktop app prototype (Electron) | [`../desktop/README.md`](../desktop/README.md) |

## Folder map

```
docs/
├── README.md          ← this file: reading order + documentation rules
├── architecture.md    ← the whole system in one file (enough to rebuild it)
├── decisions.md       ← decision log (numbered, dated) + open questions
├── rule-precedence.md ← rule actions + precedence (D-21): read before touching triage
├── discussions/       ← one file per working session that discussed direction
│   └── YYYY-MM-DD-topic.md
├── learn/             ← concept notes for the owner's own learning
│   ├── README.md      ← index of notes
│   └── <topic>.md
├── PLAN.md            ← roadmap, phases, status log
├── phases/            ← detail for each phase
├── ai-tools.md · ui.md · VERIFY.md · DEMO.md · webex-mcp-analysis.md
└── archive/           ← superseded docs (don't update)
```

## What to document, and where

Update docs **in the same session** as the change, before the final commit. Small and current beats long and stale.

| When this happens in a session | Write it here |
|---|---|
| A direction, design, or product question was **discussed** (even with no code) | A new `discussions/YYYY-MM-DD-<topic>.md`, or append to today's file. Record: the question, the options considered, what was concluded, what's still open, next steps |
| Something was **decided** (or a decision changed) | A new numbered entry in `decisions.md` (never rewrite an old one; mark it *Superseded by D-n* instead). Also a dated line in the `PLAN.md` status log if it affects the plan |
| A question came up that **nobody could answer yet** | The *Open questions* list in `decisions.md`. Remove it (and link the decision) once answered |
| The **architecture** changed (new process, table, data flow, external API, config key) | `architecture.md`, in the matching section |
| A **phase** finished or its scope changed | `PLAN.md` checkbox + status log line, and the phase file |
| A **concept** was explained that the owner may not know (a protocol, a pattern, a tool, a trade-off) | A note in `learn/` (new file or a new section in an existing one) and a line in `learn/README.md` |
| A **Webex fact** was learned the hard way | The *Webex facts* section of `CLAUDE.md` |

How to write:

- **English**, plain words, short sentences. Key terms may also be given in Chinese in brackets, e.g. "polling (轮询)".
- Lead with the conclusion, then the reasons.
- Link instead of repeating: one fact lives in one place.
- Dates are absolute (`2026-12-16`), never "today" or "last week".

## Rules for public content

This is a **public repository**: a personal proof-of-concept of an AI add-on for Webex, built and tested on free personal Webex accounts.

- **Hard rule: never name the employer** (or any client or real organization) — not in files, code comments, commit messages, or branch names — and never include real people's names, emails, or internal hostnames. Before committing, check: `git grep -niI "<name>"` and the commit message.
- Saying the project started at a hackathon is fine.
- Don't describe where or by whom the project might be used or deployed. Write about deployment in generic terms ("a restricted corporate network", "an enterprise with ~100k users", "an OpenAI-compatible LLM gateway").
- Screenshots and data from real workspaces never go into the repo.
- If the user pastes material that contains such details, summarize it in neutral terms before writing it down.
