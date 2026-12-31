"""Search, on-demand history fetch, summary filters and privacy (D-23).

Use cases:
- "Who talked about the tax app progress?" → local full-text search (FTS5, D-26) with AI-picked words,
  nothing sent to the AI. Word forms match (release / released), accents don't matter (French).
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
            ("m5", "bob@x.com", "Bob Chen", "Random", "la déclaration d'impôts de l'app est prête", ago(days=2)),
            ("m6", "erin@x.com", "Erin Wu", "Team", "the product demo is ready", ago(days=3))]
    for id, email, name, room, text, created in rows:
        db.insert_message(make_message(id, email=email, name=name, room=room, text=text, created=created))
    return rows


def test_search_ranks_messages_with_more_terms_first(week):
    found = search.find("tax app, taxation, impot, release", ago(days=7), ago(seconds=0))
    ids = [m["id"] for m in found["messages"]]
    assert ids[0] == "m2" and found["messages"][0]["matched"] == ["taxation", "release"]  # two terms beat one
    assert set(ids) == {"m1", "m2", "m5"}      # "impot" finds "impôts": accents and plurals don't matter
    assert "m6" not in ids                     # "app" alone isn't a term we asked for; "product" ≠ "prod"


def test_search_matches_word_forms_and_phrases(tmp_db):
    """UC-3: the AI says "release"; Carol wrote "released". "tax app" is a phrase, not two loose words."""
    for id, text in (("r1", "we released the build yesterday"), ("r2", "releasing tomorrow"),
                     ("r3", "the app for tax season"), ("r4", "Tax-App: done")):
        db.insert_message(make_message(id, text=text, created=ago(hours=1)))
    def ids(words):
        return {m["id"] for m in search.find(words, ago(days=1), ago(seconds=0))["messages"]}
    assert ids("release") == {"r1", "r2"}
    assert ids("tax app") == {"r4"}            # in this order; punctuation between is fine
    assert ids('prod: "down" (*') == set()     # query syntax characters are just text, no error


def test_search_ranks_more_terms_above_a_rare_word(tmp_db):
    """UC-3: a message with two of the terms beats one with a single rare term (BM25 alone would flip them)."""
    for i in range(5):
        db.insert_message(make_message(f"n{i}", text=f"tax app standup notes {i}", created=ago(hours=5 + i)))
    db.insert_message(make_message("rare", text="taxation", created=ago(hours=1)))
    db.insert_message(make_message("both", text="QA found blockers in the tax app, the release may slip to Jan 15",
                                   created=ago(hours=2)))
    found = search.find("tax app, taxation, release", ago(days=1), ago(seconds=0))
    assert found["messages"][0]["id"] == "both" and found["messages"][0]["matched"] == ["tax app", "release"]
    assert found["total"] == 7


def test_search_index_follows_deletes_and_retention(tmp_db):
    db.insert_message(make_message("old", text="outage in the old days", created=ago(days=30)))
    db.insert_message(make_message("new", text="outage today", created=ago(hours=1)))
    assert {m["id"] for m in search.find("outage", ago(days=60), ago(seconds=0))["messages"]} == {"old", "new"}
    db.delete_messages_before(ago(days=7))
    assert {m["id"] for m in search.find("outage", ago(days=60), ago(seconds=0))["messages"]} == {"new"}
    db.init_db()  # a restart rebuilds the index; results stay the same
    assert search.find("outage", ago(days=60), ago(seconds=0))["total"] == 1


def test_search_without_fts5_falls_back_to_a_scan(week, monkeypatch):
    monkeypatch.setattr(db, "HAS_FTS", False)
    found = search.find("taxation, release", ago(days=7), ago(seconds=0))
    assert [m["id"] for m in found["messages"]] == ["m2"]


def test_search_tool_lists_locally_and_says_nothing_was_sent(week):
    out = tools.call("search_messages", {"words": "tax app, impot", "space": "Tax App"})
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


def test_search_quick_command_with_filters(week, monkeypatch):
    """UC-3 with no AI: /search words from:person in:space and a period, all typed."""
    from shared import agent
    assert agent._filters('release from:carol in:"Tax App" 2w') == (
        {"sender": "carol", "space": "Tax App", "hours": 336.0}, "release")
    assert agent._filters("blockers 3h today")[0]["hours"] == 3.0
    calls = []
    monkeypatch.setattr(agent.tools, "call", lambda name, args=None: calls.append((name, args)) or {"data": {}, "display": "ok"})
    agent.reply('/search taxation, release from:carol in:"Tax App" 2d')
    agent.reply("/summary from:bob 2w")
    agent.reply("/summary 3h")
    assert calls == [("search_messages", {"words": "taxation, release", "sender": "carol", "space": "Tax App", "hours": 48.0}),
                     ("summarize", {"sender": "bob", "hours": 336.0}),
                     ("summarize", {"hours": 3.0})]


def test_search_quick_command_finds_filtered_messages(week):
    from shared import agent
    reply, _ = agent.reply("/search tax app, taxation, release from:carol")
    assert "updated the taxation release checklist" in reply and "Tax app beta slips" not in reply
