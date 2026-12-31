"""Chat topics (D-23): how much the AI remembers, and the sidebar's list of past chats.

A topic is one subject the user asks about plus its follow-ups. The AI only sees the turns of the
current topic, so follow-ups work ("and what did Bob say about it?") but an old conversation isn't
sent again and again. A new topic starts when the user clicks "New chat" (or types /new), after
TOPIC_MAX_TURNS follow-ups, or TOPIC_MAX_MINUTES after the topic started.
Quick commands (/rules, /status, ...) never count as turns.
"""

from datetime import timedelta

from shared import config, db
from shared.templates import render
from shared.timeutil import now_webex_utc, parse_webex


def before_question(text: str) -> str:
    """Call before storing A's turn. Starts a new topic if needed; returns a short note to show, or ''."""
    if text.strip().startswith("/"):
        if not db.current_topic_id():
            db.new_topic("")
        return ""
    topic = db.get_topic(db.current_topic_id()) if db.current_topic_id() else None
    note = ""
    if topic and topic["ai_turns"] > 0:
        age = parse_webex(now_webex_utc()) - parse_webex(topic["started_at"])
        if topic["ai_turns"] > config.TOPIC_MAX_TURNS:
            note = render("chat/topic_new.md", reason="turns", turns=config.TOPIC_MAX_TURNS)
        elif age > timedelta(minutes=config.TOPIC_MAX_MINUTES):
            note = render("chat/topic_new.md", reason="time", minutes=config.TOPIC_MAX_MINUTES)
        if note:
            topic = None
    if not topic:
        topic = db.new_topic(text)
    db.update_topic(topic["id"], title=text)
    return note


def counted(topic_id: int | None) -> None:
    """The AI answered a question in this topic."""
    if topic_id:
        db.update_topic(topic_id, add_turn=True)


def start_new() -> dict:
    return db.new_topic("")
