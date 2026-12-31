"""Keyword-first triage (D-18): multi-term keyword rules, topics and the focus profile turned into keywords.

Use cases (docs/USE_CASES.md): UC-6 "watch for the word outage" (whole words, both languages) and
UC-12 "describe what matters, get rules" (/profile → proposal → /profile apply).
"""

import pytest

from shared import agent, config, db, llm, profile_rules
from shared.rules import evaluate, keyword_matches, keyword_terms
from tests.conftest import make_message


def test_keyword_terms_split_on_commas_bars_and_chinese_commas():
    assert keyword_terms("Outage, 宕机 | prod down，挂了、P1") == ["outage", "宕机", "prod down", "挂了", "p1"]
    assert keyword_terms(" , ") == []


@pytest.mark.parametrize("value,text,hit", [
    ("outage", "Big OUTAGE in prod", True),
    ("outage", "two outages today", True),          # plural
    ("prod", "the product demo", False),            # whole words only
    ("prod", "prod is down", True),
    ("prod down", "is prod down again?", True),     # phrases
    ("p1", "this is a P1!", True),
    ("宕机", "线上服务宕机了", True),                  # Chinese: substring
    ("lunch, 午饭", "去吃午饭吗", True),               # any of the alternatives
    ("lunch, 午饭", "coffee?", False),
])
def test_keyword_matching(value, text, hit):
    assert keyword_matches(value, text) is hit


def test_labelled_keyword_rule_reason_uses_the_label():
    rule = {"id": 4, "category": "high", "match_type": "keyword", "value": "q3 launch, launch date",
            "label": "the Q3 launch", "enabled": 1}
    assert evaluate({"text": "when is the launch date?"}, [rule]) == ("high", "rule#4 keyword=the Q3 launch", "rule")


def test_ai_triage_and_daily_summary_are_off_by_default():
    import importlib, os
    saved = {k: os.environ.pop(k, None) for k in ("AI_TRIAGE", "RETENTION_DAYS")}
    try:
        cfg = importlib.reload(config)
        assert cfg.AI_TRIAGE is False and cfg.RETENTION_DAYS == 7 and not hasattr(cfg, "EOD_ENABLED")
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
        importlib.reload(config)


@pytest.fixture
def quiet(tmp_db, monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    return tmp_db


def test_topic_becomes_one_keyword_rule(quiet, monkeypatch):
    monkeypatch.setattr(llm, "extract", lambda *a, **k: {"group": {"label": "Q3", "keywords": ["Q3 Launch", "launch, date", "q3发布"]}})
    out = agent.reply("/topic the Q3 launch")[0]
    rule = db.list_rules()[0]
    assert (rule["match_type"], rule["label"], rule["value"]) == ("keyword", "the Q3 launch", "q3 launch, launch date, q3发布")
    assert "the topic **the Q3 launch**" in out and "q3发布" in out
    assert "Already watching" in agent.reply("/topic the q3 launch")[0]
    assert "Stopped watching" in agent.reply("/unwatch the Q3 launch")[0] and db.list_rules() == []


def test_topic_without_ai_falls_back_to_the_phrase(quiet):
    agent.reply("/topic budget review")
    assert db.list_rules()[0]["value"] == "budget review"


def test_profile_proposal_then_apply(quiet, monkeypatch):
    db.insert_message(make_message(id="m1", email="bob@example.com", name="Bob Chen"))
    db.insert_message(make_message(id="m2", room="Release Team"))
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "extract", lambda *a, **k: {
        "groups": [{"label": "outages", "keywords": ["outage", "prod down", "宕机"]}, {"label": "empty", "keywords": []}],
        "people": ["Bob", "Dana"], "spaces": ["release", "Nowhere"]})
    db.add_rule("high", "keyword", "mine")  # the user's own rule: must survive
    out = agent.reply("/profile Outages and anything from Bob or Dana are urgent")[0]
    assert "**outages**: outage, prod down, 宕机" in out and "bob@example.com" in out
    assert "Dana** _(skipped" in out and "Nowhere** _(skipped" in out and "Reply **yes**" in out
    assert len(db.list_rules()) == 1  # nothing saved before "yes"

    out = agent.reply("/profile apply")[0]
    rules = db.list_rules()
    assert [(r["match_type"], r["value"], r["source"]) for r in rules[1:]] == [
        ("keyword", "outage, prod down, 宕机", "profile"), ("sender", "bob@example.com", "profile"),
        ("space", "Release Team", "profile")]
    assert "Saved 3 rules" in out
    assert "no proposal" in agent.reply("/profile apply")[0]

    # A new profile replaces the old profile rules, never the user's own.
    monkeypatch.setattr(llm, "extract", lambda *a, **k: {"groups": [{"label": "x", "keywords": ["sev1"]}], "people": [], "spaces": []})
    agent.reply("/profile Only sev1 incidents are urgent for me")
    profile_rules.apply_pending()
    assert [r["value"] for r in db.list_rules()] == ["mine", "sev1"]
