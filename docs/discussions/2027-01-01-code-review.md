# 2027-01-01 · Code review: start here

**Conclusion:** the app is close to demo-ready. Two problems had to be fixed first, and both are fixed on the branch `claude/fix-privacy-and-missed-messages`. `main` is unchanged.

## What was wrong, and what changed

**1. Search sent messages to the AI while saying it didn't (D-28).** The assistant gives each tool result back to the model (tool calling, 工具调用), so a plain-language search sent the found messages too: unredacted, and even from excluded spaces. Now the model gets only a short note ("showed 3 of 8 messages"), and the app shows the list itself.
Read in this order: `result()` and `_shown()` in `shared/tools.py`, then `_tool_message()`, `_shown_directly()` and `_history()` in `shared/agent.py`.

**2. Messages were lost after a break (D-29).** Only the newest 50 per space were read, and a message that failed once was never tried again. Read `listener/poller.py`. Auto-replies now ignore messages older than 10 minutes, so catching up doesn't answer old ones.

## Check it yourself (about 15 minutes)

1. `git fetch && git switch claude/fix-privacy-and-missed-messages`
2. `.venv/bin/python -m pytest -q`: everything passes. The new tests are in `tests/test_ai_privacy.py` and `tests/test_poller.py`.
3. `python -m scripts.ui_sandbox` with an `OPENAI_API_KEY`, then ask:
   - `who talked about the tax app progress?` → the list of messages.
   - `so what's the status of the release?` → a written answer that says what was sent.
   - `what do I still need to answer?` → the waiting messages.
4. `python -m scripts.eval_assistant`: the model still picks the right tools. **Not run yet**: it needs an API key, and the assistant prompt has one new line.

## Questions to decide

- **Notifications after a break:** old messages that match a Notify rule still pop up one by one. Keep that, or show one "12 important messages while you were away" alert?
- **People and spaces:** `find_contacts` and `find_spaces` still send names, emails and space titles to the AI, because it needs them to write rules. Is that acceptable, or should the privacy page say so?

## Not changed, worth doing before anyone else tries it

- `.env.example` asks for `spark:all`. Use only the scopes the app needs (the list is in the same file).
- Login tokens and messages are stored unencrypted in `data/focus.db` (see Q3).
- The desktop app opens any link type from a message with `shell.openExternal`. Allow only `https:`.
- If a server is already running on port 8000, the desktop app uses it, with or without the lock.
- Decide whether this repository should stay public.

## Next steps

1. Review and merge the branch.
2. Rehearse `docs/DEMO.md` twice in the sandbox.
3. Leave packaging, signing and WebSocket until someone agrees to try the app.
