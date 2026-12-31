"""The pipeline: routing, and "notify when a rule (or an @mention) says so" (D-21). Run: pytest

Use cases (docs/USE_CASES.md): UC-6 notify me about what matters (a Notify rule alerts right away, an
@mention alerts with no rule); own messages and our own posts are never triaged.
"""

import pytest

from listener import pipeline
from shared import db


# --- pipeline: no Webex calls; the full message is passed in and alerts are captured ---

@pytest.fixture
def pipe(tmp_db, monkeypatch):
    db.kv_set("my_person_id", "A")
    db.kv_set("assistant_room_id", "room-assistant")
    pipeline._room_cache.update({"room-1": {"title": "Bob Chen", "type": "direct"},
                                 "room-group": {"title": "Team Chat", "type": "group"}})
    pipeline._name_cache.update({"B": "Bob Chen", "C": "Carol Diaz", "A": "Alex"})
    alerts, chats = [], []
    monkeypatch.setattr(pipeline.notifier, "notify", lambda row: alerts.append(row["id"]) or ["desktop"])
    monkeypatch.setattr(pipeline.assistant, "on_user_message", lambda msg: chats.append(msg["text"]))
    db.add_rule("high", "sender", "b@x.com")
    return alerts, chats


def _webex_msg(id, person_id="B", email="b@x.com", room="room-1", text="hi", mentions=()):
    return {"id": id, "roomId": room, "roomType": "group" if room != "room-1" else "direct", "personId": person_id,
            "personEmail": email, "text": text, "created": "2026-10-26T10:00:00.000Z",
            "mentionedPeople": list(mentions)}


def test_notify_rule_notifies_right_away(pipe):
    """Use case: "tell me when Bob writes" — no mode to turn on first."""
    alerts, _ = pipe
    assert pipeline.process_message("m1", _webex_msg("m1")) == "high"
    assert alerts == ["m1"]
    row = db.get_message("m1")
    assert row["person_name"] == "Bob Chen" and row["source"] == "live"


def test_mention_in_a_group_space_is_high(pipe):
    alerts, _ = pipe
    msg = _webex_msg("m1", "C", "c@x.com", room="room-group", mentions=["A"])
    assert pipeline.process_message("m1", msg) == "high"
    assert db.get_message("m1")["reason"] == "default:mention"
    assert alerts == ["m1"]


def test_regular_and_self_never_notify(pipe):
    alerts, _ = pipe
    assert pipeline.process_message("m1", _webex_msg("m1", "C", "c@x.com")) == "regular"
    assert pipeline.process_message("m2", _webex_msg("m2", "A", "a@x.com")) == "self"
    assert alerts == []


def test_assistant_space_routing(pipe):
    _, chats = pipe
    assert pipeline.process_message("m1", _webex_msg("m1", "A", "a@x.com", room="room-assistant",
                                                     text="show my rules")) == "assistant"
    assert chats == ["show my rules"]
    assert not db.message_exists("m1")  # chat turns aren't triaged messages

    db.add_app_post("m2")  # something we posted ourselves
    assert pipeline.process_message("m2", _webex_msg("m2", "A", "a@x.com", room="room-assistant")) == "skipped:own-post"
    assert chats == ["show my rules"]


def test_ai_triage_decides_unmatched_messages(pipe, monkeypatch):
    monkeypatch.setattr(pipeline.triage_ai, "enabled", lambda: True)
    monkeypatch.setattr(pipeline.triage_ai, "classify", lambda row: ("high", "ai: reports an outage", "ai"))
    assert pipeline.process_message("m1", _webex_msg("m1", "C", "c@x.com", text="prod is down")) == "high"
    assert db.get_message("m1")["decided_by"] == "ai"
    # A matching rule always beats the AI:
    assert pipeline.process_message("m2", _webex_msg("m2")) == "high"
    assert db.get_message("m2")["decided_by"] == "rule"


def test_ai_unavailable_falls_back_to_default(pipe, monkeypatch):
    monkeypatch.setattr(pipeline.triage_ai, "enabled", lambda: True)
    monkeypatch.setattr(pipeline.triage_ai, "classify", lambda row: None)
    assert pipeline.process_message("m1", _webex_msg("m1", "C", "c@x.com")) == "regular"
    assert db.get_message("m1")["reason"] == "default"


# --- the Webex Assistant space ---

def test_space_posts_get_a_header_but_the_ui_thread_does_not(tmp_db, monkeypatch):
    from shared import assistant_space
    sent = []
    db.kv_set("assistant_room_id", "room-assistant")
    monkeypatch.setattr(assistant_space.wx, "user_send", lambda md, room: sent.append(md) or {"id": "w1"})
    row = assistant_space.post("✅ Added rule #1", role="assistant")
    assistant_space.post("🔔 Bob messaged you", role="notice")
    assert sent[0].startswith("🤖 **Webex Assistant**\n✅ Added rule #1")
    assert sent[1].startswith("🔔 **Webex Assistant**")
    assert db.list_chat()[0]["text"] == "✅ Added rule #1" and row["text"] == "✅ Added rule #1"
    assistant_space.mirror_user_text("show my rules")  # A's own words: no header
    assert sent[2] == "show my rules"


def test_space_is_found_by_title(tmp_db, monkeypatch):
    from shared import assistant_space
    db.kv_set("my_person_id", "A")
    rooms = [{"id": "r1", "title": "Webex Assistant", "creatorId": "X"},
             {"id": "r2", "title": "Webex Assistant", "creatorId": "A"},
             {"id": "r3", "title": "Team", "creatorId": "A"}]
    monkeypatch.setattr(assistant_space.wx, "list_group_rooms", lambda: rooms)
    assert assistant_space.find_space() == "r2"  # the one A created wins
    monkeypatch.setattr(assistant_space.wx, "list_group_rooms", lambda: rooms[2:])
    with pytest.raises(assistant_space.SpaceNotFound, match="create a space"):
        assistant_space.find_space()
    assert assistant_space.room_id() is None
