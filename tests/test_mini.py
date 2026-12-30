"""Tests for the minimal version (mini/): rules, the message flow, and chat commands.

Webex, the AI, and desktop notifications are replaced by fakes, so no network is needed.
"""

import tomllib

import pytest

from mini import config, llm, main, notify, store, triage, webex
from mini.text import say

ME, SPACE, TEAM = "me-id", "assistant-room", "team-room"


@pytest.fixture
def app(tmp_path, monkeypatch):
    """A fresh database, fake Webex posting, no AI, and recorded notifications."""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "mini.db")
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    main.STATE.update(me=ME, assistant_room=SPACE)
    posts, alerts = [], []

    def fake_post(room_id, markdown):
        msg_id = f"post-{len(posts)}"
        posts.append(markdown)
        store.mark_seen(msg_id)
        return msg_id

    monkeypatch.setattr(webex, "post", fake_post)
    monkeypatch.setattr(notify, "show", lambda title, body: alerts.append((title, body)))
    return posts, alerts


_counter = iter(range(10_000))


def message(text, sender="bob@example.com", person=None, room=TEAM, mentioned=False):
    n = next(_counter)
    return {"id": f"m{n}", "roomId": room, "personId": person or sender, "personEmail": sender,
            "text": text, "created": f"2099-01-01T00:00:{n % 60:02d}.000Z",
            "mentionedPeople": [ME] if mentioned else []}


def chat(text):
    return main.process_message(message(text, sender="me@example.com", person=ME, room=SPACE), {"title": "Webex Assistant"})


def incoming(text, room_title="Team", **kw):
    return main.process_message(message(text, **kw), {"title": room_title})


# --- rules (pure) ---

def rule(id, category, match_type, value=""):
    return {"id": id, "category": category, "match_type": match_type, "value": value}


def msg_row(text="hi", sender="c@x.com", space="Team", mentioned=False):
    return {"text": text, "person_email": sender, "room_title": space, "mentioned_me": mentioned}


def test_high_beats_regular_and_ties_go_to_oldest():
    rules = [rule(1, "regular", "space", "team"), rule(2, "high", "keyword", "outage"), rule(3, "high", "sender", "c@x.com")]
    assert triage.evaluate(msg_row("outage!"), rules) == ("high", "rule#2 keyword=outage")


def test_mention_is_high_only_when_no_rule_matches():
    assert triage.evaluate(msg_row(mentioned=True), []) == ("high", "default:mention")
    assert triage.evaluate(msg_row(mentioned=True), [rule(1, "regular", "space", "team")])[0] == "regular"
    assert triage.evaluate(msg_row(), []) == ("regular", "default")


# --- message flow ---

def test_high_message_alerts_only_while_focus_is_on(app):
    posts, alerts = app
    chat("/high keyword outage")
    assert incoming("prod outage now") == "high"
    assert alerts == []  # focus is off: stored, no alert

    chat("/focus on")
    assert incoming("another outage") == "high"
    assert len(alerts) == 1 and "another outage" in alerts[0][1]
    assert posts[-1].startswith("🔔")  # alert header


def test_regular_message_is_held_and_summarized_at_focus_off(app):
    posts, alerts = app
    chat("/focus on")
    assert incoming("lunch anyone?") == "regular"
    assert alerts == []
    chat("/focus off")
    assert "lunch anyone?" in posts[-1]


def test_own_messages_and_posts_are_not_triaged(app):
    posts, _ = app
    assert incoming("my own note", sender="me@example.com", person=ME) == "self"
    chat("/help")
    assert main.process_message({"id": "post-0", "roomId": SPACE, "personId": ME, "created": "x"}, {}) == "skip"


def test_rule_commands(app):
    posts, _ = app
    chat("/high sender bob@example.com")
    chat("/regular mention")
    chat("/rules")
    assert "#1" in posts[-1] and "#2" in posts[-1]
    chat("/delete 1")
    assert posts[-1].endswith(say("chat.rule_deleted", id=1))
    chat("/high nonsense")
    assert posts[-1].endswith(say("chat.rule_usage"))


def test_questions_without_ai_explain_how_to_enable_it(app):
    posts, _ = app
    chat("what did Bob say?")
    assert posts[-1].endswith(say("chat.no_ai"))


def test_ai_triage_decides_when_no_rule_matches(app, monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "test")
    monkeypatch.setattr(config, "AI_TRIAGE", True)
    monkeypatch.setattr(llm, "chat", lambda system, user, timeout=30: "high: reports an outage")
    assert incoming("the site is down") == "high"
    row = store.messages_since("2000", ("high",))[-1]
    assert row["reason"] == "ai: reports an outage"


def test_every_text_entry_formats():
    """Each entry in text.toml fills with dummy values (catches typos in {placeholders})."""
    with open(config.HERE / "text.toml", "rb") as f:
        texts = tomllib.load(f)
    dummy = {k: "x" for k in ("body", "sender", "space", "text", "reason", "since", "id", "label",
                               "match_type", "value", "period", "count", "error", "command", "name",
                               "title", "focus", "profile")}
    for section, entries in texts.items():
        for key in entries:
            assert say(f"{section}.{key}", **dummy)
