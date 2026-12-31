"""Reset to a clean demo state: no rules, nothing stored.

    python -m scripts.reset_demo
    python -m scripts.reset_demo --clear-outbox     # also delete the mocked emails

Clears messages (incl. fetched history), chat history, summaries, **all rules and auto-replies**, and
today's AI usage; resets the profile to the default. Keeps your login, excluded spaces, and the Webex
Assistant space. Stop the app first.

With no rules, an @mention of you notifies and everything else is stored quietly (or decided by profile
live triage if AI_TRIAGE=on). Rules are then created by chatting ("notify me when Bob writes", "mute
Random"), or on the Rules tab.
(`python -m scripts.seed_rules` still exists if you ever want a quick starter set.)
"""

import argparse
import shutil

from shared import config, db, triage_ai
from shared.timeutil import now_webex_utc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clear-outbox", action="store_true", help="also delete the mocked emails")
    args = parser.parse_args()

    db.init_db()
    db.clear_activity()
    db.delete_all_rules(restart_numbering=True)  # messages are gone, so the next rule can be #1 again
    # Start polling from now, so messages sent before the reset aren't imported again.
    with db.connect() as conn:
        conn.execute("DELETE FROM auto_replies")
    db.kv_delete_prefix("poll_cursor:")
    db.kv_delete_prefix("fetched_from:")   # older history will be fetched again when asked
    db.kv_delete_prefix("ai_calls:")
    db.kv_delete_prefix("current_topic_id")
    db.kv_set("poll_started_at", now_webex_utc())
    triage_ai.set_profile(triage_ai.DEFAULT_PROFILE)

    if args.clear_outbox and config.OUTBOX_DIR.exists():
        shutil.rmtree(config.OUTBOX_DIR)

    print("Reset done. Rules: none. Auto-replies: none.")
    print("With no rules: @mentions of you notify; everything else is stored quietly"
          f"{' (profile live triage is on)' if triage_ai.enabled() else ''}.")
    print("Create rules by chatting, e.g. \"notify me when Bob writes\" or \"mute Random\".")


if __name__ == "__main__":
    main()
