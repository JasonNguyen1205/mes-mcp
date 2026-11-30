# SAP Live S/4 Read-Only Policy for MES/MOM Reports

**Effective:** 2026-11-20  
**Execution path:** MES MCP `oracle_mes_read_only_query`  
**Database link:** `S4`  
**SAP client:** `500`

## 1. Project authorization and report-level opt-in

- Project-level live S/4 read-only access is re-enabled by explicit user instruction dated 2026-11-25; it is no longer prohibited by the temporary operator hold.
- The governed report API retains a narrower report-level opt-in (`live_s4_enabled=true`) for exact SO-scoped `production_order` and `technical_process` reports. This is a fixed-purpose guardrail, not a request for the user to re-authorize the project.
- The request must include an exact numeric `order_no`; the report planner normalizes it to the 12-character SAP AUFNR.
- The user-facing opt-in is `mes_intelligence_report(..., live_s4_enabled=true)`.

## 2. Current report-level LIVE_S4 allowlist

| Tool | SAP object | Purpose | Scope / limit |
|---|---|---|---|
| `sap_order_component_requirements` | `SAPSR3.RESB@S4` | Component reservation demand and open quantity | Exact AUFNR, client 500, max 200 reservation items in report plan |

The fixed-purpose reader also reads local `TRACE.MV_PP_ORDER` for the MES production-order date context. It does not query SAP beyond the approved RESB source.

No arbitrary SQL handler is injected into the report orchestrator. `sap_query`, legacy wrappers, direct Oracle clients, SQL*Plus, SAP GUI, direct Elasticsearch clients and broad mining scans are not permitted by this opt-in.

During the initial 2026-11-20 operator verification, exact bound diagnostic SELECTs also read one AFKO header, one AFPO item, one MARD material/plant/storage row and the matching MCHB batch scope through the same unified `oracle_mes_read_only_query` tool. These one-off diagnostic queries are preserved as auxiliary snapshots; they are not added to the report orchestrator LIVE_S4 tool allowlist. Future reusable report access to these objects requires separate fixed-purpose adapters and tests.

## 3. Execution guardrails

- All database reads route through the existing unified MES MCP `oracle_mes_read_only_query` connector.
- SQL must be one SELECT/WITH statement; DML, DDL, multi-statement execution, `FOR UPDATE`, procedure execution and transaction control are blocked.
- `SAPSR3` business sources require the approved `@S4` link and source/object allowlist.
- SAP client is fixed to `MANDT=500` by the fixed-purpose connector.
- Report plan row limit: 200 RESB rows; the connector retains deterministic keyset pagination and completeness metadata.
- SAP RESB query timeout: 30 seconds per query; the local MES order-date query is separately bounded.
- Missing/empty/error/timeout results remain NOT_FOUND or UNVERIFIED in the exact scope; never infer global absence.
- No credentials, DB-link definitions, grants, service configuration or SAP account state are changed by the report workflow.

## 4. Audit and evidence retention

The report result records:
- `live_s4_enabled` and source-policy decision;
- exact MES SO, normalized AUFNR, SAP client and row limit;
- query start and completion timestamps;
- source object list, row count, page exhaustion and scope completeness;
- full raw RESB rows under `metadata.evidence_payloads.live_sap_component_demand`.

The report exporter preserves full JSON and CSV detail. `SourceResult.observed_at` is the query completion time; source snapshot time remains null unless the source explicitly provides it.

## 5. Readiness interpretation

RESB demand does not prove material allocation or availability. MARD/MCHB, special stock, MATDOC movements, procurement schedules/confirmations, GR and QM/usage decision, UOM conversion, order allocation and need-date coverage remain independent gates. A report with live SAP rows must not automatically produce `READY_FOR_RELEASE` or `SHORTAGE`.

## 6. Initial controlled verification — SO 1030671

On 2026-11-20:
- `DUAL@S4` returned `PING=1` with a 15-second bounded read-only probe.
- AFKO and AFPO exact AUFNR queries returned one row each.
- RESB returned 22 reservation items with pagination complete.
- MARD returned one row for material 20007476 / plant 6730 / storage 673C, all returned stock-category fields zero.
- MCHB returned no batch rows in that exact scope.
- One open RESB component remains: 20007476, 7,280 ST, need date 2026-11-19. Direct PR/PO references were absent on the 22 queried RESB rows.
- Material Readiness remains `UNVERIFIED`; this does not prove global shortage.

An AFKO metadata-only DDIC lookup timed out at 15 seconds. The exact AFKO business-row read succeeded; the metadata timeout remains an independent UNVERIFIED result.
