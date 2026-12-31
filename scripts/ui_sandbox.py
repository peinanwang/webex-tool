"""Try Webex Assist with fake people and messages: no Webex, your real data untouched.

    python -m scripts.ui_sandbox            # → http://localhost:8765 (Ctrl+C to stop; everything is thrown away)
    python -m scripts.ui_sandbox scenarios  # the demo use cases: what to type, what you should see

In a second terminal, make new messages "arrive" (they go through the real rules, alerts, auto-replies):

    python -m scripts.ui_sandbox say erin "can you join the 3pm call?"                    # 1:1 from Erin → notify
    python -m scripts.ui_sandbox say monitor "outage: disk 91% on build-02" --space "Tax App"   # muted bot
    python -m scripts.ui_sandbox say carol "prod down for EU users" --space "Tax App"     # keyword → notify
    python -m scripts.ui_sandbox say dana "who took my stapler" --space Random --mention  # Random is muted

The fake world (see docs/USE_CASES.md): you work on the **Tax App** project. Erin is your manager, Bob
the PM, Carol an engineer, Dana in HR, "Monitor Bot" posts alerts all day. Spaces: Tax App, Random,
All Company, HR, and 1:1 chats. Three days of messages are "on this computer"; older ones (up to three
weeks back) exist only in the fake Webex, so asking about them fetches them (use case 5).

What's real: the window, the API, rules, auto-replies, search, history fetch, privacy, the chat (AI if
OPENAI_API_KEY is set; quick commands always), summaries, and templates.
What's fake: Webex. Nothing is read from or posted to Webex (auto-replies are printed here instead).
The database, outbox, and a *copy* of templates/ live in a temp folder. Desktop notifications are off
(DESKTOP_NOTIFIER=electron to try them with desktop/).
"""

import argparse
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

PORT = 8765
PEOPLE = {
    "erin": ("Erin Wu", "erin@example.com"),          # your manager
    "bob": ("Bob Chen", "bob@example.com"),           # PM on the Tax App
    "carol": ("Carol Diaz", "carol@example.com"),     # engineer on the Tax App
    "dana": ("Dana Lee", "dana@example.com"),         # HR
    "monitor": ("Monitor Bot", "monitor-bot@example.com"),  # says "outage" all day
}
SPACES = {"Tax App": "group", "Random": "group", "All Company": "group", "HR": "group"}
DAYS_ON_COMPUTER = 3   # the app "started" 3 days ago; older messages are only in the fake Webex
DAYS_IN_WEBEX = 21

# Use cases for the demo (docs/USE_CASES.md has the full list with the AI/privacy marks).
SCENARIOS = [
    ("1  Catch up", "what happened in the last 3 hours?   ·   /summary 3h"),
    ("2  One person / space", "what did Bob say this week?   ·   summarize the Tax App space"),
    ("3  Find messages", "who talked about the tax app progress?   ·   /search tax app, taxation, release   ·   /search budget in:\"Tax App\" 3w"),
    ("4  Written answer", "so what's the status of the tax app release?"),
    ("5  Older history", "what did the Tax App space discuss two weeks ago?   (fetched from 'Webex')"),
    ("6  Notify", "notify me when Erin writes   ·   watch for the word outage"),
    ("7  Mute one sender", "Monitor Bot says outage all day, mute it   (person beats keyword)"),
    ("8  Mute a space", "mute Random   (an @mention there stays quiet too)"),
    ("9  Auto-reply until", "/autoreply 18:00 Visiting a client today, I'll reply tonight."),
    ("10 Waiting on me", "/pending   ·   what do I still need to answer?"),
    ("11 Privacy", "/exclude HR   ·   /privacy   ·   (summaries say what was sent)"),
    ("12 Profile → rules", "/profile I lead the tax app launch; outages and anything from Erin are urgent"),
    ("13 Guardrails", "what's the weather?   ·   6 follow-ups → new topic   ·   /new"),
]


def say(args) -> None:
    """Send one fake incoming message to the running sandbox."""
    import httpx
    body = {"sender": args.sender.lower(), "text": args.text, "space": args.space or "", "mention": args.mention}
    try:
        resp = httpx.post(f"http://127.0.0.1:{PORT}/sandbox/incoming", json=body, timeout=30)
    except httpx.ConnectError:
        raise SystemExit("The sandbox isn't running. Start it first: python -m scripts.ui_sandbox")
    print(resp.json() if resp.status_code == 200 else f"Error {resp.status_code}: {resp.text}")


def scenarios() -> None:
    print("\nDemo use cases (type these in the sandbox chat; details in docs/USE_CASES.md):\n")
    for name, what in SCENARIOS:
        print(f"  {name:<22} {what}")
    print('\n  New incoming message:  python -m scripts.ui_sandbox say erin "can you join the 3pm call?"\n')


def serve() -> None:
    root = Path(__file__).resolve().parent.parent
    tmp = Path(tempfile.mkdtemp(prefix="webex-assist-sandbox-"))
    shutil.copytree(root / "templates", tmp / "templates", ignore=shutil.ignore_patterns("_defaults"))
    # Must be set before any shared.* import, because shared/config.py reads them once.
    os.environ.update(DB_PATH=str(tmp / "sandbox.db"), OUTBOX_DIR=str(tmp / "outbox"),
                      TEMPLATES_DIR=str(tmp / "templates"),
                      DESKTOP_NOTIFIER=os.environ.get("DESKTOP_NOTIFIER", "off"),  # "electron" to test desktop/
                      UI_URL=f"http://localhost:{PORT}", LISTENER_MODE="polling", APP_TOKEN="")
    sys.path.insert(0, str(root))

    from contextlib import asynccontextmanager

    import uvicorn
    from fastapi import HTTPException
    from pydantic import BaseModel

    import listener.main as main
    from listener import pipeline
    from shared import db, llm, summary, tools, triage_ai
    from shared import webex_client as wx
    from shared.timeutil import now_webex_utc

    # No Webex: any call that would reach it fails with a normal error (tools handle that).
    def no_webex(*_args, **_kwargs):
        raise RuntimeError("sandbox: Webex is not connected")
    wx.user_request = no_webex

    # Auto-replies would be posted into the sender's space: print them instead, so you can see them.
    from shared import auto_reply
    def show_post(markdown, room_id):
        print(f"\n  [would send to {room_id}] {markdown}", flush=True)
        return {"id": f"sandbox-post-{now_webex_utc()}"}
    auto_reply.wx = type("FakeWebex", (), {"user_send": staticmethod(show_post)})

    history_store = _seed(db, summary, tools, pipeline)
    _fake_webex_history(wx, history_store)

    class Incoming(BaseModel):
        sender: str
        text: str
        space: str = ""
        mention: bool = False

    def incoming(body: Incoming):
        """Make a fake message arrive, through the real pipeline (triage, alerts, live updates)."""
        if body.sender not in PEOPLE:
            raise HTTPException(400, f"sender must be one of {', '.join(PEOPLE)}")
        name, email = PEOPLE[body.sender]
        room = f"room-{body.space or body.sender}"
        pipeline._room_cache[room] = {"id": room, "title": body.space or name, "type": "group" if body.space else "direct"}
        msg = {"id": f"sandbox-{uuid.uuid4().hex[:10]}", "roomId": room, "roomType": "group" if body.space else "direct",
               "personId": f"p-{body.sender}", "personEmail": email, "text": body.text, "created": now_webex_utc(),
               "mentionedPeople": ["A"] if body.mention else []}
        outcome = pipeline.process_message(msg["id"], msg)
        row = db.get_message(msg["id"])
        return {"outcome": outcome, "reason": row["reason"] if row else None}

    main.app.add_api_route("/sandbox/incoming", incoming, methods=["POST"])
    main.app.router.routes.insert(0, main.app.router.routes.pop())  # before the "/" static mount

    @asynccontextmanager
    async def no_lifespan(app):  # replaces the real startup: no login check, no polling, no scheduler
        yield
    main.app.router.lifespan_context = no_lifespan

    # No real polling, but keep the "Listening" light green, like a healthy app.
    import threading, time
    from listener import poller
    def heartbeat():
        while True:
            poller.last_ok_at = now_webex_utc()
            time.sleep(2)
    threading.Thread(target=heartbeat, daemon=True).start()

    print(f"\n  Webex Assist sandbox → http://localhost:{PORT}", flush=True)
    print(f"  Fake data in {tmp} (deleted on exit). AI: {'on' if llm.is_configured() else 'off (quick commands only)'}"
          f" · AI triage: {'on' if triage_ai.enabled() else 'off'}", flush=True)
    print('  Use cases:    python -m scripts.ui_sandbox scenarios', flush=True)
    print('  New message:  python -m scripts.ui_sandbox say erin "can you join the 3pm call?"\n', flush=True)
    try:
        uvicorn.run(main.app, host="127.0.0.1", port=PORT, timeout_graceful_shutdown=1, log_level="warning")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# (hours ago, sender or "me", space or "" for a 1:1 with the sender, text, @mentions me)
# Each line serves a use case (UC-n in docs/USE_CASES.md).
LOCAL = [
    (70, "bob", "Tax App", "Kickoff notes for the tax app release are in the wiki", 0),                  # UC-2/3
    (66, "carol", "Tax App", "taxation rules engine: unit tests are green", 0),                          # UC-3
    (60, "dana", "All Company", "Reminder: year-end holiday schedule is posted", 0),
    (54, "monitor", "Tax App", "outage: disk 85% on build-02", 0),                                       # UC-7
    (50, "erin", "", "Can you send me the tax app status by Friday?", 0),                                 # UC-10
    (46, "dana", "HR", "Salary review for carol@example.com is scheduled, call me at +1 415 555 0100", 0),  # UC-11
    (30, "bob", "Tax App", "la déclaration d'impôts dans l'app : sortie toujours le 10 janvier", 0),        # UC-3 (French)
    (26, "carol", "Random", "who wants pizza?", 0),                                                      # UC-8
    (22, "monitor", "Tax App", "outage: build-02 back to normal", 0),                                    # UC-7
    (20, "me", "Tax App", "Thanks Bob, I'll check the schedule", 0),
    (8, "bob", "", "Can you review the release notes before noon?", 0),                                  # UC-10
    (6, "carol", "Tax App", "@You QA found two blockers in the tax app, release may slip to Jan 15", 1),  # UC-1/4/10
    (5, "monitor", "Tax App", "outage: login latency 2s on staging", 0),                                 # UC-7
    (4, "dana", "Random", "@You cake in the kitchen 🎂", 1),                                              # UC-8
    (2.5, "erin", "Tax App", "Let's decide on the Jan 15 date in tomorrow's standup", 0),                # UC-1/4
    (2, "bob", "Tax App", "Client asked if the taxation export can ship in the first release", 0),        # UC-1/3
    (1, "carol", "Tax App", "prod down for 5 minutes during the deploy, all good now", 0),                # UC-1/6
    (0.5, "dana", "All Company", "Office closes at 3pm today", 0),
]
# Older messages that only the fake Webex has (UC-5): (days ago, sender, space, text)
HISTORY = [
    (5, "bob", "Tax App", "Design review for the tax app moved to Thursday"),
    (8, "carol", "Tax App", "taxation API contract is final"),
    (10, "erin", "Tax App", "Budget for the tax app launch is approved"),
    (12, "bob", "Tax App", "Tax app beta: 40 testers signed up"),
    (14, "carol", "Tax App", "We picked PostgreSQL for the tax app"),
    (15, "bob", "Tax App", "Tax app scope: filing, receipts, export to the accountant"),
    (17, "erin", "Tax App", "Welcome to the Tax App project space!"),
    (9, "dana", "Random", "Lost: blue umbrella"),
    (13, "carol", "Random", "Board games on Friday?"),
]


def _seed(db, summary, tools, pipeline) -> dict:
    """The fake world: rules, three days of messages, chat history, one summary. Returns the fake Webex history."""
    from datetime import datetime, timedelta, timezone

    from shared import privacy
    from shared.timeutil import to_webex_utc
    db.init_db()
    db.kv_set("my_person_id", "A")
    db.kv_set("my_display_name", "You (sandbox)")
    db.kv_set("my_email", "you@example.com")
    now = datetime.now(timezone.utc)
    db.kv_set("poll_started_at", to_webex_utc(now - timedelta(days=DAYS_ON_COMPUTER)))
    pipeline._name_cache["A"] = "You"
    for key, (name, _email) in PEOPLE.items():
        pipeline._name_cache[f"p-{key}"] = name

    def room(space: str, who: str) -> dict:
        rid = f"room-{space or who}"
        title = space or PEOPLE[who][0]
        pipeline._room_cache[rid] = {"id": rid, "title": title, "type": "group" if space else "direct"}
        return pipeline._room_cache[rid]

    # Rules a user would have made by chatting (UC-6/7/8). Most specific wins: person > space > keyword > @mention.
    db.add_rule("high", "sender", "erin@example.com")          # my manager → notify
    db.add_rule("high", "mention")                              # @mentions → notify
    tools.call("watch", {"text": "outage, prod down"})          # keyword → notify
    db.add_rule("regular", "sender", "monitor-bot@example.com") # …but not the bot that says "outage" all day
    db.add_rule("regular", "space", "Random")                   # Random stays quiet, even @mentions
    privacy.set_excluded("HR", True)                            # UC-11: HR never goes to the AI

    for i, (hours, who, space, text, mention) in enumerate(LOCAL):
        sender = "carol" if who == "me" else who
        msg = {"id": f"seed-{i}", "roomId": room(space, sender)["id"], "roomType": "group" if space else "direct",
               "personId": "A" if who == "me" else f"p-{who}",
               "personEmail": "you@example.com" if who == "me" else PEOPLE[who][1],
               "text": text, "created": to_webex_utc(now - timedelta(hours=hours)),
               "mentionedPeople": ["A"] if mention else []}
        row = pipeline.build_row(msg, room(space, sender), "A")
        if row.get("category") != "self":
            row["category"], row["reason"], row["decided_by"] = pipeline.triage(row)
        db.insert_message(row)

    db.add_chat("user", "/rules", "ui")
    out = tools.call("list_rules")
    db.add_chat("assistant", out["display"], "system", cards=out["cards"][:3])
    summary.generate(now - timedelta(days=1), now, "all", "on_demand")
    db.new_topic("")  # start the demo in a fresh chat

    store: dict[str, list] = {}
    for j, (days, who, space, text) in enumerate(HISTORY):
        r = room(space, who)
        store.setdefault(r["id"], []).append({
            "id": f"hist-{j}", "roomId": r["id"], "roomType": "group", "personId": f"p-{who}",
            "personEmail": PEOPLE[who][1], "text": text, "created": to_webex_utc(now - timedelta(days=days))})
    for msgs in store.values():
        msgs.sort(key=lambda m: m["created"], reverse=True)  # Webex lists newest first
    return store


def _fake_webex_history(wx, store: dict) -> None:
    """Answer the three calls history.ensure() makes, from the fake history (UC-5)."""
    from listener import pipeline
    rooms = [pipeline._room_cache[f"room-{s}"] for s in SPACES if f"room-{s}" in pipeline._room_cache]
    wx.list_rooms = lambda max_items=100: rooms[:max_items]
    wx.list_messages_before = lambda room_id, before, max_items=100: \
        [m for m in store.get(room_id, []) if m["created"] < before][:max_items]
    wx.list_messages = lambda room_id, max_items=50: store.get(room_id, [])[:max_items]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("scenarios", help="list the demo use cases: what to type, what you should see")
    s = sub.add_parser("say", help="make a fake message arrive in the running sandbox")
    s.add_argument("sender", help=f"one of: {', '.join(PEOPLE)}")
    s.add_argument("text")
    s.add_argument("--space", help="group space title, e.g. 'Tax App' (default: a 1:1 chat with the sender)")
    s.add_argument("--mention", action="store_true", help="the message @mentions you")
    args = parser.parse_args()
    if args.command == "say":
        say(args)
    elif args.command == "scenarios":
        scenarios()
    else:
        serve()


if __name__ == "__main__":
    main()
