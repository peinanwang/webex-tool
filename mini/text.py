"""All wording lives in mini/text.toml. It's re-read on every use, so edits apply without a restart."""

import tomllib

from mini.config import HERE


def say(key: str, **values) -> str:
    """say("chat.help") → the [chat] help entry, with {placeholders} filled in from values."""
    with open(HERE / "text.toml", "rb") as f:
        node = tomllib.load(f)
    for part in key.split("."):
        node = node[part]
    return node.format(**values).strip()
