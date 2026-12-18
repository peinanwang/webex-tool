# Webex Focus — minimal version

The core idea of the full app in about 600 lines of plain Python, **standard library only** (no `pip install`). Use it to try the idea in five minutes, to learn how the pieces fit, or as a clean starting point to rebuild the full app step by step ([../docs/architecture.md](../docs/architecture.md) has the full design).

**What it does**
- Polls Webex every 2 seconds for new messages in all your spaces (outbound HTTPS only: no webhook, no ngrok, no bot).
- Triages each message: your rules → @mention of you → optional AI → Regular.
- **Focus mode**: while it's on, High priority messages make a desktop notification and a post in your "Webex Assistant" space. Turning it off posts a summary of what you missed.
- You control it by typing commands in the "Webex Assistant" space. With an AI key, you can also ask questions about today's messages.

**What it leaves out** (all in the full app): web UI, OAuth login with auto-refresh, natural-language rule changes (AI tool calling), topic rules, feedback/corrections, focus profile editing, end-of-day email, MCP server, Jinja templates.

## Setup (5 minutes)

Needs Python 3.11+.

1. **Assistant space.** In Webex, create a space named `Webex Assistant` with only you in it.
2. **Token.** Go to [developer.webex.com](https://developer.webex.com), log in, open *Getting started*, and copy your **personal access token** (valid ~12 hours).
3. **Config.** `cp mini/.env.example mini/.env` and paste the token into `WEBEX_TOKEN=`.
   Optional: an OpenAI-compatible `LLM_API_KEY` (and `LLM_BASE_URL`, `LLM_MODEL`), **or** a local model: `USE_LOCAL_LLM=true` with Ollama running (see [../docs/ollama.md](../docs/ollama.md)).
   On a corporate network: set `HTTPS_PROXY` and, if you see `CERTIFICATE_VERIFY_FAILED`, `SSL_CERT_FILE` (the corporate CA bundle).
4. **Run** from the repo root: `python -m mini`
   You should see: `Webex Focus (minimal) is running as <your name>. Focus is off. …`

## Try it

In the **Webex Assistant** space, type:

| Type | Expect |
|---|---|
| `/help` | 🤖 the command list |
| `/high keyword outage` | 🤖 Added rule #1 |
| `/focus on` | 🤖 Focus is on |
| (from another account) "big outage in prod" | 🔔 a post in the space **and** a desktop notification |
| (from another account) "lunch?" | nothing (held as Regular) |
| `/focus off` | 🤖 a summary that includes "lunch?" |
| `/summary all` | everything today |
| "what did Bob ask me?" | an AI answer (only with an AI key) |

The terminal logs each message with its category and reason, e.g. `[high] bob@… in Team: big outage (rule#1 keyword=outage)`.

## Commands

`/focus` · `/focus on` · `/focus off` · `/rules` · `/high <type> <value>` · `/regular <type> <value>` · `/delete <n>` · `/summary` · `/summary all` · `/help`

Rule types: `sender` (exact email), `space` (part of the space name), `keyword` (part of the text), `mention` (you're @mentioned; no value). High beats Regular; for ties the older rule wins. Rules always beat the @mention default and the AI, so `/regular space Social` silences @mentions there unless you add `/high mention`.

## Files

| File | Job | Full-app equivalent |
|---|---|---|
| `main.py` | Poll loop, `process_message()`, commands, summaries | `listener/poller.py`, `listener/pipeline.py`, `shared/agent.py` |
| `triage.py` | Rules, pure functions | `shared/rules.py` |
| `webex.py` | Webex REST calls; marks our own posts as seen | `shared/webex_client.py` |
| `store.py` | SQLite: `kv`, `messages`, `rules`, `seen` | `shared/db.py` |
| `llm.py` | Optional AI over OpenAI-compatible HTTP | `shared/llm.py`, `shared/triage_ai.py` |
| `notify.py` | Desktop notification (macOS `osascript`, Windows `win11toast`) | `shared/desktop_notify.py` |
| `net.py` | urllib JSON helper: proxy, CA bundle, 429 retry | (httpx in the full app) |
| `text.py` + `text.toml` | **All wording and AI prompts** (edit freely, no restart) | `templates/` |
| `config.py` + `.env` | Settings | `shared/config.py` |

Data lives in `mini/data/mini.db` (delete it to start fresh). Tests: `pytest tests/test_mini.py`.

## Things that will bite you

- **Token expired** after ~12 h → the app stops with a message; paste a new token and restart. (The full app uses an OAuth integration with a refresh token instead.)
- **Messages before the first start aren't imported.** After a restart, it catches up from where it stopped.
- **The app posts as you**, and Webex never notifies you about your own posts. That's why the desktop notification exists. Every post starts with "🤖/🔔 **Webex Assistant**" so you can tell it apart from what you typed.
- **No notification on macOS?** Allow notifications for "Script Editor" in System Settings → Notifications.
