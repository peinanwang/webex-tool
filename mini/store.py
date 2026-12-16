"""SQLite storage in one small file (mini/data/mini.db), created on first use."""

import sqlite3
from contextlib import closing

from mini import config

SCHEMA = """
-- Small settings and state: focus on/off, polling cursors, your person id.
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- Every message from others (and your own outside the assistant space), with its triage result.
CREATE TABLE IF NOT EXISTS messages (
    id           TEXT PRIMARY KEY,
    room_title   TEXT,
    person_email TEXT,
    text         TEXT,
    created      TEXT NOT NULL,          -- Webex UTC time, e.g. 2026-12-17T14:03:00.000Z
    category     TEXT NOT NULL,          -- high | regular | self
    reason       TEXT NOT NULL           -- e.g. 'rule#2 keyword=tax', 'default:mention', 'ai: ...'
);
-- Your rules. value is empty for 'mention'.
CREATE TABLE IF NOT EXISTS rules (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    category   TEXT NOT NULL CHECK (category IN ('high', 'regular')),
    match_type TEXT NOT NULL CHECK (match_type IN ('sender', 'space', 'keyword', 'mention')),
    value      TEXT NOT NULL DEFAULT ''
);
-- Ids already handled: messages, your commands, and every post we made (so we skip them).
CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY);
"""


def _connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _run(sql: str, args: tuple = ()) -> list[dict]:
    # `with conn` commits on success; closing() then closes the connection.
    with closing(_connect()) as conn, conn:
        return [dict(row) for row in conn.execute(sql, args).fetchall()]


def kv_get(key: str, default: str = "") -> str:
    rows = _run("SELECT value FROM kv WHERE key = ?", (key,))
    return rows[0]["value"] if rows else default


def kv_set(key: str, value: str) -> None:
    _run("INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
         (key, value))


def is_seen(message_id: str) -> bool:
    return bool(_run("SELECT 1 FROM seen WHERE id = ?", (message_id,)))


def mark_seen(message_id: str) -> None:
    _run("INSERT OR IGNORE INTO seen (id) VALUES (?)", (message_id,))


def save_message(row: dict) -> None:
    _run("INSERT OR IGNORE INTO messages (id, room_title, person_email, text, created, category, reason) "
         "VALUES (:id, :room_title, :person_email, :text, :created, :category, :reason)", row)
    mark_seen(row["id"])


def messages_since(start: str, categories: tuple[str, ...]) -> list[dict]:
    marks = ",".join("?" for _ in categories)
    return _run(f"SELECT * FROM messages WHERE created >= ? AND category IN ({marks}) ORDER BY created",
                (start, *categories))


def list_rules() -> list[dict]:
    return _run("SELECT * FROM rules ORDER BY id")


def add_rule(category: str, match_type: str, value: str) -> dict:
    with closing(_connect()) as conn, conn:
        cur = conn.execute("INSERT INTO rules (category, match_type, value) VALUES (?, ?, ?)",
                           (category, match_type, value))
        return dict(conn.execute("SELECT * FROM rules WHERE id = ?", (cur.lastrowid,)).fetchone())


def delete_rule(rule_id: int) -> bool:
    with closing(_connect()) as conn, conn:
        return conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,)).rowcount > 0
