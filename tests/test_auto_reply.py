"""Auto-replies: matching, the guards (marker, cooldown, focus, assistant space), tools and /autoreply."""

import pytest

from listener import pipeline
from shared import agent, auto_reply, config, db, focus
from tests.test_focus import _webex_msg, pipe  # noqa: F401  (pipe: the pipeline test fixture)

AR = {"id": 1, "match_type": "direct_or_mention", "value": "", "reply": "Busy until 3pm", "focus_only": 1, "enabled": 1}


@pytest.mark.parametrize("row,expected", [
    ({"room_type": "direct", "text": "hi"}, True),
    ({"room_type": "group", "text": "hi", "mentioned_me": 1}, True),
    ({"room_type": "group", "text": "hi"}, False),                       # plain group chatter: never
    ({"room_type": "direct", "text": "🤖 **Auto-reply**: busy"}, False),  # another app's auto-reply
])
def test_pick_direct_or_mention(row, expected):
    assert (auto_reply.pick(row, [AR], focus_on=True) is not None) is expected


def test_pick_respects_focus_and_types():
    assert auto_reply.pick({"room_type": "direct", "text": "hi"}, [AR], focus_on=False) is None
    always = {**AR, "focus_only": 0}
    assert auto_reply.pick({"room_type": "direct", "text": "hi"}, [always], focus_on=False) == always
    kw = {**AR, "id": 2, "match_type": "keyword", "value": "invoice, 发票"}
    assert auto_reply.pick({"room_type": "group", "text": "请开发票"}, [kw], focus_on=True) == kw
    sender = {**AR, "id": 3, "match_type": "sender", "value": "b@x.com"}
    assert auto_reply.pick({"room_type": "group", "text": "x", "person_email": "B@x.com"}, [sender], True) == sender
    assert auto_reply.pick({"room_type": "direct", "text": "hi"}, [{**AR, "enabled": 0}], True) is None


@pytest.fixture
def sent(pipe, monkeypatch):
    """The pipeline with auto-reply posts captured instead of sent to Webex."""
    posts = []
    monkeypatch.setattr(auto_reply.wx, "user_send", lambda md, room: posts.append((room, md)) or {"id": f"w{len(posts)}"})
    monkeypatch.setattr(auto_reply.assistant_space, "post", lambda md, role="assistant", **k: posts.append(("assistant", md)))
    return posts


def test_pipeline_auto_replies_once_per_person_while_focused(sent):
    db.add_auto_reply("I'm focusing until 3pm")
    pipeline.process_message("m0", _webex_msg("m0", "C", "c@x.com"))  # focus off: nothing
    assert sent == []

    focus.turn_on()
    pipeline.process_message("m1", _webex_msg("m1", "C", "c@x.com"))
    assert sent[0] == ("room-1", "🤖 **Auto-reply**: I'm focusing until 3pm")
    assert sent[1][0] == "assistant" and "Auto-replied to **Carol Diaz**" in sent[1][1]

    pipeline.process_message("m2", _webex_msg("m2", "C", "c@x.com", text="hello again"))
    assert len(sent) == 2  # cooldown: one per person per space

    pipeline.process_message("m3", _webex_msg("m3", "C", "c@x.com", room="room-group", text="lunch?"))
    assert len(sent) == 2  # group message without an @mention: no reply

    pipeline.process_message("m4", _webex_msg("m4", "C", "c@x.com", room="room-group", text="ping", mentions=["A"]))
    assert sent[2] == ("room-group", "🤖 **Auto-reply** to Carol: I'm focusing until 3pm")


def test_no_auto_reply_to_own_messages_or_markers(sent):
    db.add_auto_reply("Busy", focus_only=False)
    pipeline.process_message("m1", _webex_msg("m1", "A", "a@x.com"))                 # my own message
    pipeline.process_message("m2", _webex_msg("m2", "C", "c@x.com", text="🤖 **Auto-reply**: also busy"))
    assert sent == []


def test_cooldown_expires(sent, monkeypatch):
    db.add_auto_reply("Busy", focus_only=False)
    pipeline.process_message("m1", _webex_msg("m1", "C", "c@x.com"))
    monkeypatch.setattr(config, "AUTO_REPLY_COOLDOWN_HOURS", 0)
    pipeline.process_message("m2", _webex_msg("m2", "C", "c@x.com", text="again"))
    assert [room for room, _ in sent if room != "assistant"] == ["room-1", "room-1"]


def test_send_failure_does_not_break_the_pipeline(pipe, monkeypatch):
    db.add_auto_reply("Busy", focus_only=False)
    def boom(md, room):
        raise RuntimeError("network down")
    monkeypatch.setattr(auto_reply.wx, "user_send", boom)
    assert pipeline.process_message("m1", _webex_msg("m1", "C", "c@x.com")) == "regular"
    assert db.last_auto_reply_at("room-1", "c@x.com") is None


def test_autoreply_slash_commands(tmp_db, monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    assert "no auto-replies" in agent.reply("/autoreply")[0]
    out = agent.reply("/autoreply I'm heads-down until 3pm, back after.")[0]
    assert "Auto-reply **#1**" in out and "🤖 **Auto-reply**: I'm heads-down until 3pm, back after." in out
    assert "while focus is on" in agent.reply("/autoreply")[0]
    assert "Paused" in agent.reply("/autoreply off 1")[0] and not db.get_auto_reply(1)["enabled"]
    assert "back on" in agent.reply("/autoreply on #1")[0]
    assert "Deleted" in agent.reply("/autoreply delete 1")[0] and db.list_auto_replies() == []
    assert "no auto-reply #1" in agent.reply("/autoreply delete 1")[0]


def test_add_auto_reply_validation(tmp_db):
    with pytest.raises(ValueError):
        db.add_auto_reply("  ")
    with pytest.raises(ValueError):
        db.add_auto_reply("hi", "sender", "Bob")  # needs an email
    assert db.add_auto_reply("hi", "direct_or_mention", "ignored")["value"] == ""
