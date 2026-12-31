# Running Webex Assist on a new machine

How to take this repository to another computer (for example one behind a restricted corporate network) and get a working version, step by step, with an AI coding assistant (Claude Code or similar) doing the work. Everything needed is in this repository: code, decisions, architecture, diagrams, tests.

## 1. Get the code

```bash
git clone https://github.com/peinanwang/webex-tool.git    # branch main has everything
```

If `git` can't reach GitHub, download the ZIP from the repository page (Code → Download ZIP).

## 2. What the assistant should read first

1. `CLAUDE.md` (loaded automatically by Claude Code): how the code is built, Webex facts, conventions.
2. `docs/README.md`, then `docs/decisions.md` (what's decided, D-1 … D-26, and open questions).
3. `docs/architecture.md` (the whole system; enough to rebuild it) and `docs/diagrams.md` (pictures).
4. `docs/USE_CASES.md` (what it must do, with a test for each) and `docs/VERIFY.md` (checks with real accounts).

A prompt to start with:

> Read CLAUDE.md, docs/README.md, docs/decisions.md, docs/architecture.md and docs/NEW_MACHINE.md. Then take me through the steps in docs/NEW_MACHINE.md section 3, one at a time. After each step, tell me what to check. Don't change the design; if something doesn't work on this machine, find the smallest fix (configuration first, code last) and write down what you changed and why in docs/discussions/.

## 3. Steps, each with a check

Go in order; each step only needs the ones above it. Stop at the first one that fails and fix it there.

| # | Step | Command | It works when |
|---|---|---|---|
| 1 | Python 3.11+ and packages | `python3 -m venv .venv && source .venv/bin/activate` (Windows: `.venv\Scripts\activate`) then `pip install -r requirements.txt` | No errors |
| 2 | Automated tests (no Webex, no AI) | `pytest` | All pass |
| 3 | The UI | `cd ui && npm install && npm run build` | `ui/dist/` exists |
| 4 | Sandbox: the real app on fake data | `python -m scripts.ui_sandbox`, open http://localhost:8765 | Chat, Summaries, Rules, Docs show; `/summary 3h`, `/search tax app`, `/pending` answer |
| 5 | The LLM | Set `OPENAI_API_KEY` (+ `OPENAI_BASE_URL`, `LLM_MODEL` for a gateway) in `.env`; `python -m shared.llm "say hi"` | A reply. Then in the sandbox: "what happened in the last 3 hours?" |
| 6 | AI tool choice on this model | `python -m scripts.eval_assistant` | Most phrases pick the expected tool (a weaker model may miss some; quick commands still work) |
| 7 | Desktop notifications | `python -m shared.desktop_notify "Test" "Hello"` | A notification appears |
| 8 | Webex login | Create a Webex integration (`docs/phases/phase-0-setup.md`), fill `WEBEX_CLIENT_ID` / `_SECRET` in `.env`, then `python -m scripts.login` | "Logged in as …" |
| 9 | The listener with real messages | `python -m listener`, open http://localhost:8000; have someone message you | The message appears; a Notify rule gives a notification |
| 10 | The desktop app | `cd desktop && npm install && npm start` | The window opens; a browser on localhost gets "only in the app" |
| 11 | Real-account checks | `docs/VERIFY.md`, section by section | Each check as described |

## 4. What usually breaks on a restricted network, and the fix

| Symptom | Fix (configuration, no code change) |
|---|---|
| `pip install` fails to connect | `pip install --proxy http://proxy:port -r requirements.txt`, or set `HTTPS_PROXY` in the shell; an internal package mirror: `pip install -i <mirror-url> …` |
| `CERTIFICATE_VERIFY_FAILED` (Python, Webex or LLM calls) | TLS inspection: point `SSL_CERT_FILE` (in `.env` and the shell) at the corporate CA bundle; for pip also `pip config set global.cert <bundle>` |
| `npm install` fails (proxy / certificate) | `npm config set proxy …` and `https-proxy …`; `npm config set cafile <bundle>` or `NODE_EXTRA_CA_CERTS=<bundle>`; an internal registry: `npm config set registry <url>` |
| Electron download blocked during `npm install` in `desktop/` | Set `ELECTRON_MIRROR` to an allowed mirror, or skip the desktop app: steps 1–9 work without it (`python -m listener` in a browser) |
| No Node at all | Build `ui/dist` on another machine and copy it over (the listener serves it; no Node needed to run), and skip step 10 (`python -m listener` in a browser instead) |
| LLM calls refused or a different model | `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `LLM_MODEL` in `.env`. Everything marked 🟢 works with no LLM at all |
| Webex login page can't redirect back | The integration's redirect URI must be exactly `WEBEX_REDIRECT_URI` (`http://localhost:8000/oauth/callback`); or use `python -m scripts.login --paste` |
| Notifications don't appear (macOS) | System Settings → Notifications → allow "Script Editor" (osascript). Windows: `win11toast` is installed by requirements |
| The desktop app can't find Python | Set `WEBEX_ASSIST_PYTHON` to the venv's python (`.venv/bin/python`, Windows `.venv\Scripts\python.exe`) |

Webex itself: no bot, no webhooks needed. Polling over outbound HTTPS is the default and the only thing required (see the Webex facts in `CLAUDE.md`).

## 5. Writing down what you learn

Anything learned on the new machine goes back into the docs (see `docs/README.md`, "What to document"): a fix → the table above; a decision → `docs/decisions.md`; a Webex surprise → the Webex facts in `CLAUDE.md`. Keep the public-content rules in `docs/README.md` (no organization names, hostnames, or real people).
