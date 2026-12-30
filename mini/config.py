"""Settings, read from mini/.env (real environment variables win).

Only the Python standard library is used, so this runs on any machine with Python 3.11+,
including ones where installing packages is hard.
"""

import os
from pathlib import Path

HERE = Path(__file__).parent


def _load_env_file(path: Path) -> None:
    """Tiny .env reader: KEY=value per line, lines starting with # are comments."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(HERE / ".env")

# Webex: a personal access token from developer.webex.com (lasts ~12 hours).
WEBEX_TOKEN = os.getenv("WEBEX_TOKEN", "")
# The private space you created by hand (only you in it). The app finds it by this exact title.
ASSISTANT_SPACE_TITLE = os.getenv("ASSISTANT_SPACE_TITLE", "Webex Assistant")
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "2"))
# auto | osascript (macOS) | windows (needs `pip install win11toast`) | off
DESKTOP_NOTIFIER = os.getenv("DESKTOP_NOTIFIER", "auto").lower()
DB_PATH = Path(os.getenv("MINI_DB_PATH", str(HERE / "data" / "mini.db")))

# Optional AI: any OpenAI-compatible Chat Completions endpoint. Empty key = no AI, commands still work.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4.1-mini")
AI_TRIAGE = os.getenv("AI_TRIAGE", "on").lower() == "on"

# Corporate networks with TLS inspection: the path to the corporate CA bundle (.pem).
# HTTPS_PROXY is read from the environment automatically by urllib.
SSL_CERT_FILE = os.getenv("SSL_CERT_FILE", "")
