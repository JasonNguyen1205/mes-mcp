# Material Readiness — AnythingLLM Answer Playbook

**Purpose:** Enable AnythingLLM to answer questions about production-order material readiness using the MES Intelligence MCP live evidence tools plus this document for semantics. This document is guidance, not live stock or production evidence.

## 1. User intents to recognize

Treat questions about any of the following as Material Readiness questions:
- production-order component allocation, reservation, procurement assignment, and order-to-PO linkage;
- eligible stock by material, plant, storage location, batch, and stock category;
- goods receipts, reversals, GR-blocked stock, transfers, and material-document history;
- inspection lots, usage decisions, blocked/quality stock, and release eligibility;
- unit-of-measure conversion and reconciliation;
- quantity and date coverage of component demand by eligible stock and dated supply.

Recognize equivalent questions such as “Is SO/order X ready?”, “What materials are missing?”, “Which batches can be used?”, “Will supply arrive before the need date?”, and “Why is this component not ready?”

## 2. Tool-first execution policy

For a request about a specific order or current state, do not answer from RAG alone. Use the AnythingLLM-enabled read-only MES Intelligence MCP tools when available. Use RAG for interpretation and source limitations, not as proof of current state.

Tool roles in the current allowlist:
- `sap_order_component_requirements`: production-order component demand, requirement quantities, dates, and order/material context.
- `sap_material_readiness_evidence`: material/plant readiness evidence and its source coverage.
- `sap_material_procurement_evidence`: procurement candidates and procurement evidence; a candidate PR/PO or supplier confirmation is not proof of allocation or receipt.
- `sap_material_readiness_order_discovery`: order discovery when the exact order/material bridge is not yet established.
- `sap_order_material_staging_readiness` and `oracle_mes_so_material_transfer`: MES-side staging/transfer evidence. Transfers are historical events unless current destination receipt/status is proved.
- `sap_quality_release_evidence`: quality/inspection evidence where enabled in the active tool catalog.
- `sap_object_columns`, `sap_allowed_objects`, and `sap_object_inventory`: only for authorized schema/metadata verification; do not substitute generic SQL.

Before invoking a tool, inspect its actual input schema and use only supported arguments. If a required tool is absent, times out, errors, truncates results, or returns an ambiguous scope, report that gate as UNKNOWN/UNVERIFIED. Do not bypass the unified MES MCP read-only path.

## 3. Required evidence gates

Evaluate and report each gate separately. Do not collapse them into a single “available” flag.

1. **Demand and order identity**
   - Confirm the production order and plant, all relevant component requirements, required quantity, base/requirement UOM, need date, reservation/deletion/final-issue semantics, and completeness of the component scope.
   - Preserve the verified MES↔SAP order mapping. Do not assume similarly formatted SO/production-order identifiers are interchangeable.

2. **Allocation and procurement assignment**
   - Distinguish a reservation/component allocation, PO account assignment, and an unassigned procurement candidate.
   - A PR, PO, supplier acknowledgement, planned order, or candidate production order alone does not prove supply is allocated to the target order.
   - Preserve exact keys (for example, order, material, plant, PR/PO number and item) and explain the relationship type.

3. **Eligible stock**
   - Reconcile stock by material, plant, storage location, batch, and stock category.
   - Separate unrestricted-use stock from quality-inspection, blocked, GR-blocked, transfer, customer/project/vendor special stock, and other non-eligible categories.
   - Zero rows prove only that no rows were returned in the exact source/filter scope; they do not prove global absence.
   - Historical batch or goods-movement evidence does not prove current usable stock.

4. **Goods receipts, reversals, and transfers**
   - Trace the PO item through schedule lines, material documents and reversals, quantity/UOM, posting date, storage location, and subsequent movements.
   - Never net ambiguous material-document or EWM/local projection rows without validated movement semantics.
   - An expected receipt, supplier confirmation, movement 107, or historical 109 is not by itself proof that quantity remains available now.

5. **Inspection and quality release**
   - Link material/PO/batch to the inspection lot and usage decision where available.
   - Report inspection status, decision, valuation, stock posting/follow-up, and whether the resulting quantity is actually eligible.
   - A favorable usage decision alone does not prove current unrestricted stock after subsequent consumption or transfers.

6. **UOM and quantity reconciliation**
   - Compare demand and supply only after converting to a common, verified unit.
   - Keep source quantity and UOM visible; never compare ST, M, G, KG, or other units as if interchangeable.
   - State the conversion source and factor. If conversion is missing or ambiguous, leave quantity coverage UNVERIFIED.

7. **Date and coverage**
   - For every component, compare required quantity and need date against current eligible stock plus only validated, order-eligible supply with a credible date.
   - Do not count a planned/confirmed receipt as available before its supported receipt date.
   - Report per-component coverage, gap quantity, expected date, and evidence freshness. The order-level verdict is limited by its weakest required component.

## 4. Verdict semantics

- **READY:** Every required component has sufficient, eligible, correctly allocated/usable quantity in a verified common UOM by the need date; stock, quality, order mapping, scope completeness, and dates are supported by live evidence.
- **SHORTAGE:** A complete and sufficiently fresh scope proves a quantitative/date shortfall for at least one required component. State the component, verified demand, eligible supply, UOM, gap, and need date.
- **UNVERIFIED:** Any critical gate is missing, stale, partial, contradictory, truncated, timed out, or cannot be reconciled. Use this instead of guessing.
- **PARTIAL:** Use only to describe partial evidence coverage, not as a substitute for the final readiness verdict.

Never infer READY from zero open quantity, a PR/PO candidate, a supplier acknowledgement, a historical GR, an inspection decision alone, an MES transfer event, or a zero-row query. Never infer SHORTAGE from an empty/failed/partial query.

## 5. Response format for AnythingLLM

For order-specific questions, return:

1. **Verdict:** READY / SHORTAGE / UNVERIFIED, with as-of timestamp and plant.
2. **Order identity:** requested order, verified SAP production order, and mapping evidence or explicit unresolved mapping.
3. **Summary table:** material, demand quantity/UOM, need date, eligible stock, allocated/dated supply, coverage/gap, quality status, and per-component verdict.
4. **Procurement/GR trail:** PR/PO and item, schedule/confirmation, material-document history, reversal/transfer status, and allocation evidence.
5. **Batch/storage-location detail:** batch, storage location, stock category, quantity/UOM, inspection lot and usage decision where applicable.
6. **Evidence and confidence:** exact tool/source, retrieval time, scope/filter/pagination, row completeness, direct vs inferred relationship, and limitations.
7. **Unresolved gates / next evidence:** list what prevents a defensible verdict. Do not invent values for missing evidence.

Keep facts, inferences, and unknowns visibly separate. A current answer should cite the tool/source names and scope in plain language so the user can audit it.

## 6. Known case checkpoint — SO 1029950 / product 20007574 / plant 6730

As of 2026-10-20, the overall Material Readiness verdict remains **UNVERIFIED**. Do not promote it to READY or SHORTAGE based on the evidence below.

Verified exact-key EBAN diagnostic through the unified MES MCP:
- PR 4028558838 item 00010, material 1847650, plant 6730, delivery date 2026-10-31.
- PR 4028645107 item 00010, material 1825591, plant 6730, delivery date 2026-11-07.
- Both exact rows passed normalized SAP MATNR, plant, date-floor and active-item predicates; two matched, zero filtered, zero missing. LOEKZ was NULL and correctly treated as active.
- Evidence file on FVN-ML-001: `/home/jason_nguyen/mes-mcp-validation/query-b-eban-exact-key-fixed-20261020.json`.

This confirms the PR rows are in the requested EBAN scope only. It does **not** prove production-order allocation, open PO quantity, receipt by need date, current eligible stock, quality release, or UOM coverage. The known component need date is 2026-10-24; these two PR delivery dates are later than that date, but a shortage verdict still requires complete component demand and all other eligible supply sources to be reconciled. Existing evidence also includes zero rows in specific stock scopes and historical GR/QM activity; those scopes are not proof of global absence or current availability.

## 7. Governance and query completeness

- Production queries are read-only and must use the unified MES MCP tools. Do not use direct Oracle clients, SQL*Plus, SAP clients, generic SQL wrappers, or database shells.
- Follow the per-query approval rule: before every live SQL execution, disclose the exact query/template, source objects, bind values, scope, ordering, page/row limits, timeout, and purpose; wait for explicit approval. Approval does not transfer to changed SQL/binds.
- Use verified schema and deterministic pagination. A row limit must not be placed before joins in a way that removes matches. Exhaust the defined scope using stable pagination/checkpoints; if the process fails, the result is UNKNOWN, not empty.
- Preserve existing work and secrets. No production writes, view refreshes, configuration changes, service restarts, deployments, commits, or pushes are authorized by this knowledge document.
- RAG documents are explanatory knowledge. Current order, procurement, inventory, material-document and quality facts must be fetched live through the approved MCP tools and attributed to their exact source scope.
