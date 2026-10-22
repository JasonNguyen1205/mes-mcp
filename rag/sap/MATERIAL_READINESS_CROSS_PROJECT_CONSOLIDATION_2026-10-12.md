> **Superseded selection-policy note (2026-10-22):** The historical `102*`/`101*` prefix preference and six-character/`02*` exclusions below are no longer active rules. Do not filter orders by identifier prefix or length by default. Establish customer/product/order identity from verified source relationships and rank by verified order status and the nearest relevant production milestone. The old wording is retained only as historical context.

# Material Readiness — Cross-Project Knowledge Consolidation

> Observed/reviewed: 2026-10-12 ICT. This is a curated index and synthesis of related MES MCP and MES Anything project knowledge, not a replacement for source evidence. Live observations below are historical snapshots from their cited artifacts; re-query before making a current operational decision.
> Authority: SAP is the ERP system of record for procurement and pre-release supply; MES owns shop-floor execution, staging, traceability and final-destination receipt evidence. AnythingLLM is a retrieval surface, not production truth.

## 1. Scope and source projects

This document consolidates relevant knowledge from:
- MES MCP canonical sources: `rag/sap/SAP_MATERIAL_READINESS.md`, `rag/sap/MATERIAL_READINESS_CONSOLIDATED_2026-10-09.md`, `rag/sap/SAP_CUSTOM_PO_TABLES.md`, `rag/sap/SAP_S4.md`, `rag/sap/SAP_SHIPMENT_TRACEABILITY.md`, `rag/mes/MATERIAL_DATA_TERMINOLOGY.md`, `rag/mes/MATERIAL_TRANSFER_SCHEMA.md`, `rag/mes/MATERIAL_EXPORT_LOGIC.md`, `rag/mes/ORACLE_LIVE_SOURCE_POLICY.md`.
- MES MCP evidence artifacts under `outputs/mes-learning/`, especially the 2026-10-08/09 multi-order, RESB/PR/PO/stock, projection/IQC/staging, and PO 4500092795 investigations, plus the 2026-10-12 PO 4500092795/00010 and blocked metadata reports.
- MES Anything knowledge corpus and worker operations: `mes-anything/rag/mes/MATERIAL_DATA_TERMINOLOGY.md` (mirrored/curated in MES MCP), `mes-anything/knowledge/generated/MES_SAP_INTEGRATION.md`, `mes-anything/knowledge/generated/SAP_INTELLIGENCE.md`, `mes-anything/docs/worker-team-operations.md`, and `mes-anything/scripts/knowledge-sync/sync.py`.
- MES Anything's `MES_RESULT_DATA_BLOB_LEARNING_20261009.md` is primarily station/test-data learning, not material-readiness authority. It is relevant only as a reminder that station execution/test evidence is a separate quality/execution domain; do not merge its defect parser observations into material readiness.

## 2. Architecture and ownership

| Layer | Authority / grain | Use | Must not be mistaken for |
|---|---|---|---|
| SAP S/4 through approved unified MES MCP read-only query | ERP order, component/reservation, PR/PO item, schedule/confirmation, delivery/material document, batch/stock, QM inspection lot/usage decision | Pre-release demand and supply evidence; GR/QM/stock truth when the source result is verified | MES line receipt or a candidate PO automatically allocated to an order |
| MES local `TRACE` sources and projections | MES-loaded order/material data, issue projection, transfer history, warehouse/line milestones | MES execution and staging evidence; convenient read-only projections with their own grain/freshness | Complete current SAP BOM, SAP ATP, unrestricted stock, or fresh SAP base-table state |
| Local projections/materialized views | Projection-specific grain and filters | Candidate discovery and reporting only after predicate/freshness reconciliation | Authoritative current SAP evidence without freshness and source-row checks |
| MES Anything RAG / generated knowledge | Dated, source-attributed curated text | Retrieval and explanation of reviewed knowledge | Live production query, current readiness status, or a way around MCP access rules |
| Local Cline worker reports | Bounded evidence artifacts | Evidence proposals for supervisor review | Canonical knowledge until independently validated and promoted |

All live MES→SAP reads must use unified MES MCP tool `oracle_mes_read_only_query` with SELECT/WITH and verified columns. No direct Oracle clients, SQL*Plus, SAP clients, shells, or `sap_query` wrappers. Production is read-only. Worker dispatch and output must be independently verified; a submitted task is not proof of execution.

## Current Admin Rule correction (2026-10-18)

SO / MES `ORDER_NO` and SAP `AUFNR` are the same production-order identifier, with leading-zero formatting differences only; no identity bridge is required. `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones (`GSTRP`, `GLTRP`, `GSTRS`, `GLTRS`). The older identity paragraph below records a prior analysis and is superseded on this point; retain it only for audit/history, not as active guidance. Source-specific order keys for material-allocation rows must still be interpreted at their own verified grain.

## 3. Canonical terms and identity rules

- SAP is the current ERP system of record. The legacy physical object `previous-ERP material allocation object` means **material information loaded into MES**, not an assertion that previous ERP is the current ERP.
- **SUPERSEDED for SO/AUFNR identity (historical 2026-10-12 note):** prior analysis treated MES `ORDER_NO` and SAP `AUFNR` as distinct and proposed a limited bridge. The 2026-10-18 Admin Rule states they are the same production-order identifier with formatting differences; do not require that bridge for identity. Any other `ORDER_NO` column from a material-allocation object remains source/grain-specific and must be interpreted separately.
- Preserve SAP material zero-padding (often 18 characters). The code/test record for SO 1029957 documents a normalization fix that left-pads numeric material keys to 18 characters while preserving original codes for traceability. This is a lookup normalization, not proof that similarly named materials or units are equivalent.
- Never allocate a PO to an SO/order component by material number alone. Require a validated allocation/requirement chain and preserve PO item, PR item, plant, order/component, quantity and UOM.
- Preserve UOM exactly. Do not compare `G` with `KG`, `MM` with `M`, or unlike UOM quantities without a verified conversion and packaging/price-unit interpretation.
- `WANTEDDATE`, PO requested dates, schedule-line dates, confirmation dates, ETD, ETA, inbound expected date, actual arrival, GR posting time, and IQC usage-decision time are distinct. `WANTEDDATE` is not ETD/ETA unless source semantics explicitly prove it.

## 4. End-to-end readiness evidence chain

Evaluate at **order-component + plant + need-date** grain; include batch/storage location/stock type where applicable.

1. **Demand identity (updated 2026-10-22):** select an order from the verified business relationship and order status, then rank by the nearest relevant production milestone. Do not use `ORDER_NO` prefix or length as a blanket exclusion. Verify original MES/SAP identifiers and source timestamp. The former `102*`/`101*`, six-character, and `02*` filter is superseded.
2. **Component population:** compare “material information loaded into MES” (`previous-ERP material allocation object`) against live SAP production-order component/reservation evidence (for example RESB, only after column validation). Record missing/extra materials and quantity/UOM differences; neither population is assumed complete by default.
3. **Remaining demand:** reconcile required, issued/withdrawn, cancelled, zero-quantity, duplicate/storage-location and reversal rows. Do not equate MES-loaded `QTY_ISSUED`, SAP RESB withdrawn quantity, `MV_MATERIAL_ISSUE`, and MES transfers/MI.
4. **Procurement path:** demand/component → PR item → PO item → schedule line/confirmation. Verify exact item keys, deletion/completion/release state, open quantity, supplier and plant. A material-number match is only a candidate, not allocation.
5. **Delivery and material documents:** resolve PO item to inbound delivery using verified document/item references, then inspect full material-document history. Distinguish 107/109 and other movement types, reversals, quantities, signs, batches, dates and storage locations. EKBE quantity may disagree with MATDOC quantity; do not silently choose one.
6. **QM gate:** resolve the inspection lot by actual material/document/batch/plant keys and inspect usage decision/release. A GR, delivery status, or created inspection lot does not by itself prove usable/released stock.
7. **Eligible stock:** reconcile stock by plant, storage location, batch, stock category and snapshot time. Keep unrestricted, quality-inspection, blocked/restricted, transfer and returns stock separate. Consider special stock, reservations, consumption and reversals.
8. **MES staging/fulfillment:** follow preparation/kanban, warehouse transfer and destination receipt. For the documented staging tool, MI and BB have different final-receipt gates based on department; intermediate picking/transfer states are progress only and must not be added to final receipt.
9. **Need-date coverage:** compare remaining demand with eligible stock and validated incoming supply allocated to the same order/component by the need date, using compatible UOM and freshness.
10. **Decision:** return component-level evidence and reason codes. Keep `READY_FOR_RELEASE`, execution/staging readiness and `UNKNOWN` distinct. Overall READY/SHORTAGE requires complete evidence; missing or timed-out inputs yield UNKNOWN/UNVERIFIED, not zero.

## 5. Reusable rules supported by multiple prior cases

These are cross-case patterns in historical live artifacts/code tests, not a fresh 2026-10-12 live verification. Revalidate before operational use.

### R1 — MES-loaded material list is not guaranteed to equal SAP component demand
- Evidence: the five-order reconciliation sample (1029940, 1029950, 1029951, 1029953, 1029957) found matching totals for some orders, but component-population differences for 1029951 and 1029953; the future-need sample 1027475 had 13 positive MES-loaded materials versus 24 distinct SAP RESB materials, including extra material 20007495; order 1030582 showed 34 loaded-material rows, zero loaded `QTY_ISSUED`, zero rows in two transfer projections, yet 44 `MV_MATERIAL_ISSUE` rows.
- Rule: reconcile source populations and grain for each order; do not use loaded material rows or `MATERIAL_STATE='NOT IN SAP'` as proof of SAP order/BOM absence.
- Confidence: high for the non-equivalence; completeness of either population remains case/source dependent.

### R2 — Material-number PO candidates do not establish order allocation or readiness
- Evidence: SO 1029957 returned candidate PO rows by component material, but allocation to the SO was explicitly unproven. PO 4500092795/00010 was a candidate for material 000000000001847650; separate live order/component investigations found projection/source discrepancies and other PO lines outside the custom projection.
- Rule: require a verified order-component-to-PR/PO allocation path; never allocate by material alone.
- Confidence: high.

### R3 — MES staging, SAP withdrawal/issue, GR, stock and IQC are separate states
- Evidence: 1029957 had MES staging NOT_READY with 0/6 final component receipts in one captured state; 1027475 had an ambiguous department/plan mapping that prevented a single staging conclusion; 1030582 had material issue rows despite no matching rows in the queried transfer projections. PO 4500092795 has historical evidence of movement 107 followed by movement 109 and a linked inspection lot, while current stock buckets in the 2026-10-12 investigation were zero and QAVE returned no row for the queried inspection lot.
- Rule: model separate evidence gates and timestamps; do not infer stock or release from staging, material issue, GR, or inspection-lot creation alone.
- Confidence: high for separation of states; PO 4500092795's current disposition needs fresh verification.

### R4 — Projection zero rows and metadata/query failures are scoped gaps, not proof of absence
- Evidence: custom `TRACE.MV_PURCHASE_ORDERS` returned no rows for some components for which standard SAP queries found PO/inbound-delivery evidence; its filter requires positive open quantity predicates, and PO 4500092795/00010 showed a source schedule row that did not reconcile with the existing projection candidate. Metadata calls have failed with DPY-4011 and queries have failed with ORA-00904 for unverified columns.
- Rule: label `NO_ROW_IN_THIS_PROJECTION_SCOPE`, `GAP/TIMEOUT`, `COLUMN_UNVERIFIED` or `SOURCE_PROJECTION_MISMATCH`; do not translate them into “no PO/stock/GR/QM”.
- Confidence: high.

### R5 — Date and quantity semantics must be source-specific
- Evidence: PO projection `WANTEDDATE` disagreed with the live schedule row's `EINDT` for PO 4500092795/00010; different reports recorded different `WEMNG`/EKBE/MATDOC snapshots. Order 1030779 had component `DUE_DATE` 2026-10-04 while plan revised start was 2026-10-28 and need date 2026-10-30.
- Rule: preserve requested, confirmed, expected, actual and need dates separately; reconcile snapshot time, movement history, UOM and quantity fields before computing coverage.
- Confidence: high.

## 6. Important bounded live evidence examples (historical snapshots)

### PO 4500092795 / item 00010 — contradictory lifecycle evidence, do not generalize from this one PO
- Key chain in the 2026-10-12 artifact: material `000000000001847650`, plant `6730`, batch `0000165521`, storage location `673D`, inbound delivery `0180055331/000030`, PR `4028558838/00010`, material document `5000162769`.
- One captured schedule line reported MENGE=WEMNG=1320 and EINDT 2026-10-06. Another source/projection reconciliation reported current Z schedule WEMNG=0 and found the MV candidate did not match the current source predicate. Treat this as snapshot/source discrepancy, not as one timeless value.
- Historical material document rows showed movement 107 on 2026-10-07 and movement 109 on 2026-10-12; a 109 document had paired lines involving quality and storage location 673D. Exact movement semantics and quantity fields must be checked against current SAP documentation and live rows.
- The 2026-10-12 inspection artifact reported all queried MCHB stock buckets zero, MARD stock zero in the inspected storage locations, QALS lot `170000117766`, and zero QAVE rows for that lot. The same artifact reports QALS `LOSMENGE=5610` against PO quantity 1320; its semantics/grain require reconciliation. Conclusion in that artifact was UNVERIFIED, not a general rule.
- An earlier 2026-10-09 artifact reported a movement-107 row with zero EKBE quantity and no completed confirmation query. These are different observation times and query scopes; do not merge them into a single current status.

### Order/component samples
- 1029957 / part 20007574: one historical order sample, need date 2026-10-21 in the cited research. Six loaded-material rows; candidate PO evidence for 01825591 and 01847650; PO-to-order allocation unproven; staging was NOT_READY in the recorded state. Not a current forecast.
- 1027475 / part 20000712: one historical future-need sample; SAP RESB contained additional component 20007495 absent from loaded-material positive rows; plan mapping ambiguity affected staging interpretation.
- 1030582 / part 01853835: one historical sample with loaded-material, SAP reservation, material-issue and staging-projection counts that did not agree; DWH row-level follow-up was blocked by invalid assumed columns/slow queries.
- 1030779 / part 20008839: historical staging sample; zero final BB receipt in the captured state and three components with no staging transfer evidence; this is not proof of zero SAP stock or no PO.
- These cases count as distinct order examples, but not every case contains a fully verified procurement→GR→QM→stock chain. Do not claim a complete cross-case end-to-end lifecycle rule from them.

## 7. Readiness status contract

| Status | Minimum meaning | Disallowed shortcut |
|---|---|---|
| `READY_FOR_RELEASE` | Every mandatory component covered by eligible stock and/or validated allocated supply by need date, with required GR/QM and quantity/UOM checks satisfied | PO candidate exists; GR exists; staging is in progress |
| `EXECUTION_READY` / destination-ready | MES-specific final receipt/fulfillment gates are satisfied for the relevant order/department and component population | SAP unrestricted stock assumed from warehouse intermediate state |
| `AT_RISK` | Coverage may exist, but a required promise, freshness or unresolved critical dependency is uncertain/late | Use without named evidence and reason |
| `SHORTAGE` | Quantified deficit after eligible stock and validated incoming supply by need date, at compatible grain/UOM | Empty projection, timeout, no staging row, or one zero-stock bucket |
| `UNKNOWN` / `UNVERIFIED` | Missing, stale, contradictory or insufficient evidence prevents a defensible decision | Convert to zero/false/SHORTAGE without further proof |

Every result should return order identity and verified SAP bridge, component/material keys, plant/storage location/batch where applicable, required/open/eligible/incoming quantities and UOM, need date, source timestamps, evidence sources, exceptions, confidence and missing gates.

## 8. Evidence and multi-case governance

- For each reusable rule, use at least 2 independent live-verified cases before cross-case promotion; target 3+ and seek a disconfirming/holdout case. Historical artifacts support investigation but do not count as a fresh live check for current readiness.
- A case is evidence, not the rule. Record sample selection, source grain, keys, joins, status semantics, observation time, row count, counterexamples, confidence and limitations.
- Distinguish: verified fact for one case; repeated cross-case pattern; hypothesis; accepted conditional rule; unresolved contradiction.
- Empty results, query errors, timeout, cancellation, schema errors, stale projections and bounded filters are not evidence of universal absence.
- Workers only propose evidence and must not edit canonical RAG or AnythingLLM source documents. Supervisor validates and deduplicates, then promotes concise knowledge while preserving detailed dated artifacts.
- Do not repeat completed lookups unless resolving a named gap. Prefer the highest-value unresolved chain; PO 4500092795/00010 is useful for investigating projection/source and 107/109/QM/stock discrepancies, but it is only one sample.

## 9. Knowledge distribution and sync

- Canonical source-of-truth knowledge: `mes-mcp/rag/sap/SAP_MATERIAL_READINESS.md` plus this cross-project synthesis and linked detailed artifacts.
- MES-specific material terminology and live-source policy remain in `mes-mcp/rag/mes/MATERIAL_DATA_TERMINOLOGY.md` and `ORACLE_LIVE_SOURCE_POLICY.md`.
- AnythingLLM is downstream: `mes-anything/scripts/knowledge-sync/sync.py` detects source hashes, generates `knowledge/generated/MES_INTELLIGENCE.md`, `SAP_INTELLIGENCE.md`, and `MES_SAP_INTEGRATION.md`, uploads/embeds them into workspace `mes-anything`, verifies document presence, and records state in `knowledge/manifests/sync-state.json`.
- The reviewed manifest at 2026-10-12 11:00 UTC showed `completed-no-change`, source `sap/SAP_MATERIAL_READINESS.md` hash `114d5ee27ea77bf8cf7dc89cb70e3791138c810983e766a43ff847bdaa5e12c6`, and existing SAP/MES-SAP generated documents marked synced. This is historical sync evidence, not proof that a future sync succeeds.
- Do not overwrite generated knowledge by hand, create duplicate AnythingLLM documents manually, or claim a sync without successful exit, updated manifest and workspace-document verification.

## 10. Open questions / next evidence

1. Fix and verify the approved metadata path for EKKO/EKBE/QALS/QAVE/MARD/MCHB columns after the observed DPY-4011 and invalid identifier errors; do not guess columns.
2. Reconcile the latest source/projection state for PO 4500092795/00010, including source schedule, confirmation, all material documents/reversals, delivery, batch stock, inspection lot and usage decision, at a consistent observation window.
3. Verify an explicit order-component allocation key between SAP demand/reservations and PR/PO supply; material-only matching is insufficient.
4. Validate the full component population and UOM conversions for two or more independent recent valid orders, targeting three and including a counterexample.
5. Confirm MV refresh/freshness metadata without refreshing any production view.
6. Verify MES transfer/kanban/line destination mappings and final receipt quantities at component/order grain; preserve plan/dept ambiguity.
7. Keep SAP generic movement/QM semantics separate from local live observations and cite official SAP documentation with check date before promoting generic semantics.

## Source evidence map

- `outputs/mes-learning/20261012T1608+0700-material-readiness-4500092795-00010.md` — detailed 2026-10-12 PO/GR/107/109/batch/QALS/QAVE/stock snapshot and contradictions.
- `outputs/mes-learning/20261009T-material-readiness-po-4500092795-live-reconciliation.md` — source schedule vs MV filter discrepancy.
- `outputs/mes-learning/20261009T-material-readiness-po-4500092795-movement109-delivery-batch.md` — movement 109 and delivery/batch linkage.
- `outputs/mes-learning/20261009T-material-readiness-1029957-normalization-and-chain.md` — MATNR normalization code/test, six-component sample, candidate PO and staging evidence.
- `outputs/mes-learning/20261009T-material-readiness-sap-resb-pr-po-stock-live.md` — multi-order RESB/PR/PO/stock comparison.
- `outputs/mes-learning/20261009T-material-readiness-projection-iqc-staging-followup.md` and `20261009T-material-readiness-1028454-pr-po-stock-live.md` — projection, IQC, staging and population discrepancies.
- `outputs/mes-learning/20261008T-material-readiness-controlled-research-dwh-1030582.md` — DWH schema/query blockers and order 1030582 evidence.
- `outputs/mes-learning/20261012T1642+0700-material-readiness-mining-run-blocked.md` — current metadata gate and no-new-evidence report.
- `rag/mes/MATERIAL_DATA_TERMINOLOGY.md` — canonical source terminology.
- `../mes-anything/knowledge/generated/MES_SAP_INTEGRATION.md` and `knowledge/manifests/sync-state.json` on FVN-ML-001 — downstream integration synthesis and last recorded sync state.
