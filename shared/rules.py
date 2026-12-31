"""Decide what to do with a message from someone else: notify, or just store it (D-21).

Rule actions (stored in the rules table's `category` column for compatibility with older databases):
- 'high'    = **notify**: a desktop notification (and a note in the Webex Assistant space, if on)
- 'regular' = **mute**:   no notification (the message is still stored, searchable, summarized)
Auto-replies are decided separately (shared/auto_reply.py).

Precedence (docs/rule-precedence.md): the most specific rule wins.
1. Collect every enabled rule that matches.
2. Keep only the matches at the most specific level: person (sender) > space > keyword > @mention.
3. At that level, mute wins over notify. Ties go to the oldest rule (lowest id), so the reason is stable.
4. If nothing matched: an @mention of the user → notify (default), otherwise → stored only.
   (Optional AI live triage then judges only these unmatched messages; it lives in the pipeline.)

Keyword rules can list several alternatives, separated by commas or "|": "outage, 宕机, prod down".
- Latin-script terms match whole words, with an optional plural: "outage" matches "Outages!" but
  "prod" does not match "product".
- Other scripts (Chinese has no spaces between words) match as plain substrings.

This module is pure (no DB, no network) so it's easy to unit-test.
`message` is a dict with: person_email, room_title, room_id, text, mentioned_me.
"""

import re

# Lower number = more specific = decides first. 'topic' is a legacy type judged by AI triage only.
LEVEL = {"sender": 1, "space": 2, "keyword": 3, "mention": 4}
NOTIFY, MUTE = "high", "regular"
_SEPARATORS = re.compile(r"[,，、|]")


def keyword_terms(value: str) -> list[str]:
    """'outage, 宕机 | prod down' -> ['outage', '宕机', 'prod down'] (lowercased, no blanks)."""
    return [t.strip().lower() for t in _SEPARATORS.split(value or "") if t.strip()]


def _term_matches(term: str, text: str) -> bool:
    if term.isascii():
        # (?<![a-z0-9]) / (?![a-z0-9]): not glued to other letters or digits, i.e. a whole word.
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?:s|es)?(?![a-z0-9])", text) is not None
    return term in text


def keyword_matches(value: str, text: str) -> bool:
    text = (text or "").lower()
    return any(_term_matches(term, text) for term in keyword_terms(value))


def rule_matches(rule: dict, message: dict) -> bool:
    kind, value = rule["match_type"], (rule.get("value") or "").lower()
    if kind == "sender":
        return value == (message.get("person_email") or "").lower()
    if kind == "space":
        return value in ((message.get("room_title") or "").lower(), (message.get("room_id") or "").lower())
    if kind == "keyword":
        return keyword_matches(value, message.get("text") or "")
    if kind == "mention":
        return bool(message.get("mentioned_me"))
    return False


def describe(rule: dict) -> str:
    """Short label stored as the message's `reason`, e.g. 'rule#3 sender=b@x.com'."""
    if rule["match_type"] == "mention":
        return f"rule#{rule['id']} mention"
    if rule.get("label"):  # e.g. a topic expanded into keywords: "rule#4 keyword=the Q3 launch"
        return f"rule#{rule['id']} {rule['match_type']}={rule['label']}"
    return f"rule#{rule['id']} {rule['match_type']}={rule['value']}"


def evaluate(message: dict, rules: list[dict]) -> tuple[str, str, str]:
    """Return (category, reason, decided_by) for one message. decided_by is 'rule' or 'default'.

    category 'high' = notify, 'regular' = no notification (muted by a rule, or simply stored).
    """
    matched = [r for r in rules if r.get("enabled", 1) and r["match_type"] in LEVEL and rule_matches(r, message)]
    if matched:
        top = min(LEVEL[r["match_type"]] for r in matched)
        at_top = sorted((r for r in matched if LEVEL[r["match_type"]] == top), key=lambda r: r["id"])
        mutes = [r for r in at_top if r["category"] == MUTE]
        best = mutes[0] if mutes else at_top[0]
        return best["category"], describe(best), "rule"
    if message.get("mentioned_me"):
        return NOTIFY, "default:mention", "default"
    return MUTE, "default", "default"
