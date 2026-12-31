# Building and shipping a desktop app

**TL;DR** — The common way today is to reuse web technology: a web UI inside a desktop window, plus a local backend. **Electron** bundles Chromium + Node.js (big, but runs any npm library); **Tauri** uses the OS's own web view + Rust (small, but no Node runtime). Shipping to a company also means **code signing**, **auto-update**, and distribution through IT's **software center / MDM**.

## Options

| | Electron | Tauri | Native (Swift / C# / Qt) |
|---|---|---|---|
| UI | HTML/CSS/JS (our React UI works as is) | HTML/CSS/JS | Platform UI toolkits |
| Backend language | Node.js | Rust | Swift / C# / C++ |
| App size | ~100+ MB (ships Chromium) | ~5–15 MB | Small |
| npm libraries (e.g. Webex JS SDK) | Yes, directly | Only in the web view, with limits | No |
| Examples | VS Code, Slack, Teams (classic), Webex parts | Newer, smaller apps | Most OS apps |

## Electron in 4 sentences

An Electron app has one **main process** (Node.js: windows, tray icon, notifications, file system, network) and one **renderer process** per window (a Chromium page: the UI). They talk through **IPC** (inter-process communication). A **preload script** exposes a small, safe API to the page; the page itself should not get full Node access (`contextIsolation: true`, `nodeIntegration: false`), because any injected script would then control the machine. Our React UI would be the renderer; the Webex SDK, database, and triage logic live in the main process (or a sidecar).

## Sidecar process

Instead of rewriting the Python backend, the desktop app can start it as a **child process** (a "sidecar") and talk to it over `localhost` HTTP or stdin/stdout. Python is bundled with tools like PyInstaller. Trade-off: faster to ship, but two runtimes to package and update.

## Code signing and notarization

The OS warns about (or blocks) apps from unknown publishers. You sign the app with a certificate:
- macOS: Apple Developer ID + **notarization** (Apple scans the app).
- Windows: Authenticode certificate; SmartScreen builds trust over time.

## Auto-update

Apps check a server for new versions and install them (`electron-updater`, Tauri updater). Updates must be signed too, or an attacker could ship a fake update.

## Enterprise distribution

Companies push software with **MDM / endpoint management** (e.g. Microsoft Intune, Jamf, SCCM) or a self-service "software center". IT usually needs: a signed installer, silent install options, a security review (what data it stores, where it connects), and the ability to configure it centrally (e.g. preset the integration's `client_id` or the LLM gateway URL).

## In this project

- Today: a FastAPI server (`listener/`) serving the React UI (`ui/`) on `localhost:8000`, started with `python -m listener`.
- Production direction (D-12): Electron wrapping the same UI; Webex JS SDK in the main process; the Python logic as a sidecar or ported to TypeScript.

## Go deeper

"Electron security checklist", "contextBridge preload", "Tauri vs Electron", "PyInstaller sidecar", "macOS notarization", "MSIX / pkg installers", "MDM app deployment".

## Update 2026-12-31: keeping a local web UI inside the app

A sidecar server on `localhost` can be opened by any browser on the machine, and any local program can call its API. Webex Assist's Electron app closes the browser door with a **per-start secret**: it generates a random token, passes it to the Python server as an environment variable (`APP_TOKEN`), and adds it as a header (`X-App-Token`) to every request its window makes, using `session.webRequest.onBeforeSendHeaders`. The server rejects requests without it. Because the window's requests carry it automatically, the React code doesn't change, and server-sent events and file downloads work too.

What it is not: protection against malware running as the same user (it could read the process environment). For that you'd need OS-level measures. Alternatives: a Unix socket or named pipe instead of TCP; Electron's custom protocol (`protocol.handle`) so there's no HTTP port at all; Tauri's IPC. See `listener/main.py` (`desktop_only`) and `desktop/main.js`.
