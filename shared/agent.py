"""The assistant: turns one message from A into a reply.

1. Slash commands (/help, /status, /summary, /search, /pending, /rules, /autoreply, /privacy, /new, ...; see SLASH_COMMANDS) run a
   tool directly: instant, free, and they work even when the LLM is down.
2. Anything else goes to the LLM with the tool list. The tool-calling loop:
   ask the model → if it wants a tool, run it and send the result back → repeat until it answers in
   text (at most AGENT_MAX_STEPS tool rounds, so a confused model can't spin forever).
3. The final text is wrapped by templates/chat/answer.md.

The model remembers nothing between calls, so each turn sends the last AGENT_HISTORY_TURNS chat
turns from chat_messages. Callers store the user's turn and post the reply (listener/assistant.py,
listener/api.py); reply() itself only computes it.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime

from shared import config, db, llm, tools, topics
from shared.log import log
from shared.templates import render
from shared.timeutil import now_webex_utc, parse_webex

MAX_TOOL_RESULT_CHARS = 6000


@dataclass
class Answer:
    markdown: str              # what the user sees
    cards: list
    ai_text: str | None = None  # what later AI questions may see of it; None = the same text (D-28)


def _out(outcome: dict) -> tuple[str, list, str | None]:
    return outcome["display"], outcome.get("cards", []), (outcome.get("for_ai") or {}).get("note")


def _usage(command: str) -> tuple[str, list]:
    return render("chat/unknown_command.md", command=command), []


def _slash_rule(arg: str):
    """/rule on N · /rule off N · /rule delete N (explicit, so no extra confirmation)."""
    parts = arg.split()
    if len(parts) != 2 or parts[0].lower() not in ("on", "off", "delete") or not parts[1].lstrip("#").isdigit():
        return _usage(f"/rule {arg}".strip())
    action, rule_id = parts[0].lower(), int(parts[1].lstrip("#"))
    if action == "delete":
        return _out(tools.call("delete_rule", {"rule_id": rule_id, "confirm": True}))
    return _out(tools.call("set_rule_enabled", {"rule_id": rule_id, "enabled": action == "on"}))


def _slash_profile(arg: str):
    if not arg:
        return _out(tools.call("get_focus_profile"))
    if arg.lower() == "explain":
        return _out(tools.call("explain_focus_profile"))
    if arg.lower() == "apply":
        return _out(tools.call("apply_focus_profile"))
    return _out(tools.call("set_focus_profile", {"text": arg}))  # saved exactly as typed


def _slash_autoreply(arg: str):
    """/autoreply · /autoreply <text> · /autoreply on|off|delete N"""
    if not arg:
        return _out(tools.call("list_auto_replies"))
    parts = arg.split()
    if len(parts) == 2 and parts[0].lower() in ("on", "off", "delete") and parts[1].lstrip("#").isdigit():
        action, ar_id = parts[0].lower(), int(parts[1].lstrip("#"))
        if action == "delete":
            return _out(tools.call("delete_auto_reply", {"auto_reply_id": ar_id}))
        return _out(tools.call("set_auto_reply_enabled", {"auto_reply_id": ar_id, "enabled": action == "on"}))
    # Anything else is the reply text for 1:1 messages and @mentions. A leading time is the end time:
    # "/autoreply 18:00 Visiting a client, I'll reply tonight."
    until, _, rest = arg.partition(" ")
    if re.fullmatch(r"\d{1,2}:\d{2}", until) and rest.strip():
        return _out(tools.call("add_auto_reply", {"reply": rest.strip(), "until": until}))
    return _out(tools.call("add_auto_reply", {"reply": arg}))


# Filters that /search and /summary understand, anywhere in the text:
#   from:carol   in:"Tax App"   3h / 2d / 3w (the last N hours, days, weeks)   today
_FILTER = re.compile(r'(?<!\S)(?:(from|in):(?:"([^"]+)"|(\S+))|(\d+(?:\.\d+)?)([hdw])|(today))(?!\S)', re.I)


def _filters(arg: str) -> tuple[dict, str]:
    """'release from:carol in:"Tax App" 2w' → ({'sender': 'carol', 'space': 'Tax App', 'hours': 336}, 'release')."""
    found: dict = {}
    for key, quoted, plain, number, unit, today in _FILTER.findall(arg):
        if key:
            found["sender" if key.lower() == "from" else "space"] = quoted or plain
        elif number:
            found["hours"] = float(number) * {"h": 1, "d": 24, "w": 168}[unit.lower()]
        elif today:
            found["start"] = datetime.now().date().isoformat()
    return found, " ".join(_FILTER.sub(" ", arg).split())


def _slash_search(arg: str):
    """/search release, blockers from:carol in:"Tax App" 2w"""
    filters, words = _filters(arg)
    if not words and not filters:
        return _usage("/search")
    return _out(tools.call("search_messages", {"words": words, **filters}))


def _slash_summary(arg: str):
    """/summary (last 7 days) · /summary 3h · /summary today · /summary held · /summary from:bob 2w · in:Random"""
    filters, rest = _filters(arg)
    rest = rest.lower()
    if rest in ("held", "quiet"):
        filters["scope"] = "held"
    elif rest not in ("", "all", "week"):
        return _usage(f"/summary {arg}")
    return _out(tools.call("summarize", filters))


# Slash commands: instant, free, and they work when the AI is down. The text after the command is
# passed as typed (e.g. "/profile Only outages are urgent." is saved word for word).
SLASH_COMMANDS = {
    "/help": lambda arg: (render("chat/help.md", llm_ready=llm.is_configured()), []),
    "/status": lambda arg: _out(tools.call("get_status")),
    "/rules": lambda arg: _out(tools.call("list_rules")),
    "/rule": _slash_rule,
    "/profile": _slash_profile,
    "/watch": lambda arg: _out(tools.call("watch", {"text": arg}) if arg else tools.call("list_watches")),
    "/unwatch": lambda arg: _out(tools.call("unwatch", {"text": arg})) if arg else _usage("/unwatch"),
    "/topic": lambda arg: _out(tools.call("watch", {"text": arg, "kind": "topic"}) if arg else tools.call("list_watches")),
    "/summary": _slash_summary,
    "/autoreply": _slash_autoreply,
    "/search": _slash_search,
    "/pending": lambda arg: _out(tools.call("pending_replies")),
    "/privacy": lambda arg: _out(tools.call("get_privacy")),
    "/exclude": lambda arg: _out(tools.call("set_space_excluded", {"space": arg})) if arg else _usage("/exclude"),
    "/include": lambda arg: _out(tools.call("set_space_excluded", {"space": arg, "excluded": False})) if arg else _usage("/include"),
    "/new": lambda arg: (topics.start_new() and render("chat/topic_started.md"), []),
    "/ping": lambda arg: (render("chat/ping.md", **_ping()), []),
}


def _ping() -> dict:
    """Answer /ping: proves the laptop app is running, and when it last checked Webex."""
    from listener import poller  # imported here: shared/ shouldn't depend on listener/ at import time
    last = poller.last_ok_at
    seconds = int((parse_webex(now_webex_utc()) - parse_webex(last)).total_seconds()) if last else None
    return {"seconds": seconds, "error": poller.last_error or ""}


def _slash(text: str) -> tuple[str, list]:
    command, _, arg = text.strip().partition(" ")
    handler = SLASH_COMMANDS.get(command.lower())
    return handler(arg.strip()) if handler else _usage(text.strip())


def _system_prompt() -> str:
    now = datetime.now().astimezone()
    return render("prompts/assistant.md", user_name=db.kv_get("my_display_name") or "the user",
                  now=now.strftime("%A %Y-%m-%d %H:%M"), today=now.date().isoformat(),
                  timezone=now.strftime("%Z"))


def _history() -> list[dict]:
    """Recent user/assistant turns in OpenAI's message format (alerts and notices left out)."""
    # Only the current chat topic (D-23): follow-ups work, old conversations aren't sent again.
    turns = db.list_chat(limit=config.AGENT_HISTORY_TURNS, roles=("user", "assistant"), topic_id=db.current_topic_id())
    turns = [t for t in turns if not (t["role"] == "user" and t["text"].startswith("/"))]
    # Replies that listed messages keep a text-free note in ai_text; that's all the model gets (D-28).
    return [{"role": t["role"], "content": t["text"] if t["ai_text"] is None else t["ai_text"]} for t in turns]


def _tool_message(call_id: str, outcome: dict) -> dict:
    """The tool result the model sees. Results with message text send only `for_ai` (D-28)."""
    payload = outcome.get("for_ai") or {k: outcome.get(k) for k in ("display", "data", "error")
                                        if outcome.get(k) is not None}
    content = json.dumps(payload, default=str, ensure_ascii=False)
    if len(content) > MAX_TOOL_RESULT_CHARS:
        content = content[:MAX_TOOL_RESULT_CHARS] + "… (truncated)"
    return {"role": "tool", "tool_call_id": call_id, "content": content}


def _shown_directly(outcomes: list[tuple[str, dict]]) -> Answer | None:
    """If the last tools returned message text, the app shows their `display` itself: the model never saw
    the text, so it can't repeat it. A search that only led to another such tool (search → answer,
    search → mark) is left out. Returns None when the model's own words should be shown."""
    last: list[tuple[str, dict]] = []
    for name, outcome in reversed(outcomes):
        if not outcome.get("for_ai"):
            break
        last.insert(0, (name, outcome))
    if not last:
        return None
    if last[-1][0] != "search_messages":
        last = [(n, o) for n, o in last if n != "search_messages"]
    return Answer(render("chat/answer.md", answer="\n\n".join(o["display"] for _, o in last)),
                  [], "\n".join(o["for_ai"]["note"] for _, o in last))


def _shown_or(outcomes: list[tuple[str, dict]], cards: list, otherwise: str) -> Answer:
    """The AI stopped after a tool already found something: show that rather than only an error."""
    shown = _shown_directly(outcomes)
    return Answer(shown.markdown, cards, shown.ai_text) if shown else Answer(otherwise, cards)


def reply(text: str) -> tuple[str, list]:
    """answer() as (markdown, cards)."""
    out = answer(text)
    return out.markdown, out.cards


def answer(text: str) -> Answer:
    """Compute the assistant's reply to A's message. Never raises.

    Expects A's turn to already be stored in chat_messages (it's the last turn of the history).
    """
    text = text.strip()
    if text.startswith("/"):
        return Answer(*_slash(text))
    if not llm.is_configured():
        return Answer(render("chat/llm_unavailable.md", reason="no OpenAI API key is set up"), [])

    messages = _history()
    if not messages or messages[-1] != {"role": "user", "content": text}:
        messages.append({"role": "user", "content": text})
    cards: list = []
    outcomes: list[tuple[str, dict]] = []
    specs = tools.openai_specs()
    topic_id = db.current_topic_id()
    try:
        system = _system_prompt()
        with llm.request():  # one question = one request against the usage caps, however many steps
            for _ in range(config.AGENT_MAX_STEPS):
                step = llm.chat(system, messages, specs)
                if not step["tool_calls"]:
                    written = (step["text"] or "").strip()
                    shown = _shown_directly(outcomes)
                    if not written and not shown:
                        break
                    topics.counted(topic_id)
                    if shown:
                        return Answer(shown.markdown, cards, shown.ai_text)
                    if written.strip(" .") == "OFF_TOPIC":
                        return Answer(render("chat/off_topic.md"), cards)
                    return Answer(render("chat/answer.md", answer=written), cards)
                messages.append(step["message"])
                for call in step["tool_calls"]:
                    log(f"[agent] tool {call['name']}({json.dumps(call['args'], ensure_ascii=False)[:200]})")
                    outcome = tools.call(call["name"], call["args"])
                    outcomes.append((call["name"], outcome))
                    cards.extend(outcome.get("cards") or [])
                    messages.append(_tool_message(call["id"], outcome))
        return _shown_or(outcomes, cards, render("chat/not_understood.md"))
    except llm.LimitReached as exc:
        return Answer(render("chat/ai_limit.md", reason=str(exc), usage=llm.usage()), cards)
    except llm.LLMUnavailable as exc:
        log(f"[agent] LLM unavailable: {exc}")
        return _shown_or(outcomes, cards, render("chat/llm_unavailable.md", reason=str(exc)))
    except Exception as exc:
        log(f"[error] agent failed: {exc!r}")
        return Answer(render("chat/error.md", message=f"Something went wrong: {exc}"), cards)

