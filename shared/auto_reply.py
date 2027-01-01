"""Auto-replies: when someone writes to A and a message matches one of A's auto-replies, answer it as A.

How it's sent: through A's own integration login (the same way we post into the Webex Assistant
space), into the space the message came from. So the reply appears as written by A; the template
(templates/notify/auto_reply.md) starts it with a clear "🤖 Auto-reply" marker.

Guards (an auto-reply that misfires is visible to other people, so be strict):
- Only messages from other people (the pipeline never calls this for A's own messages).
- Never answer a message that itself starts with "🤖": that's another app's auto-reply or assistant
  post. Without this, two people who both use the app would answer each other forever.
- Cooldown: at most one auto-reply per person per space every AUTO_REPLY_COOLDOWN_HOURS.
- Only recent messages (MAX_AGE_MINUTES): after the laptop was off, catching up must not answer old ones.
- An auto-reply with an end time (`until`, e.g. "visiting a client until 18:00") stops by itself (D-22).
- The reply never quotes the incoming message.
No AI is involved: matching reuses the keyword rules' logic (shared/rules.py).
"""

from datetime import timedelta

from shared import assistant_space, config, db
from shared import webex_client as wx
from shared.log import log
from shared.rules import keyword_matches
from shared.templates import render
from shared.timeutil import now_webex_utc, parse_webex, to_webex_utc

MARKER = "🤖"
MAX_AGE_MINUTES = 10


def matches(auto_reply: dict, row: dict) -> bool:
    kind, value = auto_reply["match_type"], (auto_reply.get("value") or "").lower()
    if kind == "direct_or_mention":
        return row.get("room_type") == "direct" or bool(row.get("mentioned_me"))
    if kind == "sender":
        return value == (row.get("person_email") or "").lower()
    if kind == "space":
        return value in ((row.get("room_title") or "").lower(), (row.get("room_id") or "").lower())
    if kind == "keyword":
        return keyword_matches(value, row.get("text") or "")
    return False


def is_active(auto_reply: dict, now_utc: str) -> bool:
    """On, and not past its end time (Webex UTC strings compare correctly as text)."""
    return bool(auto_reply.get("enabled", 1)) and not (auto_reply.get("until") and auto_reply["until"] <= now_utc)


def pick(row: dict, auto_replies: list[dict], now_utc: str) -> dict | None:
    """The auto-reply to send for this message (oldest active match), or None. Pure: easy to test."""
    if (row.get("text") or "").lstrip().startswith(MARKER):
        return None
    for ar in auto_replies:
        if is_active(ar, now_utc) and matches(ar, row):
            return ar
    return None


def _too_old(row: dict) -> bool:
    return parse_webex(now_webex_utc()) - parse_webex(row["created"]) > timedelta(minutes=MAX_AGE_MINUTES)


def _in_cooldown(row: dict) -> bool:
    last = db.last_auto_reply_at(row["room_id"], row.get("person_email") or "")
    if not last:
        return False
    since = parse_webex(now_webex_utc()) - timedelta(hours=config.AUTO_REPLY_COOLDOWN_HOURS)
    return last > to_webex_utc(since)


def maybe_reply(row: dict) -> dict | None:
    """Send an auto-reply for this stored message if one applies. Returns what was sent, or None.
    Never raises: a failed auto-reply must not stop the message from being processed."""
    try:
        ar = pick(row, db.list_auto_replies(enabled_only=True), now_webex_utc())
        if not ar or row.get("room_id") == assistant_space.room_id() or _too_old(row) or _in_cooldown(row):
            return None
        sender = row.get("person_name") or row.get("person_email") or ""
        text = render("notify/auto_reply.md", reply=ar["reply"], sender=sender,
                      first_name=sender.split()[0] if sender else "", is_direct=row.get("room_type") == "direct")
        wx.user_send(text, row["room_id"])  # recorded in app_posts, so polling skips it
        db.log_auto_reply(ar["id"], row["room_id"], row.get("person_email") or "", row["id"], now_webex_utc())
        log(f"[auto-reply] #{ar['id']} → {row.get('person_email')} in {row.get('room_title')}")
        assistant_space.post(render("chat/auto_reply_sent.md", auto_reply_id=ar["id"], sender=sender,
                                    space=row.get("room_title") or "", is_direct=row.get("room_type") == "direct",
                                    reply=ar["reply"]), role="notice")
        return {"auto_reply_id": ar["id"], "room_id": row["room_id"], "text": text}
    except Exception as exc:
        log(f"[error] auto-reply for {row.get('id')} failed: {exc}")
        return None
