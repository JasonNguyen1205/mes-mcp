# MES Intelligence AI Runtime Configuration

## Status

This document defines the project-level baseline for model execution used by MES Intelligence.

Active baseline:

Client / Agent
  -> Local Cline MCP
  -> Cline CLI
  -> LiteLLM Proxy :4000
  -> Ollama :11434
  -> Qwen3.6 35B A3B Q4_K_M
  -> 2 x RTX 5080

Direct vLLM execution is not part of the active default chain.

## Model baseline

| Setting | Value |
|---|---|
| Model family | Qwen3.6 35B A3B |
| Quantization | Q4_K_M |
| Ollama model alias | qwen3.6:35b-255k |
| Project gateway alias | agent |
| Context window | 262144 tokens |
| Max output | 16384 tokens |
| Temperature | 0.1 |
| Top-p | 0.9 |
| Thinking | high |
| Gateway timeout | 600 seconds |
| GPU | 2 x NVIDIA RTX 5080 |

## Runtime layers

### Local Cline MCP

Cline roles use the litellm provider. Role aliases are resolved at the Local Cline MCP layer:

- planner -> planner
- architect -> agent
- coder -> coder
- debugger -> debugger
- reviewer -> agent
- tester -> coder
- analyst -> agent
- translator -> translator
- documenter -> agent
- summarizer -> agent

All aliases resolve through the same LiteLLM gateway.

### LiteLLM

LiteLLM listens on http://127.0.0.1:4000.

The project-facing OpenAI-compatible endpoint is http://127.0.0.1:4000/v1.

The active LiteLLM aliases route to ollama_chat/qwen3.6:35b-255k.

### Ollama

Ollama listens on http://127.0.0.1:11434.

The active model is qwen3.6:35b-255k.

Runtime verification confirmed a 262144-token context slot.

## Project configuration contract

The authoritative project configuration is loaded through src/mes_mcp/config.py.

The model provider abstraction is:

AppSettings -> ModelProviderProfile -> model runtime

The default provider is:

provider = litellm
model = agent
base_url = http://127.0.0.1:4000/v1
context_window = 262144

The direct Ollama provider remains available as an explicit configuration option but is disabled by default. This prevents accidental bypass of the gateway.

## Environment variables

The project-level defaults are represented in .env.example.

Important variables:

MES_MCP_MODEL_DEFAULT_PROVIDER=litellm
MES_MCP_MODEL_DEFAULT_NAME=agent
MES_MCP_MODEL_DEFAULT_BASE_URL=http://127.0.0.1:4000/v1
MES_MCP_MODEL_DEFAULT_API_KEY_ENV=LITELLM_API_KEY
MES_MCP_MODEL_DEFAULT_CONTEXT_WINDOW=262144
MES_MCP_MODEL_DEFAULT_MAX_OUTPUT_TOKENS=16384
MES_MCP_MODEL_DEFAULT_TEMPERATURE=0.1
MES_MCP_MODEL_DEFAULT_TOP_P=0.9
MES_MCP_MODEL_DEFAULT_THINKING=high
MES_MCP_MODEL_GATEWAY_TIMEOUT_SECONDS=600

MES_MCP_LITELLM_ENABLED=true
MES_MCP_LITELLM_MODEL_NAME=agent
MES_MCP_LITELLM_BASE_URL=http://127.0.0.1:4000/v1
MES_MCP_LITELLM_API_KEY_ENV=LITELLM_API_KEY
MES_MCP_LITELLM_CONTEXT_WINDOW=262144
MES_MCP_LITELLM_MAX_OUTPUT_TOKENS=16384
MES_MCP_LITELLM_TEMPERATURE=0.1
MES_MCP_LITELLM_TOP_P=0.9
MES_MCP_LITELLM_TIMEOUT_SECONDS=600

LITELLM_API_KEY is a secret and must never be committed.

## Routing policy

The model runtime should treat LiteLLM as the primary local gateway.

The gateway provides a stable OpenAI-compatible boundary while allowing the backend model to change without changing MES MCP application code.

The direct Ollama route is retained only as an explicit fallback/development configuration.

The project must not infer model availability from configuration alone. Runtime health must be verified separately.

## Operational rules

1. Do not change the baseline model because of VRAM utilization alone.
2. When a problem occurs, identify whether it is caused by Qwen model behavior, Ollama, context/KV allocation, LiteLLM, Cline, MCP/tool calling, or the MES workload.
3. Change model or runtime parameters only after evidence identifies the responsible layer.
4. Do not store API keys in source code or tracked configuration.
5. Keep the project-facing model alias stable (agent) unless a deliberate routing change is made.
6. Do not bypass LiteLLM from Local Cline MCP without an explicit configuration change.

## Verification baseline

Live checks completed on FVN-ML-001:

- Ollama returned HTTP 200 for Qwen3.6.
- Ollama reported n_ctx_slot = 262144.
- LiteLLM listened on port 4000.
- LiteLLM routed chat completion requests successfully.
- Local Cline MCP service was active.
- End-to-end Cline execution returned CLINE_LITELLM_QWEN_OK.
- Local Cline MCP tests: 94 passed.
- Python compileall: passed.
- MES MCP project test suite: 77 passed.
- MES MCP model runtime invoked the configured provider successfully and returned MES_PROJECT_RUNTIME_OK.
- The project runtime reported provider=litellm, model=agent, context_window=262144, max_output_tokens=16384, timeout_seconds=600.

Project configuration tests verify that the Qwen/LiteLLM baseline is represented by AppSettings and ModelProviderProfile.

## Design intent

MES Intelligence treats the model runtime as infrastructure, not MES business truth.

The model is responsible for reasoning, planning, coding, tool selection, and interpretation.

MES production conclusions must still be derived from evidence-gated MES/SAP/Line Control sources according to the existing MES Evidence & Reasoning Policy.


## Project integration boundary

The project-level configuration is intentionally separated from the Local Cline role configuration. MES MCP owns the stable gateway contract (provider, endpoint, model alias, context and generation limits). Local Cline MCP owns role-specific aliases and agent execution policy. This keeps MES MCP independent of Cline while making Cline use the same runtime baseline.
