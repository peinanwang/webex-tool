# Local LLMs: running the model on your own machine

**TL;DR** — Tools like **Ollama** download an open-weight model (Llama, Qwen, Mistral, …) and serve it on `localhost` with the **same API shape as OpenAI**, so an app can switch between cloud and local by changing a URL. You trade quality and speed for privacy and zero per-call cost.

## How it works

- **Open-weight model**: the trained parameters are published, so anyone can run the model. Size is counted in parameters: 3B, 7B, 8B, 70B (billions).
- **Quantization (量化)**: weights are stored with fewer bits (e.g. 4-bit instead of 16-bit). A 7B model shrinks from ~14 GB to ~4–5 GB and runs on a laptop, with a small quality loss. Ollama's default downloads are quantized.
- **Memory**: the whole model is loaded into RAM (or GPU memory). Rule of thumb: free RAM ≈ download size + 2–3 GB. The first request after a pause is slow because the model loads; later ones are faster.
- **Hardware**: Apple Silicon Macs use their unified memory and GPU well; on Windows/Linux a GPU helps a lot, CPU-only works but is slow.
- **OpenAI-compatible API**: Ollama exposes `/v1/chat/completions` and `/v1/models` at `http://localhost:11434/v1`. The OpenAI SDK works if you point `base_url` there; the API key is required by the SDK but ignored by Ollama.

## Cloud vs. local

| | Remote API (e.g. OpenAI) | Local (Ollama) |
|---|---|---|
| Data | Sent to the provider | Stays on the machine |
| Cost | Per token | Free after download (your hardware and power) |
| Quality | Large frontier models | Smaller models: weaker reasoning and tool use |
| Speed | Fast, steady | Depends on hardware; slow first call |
| Setup | API key | Install + download GBs; maybe IT approval |
| Network | Needs internet (and the proxy) | Needs nothing after download |

## Tool calling on small models

**Tool calling** (function calling) = the model answers with "call `add_rule` with these arguments" instead of text; our code runs it. Small models support it unevenly:
- Only some models are trained for it (Ollama marks them with a *tools* tag; Qwen 2.5 and Llama 3.1 are).
- A **forced** call (`tool_choice` naming one function) may be ignored. The model might answer in prose or put JSON in the text, sometimes inside a code fence.

Defensive patterns used in this repo: say "reply with only a JSON object with keys …" as a backup, parse the outermost `{…}` from the text, keep tool descriptions short with an example, keep deterministic paths (slash commands, rules) that never need the model, and measure with an eval set (`scripts/eval_assistant.py`, `scripts/eval_triage.py`) before trusting a model.

## Proxies and localhost

Programs send requests through `HTTPS_PROXY` unless the host is listed in `NO_PROXY`. On a corporate laptop, a call to `http://localhost:11434` can end up at the proxy and fail. Putting `localhost,127.0.0.1` in `NO_PROXY` makes local calls go direct. See [corporate-networks.md](corporate-networks.md).

## In this project

`USE_LOCAL_LLM=true` in `.env` (or `mini/.env`) → everything goes to Ollama. Setup and verification: [../ollama.md](../ollama.md). Decision D-16.

## Go deeper

"GGUF quantization Q4_K_M", "Ollama OpenAI compatibility", "llama.cpp", "tool calling small models", "vLLM vs Ollama" (serving many users vs. one).
