# Material Readiness — Canonical Learning Summary

**Knowledge date:** 2026-10-22
**Scope:** MES Anything / MES MCP / SAP MCP / Cline learning
**Status:** Canonical reasoning baseline; case-specific readiness findings remain evidence-scoped.

## 1. Purpose and decision contract

Material Readiness (MR) answers whether every required component for a specific production order can be supplied in an eligible state, in the correct quantity and unit, allocated to the order/plant, and available by the component need date. It is not equivalent to BOM existence, PO existence, a delivery schedule, a posted receipt, or zero/positive plant stock in isolation.

For each decision, return:
- production order identity and confirmed dates;
- component demand population and completeness;
- per-component supply evidence, stock category, procurement/receipt lifecycle and allocation;
- quality-release/usage-decision evidence where applicable;
- unit-of-measure and conversion evidence;
- supply-by-need-date coverage;
- source provenance, scope, timestamp, pagination/completeness and contradictions;
- decision plus explicit unresolved gates.

Do not declare READY/READY_FOR_RELEASE or SHORTAGE while material evidence gates are incomplete. Use UNVERIFIED when evidence is missing, contradictory, stale, truncated, timed out, or not captured.

## 2. Authoritative order identity and date rules

The user-confirmed Admin Rule dated 2026-10-18 governs:
- MES SO / ORDER_NO and SAP AUFNR identify the same production order; leading-zero formatting may differ (example: 1027474 ↔ 000001027474).
- Normalize leading zeros for comparison while preserving the original identifier and source provenance. Handle null/all-zero values explicitly. Do not require TRACE.SAP_SHOP_ORDERS or another bridge before resolving identity.
- Confirmed date source is TRACE.MV_PP_ORDER:
  - GSTRP = Basic Start Date
  - GLTRP = Basic Finish Date
  - GSTRS = Scheduled Start Date
  - GLTRS = Scheduled Finish Date
- A missing bridge does not block identity. It also does not prove readiness: demand, plant, allocation, eligible stock, receipt/reversal lifecycle, QM release, UOM and need-date coverage are independent gates.

## 3. Demand model

Resolve a bounded, order-specific component population. Preserve production order, component material, plant, reservation/item keys, required/open/withdrawn quantities, UOM, and need date. Distinguish:
1. order component demand/reservations;
2. material/BOM master structure;
3. material-number matches in procurement;
4. supply actually linked or allocated to the order.

These are not interchangeable. A common material number between a component and PO item does not, by itself, prove order-specific allocation. Aggregate totals across different materials must not be described as a single-material quantity.

## 4. Supply chain and independent evidence gates

Evaluate the full relevant chain using verified keys and source grain:
- eligible stock by material, plant, storage location, batch and stock category;
- purchase requisition coverage;
- PO header/item and schedule line, deletion/closure indicators and dates;
- goods-receipt material documents and PO history;
- reversals, release/follow-on movements and subsequent stock movements;
- receipt-specific inspection lot, usage decision and quality-driven stock posting;
- exact order/component allocation;
- UOM compatibility and verified conversion;
- supply timing relative to each component's need date.

A PO schedule is not confirmed usable supply. A goods receipt is historical movement evidence, not a current usable-stock balance. Zero MARD/MCHB buckets do not necessarily cover valuated GR-blocked stock or every special-stock category. No QALS/QAVE/QAMB match in a bounded scope is not proof that QM is unnecessary or that no inspection exists globally. A movement code or blank stock/quality field must be interpreted only after its semantics and source scope are verified.

## 5. Decision semantics

- READY / READY_FOR_RELEASE: only when all required component-level gates are evidenced and supply coverage meets need dates under verified rules.
- AT_RISK / LATE: evidence supports supply risk or timing miss, with scope and timing explicit.
- SHORTAGE: only after demand and all eligible supply paths, stock categories, receipts, PR/PO coverage, allocation and UOM reconcile sufficiently to establish a deficit.
- UNVERIFIED: evidence incomplete, contradictory, stale, truncated, failed, or cannot establish business meaning.
- Zero rows = NOT FOUND IN THIS EVIDENCE SOURCE/SCOPE, not DID NOT HAPPEN.
- Do not infer readiness from a PO, material match, schedule quantity, receipt movement, zero issue quantity, empty projection, or ordinary stock buckets alone.

## 6. MES execution is a separate phase

Assess MES material preparation, staging, warehouse transfer/fulfillment, MI and line receipt/consumption only after SAP-side supply evidence, and only where the current Admin Rules permit those sources. Current MR scope explicitly excludes material-issue/transfer projections, MES staging/fulfillment views, MI sources, IFS-named objects and TRACE.COMPONENT_USED as evidence for the SAP-side readiness decision. Historical case notes that used these sources are audit history, not current MR evidence. OEE-sourced RELEASE_NO/SEQUENCE_NO must never be used for identity or readiness.

Line Control ORDER_ID must not be assumed equivalent to MES ORDER_NO. Routing/layout is not execution evidence.

## 7. Query and learning governance

- All live MES/SAP production reads must use authenticated unified MES MCP oracle_mes_read_only_query, SELECT/WITH only, verified columns, bound parameters, bounded timeouts, and deterministic pagination.
- Explicit prior approval is required for each exact live query/template, parameters and scope, including metadata/connectivity probes and fixed-purpose tool queries. No approval means no live execution.
- Never bypass through direct Oracle clients, SQL*Plus, SAP clients, DB shells or sap_query wrappers. Never write production data or refresh materialized views during learning.
- Inspect existing knowledge/logs and active task state before starting work. Do not overlap active workers or create duplicate tasks.
- Row limits must select newest records with deterministic ordering and stable tie-breakers. Pagination must cover the intended population; do not limit a pre-join input in a way that removes matches. Record page/cursor, counts, first/last keys, truncation and remaining scope.
- Distinguish candidate hypothesis → evidence_validated → approved → promoted; rejected knowledge must not be silently reused. Cite source, query/object, observed fields, sample scope/statistics, validation date, confidence and remaining gaps.
- Preserve worktree changes and secrets; no reset, clean, discard, commit or deployment without authorization.

## 8. Case study: SAP order 000001030275 (assessment 2026-10-22)

Target need date: 2026-10-24; plant 6730; product 1859739; planned quantity 11,052 ST. Confirmed order milestones in the supplied report were basic/scheduled start 2026-10-22 and finish 2026-10-24.

The bounded assessment returned 44 reservation lines for 44 materials, aggregate open reservation quantity 541,774 ST (cross-material aggregate only), all due 2026-10-24. All queried ordinary MARD buckets and grouped MCHB bucket totals were zero for the 44 materials. Thirteen active PO schedule lines across nine materials were due by the need date; seven movement-107 receipts were found, summing 285,562 ST of historical receipt-movement quantity. Current eligible balance, complete release/reversal lifecycle, receipt-specific QM usage decision, PR coverage, and order-specific supply allocation were not established. One exact receipt batch lacked an MCHB row in the checked plant scope.

**Conclusion remains UNVERIFIED — high supply risk; do not classify READY_FOR_RELEASE. Do not yet classify formal SHORTAGE.** The query scope was bounded; absent rows are not global absence. Required follow-up: reconcile valuated GR-blocked/special stock, full receipt lifecycle, inspection lot/usage decision and stock posting, PR coverage, order-specific allocation, UOM, and supply-by-need-date. Re-run bounded, paginated checks through the approved path only.

## 9. Required MR answer format

1. Decision and target need date.
2. Order identity/date provenance.
3. Demand completeness: lines/materials, quantities and UOM, need dates, page/scope status.
4. Per-component evidence matrix: demand; stock by category; PR/PO/schedule; GR/reversal/release; QM; allocation; UOM; need-date coverage.
5. Evidence path and source provenance for every material conclusion.
6. Contradictions and missing evidence.
7. Exact next query/check needed to close each gap.
8. Explicit statement that incomplete evidence is UNVERIFIED, not silently READY or SHORTAGE.

## 10. Provenance and precedence

This summary consolidates user-provided project Admin Rule ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md, existing MR knowledge in rag/mes-anything/MATERIAL_READINESS_RULES.md, SAP MR investigation notes, and the supplied live assessment for order 000001030275 dated 2026-10-22. The case figures are a dated, bounded snapshot, not current truth for other orders or later times. The user-confirmed Admin Rule and current MR exclusions override contradictory historical notes. General SAP table names or external reference material are hypotheses until verified in this installation's approved schema/data path.
