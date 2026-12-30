"""Turn plain-language wishes into keyword rules, so incoming messages never need the AI (decision D-18).

- A topic ("anything about the Q3 launch") becomes ONE keyword rule with many alternatives,
  e.g. value "q3 launch, launch date, q3发布", label "the Q3 launch".
- A focus profile ("outages and anything from Bob are urgent") becomes a *proposal*: keyword groups,
  people, and spaces. The user sees it first; nothing is saved until apply_pending() (they said yes).
  Applying replaces the earlier profile rules (source='profile'); the user's own rules stay.

The AI runs once, when the user sets these up. Matching happens later in shared/rules.py, with no AI.
"""

import json

from shared import db, llm
from shared.log import log
from shared.templates import render

GROUP = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "description": "2-5 words, e.g. 'outages'"},
        "keywords": {"type": "array", "items": {"type": "string"}, "description": "5-15 short keywords"},
    },
    "required": ["label", "keywords"],
}
TOPIC_SCHEMA = {"type": "object", "properties": {"group": GROUP}, "required": ["group"]}
PROFILE_SCHEMA = {
    "type": "object",
    "properties": {
        "groups": {"type": "array", "items": GROUP},
        "people": {"type": "array", "items": {"type": "string"}, "description": "names or emails; [] if none"},
        "spaces": {"type": "array", "items": {"type": "string"}, "description": "space names; [] if none"},
    },
    "required": ["groups", "people", "spaces"],
}
MAX_KEYWORDS = 20
PENDING_KEY = "profile_pending"


def _clean_keywords(words) -> list[str]:
    """Lowercase, drop separators (they'd split a keyword) and duplicates, cap the count."""
    seen = []
    for w in words or []:
        w = " ".join(str(w).replace(",", " ").replace("|", " ").replace("，", " ").split()).lower()
        if w and w not in seen:
            seen.append(w)
    return seen[:MAX_KEYWORDS]


def expand_topic(topic: str) -> list[str]:
    """Keywords for a topic. Falls back to the topic itself if the AI is unavailable."""
    try:
        result = llm.extract(render("prompts/keywords.md", kind="topic"), topic, "submit_keywords",
                             "Record the keywords for this topic.", TOPIC_SCHEMA)
        words = _clean_keywords((result.get("group") or {}).get("keywords"))
    except llm.LLMUnavailable as exc:
        log(f"[keywords] AI unavailable ({exc}); using the topic as the only keyword")
        words = []
    return words or _clean_keywords([topic])


def _resolve_person(name: str) -> dict:
    """'Bob' or 'bob@x.com' -> {'name', 'email'}; email is '' if nobody we've seen matches."""
    name = name.strip()
    if "@" in name:
        return {"name": name, "email": name.lower()}
    found = db.known_contacts(name, limit=1)
    return {"name": name, "email": found[0]["email"] if found else ""}


def _resolve_space(name: str) -> dict:
    found = db.known_spaces(name.strip(), limit=1)
    return {"name": name.strip(), "title": found[0]["title"] if found else ""}


def propose(profile: str) -> dict | None:
    """Ask the AI for rules matching the profile, save them as pending, and return them.
    None if the AI is unavailable (the profile text is still saved by the caller)."""
    try:
        result = llm.extract(render("prompts/keywords.md", kind="profile"), profile, "submit_alert_rules",
                             "Record the keyword groups, people, and spaces for these alerts.", PROFILE_SCHEMA)
    except llm.LLMUnavailable as exc:
        log(f"[keywords] AI unavailable ({exc}); no rules proposed")
        return None
    groups = [{"label": str(g.get("label") or "").strip()[:60], "keywords": _clean_keywords(g.get("keywords"))}
              for g in result.get("groups") or []]
    proposal = {
        "groups": [g for g in groups if g["keywords"]],
        "people": [_resolve_person(p) for p in result.get("people") or [] if str(p).strip()],
        "spaces": [_resolve_space(s) for s in result.get("spaces") or [] if str(s).strip()],
    }
    db.kv_set(PENDING_KEY, json.dumps(proposal, ensure_ascii=False))
    return proposal


def get_pending() -> dict | None:
    raw = db.kv_get(PENDING_KEY)
    return json.loads(raw) if raw else None


def apply_pending() -> list[dict] | None:
    """Save the pending proposal as High rules (replacing earlier profile rules). None if nothing is pending.
    People and spaces we couldn't match to anyone we've seen are skipped (shown to the user beforehand)."""
    proposal = get_pending()
    if proposal is None:
        return None
    db.delete_rules_from("profile")
    rules = []
    for g in proposal["groups"]:
        rules.append(db.add_rule("high", "keyword", ", ".join(g["keywords"]), label=g["label"], source="profile"))
    for p in proposal["people"]:
        if p["email"]:
            rules.append(db.add_rule("high", "sender", p["email"], label=p["name"], source="profile"))
    for s in proposal["spaces"]:
        if s["title"]:
            rules.append(db.add_rule("high", "space", s["title"], source="profile"))
    db.kv_set(PENDING_KEY, "")
    return rules
