"""What the model receives when tools return messages (D-28). Use cases: UC-3 search, UC-4 written answer,
UC-10 pending replies, UC-11 privacy. A fake model records everything it is sent."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from shared import agent, db, llm, privacy, triage_ai
from shared.timeutil import to_webex_utc
from tests.conftest import make_message
from tests.test_agent import fake_llm  # noqa: F401

SECRET = "salary review for dana@corp.com, call 604-555-1234"


@pytest.fixture
def hr_message(tmp_db):
    created = to_webex_utc(datetime.now(timezone.utc) - timedelta(hours=1))
    db.insert_message(make_message("m1", room="HR", text=SECRET, created=created, mentioned=1))
    privacy.set_excluded("HR", True)


def _ask(question):
    """Like the app: store the question, answer it, store the reply."""
    db.add_chat("user", question, "ui")
    out = agent.answer(question)
    db.add_chat("assistant", out.markdown, "system", cards=out.cards, ai_text=out.ai_text)
    return out


def _nothing_leaked(seen):
    sent = json.dumps(seen)
    assert "salary review" not in sent and "dana@corp.com" not in sent and "604-555" not in sent


@pytest.mark.parametrize("tool", [("search_messages", {"words": "salary"}), ("pending_replies", {})])
def test_listed_messages_are_shown_but_not_sent(fake_llm, hr_message, tool):  # noqa: F811
    script, seen = fake_llm
    script += [tool, "Done."]
    out = _ask("what about that review?")
    assert "salary review" in out.markdown and "Done." not in out.markdown
    script.append("Sure.")
    _ask("thanks, what else can you do?")  # the follow-up sends the chat history
    assert len(seen) == 3
    _nothing_leaked(seen)


@pytest.mark.parametrize("command", ["/search salary", "/pending"])
def test_quick_command_results_stay_out_of_later_questions(fake_llm, hr_message, command):  # noqa: F811
    script, seen = fake_llm
    assert "salary review" in _ask(command).markdown
    script.append("Sure.")
    _ask("what else can you do?")
    assert "Showed the user 1" in json.dumps(seen)  # the model still knows what happened
    _nothing_leaked(seen)


def test_result_is_shown_even_if_the_ai_then_fails(fake_llm, hr_message):  # noqa: F811
    script, _ = fake_llm
    script += [("search_messages", {"words": "salary"}), llm.LLMUnavailable("timeout")]
    assert "salary review" in _ask("find the review").markdown


def test_search_then_answer_shows_the_answer_only(fake_llm, tmp_db, monkeypatch):  # noqa: F811
    script, seen = fake_llm
    created = to_webex_utc(datetime.now(timezone.utc) - timedelta(hours=1))
    db.insert_message(make_message("m2", text="release moved to Friday, ask bob@corp.com", created=created))
    monkeypatch.setattr(llm, "extract", lambda *a, **k: {"answer": "It moved to Friday.", "cited": [1]})
    script += [("search_messages", {"words": "release"}),
               ("answer_from_messages", {"question": "when?", "words": "release"}), "Done."]
    out = _ask("when is the release?")
    assert "It moved to Friday." in out.markdown and "nothing was sent" not in out.markdown
    assert "bob@corp.com" not in json.dumps(seen)  # the quoted source isn't sent back unredacted


def test_corrections_from_excluded_spaces_are_not_examples(hr_message):
    row = {**db.get_message("m1"), "label": "high"}
    assert triage_ai._examples([row]) == []
    privacy.set_excluded("HR", False)
    assert "dana@corp.com" not in triage_ai._examples([row])[0]["text"]
