"""A typed something to the assistant (in the Webex Assistant space, or in the UI).

The pipeline hands us A's message; we store the turn, then compute the reply in a worker thread so
a slow LLM call (several seconds) never pauses polling, and post the reply to both windows.
"""

import threading

from shared import agent, db, events, topics
from shared.assistant_space import chat_view, post
from shared.log import log
from shared.templates import render
from shared.timeutil import now_webex_utc, parse_webex


def on_user_message(msg: dict) -> None:
    """A wrote in the Webex Assistant space (Webex)."""
    text = (msg.get("text") or "").strip()
    if not text:
        return
    note = topics.before_question(text)
    # Sent while the laptop app was off (the poller catches up on restart): say the answer is late.
    minutes = int((parse_webex(now_webex_utc()) - parse_webex(msg["created"])).total_seconds() // 60)
    if minutes >= 2:
        note = render("chat/late_reply.md", minutes=minutes) + ("\n\n" + note if note else "")
    row = db.add_chat("user", text, "webex", webex_message_id=msg["id"])
    events.publish("chat_turn", chat_view(row))
    start_reply(text, note)


def start_reply(text: str, note: str = "") -> None:
    events.publish("assistant_thinking", {})
    threading.Thread(target=_reply, args=(text, note), daemon=True, name="assistant-reply").start()


def _reply(text: str, note: str = "") -> None:
    try:
        out = agent.answer(text)
    except Exception as exc:  # agent.reply shouldn't raise, but never leave A without an answer
        log(f"[error] assistant reply failed: {exc!r}")
        out = agent.Answer(render("chat/error.md", message=str(exc)), [])
    post(f"{note}\n\n{out.markdown}" if note else out.markdown, role="assistant", cards=out.cards, ai_text=out.ai_text)
