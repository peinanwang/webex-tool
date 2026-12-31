# Is SQLite enough when every user runs the app on their own computer?

**TL;DR:** yes. SQLite's known weakness is many users writing to *one* database on a server. A desktop app gives every user their *own* small file, which is exactly what SQLite is built for: web browsers, phone apps and many desktop chat clients keep their local data this way. Size and speed are not the issue. The production work is elsewhere: **encryption, where the file lives, upgrades between app versions, and packaging.**

## Why the usual worries don't apply here

| Worry | Why it's fine for a per-user desktop app |
|---|---|
| "SQLite doesn't scale" | 100,000 users = 100,000 separate small files, not one big database. Each file only ever serves one person. |
| Size | About 0.8 KB per message ([local-storage-sizing.md](local-storage-sizing.md)). 7 days for a busy user ≈ 2 MB; even 3 years ≈ 260 MB. SQLite handles files of many GB. |
| Speed | Inserting a message, a rule check, a full-text search (FTS5) over even a million messages: milliseconds. |
| Concurrency (并发) | Only this user's processes write (the local server, sometimes a script). WAL mode lets readers work while one writer writes; a 10 s busy timeout waits out short locks. |
| Reliability | SQLite is transactional (a crash mid-write leaves the old data intact). It is one of the most tested pieces of software in use. |

What would *not* work: one shared SQLite file on a network drive for a team, or a central server for all users. Both are outside this design (D-20).

## What production really needs

1. **Encryption at rest.** A SQLite file is readable by anyone who can copy it (backups, another program, a lost laptop that isn't fully encrypted). Use **SQLCipher** (encrypts the whole file, including the FTS5 index, which holds the words of every message) with the key in the OS keychain. Full-disk encryption (FileVault, BitLocker) is the baseline, not a replacement. See [data-on-device.md](data-on-device.md).
2. **Where the file lives.** Put it in the per-user, per-machine app folder (`~/Library/Application Support/<app>` on macOS, `%LOCALAPPDATA%\<app>` on Windows). **Never** in a folder synced by OneDrive / iCloud / Dropbox, a roaming profile, or a network share: syncing tools copy the file mid-write and network file systems break SQLite's locking (WAL mode needs a local disk). The POC keeps it in `data/focus.db` inside the project; production must move it (`DB_PATH`).
3. **Upgrades.** Every new app version may change tables, on 100,000 machines you can't touch. Migrations must run automatically at start, inside a transaction, and keep what can't be rebuilt (login tokens, rules). This project already does it this way (`shared/db.py`, `_migrate`). Test upgrades from every released version; decide what happens on a downgrade.
4. **Treat it as a cache.** Messages can always be fetched from Webex again, so if a file is ever damaged, the app can delete it and start over. Only rules and settings are the user's own work: offer an export, or later sync just those.
5. **Packaging.** Python's `sqlite3` uses whatever SQLite library it was built with; some builds lack FTS5 (the app falls back to a slower scan). A packaged app should bundle a known SQLite version (PyInstaller does; in Node, `better-sqlite3` includes FTS5; SQLCipher replaces it with its own build).
6. **Corporate laptops.** Antivirus / endpoint tools sometimes lock files while scanning: the busy timeout covers short locks. Retention (7 days) also limits what a legal hold or e-discovery request could find on a laptop (open question Q3 in [decisions.md](../decisions.md)).
7. **Several computers.** Each computer has its own file; nothing syncs. Rules set on the laptop won't appear on the desktop PC. Acceptable for now; settings sync (rules only, never messages) is a later choice.

## Would another database be better?

Not on a desktop. Server databases (PostgreSQL, MySQL) would have to be installed and run on every laptop. Embedded alternatives exist (DuckDB for analytics, LevelDB/RocksDB key-value stores, IndexedDB inside a browser), but none gives SQL + transactions + full-text search in one file the way SQLite does.

## Go deeper

"SQLite appropriate uses", "SQLite WAL mode network filesystem", "SQLCipher", "Electron safeStorage", "schema migrations desktop app".
