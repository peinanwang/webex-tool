# Sandboxes and fakes (沙盒与替身)

**TL;DR:** a sandbox here is **not** a separate machine or container. It's the real app, started in a special way: its data goes to a throw-away folder, its connection to the outside service is cut and replaced by a stand-in, and a small "back door" lets you inject test input. Everything in between is the real code.

## Three swaps make a sandbox

| Swap | Real app | Sandbox |
|---|---|---|
| **Where data lives** | `data/focus.db`, `data/outbox/`, `templates/` | A temp folder (deleted on exit), with a *copy* of the templates |
| **The outside service** | Webex API over HTTPS | Cut off: every Webex call fails with a clear error; some calls are replaced by a fake that prints what it would have sent |
| **Startup** | Login check, polling loop, scheduler | None of these; fake people, rules, and a day of messages are loaded instead |

Plus one **injection point**: an extra endpoint (`POST /sandbox/incoming`) that hands a made-up message to the same `process_message()` the poller uses.

## Words you'll meet

- **Fake / stub / mock** (替身): a stand-in for a real dependency. A *stub* returns canned answers; a *fake* is a simple working version (an in-memory store); a *mock* also checks how it was called. Tests here mostly use `monkeypatch` to swap a function for a fake.
- **Test double**: the umbrella term for all of the above.
- **Dependency injection**: designing code so the dependency can be swapped. Here it's done simply: one module (`shared/webex_client.py`) is the only door to Webex, so replacing its functions cuts Webex off everywhere.
- **Environment variables as switches**: the sandbox sets `DB_PATH`, `OUTBOX_DIR`, `TEMPLATES_DIR` *before* the app's config is imported, so the app reads the temp paths without any code change.

## Sandbox vs. other "fake environments"

| | What it isolates | Cost |
|---|---|---|
| In-process sandbox (this project) | Data + external service | Seconds to start; same Python |
| Virtual environment (`.venv`) | Python packages only | Not a sandbox for data at all |
| Docker container | Files, processes, network | Needs Docker; heavier |
| Staging environment | A full copy of production | Servers, accounts, money |

## In this project

- `scripts/ui_sandbox.py` (web UI on fake data, port 8765, `say` to inject messages).
- `tests/` use the same idea at a smaller scale: `tmp_db` points the database at a temp file; Webex and the LLM are replaced with `monkeypatch`.

## Go deeper

Test doubles (Martin Fowler, "Mocks Aren't Stubs"), dependency injection, hexagonal architecture / ports and adapters, contract testing.
