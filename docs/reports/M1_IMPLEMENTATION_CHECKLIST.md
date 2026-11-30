# M1 — Evidence & Agent Foundation Implementation

**Updated:** 2026-11-17  
**Execution mode:** DIRECT_RDC on FVN-ML-001  
**Status:** PARTIAL — shared contracts, coordinator policy, fail-closed report dispatch and six report-family adapters implemented; independent domain-agent dispatch and remaining source coverage gates are still open.

## Scope

M1 is limited to the foundation required by all MES/MOM domain agents:

1. Shared typed report/evidence contracts.
2. Declarative specialist-agent contracts and source/tool permissions.
3. Source isolation and controlled LIVE_S4 opt-in with fixed-purpose tool allowlist.
4. Evidence completeness, provenance and reconciliation.
5. Regression coverage and implementation checkpoint.

No production query was run during the original M1 implementation cycle dated 2026-11-17. At the later explicit user authorization on 2026-11-20, a controlled LIVE_S4 path was enabled for exact SO-scoped Production Order/Technical Process reports only. Default remains disabled; only the fixed-purpose `sap_order_component_requirements` reader is permitted. All other SAP report context may continue using indexed Elasticsearch.

## Implemented in this work cycle

### Shared request/result contracts

- ReportRequest retains all supplied filters and supports exact normalized aliases.
- Unknown filter names remain raw; substring matching is not used.
- Blank filter names/values and inverted date ranges are rejected.
- ReportResult serializes complete request scope, source results, provenance, reconciliation and contradictions.
- SourceResult distinguishes retrieved row_count from reported_total_count and preserves Elasticsearch total relation (eq/gte).
- Source observation time and source snapshot/index time are separate. Missing timestamps remain null.

### Evidence status and completeness

- VERIFIED requires rows, exhausted pagination and no explicit incomplete-scope flag.
- PARTIAL means rows exist but pagination/scope is incomplete.
- NOT_FOUND means no rows in the exact queried scope; it is not global absence.
- ERROR means query/runtime failure; it is not an empty business result.
- UNVERIFIED and BLOCKED remain distinct.
- Unknown tool/source mappings become UNCLASSIFIED and fail closed.
- GAP is retained as a backward-compatible enum alias for NOT_FOUND.

### Agent contracts and source policy

- Added immutable declarative registry for orchestrator, reporting, production order, genealogy, routing/timeline, quality, material readiness, line control, indexed SAP ES, SAP reference, schema learning, knowledge learning and engineering validation.
- Each AgentContract declares supported intents, allowed sources/tools, required output fields and bounded step/page budgets.
- validate_agent_tool_access() fails closed for unknown agents and mismatched tool/source combinations. LIVE_S4 is coordinator-only and restricted to `sap_order_component_requirements`.
- Report planning validates each planned step against the mes_orchestrator contract before returning a ChainPlan.
- Failed/blocked execution steps cannot be classified as VERIFIED from partial rows.
- SAP knowledge search is GENERAL_SAP_REF; only sap_query_mined_data is INDEXED_SAP_ES.
- `build_source_policy()` denies LIVE_S4 by default; explicit opt-in is accepted only for exact SO-scoped Production Order/Technical Process requests. `sap_query`, arbitrary SQL and other S/4 tools remain denied.

### Reconciliation safety

- Aggregate/detail checks require explicit same-scope aggregate_detail evidence.
- Barcode checks compare source_value and reported_value verbatim; whitespace, punctuation and leading zeros are significant.
- PCS-to-box/pallet checks require explicit complete-scope PCS allocation evidence.
- Event-vs-distinct-unit checks require explicit complete-scope aggregates.
- Raw rows alone no longer produce false-positive PASS reconciliation checks.

## Code and test files

- src/mes_mcp/reports/contracts.py
- src/mes_mcp/reports/orchestrator.py
- src/mes_mcp/reports/agents.py
- src/mes_mcp/reports/__init__.py
- src/mes_mcp/reports/execution.py
- src/mes_mcp/reports/runtime.py
- tests/test_reports_contracts.py
- tests/test_reports_orchestrator.py
- tests/test_reports_focused.py
- tests/test_reports_agents.py
- tests/test_reports_evidence_contract.py
- tests/test_reports_execution.py
- tests/test_reports_kinds.py
- tests/test_reports_runtime.py
- tests/test_so_quality_wip_material.py
- scripts/render_mes_mom_reports.py
- docs/reports/ARCHITECTURE.md
- docs/reports/MES_MOM_REPORT_STATUS_2026-11-20.md
- docs/MES_AGENT_MODULE_CATALOG.md

## Validation

- Focused report/runtime suite after controlled LIVE_S4 opt-in, audit metadata and report rendering: 180 passed.
- Final full repository suite after controlled LIVE_S4 opt-in and report changes: 1,067 passed, 2 skipped (48.59s, exit code 0).
- Python compileall for src/mes_mcp/reports, SAP connector, report renderer and tests: passed.
- git diff --check: passed.
- No autonomous child-agent registration, external worker dispatch, vector ingestion or downstream sync is claimed. The existing public `mes_intelligence_report` tool was extended in place; no new public MCP tool name was registered.

## Remaining M1 gates

1. **Runtime report dispatch — PARTIAL / IMPLEMENTED:** the existing `mes_intelligence_report` MCP tool now accepts six `report_kind` values and dispatches through fail-closed injected handlers. Independent runtime registration/dispatch of each logical child agent is still open.
2. **Agent-specific child dispatch — OPEN:** validate every child agent contract before autonomous delegation; the current runtime remains a single report orchestrator.
3. **Intent/entity coverage — PARTIAL:** six report families are typed. Customer barcode currently provides ICT-only evidence; internal barcode, box and pallet exact-key reports remain BLOCKED until verified adapters exist.
4. **Source envelopes — IMPLEMENTED:** adapter results are connected to SourceResult and full raw payloads are retained under `metadata.evidence_payloads`; missing source timestamps/totals/completeness are not invented.
5. **Integration tests — PARTIAL:** source isolation, tool denial, dependency failure, optional-skip and result propagation are covered. Cancellation/resume and long-running dispatch remain open.
6. **Tool registration — PARTIAL:** `mes_intelligence_report` was invoked successfully through FastMCP stdio. No new public MCP tool names were added. Re-enumerate live descriptors before any future registration/schema change.
7. **Automatic AnythingLLM/Qdrant sync — OPEN:** no knowledge was promoted in this cycle. After evidence validation and approval, the same-cycle automatic sync policy remains mandatory; verify manifest, embedding/index completion and exact-source retrieval.

## Safety and repository preservation

- No live S/4 access was performed during the original M1 implementation dated 2026-11-17. Controlled read-only S/4 access was separately authorized and executed on 2026-11-20, as recorded below.
- No direct Oracle, SQL*Plus, direct Elasticsearch or SAP client access.
- No production writes, DDL/DML, service restart, credentials/config changes, deploy, commit or push.
- Historical execution fact for this M1 implementation cycle: no AnythingLLM/Qdrant write or vector ingestion was performed. This does not override the new automatic-sync policy for future approved/promoted knowledge.
- Existing dirty, untracked and deleted files were preserved; no reset, clean, stash or checkout was performed.
- Canonical MES/MOM current.md was not overwritten.


## Automatic downstream synchronization policy amendment — 2026-11-17

User-directed policy change: AnythingLLM/Qdrant synchronization is no longer a separately requested/manual follow-up. For every evidence-validated and approved canonical knowledge promotion, agents MUST automatically trigger the configured AnythingLLM publishing workflow in the same work cycle, including its configured Qdrant-backed collection, then independently verify manifest completion, embedding/index completion and exact-source retrieval.

This is a policy change, not a claim that the workflow is currently running or that the M1 artifacts were ingested. Unapproved drafts, hypotheses, restricted content and volatile production facts remain excluded. If the approved non-secret authentication/workflow path is unavailable, mark the consumer BLOCKED, record the dependency and hand off; do not inspect stored secrets or bypass access controls.


## 2026-11-20 — Six report-family runtime and live report pack

### Runtime implementation

- Added `ReportKind` for the six report contracts: Traceability, Production Order, Production Health, Efficiency/OEE, Technical/Process and Continuous Improvement.
- Extended the existing `mes_intelligence_report` MCP tool with structured `report_kind`, exact `filters`, `date_from`, `date_to` and `shift` inputs. No duplicate public MCP tool was registered.
- Added `execute_report_chain()` with injected handlers, source/tool permission validation, default LIVE_S4 denial plus fixed-purpose explicit opt-in, dependency propagation, required/optional step behavior and explicit error envelopes.
- Added `MESMOMReportService` and source adapters. MES data is read inside the MES MCP process; SAP context uses indexed Elasticsearch by default, with an exact SO-scoped opt-in for the fixed-purpose live RESB component-demand reader.
- Added full step payload retention in `ReportResult.metadata.evidence_payloads`; summary SourceResult is not used as a replacement for raw barcode/serial detail.
- Fixed `so_quality_wip_material()` to invoke station FPY with the correct `(station, target_order_no, part_no)` signature and to preserve successful independent sources when another source fails.
- Added `ReportStatus.COMPLETE` so a completed report is not mislabelled as a production release decision. `READY_FOR_RELEASE` remains reserved for Material Readiness.

### Live report execution

Six report families were executed through the registered MES MCP tool on 2026-11-20. Full outputs are in `outputs/mes-mom-reports/2026-11-20/` and the report status/gap matrix is `docs/reports/MES_MOM_REPORT_STATUS_2026-11-20.md`.

| Report | Scope | Status | Key result |
|---|---|---|---|
| Traceability | SO 1023944 / Part 20003377 | AT_RISK | 4,871 timeline events; canonical identity unresolved |
| Production Order | SO 1030671 / Part 01899400 | AT_RISK | Identity/evidence matrix present; Material Readiness UNVERIFIED |
| Production Health | MES day 2026-11-19 | AT_RISK | 15,631 FG units, 753 boxes, 13 orders; 3,045 SMT panels |
| Efficiency/OEE | Assembly 2 / Line ID 6 | AT_RISK | No line-output rows; OEE deliberately null |
| Technical/Process | SO 1030671 / Part 01899400 | AT_RISK | 10,378 station/packing records; DATA_REWORK DatabaseError |
| Continuous Improvement | Part 01899400 / ATE | COMPLETE | 10 SOs, 13 per-machine observations (90.20% low on SO 1027164; 100.00% high on SO 1027398 / 23 units); promotion pending counterexample review |

The Traceability report exports all 4,871 events and full barcode values to CSV. Continuous Improvement retains per-SO/per-machine denominators and does not pool across orders.

### Validation and safety

- Focused report/runtime suite after controlled LIVE_S4 opt-in, audit metadata and report rendering: 180 passed.
- Final full repository suite after controlled LIVE_S4 opt-in and report changes: 1,067 passed, 2 skipped (48.59s, exit code 0).
- No direct Oracle client, direct Elasticsearch client, production write, service restart, configuration/secret change, deployment, commit or push. The explicitly authorized live S/4 reads used the MES MCP unified read-only query path only.
- The earlier statement that no production query was run applies to the M1 coding cycle dated 2026-11-17. This separate 2026-11-20 report cycle did execute bounded read-only MES MCP queries.


### Controlled SAP Live Read-Only enablement — 2026-11-20

- `DUAL@S4` connectivity probe: `PING=1`, 15-second timeout, one row, live query cache miss.
- Exact SO 1030671 reads through MES MCP: `SAPSR3.AFKO@S4` (1 header row), `SAPSR3.AFPO@S4` (1 item row), `SAPSR3.RESB@S4` (22 reservation items; pagination complete), `SAPSR3.MARD@S4` (one exact material/plant/storage row), `SAPSR3.MCHB@S4` (no batch rows in exact scope).
- Added request flag `live_s4_enabled` default false. It is accepted only for exact SO-scoped `production_order` and `technical_process` report kinds.
- Only `sap_order_component_requirements` is allowed under LIVE_S4; no arbitrary SQL, legacy SAP wrappers or other S/4 tools are exposed by the report opt-in. The handler uses the existing unified `oracle_mes_read_only_query` connector.
- Added the live S/4 step to the Production Order and Technical/Process plans only when explicitly enabled. Full payloads are retained and report evidence status reflects source pagination; query start/completion, exact scope, client and row limit are recorded.
- Actual `mes_intelligence_report` execution with `live_s4_enabled=true` succeeded for SO 1030671 / Part 01899400. RESB returned 22 rows, exhausted.
- For the one open component `20007476`, required 7,280 ST; withdrawn 0; open 7,280 ST; need date 2026-11-19; plant 6730; storage 673C. MARD showed zero in all returned stock fields for that exact storage location; MCHB returned no batch rows in that exact scope. This is not a global stock or shortage conclusion. Material Readiness remains UNVERIFIED.
- AFKO metadata lookup separately timed out at 15 seconds; the exact AFKO business-row query succeeded. No credentials, DB-link definitions, grants, services or connection configuration were changed.
