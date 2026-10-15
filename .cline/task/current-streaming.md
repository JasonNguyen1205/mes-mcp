# Task: Large-Context Streaming in MES MCP Runtime

## Objective
Implement provider-supported true streaming for long model responses with bounded incremental handling where native streaming is unavailable. Preserve `invoke_model` contract exactly; add `invoke_model_stream` as new entry point.

## Files to Modify
1. `src/mes_mcp/models/providers.py` — Add `ModelInvocationChunk` dataclass
2. `src/mes_mcp/runtime/model_runtime.py` — Add streaming helpers + `invoke_model_stream` + budget checks
3. `src/mes_mcp/tools/models.py` — Add streaming MCP tool binding

## Supported Providers & Streaming Support

| Provider Kind | SDK Streaming | HTTP Streaming (native) | Fallback Strategy |
|---|---|---|---|
| openai / litellm (HTTP) | N/A (no SDK dep) | SSE via urllib raw socket | Bounded chunked JSON polling |
| local (ollama) | `stream=True` on chat() | — | N/A (SDK always available if provider exists) |
| openai (SDK) | `stream=True` on create() | — | N/A (SDK path used) |
| anthropic (HTTP) | N/A (no SDK dep) | SSE via urllib raw socket | Bounded chunked JSON polling |
| anthropic (SDK) | `stream=True` on messages.create() | — | N/A (SDK path used) |
| gemini | No Python SDK streaming for generateContent | No HTTP SSE support | Chunked polling with explicit metadata flag |

## Key Design Decisions
- `invoke_model()` unchanged; returns `ModelInvocationResult` exactly as before
- `invoke_model_stream()` new function returning `AsyncIterator[ModelInvocationChunk]`
- Last chunk has `is_final=True` and contains assembled `response_text`
- Budget checks run BEFORE invocation (estimated input + headroom vs provider context window)
- Cancellation: aclose() / CancelledError propagates original traceback with partial response tracked
- No false streaming claims: `streaming_mode` field in chunks indicates "native", "bounded", or "none"

## Next Action
Add `ModelInvocationChunk` to providers.py, then implement streaming helpers and invoke_model_stream.
