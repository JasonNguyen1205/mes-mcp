---
name: material-readiness
description: Multi-case evidence mining for MES/SAP material readiness using the unified MES MCP.
version: 1
---

# Material Readiness — Multi-Case Evidence Mining

## Skill routing
- Use .cline/skills/mr-schema-discovery/SKILL.md to verify schema, columns, keys, relationships and page/checkpoint completeness before designing business joins.
- Use .cline/skills/mr-production-orders/SKILL.md for bounded production-order discovery, SO/AUFNR identity normalization and confirmed date milestones.
- The pagination helper at src/mes_mcp/pagination.py validates caller-supplied keyset page streams; the caller must supply a verified SQL fetcher and durable checkpoint store. Its existence does not itself authorize live mining or prove a live data scope complete.
- The operator hold below remains in force for knowledge-discovery/worker-mining cycles unless the user explicitly re-enables them.

## Operator hold and current source policy (2026-10-17)
- Do not start, resume, dispatch or auto-retry Material Readiness knowledge-discovery/worker-mining cycles unless the user explicitly re-enables them. This skill describes policy for authorized future work; it does not authorize starting a cycle.
- Current readiness evidence excludes material-issue projections, transfer/issue history, MES staging/fulfillment views, MI sources, all IFS-named objects and TRACE.COMPONENT_USED. Historical sections below are audit context, not current source instructions.
- SAP demand/procurement evidence and MES execution/destination evidence are separate contracts. Do not use staging/transfer/MI/issue evidence to upgrade pre-release readiness.
- Reference `rag/sap/SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md` for the new user-provided SD–PP–MM/BOM/stock material. All table, field, movement and join claims there remain reference-only until verified through the unified MES MCP workflow.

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

## Evidence chain and readiness boundaries
Evaluate SAP pre-release readiness at order-component + plant + need-date grain; add batch, storage location and stock category where relevant:
1. Apply the Admin Rule: MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identifier; normalize leading zeroes for comparison and preserve original values. Do not require a bridge or use missing `TRACE.SAP_SHOP_ORDERS` rows as an identity blocker. Never use OEE-sourced `RELEASE_NO`/`SEQUENCE_NO`.
2. Use `TRACE.MV_PP_ORDER` as the confirmed source for production-order dates: `GSTRP` Basic Start, `GLTRP` Basic Finish, `GSTRS` Scheduled Start, `GLTRS` Scheduled Finish. Do not replace these with dates from `TRACE.SAP_SHOP_ORDERS`.
3. Establish component demand from an approved, schema-verified SAP source (candidate `SAPSR3.RESB@S4`); verify live metadata, keys, units and bounded result completeness. This demand-evidence verification is separate from order identity.
4. Reconcile required demand and relevant SAP-side cancellation/deletion/reversal semantics only from approved sources. Do not use material-issue projections, transfer/issue history, MES staging/fulfillment, MI, IFS-named sources or TRACE.COMPONENT_USED as readiness evidence.
5. Procurement: requirement/component → PR item → PO item → schedule line/confirmation. Verify document/item relationships and allocation; material-only match is not allocation.
6. Delivery/material documents: use approved, verified document/item links; interpret movement signs, reversals, quantities, batches, storage locations and dates. GR or delivery evidence alone does not prove usable stock.
7. QM inspection lot and usage decision/release using verified keys. A created lot or GR does not itself prove unrestricted usable stock.
8. Eligible stock by plant, storage location, batch, stock category, special stock, reservations and snapshot time; reconcile UOM and avoid double-counting supply.
9. Compute need-date coverage only from eligible stock and validated incoming supply allocated to the same component/order, with compatible UOM and freshness. If a required gate is missing, return UNVERIFIED.
10. Keep MES preparation/Kanban, warehouse transfer, MI and final destination receipt in a separate post-release execution/destination-readiness report. These are not inputs to the current pre-release SAP Material Readiness result.
11. Return evidence, provenance, missing gates, contradictions and reason codes. Never turn a candidate join or incomplete page into an operational conclusion.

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
- This is source-specific: it does not prohibit use of same-named fields from an independently verified, approved non-OEE source when needed and authorized. Record source provenance for every identity key.\n\n### SAP S/4 DB-link timeout policy (2026-10-21)\n\n- For a narrowly scoped SAPSR3.<OBJECT>@S4 read-only query, an explicit timeout_ms may be set from 5,000 through 1,800,000 (30 minutes) when remote connection/query latency justifies it. The default remains 30,000 ms.\n- Non-SAP/MES queries and DUAL@S4 connectivity probes remain capped at 60,000 ms. The extended ceiling is source-specific, not a global timeout increase.\n- Every query must retain narrow predicates, binds, deterministic ordering/keyset pagination when scanning a scope, and a bounded page/result size. A longer timeout never authorizes an unbounded query.\n- Oracle call_timeout, the result-cache single-flight wait, and authenticated MCP transport must allow the selected timeout plus a small cleanup margin. Timeout remains part of the result-cache key.\n