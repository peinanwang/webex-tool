# 2026-12-30 — Desktop app prototype

## Question

Can the D-12 direction (per-user desktop app, messages stored locally, AI through a remote LLM) be shown working quickly? And will local storage get too big over time?

## Concluded

- **Build an Electron shell around the existing Python app** (`desktop/`) instead of rewriting. The app spawns `python -m listener`, shows the same UI in a window, adds a tray icon, and shows alerts as native notifications. Decision D-16.
- **Alerts:** a new notifier mode, `DESKTOP_NOTIFIER=electron`, publishes a `desktop_alert` event on the existing SSE stream; Electron listens and shows the notification. No new API.
- **Storage is not a concern.** Measured ~0.8 KB per message; ~100 MB a year for a busy user. Added `RETENTION_DAYS` to cap it anyway. Concept note: [learn/local-storage-sizing.md](../learn/local-storage-sizing.md).

## Still open

- Packaging: bundle Python (PyInstaller sidecar) or port the backend to Node.
- Encrypted database (SQLCipher) with the key in the OS keychain.
- WebSocket (Webex JS SDK) instead of polling.
- Code signing and enterprise distribution.

## Next steps

1. Run `desktop/` against real accounts on macOS: login from the tray, alerts, focus toggle from the tray.
2. Decide the packaging route (above).
