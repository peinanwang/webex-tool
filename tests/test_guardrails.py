"""Guardrails and helpers around the assistant (D-23). Each test names the use case it demonstrates.

- "Don't let it answer unrelated questions"       → OFF_TOPIC → a fixed reply
- "Don't let one person burn the AI budget"       → hourly / daily request caps; quick commands still work
- "How many follow-ups after 'what happened?'"    → chat topics: 5 follow-ups or 30 minutes, then fresh
- "What do I still need to answer?"               → pending replies, no AI
- "Is the app on my laptop running?" (phone)      → /ping, online note, late answers
"""

from datetime import datetime, timedelta, timezone

import pytest

from listener import assistant
from shared import agent, config, db, llm, topics
from tests.conftest import make_message


@pytest.fixture
def fake_model(tmp_db, monkeypatch):
    """The model answers every question with `answer["text"]`; each call goes through the real caps."""
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")
    answer = {"text": "Here you go."}
    seen = []

    monkeypatch.setattr(llm, "_get_client", lambda: None)  # no network

    def chat(system, messages, tools=None, model=None):
        llm._maybe_charge()
        seen.append(messages[:])
        return {"text": answer["text"], "tool_calls": [], "message": {"role": "assistant", "content": answer["text"]}}
    monkeypatch.setattr(llm, "chat", chat)
    return answer, seen


def ask(text):
    """Like the app: maybe start a topic, store the question, reply, store the answer."""
    topics.before_question(text)
    db.add_chat("user", text, "ui")
    out = agent.reply(text)[0]
    db.add_chat("assistant", out, "system")
    return out


def test_off_topic_questions_get_a_fixed_reply(fake_model):
    answer, _ = fake_model
    answer["text"] = "OFF_TOPIC"
    assert "I can only help with your Webex messages" in ask("what's the weather in Paris?")


def test_hourly_cap_blocks_ai_but_not_quick_commands(fake_model, monkeypatch):
    monkeypatch.setattr(config, "AI_MAX_PER_HOUR", 2)
    assert ask("q1") and ask("q2")
    out = ask("q3")
    assert "Hourly limit of 2 AI requests reached" in out and "2/2 this hour" in out
    assert "Today so far" in agent.reply("/status")[0]        # no AI needed
    assert llm.usage()["hour"] == 2


def test_one_question_counts_once_however_many_model_steps(tmp_db, monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_get_client", lambda: None)
    steps = iter([{"text": "", "tool_calls": [{"id": "1", "name": "list_rules", "args": {}}],
                   "message": {"role": "assistant", "content": ""}},
                  {"text": "Done.", "tool_calls": [], "message": {}}])
    def chat(system, messages, tools=None, model=None):
        llm._maybe_charge()
        return next(steps)
    monkeypatch.setattr(llm, "chat", chat)
    assert "Done." in ask("show my rules")
    assert llm.usage()["hour"] == 1


def test_follow_ups_stay_in_one_topic_then_start_fresh(fake_model, monkeypatch):
    _, seen = fake_model
    monkeypatch.setattr(config, "TOPIC_MAX_TURNS", 2)
    ask("what happened today?")
    ask("and from Bob?")
    assert len(seen[-1]) == 3                      # the first Q, its answer, the follow-up
    ask("anything else?")
    note = topics.before_question("what about the tax app?")
    assert "New topic" in note and "2 follow-ups" in note
    db.add_chat("user", "what about the tax app?", "ui")
    agent.reply("what about the tax app?")
    assert seen[-1] == [{"role": "user", "content": "what about the tax app?"}]   # old turns not sent


def test_old_topic_times_out(fake_model, monkeypatch):
    ask("what happened today?")
    with db.connect() as conn:
        conn.execute("UPDATE chat_topics SET started_at = '2020-01-01T00:00:00.000Z'")
    assert "over 30 minutes ago" in topics.before_question("next question")


def test_new_chat_command(fake_model):
    ask("what happened today?")
    before = db.current_topic_id()
    assert "New chat" in agent.reply("/new")[0] and db.current_topic_id() != before


def test_pending_replies(tmp_db):
    t = lambda m: (datetime.now(timezone.utc) - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    db.insert_message(make_message("q1", room="Bob Chen", room_type="direct", text="Can you review?", created=t(30)))
    db.insert_message(make_message("q2", room="Team", text="@you which date?", mentioned=1, created=t(20)))
    db.insert_message(make_message("q3", room="Team", text="lunch?", created=t(10)))          # not for me
    db.insert_message(make_message("a1", room="Team", text="Friday.", category="self", decided_by="self",
                                   reason="self", created=t(5)))                                # I answered q2
    db.insert_message(make_message("q4", room="Carol", room_type="direct", text="🤖 **Auto-reply**: away", created=t(3)))
    out = agent.reply("/pending")[0]
    assert "1 waiting" in out and "Can you review?" in out and "which date" not in out and "away" not in out


def test_ping_and_late_answers(tmp_db, monkeypatch):
    from listener import poller
    monkeypatch.setattr(poller, "last_ok_at", (datetime.now(timezone.utc) - timedelta(seconds=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    assert "🟢 Online: last checked Webex" in agent.reply("/ping")[0]
    posted = []
    monkeypatch.setattr(assistant, "start_reply", lambda text, note="": posted.append(note))
    old = (datetime.now(timezone.utc) - timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    assistant.on_user_message({"id": "w1", "text": "what did I miss?", "created": old})
    assert "Late answer" in posted[0] and "45 min ago" in posted[0]


def test_privacy_commands(tmp_db):
    assert "no excluded spaces" in agent.reply("/privacy")[0]
    assert "🔒 **HR** will never be sent" in agent.reply("/exclude HR")[0]
    assert "Never sent: HR" in agent.reply("/privacy")[0]
    assert "🔓 **HR** may be sent" in agent.reply("/include HR")[0]
