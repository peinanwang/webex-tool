"""Polling: nothing is lost after a break or a temporary error (D-29)."""

from datetime import datetime, timedelta

import pytest

from listener import poller
from shared import db

START = "2026-10-26T10:00:00.000Z"


def at(minutes):
    return (datetime(2026, 10, 26, 10) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


@pytest.fixture
def space(tmp_db, monkeypatch):
    """One fake Webex space; `got` collects the ids that reach the pipeline."""
    messages, got = [], []
    newest_first = lambda: sorted(messages, key=lambda m: m["created"], reverse=True)  # noqa: E731
    monkeypatch.setattr(poller.wx, "list_rooms", lambda max_items: [
        {"id": "r1", "title": "Team", "lastActivity": newest_first()[0]["created"]}])
    monkeypatch.setattr(poller.wx, "list_messages", lambda room, max_items=50: newest_first()[:max_items])
    monkeypatch.setattr(poller.wx, "list_messages_before", lambda room, before, max_items=100:
                        [m for m in newest_first() if m["created"] < before][:max_items])
    monkeypatch.setattr(poller, "process_message", lambda id, msg: got.append(id))
    poller._attempts.clear()
    db.kv_set("poll_started_at", START)
    return messages, got


def test_catches_up_on_more_than_one_page(space):
    messages, got = space
    messages += [{"id": f"m{i}", "created": at(i)} for i in range(1, 321)]
    assert poller.poll_once() == 320
    assert got == [f"m{i}" for i in range(1, 321)]  # all of them, oldest first
    assert poller.poll_once() == 0


def test_a_failed_message_is_tried_again(space, monkeypatch):
    messages, got = space
    messages += [{"id": f"m{i}", "created": at(i)} for i in (1, 2, 3)]
    failures = ["m2"]

    def process(id, msg):
        if id in failures:
            failures.remove(id)
            raise RuntimeError("temporary")
        got.append(id)
    monkeypatch.setattr(poller, "process_message", process)
    poller.poll_once()
    assert got == ["m1"]
    poller.poll_once()
    assert got == ["m1", "m2", "m3"]


def test_a_message_that_always_fails_does_not_block_the_space(space, monkeypatch):
    messages, got = space
    messages += [{"id": f"m{i}", "created": at(i)} for i in (1, 2)]

    def process(id, msg):
        if id == "m1":
            raise RuntimeError("broken")
        got.append(id)
    monkeypatch.setattr(poller, "process_message", process)
    for _ in range(poller.MAX_ATTEMPTS):
        poller.poll_once()
    assert got == ["m2"]


def test_more_active_rooms_than_one_page(tmp_db, monkeypatch):
    db.kv_set("poll_started_at", START)
    rooms = [{"id": f"r{i}", "lastActivity": at(200 - i)} for i in range(120)]
    got = []
    monkeypatch.setattr(poller.wx, "list_rooms", lambda max_items: rooms[:max_items])
    monkeypatch.setattr(poller.wx, "list_messages", lambda room, max_items=50: [
        {"id": f"m-{room}", "created": next(r["lastActivity"] for r in rooms if r["id"] == room)}])
    monkeypatch.setattr(poller.wx, "list_messages_before", lambda *a: [])
    monkeypatch.setattr(poller, "process_message", lambda id, msg: got.append(id))
    poller.poll_once()
    assert len(got) == 120
