# Production-output relationship review — 2026-10-02

Scope: review the DB-object relationships that the daily production report depends on, with live read-only
evidence for the 06:00 02-10 → 06:00 03-10 MES shift day. Evidence labels: VERIFIED (live check this run or a
prior full-table check), REJECTED (proven not a logical key), CAVEAT.

## Verified relationships used by the report

| Relationship | Evidence (this run) | Status |
|---|---|---|
| `FINISHED_GOOD_PS.LINE_ID` → `LINE.LINE_ID` | 12,501 rows / 5 distinct lines / 5 matched / **0 orphans** | VERIFIED |
| `SEMI_GOOD_SMD.LINE_ID` → `LINE.LINE_ID` | 4,756 rows / 4 distinct lines / 4 matched / **0 orphans** | VERIFIED |
| `FINISHED_GOOD_PS.ORDER_NO` → `V_PRODUCTION_PLAN.ORDER_NO` | 10 / 10 orders matched | VERIFIED |
| `SEMI_GOOD_SMD.ORDER_NO` → `PLANNING.ORDER_NO` | 3 orders / **0 matched** | VERIFIED (join defined but empty for this day) |
| `V_FG_LINE_OUPUT` = `FINISHED_GOOD_PS ⋈ LINE` on `LINE_ID` | view DDL confirmed; LINE_ID grain used for by-line reporting | VERIFIED (DDL) |
| `V_SMD_LINE_OUTPUT` = `SEMI_GOOD_SMD ⋈ LINE ⋈ PLANNING` on `ORDER_NO` | DDL-confirmed inner join to `PLANNING` | VERIFIED (DDL, CAVEAT below) |

Prior (2026-10-03) full/large-scope checks remain valid: `PRODUCTION_PLAN_LINES.LINE_ID → LINE.LINE_ID`
(21/22), `PRODUCTION_PLAN_SMT/MES-loaded material data` order-part, `SAP_OPERATION_LIST`/`SAP_SHOP_ORDERS` ORDER_NO, and the
part-master `PART_NO` mappings. See `trace_verified_relationships_2026-10-03.json` and
`schema_view_relationship_analysis_2026-10-03.md`.

## Report grain (verified)

- `FINISHED_GOOD_PS`: 12,501 rows = 12,501 distinct `BARCODE` (1 row = 1 finished unit). "Units" = `COUNT(*)`.
- `SEMI_GOOD_SMD`: 4,756 rows = 4,756 distinct `BARCODE`; `QUANTITY` holds panels/board (sum = 14,662). Panel
  output is reported as distinct boards = 4,756, a different unit from FG units.

## Rejected / caution joins

- **REJECTED**: `BARCODE_ID` numeric joins across `FINISHED_GOOD_PS`, `SEMI_GOOD_SMD`, `FINISHED_GOOD_TR`,
  `BARCODE`, `LINK_BARCODE_HOUSING` — independent insert sequences; numeric overlap is not row identity.
  Never sum/report output by joining on `BARCODE_ID`.
- **CAVEAT**: `LINE.LINE_DESCRIPTION` is **not unique** (e.g. line_id 305 = "Assembly 4" and 308 = "Assembly 1"
  coexist with 8 = "Assembly 4", 5 = "Assembly 1"). Report by `LINE_ID` and treat the description as a label.
- **CAVEAT**: `V_SMD_LINE_OUTPUT`/`V_FG_LINE_OUPUT` are built on a today-only `SYSDATE` 06:00→06:00 window and
  the SMD view inner-joins `PLANNING` by `ORDER_NO`; use the base tables for arbitrary report dates.

## Resulting production figures — 2026-10-02 (06:00→06:00)

- Finished goods: **12,501 units / 144 boxes / 10 orders**
  - Assembly 4 (line_id 8) 3,810 · Assembly 3 (line_id 7) 3,576 · Assembly 6 (line_id 10) 3,011 · Assembly 1 (line_id 5) 1,886 · Cell Line 1 (line_id 171) 218
- SMT: **4,756 panels** (Line 4 1,450 · Line 2 1,400 · Line 1 1,000 · Line 3 906)