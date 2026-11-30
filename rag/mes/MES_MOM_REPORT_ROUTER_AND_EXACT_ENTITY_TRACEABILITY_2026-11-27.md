# MES/MOM Report Router and Exact-Entity Traceability Contract
Date: 2026-11-27
Status: Canonical implementation contract
Scope: Read-only MES/MOM reporting and exact-entity traceability

## 1. Governed execution path

The MES Anything chatbot and agent workflows must call live MES/MOM functionality through the authenticated Local Cline MCP endpoint. The supported route is:

Chatbot / agent
→ authenticated Local Cline MCP
→ fixed read-only bridge tool
→ registered MES MCP tool / report orchestrator
→ MES evidence sources

The chatbot must not call the MES MCP HTTP endpoint directly, use an alternate transport, or forward arbitrary MCP tool names. The bridge is a fixed allowlist and validates the request before forwarding it.

The two supported retrieval tools are:

- `mes_intelligence_report`: governed MES/MOM report families and exact-entity lookups.
- `mes_rag_search`: curated MES process and technical knowledge retrieval.

RAG search is contextual knowledge, not a substitute for live MES evidence. Report figures and traceability claims must originate from the report's source evidence and provenance.

## 2. Structured report families

Use `report_kind` for one of the six governed report families:

| Report kind | Required scope |
|---|---|
| `traceability` | Exact `order_no` and `part_no` |
| `production_order` | Exact `order_no` and `part_no` |
| `production_health` | Explicit `date_from`; the report uses the MES 06:00→06:00 shift-day contract |
| `efficiency_oee` | Exact `line_id` or Line Control `order_id` |
| `technical_process` | Exact `order_no` and `part_no` |
| `continuous_improvement` | Exact `part_no`; add an exact station when the request is station-specific |

Do not silently infer a missing order, part, line, station, or date. Preserve identifier strings exactly, including leading zeroes.

## 3. Exact-entity lookups

Use `entity_type` for exact lookups that do not fit an SO-level report family:

- `customer_barcode`: exact Customer Barcode.
- `internal_barcode`: exact MES Internal UID.
- `box`: exact Box barcode.
- `pallet`: exact Pallet barcode.
- `part_material`: exact Part Number.
- `so_order`, `station_process`, `line`, and `shift`: only with the exact filters required by the report contract.

`report_kind` and `entity_type` are mutually exclusive. Do not replace a Box or Pallet request with an SO report that lacks the requested container identifier.

## 4. Box and Pallet pagination and completeness

The Box/Pallet report handlers collect all pages sequentially. They use a page size no greater than 250 and a maximum of 20 pages.

A subsequent page is permitted only when the source declares `cursor_key_unique=true` and returns a non-empty `next_after_barcode` that strictly advances. The report must stop and mark the scope partial when the cursor is missing, unsafe, repeated, or non-advancing; when a page fails; or when the page budget is exhausted.

A container scope is complete only when all of the following reconcile:

1. The source reports the final page as exhausted.
2. The returned row count equals the full-scope reported total.
3. Distinct Customer Barcode count equals the source's full-scope distinct count.
4. Distinct Internal Barcode count equals the source's full-scope distinct count.
5. No duplicate Customer Barcode or Internal Barcode is present.
6. No count-query or page error remains.

The report must preserve the complete Customer Barcode, Internal UID, Box ID, and Pallet ID values from every returned row. Never truncate, shorten, sample, or silently omit identifiers in a user-requested full container report.

If any condition fails, report `PARTIAL` / `scope_complete=false` and state the exact missing or unreconciled evidence. Do not present page one as the complete container.

## 5. Report status semantics

- `COMPLETE` means the requested evidence scope is complete and reconciled.
- `PARTIAL` / `AT_RISK` means one or more source scopes, identity links, route mappings, or reconciliations remain incomplete.
- `UNVERIFIED` means the available evidence does not establish the claim.

Evidence completeness is not operational health, material readiness, production release authorization, or proof that a process was performed. Missing records are not proof that an operation was skipped.

A report must expose its source results, scope-completeness flags, row counts, query errors, and provenance. It must not convert an empty source into a zero KPI unless the source contract explicitly establishes that interpretation.

## 6. Live SAP/S4 evidence

Indexed SAP Elasticsearch data is the default SAP context. Live S/4 evidence is opt-in for each report request and is permitted only for exact-order `production_order` or `technical_process` reports with exact order and part identifiers.

Set `live_s4_enabled=true` only when the request specifically requires live S/4 evidence. All live S/4 access remains read-only and bounded. Permission failures, timeouts, or unavailable sources must be surfaced as blocked/unverified evidence; do not bypass the authenticated route or broaden the query.

## 7. Chatbot integration requirements

- The chatbot proxy must use the authenticated Local Cline MCP client for `mes_intelligence_report` and `runner_status`.
- Curated MES knowledge retrieval must use the fixed Local Cline `mes_rag_search` bridge.
- Health checks must verify Local Cline runner readiness and the required fixed bridge tools. A SAP DB-link state is `UNKNOWN` unless a separately approved authenticated health probe actually checks it.
- The chatbot must parse the full production-order family used by the plant, including SO numbers beginning with `103`.
- Exact Box/Pallet answers must include every requested barcode row when the report scope is complete.
- If the report is partial, the chatbot must preserve the report status and explain the specific evidence gap. It must not turn a partial result into a definitive business conclusion.

## 8. Implementation references

- `src/mes_mcp/reports/contracts.py`
- `src/mes_mcp/reports/orchestrator.py`
- `src/mes_mcp/reports/runtime.py`
- `src/mes_mcp/tools/intelligence.py`
- `src/local_cline_mcp/mes_bridge.py`
- `src/local_cline_mcp/server.py`
- `mes-anything/chatbot-app/server.py`
- `mes-anything/shared_knowledge/service.py`

This document describes the stable tool and evidence contract. Live production records, order-level dispositions, and daily KPI values belong in dated evidence artifacts, not in this canonical contract.
