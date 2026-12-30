# Keeping sensitive data on a user's device

**TL;DR** — The safest data is data you never store. When you must store it: encrypt it at rest, keep the key in the operating system's keychain, delete it on a schedule, and remember that copies may fall under the organization's legal rules.

## Data minimization

Store the least that makes the feature work. For this project, options from least to most:
1. **Nothing persistent**: fetch from Webex every time (slow, no history features).
2. **Metadata only**: message id, triage category, reason, timestamps — the text is fetched from Webex when needed. Webex stays the single copy of the content.
3. **Full text** (what the POC does): needed for fast summaries and search.

Every extra copy of a message is one more place it can leak from, and one more place that must follow the rules below.

## Encryption at rest

Data on disk should be unreadable without a key, so a stolen laptop or a copied file reveals nothing.
- Full-disk encryption (FileVault, BitLocker) is usually already on for work laptops, but it only protects a powered-off device.
- App-level encryption protects the file even from other programs: **SQLCipher** is SQLite with transparent AES encryption of the whole database file.

## Where the key lives: OS keychains

Never hard-code a key or store it next to the data. Each OS has a protected store tied to the user's login:
- macOS **Keychain**, Windows **DPAPI / Credential Manager**, Linux **Secret Service** (GNOME Keyring, KWallet).
- Electron exposes this as `safeStorage`; Node has `keytar`-style libraries; Python has `keyring`.
- OAuth refresh tokens belong there too.

## Retention

How long data is kept. Define it (e.g. 30 days), enforce it with a scheduled delete, and make it visible to the user. Ideally follow the source's policy: if Webex deletes a message (or the org's retention rule removes it), our copy should go too — WebSocket "message deleted" events help with that.

## Legal hold and e-discovery

Regulated organizations must be able to find and preserve communications for investigations or lawsuits (**e-discovery**), and must sometimes stop deleting specific data (**legal hold**). A second copy of messages on laptops raises questions: is it a "record"? Must it be preserved or discoverable? This is why compliance teams prefer fewer copies — and why the official record should stay in Webex.

## Who can see what

- Per-user local storage: only that user's account can read it; no admin or service team has a central view.
- Central storage: an operations team, backups, and logs can potentially see everything — the main concern raised about the POC's design.

## In this project

- The POC stores full text in `data/focus.db` (SQLite, WAL mode, unencrypted, no retention). Fine for personal test accounts; not for production.
- Production direction (D-12): SQLCipher + keychain-held key + retention limit; open question Q3 on compliance requirements.

## Go deeper

"data minimization GDPR principle", "SQLCipher", "Electron safeStorage", "Windows DPAPI", "records retention schedule", "legal hold e-discovery".
