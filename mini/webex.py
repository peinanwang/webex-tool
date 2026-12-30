"""The few Webex REST calls we need, all made as you with your personal access token."""

from urllib.parse import urlencode

from mini import config, net, store

API = "https://webexapis.com/v1"
# Webex rejects very long messages (~7400 bytes); cut ours well below that.
MAX_POST_CHARS = 6000


class TokenProblem(Exception):
    """The token is missing, expired, or invalid."""


def _call(method: str, path: str, params: dict | None = None, body: dict | None = None) -> dict:
    if not config.WEBEX_TOKEN:
        raise TokenProblem("no token")
    url = f"{API}{path}" + (f"?{urlencode(params)}" if params else "")
    try:
        return net.request_json(method, url, config.WEBEX_TOKEN, body)
    except net.HttpError as exc:
        if exc.status == 401:
            raise TokenProblem(str(exc)) from None
        raise


def me() -> dict:
    return _call("GET", "/people/me")


def list_rooms(max_items: int = 50) -> list[dict]:
    """Your spaces, most recently active first (each has id, title, lastActivity)."""
    return _call("GET", "/rooms", {"sortBy": "lastactivity", "max": max_items}).get("items", [])


def list_messages(room_id: str, max_items: int = 50) -> list[dict]:
    """Newest messages first. Each has id, personId, personEmail, text, created, mentionedPeople."""
    return _call("GET", "/messages", {"roomId": room_id, "max": max_items}).get("items", [])


def post(room_id: str, markdown: str) -> str:
    """Post as you. The new id is marked as seen right away so polling never treats our own
    post as something you typed (that would make the app answer itself forever)."""
    if len(markdown) > MAX_POST_CHARS:
        markdown = markdown[: MAX_POST_CHARS - 1] + "…"
    msg = _call("POST", "/messages", body={"roomId": room_id, "markdown": markdown})
    store.mark_seen(msg["id"])
    return msg["id"]
