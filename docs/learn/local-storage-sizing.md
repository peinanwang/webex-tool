# Local storage sizing (本地存储估算)

**TL;DR:** text messages are small. In this app a stored message takes about **0.8 KB** on disk, so even a very busy user (300 messages a day) needs only about **100 MB a year**. Storage space is not what limits a local-first desktop app; retention rules and encryption matter more.

## How to estimate

`size ≈ messages per day × days kept × bytes per message`

- **Bytes per message** = the text (usually 50–300 characters) + the other columns (IDs, names, reason, timestamps) + index overhead. Webex IDs are long base64 strings (~80 characters each, several per row), so the "metadata" is often bigger than the text.
- **Measure, don't guess:** insert 20,000 realistic rows into a fresh database and divide the file size by 20,000. For this project: 16 MB / 20,000 ≈ 800 bytes.

| Messages per day | 1 year | 3 years |
|---|---|---|
| 50 (quiet) | ~15 MB | ~45 MB |
| 300 (busy) | ~90 MB | ~260 MB |
| 1,000 (extreme) | ~290 MB | ~880 MB |

For comparison, a desktop chat client's own cache is often several GB.

## What grows faster than text

- **Files and images.** We store only text. Downloading attachments would dominate the size; store links instead.
- **Search indexes.** A full-text index (SQLite FTS5) adds roughly 30–100% of the text size.
- **Embeddings** (vectors for semantic search): 1,536 floats × 4 bytes ≈ 6 KB per message, about 8× the message itself. Store them only for messages that need them, or use smaller/quantized vectors.

## Retention (保留期限)

Deleting old rows keeps the database bounded and is also a privacy feature: data you don't keep can't leak. `RETENTION_DAYS=90` deletes messages older than 90 days at startup and every night.

SQLite detail: `DELETE` frees pages **inside** the file and new rows reuse them, but the file doesn't shrink. `VACUUM` rewrites the file to give the space back to the OS (slow on big files; it needs free space for a full copy). With retention running, the file just stops growing, which is usually enough.

## In this project

- `RETENTION_DAYS` in `.env`; the job is `prune_old_messages()` in `listener/scheduler.py`, the delete is `db.delete_messages_before()`.
- The desktop prototype keeps everything in `data/focus.db`; see [desktop-apps.md](desktop-apps.md) and [data-on-device.md](data-on-device.md).

## Go deeper

SQLite file format and page reuse, `VACUUM` / `auto_vacuum`, SQLite FTS5 size, vector quantization, data retention policy.
