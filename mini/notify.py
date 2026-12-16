"""Desktop notifications: the real alert. Webex never notifies you about your own posts, and
everything we post is sent as you, so the post in the assistant space is only the record.

Message text comes from other people, so it is passed to osascript as an argument, never pasted
into the script (a message with quotes could otherwise break or inject AppleScript).
"""

import subprocess
import sys

from mini import config

_APPLESCRIPT = ["-e", "on run argv",
                "-e", 'display notification (item 2 of argv) with title (item 1 of argv) sound name "default"',
                "-e", "end run"]


def _backend() -> str:
    if config.DESKTOP_NOTIFIER != "auto":
        return config.DESKTOP_NOTIFIER
    return {"darwin": "osascript", "win32": "windows"}.get(sys.platform, "off")


def show(title: str, body: str) -> None:
    """Never raises: a failed notification must not stop message processing."""
    body = body if len(body) <= 200 else body[:199] + "…"
    kind = _backend()
    try:
        if kind == "osascript":
            subprocess.run(["osascript", *_APPLESCRIPT, title, body], timeout=10, check=True)
        elif kind == "windows":
            from win11toast import toast  # optional: pip install win11toast
            toast(title, body)
        else:
            print(f"[alert] {title}: {body}", file=sys.stderr, flush=True)
    except Exception as exc:
        print(f"[alert failed: {exc}] {title}: {body}", file=sys.stderr, flush=True)
