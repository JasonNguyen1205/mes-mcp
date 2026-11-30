# SAP SQL Corrections and Evidence-Gated Patterns

**Status:** Curated correction reference; standard SAP semantics are not equivalent to live schema verification. Last reconciled with project evidence on 2026-10-17.

## Architecture and execution boundary

- Project SAP access is Oracle SQL through the Oracle database link `S4`, with SAP objects addressed as `SAPSR3.<OBJECT>@S4` where the remote schema is exposed. This is not HANA SDA; `CREATE REMOTE SOURCE` is not part of this path.
- Live data queries must use unified MES MCP `oracle_mes_read_only_query` with bounded read-only `SELECT`/`WITH`, verified object/column names, bind variables, and explicit row/time bounds. Do not use SQL*Plus, a direct Oracle client, or a separate unapproved connection to bypass this route.
- `sap_object_inventory` / `sap_object_columns` are metadata helpers routed through the unified query function. Each metadata query is capped at 60 seconds; an empty result or timeout means `GAP`/`UNVERIFIED`, not object absence. The SQL Builder labels its schema evidence as caller-supplied and does not claim to independently verify columns.
- Historical live checks have been intermittent: `DUAL@S4` and a bounded `EKKO@S4` query succeeded in the 2026-10-13 diagnostic; metadata queries have also timed out. Always record the current probe's timestamp and exact error/result.

## Important corrections to common sample SQL

1. **`VBEP.EDATU` is a sales schedule-line date, not production-order Basic Start Date.** It may be useful for a requested delivery/schedule date, but must not be labeled Basic Start Date.
2. **Production-order date fields must be distinguished:** in the local verified `TRACE.MV_PP_ORDER` projection, `GSTRP` and `GLTRP` are Basic Start/Finish Date, while `GSTRS` and `GLTRS` are Scheduled Start/Finish Date. These local column names are verified in project evidence; this does not verify an identical remote `AFKO` projection.
3. **Separate allowlist permission from live schema verification.** Per the user's explicit authorization on 2026-10-21, documented SAP business-table candidates including `VBAK`/`VBAP`/`VBEP`/`VBFA`/`PRCD_ELEMENTS`/`PLAF`/`ACDOCA`, compatibility candidates `MKPF`/`MSEG`, QM objects and documented legacy MRP candidates are included in the bounded read-only business-query allowlist. This permits scoped SELECTs only; it does not verify remote existence, columns, business semantics, or readiness. Continue verifying metadata and exact columns before relying on results. previous-ERP-named objects remain prohibited by Admin Rule 99-legacy-name-exclusion.
4. **Do not project columns from the wrong table.** `AFKO` is an order-header/scheduling table; fields such as `AUART` and finished material should be obtained only from the source whose metadata verifies them (commonly AUFK/AFPO in standard SAP). Verify each column first. Do not assume `AFKO` contains `AUART` or `MATNR`.
5. **Bind values are not quoted string placeholders.** `KDAUF=':SO_NUM'` compares to the literal text `:SO_NUM`; it does not bind a value. Use `KDAUF = :so_num` and provide `{"so_num": "..."}` to the read-only query tool.
6. **EBAN is a purchase-requisition source, not an order-independent list of POs.** Start from verified PR keys such as `BANFN`/`BNFPO`; only use PO reference fields if metadata confirms them and the business status/relationship is appropriate. Do not treat an arbitrary material-only PO match as allocation to a production order.
7. **`MARD.LABST` is unrestricted-use stock at material/plant/storage-location grain.** It does not by itself include stock in quality inspection, blocked stock, special stock, or prove batch/plant eligibility for an order.
8. **MATDOC filters and columns must be metadata-verified.** `MATDOC` is large; never use unbounded `SELECT *`. Use a narrow material/plant/date or exact document key, verified fields, client filter where the exposed source has `MANDT`, deterministic order, and pagination. Do not infer GR or usable stock from `SHKZG` alone; interpret movement type, reversals, PO history, batch, QM and current stock together.
9. **Do not assume legacy MRP tables exist or carry a modern planned-order model.** `MDKP`, `MDTB`, `MDVM`, `MDVL`, `PBED`, and `PBIM` remain candidates only until live inventory and column metadata return evidence.
10. **No arbitrary pre-join LIMIT.** Scope filters and joins must be applied before deterministic pagination. Keep pages bounded and checkpointed; record when a query times out or returns an incomplete page.

## Verified local production-order query pattern

`TRACE.MV_PP_ORDER` has been documented with these columns: `AUFNR`, `OBJNR`, `AUART`, `ERDAT`, `DISPO`, `FEVOR`, `GAMNG`, `GMEIN`, `ZZ_BA_ST`, `GSTRP`, `GLTRP`, `GSTRS`, `GLTRS`, `AUFPL`. This is a local Oracle projection, not proof of remote table structure.

```sql
SELECT AUFNR, AUART, ERDAT, DISPO, FEVOR,
       GAMNG, GMEIN, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL
FROM TRACE.MV_PP_ORDER
WHERE GSTRP > TRUNC(SYSDATE)
ORDER BY GSTRP ASC, AUFNR ASC
FETCH FIRST 100 ROWS ONLY
```

This query finds **production orders with a future Basic Start Date** in the local projection. Under the project Admin Rule, MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identifier with formatting differences, not separate entities requiring an identity bridge. Normalize leading zeroes for comparison. The dates shown here are the confirmed milestones from `TRACE.MV_PP_ORDER`; do not replace them with dates from `TRACE.SAP_SHOP_ORDERS`.

## SAP metadata and query workflow based on the supplied reference

1. Attempt the small `DUAL@S4` link probe through unified MES MCP and record timestamp plus exact result/error. A timeout is `UNVERIFIED`, not proof that the link or source object is absent.
2. For metadata, prefer the approved dictionary-only metadata tool with bound object-name filters and verified pagination. Metadata discovery has its own allowlist and does not grant business-row access. For business rows, the object must first be present in SAP_OBJECTS or the explicitly approved namespaced-object set; a failed metadata query remains UNVERIFIED and does not authorize an unlisted object.
3. For business data, attempt only narrow, bounded `SELECT`/`WITH` queries against explicitly named `SAPSR3.<OBJECT>@S4` objects from the reference, with valid identifiers, binds, narrow predicates, deterministic ordering where relevant, and enforced row/time bounds.
4. Preserve the restricted legacy-source exclusion. Use only the unified MES MCP path; if that transport is unavailable, stop and report the blocker—never bypass it with direct Oracle or SQL*Plus.
5. Classify rows as verified only for that query scope; successful empty results as scoped `NOT_FOUND`; metadata failure, timeout, permission errors, or unverified columns as `UNVERIFIED`. None establishes global absence.
6. Promote new knowledge only after comparing independent live cases and retaining source, timestamp, keys, grain, units and limitations.

## Current evidence boundaries

- Verified local projection fields and previously live-observed PO/GR/stock/QM cases are documented in `SAP_S4.md` and `SAP_MATERIAL_READINESS.md`.
- Documented SAP business-table candidates and compatibility objects are now in `SAP_OBJECTS` per the user's 2026-10-21 authorization. Legacy MRP candidates remain schema-unverified; all such queries must be narrow, bounded and read-only. Metadata discovery is not live verification of existence/fields.
- `SAPSR3.AUFK`, `AFKO`, `AFPO`, `RESB`, `EBAN`, `EKKO`, `EKPO`, `EKET`, `EKES`, `EKBE`, `MATDOC`, `MARD` and related objects are in the current allowlist; per-object live metadata and query results still need current confirmation before using unverified columns.

## Metadata query convention (2026-10-17)
- For bounded Oracle dictionary discovery through the approved S4 database link, use SELECT * FROM ALL_TAB_COLUMNS@S4 with bound OWNER and TABLE_NAME filters and deterministic COLUMN_ID pagination. SELECT * requests the complete exposed metadata row; it does not bypass row caps or timeouts.
- Query ALL_COL_COMMENTS@S4 separately with SELECT * rather than joining two dictionary views with duplicate column names. If comments time out, preserve successfully returned technical columns and label comments unavailable.
- Metadata timeout is not proof of object absence. All live queries must use unified oracle_mes_read_only_query.
- TRACE.MV_ORDER_PP was not found in the live TRACE.ALL_OBJECTS check on 2026-10-17. TRACE.MV_PP_ORDER is the confirmed local source for production-order date milestones. Admin Rule: SO / `ORDER_NO` and `AUFNR` are the same order identifier; do not describe `MV_PP_ORDER` as needing to serve as an SO/AUFNR bridge.

## 2026-10-17 material-readiness implementation alignment
- The reference query pack is a discovery/traceability plan, not a complete readiness formula. It covers SD schedule lines, production-order linkage, RESB, PR/PO schedules, MATDOC and MARD. Keep all live columns and relationships evidence-backed.
- Historical implementation notes that resolve ORDER_NO through `TRACE.SAP_SHOP_ORDERS` as a required bridge are superseded by the 2026-10-18 Admin Rule. Normalize SO/`ORDER_NO` to SAP `AUFNR` formatting directly; missing bridge rows are not an identity blocker. Demand query completeness remains a separate gate.
- Historical custom TRACE.MV_MATERIAL_ISSUE, TRACE.V_MATERIAL_FULFILL_FG_STATUS, and TRACE.V_MATERIAL_FULFILL_MI_STATUS findings are retained for audit only and are excluded from current Material Readiness evidence by the 2026-10-17 Admin Rule. TRACE.MV_PURCHASE_ORDERS remains candidate procurement evidence only; a material match does not prove order allocation.
- Corrected field: use RESB.WERKS, not RESB.ENWRK (live ORA-00904 on ENWRK). Current bounded live sample returned RESB rows for AUFNR 000001027475.
- overall_material_readiness must remain UNVERIFIED until supply allocation, stock type, batch/expiry, GR/reversal, IQC, UOM and need-date coverage are proven. Empty result, timeout or a missing custom projection row is not evidence of zero demand/stock/procurement.
