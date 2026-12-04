---
is_current: true
category: operational_rule
---

<!-- rag-status: current -->

## Material export logic — required grain and traceability chain (administrator correction, 2026-10-04)

- Material export is an event-level traceability export, not only a distinct component+lot summary and not a sum of repeated transfer rows.
- Start from the target production order and its validated genealogy/order links. Keep FA, MI/PCBA, and SMT orders separate; order relationships may be N:N. Do not attach material to an order by part number alone.
- Separate planned BOM from actual material movements/issues. BOM is expected demand; issue/transfer records are actual transactions. Never merge their quantities into one figure.
- Follow the material flow in sequence: SAP production order/material issue → MES material receiving/Kanban → prepping (when present) → distribution/transfer → line fulfillment using the actual Module Line Control layout (line, station, position). Preserve every available transaction and link; do not skip intermediate stages when data exists.
- Required event-level fields, where present: source order and linked order; component part number and description; batch/lot; HU/container; quantity and unit; movement/transfer type and status; document/transaction ID; event timestamp (issue/transfer/receive separately); from/to location; line/station/position; source object; reversal/cancellation indicator and reference. Keep nulls explicit; do not fabricate missing values.
- Preserve one row per source transaction/event at its native grain. Repeated component+lot rows are separate events unless a verified transaction key proves duplicates. Do not sum QUANTITY/DELIVERY across repeated rows as consumption without validated semantics. Provide separate views: (1) full transaction ledger, (2) distinct component+batch/lot inventory of observed links, and (3) optional aggregated totals only when quantity semantics and deduplication keys are validated.
- Keep material genealogy distinct from line-side movement. A transfer to a line/station is not proof of consumption by a particular unit/serial. Claim serial-level consumption only when a validated material-to-serial/IDX genealogy edge exists.
- For SAP movements, use the verified SAP source (e.g. MATDOC/MSEG only after confirming availability and fields through DB link S4); include movement type, material document/year/item, batch, quantity/unit, posting/document timestamp, order, and reversal/cancellation linkage. Do not treat a query-time field such as SYSDATE as movement time.
- For SO 1023944 analysis, material transfer rows were observed for linked MI SO 1026475 / contract 7 in TRACE.MATERIAL_TRANSFER: 235 events, 38 component parts, 79 component+lot pairs. This is a transfer-event snapshot, not verified total consumption or serial-level allocation. BB/SMD exact-order filters returned no rows in those sources; that is only a scoped not-found result.
- Export workbook should include a transaction-detail sheet preserving every event, a component-lot summary sheet with distinct keys and event counts (not inferred consumed totals), and a data dictionary/filters sheet. Include source table, filter, extraction time, and evidence status. Do not label the export complete until SAP issue → MES receiving/Kanban/prep → line fulfillment links have been checked.
