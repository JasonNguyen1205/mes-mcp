# fcoder-mcp

FCoder MCP tool library scaffold for agent-mode workflows.

## Layout

```text
src/industrial_mcp/
  app.py
  config.py
  library.py
  logging.py
  server.py
  models/
  connectors/
  resources/
  tools/
tests/
```

## Library Design

- `agent` bundle: workspace inspection primitives for agent mode
- `agent` approval flow: request -> approve/reject -> write
- `agent` thinking loop: structured sessions with observations, hypotheses, decisions, and next actions
- `agent` workspace snapshot: compact workspace state for planning and context selection
- `agent` workspace plan: persistent plan objects for Codex-style local execution
- `agent` runtime contract: standardized IDE/agent startup contract and entrypoint metadata
- `agent` audit log: append-only JSONL records under `.fcoder-mcp/audit.jsonl`
- `library` bundle: self-describing manifest and tool catalog
- `core` bundle: operational health and readiness
- `traceability` bundle: industrial traceability preview stub
- `connectors/` and `resources/` are reserved for future MES, PLC, OPC UA, Modbus, MQTT, and SAP adapters

## Run

```bash
uv run python -m industrial_mcp
```

## Test

```bash
uv run python -m unittest discover -s tests
```

## fCoder Setup

- Use `stdio` transport for editor integration.
- Call `get_agent_profile` first in agent mode.
- Call `get_library_manifest` to discover the catalog.
- Call `list_library_tools` to enumerate the exposed tools.
- Call `list_workspace_files`, `search_workspace`, and `read_workspace_file` for workspace-aware agent workflows.
- Use `start_thinking_session` and `update_thinking_session` to keep explicit structured reasoning state.
- Call `get_runtime_contract` when wiring the runtime into an IDE or agent host.
- Use `workspace_snapshot` before planning and `create_workspace_plan` to persist execution steps.
- For workspace writes, call `request_workspace_write_approval`, then `approve_workspace_write`, then `edit_workspace_file` or `apply_patch_workspace`.
- Read `.fcoder-mcp/audit.jsonl` to inspect the audit trail.
