# MES MCP — 100-Tool Test Coverage Matrix

> Generated from current tool descriptors and exact-name references in test sources. A reference is a traceability pointer, not proof of full handler coverage.

## Snapshot

- Tool descriptors: **100** across **10 bundles**.
- Tools with an exact-name test reference: **48/100**.
- Tools without an exact-name test reference: **52/100**.
- `tests/test_tool_registry_contract.py` validates descriptor/registration parity, descriptions, object parameter schemas, MCP `list_tools`, and representative safe `call_tool` flows.
- Handler tests that mention a tool may only cover registration or adjacent behavior; review assertions before assigning full coverage.
- Production database, external model providers, file writes and delivery side effects are not triggered by these protocol tests.

## Coverage interpretation

- **Named reference**: exact tool name appears in at least one test file.
- **No named reference**: static scan found no exact-name reference. Shared helper coverage may exist but is not attributed automatically.
- **Not verified**: live source semantics, credentials, deployed transport, external providers and side effects.

## Per-tool matrix

| # | Bundle | Tool | Implementation module | Existing exact-name test references | Gap / next action |
|---:|---|---|---|---|---|
| 1 | `agent` | `get_agent_profile` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 2 | `agent` | `bootstrap_agent_runtime` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 3 | `agent` | `start_thinking_session` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 4 | `agent` | `update_thinking_session` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 5 | `agent` | `complete_thinking_session` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 6 | `agent` | `get_thinking_session` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 7 | `agent` | `list_thinking_sessions` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 8 | `agent` | `workspace_snapshot` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py`<br>`tests/test_workspace_memory.py` | Review assertions; add direct handler tests for uncovered branches. |
| 9 | `agent` | `create_workspace_plan` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 10 | `agent` | `update_workspace_plan` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 11 | `agent` | `get_workspace_plan` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 12 | `agent` | `list_workspace_plans` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 13 | `agent` | `list_workspace_files` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 14 | `agent` | `search_workspace` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 15 | `agent` | `read_workspace_file` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 16 | `agent` | `request_workspace_write_approval` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 17 | `agent` | `list_pending_workspace_writes` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 18 | `agent` | `approve_workspace_write` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 19 | `agent` | `reject_workspace_write` | `src/mes_mcp/tools/agent.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 20 | `agent` | `edit_workspace_file` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 21 | `agent` | `apply_patch_workspace` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 22 | `agent` | `list_audit_events` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 23 | `agent` | `get_runtime_contract` | `src/mes_mcp/tools/agent.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 24 | `models` | `list_model_providers` | `src/mes_mcp/tools/models.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 25 | `models` | `get_workspace_memory` | `src/mes_mcp/tools/models.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 26 | `models` | `remember_workspace_context` | `src/mes_mcp/tools/models.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 27 | `models` | `clear_workspace_memory` | `src/mes_mcp/tools/models.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 28 | `models` | `start_model_session` | `src/mes_mcp/tools/models.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 29 | `models` | `update_model_session` | `src/mes_mcp/tools/models.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 30 | `models` | `get_model_session` | `src/mes_mcp/tools/models.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 31 | `models` | `list_model_sessions` | `src/mes_mcp/tools/models.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 32 | `models` | `recommend_model_route` | `src/mes_mcp/tools/models.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 33 | `models` | `invoke_model` | `src/mes_mcp/tools/models.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 34 | `models` | `get_model_strategy` | `src/mes_mcp/tools/models.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 35 | `library` | `get_library_manifest` | `src/mes_mcp/tools/library.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 36 | `library` | `list_library_tools` | `src/mes_mcp/tools/library.py` | `tests/test_tool_registry_contract.py` | Review assertions; add direct handler tests for uncovered branches. |
| 37 | `core` | `health_check` | `src/mes_mcp/tools/health.py` | `tests/test_smoke.py`<br>`tests/test_tool_registry_contract.py` | Review assertions; add direct handler tests for uncovered branches. |
| 38 | `mes_intelligence` | `mes_intelligence_report` | `src/mes_mcp/tools/intelligence.py` | `tests/test_tool_registry_contract.py` | Review assertions; add direct handler tests for uncovered branches. |
| 39 | `traceability` | `preview_traceability` | `src/mes_mcp/tools/traceability.py` | `tests/test_tool_registry_contract.py` | Review assertions; add direct handler tests for uncovered branches. |
| 40 | `oracle_mes` | `oracle_mes_inventory` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 41 | `oracle_mes` | `oracle_mes_schema` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_sql_builder.py` | Review assertions; add direct handler tests for uncovered branches. |
| 42 | `oracle_mes` | `oracle_mes_semantic_objects` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 43 | `oracle_mes` | `oracle_mes_semantic_sample` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 44 | `oracle_mes` | `oracle_mes_semantic_overlap` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 45 | `oracle_mes` | `oracle_mes_semantic_column_candidates` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 46 | `oracle_mes` | `oracle_mes_materialized_view_ddl` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 47 | `oracle_mes` | `oracle_mes_connection_status` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 48 | `oracle_mes` | `oracle_mes_db_link_status` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 49 | `oracle_mes` | `oracle_mes_read_only_query` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_read_only_query.py`<br>`tests/test_tool_registry_contract.py` | Review assertions; add direct handler tests for uncovered branches. |
| 50 | `oracle_mes` | `oracle_mes_result_data_blob_sample` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 51 | `oracle_mes` | `oracle_mes_result_data_blob_samples` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 52 | `oracle_mes` | `oracle_mes_ict_failures` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 53 | `oracle_mes` | `oracle_mes_find_orders_by_part` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 54 | `oracle_mes` | `oracle_mes_resolve_so_routing` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 55 | `oracle_mes` | `oracle_mes_resolve_so_genealogy` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 56 | `oracle_mes` | `oracle_mes_so_production_evidence` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 57 | `oracle_mes` | `oracle_mes_so_report` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 58 | `oracle_mes` | `oracle_mes_latest_packed_order` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 59 | `oracle_mes` | `oracle_mes_order_research` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 60 | `oracle_mes` | `oracle_mes_program_inventory` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 61 | `oracle_mes` | `oracle_mes_source_search` | `src/mes_mcp/tools/oracle_mes.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 62 | `oracle_mes` | `oracle_mes_so_station_remaining` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 63 | `oracle_mes` | `oracle_mes_so_wip_by_routing` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 64 | `oracle_mes` | `oracle_mes_so_quality_wip_material` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 65 | `oracle_mes` | `oracle_mes_so_material_transfer` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 66 | `oracle_mes` | `oracle_mes_so_station_throughput` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 67 | `oracle_mes` | `oracle_mes_station_fpy` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 68 | `oracle_mes` | `oracle_mes_order_timeline` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 69 | `oracle_mes` | `oracle_mes_so_timeline` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 70 | `oracle_mes` | `oracle_mes_line_current_state` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 71 | `oracle_mes` | `oracle_mes_line_events` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 72 | `oracle_mes` | `oracle_mes_line_timeline` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 73 | `oracle_mes` | `oracle_mes_line_output` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 74 | `oracle_mes` | `mes_report_evidence_validate` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 75 | `oracle_mes` | `mes_rag_search` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 76 | `oracle_mes` | `oracle_mes_daily_production_report` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 77 | `oracle_mes` | `oracle_mes_write_daily_report` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 78 | `oracle_mes` | `oracle_mes_deliver_daily_report` | `src/mes_mcp/tools/oracle_mes.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 79 | `sql_builder` | `sql_builder` | `src/mes_mcp/tools/sql_builder.py` | `tests/test_sql_builder.py` | Review assertions; add direct handler tests for uncovered branches. |
| 80 | `sap` | `sap_knowledge_search` | `src/mes_mcp/tools/sap.py` | `tests/test_sap_knowledge_search.py`<br>`tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 81 | `sap` | `sap_link_health` | `src/mes_mcp/tools/sap.py` | `tests/test_sap_mcp.py`<br>`tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 82 | `sap` | `sap_connection_status` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 83 | `sap` | `sap_object_inventory` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 84 | `sap` | `sap_sample_row` | `src/mes_mcp/tools/sap.py` | **NONE FOUND** | Add focused mock-based handler tests: success, empty/error/timeout and input boundaries as applicable. |
| 85 | `sap` | `sap_object_columns` | `src/mes_mcp/tools/sap.py` | `tests/test_sap_mcp.py`<br>`tests/test_smoke.py`<br>`tests/test_sql_builder.py` | Review assertions; add direct handler tests for uncovered branches. |
| 86 | `sap` | `sap_custom_po_source_metadata` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 87 | `sap` | `sap_allowed_objects` | `src/mes_mcp/tools/sap.py` | `tests/test_sap_mcp.py`<br>`tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 88 | `sap` | `sap_order_component_requirements` | `src/mes_mcp/tools/sap.py` | `tests/test_sap_mcp.py`<br>`tests/test_smoke.py`<br>`tests/test_tool_registry_contract.py` | Review assertions; add direct handler tests for uncovered branches. |
| 89 | `sap` | `sap_bom_structure_evidence` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 90 | `sap` | `sap_verify_reference_schema` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 91 | `sap` | `sap_material_document_evidence` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 92 | `sap` | `sap_order_shortage_evidence_check` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 93 | `sap` | `sap_bom_assignments` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 94 | `sap` | `sap_material_stock` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 95 | `sap` | `sap_material_procurement_evidence` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 96 | `sap` | `sap_material_readiness_evidence` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py`<br>`tests/test_sql_builder.py` | Review assertions; add direct handler tests for uncovered branches. |
| 97 | `sap` | `sap_order_material_staging_readiness` | `src/mes_mcp/tools/sap.py` | `tests/test_smoke.py` | Review assertions; add direct handler tests for uncovered branches. |
| 98 | `sap_query` | `sap_query` | `src/mes_mcp/tools/sap_query.py` | `tests/test_smoke.py`<br>`tests/test_sql_builder.py` | Review assertions; add direct handler tests for uncovered branches. |
| 99 | `sap_query` | `sap_query_metadata` | `src/mes_mcp/tools/sap_query.py` | `tests/test_smoke.py`<br>`tests/test_sql_builder.py` | Review assertions; add direct handler tests for uncovered branches. |
| 100 | `sap_query` | `sap_query_allowed_objects` | `src/mes_mcp/tools/sap_query.py` | `tests/test_smoke.py`<br>`tests/test_sql_builder.py` | Review assertions; add direct handler tests for uncovered branches. |

## Prioritized follow-up

1. **P0 — Registry/protocol**: covered by `tests/test_tool_registry_contract.py` for registry parity, schemas, MCP tool discovery, health, traceability stub, library catalog and mocked intelligence orchestration.
2. **P1 — Per-handler branches**: add valid-input/output, invalid-input, empty result, exception/timeout and safety-gate tests with mocks for each tool. Do not infer full coverage from exact-name references.
3. **P2 — Workflow integration**: mocked unified read-only query delegation, semantic orchestration, SAP evidence gates, pagination and error classification.
4. **P3 — Approved live smoke tests**: only bounded read-only calls through unified MES MCP; never bulk-invoke all tools against production. Require explicit isolation for writes, provider costs, workspace mutations and delivery tools.

## Regeneration

Generated from `build_default_library()` and exact-name scans of `tests/test_*.py`. Re-run after tool/test changes. Counts are traceability counts, not line or branch coverage percentages.
