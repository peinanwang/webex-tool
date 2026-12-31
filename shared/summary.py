"""Summaries of any period, made when the user asks (by time, person, or space).

How one is made:
1. build_input(): the stored messages for the period, grouped by space, oldest first.
2. The LLM returns structured JSON (headline, highlights, by_space, action_items) through
   llm.extract(), guided by templates/prompts/summarize.md.
3. templates/summary/summary.md turns that JSON into the final text. The model decides *what* to
   say, and the template decides *how it looks*.
4. The result is saved in the `summaries` table.

Without an LLM (no key, or the API is down) we still produce a summary: the same template, filled
with the latest messages per space instead of AI-written points.

Scopes: 'held' = only messages that didn't notify ("what did I miss?"); 'all' = everything, including
notified messages and A's own replies ("what happened?"). Filters: one person (sender) and/or one space.
Privacy (D-23): excluded spaces are left out, text is redacted, at most AI_MAX_MESSAGES are sent, and the
summary says what was sent (`sources`).
"""

import json
from datetime import date, datetime, timedelta

from shared import config, db, events, llm, privacy
from shared.log import log
from shared.templates import render
from shared.timeutil import (day_start, describe_period, parse_webex, short_local, to_local_display,
                             to_webex_utc)

# focus_session / end_of_day: kinds made by older versions (focus mode and the daily summary were removed).
KIND_LABELS = {"on_demand": "Summary", "focus_session": "While you were focused", "end_of_day": "End of day"}

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "One sentence: the most important thing in this period."},
        "highlights": {"type": "array", "items": {"type": "string"},
                       "description": "2-5 key points across all spaces, most important first."},
        "by_space": {"type": "array", "description": "One entry per space that had something worth noting.",
                     "items": {"type": "object", "properties": {
                         "space": {"type": "string"},
                         "points": {"type": "array", "items": {"type": "string"}}},
                         "required": ["space", "points"]}},
        "action_items": {"type": "array", "description": "Things the user needs to do or answer.",
                         "items": {"type": "object", "properties": {
                             "what": {"type": "string"}, "who": {"type": "string", "description": "who asked"},
                             "due": {"type": "string", "description": "deadline if stated, else empty"}},
                             "required": ["what", "who", "due"]}},
    },
    "required": ["headline", "highlights", "by_space", "action_items"],
}


def build_input(start_dt: datetime, end_dt: datetime, scope: str, sender: str = "", space: str = "") -> dict:
    start_utc, end_utc = to_webex_utc(start_dt), to_webex_utc(end_dt)
    cap = config.AI_MAX_MESSAGES
    # Newest first, so if there are too many we keep the most recent ones; then back to time order.
    rows = db.query_messages(categories=["regular"] if scope == "held" else None, start_utc=start_utc,
                             end_utc=end_utc, sender=sender or None, space=space or None, limit=5000)
    # Counts cover everything in the period and filters, also for 'held' (counting needs no AI).
    counts = _counts(rows if scope != "held" else db.query_messages(
        start_utc=start_utc, end_utc=end_utc, sender=sender or None, space=space or None, limit=5000))
    rows, left_out = privacy.allowed(rows)
    truncated, total = len(rows) > cap, len(rows)
    rows = list(reversed(rows[:cap]))
    spaces: dict[str, dict] = {}
    for row in rows:
        title = "Direct message with " + (row["room_title"] or "?") if row["room_type"] == "direct" else row["room_title"]
        group = spaces.setdefault(row["room_id"], {"space": title, "messages": []})
        group["messages"].append({
            "time": short_local(row["created"]),
            "sender": "me" if row["category"] == "self" else (row["person_name"] or row["person_email"]),
            "text": privacy.redact(row["text"]), "category": row["category"],
            "mentioned_me": bool(row["mentioned_me"])})
    oldest = db.oldest_message_time()
    return {
        "period": describe_period(start_dt, end_dt), "scope": scope,
        "counts": counts,
        "message_count": len(rows), "truncated": truncated, "total": total, "max": cap,
        "filters": {k: v for k, v in (("sender", sender), ("space", space)) if v},
        "sources": privacy.sources(rows, left_out),
        "data_starts_at": to_local_display(oldest) if oldest and oldest > start_utc else None,
        "spaces": list(spaces.values()),
    }


def _counts(rows: list[dict]) -> dict:
    """high = actually notified (messages fetched later never notified), regular = stored quietly, self = mine."""
    counts = {"high": 0, "regular": 0, "self": 0}
    for row in rows:
        kind = row["category"]
        if kind == "high" and row.get("source") == "fetched":
            kind = "regular"
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def _fallback_data(inp: dict) -> dict:
    """No LLM: list the latest messages per space so the summary is still useful."""
    by_space = [{"space": s["space"],
                 "points": [f"{m['sender']}: {m['text'][:140]}" for m in s["messages"][-3:]]} for s in inp["spaces"]]
    headline = render("summary/fallback_headline.txt", messages=inp["message_count"], spaces=len(inp["spaces"])).strip()
    return {"headline": headline,
            "highlights": [], "by_space": by_space, "action_items": [], "ai_written": False}


def _write(inp: dict, kind: str) -> tuple[str, dict | None]:
    common = {"kind": kind, "kind_label": KIND_LABELS[kind], "period": inp["period"], "scope": inp["scope"],
              "counts": inp["counts"], "truncated": inp["truncated"], "data_starts_at": inp["data_starts_at"],
              "total": inp["total"], "max": inp["max"], "filters": inp["filters"], "sources": None}
    if inp["message_count"] == 0:
        return render("summary/empty.md", **common), None
    data = None
    if llm.is_configured():
        try:
            sent = {k: inp[k] for k in ("period", "scope", "filters", "spaces")}  # only what the AI needs
            data = llm.extract(render("prompts/summarize.md", scope=inp["scope"], kind=kind, period=inp["period"]),
                               json.dumps(sent, ensure_ascii=False), "submit_summary",
                               "Record the summary of these Webex messages.", SCHEMA)
            data["ai_written"] = True
            common["sources"] = inp["sources"]
        except llm.LLMUnavailable as exc:
            log(f"[summary] AI unavailable ({exc}); using the plain fallback")
    data = data or _fallback_data(inp)
    values = {**common, "headline": data.get("headline", ""), "highlights": data.get("highlights", []),
              "by_space": data.get("by_space", []), "action_items": data.get("action_items", []),
              "ai_written": data.get("ai_written", False)}
    return render("summary/summary.md", **values), data


def generate(start_dt: datetime, end_dt: datetime, scope: str = "all", kind: str = "on_demand",
             sender: str = "", space: str = "") -> dict:
    """Make and save a summary. Returns the saved row (with `markdown`)."""
    if scope not in ("held", "all"):
        raise ValueError("scope must be 'held' or 'all'")
    inp = build_input(start_dt, end_dt, scope, sender, space)
    markdown, data = _write(inp, kind)
    row = db.add_summary(kind, to_webex_utc(start_dt), to_webex_utc(end_dt), scope, markdown, data, inp["filters"])
    events.publish("summary_created", summary_view(row))
    return row


def regenerate(summary_id: int) -> dict:
    row = db.get_summary(summary_id)
    if not row:
        raise ValueError(f"No summary with id {summary_id}.")
    filters = json.loads(row.get("filters") or "{}")
    markdown, data = _write(build_input(parse_webex(row["period_start"]), parse_webex(row["period_end"]),
                                        row["scope"], filters.get("sender", ""), filters.get("space", "")), row["kind"])
    db.update_summary(summary_id, markdown, data)
    row = db.get_summary(summary_id)
    events.publish("summary_created", summary_view(row))
    return row


def summary_view(row: dict) -> dict:
    return {"id": row["id"], "kind": row["kind"], "kind_label": KIND_LABELS[row["kind"]], "scope": row["scope"],
            "period": describe_period(parse_webex(row["period_start"]), parse_webex(row["period_end"])),
            "period_start": row["period_start"], "period_end": row["period_end"],
            "filters": json.loads(row.get("filters") or "{}"),
            "markdown": row["markdown"], "created": row["created_at"],
            "delivered_at": row["delivered_at"], "delivered_to": row["delivered_to"],
            # Links to download it as a file (served by listener/api.py, on this computer only).
            "downloads": {fmt: f"{config.UI_URL}/api/summaries/{row['id']}/download?format={fmt}"
                          for fmt in ("txt", "docx")}}


def summary_card(row: dict) -> dict:
    v = summary_view(row)
    return {"type": "summary", "id": v["id"], "kind_label": v["kind_label"], "period": v["period"]}
