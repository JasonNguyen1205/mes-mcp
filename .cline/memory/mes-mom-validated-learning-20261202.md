## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.

This directive supersedes every older instruction that pauses live S/4, defaults SAP research to Elasticsearch mining, or treats the 2026-11-30 PPDS exception as the only permitted live scope.

- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.

# MES/MOM Validated Learning — Agent Dynamic Memory (2026-12-02)

**Load this memory** for MES/MOM order identity, routing, genealogy, traceability, final test, packing and Material Readiness tasks. Canonical detailed record: `rag/mes/MES_MOM_VALIDATED_LEARNING_2026-12-02.md`.

## Mandatory invariants

- MES `ORDER_NO` and SAP `AUFNR` are the same order identity after safe leading-zero normalization (`AUFNR` left-padded to 12). Preserve raw and normalized values. `SHOP_ORDER_HISTORY` is not required for order identity; it supplies MES Part / Release / Sequence / IFS mapping.
- Never infer MES `PART_NO` from SAP `AFPO.MATNR`. Use `SHOP_ORDER_HISTORY` or verified `MES_INTERNAL_UID.PART_NO_FA` relationship. An AFPO-derived Part / route match is only a discovery candidate.
- Keep Part-level `TRACE.ROUTING`, SO-level `V_PRODUCTION_PLAN`, SAP operation / Work Center context and actual unit / station execution separate. Route presence is not proof of route effectivity or unit execution.
- Preserve `CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO` in internal scope and provenance.
- For FA-to-PCBA genealogy, follow `MES_INTERNAL_UID.ORDER_NO_PCBA/PART_NO_PCBA`, panel-side UID pair, `LINK_BARCODE_PANEL.PCB_BARCODE`, then query `DATA_ICT` on the linked PCBA SO / Part. Querying ICT only by FA SO can miss valid evidence.
- `MES_INTERNAL_UID.CURRENT_LOCATION` was `PRINT-LABEL` for all 353 rows with identical `CREATED_DATE` in SO 1030247 / Part 20003377; the user confirmed upstream has not updated the field. Treat it as stale/non-maintained metadata, not current station/WIP location. UQ-005 is closed.
- `FINISHED_GOOD_PS` is current-state evidence, not a historical disposition ledger. Absence means `NOT_FOUND_IN_THIS_SCOPE`, never automatic scrap / fail / missing / unpacked or current station.
- Preserve raw ICT / Final Test statuses and all attempts. `MES_TEST_DATA_SEMANTICS.md` documents `STATUS=0` FAIL / `STATUS=1` PASS for reviewed station datasets but is partial; the unified brief limits global mapping. Apply only source-supported table-specific mappings; do not extrapolate to Final Test / Rework or FPY. Track authority/scope conflict as `UQ-006`.
- `MATERIAL_STATE='NOT IN SAP'` is a legacy literal, not readiness status. `V_PRODUCTION_PLAN.PERCENT_DONE` is unverified and must not be authoritative.
- Material Readiness remains `UNVERIFIED` / `AT_RISK` until demand, UOM, reservation / allocation, PR / PO / schedule, GR / reversal, eligible stock, QM, need-date and MES staging / fulfillment are reconciled. Zero rows in one MARD snapshot do not prove shortage.
- Current rule: use live SAP S/4 read-only queries for current SAP facts through authenticated Local Cline MCP → unified MES MCP; discover unclear schema from live DDIC first. Do not use ES mining as fallback; use only for explicitly requested snapshot/history analysis.
- Preserve dirty worktrees. No production writes, service changes, deployments, miner activation, commit or push without explicit authorization.

## Case memory: SO 1030247 / Part 20003377

- 494 planned; 353 UIDs observed; 256 currently in `FINISHED_GOOD_PS` (18 boxes, 1 pallet); 97 not found in current FG; 141 planned quantity not represented in current UID / FG population.
- All 353 link to PCBA SO 1030248 / Part 20007381 through panel-side pair → `LINK_BARCODE_PANEL` → `PCB_BARCODE` → `DATA_ICT`.
- All 353 have Pre-Potting, HV and ATE evidence; all 256 current FG units have HV, ATE and Final Test evidence with at least one raw Final Test `STATUS=1`.
- Among 97 not in FG: 14 have Final Test rows (latest raw status: 13 `1`, 1 `0`); 83 have no Final Test row. `DATA_REWORK` had no rows in this scope. Disposition remains unresolved.
- The 4 SO-level planning WCs and 7 Part-level route stations are different evidence layers; crosswalk / effectivity unresolved.

## ZP01 ten-order cohort memory

- SAP mined AFPO snapshot is dated `2026-11-12T08:59:20Z`; order identity verified for all 10. Only SO 1031102 has verified MES Part mapping (`01848810`); other 9 do not. Do not use AFPO MATNR as MES Part.
- No exact SO-level `V_PRODUCTION_PLAN` rows for the 10; route coverage for the 9 unmapped orders is UNVERIFIED.
- 125 active RESB lines / 100 unique materials. Queried MARD snapshot showed zero storage stock; direct PR / PO references absent in RESB scope; sample PO / GR / QM chain was material-level only. No live SAP query was performed.
- SO 1031102 mined `PSMNG=2,987`, `WEMNG=2,985`, MATDOC 261 total `54,061.298` matching sampled RESB ENMNG; UOM, reversals and order allocation still unverified.

## Open questions to carry forward

Always load the detailed register in the canonical RAG file. Highest priority: `UQ-001` disposition / history for 83 UIDs; `UQ-002` the latest Final Test STATUS=0 unit; `UQ-003` 13 latest-status-1 units absent from FG; `UQ-004` 141 quantity gap; `UQ-006` status mapping authority/scope conflict (station semantics note versus unified brief; Final Test coverage unclear); `UQ-007` WC-to-route crosswalk / effectivity. Material Readiness blockers: `UQ-008` nine missing MES Part mappings; `UQ-009` issue / UOM reconciliation; `UQ-010` order-specific supply allocation; `UQ-011` MARD scope / freshness.

## Source authority

This dated memory is a compact navigation and guardrail layer, not a replacement for `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`, detailed routing / genealogy rules, or the canonical 2026-12-02 evidence record. Keep case-specific findings case-specific. Evidence provenance and unresolved questions are recorded in the canonical RAG document.
