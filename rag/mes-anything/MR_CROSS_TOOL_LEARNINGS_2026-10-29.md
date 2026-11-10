# Material Readiness cross-tool learning — 2026-10-29

## Scope and provenance

This is a dated, bounded checkpoint for SO `1029568`, SAP client `500`, plant `6730`, using approved Local Cline → unified MES MCP read-only evidence. It does not replace live evidence checks for later decisions. The associated miner snapshot is `20261028T210140Z` (run began 2026-10-29 04:01:40 ICT). The run reported `COMPLETE_WITH_GAPS`; the evidence gaps below remain operationally important.

## Material sourcing and planning interpretation

- `20007335`: `MARC.BESKZ=E` (in-house production); `MARC.SOBSL=50` (plant-specific special procurement); `DISMM=X0`, whose verified English `T438T` text is “W/O MRP, with BOM Explosion”; `DISPO=999`; `MMSTA=40`; `PLIFZ=0`; `LGPRO=673C`; `XCHPF=X`.
- `1851960`: `MARC.BESKZ=E` (in-house production); `MARC.SOBSL=50`; `DISMM=ND`, whose verified English `T438T` text is “No planning”; `DISPO=500`; `MMSTA=40`; `PLIFZ=0`.
- Verified plant-specific `T460A/T460T` reference for `SOBSL=50`: `DUMPS=X`, text “Phantom assembly”. Therefore do not automatically route either component to external PR/PO analysis just because no AFPO or PLAF candidate was returned.
- For both materials, AFKO production-order header and PLAF planned-order searches returned zero rows within the bounded 360-day date-overlap scope (2026-05-02 through 2027-04-27). PR and PO-item candidate scopes were empty. These are scoped-empty results, not global absence.
- The two planning descriptions plausibly explain the lack of planned-order proposals, but do not prove causality. Confirm intended plant planning setup with the production-planning owner; do not change SAP configuration as part of discovery.

## BOM and order-demand anomaly

- The indexed BOM for `20007335`, BOM `00008629`, alternative `01`, has active child material items `1837943` and `20007312`, each `1 ST`. Treat these as BOM evidence requiring effective selection and order-specific explosion validation before aggregating demand.
- The indexed BOM for `1851960`, BOM `00007849`, alternative `01`, contains only a text item and no active material-component row. Its parent BOM item is `POSTP=N` (non-stock), yet the production order retains a residual RESB demand row for `1851960` of `2,500 ST`. This is a BOM/order-component lineage and classification anomaly to investigate; do not silently drop the RESB row or double-count an assumed phantom explosion.
- MES staging evidence for order `1029568` reports missing-warning/transfer flags for `1851960` in both final-assembly and MI fulfillment projections. This is a useful MES-side signal but does not reconcile SAP component semantics, quantity, or eligible supply by itself.

## Stock, receipts, quality and MATDOC scope

- MARD returned nine rows for `20007335`; queried `LABST`, `INSME`, and `SPEME` totals were zero. MARD returned no rows for `1851960`. MCHB returned no rows for either material in the exact scope. These results do not prove absence of EWM/WM, special, allocated, or other eligible stock.
- QM-lot candidate scope returned no rows for these materials; no receipt-specific usage-decision or quality-release chain is established.
- MATDOC was checked in bounded date slices across the 365-day lookback for both materials at plant `6730`: 2025-10-29–2025-12-31, 2026-01-01–2026-03-31, 2026-04-01–2026-06-30, 2026-07-01–2026-09-30, and 2026-10-01–2026-10-29. Each checked slice returned a verified empty result without truncation or query errors. This is absence only within those exact material/plant/date scopes, not proof of zero current stock or a formal shortage.

## Mining/discovery architecture and validation

- Mining and discovery are separate responsibilities: the hourly oneshot mining service ingests bounded, approved MES MCP source slices into Elasticsearch; discovery reads Elasticsearch only. A discovery run must not silently re-query SAP because an index or result is missing.
- MATDOC ingestion now uses contiguous inclusive 90-day windows, a deterministic keyset `(BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE)`, durable per-window page checkpoints, and a five-page-per-window cap. Any cap, missing cursor, query error, indexing error, or status-indexing error must remain incomplete. Complementary `MDOC/MDOC_CP` records must not overwrite each other; do not net movements during ingestion.
- Source index creation is required even for a verified empty scope. `mining_scope_status` should make empty scopes addressable by source object, material, plant and date range. QAVE usage decisions and QAMB inspection-lot/material-document links are separate bounded streams when an inspection lot is known.
- Latest code regression result after these additions: full suite `472 passed, 1 skipped`; `py_compile` and `git diff --check` passed. These checks validate local code, not end-to-end ES persistence.
- Post-deployment ES verification remains **UNVERIFIED**: a query filtered to snapshot `20261028T210140Z` returned zero `SCOPE_STATUS` hits even though the miner's local result recorded scope-status indexing as OK. The follow-up Local Cline result-retrieval call failed, so the filter/mapping mismatch has not been diagnosed. Do not claim that scope-status documents are searchable until a bounded ES-only check confirms the actual stored fields and snapshot identity. Do not broaden filters silently or use direct Elasticsearch HTTP/client calls.
- The hourly timer is the scheduler; the oneshot service being inactive after successful completion is normal. Do not describe it as a continuously running long-lived process. At the captured run, the timer was active and a new run had completed with service exit status 0.

## Current decision and next steps

Overall Material Readiness remains `UNVERIFIED`. Neither `READY_FOR_RELEASE` nor a formal `SHORTAGE` is justified. Highest-priority work:
1. Diagnose the scope-status indexing/retrieval mismatch using only the authorized ES mining tools and exact returned metadata.
2. Resolve effective phantom BOM selection and parent-order BOM versus RESB for `1851960` before deciding whether the residual demand is valid, duplicated, or non-stock.
3. Confirm intended planning treatment for `DISMM=ND/X0` with the planning owner; no SAP config changes.
4. Reconcile current eligible stock, GR/reversals, receipt-specific QM release, order allocation, and line-side preparation/fulfillment/MI.
