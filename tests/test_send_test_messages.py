from scripts.send_test_messages import DEFAULT_FILE, load_cases, markdown_for, verdict


def test_bundled_cases_are_valid():
    cases = load_cases(DEFAULT_FILE)
    assert len(cases) >= 10
    assert {c["from"] for c in cases} == {"b", "c"}


def test_mention_markdown():
    case = {"text": "approve my PR?", "mention": True}
    assert markdown_for(case, "a@example.com", "Ann") == "<@personEmail:a@example.com|Ann> approve my PR?"
    assert markdown_for({"text": "hi"}, "a@example.com", "Ann") == "hi"


def test_verdict():
    assert verdict("high", None) == "missed"
    assert verdict("high", {"category": "high"}) == "ok"
    assert verdict("high", {"category": "regular"}) == "wrong"
    assert verdict("any", {"category": "regular"}) == "ok"


def test_end_to_end_with_fake_webex(tmp_db, tmp_path, monkeypatch, capsys):
    """Send two cases through a fake Webex; the 'app' stores one as high, misses the other."""
    import sys
    import pytest
    from scripts import send_test_messages as s
    from shared import db, webex_client
    from tests.conftest import make_message

    cases = tmp_path / "cases.yaml"
    cases.write_text("messages:\n"
                     "  - {from: b, to: direct, expect: high, text: 'prod is down'}\n"
                     "  - {from: c, to: group, mention: true, expect: high, text: 'approve?'}\n")
    posted = []

    def fake_call(token, method, path, **kw):
        if path == "/rooms":
            return {"items": [{"id": "room-g", "title": "Focus Test"}]}
        posted.append((token, kw["json"]))
        mid = f"msg{len(posted)}"
        if mid == "msg1":  # the listener "stores" only the first one
            db.insert_message(make_message(id=mid, category="high", decided_by="ai", reason="ai: outage"))
        return {"id": mid}

    monkeypatch.setattr(s, "_call", fake_call)
    monkeypatch.setattr(webex_client, "me", lambda: {"emails": ["a@example.com"], "displayName": "Ann"})
    monkeypatch.setenv("TEST_TOKEN_B", "tb")
    monkeypatch.setenv("TEST_TOKEN_C", "tc")
    monkeypatch.setattr(sys, "argv", ["x", "--file", str(cases), "--delay", "0", "--wait", "0"])
    with pytest.raises(SystemExit):
        s.main()
    assert posted[0] == ("tb", {"markdown": "prod is down", "toPersonEmail": "a@example.com"})
    assert posted[1] == ("tc", {"markdown": "<@personEmail:a@example.com|Ann> approve?", "roomId": "room-g"})
    out = capsys.readouterr().out
    assert "1 as expected · 0 different · 1 not captured" in out
