"""One small HTTP helper (JSON in, JSON out) on top of urllib, shared by the Webex and LLM calls."""

import json
import ssl
import time
import urllib.error
import urllib.request

from mini import config


class HttpError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f"HTTP {status}: {detail}")
        self.status = status


def _ssl_context() -> ssl.SSLContext:
    # With TLS inspection, the proxy re-signs traffic with the corporate CA, so we must trust it.
    # Never turn verification off instead.
    return ssl.create_default_context(cafile=config.SSL_CERT_FILE or None)


def request_json(method: str, url: str, token: str, body: dict | None = None,
                 timeout: float = 30, retries: int = 3) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            # urlopen uses HTTPS_PROXY / NO_PROXY from the environment by itself.
            with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            # 429 = too many requests: wait as long as the server asks, then try again.
            if exc.code == 429 and attempt < retries:
                time.sleep(min(float(exc.headers.get("Retry-After", "5")), 60))
                continue
            raise HttpError(exc.code, exc.read().decode(errors="replace")[:300]) from None
    raise HttpError(429, "still rate limited after retries")
