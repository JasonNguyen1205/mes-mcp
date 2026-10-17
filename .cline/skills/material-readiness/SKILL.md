---
name: material-readiness
description: Multi-case evidence mining for MES/SAP material readiness using the unified MES MCP.
version: 1
---

# Material Readiness — Multi-Case Evidence Mining

## Canonical knowledge and authority
Read `rag/sap/MATERIAL_READINESS_CONSOLIDATED_2026-10-09.md`, `rag/sap/MATERIAL_READINESS_CROSS_PROJECT_CONSOLIDATION_2026-10-12.md`, `rag/sap/SAP_MATERIAL_READINESS.md`, `rag/mes/MATERIAL_DATA_TERMINOLOGY.md` and `rag/mes/ORACLE_LIVE_SOURCE_POLICY.md` when present. Historical cases guide discovery but are not current state. SAP is ERP system of record for procurement/pre-release supply; MES owns shop-floor execution, staging, traceability and final receipt. RAG/AnythingLLM is not production truth.

## Mandatory multi-case learning
- Never promote a reusable rule from a single case.
- Require at least 2 independent live-verified cases per candidate rule; target 3+ and seek a disconfirming/holdout case.
- Select bounded cases with explicit filters and observation times. Prefer recent eligible orders `102*`, then `101*`; exclude exactly six-character order numbers and `02*` as specified by project rules.
- Compare cases at the same grain with verified keys, source semantics, filters and time windows. Record positive, negative, contradictory and missing evidence.
- Historical artifacts do not count as fresh live verification for current readiness.
- If fewer than 2 independent live-verified cases support a rule, label it SINGLE-CASE OBSERVATION / HYPOTHESIS and do not promote it.
- Use candidate → validation → approved → promoted. Workers propose; supervisor independently validates, deduplicates and approves before canonical RAG/AnythingLLM changes.

## End-to-end evidence chain
Evaluate at order-component + plant + need-date grain; add batch, storage location and stock category where relevant:
1. Demand identity and verified MES ORDER_NO ↔ SAP AUFNR bridge.
2. Component population: reconcile MES-loaded material information against live SAP components/reservations.
3. Remaining demand: required, issued/withdrawn, cancelled, zero, duplicate, storage-location and reversal rows.
4. Procurement: requirement/component → PR item → PO item → schedule line/confirmation. Material-only match is not allocation.
5. Delivery/material documents: verified document/item links; full movements, reversals, signs, quantities, batches, storage locations and dates.
6. QM inspection lot and usage decision/release using verified keys. GR or lot creation alone does not prove usable stock.
7. Eligible stock by plant, storage location, batch, stock category, special stock, reservations, consumption, reversals and snapshot time.
8. MES preparation/kanban, warehouse transfer and final destination receipt. Intermediate transfer is progress, not fulfillment.
9. Need-date coverage with eligible stock and validated incoming supply allocated to the same component/order, compatible UOM and freshness.
10. Return component evidence, missing gates and reason codes; keep pre-release readiness distinct from MES execution/destination readiness.

## Status contract
- `READY_FOR_RELEASE`: all mandatory components covered by eligible stock and/or validated allocated supply by need date, required GR/QM and UOM checks satisfied.
- `EXECUTION_READY` / destination-ready: MES final receipt/fulfillment gates satisfied for the relevant order/department/component population.
- `AT_RISK`: named promise, freshness or critical dependency is uncertain/late.
- `SHORTAGE`: quantified deficit after eligible stock and validated incoming supply at compatible grain/UOM.
- `UNKNOWN` / `UNVERIFIED`: missing, stale, contradictory or insufficient evidence.
Never infer READY from a PO, confirmation, delivery, issue, GR, transfer, staging progress, a single zero-stock bucket or projection flag. Never map transfer `STATUS` directly to READY.

## Query and evidence safety
- All live MES→SAP queries must use unified MES MCP `oracle_mes_read_only_query`, only `SELECT`/`WITH`, and verified columns. No direct Oracle client, SQL*Plus, SAP client, DB shell or `sap_query` wrapper.
- Search relevant RAG before query design. Record filenames and rules.
- Verify metadata before joins; never infer allocation from material number alone.
- Do not limit rows before joins when that can hide related rows. Page large data using stable keys and explicit cursor/completion metadata; sort newest-first where relevant.
- Timeout, schema error, empty projection, bounded zero rows, stale view or incomplete page is a scoped gap, not proof of absence.
- Preserve UOM; keep requested, confirmed, expected, actual and need dates distinct. Normalization is for lookup only and must preserve original IDs.
- Per case record: order/part/component, plant, need date, query scope, tool/source, timestamp, row count, gates reached, missing gates, contradictions, status and limitations. Label source/inference categories separately.

## Completion criteria
A cycle is complete only when RAG-first lookup and live read-only evidence are documented or blocked domains named; every promoted rule is supported by at least two independent live-verified cases (target three plus holdout); contradictions stay explicit; supervisor approval precedes promotion; dated artifacts have checkpoints; and no production writes/config changes occur.

### OEE Database Order-Key Exclusion (Admin Rule — 2026-10-17)

**Do not use `RELEASE_NO` or `SEQUENCE_NO` values sourced from the OEE database.** This exclusion overrides any general instruction to preserve composite order identity when those values originate in OEE.

- Do not select, filter, join, group, rank, correlate, or infer order identity/readiness using OEE-sourced `RELEASE_NO` or `SEQUENCE_NO`. Do not use them as fallback keys when another source is missing or ambiguous.
- Build and verify order identity only from approved, schema-verified MES/SAP sources and their validated relationships. Do not silently substitute OEE values for missing keys.
- If the order cannot be uniquely resolved without OEE-sourced release/sequence values, report the identity/linkage as `UNVERIFIED` and state the evidence gap.
- This is source-specific: it does not prohibit use of same-named fields from an independently verified, approved non-OEE source when needed and authorized. Record source provenance for every identity key.
