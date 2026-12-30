"""The main loop: poll Webex, triage each new message, alert while focus is on, answer commands.

Every new message goes through process_message():
  1. already handled (incl. our own posts)?   → skip
  2. in the assistant space, from you?        → a command or a question (handle_chat)
  3. from you, anywhere else                  → stored as 'self' (context for summaries)
  4. from anyone else                         → rules → @mention → AI (optional) → stored
                                                 → High + focus on: alert (space post + desktop)

Everything runs in one thread, one step at a time, so a post and the next poll never overlap.
"""

import sys
import time
from datetime import datetime, timezone

from mini import config, llm, notify, store, triage, webex
from mini.text import say

# Filled in by start(): your person id and the assistant space id.
STATE = {"me": "", "assistant_room": ""}


def log(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


def webex_time(dt: datetime) -> str:
    """Webex's UTC format, so times compare correctly as plain strings."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def start_of_today() -> str:
    local_midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return webex_time(local_midnight)


# --- posting to the assistant space ---

def reply(body: str) -> None:
    webex.post(STATE["assistant_room"], say("chat.reply_post", body=body))


def alert(body: str) -> None:
    webex.post(STATE["assistant_room"], say("chat.alert_post", body=body))


# --- triage ---

def ai_triage(row: dict) -> tuple[str, str] | None:
    """Ask the AI about a message no rule decided. None if the AI is off or fails."""
    if not (config.AI_TRIAGE and llm.configured()):
        return None
    try:
        answer = llm.chat(say("prompts.triage", profile=say("prompts.profile")),
                          say("prompts.triage_message", sender=row["person_email"],
                              space=row["room_title"], text=row["text"]), timeout=20)
    except Exception as exc:
        log(f"[ai triage failed] {exc}")
        return None
    # Expected: "high: reports an outage" or "regular: social chat".
    first = answer.splitlines()[0].strip() if answer else ""
    category = "high" if first.lower().startswith("high") else "regular"
    reason = first.split(":", 1)[1].strip() if ":" in first else first
    return category, f"ai: {reason}"[:120]


def process_message(msg: dict, room: dict) -> str:
    """Handle one message; returns what happened (for the log and tests)."""
    if store.is_seen(msg["id"]):
        return "skip"
    from_me = msg.get("personId") == STATE["me"]

    if msg["roomId"] == STATE["assistant_room"]:
        store.mark_seen(msg["id"])
        if from_me:
            handle_chat(msg.get("text", ""))
            return "chat"
        return "skip"

    row = {
        "id": msg["id"],
        "room_title": room.get("title", ""),
        "person_email": msg.get("personEmail", ""),
        "text": (msg.get("text") or "") + (" [attachment]" if msg.get("files") else ""),
        "created": msg["created"],
        "mentioned_me": STATE["me"] in msg.get("mentionedPeople", []) or "all" in msg.get("mentionedGroups", []),
    }
    if from_me:
        row["category"], row["reason"] = "self", "self"
    else:
        row["category"], row["reason"] = triage.evaluate(row, store.list_rules())
        if row["reason"] == "default":
            row["category"], row["reason"] = ai_triage(row) or (row["category"], row["reason"])
    store.save_message(row)
    log(f"[{row['category']}] {row['person_email']} in {row['room_title']}: {row['text'][:60]} ({row['reason']})")

    if row["category"] == "high" and store.kv_get("focus") == "on":
        text = " ".join(row["text"].split())[:300]
        alert(say("chat.alert", sender=row["person_email"], space=row["room_title"], text=text, reason=row["reason"]))
        notify.show(say("notify.title", sender=row["person_email"], space=row["room_title"]),
                    say("notify.body", text=text))
    return row["category"]


# --- chat in the assistant space ---

def label(category: str) -> str:
    return say(f"labels.{category}")


def summary_text(start: str, categories: tuple[str, ...], period: str) -> str:
    rows = store.messages_since(start, categories)
    if not rows:
        return say("chat.summary_empty", period=period)
    lines = [say("chat.summary_line", sender=r["person_email"], space=r["room_title"],
                 text=" ".join(r["text"].split())[:200]) for r in rows]
    if llm.configured():
        try:
            return llm.chat(say("prompts.summary"), "\n".join(lines[-300:]), timeout=60)
        except Exception as exc:
            log(f"[ai summary failed] {exc}")  # fall back to the plain list below
    header = say("chat.summary_header", period=period, count=len(rows))
    return header + "\n" + "\n".join(lines[-40:])


def set_focus(on: bool) -> None:
    if on:
        store.kv_set("focus", "on")
        store.kv_set("focus_started_at", webex_time(datetime.now(timezone.utc)))
        reply(say("chat.focus_on"))
        return
    started = store.kv_get("focus_started_at") or start_of_today()
    store.kv_set("focus", "off")
    reply(say("chat.focus_off") + "\n\n" + summary_text(started, ("regular",), say("chat.period_focus")))


def handle_chat(text: str) -> None:
    parts = text.strip().split()
    if not parts:
        return
    command, args = parts[0].lower(), parts[1:]

    if command == "/help":
        reply(say("chat.help"))
    elif command == "/focus":
        if args and args[0].lower() in ("on", "off"):
            set_focus(args[0].lower() == "on")
        elif store.kv_get("focus") == "on":
            reply(say("chat.focus_status_on", since=store.kv_get("focus_started_at")))
        else:
            reply(say("chat.focus_status_off"))
    elif command == "/rules":
        rules = store.list_rules()
        if not rules:
            reply(say("chat.rules_empty"))
        else:
            lines = [say("chat.rule_line", id=r["id"], label=label(r["category"]),
                         match_type=r["match_type"], value=r["value"]) for r in rules]
            reply(say("chat.rules_header") + "\n" + "\n".join(lines))
    elif command in ("/high", "/regular"):
        kind = args[0].lower() if args else ""
        value = " ".join(args[1:]).strip()
        if kind not in triage.MATCH_TYPES or (kind != "mention" and not value):
            reply(say("chat.rule_usage"))
            return
        rule = store.add_rule(command[1:], kind, "" if kind == "mention" else value)
        reply(say("chat.rule_added", id=rule["id"], label=label(rule["category"]),
                  match_type=rule["match_type"], value=rule["value"]))
    elif command == "/delete":
        if not args or not args[0].lstrip("#").isdigit():
            reply(say("chat.rule_usage"))
            return
        rule_id = int(args[0].lstrip("#"))
        reply(say("chat.rule_deleted" if store.delete_rule(rule_id) else "chat.rule_not_found", id=rule_id))
    elif command == "/summary":
        everything = bool(args) and args[0].lower() == "all"
        categories = ("high", "regular", "self") if everything else ("regular",)
        reply(summary_text(start_of_today(), categories, say("chat.period_today")))
    elif command.startswith("/"):
        reply(say("chat.unknown_command", command=command))
    else:
        answer_question(text)


def answer_question(question: str) -> None:
    """Free text: answer from today's messages with the AI (no tools; just the messages as context)."""
    if not llm.configured():
        reply(say("chat.no_ai"))
        return
    rows = store.messages_since(start_of_today(), ("high", "regular", "self"))
    context = "\n".join(f"[{r['created'][11:16]} UTC] {r['person_email']} in {r['room_title']}: "
                        f"{' '.join(r['text'].split())[:300]}" for r in rows[-300:])
    try:
        reply(llm.chat(say("prompts.ask"), f"{question}\n\n---\n{context}", timeout=60))
    except Exception as exc:
        reply(say("chat.ai_error", error=str(exc)[:120]))


# --- polling ---

def poll_once() -> int:
    """One pass over recently active spaces. Each space keeps a cursor (the newest time handled),
    so after a restart we catch up on what arrived while the app was off."""
    started = store.kv_get("poll_started_at")
    if not started:  # first run: start from now, don't import old history
        started = webex_time(datetime.now(timezone.utc))
        store.kv_set("poll_started_at", started)
    found = 0
    for room in webex.list_rooms(50):
        cursor = store.kv_get(f"cursor:{room['id']}") or started
        if room.get("lastActivity", "") <= cursor:
            continue
        new = [m for m in webex.list_messages(room["id"], 50) if m["created"] > cursor]
        for msg in reversed(new):  # oldest first
            try:
                process_message(msg, room)
            except webex.TokenProblem:
                raise
            except Exception as exc:
                log(f"[error] message {msg['id']}: {exc}")
        if new:
            store.kv_set(f"cursor:{room['id']}", new[0]["created"])
            found += len(new)
    return found


def start() -> None:
    me = webex.me()
    STATE["me"] = me["id"]
    rooms = webex.list_rooms(1000)
    match = next((r for r in rooms if r.get("title") == config.ASSISTANT_SPACE_TITLE), None)
    if not match:
        raise SystemExit(say("console.no_space", title=config.ASSISTANT_SPACE_TITLE))
    STATE["assistant_room"] = match["id"]
    log(say("console.started", name=me.get("displayName", ""), space=config.ASSISTANT_SPACE_TITLE,
            focus=store.kv_get("focus", "off")))


def main() -> None:
    try:
        start()
        while True:
            try:
                poll_once()
            except webex.TokenProblem:
                raise
            except Exception as exc:  # network hiccup etc.: log and try again next round
                log(f"[error] poll failed: {exc}")
            time.sleep(config.POLL_INTERVAL)
    except webex.TokenProblem:
        raise SystemExit(say("console.token_problem")) from None
    except KeyboardInterrupt:
        log(say("console.stopped"))
