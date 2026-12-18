"""Local model mode (USE_LOCAL_LLM=true → Ollama). No Ollama needed: the model reply is faked."""

import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from shared import config, llm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fresh_config(module: str, **env) -> dict:
    """Import a config module in a new Python process with these env vars (config is read at import)."""
    code = (f"import json, os, {module} as c; "
            "print(json.dumps({k: str(getattr(c, k, '')) for k in "
            "('LLM_MODEL', 'TRIAGE_MODEL', 'LLM_BASE_URL', 'LLM_API_KEY', 'LLM_TIMEOUT', 'LLM_MIN_TIMEOUT')} "
            "| {'NO_PROXY': os.environ.get('NO_PROXY', '')}))")
    clean = {k: v for k, v in os.environ.items() if k not in ("USE_LOCAL_LLM", "NO_PROXY", "no_proxy", "TRIAGE_MODEL")}
    # An empty mini/.env path guard: mini reads mini/.env, but real env vars win, so these settle it.
    out = subprocess.run([sys.executable, "-c", code], env={**clean, **env}, cwd=ROOT,
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_full_app_config_switches_to_ollama():
    c = fresh_config("shared.config", USE_LOCAL_LLM="true", OLLAMA_MODEL="llama3.1:8b",
                     TRIAGE_MODEL="gpt-4.1-nano", NO_PROXY="corp.example")
    assert c["LLM_MODEL"] == c["TRIAGE_MODEL"] == "llama3.1:8b"
    assert c["NO_PROXY"] == "corp.example,localhost,127.0.0.1"
    assert float(c["LLM_TIMEOUT"]) >= 60


def test_full_app_config_stays_remote_by_default():
    c = fresh_config("shared.config", LLM_MODEL="gpt-4.1-mini")
    assert c["LLM_MODEL"] == "gpt-4.1-mini" and "localhost" not in c["NO_PROXY"]


def test_mini_config_switches_to_ollama():
    c = fresh_config("mini.config", USE_LOCAL_LLM="true", OLLAMA_MODEL="qwen2.5:7b")
    assert c["LLM_BASE_URL"] == "http://localhost:11434/v1"
    assert c["LLM_MODEL"] == "qwen2.5:7b" and c["LLM_API_KEY"]  # mini treats "has a key" as "AI on"
    assert float(c["LLM_MIN_TIMEOUT"]) >= 60 and "localhost" in c["NO_PROXY"]


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setattr(config, "USE_LOCAL_LLM", True)
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    monkeypatch.setattr(config, "OLLAMA_BASE_URL", "http://localhost:11434/v1")
    sent = {}

    def fake_create(timeout=None, **kwargs):
        sent.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=sent["reply"])])

    monkeypatch.setattr(llm, "_create", fake_create)
    return sent


def reply(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


def test_local_mode_needs_no_key(local):
    assert llm.is_configured()
    assert llm.base_url() == "http://localhost:11434/v1"


def test_extract_accepts_plain_json_when_the_model_skips_the_function(local):
    local["reply"] = reply('Sure!\n```json\n{"category": "high", "reason": "reports an outage"}\n```')
    out = llm.extract("Triage this.", "prod is down", "submit_triage", "Record it.",
                      {"type": "object", "properties": {"category": {}, "reason": {}}})
    assert out == {"category": "high", "reason": "reports an outage"}
    # The local-only hint from templates/prompts/json_fallback.md was added to the instructions.
    assert "category, reason" in local["messages"][0]["content"]


def test_extract_still_fails_cleanly_without_json(local):
    local["reply"] = reply("I think it's urgent.")
    with pytest.raises(llm.LLMUnavailable):
        llm.extract("s", "u", "submit_triage", "d", {"type": "object", "properties": {}})


def test_chat_omits_parallel_tool_calls_for_ollama(local):
    local["reply"] = reply("hi")
    llm.chat("system", [{"role": "user", "content": "hi"}], tools=[{"type": "function", "function": {"name": "x"}}])
    assert "parallel_tool_calls" not in local and local["tools"]
