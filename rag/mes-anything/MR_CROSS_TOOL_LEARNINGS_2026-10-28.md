# Material Readiness — Cross-tool Learning Snapshot (2026-10-28)

Status: dated evidence snapshot; not a live readiness verdict. Overall Material Readiness remains **UNVERIFIED**.

## 1. Evidence scope and source authority

- Live evidence in this note was obtained through the unified MES MCP read-only query path on client 500 / plant 6730. No direct Oracle client, SQL*Plus, SAP GUI, or alternate query wrapper is an approved substitute.
- Production reads only. Preserve existing dirty/untracked work and secrets. Do not restart services, change configuration, deploy, write production data, or promote canonical rules from a single case without separate authorization/review.
- Keep evidence states separate: verified rows, verified absence within an exact scope, query failure/timeout, and business readiness verdict. NOT_FOUND_IN_SCOPE and TIMEOUT are not interchangeable and neither proves global absence.
- Production-order identity: normalize leading zeros between MES SO/ORDER_NO and SAP AUFNR while preserving original keys. TRACE.MV_PP_ORDER is the confirmed source for GSTRP/GLTRP/GSTRS/GLTRS milestones.
- Demand and supply must be compared at material + plant + order + need-date + compatible UOM grain. A material-only PO match is not allocation. Never aggregate unlike units.

## 2. Newly verified plant-specific product and BOM findings

### Material 20002517 — phantom assembly

- At client 500 / plant 6730, live T460A + T460T evidence for special procurement SOBSL=50 gives BESKZ=E, SOBES=E, DUMPS=X, English text “Phantom assembly”.
- The single-level BOM tool returned assignment MAST BOM 00007195, alternative 01, usage 3, base quantity 1 ST, valid from 2023-12-21, with 23 non-deleted STPO item rows. It includes material 20002518 at 1 ST and other component items.
- This is **not yet a validated effective BOM explosion**. Reconcile STAS item selection, change/effectivity, BOM usage/validity and the actual parent-order BOM before converting those items into order demand.
- Parent RESB evidence for orders 1031261 and 1031529 reportedly contains both 20002517 and 20002518. Do not double-count or omit phantom components until the order/BOM/RESB relationship is explained. Do not require an AFPO output order for the phantom assembly itself.

### Material 20002518 — externally procured component and EWM stock discrepancy

- Exact live MARC@S4 for client 500 / plant 6730 returned BESKZ=E, SOBSL=NULL, DISMM=X0, XCHPF=X. Treat this as an externally procured candidate at this plant; verify each other BOM component independently rather than classifying by description alone.
- Exact batch 0000132074 has one /SCWM/AQUA quant in warehouse 6730, bin 11MS094, CAT=F2, QUAN=121 ST, WDATU=20251222060743, VFDAT=00000000; INSPTYP was null and INSPID opaque in the returned row.
- Exact batch-specific MATDOC evidence (2020-01-01 through 2026-10-28) returned:
  - 2025-12-22, movement 101, document 5000138717/2025 item 0001: +243 ST, batch 0000132074, order 000001024475, INSMK=F, QINSPST=8.
  - 2025-12-25, movement 411, document 4902128875/2025: paired -122 ST and +122 ST records; interpret as a quantity-neutral transfer pair, not two independent supply changes.
  - 2025-12-25, movement 261, document 4902128877/2025 item 0001: -122 ST, order 000001024034, reservation 0007681273, item 0055, INSMK=F, QINSPST=8.
- Quantity reconciliation is 243 - 122 = 121 ST, matching the EWM quant. This reconciles quantity, **not** eligibility, ownership, freshness or order allocation.
- Exact QALS/QAVE lookup by material/batch/plant returned NOT_FOUND_IN_SCOPE; this is not proof that no QM record exists through another receipt/order linkage. Do not infer release from INSMK=F, QINSPST=8, or EWM CAT=F2 until their local semantics and stock-posting effects are verified.
- MARD/MCHB ordinary buckets queried for the relevant cohort were zero, while the EWM quant is 121 ST. Preserve this as a stock-representation discrepancy; do not count the quant as eligible supply yet.

## 3. EWM identity and grain rules

- Verified identity path: MARA.SCM_MATID_GUID16 (RAW16) directly compared with /SCWM/AQUA.MATID (RAW16) in the same client. Do not infer identity by ad-hoc Base64 decoding of /SAPAPO/MATMAP.MATID CHAR22.
- Resolve the current client's T000.LOGSYS before selecting /SCWM/TMAPSTLOC; client 500 reports FEPCLNT500.
- Plant 6730 mapping evidence: SLoc 673C → warehouse 6730 / AVLGRP=002; 673D → 6730 / AVLGRP=001; 673S → 6730 / AVLGRP=003.
- Important schema boundary: /SCWM/AQUA is warehouse-level and has no LGORT column. storage_location selects a TMAPSTLOC mapping; it does **not** directly filter an individual quant by SAP storage location. Reports must say “mapped warehouse scope”, not claim a specific quant belongs to a specific LGORT based on AQUA alone.
- VERIFIED_SCOPE_NO_QUANTS is valid only after material GUID identity and warehouse mapping are verified, and only for the exact mapped warehouse and optional batch filter. A timeout is not an empty result.

## 4. Tool synchronization changes and validation

- sap_warehouse_managed_stock_evidence now supports an optional exact batch filter, uses direct MARA GUID16 identity and current-client T000 logical-system mapping, and states the warehouse-level/no-LGORT limitation in its public description.
- sap_material_document_evidence now supports an optional exact batch filter through bound CHARG=:batch, while retaining mandatory posting-date bounds and deterministic keyset pagination.
- T000, T156T, T460A, and T460T were added to the narrow read-only metadata/guardrail allowlists with purpose comments. T460A/T460T semantics for SOBSL 50 were live-verified. Do not claim local movement-text semantics from T156T until its live result is obtained.
- Focused tests after these changes: **117 passed** across SAP tool, registry contract, guardrail allowlist and mining repair/safe-path tests. git diff --check and Python compile checks had passed at the prior checkpoint; rerun final validation after any further edits.
- Existing worktree is intentionally dirty with substantial pre-existing mining, timeout, connector, test and knowledge changes. Do not reset, clean, stash-overwrite, commit, or discard them.

## 5. Mining and discovery architecture

- Mining service responsibility: continuously ingest bounded source slices through unified MES MCP into Elasticsearch with source/client/scope, query fingerprint, cursor, page count, timestamps, indexed count, last-success and structured failure state.
- Discovery responsibility: read ES-indexed evidence through the ES-backed MES MCP discovery tool. Do not bypass ES with routine live SAP queries during discovery. If index data is missing, stale, incomplete, errored or timed out, record that limitation rather than silently falling back.
- Supervisor responsibility: independently validate and deduplicate evidence before promoting reusable rules into canonical RAG or AnythingLLM.
- On the last workspace checkpoint, Elasticsearch returned HTTP 200 but no mining* indices were listed, and no separate SAP-to-ES miner process was visible. Therefore continuous SAP-to-ES mining was **not verified active**. The Kanban mining loop is not proof of SAP material-readiness mining.
- Keep the material-readiness skill's operator hold unless explicitly re-enabled. This snapshot is knowledge consolidation, not authorization to start/restart the worker or alter services.

## 6. Required next steps

1. Validate the effective BOM for 20002517 (STAS selection/effectivity/change number, usage, parent order BOM and RESB) and avoid phantom double counting.
2. Continue recursive material classification using exact plant MARC procurement type, special-procurement settings and production-order evidence. For every confirmed in-house subassembly, inspect its producing order and RESB; route only externally procured branches to PR/PO analysis.
3. Resolve the 121-ST EWM/MATDOC reconciliation through authoritative movement/QM semantics, receipt-specific lot/usage-decision/posting, current stock restrictions and order allocation.
4. Complete remaining UOM conversions, need-date coverage, eligible stock and incoming supply allocation before a readiness verdict.
5. Keep the current result UNVERIFIED; no READY_FOR_RELEASE or formal SHORTAGE is justified by the current evidence.
6. Verify the SAP-to-ES miner acceptance gate separately; no service activation/restart is implied.

## Source provenance

- outputs/mes-learning/20261028T1740+0700-material-readiness-live-read.md
- rag/sap/SAP_MATERIAL_READINESS.md
- rag/mes-anything/MATERIAL_READINESS_RULES.md
- docs/MATERIAL_READINESS_MINING_ES_WORKSPACE_CONTRACT.md
- src/mes_mcp/connectors/sap_oracle.py
- src/mes_mcp/tools/sap.py
- tests/test_sap_mcp.py
- tests/test_guardrails_allowlist.py
