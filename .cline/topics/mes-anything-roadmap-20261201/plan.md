# Execution Plan — MES MCP Core

1. P0: inventory this repository's worktree and runtime baseline; preserve all dirty files.
2. P1: close MES/MOM evidence gaps through approved read-only MES MCP and indexed SAP evidence only; keep the 97/353 UID disposition unresolved unless exact evidence proves otherwise.
3. P2: audit and minimally improve report orchestration, exact entity routing, evidence completeness, pagination and regression coverage; do not change runtime activation.
4. P3: reconcile indexed SAP evidence for BOM, RESB, stock, procurement, GR/reversal, QM, UOM and need dates. The ZP01 case remains UNVERIFIED until every gate is proven.
5. P5: independent integration review after P0-P3 reports are available. Do not declare v1.0 COMPLETE while any exit gate is open.

Deliverables: English evidence reports and tests under outputs/mes-anything-roadmap/2026-12-01/{P0,P1,P2,P3,P5}.

## Plan correction — 2026-12-01
- The earlier phrase “indexed SAP evidence only” is superseded for the current Material Readiness evidence tasks: live SAP S/4 read-only queries are permitted on demand through the authenticated Local Cline MCP → Unified MES MCP query tool, subject to the approved object allowlist, exact columns, `MANDT=500` where the object has MANDT, bounded SELECT/WITH, explicit filters/pagination and UNVERIFIED-on-error semantics.
- P0 snapshot/restore and P4 chatbot service blockers were explicitly authorized and processed. See `current.md` and `blockers.md` for the latest coordinator state and remaining gates.
- Do not retry repeated SAP DB-link timeouts. P3 stock/UOM and GR/QM remain blocked until the query path is healthy; keep all ten orders UNVERIFIED. P5 remains gated.


## P3 evidence workflow correction — SAP MATNR key semantics (2026-12-01)
- `COMP_PART_NO` is a display key produced by `LTRIM(MATNR,'0')`; it is not a safe raw SAP MATNR predicate.
- Numeric SAP MATNR keys are padded to 18 characters by `_sap_material_key()` / `_sap_matnr_lookup()`. Preserve both `component_material` (display) and `sap_matnr` (SAP key) in every report and join on the latter.
- Prefer existing high-level evidence tools over raw `oracle_mes_read_only_query`: `sap_material_stock`, `sap_material_uom_evidence`, `sap_material_batch_stock_evidence`, `sap_mr_stock_evidence_bundle`, `sap_material_document_evidence`, `sap_quality_release_evidence`, `sap_pr_scope_diagnostic_evidence`, `sap_component_supply_pipeline_evidence`, `sap_material_readiness_evidence`.
- Do not use direct SQL with unpadded `COMP_PART_NO` values when a specialized tool exists. Zero-row results from unpadded keys are invalid and must not be interpreted as no stock, no UOM, no GR or no procurement.
- Use direct `oracle_mes_read_only_query` only for a documented gap in the high-level tool contract, with exact SAP MATNR keys, verified columns and bounded predicates. Preserve UNVERIFIED-on-error semantics.
