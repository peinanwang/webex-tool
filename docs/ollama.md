# Running the AI on a local model (Ollama)

One switch in `.env` decides where every AI call goes (assistant chat, AI triage, summaries, explanations):

```
USE_LOCAL_LLM=false   → the remote API (OPENAI_API_KEY, OPENAI_BASE_URL, LLM_MODEL)
USE_LOCAL_LLM=true    → Ollama on this machine (OLLAMA_BASE_URL, OLLAMA_MODEL); no key, nothing leaves the machine
```

Works the same in the full app (`.env`) and in `mini/` (`mini/.env`). Concepts behind it: [learn/local-llms.md](learn/local-llms.md).

## 1. Install Ollama and a model

1. Install Ollama from [ollama.com](https://ollama.com) (macOS / Windows app, or `brew install ollama`). It runs in the background and listens on `http://localhost:11434`.
2. Download a model that supports **tool calling** (the assistant needs it):

   | Model | Download | RAM needed (about) | Notes |
   |---|---|---|---|
   | `qwen2.5:7b` (default) | ~4.7 GB | 8 GB free | Good tool calling for its size |
   | `llama3.1:8b` | ~4.9 GB | 8 GB free | Solid alternative |
   | `qwen2.5:3b` | ~1.9 GB | 4 GB free | For weak machines; tool calling is less reliable |

   ```
   ollama pull qwen2.5:7b
   ollama run qwen2.5:7b "Say hi in five words."     # first answer may take a while: the model loads into memory
   ```
3. Check the OpenAI-compatible API the app uses:
   ```
   curl http://localhost:11434/v1/models
   ```
   You should see your model in the list.

**Behind a corporate proxy:** `ollama pull` downloads from the internet, so the *Ollama server* needs the proxy, not your shell. Start it with the proxy set, e.g. `HTTPS_PROXY=http://proxy.example.com:8080 ollama serve` (quit the Ollama app first), or ask IT for the approved way to set environment variables for the Ollama app. Once the model is downloaded, no internet is needed.

## 2. Configure the app

In `.env` (full app) or `mini/.env` (minimal version):

```
USE_LOCAL_LLM=true
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen2.5:7b
```

In local mode the `OPENAI_*` keys, `LLM_MODEL`, and `TRIAGE_MODEL` are ignored. Timeouts default to 120 s (chat) and 60 s (triage), because local models are slower; change them with `LLM_TIMEOUT` / `TRIAGE_TIMEOUT`. `localhost` is added to `NO_PROXY` automatically, so a corporate `HTTPS_PROXY` doesn't intercept calls to Ollama.

## 3. Verify, step by step

| Step | Command | Expect |
|---|---|---|
| 1. The app reaches Ollama | `python -m shared.llm "say hi"` | `Mode: local (Ollama)  Model: qwen2.5:7b  Base URL: http://localhost:11434/v1`, then a short answer |
| 2. Minimal version | `python -m mini`, then in the Webex Assistant space: "what did I get today?" | An AI answer (or "no messages" in its own words) |
| 3. AI triage | `/focus on` (full app) and have someone send "prod is down" with no rule matching | Logged as `high` with reason `ai: …` |
| 4. Tool choice quality (full app) | `python -m scripts.eval_assistant` | How many of the ~30 phrases pick the right tool; compare with the remote model |
| 5. Triage quality (full app) | `python -m scripts.eval_triage` | Accuracy against your corrections |

Steps 4–5 tell you whether the local model is good enough. Expect a 7B model to do worse than a large remote model on the assistant's tool choice; triage and summaries usually hold up better.

## Troubleshooting

| Symptom | Cause → fix |
|---|---|
| `Connection refused` / `APIConnectionError` | Ollama isn't running → open the Ollama app or run `ollama serve` |
| `404` / `model "…" not found` | Not downloaded, or the name differs → `ollama list` and copy the exact name into `OLLAMA_MODEL` |
| Timeout on the first call | The model is loading into memory → try again, or raise `LLM_TIMEOUT` |
| `403` / `407` / proxy error on `localhost` | The proxy caught a local call → add `localhost,127.0.0.1` to `NO_PROXY` (the app does this itself; check nothing overrides it) |
| "the model didn't return structured output" | The model ignored the function and didn't send JSON → try `llama3.1:8b` or `qwen2.5:7b`; the app falls back to templates meanwhile |
| The assistant picks wrong tools or answers without acting | Small-model limits → use slash commands (`/focus on`, `/watch …`) which never need the AI, or a bigger model |
| Each incoming message takes seconds | AI triage on a slow machine → `AI_TRIAGE=off` (rules + @mentions still work), or a smaller model |

## What changed in the code

- `shared/config.py` / `mini/config.py`: the `USE_LOCAL_LLM` flag picks the base URL, key, model, timeouts, and adds `localhost` to `NO_PROXY`.
- `shared/llm.py`: in local mode it sends a placeholder key, skips `parallel_tool_calls`, adds `templates/prompts/json_fallback.md` to structured-output requests, and accepts a plain-JSON reply when the model doesn't call the function. `mini/llm.py` uses a longer minimum timeout.
- Tests: `tests/test_local_llm.py`.
