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
