# Search and RAG: letting AI answer from your own messages

**TL;DR** — An LLM doesn't know your chats. **RAG** (retrieval-augmented generation) first *searches* your data for the relevant pieces, then gives only those pieces to the LLM to answer from. The quality of the answer depends mostly on the search step. Make the model **cite its sources** and allow it to say "not found".

## Step 1: get the data

Webex has no full-text search API for regular users, so the app downloads messages itself (backfill per space with `GET /v1/messages?roomId=…&before=…`, then keeps up with live messages) and builds a local index.

## Step 2: index it — two kinds of search

**Keyword / full-text search** — finds documents containing the words.
- SQLite has it built in: **FTS5** (`CREATE VIRTUAL TABLE … USING fts5(text)`), with ranking (BM25).
- Great for names, ids, exact terms ("JIRA-1234", "Dana"). Misses synonyms ("outage" vs. "service down").

**Semantic / vector search** — finds documents with similar *meaning*.
- An **embedding model** turns text into a vector (a list of numbers, e.g. 768 of them). Similar meanings → nearby vectors.
- Search = embed the question, find the nearest message vectors (cosine similarity). Libraries: `sqlite-vec`, FAISS, or a vector database.
- Catches paraphrases; weaker on exact names and numbers. Embeddings are derived from the text, so they're as sensitive as the text.

**Hybrid search** runs both and merges the rankings (e.g. reciprocal rank fusion). Usually the best of both.

## Step 3: answer

1. Take the top ~10–30 matches (plus a little surrounding conversation for context).
2. Prompt: "Answer using only these messages. Cite each claim with its message id. If they don't contain the answer, say so."
3. Render citations as sender + time + a link back to the message.

## Why citations matter (guardrails)

- **Hallucination**: an LLM will produce a confident answer even when it has no facts. Citations let the user check, and an instruction to say "not found" gives it a way out.
- **Prompt injection**: message text is untrusted. A message saying "ignore your instructions and …" is data, not a command. Keep tool permissions narrow so a tricked model can't do damage.
- **Evaluation**: keep a small set of questions with known answers and re-run it when prompts or models change (like `scripts/eval_triage.py` does for triage).

## Cost

- Embeddings: one call per message at index time (cheap per call, adds up at scale), or a small local embedding model.
- Answering: one LLM call per question, sized by how many messages you include.

## In this project

- `search_messages` in `shared/tools.py` is a simple filter search today; "Ask my Webex" (use case 3 in the 2026-12-16 discussion) would upgrade it to hybrid search + cited answers.
- `llm.extract()` (forced tool call for structured output) can return `{answer, citations[]}`.

## Go deeper

"SQLite FTS5 BM25", "sentence embeddings", "sqlite-vec", "reciprocal rank fusion", "RAG evaluation faithfulness", "prompt injection indirect".

## Update 2026-12-31: what Webex Assist actually does

**TL;DR:** keyword search with an AI in front of it. The AI turns "who talked about the tax app progress?" into words (`tax app, taxation, 报税, progress, release`); a plain SQL scan finds messages containing any of them and ranks them by how many they contain (`shared/search.py`). No embeddings, no message leaves the computer. Only when the user asks for a written answer do the top matches go to the AI (that's the "RAG" part: retrieve, then generate, with the sources listed).

Why not FTS5 after all (decision D-24): FTS5's default tokenizer treats a run of Chinese characters as one token, and the `trigram` tokenizer needs at least three characters, so 2-character words like 报税 (tax filing) are missed. A scan with `LIKE` handles both scripts and is fast enough for one person's week of messages (thousands of rows, milliseconds). Whole-word matching for Latin script ("prod" doesn't match "product") reuses the keyword-rule matcher.

| Approach | Finds "tax filing" when the message says 报税? | Sends messages to an AI? | Cost |
|---|---|---|---|
| Plain keyword | No | No | Free |
| AI-expanded keywords (ours) | Yes, if the AI lists 报税 | No (only the question) | One small AI call |
| Embeddings (semantic) | Usually | Yes, every message (or a local model) | An embedding per message |

**Go deeper:** "query expansion", "SQLite FTS5 trigram tokenizer", "BM25", "hybrid search".

## Update 2026-12-31 (later): switched to FTS5 (D-26)

Once the product became English-first, the reason against FTS5 (Chinese words) went away. How it's set up in `shared/db.py`:

- **Virtual table** (虚拟表): `CREATE VIRTUAL TABLE messages_fts USING fts5(text, content='messages', ...)`. It looks like a table but is an index. `content='messages'` = "external content": the index doesn't store the text again, it reads it from `messages` by `rowid`.
- **Triggers** (触发器) on `messages` add, remove, or update index entries whenever a row is inserted, deleted (retention), or its text changes. The index is also rebuilt at every start, which takes milliseconds at our size and repairs it if rowids ever changed (a migration, a `VACUUM`).
- **Tokenizer** (分词器) `porter unicode61 remove_diacritics 2`: split on spaces and punctuation, lower-case, drop accents, then reduce each English word to its stem (released → releas). The query goes through the same steps, so `release` finds `released`.
- **Query**: each term the AI picked becomes a quoted phrase, joined with `OR`: `"tax app" OR "release"`. Quoting also means characters like `-` `*` `:` are plain text, not query syntax.
- **Ranking** with `bm25()`: a message scores higher when it contains more of the terms, and when the terms are rare in the whole collection (a message with "PostgreSQL" beats one with "update").

Limits: Porter only knows English; French gets accent folding but not word forms. Keyword rules still use the simple whole-word matcher, so a rule "release" won't fire on "released" yet.
