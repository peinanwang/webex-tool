"""Fetch older messages from Webex on demand (D-23), only when a search or summary needs them.

The listener only sees messages from the moment it first started (`poll_started_at`). When the user asks
about an earlier period ("what did the Tax App space discuss last month?"), we fetch just the missing
part, just for the spaces involved, then search locally. Fetched rows are marked source='fetched' and
deleted FETCHED_TTL_HOURS later (listener/scheduler.py), so the local copy stays small.

Caps (an honest partial answer beats a long wait): at most FETCH_MAX_SPACES spaces and FETCH_MAX_PAGES
pages of 100 messages per space. Each space remembers how far back it has been fetched
(kv `fetched_from:<roomId>`), so asking again doesn't fetch again.

Webex facts used: GET /v1/messages?roomId=&before=&max= pages back through a space the user is in;
there is no public full-text search API, so searching needs a local copy.
"""

from shared import config, db
from shared import webex_client as wx
from shared.log import log


def coverage_start(room_id: str) -> str:
    """The earliest time from which we have this space's messages (Webex UTC string; '' = unknown)."""
    times = [t for t in (db.kv_get("poll_started_at"), db.kv_get(f"fetched_from:{room_id}")) if t]
    return min(times) if times else ""


def rooms_for(space: str = "", sender: str = "") -> list[dict]:
    """Spaces to fetch: those whose title matches `space`, the 1:1 space with `sender`, or else the most
    recently active ones. The assistant space is never included."""
    rooms = [r for r in wx.list_rooms(max_items=100) if r["id"] != db.kv_get("assistant_room_id")]
    if space:
        rooms = [r for r in rooms if space.lower() in (r.get("title") or "").lower()]
    elif sender:
        names = {sender.lower()} | {(c.get("name") or "").lower() for c in db.known_contacts(sender)}
        rooms = [r for r in rooms if r.get("type") == "direct"
                 and any(n and n in (r.get("title") or "").lower() for n in names)]
    return rooms[: config.FETCH_MAX_SPACES]


def ensure(start_utc: str, space: str = "", sender: str = "") -> dict:
    """Make sure the local copy goes back to start_utc for the matching spaces. Never raises.

    Returns {'spaces': titles fetched, 'fetched': messages stored, 'capped': stopped early, 'error': text}.
    """
    from listener import pipeline  # here to keep imports one-directional (pipeline imports shared.*)
    out = {"spaces": [], "fetched": 0, "capped": False, "error": ""}
    try:
        for room in rooms_for(space, sender):
            have_from = coverage_start(room["id"])
            if have_from and have_from <= start_utc:
                continue
            before, pages, oldest = have_from or None, 0, None
            while pages < config.FETCH_MAX_PAGES:
                batch = wx.list_messages_before(room["id"], before, 100) if before else wx.list_messages(room["id"], 100)
                pages += 1
                for msg in batch:
                    if msg["created"] >= start_utc and pipeline.store_fetched(msg, room):
                        out["fetched"] += 1
                if not batch or batch[-1]["created"] < start_utc:
                    oldest = start_utc
                    break
                before = oldest = batch[-1]["created"]
            else:
                out["capped"] = True
            if oldest:
                db.kv_set(f"fetched_from:{room['id']}", oldest)
            out["spaces"].append(room.get("title") or "?")
        if out["fetched"]:
            log(f"[history] fetched {out['fetched']} older messages from {', '.join(out['spaces'])}")
    except Exception as exc:  # no network, token expired...: answer from what we have
        log(f"[history] fetch failed: {exc}")
        out["error"] = str(exc)
    return out
