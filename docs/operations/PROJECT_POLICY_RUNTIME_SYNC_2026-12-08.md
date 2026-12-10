# Current Runtime and Policy Delta — 2026-12-08


## Current RDC identity overlay — 2026-12-10

- Primary control device: FVN-NB-151 (`FVN-NB-151`).
- Canonical workspace/runtime host: FVN-ML-001 (`FVN-ML-001`).
- The older registrations `FVN-NB-151` and `FVN-ML-001` are superseded. Historical observations below remain historical and are not execution targets.

**Authority:** Current-state addendum. Evidence collected 2026-12-08 04:35–04:40 +07. Documentation-only; no runtime, credential, service, deployment or production-data changes.

## Host and workspace — hostname-only routing
- Primary RDC control host: live OS hostname `FVN-NB-151`.
- Canonical repositories/services remain on `FVN-ML-001`; from NB-151 use `mes-rdc` for non-interactive commands or the configured TTY SSH aliases for interactive shells, and verify hostname/user/repository root.
- Project checkpoints must not contain RDC device IDs. Any routing token required by the hosted tool is resolved by exact hostname and used ephemerally.
- Preserve all dirty changes; no reset, clean, stash, checkout, overwrite, commit or push.

## LiteLLM and MCP exposure
- Active LiteLLM MCP Hub registers `local_cline` and `mes_mcp`.
- Allowlists: 31 Local Cline + 50 Unified MES MCP = 81 configured names. This is not proof of 81 authenticated tools discovered/invoked.
- Local Cline `10.100.10.156:8765` health returned HTTP 200 and `ready=true`; Unified MES MCP listener/process `127.0.0.1:8000` was active.
- Exposed query bridge alias: `mes_read_only_query` through Local Cline, bridging to Unified MES MCP `oracle_mes_read_only_query`. These names are distinct.
- Raw `oracle_mes_read_only_query` is not directly in the `mes_mcp` LiteLLM allowlist. Dedicated SAP DDIC/catalog names (`sap_object_columns`, `sap_object_inventory`, `sap_query_mined_data`, `sap_material_readiness_evidence`, `sap_order_material_staging_readiness`) were not found in the active allowlists checked. Source-code presence is not runtime exposure.
- MCP Hub `is_public` is registry visibility, not proof of anonymous access. Never retrieve/print secrets to prove discovery. If authenticated catalog evidence is unavailable through an authorized non-secret path, state the limitation.
- Never claim “both MCPs are not exposed” based on stale task notes; inspect active LiteLLM config and runtime health/catalog evidence first.

## Material Readiness worker
- Live systemd check observed `mes-mcp-material-readiness-mining.timer` enabled/active and its oneshot service activating/running (runner PID 1552473). Logs showed LiteLLM MCP requests and SAP EBAN page checkpoints.
- Runtime observation is **not proof all 11 pre-activation gates are satisfied**. The 2026-12-07 release-gate report documents a prior disabled state and storage/I/O constraints; the 2026-12-06 policy authorizes activation only subject to all gates and read-only controls.
- Do not call it paused/disabled without a fresh systemd check; do not claim gate completion merely because the service is running. Verify gate evidence and storage safety before compliance claims.
- Do not start/stop/restart/enable/disable/modify the worker, timer, unit, retention store or credentials during documentation synchronization.

## AnythingLLM and runtime docs
- AnythingLLM runtime observed at 1.18.0. Custom chatbot health reported AnythingLLM connected, MES MCP true and Local Cline readiness true.
- Runtime plugin config contains direct `mes-intelligence` at `127.0.0.1:8000/mcp` and direct `local-cline` at `10.100.10.156:8765/mcp`; these configured paths bypass LiteLLM. Native plugin runtime loading was not verified (plugin-list API returned 401). Treat as a routing-policy mismatch for separate configuration decision; this update does not change it.
- Active LiteLLM config path: `/home/jason_nguyen/.config/litellm/config.next-1.108.26.yaml`; active agent model: `ollama_chat/qwen3.6:latest`. Older `config.yaml`, distinct `qwen3.6:27b` / `qwen3.6:35b` aliases, port `8766`, and AnythingLLM v1.16.0 / 34 enabled / 53 suppressed are stale snapshots. Current Local Cline port is 8765.
- LiteLLM allowlist counts do not imply AnythingLLM tool availability.

## Architecture and evidence
- Architecture is one Unified MES MCP application with distinct MES and SAP domain/tool boundaries; no separate active SAP MCP server.
- Live SAP reads remain task-relevant, authenticated, read-only, routed through Local Cline → Unified MES MCP. No direct Oracle, SQL*Plus, SAP/HANA client, DB shell, raw MES MCP HTTP/JSON-RPC, direct Elasticsearch source query or alternate transport.
- SAP Work Center classifies production level; SAP operation/routing is separate context; MES routing provides station sequence where authoritative; actual station evidence is separate. `V_PRODUCTION_PLAN` is planning evidence, not the sole classifier or proof of execution.
- RAG/mined snapshots are context/history, not live production proof. Zero rows mean no rows found in inspected source/scope, not global absence. Planning/release evidence is not proof of execution. Do not infer order identity from PART_NO alone.

## Historical records and non-scope
Dated reports/checkpoints/generated knowledge remain immutable history. Label conflicting old exposure, worker pause, endpoint, version or architecture claims as historical/superseded; use this addendum plus fresh runtime checks. No LiteLLM allowlist/MCP routing edits, AnythingLLM config changes, secret access, service operation, deployment, production write, commit or push was performed or authorized.

## Operational remediation delta — 2026-12-08 04:48 +07

- The Material Readiness hourly timer was disabled and stopped to prevent another scheduled cycle while gate 4 and active-store maintenance remain unresolved. The already-running oneshot was not killed or restarted; it remained active under its original one-hour timeout at the time of the change. Monitor it to terminal state before any store maintenance.
- The service unit was backed up to an owner-local pre-alignment file and updated for future runs: explicit LiteLLM MCP URL and owner-only LiteLLM key-file path are now configured; stale direct MES MCP URL and unused legacy local-model environment variables were removed. systemd daemon-reload completed. The running process retains its original environment; the change applies only to a future start.
- Current observation: no process in D state was found on /dev/sda during the latest sample; /mnt/data_storage on /dev/sda1 had about 525 GB free. A kernel journal/SMART diagnosis was not completed, so the prior I/O incident is not declared resolved. Root filesystem had about 168 GB free. The snapshots SQLite file grew to about 13 GB during the active run; no cleanup or checkpoint was performed.
- The worker must remain unscheduled until all 11 gate artifacts and active-store maintenance are independently verified. Do not re-enable the timer based only on absence of current D-state processes.

### Miner credential boundary correction

The future Material Readiness service unit now points LITELLM_MASTER_KEY_FILE to the dedicated path /home/jason_nguyen/.config/litellm/material-readiness-miner.env, not the shared LiteLLM master-key environment file. The dedicated file has not yet been provisioned. This is intentional fail-closed behavior: any future miner start will fail authenticated dispatch until a scoped key limited to the required read-only MES MCP tools is created and verified. The currently running process predates this unit change and retains its original environment.

## Superseding hostname-only verification — 2026-12-10

The project identity rule is hostname-only. NB-151 is the primary RDC control host; ML-001 remains the canonical workspace/runtime host. The hosted RDC schema still requires an internal routing token for multi-device dispatch; resolve it from the live registry by exact hostname and never persist it. The hosted adapter is external to this repository.
