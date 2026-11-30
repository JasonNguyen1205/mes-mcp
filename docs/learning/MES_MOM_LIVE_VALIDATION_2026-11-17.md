# MES/MOM Live Process Validation — 2026-11-17

**Workspace:** `/home/jason_nguyen/mes-mcp`  
**Status:** `EVIDENCE_VALIDATED_FOR_SCOPE` — candidate learning artifact; not approved or promoted.  
**Execution:** Read-only calls through the running MES MCP Streamable HTTP endpoint on FVN-ML-001.  
**Scope:** Three orders packed in the 2026-11-16 MES shift window, plus one historical holdout.  
**Important:** Sections 1–9 preserve the initial pre-restart observations and source-only findings. Section 11 records the user-authorized restart and post-restart live verification of the updated source.

## 1. Evidence sources and scope

| Tool | Arguments / scope | Result |
|---|---|---|
| `oracle_mes_daily_production_report` | report date 2026-11-16; shift 06:00 16-Nov to 06:00 17-Nov | 9 orders, 19,799 finished units, 529 boxes; finished-good and SMT source status `ok` |
| `oracle_mes_order_research` | SO + exact Part No for each of four cases | Order identity, packing, bounded station evidence, route candidates and transfer snapshots |
| `oracle_mes_resolve_so_genealogy` | Exact SO and Part No | Direct FA→PCBA links from `TRACE.MES_INTERNAL_UID` |
| `oracle_mes_so_station_remaining` | SO 1031051 / Part 20000446 | Live call to `TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC` |
| `oracle_mes_so_wip_by_routing` | SO 1031051 / Part 20000446 | Live procedure calls; routing-bucket deltas |
| `oracle_mes_so_report` and `oracle_mes_so_production_evidence` | SO 1031051 / Part 20000446 | Contradictory/empty evidence result; see §5 |
| `oracle_mes_read_only_query` | Four exact SO keys in `TRACE.V_PRODUCTION_PLAN`; limit 50; timeout 30s | 22 rows returned; page exhausted for this exact query; caller scope_complete=false |

The four SOs were 1031051, 1030742, 1030819 and 1030247. The first three appear in the 16-Nov daily production report. SO 1030247 is a historical holdout with packing in October 2026.

## 2. Order-level observations

| SO | Part No | AUFNR | Contract | Revised qty due | Need date | Packed units | Boxes | Pallets | HV records / units |
|---|---|---|---:|---:|---|---:|---:|---:|---:|
| 1031051 | 20000446 | 000001031051 | 7 | 7,384 | 2026-11-11 | 6,555 | 95 | 5 | 7,124 / 6,784 |
| 1030742 | 01960823 | 000001030742 | 7 | 4,655 | 2026-11-14 | 4,642 | 194 | 7 | 4,708 / 4,644 |
| 1030819 | 01960736 | 000001030819 | 7 | 5,020 | 2026-11-15 | 5,012 | 73 | 5 | 5,288 / 5,015 |
| 1030247 | 20003377 | 000001030247 | 7 | 494 | 2026-11-30 | 266 | 18 | 1 | 359 / 353 |

Packing windows:
- 1031051: 2026-11-16 06:33:11 → 19:41:00.
- 1030742: 2026-11-16 06:14:56 → 16:55:14.
- 1030819: 2026-11-13 20:25:14 → 2026-11-16 14:51:15.
- 1030247: 2026-10-22 15:46:53 → 2026-10-23 08:35:03.

These are source-specific packing observations. Packing evidence does not prove completion of every expected routing station.

## 3. Genealogy evidence

All four cases returned a direct genealogy edge from `TRACE.MES_INTERNAL_UID`:

| FA SO | Linked PCBA SO | FA Part | PCBA Part | Source rows |
|---|---|---|---|---:|
| 1031051 | 1031052 | 20000446 | 01850643 | 3 |
| 1030742 | 1030743 | 01960823 | 01854537 | 4 |
| 1030819 | 1030820 | 01960736 | 01856253 | 4 |
| 1030247 | 1030248 | 20003377 | 20007381 | 3 |

Evidence class: direct genealogy, source-scoped and verified for these four SOs. Unit-serial paths were not resolved by these calls. Housing/panel fallback tables were not needed after the primary UID source resolved; this does not validate every serial-level genealogy edge.

## 4. Routing and execution observations

### 4.1 SAP operation context versus MES route

For SO 1031051, `TRACE.SAP_OPERATION_LIST` returned six SAP operation rows:
1. Laser Marking — Work Center 90107
2. Welding — Work Center 90011
3. Testing — Work Center 90007
4. ATE — Work Center 90013
5. Final Assembly — Work Center 90006
6. Packing — Work Center 90008

The local Work Center→production-level mapping remains unverified. These SAP operations are not the MES station sequence.

MES route candidates for Part 20000446 contained revision 1 (7 stations) and revision 0 (6 stations). The route tool labels these as candidate routes; the effective revision for the production period is not established by this sample. Station names/descriptions were null in the returned route rows.

### 4.2 Station evidence

The bounded `oracle_mes_order_research` results returned High Voltage data for all four SOs. For the three 16-Nov orders, the returned sources had no rows for ICT, AOI, AOI_REWORK, MI, ATS, FINAL_TEST and BURN_STATION in the exact query scope. These are scoped results only, not proof that those activities never occurred.

High Voltage status/FT groups were returned, but they do not by themselves establish first-pass yield, attempt ordering or official FPY. `DATA_REWORK` returned `DatabaseError` for all four cases; rework status is therefore unknown, not zero.

### 4.3 Station remaining and routing WIP — SO 1031051

The live station-remaining procedure returned one row:
- Station: STRAIGHT LINE
- Revised quantity due: 7,384
- Procedure QTY: 6,555
- Fulfillment: 88.77%
- Derived remaining quantity: 829 (7,384 − 6,555)
- Last packing: 2026-11-16 19:41:00

The procedure does not return a native `REMAINING_QTY` column; 829 is a labelled derivation.

The separate routing-WIP tool returned revision 1 and:
| Route station | Counter | Waiting quantity |
|---|---:|---:|
| ICT | 0 | 0 |
| PRE-POTTING | 6,809 | -6,809 |
| WELDING | 6,794 | 15 |
| HIGH VOLTAGE | 6,784 | 10 |
| ATE | 6,768 | 16 |
| BOX BUILD | 6,555 | 213 |
| PACKED | — | 213 (mirrors final station delta) |
| SCRAP | 0 | 0 |

The negative PRE-POTTING delta is preserved. It requires investigation; it must not be clamped to zero or interpreted as a physical unit location. PACKED mirrors the final station delta in the page logic and is not an independent packed counter.

### 4.4 Material transfer

`MATERIAL_TRANSFER` and `MATERIAL_TRANSFER_BB` returned zero rows for the four bounded SO queries. This is `NOT_FOUND_IN_THIS_SCOPE`; it does not establish that material was never staged, fulfilled or consumed. No material-readiness conclusion is made.

## 5. Tool consistency and runtime findings

For SO 1031051:
- `oracle_mes_order_research` returned identity rows, packing and 7,124 High Voltage records.
- `oracle_mes_so_report` returned identity=true, planning=false, actual_production=false, genealogy=true.
- `oracle_mes_so_production_evidence` returned empty `sources` and `evidence`.
- `oracle_mes_so_timeline` failed with `NameError: name 'so_timeline' is not defined` in the running process.

The running process returned `NameError: so_timeline is not defined` because the loaded tool module did not import the connector function. The current source now imports `so_timeline`; its implementation was also corrected to preserve repeated station events, include genealogy and Line Control state, consume `FINISHED_GOOD_PS` events from the paginated order history, and remove the unrelated ICT BLOB fallback. These were source/test-validated at the time of the initial report. The user later authorized a controlled restart; the updated tool import and timeline were live-verified after restart in §11.

The report/evidence discrepancy exposed a source stub: `so_production_evidence` returned empty sources unconditionally, while `order_research` found station records. The current source now queries packing and each approved station source separately, preserves rows/empty/error status, and keeps station execution separate from packing. `so_report` now reads the nested SAP operation context and MES route, and reports planning, MES route, station actuals, packing and genealogy as separate evidence flags. Post-restart live confirmation of the SO report and timeline was completed for SO 1030247 / Part 20003377; details in §11.

## 6. Historical Part Number search defect — superseded

The initial finder queried `TRACE.V_PRODUCTION_PLAN.PLNBEZ`. In that released-only view, `20003377` returned 0 candidates while the 18-character value `000000000020003377` returned 3. An initial code change padded numeric input to 18 characters.

That approach is superseded for MES Part Number discovery: it conflated the SAP product key in a Released-only planning view with the exact MES `SHOP_ORDER_HISTORY.PART_NO` key and still limited the population to Released orders. The current finder preserves exact MES Part No values and joins `TRACE.SHOP_ORDER_HISTORY.PART_NO` to `TRACE.MV_PP_ORDER.AUFNR` using normalized order identity. Post-restart results are recorded in §11.

## 7. Validation and governance status

- Focused regression tests after all source corrections: 55 passed.
- Full repository suite after the Part Number, production-evidence, SO report and SO timeline source/test changes: 883 passed, 2 skipped.
- `uv run python -m compileall -q src tests`: PASS.
- `git diff --check`: PASS.
- No production data writes, configuration/secret changes, deployments, commits or pushes. A separately authorized restart of mes-mcp-http.service was performed; details in §11.
- Existing dirty/untracked/deleted worktree changes were preserved.
- This artifact remains a candidate learning record. It has not been approved, promoted to canonical RAG, or synchronized to downstream consumers.

## 8. Next evidence and engineering gates

1. Post-restart Part Number discovery, SO report and timeline were verified for SO 1030247 / Part 20003377; preserve per-source errors and incomplete-source status.
2. Extend population checks beyond the three sample parts and complete deterministic pagination before describing any result as a complete historical part population.
3. Verify route revision effectiveness and station-name resolution for the four orders.
4. Investigate negative WIP delta and `DATA_REWORK` query errors without changing source allowlists or bypassing policy.
5. Validate the same report contracts on additional independent orders and at least one counterexample before requesting approval.
6. Keep OEE/FPY unverified until population, denominator, attempt semantics and time grain are established.

**Overall conclusion:** Production-order identity, direct FA→PCBA genealogy, packing and bounded High Voltage evidence are verified for these four cases. Complete unit-level traceability, complete route execution, official FPY/OEE, rework, material fulfillment and unified report correctness remain unverified.

## 9. Engineering corrections and runtime reload

The following corrections were made in the repository after recording the live evidence:

1. **Production-order population and Part No mapping:** candidates now come from `TRACE.MV_PP_ORDER`, joined to exact `TRACE.SHOP_ORDER_HISTORY.PART_NO` through normalized `ORDER_NO/AUFNR`. No 18-character padding is applied to the MES Part No key.
2. **Production evidence:** `so_production_evidence` is no longer an empty stub. It performs bounded read-only aggregation for `FINISHED_GOOD_PS` and the nine approved station tables, reports each source as rows/empty/error, and keeps station execution separate from packing.
3. **SO report:** the evidence matrix now reads nested `sap_operation_context` and `mes_routing`, and separates planning, MES route, station actuals, finished packing and genealogy. Confidence remains evidence-gated.
4. **SO timeline:** the tool module imports the connector function; repeated station events are preserved, genealogy and Line Control snapshot are included, and packing is sourced from paginated `FINISHED_GOOD_PS` history rather than an ICT BLOB sample.

These changes were loaded by the separately authorized MES MCP HTTP restart. Selected live tool calls are verified in §11. No deployment, production data mutation or AnythingLLM/Qdrant synchronization was performed; the candidate knowledge is not approved/promoted.

Validation after the source corrections: **55 focused tests passed; full repository suite 883 passed, 2 skipped; compileall PASS; git diff --check PASS.** Post-restart live verification is recorded in §11.

## 10. Production-order population correction (user-confirmed, 2026-11-17)

The initial order selection used `TRACE.V_PRODUCTION_PLAN`. The user clarified that this object contains only production orders currently in Released status. Therefore the earlier selection was a Released-only subset and must not be generalized to the full production-order population.

The canonical population source is `TRACE.MV_PP_ORDER`. Its live schema contains 14 columns including AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS and AUFPL. It does not contain PART_NO or MATNR.

For MES part-based discovery, exact `TRACE.SHOP_ORDER_HISTORY.PART_NO` is joined to `TRACE.MV_PP_ORDER.AUFNR` using normalized 12-character order identity. This join returned:
- Part 20003377: six bounded candidates (five ZP01 and one ZP08).
- Part 20000446: five bounded candidates.
- Part 01960823: six bounded candidates.

The four orders used in the previous live validation (1031051, 1030742, 1030819, 1030247) were each independently found in MV_PP_ORDER and had matching SHOP_ORDER_HISTORY part mappings. The detailed schema, exact join, observed values and limitations are recorded in `rag/mes/MES_PRODUCTION_ORDER_POPULATION_RULE_2026-11-17.md`.

A separate attempt to inspect SAPSR3.AFPO metadata via S4 returned ORA-28500 SAP HANA ODBC authentication failure. No bypass or credential change was attempted. The implemented part mapping therefore uses the verified MES history relationship, not an unverified AFPO join.

## 11. Authorized restart and post-restart live verification

At 2026-11-17 01:09 +07, the user authorized restarting only `mes-mcp-http.service` on FVN-ML-001.

| Check | Result |
|---|---|
| Old process | PID 540405 |
| New process | PID 891318 |
| systemd state | active |
| Restart count after start | 0 |
| MCP Streamable HTTP | Connected; tool list and calls succeeded |
| Tool registration | `oracle_mes_find_orders_by_part`, `oracle_mes_order_research`, `oracle_mes_so_report`, `oracle_mes_so_timeline` registered with updated descriptions |

The first `GET /health` probe returned HTTP 404 because this service does not expose that route; this was not treated as a health failure. The authoritative verification was a successful FastMCP client connection and successful live tool calls over `/mcp`.

### 11.1 Updated Part No discovery

Post-restart `oracle_mes_find_orders_by_part` returned:

| Exact MES PART_NO | Candidate count | Truncated |
|---|---:|---|
| 20003377 | 6 | false |
| 01960823 | 6 | false |
| 20000446 | 5 | false |

For Part 20003377 the six returned orders were 1030247 (ZP01), 1029883 (ZP01), 1029568 (ZP01), 1029567 (ZP01), 1028893 (ZP01), and 1027450 (ZP08). This is the exact bounded result returned by this query; it is not yet a certified complete historical part population. No ZP01-only filter was applied.

The response identifies `TRACE.MV_PP_ORDER` as the production-order source and `TRACE.SHOP_ORDER_HISTORY` as the MES part mapping source. It explicitly states that matching a part/order does not prove execution or release status.

### 11.2 Updated SO evidence for 1030247 / Part 20003377

- `oracle_mes_order_research`: identity source `TRACE.MV_PP_ORDER + TRACE.SHOP_ORDER_HISTORY`; identity count 1; packed 266 units, 18 boxes, 1 pallet; High Voltage 359 records / 353 units; Final Test 299 records / 270 units; `DATA_REWORK` returned `DatabaseError`.
- `oracle_mes_so_report`: identity=true, planning=true, MES route=true, actual production=true, finished packing=true, genealogy=true; confidence `strong`; production evidence status `partial` across 10 source entries.
- `oracle_mes_so_timeline`: 924 events; tool-level `complete=true`, `truncated=false`; includes 359 High Voltage events, 299 Final Test events and 266 finished-packing events; Line Control current-state query returned 0 rows with source status `ok`.

**Unresolved discrepancy:** `order_research` reported `DATA_REWORK` query error while the timeline's paginated station-history result reported `DATA_REWORK` empty. Do not interpret this as no rework. Rework remains `UNVERIFIED` until the source paths and query behavior are reconciled.

### 11.3 Final validation

- Focused tests after population-source correction: 54 passed.
- Full repository suite: 883 passed, 2 skipped.
- `uv run python -m compileall -q src tests`: PASS.
- `git diff --check`: PASS.
- No production writes, deployment, secrets/configuration changes, commits or pushes.
- Existing dirty/untracked/deleted worktree changes were preserved.
- AnythingLLM/Qdrant synchronization and knowledge promotion were not performed.

### 11.4 Final source reload after provenance alignment

After the final intelligence provenance adjustment and the full-suite run, the user-authorized MES MCP HTTP service was restarted once more to ensure the running process matches the final source:
- Previous PID: 891318
- Final PID: 900751
- systemd: active; restart count since start: 0
- MCP tool inventory: 129 tools
- Live `oracle_mes_find_orders_by_part("20003377", limit=20)`: source `TRACE.MV_PP_ORDER`, mapping `TRACE.SHOP_ORDER_HISTORY`, six orders [1030247, 1029883, 1029568, 1029567, 1028893, 1027450].

No source changes were made after this final reload.
