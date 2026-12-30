"""Send a batch of realistic (and messy) test messages as B and C, then check how A's app triaged them.

    python -m scripts.send_test_messages              # send everything in scripts/test_messages.yaml
    python -m scripts.send_test_messages --dry-run    # just print what would be sent
    python -m scripts.send_test_messages --file my_cases.yaml --delay 5

Why B's and C's own tokens and not a bot: messages from real people are what A gets at work, and the
project has no bot code. Each test account gives you a personal access token:
log in to developer.webex.com as B (then as C) → "Getting started" → copy the token. It lasts ~12 h.

Put in .env:
    TEST_TOKEN_B=...              # B's personal access token
    TEST_TOKEN_C=...              # C's personal access token
    TEST_GROUP_SPACE=Focus Test   # a group space with A, B, and C in it (create it by hand once)

The app must be running (python -m listener, or the desktop app) and logged in as A. Turn focus on
to also see the alerts. The check works because a Webex message has the same id for every person
in the space: the id Webex returns to B is the id A's app stores.
"""

import argparse
import os
import sys
import time
from pathlib import Path

import httpx
import yaml

from shared import db, webex_client

API = "https://webexapis.com/v1"
DEFAULT_FILE = Path(__file__).with_name("test_messages.yaml")


def load_cases(path: Path) -> list[dict]:
    cases = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("messages") or []
    for i, case in enumerate(cases, 1):
        if case.get("from") not in ("b", "c") or case.get("to") not in ("direct", "group") or not case.get("text"):
            raise SystemExit(f"{path.name}, message {i}: needs from: b|c, to: direct|group, and text.")
        if case.get("expect", "any") not in ("high", "regular", "any"):
            raise SystemExit(f"{path.name}, message {i}: expect must be high, regular, or any.")
        if case.get("mention") and case["to"] != "group":
            raise SystemExit(f"{path.name}, message {i}: mention only works in the group space.")
    return cases


def markdown_for(case: dict, a_email: str, a_name: str) -> str:
    """Webex mention syntax: <@personEmail:x@y.com|Name> becomes a real @mention of that person."""
    text = str(case["text"])
    return f"<@personEmail:{a_email}|{a_name}> {text}" if case.get("mention") else text


def verdict(expect: str, row: dict | None) -> str:
    if row is None:
        return "missed"
    if expect == "any" or row["category"] == expect:
        return "ok"
    return "wrong"


def _call(token: str, method: str, path: str, **kwargs) -> dict:
    # Uses the same proxy / CA settings as the app (httpx reads HTTPS_PROXY and SSL_CERT_FILE).
    for _ in range(3):
        resp = httpx.request(method, f"{API}{path}", headers={"Authorization": f"Bearer {token}"}, timeout=30, **kwargs)
        if resp.status_code == 429:
            time.sleep(int(resp.headers.get("Retry-After", "5")))
            continue
        if resp.status_code == 401:
            raise SystemExit("A test token was refused (expired after ~12 h?). Get a new one at developer.webex.com.")
        resp.raise_for_status()
        return resp.json() if resp.content else {}
    raise SystemExit("Webex kept answering 429 (rate limit). Try a bigger --delay.")


def find_group_space(token: str, title: str) -> str:
    rooms = _call(token, "GET", "/rooms", params={"type": "group", "max": 1000}).get("items", [])
    for room in rooms:
        if room.get("title", "").strip().lower() == title.strip().lower():
            return room["id"]
    raise SystemExit(f"B is not in a group space called {title!r}. Create it with A, B, and C, "
                     "or set TEST_GROUP_SPACE in .env.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    parser.add_argument("--delay", type=float, default=3, help="seconds between messages (default 3)")
    parser.add_argument("--wait", type=float, default=60, help="seconds to wait for the app to store them")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cases = load_cases(args.file)
    if args.dry_run:
        for i, c in enumerate(cases, 1):
            print(f"{i:2}. {c['from'].upper()} → {c['to']:6} expect {c.get('expect', 'any'):7} "
                  f"{'@A ' if c.get('mention') else ''}{str(c['text'])[:70]!r}")
        return

    tokens = {"b": os.getenv("TEST_TOKEN_B", ""), "c": os.getenv("TEST_TOKEN_C", "")}
    if not all(tokens.values()):
        raise SystemExit("Set TEST_TOKEN_B and TEST_TOKEN_C in .env (see the top of this file).")
    a = webex_client.me()  # A, from the app's own login
    a_email, a_name = a["emails"][0], a.get("displayName") or a["emails"][0]
    group_title = os.getenv("TEST_GROUP_SPACE", "Focus Test")
    group_id = find_group_space(tokens["b"], group_title) if any(c["to"] == "group" for c in cases) else ""

    sent = []
    for i, case in enumerate(cases, 1):
        body = {"markdown": markdown_for(case, a_email, a_name)}
        if case["to"] == "direct":
            body["toPersonEmail"] = a_email
        else:
            body["roomId"] = group_id
        msg = _call(tokens[case["from"]], "POST", "/messages", json=body)
        sent.append((case, msg["id"]))
        print(f"sent {i}/{len(cases)}  {case['from'].upper()} → {case['to']}: {str(case['text'])[:60]!r}", flush=True)
        time.sleep(args.delay)

    print(f"\nWaiting up to {int(args.wait)} s for the app to store them…", flush=True)
    db.init_db()
    deadline = time.time() + args.wait
    while time.time() < deadline and not all(db.get_message(mid) for _, mid in sent):
        time.sleep(2)

    counts = {"ok": 0, "wrong": 0, "missed": 0}
    print()
    for i, (case, mid) in enumerate(sent, 1):
        row = db.get_message(mid)
        result = verdict(case.get("expect", "any"), row)
        counts[result] += 1
        mark = {"ok": "✓", "wrong": "✗", "missed": "?"}[result]
        got = f"{row['category']:7} by {row['decided_by']:7} ({row['reason'][:50]})" if row else "not stored"
        print(f"{mark} {i:2}. expect {case.get('expect', 'any'):7} got {got}")
        if result != "ok":
            print(f"       {str(case['text'])[:90]!r}" + (f"  — {case['note']}" if case.get("note") else ""))
    print(f"\n{counts['ok']} as expected · {counts['wrong']} different · {counts['missed']} not captured "
          f"(of {len(sent)})")
    if counts["missed"]:
        print("Not captured: is the app running and logged in as A? Try a longer --wait.")
    if counts["wrong"]:
        print("Different: check your rules, or teach the AI (mark them in the Triage page, edit your focus profile).")
    sys.exit(0)


if __name__ == "__main__":
    main()
