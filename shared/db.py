"""SQLite access for the local server (listener) and the scripts.

Scripts may open the same file while the server runs. WAL mode lets readers read while one writer writes.
Each function opens its own short-lived connection, which keeps things simple and thread-safe
(FastAPI may run our code on different threads).

Run `python -m shared.db` to create the database (or upgrade an older one) and list its tables.
"""

import json
import sqlite3

from shared.config import DB_PATH, DIGESTS_DIR
from shared.timeutil import now_webex_utc

# Each table is its own string so a migration can create a fresh copy of one table.
KV_TABLE = """
-- Small key/value store: OAuth tokens, A's personId, webhook id, polling cursors,
-- focus profile, excluded spaces, AI usage counters, chat topic, Webex Assistant space id.
CREATE TABLE IF NOT EXISTS kv (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

MESSAGES_TABLE = """
-- Every message the listener sees (except the Webex Assistant space, which is chat_messages).
-- `category` + `reason` explain what happened to it.
-- Times are Webex ISO-8601 UTC strings (e.g. 2026-10-21T14:03:00.000Z), so string
-- comparison works for time-range queries.
CREATE TABLE IF NOT EXISTS messages (
    id           TEXT PRIMARY KEY,          -- Webex message id (also our dedupe key)
    room_id      TEXT NOT NULL,
    room_title   TEXT,
    room_type    TEXT,                      -- 'direct' (1:1) or 'group'
    person_id    TEXT,
    person_email TEXT,
    person_name  TEXT,
    text         TEXT,
    created      TEXT NOT NULL,             -- when it was sent (from Webex)
    mentioned_me INTEGER NOT NULL DEFAULT 0,
    category     TEXT NOT NULL CHECK (category IN ('high', 'regular', 'self')),
    reason       TEXT NOT NULL,             -- e.g. 'rule#3 sender=b@...', 'default:mention', 'ai: ...'
    decided_by   TEXT NOT NULL CHECK (decided_by IN ('rule', 'default', 'ai', 'self')),
    focus_on     INTEGER NOT NULL DEFAULT 0, -- legacy (focus mode was removed, D-22); always 0 now
    notified_at  TEXT,                      -- when A was notified (category 'high' = a rule said notify)
    feedback     TEXT CHECK (feedback IN ('correct', 'should_be_high', 'should_be_regular')),
    feedback_at  TEXT,
    logged_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    source       TEXT NOT NULL DEFAULT 'live' -- 'live' (seen as it arrived) or 'fetched' (pulled on demand, D-23)
);
"""

RULES_TABLE = """
-- A's rules. `value` is empty for match_type 'mention'. 'topic' rules are judged by AI triage.
CREATE TABLE IF NOT EXISTS rules (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    category   TEXT NOT NULL CHECK (category IN ('high', 'regular')),
    match_type TEXT NOT NULL CHECK (match_type IN ('sender', 'space', 'keyword', 'mention', 'topic')),
    value      TEXT NOT NULL DEFAULT '',
    enabled    INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    label      TEXT NOT NULL DEFAULT '',  -- readable name for a many-keyword rule (topic, profile group)
    source     TEXT NOT NULL DEFAULT ''   -- '' = made by the user; 'profile' = from the focus profile
);
"""

OTHER_TABLES = """
-- One row per "focus on → focus off" stretch. ended_at is NULL while the session is running.
-- Times are Webex-style UTC strings, like messages.created, so they compare directly.
CREATE TABLE IF NOT EXISTS focus_sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    ended_at   TEXT,
    summary_id INTEGER
);

-- Ids of messages we posted as A (integration). The pipeline skips them: without this, polling
-- would read our own replies in the Webex Assistant space as A's chat input (a loop).
CREATE TABLE IF NOT EXISTS app_posts (
    webex_message_id TEXT PRIMARY KEY,
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- The conversation with the assistant: one thread, shown in the Webex Assistant space and the UI.
-- role: 'user' (A), 'assistant' (the AI's replies), 'notice' (automatic posts: alerts, summaries).
CREATE TABLE IF NOT EXISTS chat_messages (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    role             TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'notice')),
    text             TEXT NOT NULL,
    source           TEXT NOT NULL CHECK (source IN ('webex', 'ui', 'system')),
    webex_message_id TEXT,
    cards_json       TEXT,                  -- structured tool results the UI renders as cards
    created_at       TEXT NOT NULL,
    topic_id         INTEGER,               -- chat topic (D-23): what the AI remembers, the sidebar groups
    ai_text          TEXT                   -- what later AI questions see instead of text; NULL = text (D-28)
);

-- Chat topics: a "New chat", or a new one after TOPIC_MAX_TURNS follow-ups / TOPIC_MAX_MINUTES.
CREATE TABLE IF NOT EXISTS chat_topics (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL DEFAULT '',     -- the first question, shortened
    started_at TEXT NOT NULL,
    ai_turns   INTEGER NOT NULL DEFAULT 0     -- questions answered by the AI in this topic
);

-- Saved summaries. data_json = what the AI returned; markdown = after the template.
CREATE TABLE IF NOT EXISTS summaries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL CHECK (kind IN ('on_demand', 'focus_session', 'end_of_day')),
    period_start TEXT NOT NULL,
    period_end   TEXT NOT NULL,
    scope        TEXT NOT NULL CHECK (scope IN ('held', 'all')),
    data_json    TEXT,
    markdown     TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    delivered_at TEXT,                      -- when it was "emailed" (written to the outbox)
    delivered_to TEXT,                      -- outbox file path for now
    filters      TEXT NOT NULL DEFAULT ''   -- JSON {"sender": ..., "space": ...} when narrowed (D-23)
);

-- Auto-replies A set up: when a message matches, the app answers it as A (see shared/auto_reply.py).
-- match_type 'direct_or_mention' = a 1:1 message or an @mention of A (the usual "I'm away" case).
CREATE TABLE IF NOT EXISTS auto_replies (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    match_type TEXT NOT NULL CHECK (match_type IN ('direct_or_mention', 'sender', 'space', 'keyword')),
    value      TEXT NOT NULL DEFAULT '',
    reply      TEXT NOT NULL,
    focus_only INTEGER NOT NULL DEFAULT 0,   -- legacy (focus mode was removed, D-22); ignored
    enabled    INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    until      TEXT NOT NULL DEFAULT ''      -- Webex UTC time it stops by itself; '' = no end (D-22)
);

-- Every auto-reply sent: used for the cooldown (one per person per space every few hours).
CREATE TABLE IF NOT EXISTS auto_reply_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    auto_reply_id INTEGER NOT NULL,
    room_id       TEXT NOT NULL,
    person_email  TEXT NOT NULL,
    message_id    TEXT NOT NULL,           -- the message we answered
    sent_at       TEXT NOT NULL            -- Webex-style UTC, like messages.created
);

CREATE INDEX IF NOT EXISTS idx_messages_created ON messages (created);
"""

SCHEMA = KV_TABLE + MESSAGES_TABLE + RULES_TABLE + OTHER_TABLES

# --- migrations ---
# Each runs inside one transaction (BEGIN ... COMMIT), so a failure leaves the old tables untouched.
# Pattern: rename the old table, create the current version, copy rows (converting values), drop
# the old one. The index is recreated afterwards by SCHEMA. `kv` (login tokens) is never touched.

MIGRATE_MESSAGES_V1 = f"""
DROP INDEX IF EXISTS idx_messages_created;
ALTER TABLE messages RENAME TO messages_v1;
{MESSAGES_TABLE}
INSERT INTO messages (id, room_id, room_title, room_type, person_id, person_email, text, created,
                      mentioned_me, category, reason, decided_by, notified_at, logged_at)
SELECT id, room_id, room_title, room_type, person_id, person_email, text, created, mentioned_me,
       CASE status WHEN 'notify' THEN 'high' WHEN 'self' THEN 'self' ELSE 'regular' END,
       reason,
       CASE WHEN status = 'self' THEN 'self' WHEN reason LIKE 'default%' THEN 'default' ELSE 'rule' END,
       relayed_at, logged_at
FROM messages_v1;
DROP TABLE messages_v1;
"""


def _rebuild_rules(category_expr: str) -> str:
    # Keep the ids: stored message reasons like 'rule#3 ...' refer to them.
    return f"""
ALTER TABLE rules RENAME TO rules_old;
{RULES_TABLE}
INSERT INTO rules (id, category, match_type, value, enabled, created_at)
SELECT id, {category_expr}, match_type, value, enabled, created_at FROM rules_old;
DROP TABLE rules_old;
"""


# Columns added after a table first shipped: (table, column, definition).
ADDED_COLUMNS = [
    ("messages", "person_name", "TEXT"),
    # label: a readable name for a keyword rule with many alternatives (a topic, a profile group).
    # source: '' = made by the user; 'profile' = proposed from the focus profile (replaced together).
    ("rules", "label", "TEXT NOT NULL DEFAULT ''"),
    ("rules", "source", "TEXT NOT NULL DEFAULT ''"),
    ("messages", "source", "TEXT NOT NULL DEFAULT 'live'"),
    ("auto_replies", "until", "TEXT NOT NULL DEFAULT ''"),
    ("summaries", "filters", "TEXT NOT NULL DEFAULT ''"),
    ("chat_messages", "topic_id", "INTEGER"),
    ("chat_messages", "ai_text", "TEXT"),
]


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # timeout: if the other process is mid-write, wait up to 10s instead of failing right away.
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["text"]
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


# --- full-text index for search (D-26) ---
# FTS5 is SQLite's built-in full-text search. messages_fts is an index over messages.text: it stores
# no copy of the text ("external content"), only which words appear in which row (by rowid).
# - tokenizer 'porter unicode61 remove_diacritics 2': split on spaces/punctuation, lower-case, drop
#   accents (é → e, so French words match without accents), and reduce English words to their stem
#   (release / released / releasing → releas), so any form finds the others.
# - the triggers keep the index in step with the table on insert, delete and text change.
# - init_db() rebuilds it at every start: a few thousand messages take milliseconds, and it repairs
#   the index after anything that changed rowids behind its back (a table migration, a VACUUM).
FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    text, content='messages', content_rowid='rowid',
    tokenize='porter unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS messages_fts_insert AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, text) VALUES (new.rowid, new.text);
END;
CREATE TRIGGER IF NOT EXISTS messages_fts_delete AFTER DELETE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
END;
CREATE TRIGGER IF NOT EXISTS messages_fts_update AFTER UPDATE OF text ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
    INSERT INTO messages_fts(rowid, text) VALUES (new.rowid, new.text);
END;
INSERT INTO messages_fts(messages_fts) VALUES ('rebuild');
"""
HAS_FTS = True  # False if this SQLite was built without FTS5; search then falls back to LIKE


def _setup_fts(conn: sqlite3.Connection) -> None:
    global HAS_FTS
    try:
        conn.executescript(FTS_SCHEMA)
        HAS_FTS = True
    except sqlite3.OperationalError as e:  # "no such module: fts5"
        HAS_FTS = False
        from shared.log import log
        log(f"full-text search unavailable ({e}); search uses a slower scan")


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def _table_sql(conn: sqlite3.Connection, table: str) -> str:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
    return row["sql"] if row else ""


def _migrate(conn: sqlite3.Connection) -> list[str]:
    """Upgrade older tables in place. Returns what was converted."""
    steps = {}
    if "status" in _columns(conn, "messages"):
        steps["messages"] = MIGRATE_MESSAGES_V1
    rules_sql = _table_sql(conn, "rules")
    if "action" in _columns(conn, "rules"):
        steps["rules"] = _rebuild_rules("CASE action WHEN 'notify' THEN 'high' ELSE 'regular' END")
    elif rules_sql and "'topic'" not in rules_sql:
        steps["rules"] = _rebuild_rules("category")  # early v2 table: allow the new 'topic' match type
    if steps:
        conn.executescript("BEGIN;\n" + "\n".join(steps.values()) + "\nCOMMIT;")
    for table, column, definition in ADDED_COLUMNS:
        existing = _columns(conn, table)
        if existing and column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    return list(steps)


def init_db() -> list[str]:
    """Create missing tables, upgrading older tables first. Returns the names of migrated tables.

    Never prints (it logs to stderr if it has to).
    """
    DIGESTS_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        migrated = _migrate(conn)
        conn.executescript(SCHEMA)
        _setup_fts(conn)
    return migrated


# --- kv helpers ---

def kv_get(key: str, default: str | None = None) -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def kv_set(key: str, value: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO kv (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP",
            (key, value),
        )


def kv_delete_prefix(prefix: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM kv WHERE key LIKE ?", (prefix + "%",))


# --- messages ---

CATEGORIES = ("high", "regular")          # what triage (rules, defaults, AI) can decide
MESSAGE_CATEGORIES = CATEGORIES + ("self",)
FEEDBACK_LABELS = ("correct", "should_be_high", "should_be_regular")

MESSAGE_COLUMNS = (
    "id", "room_id", "room_title", "room_type", "person_id", "person_email", "person_name",
    "text", "created", "mentioned_me", "category", "reason", "decided_by", "focus_on", "source",
)


def message_exists(message_id: str) -> bool:
    with connect() as conn:
        return conn.execute("SELECT 1 FROM messages WHERE id = ?", (message_id,)).fetchone() is not None


def delete_messages_before(created_utc: str) -> int:
    """Retention: delete messages sent before this Webex UTC time. Returns how many went.
    (SQLite reuses the freed space for new rows; the file itself only shrinks with VACUUM.)"""
    with connect() as conn:
        return conn.execute("DELETE FROM messages WHERE created < ?", (created_utc,)).rowcount


def delete_fetched_before(logged_utc: str) -> int:
    """Messages fetched on demand (source='fetched') expire FETCHED_TTL_HOURS after they were stored."""
    cutoff = logged_utc.replace("T", " ")[:19]  # logged_at uses SQLite's 'YYYY-MM-DD HH:MM:SS' (UTC)
    with connect() as conn:
        return conn.execute("DELETE FROM messages WHERE source = 'fetched' AND logged_at < ?", (cutoff,)).rowcount


def insert_message(row: dict) -> bool:
    """Store a message. Returns False if it was already stored (duplicate delivery)."""
    placeholders = ", ".join("?" for _ in MESSAGE_COLUMNS)
    with connect() as conn:
        cur = conn.execute(
            f"INSERT OR IGNORE INTO messages ({', '.join(MESSAGE_COLUMNS)}) VALUES ({placeholders})",
            tuple(row.get(c, "live" if c == "source" else None) for c in MESSAGE_COLUMNS),
        )
    return cur.rowcount == 1


def get_message(message_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return dict(row) if row else None


def mark_notified(message_id: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE messages SET notified_at = CURRENT_TIMESTAMP WHERE id = ?", (message_id,))


def set_feedback(message_id: str, label: str) -> dict | None:
    """Record A's verdict on a message's category. Returns the updated row, or None if no such message.

    'should_be_high' on a message that is already high just means "correct", so it's stored that way;
    that keeps the accuracy numbers honest.
    """
    if label not in FEEDBACK_LABELS:
        raise ValueError(f"label must be one of {FEEDBACK_LABELS}, got {label!r}")
    row = get_message(message_id)
    if not row:
        return None
    if label == f"should_be_{row['category']}":
        label = "correct"
    with connect() as conn:
        conn.execute("UPDATE messages SET feedback = ?, feedback_at = CURRENT_TIMESTAMP WHERE id = ?",
                     (label, message_id))
    return get_message(message_id)


def query_messages(categories: list[str] | None = None, sender: str | None = None, space: str | None = None,
                   start_utc: str | None = None, end_utc: str | None = None, contains: str | None = None,
                   needs_review: bool = False, limit: int = 50, newest_first: bool = True) -> list[dict]:
    """Flexible message search. sender/space/contains match partially, ignoring case.

    sender matches the email or the display name. needs_review = AI-decided and not reviewed yet.
    """
    where, params = [], []
    if categories:
        where.append(f"category IN ({', '.join('?' for _ in categories)})")
        params += categories
    if sender:
        where.append("(person_email LIKE ? OR person_name LIKE ?)")
        params += [f"%{sender}%", f"%{sender}%"]
    if space:
        where.append("room_title LIKE ?")
        params.append(f"%{space}%")
    if contains:
        where.append("text LIKE ?")
        params.append(f"%{contains}%")
    if start_utc:
        where.append("created >= ?")
        params.append(start_utc)
    if end_utc:
        where.append("created < ?")
        params.append(end_utc)
    if needs_review:
        where.append("decided_by = 'ai' AND feedback IS NULL")
    sql = "SELECT * FROM messages"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY created {'DESC' if newest_first else 'ASC'} LIMIT ?"
    params.append(limit)
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def fts_query(terms: list[str]) -> str:
    """'tax app', 'release' → '"tax app" OR "release"'. Each term is quoted, so it's a phrase (words in
    this order) and characters like - : * ( ) in it are just text, not FTS5 query syntax."""
    return " OR ".join('"' + t.replace('"', " ") + '"' for t in terms if t.strip())


def search_messages_fts(terms: list[str], start_utc: str | None = None, end_utc: str | None = None,
                        sender: str = "", space: str = "", limit: int = 20) -> tuple[list[dict], int]:
    """Messages containing any of these terms, best first, with the terms each one matched.
    Returns (rows, how many matched in total).

    Ranking (simple on purpose): 1. how many of the terms a message contains, 2. BM25 (rarer words and
    shorter messages score better), 3. newest. So "tax app release slips" beats a message that only
    says "taxation", even though "taxation" is a rarer word.
    """
    query = fts_query(terms)
    if not query:
        return [], 0
    where, params = ["messages_fts MATCH ?"], [query]
    for clause, value in (("m.created >= ?", start_utc), ("m.created < ?", end_utc),
                          ("(m.person_email LIKE ? OR m.person_name LIKE ?)", sender), ("m.room_title LIKE ?", space)):
        if value:
            where.append(clause)
            params += [value] if "created" in clause else [f"%{value}%"] * clause.count("?")
    with connect() as conn:
        # All matches with their BM25 score (lower = better). A user has thousands of messages, not millions.
        rows = [dict(r) for r in conn.execute(
            "SELECT m.*, m.rowid AS _rowid, bm25(messages_fts) AS _score "
            "FROM messages_fts JOIN messages m ON m.rowid = messages_fts.rowid "
            f"WHERE {' AND '.join(where)} LIMIT 5000", params)]
        # Which terms each message contains: one index lookup per term. Uses the index, so "release"
        # also counts a message that says "released".
        has: dict[str, set[int]] = {
            term: {r[0] for r in conn.execute("SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?",
                                              [fts_query([term])])}
            for term in terms}
    for r in rows:
        r["matched"] = [t for t in terms if r["_rowid"] in has[t]]
    rows.sort(key=lambda r: r["created"], reverse=True)                  # 3. newest
    rows.sort(key=lambda r: (-len(r["matched"]), r["_score"]))          # 1. more terms, 2. BM25 (stable sort)
    for r in rows:
        del r["_rowid"], r["_score"]
    return rows[:limit], len(rows)


def query_messages_any(terms: list[str], start_utc: str | None = None, end_utc: str | None = None,
                       sender: str = "", space: str = "", limit: int = 5000) -> list[dict]:
    """Messages containing any of these words (case-insensitive substring), newest first. Search uses
    this only when SQLite has no FTS5."""
    where = ["(" + " OR ".join("LOWER(text) LIKE ?" for _ in terms) + ")"]
    params: list = [f"%{t.lower()}%" for t in terms]
    for clause, value in (("created >= ?", start_utc), ("created < ?", end_utc),
                          ("(person_email LIKE ? OR person_name LIKE ?)", sender), ("room_title LIKE ?", space)):
        if value:
            where.append(clause)
            params += [value] if clause.startswith("created") else [f"%{value}%"] * clause.count("?")
    sql = f"SELECT * FROM messages WHERE {' AND '.join(where)} ORDER BY created DESC LIMIT ?"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params + [limit])]


def pending_replies(start_utc: str, limit: int = 30) -> list[dict]:
    """1:1 messages and @mentions from others that A hasn't answered: no message from A in the same space
    after it. Auto-replies (🤖) and A's own messages don't count as answers or as questions."""
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM messages m WHERE m.category != 'self' AND m.created >= ? "
            "AND (m.room_type = 'direct' OR m.mentioned_me = 1) AND m.text NOT LIKE '🤖%' "
            "AND NOT EXISTS (SELECT 1 FROM messages s WHERE s.room_id = m.room_id AND s.category = 'self' "
            "                AND s.created > m.created AND s.text NOT LIKE '🤖%') "
            "ORDER BY m.created DESC LIMIT ?", (start_utc, limit))]


def count_by_category(start_utc: str, end_utc: str) -> dict[str, int]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT category, COUNT(*) AS n FROM messages WHERE created >= ? AND created < ? GROUP BY category",
            (start_utc, end_utc),
        )
        counts = {r["category"]: r["n"] for r in rows}
    return {c: counts.get(c, 0) for c in MESSAGE_CATEGORIES}


def triage_stats(start_utc: str, end_utc: str) -> dict:
    """Counts plus accuracy from A's feedback (excluding A's own messages)."""
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT category, decided_by, feedback FROM messages "
            "WHERE created >= ? AND created < ? AND category != 'self'", (start_utc, end_utc))]

    def accuracy(subset: list[dict]) -> dict:
        reviewed = [r for r in subset if r["feedback"]]
        correct = sum(r["feedback"] == "correct" for r in reviewed)
        return {"reviewed": len(reviewed), "correct": correct,
                "accuracy": round(100 * correct / len(reviewed)) if reviewed else None}

    return {
        "total": len(rows),
        "high": sum(r["category"] == "high" for r in rows),
        "regular": sum(r["category"] == "regular" for r in rows),
        "needs_review": sum(r["decided_by"] == "ai" and not r["feedback"] for r in rows),
        "overall": accuracy(rows),
        "rules": accuracy([r for r in rows if r["decided_by"] == "rule"]),
        "defaults": accuracy([r for r in rows if r["decided_by"] == "default"]),
        "ai": accuracy([r for r in rows if r["decided_by"] == "ai"]),
    }


def labeled_examples(limit: int = 10) -> list[dict]:
    """Messages A has reviewed, newest first, with the right answer in `label` (for AI triage examples)."""
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM messages WHERE feedback IS NOT NULL AND category != 'self' "
            "ORDER BY feedback_at DESC LIMIT ?", (limit,))]
    for r in rows:
        r["label"] = r["category"] if r["feedback"] == "correct" else r["feedback"].removeprefix("should_be_")
    return rows


def count_feedback() -> int:
    """How many messages A has reviewed (the AI learns from these)."""
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM messages WHERE feedback IS NOT NULL").fetchone()["n"]


def known_contacts(query: str, limit: int = 5) -> list[dict]:
    """People who have messaged A, matching a partial name or email."""
    like = f"%{query}%"
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT person_email AS email, MAX(person_name) AS name, COUNT(*) AS messages FROM messages "
            "WHERE category != 'self' AND person_email != '' AND (person_email LIKE ? OR person_name LIKE ?) "
            "GROUP BY person_email ORDER BY messages DESC LIMIT ?", (like, like, limit))]


def known_spaces(query: str = "", limit: int = 10) -> list[dict]:
    """Spaces we've seen messages in, matching a partial title."""
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT room_title AS title, MAX(room_type) AS type, COUNT(*) AS messages FROM messages "
            "WHERE room_title LIKE ? GROUP BY room_title ORDER BY messages DESC LIMIT ?",
            (f"%{query}%", limit))]


def oldest_message_time() -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT MIN(created) AS t FROM messages").fetchone()
    return row["t"]


# --- rules ---

MATCH_TYPES = ("sender", "space", "keyword", "mention", "topic")


def list_rules(enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM rules" + (" WHERE enabled = 1" if enabled_only else "") + " ORDER BY id"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql)]


def get_rule(rule_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
    return dict(row) if row else None


def validate_rule(category: str, match_type: str, value: str = "") -> tuple[str, str, str]:
    """Normalize a rule's fields. Raises ValueError with a readable message on bad input."""
    category, match_type, value = category.strip().lower(), match_type.strip().lower(), value.strip()
    if category not in CATEGORIES:
        raise ValueError(f"category must be one of {CATEGORIES}, got {category!r}")
    if match_type not in MATCH_TYPES:
        raise ValueError(f"match_type must be one of {MATCH_TYPES}, got {match_type!r}")
    if match_type == "mention":
        value = ""
    elif not value:
        raise ValueError(f"a {match_type} rule needs a value")
    if match_type == "sender" and "@" not in value:
        raise ValueError(f"a sender rule needs an email address, got {value!r} (look it up with find_contacts)")
    return category, match_type, value


def add_rule(category: str, match_type: str, value: str = "", label: str = "", source: str = "") -> dict:
    """Validate and store a rule. Raises ValueError with a readable message on bad input."""
    category, match_type, value = validate_rule(category, match_type, value)
    with connect() as conn:
        cur = conn.execute("INSERT INTO rules (category, match_type, value, label, source) VALUES (?, ?, ?, ?, ?)",
                           (category, match_type, value, label.strip(), source))
        row = conn.execute("SELECT * FROM rules WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def delete_rules_from(source: str) -> int:
    """Delete every rule with this source (e.g. the old profile rules before new ones are saved)."""
    with connect() as conn:
        return conn.execute("DELETE FROM rules WHERE source = ?", (source,)).rowcount


def delete_rule(rule_id: int) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,)).rowcount == 1


def set_rule_enabled(rule_id: int, enabled: bool) -> bool:
    with connect() as conn:
        return conn.execute("UPDATE rules SET enabled = ? WHERE id = ?", (int(enabled), rule_id)).rowcount == 1


def delete_all_rules(restart_numbering: bool = False) -> None:
    """Delete every rule. restart_numbering=True makes the next rule #1 again; only do that when stored
    messages are cleared too (their reasons, like 'rule#3 ...', refer to rule numbers)."""
    with connect() as conn:
        conn.execute("DELETE FROM rules")
        if restart_numbering:
            conn.execute("DELETE FROM sqlite_sequence WHERE name = 'rules'")


# --- our own posts ---

def add_app_post(webex_message_id: str) -> None:
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO app_posts (webex_message_id) VALUES (?)", (webex_message_id,))


def is_app_post(webex_message_id: str) -> bool:
    with connect() as conn:
        return conn.execute("SELECT 1 FROM app_posts WHERE webex_message_id = ?",
                            (webex_message_id,)).fetchone() is not None


# --- chat ---

def _chat_view(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["cards"] = json.loads(d.pop("cards_json") or "[]")
    return d


def add_chat(role: str, text: str, source: str, webex_message_id: str | None = None,
             cards: list | None = None, ai_text: str | None = None) -> dict:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO chat_messages (role, text, source, webex_message_id, cards_json, created_at, topic_id, ai_text) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (role, text, source, webex_message_id, json.dumps(cards or [], default=str), now_webex_utc(),
             current_topic_id(), ai_text))
        return _chat_view(conn.execute("SELECT * FROM chat_messages WHERE id = ?", (cur.lastrowid,)).fetchone())


# --- chat topics (D-23) ---

def current_topic_id() -> int | None:
    value = kv_get("current_topic_id")
    return int(value) if value else None


def get_topic(topic_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM chat_topics WHERE id = ?", (topic_id,)).fetchone()
    return dict(row) if row else None


def new_topic(title: str = "") -> dict:
    with connect() as conn:
        cur = conn.execute("INSERT INTO chat_topics (title, started_at) VALUES (?, ?)", (title[:80], now_webex_utc()))
        topic = dict(conn.execute("SELECT * FROM chat_topics WHERE id = ?", (cur.lastrowid,)).fetchone())
    kv_set("current_topic_id", str(topic["id"]))
    return topic


def update_topic(topic_id: int, title: str | None = None, add_turn: bool = False) -> None:
    with connect() as conn:
        if title is not None:
            conn.execute("UPDATE chat_topics SET title = ? WHERE id = ? AND title = ''", (title[:80], topic_id))
        if add_turn:
            conn.execute("UPDATE chat_topics SET ai_turns = ai_turns + 1 WHERE id = ?", (topic_id,))


def list_topics(limit: int = 30) -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT t.*, (SELECT COUNT(*) FROM chat_messages c WHERE c.topic_id = t.id) AS turns "
            "FROM chat_topics t ORDER BY t.id DESC LIMIT ?", (limit,))]


def set_chat_webex_id(chat_id: int, webex_message_id: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE chat_messages SET webex_message_id = ? WHERE id = ?", (webex_message_id, chat_id))


def list_chat(limit: int = 100, before_id: int | None = None, roles: tuple[str, ...] | None = None,
              topic_id: int | None = None) -> list[dict]:
    """Chat turns, oldest first (the newest `limit` of them, or those before `before_id`)."""
    where, params = [], []
    if topic_id:
        where.append("topic_id = ?")
        params.append(topic_id)
    if before_id:
        where.append("id < ?")
        params.append(before_id)
    if roles:
        where.append(f"role IN ({', '.join('?' for _ in roles)})")
        params += list(roles)
    sql = "SELECT * FROM chat_messages" + (" WHERE " + " AND ".join(where) if where else "")
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with connect() as conn:
        rows = [_chat_view(r) for r in conn.execute(sql, params)]
    return list(reversed(rows))


# --- summaries ---

def _summary_view(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["data"] = json.loads(d.pop("data_json") or "null")
    return d


def add_summary(kind: str, period_start: str, period_end: str, scope: str, markdown: str,
                data: dict | None, filters: dict | None = None) -> dict:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO summaries (kind, period_start, period_end, scope, data_json, markdown, created_at, filters) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (kind, period_start, period_end, scope, json.dumps(data) if data else None, markdown, now_webex_utc(),
             json.dumps(filters, ensure_ascii=False) if filters else ""))
        return _summary_view(conn.execute("SELECT * FROM summaries WHERE id = ?", (cur.lastrowid,)).fetchone())


def update_summary(summary_id: int, markdown: str, data: dict | None) -> None:
    with connect() as conn:
        conn.execute("UPDATE summaries SET markdown = ?, data_json = ?, created_at = ? WHERE id = ?",
                     (markdown, json.dumps(data) if data else None, now_webex_utc(), summary_id))


def get_summary(summary_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM summaries WHERE id = ?", (summary_id,)).fetchone()
    return _summary_view(row) if row else None


def list_summaries(kind: str | None = None, limit: int = 20) -> list[dict]:
    sql = "SELECT * FROM summaries" + (" WHERE kind = ?" if kind else "") + " ORDER BY id DESC LIMIT ?"
    params = ([kind] if kind else []) + [limit]
    with connect() as conn:
        return [_summary_view(r) for r in conn.execute(sql, params)]


def mark_summary_delivered(summary_id: int, delivered_to: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE summaries SET delivered_at = ?, delivered_to = ? WHERE id = ?",
                     (now_webex_utc(), delivered_to, summary_id))


# --- demo reset ---

def clear_activity() -> None:
    """Delete messages, chat (and its topics), summaries, and logs. Keeps rules, login, and cursors."""
    with connect() as conn:
        for table in ("messages", "chat_messages", "chat_topics", "summaries", "focus_sessions", "app_posts",
                      "auto_reply_log"):
            conn.execute(f"DELETE FROM {table}")


if __name__ == "__main__":
    migrated = init_db()
    with connect() as conn:
        tables = [r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )]
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    print(f"Database ready: {DB_PATH}")
    if migrated:
        print(f"Upgraded: {', '.join(migrated)} (v1 notify → high, digest/ignore → regular)")
    print(f"Tables: {', '.join(tables)}")
    print(f"Journal mode: {mode}")


# --- auto-replies ---

AUTO_REPLY_TYPES = ("direct_or_mention", "sender", "space", "keyword")


def list_auto_replies(enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM auto_replies" + (" WHERE enabled = 1" if enabled_only else "") + " ORDER BY id"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql)]


def get_auto_reply(auto_reply_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM auto_replies WHERE id = ?", (auto_reply_id,)).fetchone()
    return dict(row) if row else None


def add_auto_reply(reply: str, match_type: str = "direct_or_mention", value: str = "", until: str = "") -> dict:
    """Validate and store an auto-reply. Raises ValueError with a readable message on bad input."""
    reply, match_type, value = reply.strip(), match_type.strip().lower(), value.strip()
    if not reply:
        raise ValueError("an auto-reply needs the text to send")
    if len(reply) > 1000:
        raise ValueError("keep the auto-reply under 1000 characters")
    if match_type not in AUTO_REPLY_TYPES:
        raise ValueError(f"match_type must be one of {AUTO_REPLY_TYPES}, got {match_type!r}")
    if match_type == "direct_or_mention":
        value = ""
    elif not value:
        raise ValueError(f"a {match_type} auto-reply needs a value")
    if match_type == "sender" and "@" not in value:
        raise ValueError(f"a sender auto-reply needs an email address, got {value!r} (look it up with find_contacts)")
    with connect() as conn:
        cur = conn.execute("INSERT INTO auto_replies (match_type, value, reply, until) VALUES (?, ?, ?, ?)",
                           (match_type, value, reply, until or ""))
        return dict(conn.execute("SELECT * FROM auto_replies WHERE id = ?", (cur.lastrowid,)).fetchone())


def delete_auto_reply(auto_reply_id: int) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM auto_replies WHERE id = ?", (auto_reply_id,)).rowcount == 1


def set_auto_reply_enabled(auto_reply_id: int, enabled: bool) -> bool:
    with connect() as conn:
        return conn.execute("UPDATE auto_replies SET enabled = ? WHERE id = ?",
                            (int(enabled), auto_reply_id)).rowcount == 1


def log_auto_reply(auto_reply_id: int, room_id: str, person_email: str, message_id: str, sent_at: str) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO auto_reply_log (auto_reply_id, room_id, person_email, message_id, sent_at) "
                     "VALUES (?, ?, ?, ?, ?)", (auto_reply_id, room_id, person_email.lower(), message_id, sent_at))


def last_auto_reply_at(room_id: str, person_email: str) -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT MAX(sent_at) AS t FROM auto_reply_log WHERE room_id = ? AND person_email = ?",
                           (room_id, person_email.lower())).fetchone()
    return row["t"]
