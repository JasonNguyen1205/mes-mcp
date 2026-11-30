# MES MCP — Consolidated Code Map

**Reviewed:** 2026-11-16  
**Repository:** /home/jason_nguyen/mes-mcp  
**Architecture:** One unified MES MCP with MES, SAP-context, mining, intelligence and learning tool bundles. This is not a separate SAP MCP service.

## 1. Runtime composition

    Cline / Local Cline MCP
        -> MES MCP server (FastMCP)
            -> tool library / bundles
                -> MES Oracle semantic tools
                -> SAP semantic/context tools
                -> SAP Elasticsearch mining search
                -> intelligence / evidence graph
                -> learning cycle / workspace tools
            -> shared Oracle read-only adapter
            -> Elasticsearch mining client
            -> RAG knowledge files

The runtime server is assembled by:
- src/mes_mcp/app.py — create FastMCP server and register the library.
- src/mes_mcp/library.py — default tool library/bundle registration. It registers the MES MCP SQL Builder bundle; this is distinct from the separately removed Local Cline MCP SQL Builder module.
- src/mes_mcp/server.py — module-level MCP server entry point.
- src/mes_mcp/config.py — runtime settings.
- src/mes_mcp/guardrails.py — read-only SQL validation, source allowlists and schema boundaries.

## 2. Data-access and semantic layers

### MES Oracle

- src/mes_mcp/connectors/oracle_mes.py — unified MES Oracle query adapter and MES semantic query implementations.
- src/mes_mcp/tools/oracle_mes.py — registers MES tools: inventory/schema discovery, RAG retrieval, order research, genealogy, routing, station/test/rework evidence, timeline, Line Control, material transfer and reporting.
- All production reads must stay within the approved unified read-only path, with SELECT/WITH, verified columns, binds, bounded rows, timeouts and deterministic pagination.
- MES live data is never replaced by RAG snapshots or historical reports.

### SAP context inside the same MES MCP

- src/mes_mcp/connectors/sap_oracle.py — SAP S/4HANA context/query adapter. Its SAP row helper delegates to the shared MES read-only query path; it does not create a separate SAP MCP or separate database pool.
- src/mes_mcp/tools/sap.py — SAP metadata, production-order, component-demand, stock, procurement, quality, BOM and Material Readiness semantic tools.
- src/mes_mcp/tools/sap_query.py — legacy-compatible bounded SELECT/metadata/list tools hosted by the unified MES MCP. Its business query object names are now restricted to the explicit SAP_OBJECTS and approved namespaced-object allowlists.
- src/mes_mcp/tools/sql_builder.py — active MES MCP SQL-generation tool. It drafts bounded SQL from caller-supplied schema evidence; it does not execute queries. Do not confuse it with the removed Local Cline MCP SQL Builder module.
- SAP_OBJECTS is the business-row allowlist. Metadata-only candidates are separate and do not inherit business-row access. Object syntax validity or metadata visibility alone never grants row-query authorization.
- The automated Material Readiness discovery worker uses Elasticsearch-indexed SAP data through sap_query_mined_data and remains paused unless separately authorized. Do not substitute the compatibility SAP SELECT tool or a direct database transport for that worker workflow. A separate coordinator-led live-S/4 read-only evidence step is allowed through authenticated Local Cline MCP -> unified MES MCP oracle_mes_read_only_query when required by an approved evidence plan; keep live and indexed evidence separate.

### SAP mining and Elasticsearch

- src/mes_mcp/tools/mining.py — ES inventory and bounded indexed-data search tools. sap_query_mined_data searches existing indices; sap_mining_inventory reports index coverage/freshness; sap_mine_object remains fail-closed until an approved object-specific scope and cursor contract exists.
- src/mes_mcp/mining/es.py — Elasticsearch client and index/search behavior.
- src/mes_mcp/mining/contracts.py and source_contracts.py — mining source/contract definitions.
- src/mes_mcp/mining/pagination.py and keygen.py — stable pagination and document identity.
- src/mes_mcp/mining/status.py — scan/checkpoint status.
- src/mes_mcp/mining/worker.py — worker orchestration.
- src/mes_mcp/mining/local_cline_dispatch.py — authorized Local Cline task dispatch.
- scripts/material-readiness-mining/runner.py and zp01_queue_runner.py — Material Readiness extraction/queue workflows. Do not start, stop, retarget or modify production workers outside their approved operating instructions.

### Intelligence and learning

- src/mes_mcp/intelligence/service.py — intent/entity resolution and evidence planning.
- src/mes_mcp/intelligence/graph.py — evidence graph, coverage, contradictions and confidence.
- src/mes_mcp/intelligence/models.py and roles/production_order.py — typed intelligence and production-order role logic.
- src/mes_mcp/learning/cycle.py and models.py — controlled knowledge lifecycle: draft, evidence_validated, approved, promoted, rejected.
- src/mes_mcp/tools/agent.py — agent runtime, workspace snapshots/plans, approvals and audit support.

## 3. Canonical order/routing resolver contract

Implementation entry point:
- src/mes_mcp/connectors/oracle_mes.py — resolve_so_routing().
- src/mes_mcp/tools/oracle_mes.py — oracle_mes_resolve_so_routing registration and description.
- tests/test_order_identity_routing_transfer_corrections.py — resolver behavior tests.

Canonical result dimensions:
1. sap_operation_context — SAP operation and Work Center rows, source status, count, truncation and error.
2. production_level_classification — Work Center candidates and explicit UNVERIFIED mapping state until the local code-to-level mapping is validated.
3. mes_routing — independent MES route/revision/station candidate resolution through MES route sources.
4. actual execution — not inferred by this resolver; must be collected through the separate station/unit evidence tools.

Compatibility:
- sap_routing remains a backward-compatible alias of sap_operation_context.
- New consumers should use sap_operation_context.
- Multiple Work Centers are preserved by operation; no single Work Center or production level is guessed.
- A SAP operation query error is reported as query_error / unverified_source_error. It is not treated as an empty result and does not trigger a V_PRODUCTION_PLAN fallback.
- TRACE.SAP_OPERATION_LIST was added as an exact entry in ALLOWED_TABLE_PREFIXES on 2026-11-16 under the user's standing authorization for narrowly scoped read-only table additions. No wildcard was added. Focused guardrail/read-only tests: 26 passed; compileall and git diff --check passed. A bounded query through Local Cline for AUFNR 000001031101 and 000001031102 returned 0 rows (NOT_FOUND_IN_THIS_SCOPE). Exact ALL_OBJECTS metadata verification remains UNVERIFIED because the initial query used invalid TABLE_NAME and the corrected attempt was blocked before execution by a tool allowlist mismatch.

## 4. SAP object authorization correction

The previous generic SAP query behavior accepted any syntactically valid non-system object name. This contradicted the project's explicit object allowlist policy.

Corrected implementation:
- _query_identifier() in connectors/sap_oracle.py now requires membership in SAP_OBJECTS or the explicit SAP_NAMESPACED_OBJECTS set.
- Metadata-only candidates remain in the separate metadata allowlist and are not business-queryable.
- tools/sap_query.py descriptions and sap_query_allowed_objects output now describe the actual explicit allowlist.
- tests/test_sap_mcp.py includes a regression test that accepts an approved object and rejects an unknown object and metadata-only KNA1.
- This is a narrowing of access; no object was added to the business allowlist.

## 5. Tool ownership and agent boundaries

| Concern | Owning module |
|---|---|
| MES live Oracle reads | connectors/oracle_mes.py |
| MES semantic tools | tools/oracle_mes.py |
| SAP semantic/context tools | tools/sap.py + connectors/sap_oracle.py |
| SAP compatibility query tool | tools/sap_query.py |
| SAP ES discovery | tools/mining.py + mining/es.py |
| Evidence graph / contradictions | intelligence/graph.py |
| Intent / entity / evidence plan | intelligence/service.py |
| Learning promotion | learning/cycle.py |
| Agent plans / audit | tools/agent.py |
| Shared business semantics | rag/mes, rag/sap, rag/mes-anything |
| Agent execution and orchestration | Local Cline MCP / mes-anything team roles |

Agents should call semantic tools and follow the canonical RAG policies. They must not duplicate SQL joins, code mappings or readiness calculations in prompts.

## 6. Validation and change control

Validation performed after routing resolver and SAP allowlist changes:
- Full MES MCP suite: 857 passed, 2 skipped.
- Focused SAP allowlist / guardrail / routing suite: 94 passed.
- Python compileall passed for the changed resolver, SAP connector, tool and test modules.
- git diff --check passed.
- Ruff was not available in the active uv environment; do not report Ruff as passed.

No production data was written. No production worker, service, secret or live view was changed. No allowlist was widened. Existing modified/untracked worktree changes were preserved; nothing was committed, reset or cleaned.

## 7. Current code gaps

1. Verify approved access path for TRACE.SAP_OPERATION_LIST business rows before attempting Work Center mapping.
2. Verify TRACE.SAP_WORK_CENTER schema and reference rows through the approved metadata/business-query workflow.
3. Establish Work Center-to-production-level mapping from live reference data or explicit plant configuration.
4. Add ambiguous Work Center-to-level mapping tests and live mapping verification after the SAP_OPERATION_LIST access path is explicitly approved.
5. Keep SAP operation context, MES Routing and actual execution as distinct typed models in future refactors.
6. Review large connector modules incrementally; preserve architecture and current worktree changes. Do not perform broad file moves or delete legacy code without a tested migration plan.


## 8. Cross-agent knowledge synchronization

- /home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py hashes RAG sources, synthesizes MES/SAP/integration documents through the configured local LLM endpoint, then uploads them to the AnythingLLM workspace.
- Generated consolidated outputs (MES_INTELLIGENCE.md, SAP_INTELLIGENCE.md, MES_SAP_INTEGRATION.md) are now excluded from source hashing and source ingestion. This prevents recursive/self-ingestion of previous generated documents.
- Generated Markdown is normalized to remove trailing whitespace.
- tests/test_knowledge_sync_policy.py covers the exclusion and formatting behavior; tests/test_mining_worker_adapter.py now asserts the retired direct-Oracle worker API fails closed. Focused mes-anything validation: 17 passed, 3 subtests passed.
- The mes-anything full test suite still has unrelated integration failures: chatbot-app tests assume a different working directory and chat-proxy tests cannot connect to localhost:3002. No service was started or restarted.
- A 2026-11-16 dry-run after excluding generated outputs reported 78 non-generated RAG source files and 22 changed sources. A corrected synthesis run was deferred because the configured local LLM endpoint remained busy; a prior AnythingLLM workspace API request failed with Connection refused. Existing local generated docs were whitespace-normalized, but they still need regeneration without self-ingestion and inclusion of the newest historical case report. Remote AnythingLLM sync and retrieval verification remain incomplete.


## 9. PPDS direct-source keyset paging implementation — 2026-11-30

- `src/mes_mcp/ppds_pagination.py` is the schema-gated query-builder/orchestration adapter for `SAPSR3.ZTB_PPDS_HISTORY@S4`. It normalizes SAP order number CHAR(12), builds explicit projection SELECTs with exact client/order binds, and applies strict ascending keyset continuation on `(CREATE_DATE, CREATE_TIME, ITEM)`.
- It composes existing `UnifiedMcpPageFetcher` (`mr_pagination.py`), `MinerWorker.run_scope` (`mining/worker.py`), `DurablePaginationStore` and `run_keyset_research` (`pagination.py`). No new DB connection, MCP alternate transport or parallel mining engine is introduced.
- The caller must supply current live-DDIC-verified selected columns and a separate exact-scope cursor-key evidence ID. The composite cursor is empirically unique/non-null within the validated order scope; it is not asserted as the table's global DDIC primary key.
- Default page size is 25; no `SELECT *`, `OFFSET` or `ROWNUM`. A verified short terminal page is required for completion. Failed, truncated, duplicate, non-advancing or metadata-incomplete pages do not advance durable checkpoints.
- `tests/test_ppds_pagination.py` covers order normalization, explicit projection, lexicographic cursor SQL, schema/key evidence gates, fetcher construction and end-to-end durable worker execution with a fake unified query tool.
- Canonical contract and one-off 2026-11-30 evidence: `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md`. This is a narrow explicitly authorized live-S/4 scope, not project-wide re-enablement; `sap_query_mined_data` remains indexed-ES-only and is not a replacement for the direct PPDS source.
