"""The one tool registry: everything the assistant (and the UI) can do.

A "tool" is a plain Python function. @tool registers it with:
- a description (the docstring; the model reads it to decide when to call the tool),
- a JSON Schema for its arguments (built from the type hints by pydantic).

Every tool returns {"data": ..., "display": <text rendered from templates/chat/...>, "cards": [...]}.
`display` is the ready-made reply (so wording comes from templates), `data` is for the model and the
UI, and `cards` are rich UI widgets. On bad input a tool raises ToolError; call() turns that into
{"error": ..., "display": ...} so the model can explain or retry.

Keep descriptions short and concrete with an example: older models pick tools worse with long text.
"""

import inspect
from dataclasses import dataclass
from typing import Callable, Literal

from pydantic import ValidationError, create_model

from shared import config, db, llm, privacy, profile_rules, search, summary, triage_ai
from shared.log import log
from shared.notifier import message_card
from shared.rules import describe, evaluate, keyword_terms
from shared.templates import render
from shared.timeutil import (describe_period, now_webex_utc, parse_until, parse_webex, period_bounds, short_local,
                             to_webex_utc)


class ToolError(Exception):
    """Bad input or a missing thing; the message is shown to the user."""


@dataclass
class Tool:
    name: str
    fn: Callable
    description: str
    schema: dict
    args_model: type


TOOLS: dict[str, Tool] = {}


def _clean_schema(schema: dict) -> dict:
    """Drop pydantic's 'title' noise; models don't need it."""
    schema.pop("title", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
    return schema


def tool(fn: Callable) -> Callable:
    params = inspect.signature(fn).parameters
    fields = {name: (p.annotation, ... if p.default is inspect.Parameter.empty else p.default)
              for name, p in params.items()}
    args_model = create_model(f"{fn.__name__}_args", **fields)
    TOOLS[fn.__name__] = Tool(fn.__name__, fn, inspect.getdoc(fn) or "",
                              _clean_schema(args_model.model_json_schema()), args_model)
    return fn


def call(name: str, args: dict | None = None) -> dict:
    """Run a tool by name with validated arguments. Never raises."""
    entry = TOOLS.get(name)
    if not entry:
        return _error(f"There's no tool called {name}.")
    try:
        validated = entry.args_model(**(args or {}))
        return entry.fn(**validated.model_dump())
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        return _error(f"Invalid arguments for {name}: {problems}")
    except (ToolError, ValueError) as exc:
        return _error(str(exc))
    except Exception as exc:
        log(f"[error] tool {name} failed: {exc!r}")
        return _error(f"Something went wrong running {name}: {exc}")


def _error(message: str) -> dict:
    return {"error": message, "display": render("chat/error.md", message=message), "data": None, "cards": []}


def openai_specs() -> list[dict]:
    return [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.schema}}
            for t in TOOLS.values()]


def result(display: str, data=None, cards: list | None = None, for_ai: dict | None = None) -> dict:
    """for_ai: set it when `display` / `data` contain message text. The model then gets only `for_ai`, never
    the text, and the app shows `display` to the user itself (D-28). for_ai["note"] is also what the chat
    history keeps of this reply for later AI questions."""
    return {"data": data, "display": display, "cards": cards or [], "for_ai": for_ai}


def _shown(note: str, rows: list[dict] | None = None) -> dict:
    """for_ai for a list of messages: what was shown, without any text. Ids let mark_message work."""
    return {"shown_to_user": True, "note": note, "message_ids": [r["id"] for r in (rows or [])[:5]]}


# --- views (plain dicts for templates, the UI, and the model) ---

def rule_view(rule: dict) -> dict:
    return {"id": rule["id"], "category": rule["category"], "match_type": rule["match_type"],
            "value": rule["value"], "enabled": bool(rule["enabled"]), "label": describe(rule),
            "name": rule.get("label") or "", "source": rule.get("source") or "",
            "many": len(keyword_terms(rule["value"])) > 1 if rule["match_type"] == "keyword" else False}


def rule_card(rule: dict) -> dict:
    return {"type": "rule", **rule_view(rule)}


def message_view(row: dict) -> dict:
    return {"id": row["id"], "time": short_local(row["created"]), "created": row["created"],
            "sender": row.get("person_name") or row.get("person_email") or "?",
            "sender_email": row.get("person_email") or "", "space": row.get("room_title") or "",
            "is_direct": row.get("room_type") == "direct", "text": row.get("text") or "",
            "category": row["category"], "reason": row["reason"], "decided_by": row["decided_by"],
            "mentioned_me": bool(row["mentioned_me"]), "source": row.get("source") or "live",
            "notified": bool(row.get("notified_at")), "feedback": row.get("feedback")}


def _period(start: str, end: str):
    try:
        return period_bounds(start or None, end or None)
    except ValueError:
        raise ToolError("Dates must look like 2026-10-26 or 2026-10-26T14:00.") from None


def _recent_period(start: str, end: str, hours: float = 0):
    """Summaries and search: the last N hours, or the dates given, or else the last DEFAULT_DAYS_BACK days."""
    from datetime import datetime, timedelta
    now = datetime.now().astimezone()
    if hours and hours > 0:
        return now - timedelta(hours=hours), now
    if start or end:
        return _period(start, end)
    return now - timedelta(days=config.DEFAULT_DAYS_BACK), now


def status_view() -> dict:
    """Today at a glance: how many messages notified / were stored, active rules and auto-replies."""
    start_dt, end_dt = period_bounds(None, None)
    counts = db.count_by_category(to_webex_utc(start_dt), to_webex_utc(end_dt))
    now = now_webex_utc()
    from shared.auto_reply import is_active
    return {"notified": counts.get("high", 0), "stored": counts.get("regular", 0),
            "rules": len(db.list_rules(enabled_only=True)),
            "auto_replies": sum(1 for a in db.list_auto_replies() if is_active(a, now)),
            "ai_ready": llm.is_configured(), "ai_triage": triage_ai.enabled()}


# === Status ===

@tool
def get_status() -> dict:
    """Today at a glance: messages that notified me, messages stored without a notification, how many
    rules and auto-replies are active. Example: "status", "how's today looking?"."""
    view = status_view()
    return result(render("chat/status.md", **view), view)


# === Rules ===

@tool
def list_rules() -> dict:
    """List all my rules (with ids and on/off state). Use it to find a rule's id before changing it."""
    rules = [rule_view(r) for r in db.list_rules()]
    return result(render("chat/rules_list.md", rules=rules), rules,
                  [rule_card(r) for r in db.list_rules()])


@tool
def add_rule(category: Literal["high", "regular"],
             match_type: Literal["sender", "space", "keyword", "mention", "topic"], value: str = "") -> dict:
    """Add a triage rule. category: 'high' (notify me) or 'regular' (hold for the summary).
    match_type: 'sender' (value = an email; use find_contacts first if you only have a name),
    'space' (value = exact space title; use find_spaces), 'keyword' (value = word in the text),
    'mention' (no value; when I'm @mentioned), 'topic' (value = a subject in plain words; the AI turns it
    into keywords once). Example: "notify me when Bob writes" -> find_contacts("Bob"), then add_rule("high", "sender", "bob@x.com")."""
    try:
        if match_type == "topic" and value.strip():  # stored as keywords, so messages are matched without AI
            rule = db.add_rule(category, "keyword", ", ".join(profile_rules.expand_topic(value)), label=value)
        else:
            rule = db.add_rule(category, match_type, value)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    view = rule_view(rule)
    return result(render("chat/rule_added.md", rule=view), view, [rule_card(rule)])


@tool
def set_rule_enabled(rule_id: int, enabled: bool) -> dict:
    """Pause (enabled=false) or resume (enabled=true) a rule without deleting it. Use list_rules for ids."""
    if not db.set_rule_enabled(rule_id, enabled):
        raise ToolError(f"There's no rule #{rule_id}. Say \"show my rules\" to see them.")
    rule = db.get_rule(rule_id)
    return result(render("chat/rule_toggled.md", rule=rule_view(rule)), rule_view(rule), [rule_card(rule)])


@tool
def delete_rule(rule_id: int, confirm: bool = False) -> dict:
    """Delete a rule. First call with confirm=false: it asks the user to confirm. Only after the user
    says yes, call again with confirm=true."""
    rule = db.get_rule(rule_id)
    if not rule:
        raise ToolError(f"There's no rule #{rule_id}. Say \"show my rules\" to see them.")
    if not confirm:
        return result(render("chat/rule_delete_confirm.md", rule=rule_view(rule)),
                      {"needs_confirmation": True, "rule": rule_view(rule)})
    db.delete_rule(rule_id)
    return result(render("chat/rule_removed.md", rule=rule_view(rule)), {"deleted": rule_view(rule)})


@tool
def test_rule(text: str, sender_email: str = "", space: str = "", mentioned: bool = False) -> dict:
    """Dry run with my current rules (no AI): would a message like this notify me, and why?
    Nothing is stored. Example: "if carol@x.com says 'server down' in Team Chat, would I get pinged?"."""
    message = {"person_email": sender_email, "room_title": space, "room_id": "", "text": text,
               "mentioned_me": int(mentioned)}
    category, reason, decided_by = evaluate(message, db.list_rules(enabled_only=True))
    data = {"category": category, "reason": reason, "decided_by": decided_by,
            "ai_would_decide": decided_by == "default" and not mentioned and triage_ai.enabled(),
            "text": text, "sender": sender_email, "space": space}
    return result(render("chat/rule_test.md", **data), data)


@tool
def find_contacts(query: str) -> dict:
    """Look up people by part of their name or email (people who messaged me, then the Webex directory).
    Use before add_rule(sender) when you only have a name."""
    people = db.known_contacts(query)
    if not people and len(query) >= 3:
        from shared import webex_client as wx
        try:
            people = [{"email": p["emails"][0], "name": p.get("displayName"), "messages": 0}
                      for p in wx.search_people(query) if p.get("emails")]
        except Exception as exc:
            log(f"[warn] Webex people search failed: {exc}")
    return result(render("chat/contacts.md", query=query, people=people), people)


@tool
def find_spaces(query: str = "") -> dict:
    """Look up spaces I've received messages in, by part of the title. Use before add_rule(space)."""
    spaces = db.known_spaces(query)
    return result(render("chat/spaces.md", query=query, spaces=spaces), spaces)


# === Messages & triage ===

def _fetch_older_if_needed(start_utc: str, sender: str, space: str) -> dict | None:
    """If the period starts before the app started listening, fetch the missing part from Webex (D-23)."""
    started = db.kv_get("poll_started_at") or ""
    if not started or start_utc >= started:
        return None
    from shared import history
    return history.ensure(start_utc, space=space, sender=sender)


def _search(words: str, sender: str, space: str, hours: float, start: str, end: str, limit: int,
            fetch_older: bool) -> dict:
    """Shared by search_messages and answer_from_messages: fetch older history if needed, then search."""
    start_dt, end_dt = _recent_period(start, end, hours)
    start_utc, end_utc = to_webex_utc(start_dt), to_webex_utc(end_dt)
    fetched = _fetch_older_if_needed(start_utc, sender, space) if fetch_older else None
    found = search.find(words, start_utc, end_utc, sender=sender, space=space, limit=limit)
    return {"period": describe_period(start_dt, end_dt), "found": found, "fetched": fetched}


@tool
def search_messages(words: str = "", sender: str = "", space: str = "", hours: float = 0, start: str = "",
                    end: str = "", limit: int = 20, fetch_older: bool = True) -> dict:
    """Find messages on this computer (no AI reads them). words: comma-separated words to look for;
    add synonyms (word forms match by themselves), e.g. "tax app, taxation, release, deadline". Empty = any.
    sender / space: partial name. hours: the last N hours; start / end: local dates ('2026-10-26').
    Nothing given = the last 7 days. Older periods are fetched from Webex first (fetch_older).
    Examples: "who talked about the tax app progress?" -> search_messages(words="tax app, taxation,
    progress, release, 进度"); "what did Carol say today?" -> search_messages(sender="carol", start=<today>)."""
    out = _search(words, sender, space, hours, start, end, max(1, min(limit, 50)), fetch_older)
    rows = out["found"]["messages"]
    messages = [{**message_view(r), "matched": r["matched"]} for r in rows]
    data = {"period": out["period"], "count": len(messages), "total": out["found"]["total"],
            "terms": out["found"]["terms"], "messages": messages, "fetched": out["fetched"],
            "filters": {k: v for k, v in (("sender", sender), ("space", space)) if v}}
    looked_for = "; ".join(f"{k}: {v}" for k, v in (("words", words), ("sender", sender), ("space", space)) if v)
    note = f"Showed the user {len(messages)} of {data['total']} matching messages ({looked_for or 'any message'}; {out['period']})."
    return result(render("chat/messages_list.md", **data), data, [message_card(r) for r in rows[:5]],
                  for_ai=_shown(note, rows))


@tool
def answer_from_messages(question: str, words: str = "", sender: str = "", space: str = "", hours: float = 0,
                         start: str = "", end: str = "") -> dict:
    """Answer a question from the matching messages, written by the AI, with the messages it used.
    This SENDS those messages to the AI, so use it only when the user wants a written answer ("summarize
    what they said about...", "so what's the status?"), usually after search_messages.
    Same search arguments as search_messages."""
    out = _search(words, sender, space, hours, start, end, config.AI_MAX_MESSAGES, True)
    rows, left_out = privacy.allowed(out["found"]["messages"])
    data = {"question": question, "period": out["period"], "count": len(rows), "answer": "", "cited": [],
            "sources": privacy.sources(rows, left_out), "fetched": out["fetched"]}
    if not rows:
        return result(render("chat/search_answer.md", **data), data)
    lines = [f"[{i}] {short_local(r['created'])} {r['person_name'] or r['person_email']} in {r['room_title']}: "
             f"{privacy.redact(r['text'])}" for i, r in enumerate(reversed(rows), 1)]
    schema = {"type": "object", "required": ["answer", "cited"], "properties": {
        "answer": {"type": "string", "description": "The answer in 1-5 sentences, only from these messages."},
        "cited": {"type": "array", "items": {"type": "integer"}, "description": "Numbers of the messages used."}}}
    try:
        reply = llm.extract(render("prompts/answer.md", period=out["period"]),
                            f"Question: {question}\n\nMessages:\n" + "\n".join(lines),
                            "submit_answer", "Record the answer to the question.", schema)
    except llm.LLMUnavailable as exc:
        raise ToolError(f"The AI isn't available ({exc}). The messages are still listed by search_messages.") from None
    ordered = list(reversed(rows))
    data["answer"] = reply.get("answer", "")
    data["cited"] = [message_view(ordered[i - 1]) for i in reply.get("cited", []) if 1 <= i <= len(ordered)][:8]
    # The display quotes the cited messages unredacted, so the model only gets back the answer it wrote.
    return result(render("chat/search_answer.md", **data), data, for_ai=_shown(data["answer"]))


@tool
def get_triage_stats(start: str = "", end: str = "") -> dict:
    """How many messages were high vs. regular, how many I reviewed, and how accurate triage was
    (based on my corrections). Dates like search_messages; empty = today."""
    start_dt, end_dt = _period(start, end)
    stats = db.triage_stats(to_webex_utc(start_dt), to_webex_utc(end_dt))
    stats["period"] = describe_period(start_dt, end_dt)
    return result(render("chat/triage_stats.md", **stats), stats)


@tool
def mark_message(message_id: str, label: Literal["correct", "should_be_high", "should_be_regular"]) -> dict:
    """Record my verdict on how a message was categorized (improves AI triage). Get the id from
    search_messages. Example: "Carol's last message was actually important" -> label='should_be_high'."""
    try:
        row = db.set_feedback(message_id, label)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    if not row:
        raise ToolError("I couldn't find that message. Try searching for it first.")
    from shared import events
    view = message_view(row)
    events.publish("message_updated", view)
    return result(render("chat/feedback_saved.md", message=view), view, [message_card(row)],
                  for_ai=_shown(f"Saved the user's verdict ({label}) on that message."))


@tool
def pending_replies(days: int = 7) -> dict:
    """Messages waiting for my answer: 1:1 messages and @mentions from others that I haven't replied to in
    that space (no AI). Example: "what do I still need to answer?" -> pending_replies()."""
    from datetime import datetime, timedelta
    start = datetime.now().astimezone() - timedelta(days=max(1, min(days, 30)))
    rows = db.pending_replies(to_webex_utc(start))
    data = {"days": days, "count": len(rows), "messages": [message_view(r) for r in rows]}
    return result(render("chat/pending_replies.md", **data), data, [message_card(r) for r in rows[:5]],
                  for_ai=_shown(f"Showed the user {len(rows)} messages waiting for an answer (last {days} days).", rows))


# === Privacy (what may be sent to the AI, D-23) ===

def privacy_view() -> dict:
    return {"excluded": privacy.excluded_spaces(), "redact": config.REDACT, "usage": llm.usage(),
            "max_messages": config.AI_MAX_MESSAGES, "ai_triage": triage_ai.enabled()}


@tool
def get_privacy() -> dict:
    """What may be sent to the AI: excluded spaces, redaction, today's AI usage and limits.
    Example: "what do you send to the AI?"."""
    view = privacy_view()
    return result(render("chat/privacy.md", **view), view)


@tool
def set_space_excluded(space: str, excluded: bool = True) -> dict:
    """Never send a space's messages to the AI (excluded=true), or allow it again (false). Its messages
    are still stored and searchable on this computer. Use find_spaces for the exact title.
    Example: "never send the HR space to the AI" -> set_space_excluded("HR")."""
    if not space.strip():
        raise ToolError("Which space? Give its name.")
    privacy.set_excluded(space.strip(), excluded)
    view = {**privacy_view(), "space": space.strip(), "excluded_now": excluded}
    return result(render("chat/privacy.md", **view), view)


# === Summaries ===

@tool
def summarize(hours: float = 0, start: str = "", end: str = "", sender: str = "", space: str = "",
              scope: Literal["held", "all"] = "all") -> dict:
    """Write and save a summary (with links to download it as a text or Word file). Sends the messages
    to the AI. hours: the last N hours. start / end: local dates like '2026-10-26' or '2026-10-26T14:00'.
    Nothing given = the last 7 days. sender / space: only one person or one space (partial name).
    scope 'held' = only messages that didn't notify me; 'all' = everything (default).
    Examples: "what happened in the last 3 hours?" -> summarize(hours=3); "what did the Tax App space
    talk about this week?" -> summarize(space="Tax App"); "what did Bob say?" -> summarize(sender="Bob")."""
    start_dt, end_dt = _recent_period(start, end, hours)
    _fetch_older_if_needed(to_webex_utc(start_dt), sender, space)
    row = summary.generate(start_dt, end_dt, scope, "on_demand", sender, space)
    view = summary.summary_view(row)
    return result(render("chat/summary_ready.md", summary=row["markdown"], downloads=view["downloads"]),
                  view, [summary.summary_card(row)])


@tool
def list_summaries(kind: Literal["", "on_demand", "focus_session", "end_of_day"] = "", limit: int = 10) -> dict:
    """List saved summaries, newest first. kind: '' for all (the others are kinds made by older versions)."""
    rows = [summary.summary_view(r) for r in db.list_summaries(kind or None, max(1, min(limit, 50)))]
    for r in rows:
        del r["markdown"]
    return result(render("chat/summaries_list.md", summaries=rows), rows)


@tool
def get_summary(summary_id: int) -> dict:
    """Show one saved summary by id (see list_summaries)."""
    row = db.get_summary(summary_id)
    if not row:
        raise ToolError(f"There's no summary #{summary_id}.")
    view = summary.summary_view(row)
    return result(render("chat/summary_ready.md", summary=row["markdown"], downloads=view["downloads"]),
                  view, [summary.summary_card(row)])


@tool
def email_summary(summary_id: int) -> dict:
    """Email a saved summary to me. (For now this writes the email to the outbox folder.)"""
    from shared import emailer
    row = db.get_summary(summary_id)
    if not row:
        raise ToolError(f"There's no summary #{summary_id}.")
    where = emailer.send_summary(row)
    data = {"summary_id": summary_id, "to": emailer.recipient(), "outbox_path": where}
    return result(render("chat/email_sent.md", **data), data)


# === What I pay attention to: focus profile, watched keywords and topics ===

def _watches() -> dict:
    """What A watches for, besides who-sent-it rules: single keywords, topics (a keyword rule with a
    label, made from a phrase), and the rules made from the focus profile."""
    rules = [rule_view(r) for r in db.list_rules() if r["match_type"] in ("keyword", "topic")]
    mine = [r for r in rules if r["source"] != "profile"]
    return {"keywords": [r for r in mine if r["match_type"] == "keyword" and not r["name"]],
            "topics": [r for r in mine if r["match_type"] == "topic" or r["name"]],
            "profile_rules": [rule_view(r) for r in db.list_rules() if r.get("source") == "profile"]}


def _profile_data() -> dict:
    return {"profile": triage_ai.get_profile(), "ai_triage_on": triage_ai.enabled(),
            "corrections": db.count_feedback(), "pending": profile_rules.get_pending(), **_watches()}


@tool
def get_focus_profile() -> dict:
    """Show what I pay attention to: my focus profile (what's urgent to me, used by AI triage), the
    keywords and topics I watch, and how many corrections the AI has learned from."""
    data = _profile_data()
    return result(render("chat/focus_profile.md", updated=False, **data), data)


@tool
def set_focus_profile(text: str) -> dict:
    """Save my focus profile (what's urgent to me, in my words) and propose keyword/people rules from it.
    Nothing changes until I confirm with apply_focus_profile. Keep the user's own words.
    Example: "outages and anything from Bob are urgent; social chat isn't"."""
    if len(text.strip()) < 10:
        raise ToolError("The focus profile should be a sentence or two about what's urgent for you.")
    triage_ai.set_profile(text)
    proposal = profile_rules.propose(text)  # one AI call now; incoming messages are then matched without AI
    data = {**_profile_data(), "proposed": proposal is not None}
    return result(render("chat/profile_proposal.md", **data), data)


@tool
def apply_focus_profile() -> dict:
    """Save the rules proposed from my focus profile (replaces earlier profile rules). Call it only
    after I said yes to the proposal. Example: "yes, save them"."""
    rules = profile_rules.apply_pending()
    if rules is None:
        raise ToolError("There's no proposal to save. Describe what's urgent to you first, e.g. /profile outages and anything from Bob.")
    views = [rule_view(r) for r in rules]
    return result(render("chat/profile_applied.md", rules=views), views, [rule_card(r) for r in rules[:5]])


@tool
def explain_focus_profile() -> dict:
    """The AI's own summary of what it treats as urgent for me vs. what can wait, based on my focus
    profile, rules, and corrections. Example: "what do you think is important to me?"."""
    explained = triage_ai.explain()
    data = {"profile": triage_ai.get_profile(), "ai_written": explained is not None,
            "urgent": [], "can_wait": [], "learned": [], **(explained or {})}
    return result(render("chat/profile_explained.md", **data), data)


@tool
def list_watches() -> dict:
    """List the keywords and topics I watch (keyword = exact text in a message; topic = a subject the
    AI judges). Example: "what words am I watching?"."""
    data = _watches()
    return result(render("chat/watch_list.md", **data), data)


@tool
def watch(text: str, kind: Literal["keyword", "topic"] = "keyword") -> dict:
    """Always notify me about messages with this keyword (whole word, case-insensitive) or about this
    topic (the AI turns it into a list of keywords once). Example: "watch for the word outage" ->
    watch("outage"); "tell me about anything on the Q3 launch" -> watch("the Q3 launch", "topic")."""
    text = text.strip()
    if not text:
        raise ToolError("Tell me the word or topic to watch, e.g. /watch outage")
    if kind == "topic":
        existing = next((r for r in db.list_rules() if r.get("label", "").lower() == text.lower()
                         and r["match_type"] == "keyword"), None)
        if not existing:
            rule = db.add_rule("high", "keyword", ", ".join(profile_rules.expand_topic(text)), label=text)
            view = rule_view(rule)
            return result(render("chat/watch_added.md", rule=view, already=False), view, [rule_card(rule)])
    else:
        existing = next((r for r in db.list_rules() if r["match_type"] == kind and r["value"].lower() == text.lower()), None)
    if existing:
        if not existing["enabled"]:
            db.set_rule_enabled(existing["id"], True)
        view = rule_view(db.get_rule(existing["id"]))
        return result(render("chat/watch_added.md", rule=view, already=True), view, [rule_card(view)])
    try:
        rule = db.add_rule("high", kind, text)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    view = rule_view(rule)
    return result(render("chat/watch_added.md", rule=view, already=False), view, [rule_card(rule)])


@tool
def unwatch(text: str) -> dict:
    """Stop watching a keyword or topic (removes that keyword/topic rule). Example: "stop watching outage"."""
    wanted = text.strip().lower()
    matches = [r for r in db.list_rules() if r["match_type"] in ("keyword", "topic")
               and wanted in (r["value"].lower(), (r.get("label") or "").lower())]
    if not matches:
        raise ToolError(f"You're not watching \"{text.strip()}\". Type /watch to see what you're watching.")
    for r in matches:
        db.delete_rule(r["id"])
    views = [rule_view(r) for r in matches]
    return result(render("chat/watch_removed.md", rules=views), views)


# === Auto-replies: answer people as me, e.g. while I'm away (no AI; see shared/auto_reply.py) ===

def auto_reply_view(ar: dict) -> dict:
    from shared.auto_reply import is_active
    until = ar.get("until") or ""
    return {"id": ar["id"], "match_type": ar["match_type"], "value": ar["value"], "reply": ar["reply"],
            "until": short_local(until) if until else "", "until_utc": until, "enabled": bool(ar["enabled"]),
            "active": is_active(ar, now_webex_utc()), "ended": bool(until and until <= now_webex_utc())}


def _auto_reply_or_error(auto_reply_id: int) -> dict:
    ar = db.get_auto_reply(auto_reply_id)
    if not ar:
        raise ToolError(f"There's no auto-reply #{auto_reply_id}. Type /autoreply to see them.")
    return ar


@tool
def list_auto_replies() -> dict:
    """List my auto-replies (automatic answers sent as me). Example: "what are my auto-replies?"."""
    views = [auto_reply_view(a) for a in db.list_auto_replies()]
    data = {"auto_replies": views, "cooldown_hours": config.AUTO_REPLY_COOLDOWN_HOURS}
    return result(render("chat/auto_replies_list.md", **data), data)


@tool
def add_auto_reply(reply: str, match_type: Literal["direct_or_mention", "sender", "space", "keyword"] = "direct_or_mention",
                   value: str = "", until: str = "") -> dict:
    """Automatically answer people as me. reply = the text to send. match_type: 'direct_or_mention'
    (1:1 messages and @mentions; no value), 'sender' (value = email; use find_contacts), 'space'
    (value = space title), 'keyword' (value = words, comma-separated). until: when it stops by itself,
    '18:00' or '2026-12-31T18:00' ('' = no end). Example: "visiting a client until 6pm, tell people
    I'll reply tonight" -> add_auto_reply(reply="Visiting a client, I'll reply tonight.", until="18:00")."""
    try:
        ar = auto_reply_view(db.add_auto_reply(reply, match_type, value, parse_until(until)))
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    preview = render("notify/auto_reply.md", reply=ar["reply"], sender="", first_name="", is_direct=True)
    return result(render("chat/auto_reply_added.md", ar=ar, preview=preview), ar)


@tool
def set_auto_reply_enabled(auto_reply_id: int, enabled: bool) -> dict:
    """Pause (enabled=false) or resume (enabled=true) an auto-reply by its number."""
    ar = _auto_reply_or_error(auto_reply_id)
    db.set_auto_reply_enabled(auto_reply_id, enabled)
    view = auto_reply_view(db.get_auto_reply(auto_reply_id))
    return result(render("chat/auto_reply_changed.md", ar=view, action="on" if enabled else "paused"), view)


@tool
def delete_auto_reply(auto_reply_id: int) -> dict:
    """Delete an auto-reply by its number. Example: "stop the auto-reply" -> list_auto_replies, then this."""
    view = auto_reply_view(_auto_reply_or_error(auto_reply_id))
    db.delete_auto_reply(auto_reply_id)
    return result(render("chat/auto_reply_changed.md", ar=view, action="deleted"), view)


# --- helpers used by the UI API (not exposed to the model) ---

def preview_rule(category: str, match_type: str, value: str) -> dict:
    """Which of today's messages would change category if this rule existed? (Topic rules need AI: skipped.)"""
    try:
        category, match_type, value = db.validate_rule(category, match_type, value)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    if match_type == "topic":
        return {"supported": False, "changed": [], "checked": 0}
    start_dt, end_dt = period_bounds(None, None)
    rows = [r for r in db.query_messages(start_utc=to_webex_utc(start_dt), end_utc=to_webex_utc(end_dt), limit=1000)
            if r["category"] != "self"]
    rules = db.list_rules(enabled_only=True)
    candidate = {"id": max([r["id"] for r in rules], default=0) + 1, "category": category,
                 "match_type": match_type, "value": value, "enabled": 1}
    changed = []
    for row in rows:
        new_category, new_reason, decided_by = evaluate(row, rules + [candidate])
        if decided_by == "default" and row["decided_by"] == "ai":
            continue  # no rule matched; the AI's decision would stand
        if new_category != row["category"]:
            changed.append({**message_view(row), "new_category": new_category, "new_reason": new_reason})
    return {"supported": True, "changed": changed, "checked": len(rows)}
