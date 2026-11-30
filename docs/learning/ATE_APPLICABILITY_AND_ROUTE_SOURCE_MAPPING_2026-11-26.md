# ATE Applicability and Route-Source Mapping — 2026-11-26

## Executive conclusion

The four daily-FG orders previously reported as having no `TRACE.DATA_ATE` rows are **not missing ATE FPY records** under the current route configuration. Their Part-level routing maps to `PRE-POTTING` / `TRACE.DATA_ATE_PRE_POTTING`, where:

- `FP_CALCULATE = 0`: this source is not part of the ATE FPY calculation.
- `COLLECT_DATA_FLAG = 1`: the source is configured for data collection.
- Exact SO/Part queries found execution records in `DATA_ATE_PRE_POTTING` for all four orders.

The four orders are therefore **not applicable to generic ATE FPY**, while their separate PRE-POTTING collection source is present. Do not merge PRE-POTTING counts or status values into ATE FPY.

The complete eight-order daily-FG cohort has four ATE-FPY-applicable orders with `DATA_ATE` records and seven PRE-POTTING collection-applicable orders with `DATA_ATE_PRE_POTTING` records. One order (1030693 / 01826003) is ATE-FPY-only and has no PRE-POTTING route, as expected.

Production Health has **not** been promoted or live-reloaded. The route/source data gap is closed in the code path, but the running MES MCP service was not restarted. A separate order-level planning-source caveat remains for SO 1030754.

## Scope and access controls

- Plant/report cohort: Assembly 2, daily finished-good population for 2026-11-25.
- Eight exact SO/Part pairs:
  - 1030870 / 01961149
  - 1031067 / 01898017
  - 1031041 / 01961153
  - 1031287 / 01961515
  - 1030331 / 01890853
  - 1030693 / 01826003
  - 1030754 / 20007990
  - 1031702 / 01895466
- All live MES reads used the approved Local Cline MCP → MES MCP read-only query path.
- No live SAP/S4 connection, direct Oracle client, SQL*Plus, production write, deployment, service restart, or knowledge promotion was performed.
- `TRACE.SAP_OPERATION_LIST` is the already-local MES mirror, not live S4.

## Station dictionary join correction

The correct station dictionary relationship is:

```sql
TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX
```

It is **not** `ROUTING.CONTRACT = ROUTING_STATION.CONTRACT AND ROUTING.IDX = ROUTING_STATION.IDX`.

Evidence from the bounded eight-Part query:

- 78 route rows returned; `page_exhausted=true`.
- No unmatched station dictionary rows and no duplicate route-row keys in the inspected result.
- Route rows used `ROUTING.CONTRACT = 0`; the matching station dictionary rows used `ROUTING_STATION.CONTRACT = 7`.
- The historical `V_ROUTING_BY_PART_NO` view definition also uses `RS.IDX = R.STATION_ID`.
- This explains why the previous contract-plus-route-index join failed to populate station names and source tables.

The corrected join was applied to all three route-query locations in `src/mes_mcp/connectors/oracle_mes.py`:
- Part-level route research
- Finished-good route resolution
- Caller-part route resolution

## Route applicability for the eight-order cohort

The route rows distinguish two separate source semantics:

| Route source | Station | FP_CALCULATE | COLLECT_DATA_FLAG | Meaning |
|---|---|---:|---:|---|
| `DATA_ATE` | ATE | 1 | 1 | ATE FPY source |
| `DATA_ATE_PRE_POTTING` | PRE-POTTING | 0 | 1 | Collection-only source; not ATE FPY |

Part-level route source mapping:

| Part No | ATE FPY source (`DATA_ATE`) | PRE-POTTING source (`DATA_ATE_PRE_POTTING`) |
|---|---|---|
| 01961149 | Applicable | Applicable |
| 01898017 | Applicable | Applicable |
| 01961153 | Not applicable | Applicable |
| 01961515 | Not applicable | Applicable |
| 01890853 | Applicable | Applicable |
| 01826003 | Applicable | Not applicable |
| 20007990 | Not applicable | Applicable |
| 01895466 | Not applicable | Applicable |

The route source sets were stable across the observed revisions for the inspected Parts. The route baseline is still a Part-level shared definition; it is not, by itself, proof that an SO traversed the route. Exact SO/Part execution records below provide the execution evidence.

## Exact execution-source evidence

### Generic ATE — `TRACE.DATA_ATE`

The bounded eight-order query returned four SO/Part groups:

| SO / Part | Event rows | Distinct barcodes | Machines |
|---|---:|---:|---:|
| 1030870 / 01961149 | 8,236 | 7,964 | 3 |
| 1031067 / 01898017 | 3,553 | 2,990 | 1 |
| 1030331 / 01890853 | 2,429 | 1,399 | 3 |
| 1030693 / 01826003 | 2,152 | 941 | 1 |

These are exactly the four Parts whose route maps `DATA_ATE` with `FP_CALCULATE=1`.

### PRE-POTTING — `TRACE.DATA_ATE_PRE_POTTING`

The bounded eight-order query returned seven SO/Part groups:

| SO / Part | Event rows | Distinct barcodes | Machines | First input | Last input |
|---|---:|---:|---:|---|---|
| 1030870 / 01961149 | 9,868 | 8,205 | 3 | 2026-11-17 | 2026-11-23 |
| 1031067 / 01898017 | 3,256 | 2,999 | 3 | 2026-11-14 | 2026-11-23 |
| 1031041 / 01961153 | 6,157 | 4,951 | 2 | 2026-11-20 | 2026-11-23 |
| 1031287 / 01961515 | 3,700 | 2,995 | 2 | 2026-11-21 | 2026-11-26 |
| 1030331 / 01890853 | 1,753 | 1,406 | 3 | 2026-11-06 | 2026-11-10 |
| 1030754 / 20007990 | 1,192 | 1,000 | 4 | 2026-06-22 | 2026-10-30 |
| 1031702 / 01895466 | 458 | 215 | 4 | 2026-11-05 | 2026-11-25 |

No PRE-POTTING row was returned for 1030693 / 01826003; that Part has no PRE-POTTING route source, so this is not a missing-source gap.

These are full-order-history aggregates, not shift-aligned counts. No `STATUS=0/1` pass/fail interpretation is made.

## Order-level planned-operation cross-check

The local `TRACE.V_PRODUCTION_PLAN` and `TRACE.SAP_OPERATION_LIST` mirrors returned ATE Work Center 90013 / operation 40 for:

- 1031041
- 1031287
- 1031702

Both bounded order-level queries returned 16 rows across these three orders and no rows for 1030754. The local SAP operation-list query also returned no rows for 1030754. Therefore:

- Planned ATE operation evidence is present for three of the four SOs.
- Planned-operation evidence for 1030754 remains unavailable in both local planning mirrors.
- Nevertheless, 1030754 has a Part-level PRE-POTTING route mapping and 1,192 exact-order/Part PRE-POTTING events. This confirms execution-source presence, but does not prove what was planned for that SO.
- Do not infer a planned ATE operation for 1030754 from the Part-level route alone.

This planning-source caveat is separate from the ATE FPY applicability decision: the route explicitly has no `DATA_ATE` station with `FP_CALCULATE=1`, and its PRE-POTTING source is collection-only.

## Code changes

In `src/mes_mcp/connectors/oracle_mes.py`:

1. Corrected all three `ROUTING_STATION` joins to `rs.idx = r.station_id`; exposed station dictionary contract/index in route evidence.
2. Added bounded Part-level route-source resolution with:
   - `FP_CALCULATE` and `COLLECT_DATA_FLAG` interpretation
   - Revision source-set consistency checks
   - Missing station dictionary detection
   - `limit + 1` truncation detection
3. Added collection-only source presence checks for `DATA_ATE_PRE_POTTING`; this helper reports event rows, distinct barcodes, machines and time bounds without calculating FPY.
4. Updated daily production reporting:
   - ATE FPY is required only where the route maps `DATA_ATE` with `FP_CALCULATE=1`.
   - PRE-POTTING with `FP_CALCULATE=0` is reported separately as collection-only.
   - Orders without generic `DATA_ATE` are not falsely classified as missing ATE FPY when their route says PRE-POTTING collection-only.
   - The report retains source-specific populations and does not pool FPY across stations.

Regression tests added:
- Route-aware report separates ATE FPY from PRE-POTTING collection.
- Route dictionary join uses `ROUTING.STATION_ID = ROUTING_STATION.IDX`.

## Validation and remaining action

- Focused report/routing tests: **28 passed**.
- Full MES MCP test suite: **1,183 passed, 2 skipped**.
- `compileall`: passed.
- `git diff --check`: passed.
- Temporary patch scripts were removed.
- No service restart was performed; the running MES MCP process still needs an approved reload before the updated report logic is live.
- Do not mark the live Production Health report COMPLETE until the updated code is loaded and the live report is rerun. Keep the missing order-level plan evidence for SO 1030754 visible as a separate caveat.


## Live Production Health rerun — 2026-11-26 16:33 (+07)

After the approved reload, the first live invocation exposed a boundary bug: route resolver used `limit=1001`, while `_rows` accepts at most 1000. The resolver now uses `row_limit=999` and probes 1000 rows. A regression test asserts this exact adapter boundary. The service was restarted again to load the correction.

The rerun used the registered `mes_intelligence_report` MCP tool over the running MES MCP HTTP endpoint, with `report_kind=production_health`, line `Assembly 2`, date `2026-11-25`, `date_from=2026-11-25T00:00:00`, `date_to=2026-11-26T00:00:00`, shift `06:00-06:00`, and `live_s4_enabled=false`.

Live report envelope:
- `status=complete`, `confidence=1.0`.
- All three evidence gates passed: daily production, line current-state query, and exact-shift line timeline.
- All source scopes exhausted: daily report 27 source rows, line current-state 1 row, line timeline 1 interval.
- Daily window exactly `2026-11-25 06:00:00` through `2026-11-26 06:00:00`.
- Finished-good population across all lines: 11,831 units, 209 boxes, 8 orders. Assembly 2 contribution: 4,536 units, 63 boxes, SO 1030870 / Part 01961149. The daily production query returns the full multi-line population; the Assembly 2 line filter scopes the Line Control evidence, and its Assembly 2 contribution must be read from `by_line`.
- SMT population across all lines: 1,090 panels.

ATE / PRE-POTTING coverage in the rerun:
- 8/8 daily-FG SOs checked.
- 4/4 route-applicable ATE FPY orders have `DATA_ATE` results.
- 4/8 orders are explicitly not applicable to ATE FPY because their route has no `DATA_ATE` with `FP_CALCULATE=1`.
- 7/7 route-applicable PRE-POTTING collection orders have `DATA_ATE_PRE_POTTING` records.
- No missing ATE or PRE-POTTING source rows in the route-required population.
- Route mapping: 78 rows, row_limit 999, page exhausted, scope complete, no source errors.
- Full-order ATE FPY observations are not shift-aligned and must not be presented as daily FPY.

Operational interpretation caveat:
- The report envelope `status=complete` means its required evidence scopes are complete; it does NOT mean Assembly 2 was operationally healthy for the shift.
- `LINECONTROL.LINE_LAST_STATE` returned `STATE=Productive`, but `LAST_UPDATE=2026-11-22 09:02:23.730`, stale relative to the 2026-11-26 observation.
- The exact-shift timeline returned `Stop` from 2026-11-23 11:07:30 through 2026-11-26 16:32:59, overlapping the entire requested 2026-11-25 06:00 → 2026-11-26 06:00 window (86,400 seconds).
- Business interpretation clarified by the user: production on Assembly 2 had stopped, but the operator did not press **Stop Line** after production ceased. The mismatch between the recorded Line Control state and timeline timestamps should therefore be explained in the report as a missing manual Stop Line action after production ended.
- Report wording must make clear that the timestamp mismatch is attributable to the line not being stopped in Line Control after production ceased; do not expand this into an Auto Stop feature investigation or implementation.
- This is the operational explanation supplied by the user for report interpretation; it is not a claim that the database contains an explicit operator-action audit event proving the button was not pressed.
- ATE FPY results are full-order context only. Notable source-reported machine FPY values include 39.74% for SO 1030693 and 65.38% / 38.46% across machines for SO 1030331; these are not shift KPIs and remain subject to source-specific first-attempt/status semantics.

The report result is persisted on FVN-ML-001 at `/tmp/production_health_2026-11-25_mcp_result_retry.json`. No report was written to the normal output folder or distributed.
