"""Rules: decide High or Regular. Pure functions (no I/O), so they're easy to test.

Order: matching rules (High beats Regular; for ties the oldest rule wins)
       → no rule matched and you were @mentioned → High
       → otherwise Regular with reason "default" (the AI may then decide instead).
"""

PRECEDENCE = {"high": 2, "regular": 1}
MATCH_TYPES = ("sender", "space", "keyword", "mention")


def rule_matches(rule: dict, msg: dict) -> bool:
    kind, value = rule["match_type"], rule["value"].lower()
    if kind == "sender":
        return msg["person_email"].lower() == value
    if kind == "space":
        return value in msg["room_title"].lower()
    if kind == "keyword":
        return value in msg["text"].lower()
    if kind == "mention":
        return bool(msg["mentioned_me"])
    return False


def describe(rule: dict) -> str:
    if rule["match_type"] == "mention":
        return f"rule#{rule['id']} mention"
    return f"rule#{rule['id']} {rule['match_type']}={rule['value']}"


def evaluate(msg: dict, rules: list[dict]) -> tuple[str, str]:
    """Return (category, reason). reason == 'default' means nothing decided it yet."""
    matched = [r for r in rules if rule_matches(r, msg)]
    if matched:
        best = max(matched, key=lambda r: (PRECEDENCE[r["category"]], -r["id"]))
        return best["category"], describe(best)
    if msg["mentioned_me"]:
        return "high", "default:mention"
    return "regular", "default"
