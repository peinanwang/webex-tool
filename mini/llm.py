"""Optional AI through any OpenAI-compatible Chat Completions endpoint (no SDK needed):
a remote API, or a local model on Ollama with USE_LOCAL_LLM=true (see docs/ollama.md).

If your gateway wants a different auth header (e.g. `api-key:`), change it in net.request_json.
"""

from mini import config, net


def configured() -> bool:
    return bool(config.LLM_API_KEY)


def chat(system: str, user: str, timeout: float = 30) -> str:
    """One question, one answer. Raises on failure; callers fall back to the no-AI path."""
    body = {
        "model": config.LLM_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    resp = net.request_json("POST", f"{config.LLM_BASE_URL}/chat/completions", config.LLM_API_KEY,
                            body, timeout=max(timeout, config.LLM_MIN_TIMEOUT), retries=1)
    return (resp["choices"][0]["message"]["content"] or "").strip()
