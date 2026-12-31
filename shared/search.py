"""Local message search (D-26): the AI picks the words, this file finds the messages. No AI here.

The assistant turns a question such as "how is the tax app going?" into words: the key terms and
synonyms ("tax app, taxation, release, deadline"). Here SQLite's full-text index (FTS5, see
db.FTS_SCHEMA) finds messages with any of them:
- English word forms match each other (release / released / releasing), accents are ignored (French),
- a term with several words ("tax app") must appear as that phrase,
- results are ranked by BM25: messages with more of the terms, and with rarer terms, come first;
  newest first among equal scores,
- period, person and space narrow it in the same query.

If this SQLite has no FTS5, a slower scan (LIKE per word + whole-word check) gives the same kind of
answer, ranked by how many terms matched.
"""

from shared import db
from shared.rules import keyword_terms, term_matches


def find(words: str, start_utc: str, end_utc: str, sender: str = "", space: str = "", limit: int = 20) -> dict:
    """{'messages': [row + 'matched'], 'total': how many matched at all, 'terms': the words used}."""
    terms = list(dict.fromkeys(keyword_terms(words)))
    if not terms:
        rows = db.query_messages(sender=sender or None, space=space or None, start_utc=start_utc,
                                 end_utc=end_utc, limit=limit)
        return {"messages": [{**r, "matched": []} for r in rows], "total": len(rows), "terms": []}
    if db.HAS_FTS:
        rows, total = db.search_messages_fts(terms, start_utc, end_utc, sender=sender, space=space, limit=limit)
        return {"messages": rows, "total": total, "terms": terms}
    return _scan(terms, start_utc, end_utc, sender, space, limit)


def _scan(terms: list[str], start_utc: str, end_utc: str, sender: str, space: str, limit: int) -> dict:
    """Fallback without FTS5: SQL LIKE narrows, the keyword-rule matcher checks whole words."""
    candidates = db.query_messages_any(terms, start_utc=start_utc, end_utc=end_utc, sender=sender, space=space)
    scored = []
    for row in candidates:
        text = (row["text"] or "").lower()
        matched = [t for t in terms if term_matches(t, text)]
        if matched:
            scored.append({**row, "matched": matched})
    scored.sort(key=lambda r: (len(r["matched"]), r["created"]), reverse=True)
    return {"messages": scored[:limit], "total": len(scored), "terms": terms}
