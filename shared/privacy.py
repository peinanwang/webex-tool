"""What may leave the computer when we ask the AI about messages (D-23).

- Excluded spaces: never sent (EXCLUDED_SPACES in .env, plus spaces added by chat, kept in kv).
- Redaction: emails, phone numbers and long numbers (accounts, cards) become placeholders.
- sources(): a short "what was sent" record shown under every AI answer.

Only the message text sent to the AI is redacted; what's stored locally and shown to the user is not.
"""

import json
import re

from shared import config, db

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d ()\-]{7,}\d(?!\w)")
_LONG_NUMBER = re.compile(r"\b\d{6,}\b")


def excluded_spaces() -> list[str]:
    extra = json.loads(db.kv_get("excluded_spaces") or "[]")
    return sorted({*config.EXCLUDED_SPACES, *extra}, key=str.lower)


def set_excluded(title: str, excluded: bool) -> list[str]:
    extra = [s for s in json.loads(db.kv_get("excluded_spaces") or "[]") if s.lower() != title.lower()]
    if excluded:
        extra.append(title)
    db.kv_set("excluded_spaces", json.dumps(extra, ensure_ascii=False))
    return excluded_spaces()


def is_excluded(space_title: str) -> bool:
    title = (space_title or "").lower()
    return any(title == s.lower() for s in excluded_spaces())


def redact(text: str) -> str:
    if not config.REDACT or not text:
        return text or ""
    text = _EMAIL.sub("[email]", text)
    text = _PHONE.sub("[phone]", text)
    return _LONG_NUMBER.sub("[number]", text)


def allowed(rows: list[dict]) -> tuple[list[dict], int]:
    """Drop rows from excluded spaces. Returns (rows that may be sent, how many were left out)."""
    kept = [r for r in rows if not is_excluded(r.get("room_title") or "")]
    return kept, len(rows) - len(kept)


def sources(rows: list[dict], left_out: int = 0) -> dict:
    """What we sent: how many messages, from which spaces (for the line under the answer)."""
    spaces = sorted({r.get("room_title") or "?" for r in rows})
    return {"messages": len(rows), "spaces": spaces, "left_out": left_out, "redacted": config.REDACT}
