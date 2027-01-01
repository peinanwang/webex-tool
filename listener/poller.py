"""Polling mode: ask Webex for new messages every POLL_INTERVAL seconds (no ngrok needed).

Each room has a cursor in the kv table (`poll_cursor:<roomId>`) holding the `created` time of
the newest message we've handled there. Cursors persist, so after a restart we catch up on
whatever arrived while the listener was down.

On the very first run we record `poll_started_at` = now and only take messages after that,
so old history isn't imported.
"""

import asyncio

from listener.pipeline import process_message
from shared.log import log
from shared import config
from shared import webex_client as wx
from shared.db import kv_get, kv_set
from shared.timeutil import now_webex_utc

# Shown in the UI's top bar ("polling · 1s ago"): when the last pass finished without an error.
last_ok_at: str | None = None
last_error: str | None = None


PAGE = 50              # rooms / messages asked for on a normal pass
MAX_CATCH_UP_PAGES = 50  # of 100 messages per space: a safety limit after a very long break
MAX_ATTEMPTS = 5       # a message that keeps failing is skipped after this many passes
_attempts: dict[str, int] = {}


def _active_rooms(last_pass: str) -> list[dict]:
    """Rooms, most recently active first. If even the last one on the page was active since the previous
    pass (the laptop was off for a while), there may be more: ask for all of them."""
    rooms = wx.list_rooms(max_items=PAGE)
    if len(rooms) >= PAGE and rooms[-1].get("lastActivity", "") > last_pass:
        rooms = wx.list_rooms(max_items=1000)
    return rooms


def _messages_since(room: dict, cursor: str) -> list[dict]:
    """Every message after `cursor`, oldest first. Webex returns one page at a time, newest first, so page
    back until we reach the cursor; stopping after one page would lose the older ones for good."""
    batch = wx.list_messages(room["id"], max_items=PAGE)
    found = {m["id"]: m for m in batch if m["created"] > cursor}
    pages = 0
    while batch and batch[-1]["created"] > cursor:
        if pages >= MAX_CATCH_UP_PAGES:
            log(f"[warn] too many new messages in {room.get('title') or room['id']}: the oldest were not read")
            break
        batch = wx.list_messages_before(room["id"], batch[-1]["created"], 100)
        found.update({m["id"]: m for m in batch if m["created"] > cursor})
        pages += 1
    return sorted(found.values(), key=lambda m: m["created"])


def _give_up(msg: dict, exc: Exception) -> bool:
    """Count a failure. False = try again on the next pass; True = it failed too often, skip it."""
    count = _attempts[msg["id"]] = _attempts.get(msg["id"], 0) + 1
    log(f"[error] message {msg['id']} (attempt {count} of {MAX_ATTEMPTS}): {exc}")
    return count >= MAX_ATTEMPTS


def poll_once() -> int:
    """One pass over recently active rooms. Returns how many new messages were handled."""
    started_at = kv_get("poll_started_at")
    if not started_at:
        started_at = now_webex_utc()
        kv_set("poll_started_at", started_at)

    handled, all_ok = 0, True
    rooms = _active_rooms(kv_get("poll_last_activity") or started_at)
    for room in rooms:
        cursor = kv_get(f"poll_cursor:{room['id']}") or started_at
        # Rooms come sorted by last activity, so once one is older than its cursor we could stop,
        # but cursors differ per room; checking each is cheap and simpler to reason about.
        if room.get("lastActivity", "") <= cursor:
            continue
        for msg in _messages_since(room, cursor):
            try:
                process_message(msg["id"], msg)
            except Exception as exc:
                if not _give_up(msg, exc):
                    all_ok = False
                    break  # keep the cursor before this message, so the next pass starts with it
            _attempts.pop(msg["id"], None)
            kv_set(f"poll_cursor:{room['id']}", msg["created"])
            handled += 1
    if rooms and all_ok:
        kv_set("poll_last_activity", rooms[0].get("lastActivity", "") or started_at)
    return handled


async def poll_forever() -> None:
    """Background loop started by the listener's lifespan in polling mode."""
    global last_ok_at, last_error
    while True:
        try:
            # poll_once makes blocking HTTP calls; run it in a thread so the web server stays responsive.
            await asyncio.to_thread(poll_once)
            last_ok_at, last_error = now_webex_utc(), None
        except Exception as exc:
            last_error = str(exc)
            log(f"[error] poll failed: {exc}")  # keep looping; next pass may work
        await asyncio.sleep(config.POLL_INTERVAL)
