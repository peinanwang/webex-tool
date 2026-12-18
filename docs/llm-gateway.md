# Connecting to an OpenAI-compatible LLM gateway

Many organizations put LLMs behind their own gateway that speaks the OpenAI Chat Completions API. The app needs no code change for that: point it at the gateway in `.env`. (For a local model instead, see [ollama.md](ollama.md).)

## 1. Get these from the gateway's docs or owners

- **Base URL**, usually ending in `/v1` (e.g. `https://llm-gateway.example.internal/v1`).
- **API key**, and **how it's sent**: `Authorization: Bearer <key>` (the OpenAI default) or a different header (e.g. `api-key: <key>`).
- **Model names** exactly as the gateway expects them (they can look like `gpt-4o`, `claude-…`, or a vendor-prefixed id).
- Whether the model supports **tool calling** (function calling). The assistant needs it; triage and summaries use a forced tool call too.
- Whether the gateway is **internal** (reached directly, not through the internet proxy) and whether it uses the corporate CA.

## 2. Configure

Full app (`.env`):

```
USE_LOCAL_LLM=false
OPENAI_BASE_URL=https://llm-gateway.example.internal/v1
OPENAI_API_KEY=<key>
LLM_MODEL=<model id>
# Optional: a smaller/cheaper model for AI triage
TRIAGE_MODEL=
# Corporate network:
HTTPS_PROXY=http://proxy.example.com:8080
SSL_CERT_FILE=/path/to/corporate-ca-bundle.pem
# An internal gateway must NOT go through the internet proxy:
NO_PROXY=localhost,127.0.0.1,llm-gateway.example.internal
```

Minimal version (`mini/.env`): `USE_LOCAL_LLM=false`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (same meaning), plus the same network lines.

## 3. Verify, step by step

| Step | Command | Expect |
|---|---|---|
| 1. Reach the gateway, list models | `python -m shared.llm --models` | A list of model ids (some gateways don't offer this; skip to step 2) |
| 2. One chat call | `python -m shared.llm "say hi"` | `Mode: remote  Model: …  Base URL: <gateway>`, then a short answer |
| 3. Tool use | `python -m scripts.eval_assistant` | Most of the ~30 phrases pick the right tool |
| 4. Triage | `python -m scripts.eval_triage` (after a few corrections in the Triage tab) | Accuracy report |
| 5. In Webex | "notify me when Bob writes", "what are my rules?", `/focus on` | Same as the remote-API demo |

For `mini/`: `python -m mini`, then ask a question in the Webex Assistant space.

## Troubleshooting

| Symptom | Cause → fix |
|---|---|
| `CERTIFICATE_VERIFY_FAILED` | TLS inspection or an internal CA → set `SSL_CERT_FILE` to the corporate CA bundle (never turn verification off) |
| Timeout / proxy error (403, 407) on an internal host | The call went to the internet proxy → add the gateway host to `NO_PROXY` |
| `401` | Wrong key, or the gateway expects another header → see below |
| `404` | Wrong base URL (check the `/v1` part) or a model id the gateway doesn't know |
| `400` mentioning `tools`, `tool_choice` or `parallel_tool_calls` | The model/gateway doesn't support that option → try another model; or remove `parallel_tool_calls` in `shared/llm.py` `chat()` |
| "the model didn't return structured output" | The model ignored the forced tool call → try another model (or `USE_LOCAL_LLM`-style JSON fallback, see `extract()` in `shared/llm.py`) |

**A different auth header** (e.g. `api-key:` instead of `Authorization: Bearer`): it's one change in one file. In `shared/llm.py` `_get_client()`, pass `default_headers={"api-key": config.OPENAI_API_KEY}` to `OpenAI(...)` (keep `api_key=` too; the SDK requires it). In `mini/net.py` `request_json()`, change the `Authorization` header line the same way.
