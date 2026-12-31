# Webex Assist

A personal assistant for Webex that runs on your computer. It keeps a copy of your new Webex messages **on your laptop only** and lets you ask about them in plain words: "what happened in the last 3 hours?", "who talked about the tax app?", "what do I still need to answer?". Your rules decide who notifies you, who stays quiet, and who gets an automatic answer ("visiting a client until 6pm").

A personal proof of concept built on free Webex accounts (it started as a hackathon project called "Webex Focus").

- **What it's for, step by step**: [docs/USE_CASES.md](docs/USE_CASES.md) · **User guide**: [docs/USER_GUIDE.md](docs/USER_GUIDE.md) · **Demo script**: [docs/DEMO.md](docs/DEMO.md) · **Diagrams**: [docs/diagrams.md](docs/diagrams.md)
- **How it works**: [docs/architecture.md](docs/architecture.md) · **How rules decide**: [docs/rule-precedence.md](docs/rule-precedence.md) · **AI tools**: [docs/ai-tools.md](docs/ai-tools.md)
- **Set it up on another machine** (step by step, with an AI coding assistant): [docs/NEW_MACHINE.md](docs/NEW_MACHINE.md)
- **Check it with real accounts**: [docs/VERIFY.md](docs/VERIFY.md) · **Decisions**: [docs/decisions.md](docs/decisions.md) · **Roadmap**: [docs/PLAN.md](docs/PLAN.md)

## Try it in 1 minute (no Webex needed)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
(cd ui && npm install && npm run build)
python -m scripts.ui_sandbox            # → http://localhost:8765, a fake team with three weeks of messages
python -m scripts.ui_sandbox scenarios  # (second terminal) what to try
```

Set `OPENAI_API_KEY` first for the AI answers; the quick commands (`/summary 3h`, `/search tax app`, `/pending`, `/rules`, `/help`) work without it.

## Setup with your Webex account (once)

```bash
cp .env.example .env            # fill in the Webex integration and OPENAI_API_KEY
python -m scripts.login         # log in as yourself (your browser opens)
python -m scripts.reset_demo    # clean start: no rules (you create them by chatting)
(cd desktop && npm install)
```

## Run

```bash
cd desktop && npm start         # the desktop app: starts the local server, opens the window, tray icon
```

The window has **Chat**, **Summaries**, **Rules** and **Docs**. The app polls Webex, applies your rules, shows desktop notifications, sends your auto-replies, and answers your questions. The UI only opens in the app's window (D-25).

For development: `python -m listener` (http://localhost:8000, not locked), or `./dev.sh` / `./dev.sh sandbox` for the UI dev server with instant reload.

## What goes to the AI

🟢 Rules, notifications, auto-replies, search, `/pending` and every quick command: **no AI**, nothing leaves the computer.
🟡 Picking search words, writing a rule from a sentence: the AI sees **only your words**.
🔴 Summaries and written answers: **only the matching messages**, never from excluded spaces, with emails, phone numbers and long numbers hidden, at most 200, and the answer says what was sent. At most 20 AI requests an hour and 100 a day.

## Handy commands

| Command | What it does |
|---|---|
| `python -m shared.llm "say hi"` | Check the OpenAI key, model, and network |
| `python -m shared.desktop_notify "Test" "Hello"` | Check desktop notifications |
| `python -m scripts.ui_sandbox say erin "can you join the 3pm call?"` | Make a fake message arrive in the running sandbox |
| `python -m scripts.eval_assistant` | Which tools the AI picks for typical requests |
| `pytest` | Automated tests (no Webex or OpenAI needed) |

## Corporate network

- **Polling** (`LISTENER_MODE=polling`) is the default: no ngrok, outbound HTTPS only.
- Set `HTTPS_PROXY` / `SSL_CERT_FILE` in `.env` if needed (this applies to the LLM too).
- An OpenAI-compatible LLM gateway: set `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and `LLM_MODEL`.
