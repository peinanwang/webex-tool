# 2026-12-18 — Local model (Ollama) vs. an LLM gateway

**Type:** short direction discussion. **Decision:** D-16 (the `USE_LOCAL_LLM` switch exists; nothing new decided).

- Built `USE_LOCAL_LLM` (Ollama) for the full app and `mini/`, with two fixes for local models: a plain-JSON fallback when a model ignores the forced tool call, and `localhost` added to `NO_PROXY` so a corporate proxy doesn't catch local calls. Explained in [../learn/local-llms.md](../learn/local-llms.md).
- Assessment of a ~7B local model: fine for triage and summaries; noticeably weaker for the assistant's tool choice (20+ tools).
- **Next step (owner's choice):** first try an OpenAI-compatible gateway with a larger model ([../llm-gateway.md](../llm-gateway.md)); keep Ollama as the option for comparisons or a "no data leaves the machine" variant.
- Open: does the gateway's model support tool calling and `tool_choice`; which auth header it expects.
