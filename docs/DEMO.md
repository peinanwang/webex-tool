# Demo script (about 7 minutes)

The story: "I was in a workshop all morning. Webex Assist tells me what happened, finds what I need, keeps the noise away, and answers people while I'm out. My messages stay on my laptop."
Each step names its use case ([USE_CASES.md](USE_CASES.md)) and what the AI sees: 🟢 nothing · 🟡 only my words · 🔴 matching messages.

**Two ways to run it**

- **Sandbox (safest, no Webex):** `python -m scripts.ui_sandbox`, open http://localhost:8765 (or `DESKTOP_NOTIFIER=electron python -m scripts.ui_sandbox` and `cd desktop && PORT=8765 npm start` for the desktop window). Rules, people and three weeks of messages are already there. Make messages arrive with `python -m scripts.ui_sandbox say …` in a second terminal.
- **Real Webex:** accounts A (you), B, C; see [VERIFY.md](VERIFY.md) for setup. Replace Erin / Bob / Carol below with B and C.

**Before the audience arrives:** set `OPENAI_API_KEY` (steps marked 🔴/🟡 need it; quick commands don't). Open the Chat tab. Have the second terminal ready.

| # | Use case | Do | Say |
|---|---|---|---|
| 1 | 1 Catch up 🔴 | Chat: `what happened in the last 3 hours?` | "One question instead of scrolling five spaces. The last line says exactly what went to the AI." |
| 2 | 3 Find 🟡 | Chat: `who talked about the tax app progress?` | "The AI only picked the words, in English and Chinese. The search ran on my laptop: nothing was sent." |
| 3 | 4 Answer 🔴 | Chat: `so what's the status of the release?` | "Now I asked for an answer, so only those messages went to the AI, with emails and numbers hidden." |
| 4 | 5 History 🟢 | Chat: `what did the Tax App space discuss two weeks ago?` | "The app only started three days ago. It fetched the rest from Webex, and keeps it one day." |
| 5 | 10 Waiting on me 🟢 | Chat: `/pending` | "Who's still waiting for me. No AI." |
| 6 | 6–7 Rules 🟢 | Rules tab: show the five rules. Terminal: `say carol "prod down for EU users" --space "Tax App"` (notification) then `say monitor "outage: disk 91%" --space "Tax App"` (nothing) | "I watch for outages, but I muted the bot that says it all day. The most specific rule wins: a person beats a keyword." |
| 7 | 8 Mute a space 🟢 | Terminal: `say dana "who took my stapler" --space Random --mention` | "Random is muted, even when someone @mentions me there." |
| 8 | 9 Auto-reply 🟡 | Chat: `I'm visiting a client until 6pm, tell people I'll reply tonight`. Terminal: `say erin "can you join the 3pm call?"` | "Webex has no auto-reply. This one answers as me, once per person, and stops at 6 by itself." (The sandbox terminal prints the reply.) |
| 9 | 11 Privacy 🟢 | Chat: `/privacy` | "HR never goes to the AI. Usage is capped: 20 requests an hour." |
| 10 | 2 One person 🔴 | Summaries tab → New summary → Last 7 days, person `bob` → Create → **Word** | "Before my 1:1 with Bob. Any summary downloads as a Word file." |
| 11 | 13 Guardrails 🟢 | Chat: `what's the weather in Paris?` | "It stays on task." |
| 12 | Desktop only | Open http://localhost:8000 in Chrome while the desktop app runs | "In a browser: 'opens in its own window'. The data is only visible in the app." (Real setup only; the sandbox isn't locked.) |

**If something fails:** every step marked 🟢 works without the AI. `/summary 3h`, `/search tax app`, `/pending`, `/rules`, `/autoreply 18:00 …` are the no-AI versions of steps 1, 2, 5, 6 and 8. If the network dies, use the sandbox.
