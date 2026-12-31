# Webex Assist — desktop app (prototype)

An Electron app around the existing Python app. Double-click-style experience instead of "run a server, open a browser":

- It **starts the local server for you** (`python -m listener`, as a child process) and stops it when you quit.
  If a server is already running on port 8000 (you started it in a terminal), it just uses that one.
- It shows the UI in its **own window** (Chat, Summaries, Rules, Docs). The UI only opens there: a normal browser on `localhost` gets a "403" page (see *Desktop only* below).
- A **tray / menu-bar icon** keeps it running when the window is closed: open the window, log in to Webex, show the server log, quit.
- **Alerts are native notifications from the app** (title "Webex Assist"). Clicking one opens that message in the window.
- If something's missing (UI not built, Python not found, not logged in), the window says what to do, with the server log underneath.

Everything stays on your computer: messages are stored in `data/focus.db` (SQLite) in the project folder. Only the AI calls (summaries, written answers, chat, and live triage if you turn it on) go to the LLM endpoint in `.env`.

## Run it

Do the normal setup first ([../README.md](../README.md): Python packages, `.env`, `python -m scripts.login`). Then:

```bash
# 1. Build the web UI once (and again after UI changes)
cd ui && npm install && npm run build && cd ..

# 2. Install and start the desktop app
cd desktop
npm install          # downloads Electron (~100 MB, once)
npm start
```

Python: the app uses `../.venv` if it exists, otherwise `python3` (`python` on Windows). To use another one:
`WEBEX_ASSIST_PYTHON=/path/to/python npm start`.

**macOS:** the first alert asks for permission. While running with `npm start`, notifications appear under the name "Electron" in System Settings → Notifications (a packaged app would have its own name).
**Windows:** works the same; the tray icon is in the notification area (click it to open the window).

### Try it without Webex

```bash
DESKTOP_NOTIFIER=electron python -m scripts.ui_sandbox          # fake data on port 8765
cd desktop && PORT=8765 npm start                               # the app uses the sandbox
python -m scripts.ui_sandbox say bob "prod is down" --mention   # → a native alert (an @mention notifies)
```

## How it works

```
Electron main process (main.js)
 ├─ spawns:  python -m listener   (env DESKTOP_NOTIFIER=electron, APP_TOKEN=<random each start>)
 ├─ window:  http://127.0.0.1:8000  (the React UI; every request gets the X-App-Token header)
 └─ listens: GET /api/events  (Server-Sent Events)
       desktop_alert  → native Notification (click → opens the window)
```

### Desktop only (D-20)

The CEO-level requirement is that private messages are only visible in the app. So at each start the app makes a random secret, passes it to the Python server as `APP_TOKEN`, and adds it as an `X-App-Token` header to every request its window makes (Electron's `session.webRequest.onBeforeSendHeaders`). The server rejects any request without it (`listener/main.py`, middleware `desktop_only`), so opening `http://localhost:8000` in Chrome shows "Webex Assist opens in its own window". `/health` stays open so the app can tell when the server is up.

Started from a terminal (`python -m listener`, no `APP_TOKEN`), nothing is locked: that's the developer mode, and the sandbox.

The only server change the app needed: `DESKTOP_NOTIFIER=electron` makes `shared/desktop_notify.py` publish a `desktop_alert` event instead of calling `osascript` / `win11toast`.

Labels are in [copy.json](copy.json). Server output is appended to `server.log` in Electron's user-data folder (tray → "Show server log").

## Storage

About **1 KB per stored message** (measured: 20,000 messages = 16 MB; Webex IDs are long). A busy user with 300 messages a day stores roughly 100 MB a year. To cap it, `RETENTION_DAYS` in `.env` (default `7`, D-23): older messages are deleted at startup and every hour. Rules, chat, and summaries are kept.

## Not in this prototype

Packaging into an installable `.app` / `.exe` (electron-builder), code signing, auto-update, bundling Python (today it uses the Python on your machine), encrypting the database, and receiving messages over WebSocket instead of polling. See decision D-12 and D-16 in [../docs/decisions.md](../docs/decisions.md).
