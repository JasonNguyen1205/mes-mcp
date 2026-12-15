---
is_current: false
category: historical_ddic_metadata_snapshot
event_date: "2026-11-30"
---

# ZTB_PPDS_HISTORY — SAP DDIC Metadata (2026-11-30)

**Object:** `SAPSR3.ZTB_PPDS_HISTORY@S4`  
**Source:** user-provided `ZTB_PPDS_HISTORY.xlsx`, sheet `Data`  
**Source SHA-256:** `10ec54be489e75f8ebf162b3a3f72bfb5c13180aa4ce408025d22d5ef513d698`  
**Workbook rows:** 123 field definitions  
**Evidence status:** `L0_WORKBOOK_SOURCE`; separate approved metadata inspection provides the L2 observations below.  
**Machine-readable field catalogue:** [ZTB_PPDS_HISTORY_DDIC_2026-11-30.tsv](../../inputs/ZTB_PPDS_HISTORY_DDIC_2026-11-30.tsv)

## Object-level metadata from workbook

| Property | Workbook value |
|---|---|
| Table name | `ZTB_PPDS_HISTORY` |
| Activation state | `A` |
| Table category | `TRANSP` |
| Field definitions in supplied workbook | 123 |
| Workbook last-changed date | 2026-03-12 |
| Workbook language | EN |

## Order identity fields

| Field | Data element | Domain | ABAP type | Internal length (bytes) | Characters | Data type | Short description |
|---|---|---|---|---:|---:|---|---|
| `ORDNO` | `/SAPAPO/OM_ORDNO` | `/SAPAPO/OM_ORDNO` | C | 24 | 12 | CHAR | Order Number |
| `ORDID` | `/SAPAPO/OM_ORDERUID` | `/SAPAPO/OM_ORDID` | C | 44 | 22 | CHAR | Internal Number (UID) for an Order in APO |
| `ORDTYPE` | `/SAPAPO/OM_ORDER_TYPE` | `/SAPAPO/OM_ORDER_TYPE` | X | 1 | 1 | RAW | Type of Order Object in liveCache |

**Important naming discrepancy:** the supplied workbook lists both `ORDERID` (position 43) and `ORDID` (position 66); both reference data element `/SAPAPO/OM_ORDERUID` and domain `/SAPAPO/OM_ORDID`. The separate live metadata scan reported no exact `ORDERID` column. Preserve this workbook/live-DDIC discrepancy; do not select or filter on `ORDERID` until live existence is verified. Use `ORDNO` for the human/business order number and keep the UID fields distinct unless a validated relationship proves otherwise.

## Workbook key markers

The workbook marks the following fields with `Key field = X`:

- `MANDT` — CLNT, 3 characters
- `CREATE_DATE` — DATS, 8 characters
- `CREATE_TIME` — TIMS, 6 characters
- `ITEM` — INT4, 10 characters

No fields are marked `Required Field = X` in this workbook. These are source workbook declarations only; do not assume they are the complete deployed unique key or infer row grain without live DDIC and data validation.

## Live metadata observation (approved MES MCP metadata tool)

Task: `task-28dee9853b98` (completed 2026-11-30). The approved `sap_object_columns` metadata workflow reported a complete scan of 135 live metadata columns:

- `ORDNO`: CHAR, length 12, non-key in the returned column metadata.
- `ORDID`: CHAR, length 22, non-key in the returned column metadata.
- `ORDTYPE`: RAW, length 1.
- No exact `ORDERID` column was found.
- Domain/conversion metadata for `ORDNO` was not exposed by that tool response.
- A separate catalog metadata attempt timed out with DPY-4011; that timeout is inconclusive.

The workbook contains 123 field definitions while the live metadata scan reported 135 columns. Preserve this as a source-layer discrepancy; do not merge or overwrite one inventory with the other. The common order-field definitions agree on the names and character lengths above.

<!-- rag-status: current -->

## Query and modeling guardrails

1. Use `ORDNO` (not `ORDERID`) for the order-number column.
2. Keep `ORDID` distinct from `ORDNO`; the workbook describes it as an APO order UID.
3. Preserve client scope `MANDT` where required.
4. Treat the four workbook key markers as metadata evidence, not proof of deployed uniqueness or row grain.
5. Do not infer a join between `ORDNO`, `ORDID`, and other order objects from names alone.
6. For live production access, use only the approved unified MES MCP read-only workflow and current allowlist. No direct Oracle/SAP clients or writes.
7. Keep workbook source declarations (L0) separate from live DDIC observations (L2), indexed snapshots and approved business semantics.

## Provenance and promotion

- Workbook field catalogue is retained verbatim in tab-separated form at the linked TSV; columns preserve field name, position, key/required markers, data element/domain, check/reference metadata, ABAP type, internal length, character count, data type, labels and descriptions.
- Workbook assertions are L0. Live metadata observations are task-scoped L2 evidence. No relationship or business semantic is promoted to L3/L4 by this capture.
- Revalidate current deployed metadata before using this document as the sole basis for production queries.
