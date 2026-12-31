"""Search, on-demand history fetch, summary filters and privacy (D-23).

Use cases:
- "Who talked about the tax app progress?" → local search with AI-picked words, nothing sent to the AI.
- "What did the Tax App space discuss last month?" → older messages fetched from Webex, then searched.
- "What happened in the last 3 hours?" / "What did Bob say?" → summaries narrowed by time, person, space.
- "Never send the HR space to the AI" → excluded spaces; emails and numbers redacted.
"""

from datetime import datetime, timedelta, timezone

import pytest

from listener import pipeline, scheduler
from shared import config, db, history, llm, privacy, search, summary, tools
from tests.conftest import make_message


def ago(**delta) -> str:
    return (datetime.now(timezone.utc) - timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


@pytest.fixture
def week(tmp_db):
    rows = [("m1", "bob@x.com", "Bob Chen", "Tax App", "Tax app beta slips to Jan 15, QA found two blockers", ago(hours=2)),
            ("m2", "carol@x.com", "Carol Diaz", "Tax App", "updated the taxation release checklist", ago(days=1)),
            ("m3", "carol@x.com", "Carol Diaz", "Random", "lunch anyone?", ago(hours=1)),
            ("m4", "dana@x.com", "Dana Lee", "HR", "salary review for erin@x.com, call +1 415 555 0100", ago(hours=3)),
            ("m5", "bob@x.com", "Bob Chen", "Random", "报税 app 的进度表我更新了", ago(days=2)),
            ("m6", "erin@x.com", "Erin Wu", "Team", "the product demo is ready", ago(days=3))]
    for id, email, name, room, text, created in rows:
        db.insert_message(make_message(id, email=email, name=name, room=room, text=text, created=created))
    return rows


def test_search_scores_by_words_matched_and_handles_chinese(week):
    found = search.find("tax app, taxation, 报税, release", ago(days=7), ago(seconds=0))
    ids = [m["id"] for m in found["messages"]]
    assert ids[0] == "m2"                      # "taxation" + "release": two words beat one
    assert set(ids) == {"m1", "m2", "m5"}      # 2-character Chinese words work too
    assert "m6" not in ids                     # "app" isn't a word we asked for; "product" ≠ "prod"


def test_search_tool_lists_locally_and_says_nothing_was_sent(week):
    out = tools.call("search_messages", {"words": "tax app, 报税", "space": "Tax App"})
    assert out["data"]["count"] == 1 and "nothing was sent to the AI" in out["display"]


def test_answer_sends_only_matches_redacted_and_says_so(week, monkeypatch):
    sent = {}
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    def fake_extract(system, user, name, description, schema, **kw):
        sent["user"] = user
        return {"answer": "The beta moved to Jan 15.", "cited": [1, 2]}
    monkeypatch.setattr(llm, "extract", fake_extract)
    out = tools.call("answer_from_messages", {"question": "tax app status?", "words": "tax app, taxation, salary"})
    assert "The beta moved to Jan 15." in out["display"] and "Sent to the AI: 3 messages" in out["display"]
    assert "erin@x.com" not in sent["user"] and "[email]" in sent["user"] and "[phone]" in sent["user"]
    assert "lunch" not in sent["user"]  # only matching messages go out

    privacy.set_excluded("HR", True)
    out = tools.call("answer_from_messages", {"question": "tax app status?", "words": "tax app, taxation, salary"})
    assert "salary" not in sent["user"] and "1 from excluded spaces left out" in out["display"]


def test_summary_filters_and_privacy(week, monkeypatch):
    privacy.set_excluded("HR", True)
    inp = summary.build_input(*tools._recent_period("", "", hours=4), "all")
    assert {m["text"] for s in inp["spaces"] for m in s["messages"]} == {
        "Tax app beta slips to Jan 15, QA found two blockers", "lunch anyone?"}   # HR left out
    assert inp["sources"]["left_out"] == 1
    by_bob = summary.build_input(*tools._recent_period("", ""), "all", sender="bob")
    assert by_bob["message_count"] == 2 and by_bob["filters"] == {"sender": "bob"}
    monkeypatch.setattr(config, "AI_MAX_MESSAGES", 2)
    capped = summary.build_input(*tools._recent_period("", ""), "all")
    assert capped["truncated"] and capped["message_count"] == 2 and capped["total"] == 5


def test_redaction():
    assert privacy.redact("mail a@b.com or call +44 20 7946 0958, acct 12345678") == \
        "mail [email] or call [phone], acct [number]"


# --- fetching older messages from Webex ---

@pytest.fixture
def webex_history(tmp_db, monkeypatch):
    """A fake Webex: the Tax App space has 250 messages, one per hour, going back ~10 days."""
    db.kv_set("my_person_id", "A")
    db.kv_set("poll_started_at", ago(hours=1))   # the app has only been listening for an hour
    old = [{"id": f"old{i}", "roomId": "r-tax", "roomType": "group", "personId": "B", "personEmail": "bob@x.com",
            "text": f"tax app update {i}", "created": ago(hours=i + 2)} for i in range(250)]
    calls = []
    def before(room_id, before, max_items=100):
        calls.append(before)
        return [m for m in old if m["created"] < before][:max_items]
    monkeypatch.setattr(history.wx, "list_rooms", lambda max_items=100: [
        {"id": "r-tax", "title": "Tax App", "type": "group"}, {"id": "r-x", "title": "Random", "type": "group"}])
    monkeypatch.setattr(history.wx, "list_messages_before", before)
    monkeypatch.setattr(history.wx, "list_messages", lambda room_id, max_items=50: old[:max_items])
    pipeline._name_cache["B"] = "Bob Chen"
    return calls


def test_search_fetches_older_messages_once(webex_history):
    out = tools.call("search_messages", {"words": "tax app", "space": "Tax App", "start": ago(days=3)[:10]})
    assert out["data"]["fetched"]["fetched"] > 0 and "Fetched" in out["display"]
    row = db.get_message("old10")
    assert row["source"] == "fetched" and row["notified_at"] is None
    calls = len(webex_history)
    tools.call("search_messages", {"words": "tax app", "space": "Tax App", "start": ago(days=3)[:10]})
    assert len(webex_history) == calls          # already fetched that far back: no new calls


def test_fetch_stops_at_the_page_cap(webex_history, monkeypatch):
    monkeypatch.setattr(config, "FETCH_MAX_PAGES", 1)
    out = history.ensure(ago(days=30), space="Tax App")
    assert out["capped"] and out["fetched"] == 100


def test_fetched_messages_expire(webex_history, monkeypatch):
    history.ensure(ago(hours=10), space="Tax App")
    assert db.get_message("old3")
    with db.connect() as conn:
        conn.execute("UPDATE messages SET logged_at = datetime('now', '-2 days') WHERE source = 'fetched'")
    db.insert_message(make_message("live1", created=ago(hours=1)))
    scheduler.prune_old_messages()
    assert db.get_message("old3") is None and db.get_message("live1")
