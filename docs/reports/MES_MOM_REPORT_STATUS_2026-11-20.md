# MES/MOM Report Runtime Status — 2026-11-20

**Workspace:** `/home/jason_nguyen/mes-mcp`  
**Execution:** FVN-ML-001 through the registered MES MCP `mes_intelligence_report` tool  
**Access:** MES read-only; SAP indexed Elasticsearch by default, with one explicitly authorized fixed-purpose SAP Live S/4 read-only report path.

## Executive status

Six governed report families are now callable through the existing `mes_intelligence_report` MCP tool. Each execution retains full source payloads, source-level status, row counts, scope completeness and limitations. The report pack is stored under `outputs/mes-mom-reports/2026-11-20/`.

| Report | Scope used | Status | Key result / blocker |
|---|---|---|---|
| Traceability | SO 1023944 / Part 20003377 | AT_RISK | 4,871 timeline events (2,531 high-voltage, 2,340 finished-good packing); canonical identity lookup unresolved in examined sources |
| Production Order | SO 1030671 / Part 01899400 | AT_RISK | Strong MES identity/evidence matrix; SAP Live opt-in verified AFKO/AFPO (1 row each) and RESB (22 complete items); one open component 20007476 / 7,280 ST; MARD zero only in exact 6730/673C scope, MCHB no rows there; Material Readiness UNVERIFIED |
| Production Health | MES day 2026-11-19 | AT_RISK | 15,631 finished-good units, 753 boxes, 13 orders; 3,045 SMT panels; aggregate source does not expose cursor/page exhaustion |
| Efficiency/OEE | Assembly 2 / Line ID 6 | AT_RISK | `LINECONTROL.V_LINE_OUTPUT` returned no rows; one Line Control state record; OEE deliberately null |
| Technical/Process | SO 1030671 / Part 01899400 | AT_RISK | 10,378 station/packing source records (5,130 finished-good records, 285 boxes, 9 pallets; 5,248 high-voltage records / 5,137 units); `TRACE.DATA_REWORK` returned DatabaseError; ICT lookup empty in exact scope |
| Continuous Improvement | Part 01899400 / ATE | COMPLETE | 10 independent SOs checked, 10 with station data, 13 per-machine observations; lowest observed 90.20% on SO 1027164 / ATE04 and highest 100.00% on SO 1027398 / ATE04 (23 units); rule promotion pending counterexample review |

## Important implementation corrections

1. Added fail-closed `execute_report_chain()` with injected handlers, dependency propagation, tool/source authorization and full raw payload retention.
2. Added `ReportKind` for the six contract families and structured runtime mode on `mes_intelligence_report` without adding a duplicate public MCP tool.
3. Corrected `so_quality_wip_material()` FPY invocation to call `(station, target_order_no, part_no)` and to preserve independent source failures without discarding successful WIP/material evidence.
4. Corrected report row-count handling for structured report envelopes and aggregate source summaries.
5. Added `ReportStatus.COMPLETE` for evidence-complete report scopes. `READY_FOR_RELEASE` remains reserved for a fully reconciled Material Readiness decision.
6. Added a reusable exporter producing Markdown, full JSON and CSV outputs. Traceability exports all 4,871 timeline events and full barcode values.

## Remaining blockers before every report can be considered VERIFIED

- Traceability: reconcile the missing canonical identity result with the complete timeline/packing evidence; do not override the identity gate from event presence.
- Production Order: expand live stock scope beyond 673C, verify special stock/MATDOC/GR/QM/procurement/UOM and allocation; complete need-date reconciliation. Current live RESB demand is verified but Material Readiness remains UNVERIFIED.
- Production Health: add explicit aggregate pagination/completeness metadata and validate FPY population/denominator semantics.
- Efficiency/OEE: add date-scoped line-output evidence, validated downtime/availability, standard-rate performance and aligned good/total quality population.
- Technical/Process: resolve the `TRACE.DATA_REWORK` DatabaseError and validate station-specific first-attempt/rework semantics.
- Continuous Improvement: review the lowest observed SO 1027164 as a counterexample, validate station semantics and source population before canonical rule promotion.
- Customer barcode remains ICT-only; internal barcode, box and pallet exact-key lookups remain BLOCKED pending verified adapters.
- RESULT_DATA BLOB sampling remains excluded while its implementation returns placeholder fields.

## Controlled SAP Live access policy

See [`SAP_LIVE_READ_ONLY_POLICY.md`](SAP_LIVE_READ_ONLY_POLICY.md) for the default-deny policy, exact tool allowlist, client/scope/row limits, audit fields and readiness guardrails.

## Artifact index

See [`outputs/mes-mom-reports/2026-11-20/INDEX.md`](../../outputs/mes-mom-reports/2026-11-20/INDEX.md) for the full report pack and CSV exports.

## Safety

No direct Oracle client, SQL*Plus, direct Elasticsearch client or SAP GUI was used. The explicitly authorized SAP S/4 reads were invoked only through the MES MCP unified read-only query path; the Production Order report uses the fixed-purpose RESB adapter only when `live_s4_enabled=true`. All MES data reads were invoked through the MES MCP report tool. No production writes, schema changes, service restarts, configuration changes, deployment, commit or push were performed.


## Controlled SAP Live S/4 verification — 2026-11-20

### Connectivity and access path

- `DUAL@S4` probe returned `PING=1` via MES MCP `oracle_mes_read_only_query`, limit 1, timeout 15 seconds, cache miss.
- The successful report-level RESB query records start `2026-11-20T06:22:06.389366Z`, completion `2026-11-20T06:22:18.472014Z`, client 500, exact AUFNR and row limit 200 in its full evidence payload.
- The successful report-level RESB query records start `2026-11-20T06:22:06.389366Z`, completion `2026-11-20T06:22:18.472014Z`, client 500, exact AUFNR and row limit 200 in its full evidence payload.
- Exact business reads used the existing MES MCP unified read-only query path. No direct Oracle client, SAP GUI, DB shell or credential/DB-link modification was used.
- An `AFKO` DDIC metadata lookup timed out at 15 seconds and remains `UNVERIFIED`; the subsequent exact AUFNR business-row query succeeded.

### Exact SO scope

| Source | Scope | Result |
|---|---|---|
| `SAPSR3.AFKO@S4` | MANDT 500 / AUFNR 000001030671 | 1 row; GSTRP 20261117, GLTRP 20261121, GSTRS 20261119, GLTRS 20261121, GAMNG 7280 ST, FTRMI 20261109 |
| `SAPSR3.AFPO@S4` | MANDT 500 / AUFNR 000001030671 | 1 item; MATNR 000000000001899400, plant 6730, PSMNG 7280 ST, WEMNG 4860 ST |
| `SAPSR3.RESB@S4` | MANDT 500 / AUFNR 000001030671 | 22 reservation items; pagination complete |
| `SAPSR3.MARD@S4` | MATNR 000000000020007476 / plant 6730 / LGORT 673C | 1 row; LABST, INSME, SPEME, UMLME, EINME, RETME all 0 |
| `SAPSR3.MCHB@S4` | Same material/plant/storage | 0 batch rows in exact scope |

RESB demand totals remain separated by UOM: 103,877 ST required / 96,597 ST withdrawn / 7,280 ST open; 555.464 KG required / 555.464 KG withdrawn / 0 KG open. The single open row is component 20007476, reservation 0008349863 item 0042, need date 2026-11-19, plant 6730, storage 673C, open 7,280 ST. No direct PR or PO references were present on the 22 RESB items.

MARD/MCHB findings are restricted to the exact plant/storage scope and do not establish global shortage or lack of supply from other storage locations, special stock, procurement, QM or GR-blocked stock. Material Readiness remains `UNVERIFIED`.

### Report-level opt-in guardrails

- `live_s4_enabled` defaults to `false` on `mes_intelligence_report`.
- Valid only for exact SO-scoped `production_order` or `technical_process` requests with an `order_no`.
- The report orchestrator can call only `sap_order_component_requirements` under LIVE_S4. The tool normalizes AUFNR, fixes client 500, limits report requests to 200 reservation items and records query start/completion, scope and pagination in the result payload.
- `sap_query`, arbitrary SQL, broad scans, other SAP tools and direct database clients remain denied through this opt-in.
- The live S/4 source result is retained in `metadata.evidence_payloads.live_sap_component_demand`; auxiliary AFKO/AFPO/MARD/MCHB snapshots are preserved under the report pack `raw/` directory.
