---
is_current: true
category: admin_rule
---

# Production Order Population and MES Part Mapping — 2026-11-17

**Authority:** User-confirmed project clarification, aligned with Admin Rule SO/AUFNR and MV_PP_ORDER dates.  
**Status:** LIVE_ROWS_VERIFIED_FOR_SCOPE for the schema and sample joins below; production population policy is user-confirmed.

## 1. Source-of-truth boundary

- `TRACE.MV_PP_ORDER` is the source for the production-order population and production-order master attributes.
- `TRACE.V_PRODUCTION_PLAN` contains only production orders currently in Released status. It is a released-order planning/routing subset, not the complete production-order population.
- Therefore, never use `V_PRODUCTION_PLAN` to enumerate all production orders, to decide that an order does not exist, or as the sole input for part-to-order discovery.
- `V_PRODUCTION_PLAN` may be used as supplementary evidence for released-order planning/routing only, with its Released-only scope stated.

## 2. Verified MV_PP_ORDER schema

Live `oracle_mes_schema(owner="TRACE", table_name="MV_PP_ORDER")` returned these 14 columns:

| Column | Observed type / length | Project meaning |
|---|---|---|
| AUFNR | NVARCHAR2(12), NOT NULL | SAP production-order identity |
| OBJNR | NVARCHAR2(22), NOT NULL | SAP object number |
| AUART | NVARCHAR2(4), NOT NULL | Order type |
| ERDAT | NVARCHAR2(8), NOT NULL | Creation date representation |
| DISPO | NVARCHAR2(3), NOT NULL | MRP controller |
| FEVOR | NVARCHAR2(3), nullable | Production supervisor |
| GAMNG | NUMBER(13,3), NOT NULL | Planned order quantity |
| GMEIN | NVARCHAR2(3), nullable | Order unit |
| ZZ_BA_ST | NVARCHAR2(8), nullable | Confirmed basic start date (per project admin rule) |
| GSTRP | NVARCHAR2(8), NOT NULL | Basic Start Date |
| GLTRP | NVARCHAR2(8), NOT NULL | Basic Finish Date |
| GSTRS | NVARCHAR2(8), NOT NULL | Scheduled Start Date |
| GLTRS | NVARCHAR2(8), NOT NULL | Scheduled Finish Date |
| AUFPL | NVARCHAR2(10), NOT NULL | Routing/operation sequence key |

The four date meanings are governed by `ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md`. Do not substitute another projection for these milestones.

**Important schema limitation:** this MV contains no `MATNR`, `PLNBEZ`, `PART_NO`, or explicit release-status column. Do not invent those fields or infer Released status from the existence of an MV_PP_ORDER row.

## 3. Part-to-order mapping

For MES part searches, the observed mapping path is:

```text
TRACE.SHOP_ORDER_HISTORY.PART_NO
            |
            | exact MES part key
            v
TRACE.SHOP_ORDER_HISTORY.ORDER_NO
            |
            | normalize / zero-pad to 12 characters
            v
TRACE.MV_PP_ORDER.AUFNR
            |
            v
Production-order candidate + master dates / type / quantity
```

The join used in the live sample is:

```sql
m.AUFNR = LPAD(
    NVL(NULLIF(LTRIM(h.ORDER_NO, '0'), ''), '0'),
    12,
    '0'
)
```

Keep `SHOP_ORDER_HISTORY.PART_NO` exact. For example, `01960823` must not be changed to another string or padded to SAP MATNR length when querying this MES mapping. This path is a MES part-to-order relationship, not a claim that `PART_NO` is SAP `MATNR`.

## 4. Live sample verification

All reads below were executed via the authenticated unified MES MCP `oracle_mes_read_only_query` path. No production writes were made.

### 4.1 Four previously investigated orders

A single bounded exact-key query returned all four orders from `TRACE.MV_PP_ORDER`:

| MES ORDER_NO | AUFNR | AUART | GAMNG | GMEIN | GSTRP | GLTRP | GSTRS | GLTRS |
|---|---|---|---:|---|---|---|---|---|
| 1030247 | 000001030247 | ZP01 | 494 | ST | 20261126 | 20261130 | 20261128 | 20261130 |
| 1030742 | 000001030742 | ZP01 | 4,655 | ST | 20261107 | 20261114 | 20261110 | 20261114 |
| 1030819 | 000001030819 | ZP01 | 5,020 | ST | 20261110 | 20261115 | 20261112 | 20261115 |
| 1031051 | 000001031051 | ZP01 | 7,384 | ST | 20261105 | 20261111 | 20261105 | 20261111 |

The same four SOs each had an exact MES part mapping in `TRACE.SHOP_ORDER_HISTORY`. This verifies the join for these four cases only.

### 4.2 Part 20003377

The bounded query joining `MV_PP_ORDER` to `SHOP_ORDER_HISTORY` on normalized order identity and exact `PART_NO='20003377'` returned six candidates:

| SO | AUFNR | AUART | Created | Planned qty |
|---|---|---|---|---:|
| 1030247 | 000001030247 | ZP01 | 20260722 | 494 |
| 1029883 | 000001029883 | ZP01 | 20260622 | 800 |
| 1029568 | 000001029568 | ZP01 | 20260605 | 2,500 |
| 1029567 | 000001029567 | ZP01 | 20260605 | 2,400 |
| 1028893 | 000001028893 | ZP01 | 20260421 | 4,000 |
| 1027450 | 000001027450 | ZP08 | 20260114 | 50 |

This result is a bounded exact-part candidate set returned by the query, not a complete historical part population until pagination and scope completeness are reconciled. It also shows why order type must be returned rather than silently filtering the population to ZP01.

### 4.3 Other exact MES part samples

- Part `20000446`: 5 production-order candidates returned.
- Part `01960823`: 6 production-order candidates returned.

The results preserve leading zeros in MES Part No values.

## 5. SAP remote metadata limitation

An attempt to inspect `SAPSR3.AFPO` metadata via the existing S4 database link returned `ORA-28500` / SAP HANA ODBC authentication failure. No credential changes or bypass attempts were made. The production-order part mapping implemented here therefore relies on the live-verified MES `SHOP_ORDER_HISTORY` relationship, not an unverified AFPO join.

## 6. Implementation rule

1. Discover production-order candidates from `TRACE.MV_PP_ORDER`.
2. For MES part-based discovery, use exact `TRACE.SHOP_ORDER_HISTORY.PART_NO` and join `ORDER_NO` to `MV_PP_ORDER.AUFNR` after safe zero-padding normalization.
3. For exact SO reports, require both the MV_PP_ORDER production-order row and the matching MES part mapping when a part is supplied.
4. Use `MV_PP_ORDER` fields for production-order type, quantity, controller/supervisor and the four confirmed date milestones.
5. Do not use `V_PRODUCTION_PLAN` as the production-order population. Its Released-only scope must be stated whenever it is queried.
6. Do not infer release/TECO/CLSD state from MV_PP_ORDER alone. Status requires a separately verified status source.
7. Keep planning, routing, genealogy, actual station execution and finished/packing evidence as separate dimensions.
8. A missing row in any one source means `NOT_FOUND_IN_THIS_SCOPE`, not global absence.

## 7. Supersession

This policy supersedes older code comments, tool descriptions, report text and learning notes that describe `TRACE.V_PRODUCTION_PLAN` as the primary production-order identity or candidate population. Retain historical reports for audit, but label their order selection as Released-only and do not generalize it to all production orders.
