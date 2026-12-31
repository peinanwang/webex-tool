"""Local message search (D-23): the AI picks the words, this file finds the messages. No AI here.

The assistant turns a question such as "how is the tax app going?" into words, both languages if
useful ("tax app, taxation, 报税, release, deadline"). Here we:
1. narrow by period, person and space in SQL (a LIKE per word, so any language works, even 2-character
   Chinese words that full-text indexes skip),
2. score each message by how many different words it contains (Latin words must be whole words, the
   same matching as keyword rules), newest first among equal scores,
3. return the best ones with the words they matched.

For a week of messages (thousands of rows) this takes milliseconds. If the data grows a lot, SQLite's
FTS5 full-text index is the next step; the interface stays the same.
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
    candidates = db.query_messages_any(terms, start_utc=start_utc, end_utc=end_utc, sender=sender, space=space)
    scored = []
    for row in candidates:
        text = (row["text"] or "").lower()
        matched = [t for t in terms if term_matches(t, text)]
        if matched:
            scored.append({**row, "matched": matched})
    scored.sort(key=lambda r: (len(r["matched"]), r["created"]), reverse=True)
    return {"messages": scored[:limit], "total": len(scored), "terms": terms}
