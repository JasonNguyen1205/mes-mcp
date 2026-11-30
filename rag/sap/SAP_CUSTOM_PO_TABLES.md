# SAP Custom PO Sources — ZFWVN_PO_SCHED and ZFWVN_PO_CONF

Updated: 2026-10-04
Status: SOURCE_DDL_VERIFIED; LIVE_REMOTE_DICTIONARY_PENDING

## Authoritative source path
The local Oracle view TRACE.V_PURCHASE_ORDERS reads from:
- SAPSR3.ZFWVN_PO_SCHED@S4 (schedule-line branch)
- SAPSR3.ZFWVN_PO_CONF@S4 (supplier-confirmation branch)
The branches are combined with UNION ALL. TRACE.MV_PURCHASE_ORDERS materializes the same projection with on-demand refresh. These are the primary custom sources for the current PO schedule/confirmation projection; do not replace them with guessed standard SAP tables.

## What the projection establishes
The view maps source values into:
SupplierNo (LIFNR), SupplierName (NAME1), POType (BSART), PurchaseNo (EBELN), Item (EBELP), Confirm_Category, SEQUENCE (ETENS or 0), Created (CREATIONDATE), MaterialNo (MATNR), Description (TXZ01), Quantity (PO_MENGE), Unit (MEINS), NetPrice (NETPR), Plant (WERKS), Currency (WAERS), WantedDate (EINDT), ConfirmQuantity (MENGE-DABMG), PriceUnit (PEINH), GRPTime (WEBAZ), LeadTime (PLIFZ), MPN (IDNLF).

## Filters captured in source DDL
- MANDT='500', WERKS=6730, BSTAE='P003'
- excludes deleted (LOEKZ) and delivery-completed (ELIKZ) items
- retains positive open quantities (MENGE-DABMG > 0); schedule branch also requires MENGE-WEMNG > 0
- confirmation branch excludes EBTYP='LA'

## Evidence boundaries
- VERIFIED: lineage, projection aliases, UNION ALL structure and filters are visible in checked-in TRACE.V_PURCHASE_ORDERS.sql and TRACE.MV_PURCHASE_ORDERS.sql.
- NOT YET VERIFIED: live SAP dictionary columns/types/comments for either remote custom table. A previous metadata attempt did not return before its execution window ended; this is not evidence that the tables/columns do not exist.
- Aliases and source column references in the local view show what the projection expects, not independent live confirmation of source definitions or business semantics.
- EINDT is the projection's wanted/requested date. Do not label it ETD/ETA.
- CONFIRMQUANTITY is projected as MENGE-DABMG; do not reinterpret as received quantity without validating custom source semantics.
- Do not infer PO-to-production-order allocation from material number alone.

## Unified MES MCP SAP tool implementation
- ZFWVN_PO_SCHED and ZFWVN_PO_CONF are in the explicit metadata allowlist.
- sap_object_columns(object_name, timeout_ms=1800000) supports a longer bounded metadata timeout.
- sap_custom_po_source_metadata(timeout_ms=1800000) reads ALL_TAB_COLUMNS@S4 joined to ALL_COL_COMMENTS@S4 for both sources; accepted timeout range is 1,000–1,800,000 ms.
- Remote dictionary no_rows_returned or lookup_error is inconclusive; preserve error type and evidence boundary.
- No arbitrary SQL or SAP write tool is introduced.

## Source files
- DDL/TRACE/V_PURCHASE_ORDERS.sql
- DDL/TRACE/MV_PURCHASE_ORDERS.sql
