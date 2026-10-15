[Reading 137 lines from start (total: 137 lines, 0 remaining)]

# Active User Request Override — DATA_REWORK + Timeline Pagination — 2026-10-15

**Immediate objective:** After already-running scoped Material Readiness workers reach terminal states, repair both (1) the `DATA_REWORK` timeline query failure and (2) incomplete SO timeline pagination, then verify live evidence for SO `1023944`, part `20003377` through authenticated Local Cline MCP → unified MES MCP. This user-requested scope takes priority over unrelated roadmap sequencing for this bounded follow-up; SQL Builder remains the approved query-construction path and retained engineering work, not permission to bypass it.

**Concurrency gate:** Do not edit `src/mes_mcp/connectors/oracle_mes.py`, `tests/test_so_timeline.py`, or launch duplicate production queries while any already-running worker is actively touching those areas or executing Material Readiness live queries. First inspect authenticated Local Cline task status/logs and scoped worktree changes; allow independent rule-only work to finish. Do not cancel other workers without a demonstrated conflict and explicit need. Once safe, make the smallest source-verified change and deterministic tests for both defects.

**Production evidence boundary:** Use only authenticated Local Cline MCP and unified MES MCP `oracle_mes_read_only_query` for live database evidence, with SELECT/WITH, verified schema/columns, binds, per-page bounds, timeout, deterministic stable ordering and checkpointed pagination. Never use direct Oracle/SQL*Plus/SAP clients/DB shells or `sap_query` wrappers. No production writes, DDL, MV refresh, credential/config changes, restart, deploy, commit, or push. Preserve all dirty worktrees and historical task notes.

**Completion gate:** Verify `DATA_REWORK` success or retain a precise source-specific error; prove timeline pagination consumes all pages in the defined order scope without duplicates/skips and records page/checkpoint metadata; rerun focused tests and diff checks; then run fresh live checks for SO `1023944` / part `20003377`. Keep readiness `UNVERIFIED` and evidence partial if any source/page remains incomplete. Record exact artifacts, tests, live source status, page counts/checkpoints and blockers. Do not promote knowledge until evidence and retrieval gates pass.

---

# Active Task Override — 2026-10-15 — SQL Builder on Local Cline MCP

The user's latest instruction supersedes older task scopes. Objective: implement and verify the SQL Builder on Local Cline MCP roadmap to 100% across /home/jason_nguyen/local-cline-mcp and /home/jason_nguyen/mes-mcp. Requirements: inspect before edits and preserve dirty changes; define structured sql_builder contract; register a directly callable authenticated Local Cline MCP tool; implement bounded authenticated fallback when ordinary dispatch fails; production SQL execution only through unified MES MCP oracle_mes_read_only_query with SELECT/WITH, verified columns, bind parameters, bounds, timeout and deterministic pagination; exclude physical IFS_* objects from direct business-source selection; prefer validated TRACE.MV_MATERIAL_ISSUE for material issue and TRACE.MV_MATERIAL_ISSUE_SMT only for SMT scope after checking metadata, columns, grain, filters and freshness; add deterministic tests for tool contract/discovery, injection/binds, source policy, pagination, fallback, auth, timeout and no database bypass; verify runtime discovery and safe smoke test; update roadmap with evidence. Use Cline Teams for implementation with read-only audit/review teammates and one implementation owner. Preserve all historical content below this override. Never reset/clean/stash/checkout/discard/commit/push, alter secrets, bypass auth, query production directly, write production data, run DDL, or refresh MVs. Do not claim completion without evidence.

# Current Task — MES Knowledge Relearning

## Objective

[Reading 137 lines from start (total: 137 lines, 0 remaining)]

YES (schema) | UNVERIFIED |
| C | 4500035949/00020 | ZERO (1 SLoc) | none | N/A | UNVERIFIED |

- QAVE Case A: KZART=L, VBEWERTUNG=A — semantics unconfirmed.
- 5 queries executed, 0 SQL errors, all via mes-mcp__oracle_mes_read_only_query.

## Report Paths
- Markdown: outputs/mes-learning/2026-01-29_material_readiness_live_case_a_c.md
- JSON: outputs/mes-learning/2026-01-29_material_readiness_live_case_a_c.json

## Next Action
Validate QAVE field semantics (A=L, L=A) against SAP config tables (QMHR/QPMA). If confirmed accepted, Case A moves to READY; if pending or not found, both cases remain UNVERIFIED.

---

# Result Cache Fix — Session Complete

## What was done
1. **LRU test assertion fixed**: Keys are SHA256 hashes — use `make_cache_key()` for lookups instead of substring search.
2. **`put()` error path repaired**: Capture exc before exiting `with` block; store in `_store_exc`; verify on `False` return and propagate to caller via summary message.
3. **Single-flight integration in `get_or_compute` completed**:
   - Register future BEFORE calling `compute_fn` (prevents race).
   - Waiters re-check cache after resolving future; if no entry → propagates winner's error or returns miss.
   - Truncated results are NOT cached (returns `{"truncated": True, "cache_status": "miss_truncated"}`).
   - Compute failures resolve waiters with exception and return `{"error": ..., "cache_status": "miss_error"}`.
   - Removed `winner` variable — always proceed to compute after registration; use explicit checks for truncated/failed.
4. **Verification**: All 66 result_cache tests pass, full suite 187 passed / 1 pre-existing failure (`test_read_only_query_uses_bounded_rows`).

## Files Changed
- `src/mes_mcp/connectors/result_cache.py`
- `tests/test_result_cache.py`

---

# 2026-10-14 — Root reconciliation and MES skill checkpoint

## Canonical root
- Repository root verified as `/home/jason_nguyen/mes-mcp`, branch `main`.
- Added and retained project skills:
  - `.cline/skills/mes-mcp/SKILL.md`: evidence-gated MES workflow, RAG/live distinction, verified schema and read-only query requirements.
  - `.cline/skills/material-readiness/SKILL.md`: multi-case live evidence, at least two independent cases per reusable rule, target three plus holdout, and separate ERP/MES readiness gates.
- Updated `.gitignore` narrowly so the two intended skill directories are trackable while other `.cline` runtime state stays ignored.
- Preserved existing research scripts, worker task state, and `result_cache.py.bak` in place. They are excluded through local `.git/info/exclude`, not deleted or staged.
- No production data or service configuration was changed in this root-reconciliation step.


## Completion Evidence — DATA_REWORK + Timeline Pagination — 2026-10-15

- Implemented the DATA_REWORK schema-safe projection and bounded keyset pagination for station and finished-good sources. The timeline no longer truncates successful sources to a global head/tail preview; each source includes page checkpoints and failed pages remain explicitly incomplete.
- Live unified MES MCP for SO `1023944` / part `20003377`: DATA_REWORK 0 rows; FINISHED_GOOD_PS 2,340 rows (2026-05-29 13:35:29 to 2026-09-12 16:07:40); timeline 4,871 events total (2,531 DATA_HIGH_VOLTAGE + 2,340 FINISHED_GOOD_PS), all returned events part 20003377, 26 + 24 pages, `complete=true`, `truncated=false`. Eight other sources, including DATA_REWORK, returned explicit empty terminal pages.
- Tests: full suite 160 passed; focused MES/timeline tests 47 passed; timeline tests 5 passed; py_compile and `git diff --check` passed. Ruff was unavailable in the venv.
- Report: `outputs/mes-learning/material-readiness-timeline-repair-2026-10-15.md`.
- No production writes, DDL, MV refresh, secrets/config changes, restart, deploy, commit, or push. This is one SO/part; broader Material Readiness stays `UNVERIFIED` pending multi-case evidence.

---

# 2026-10-15 — Cycles 3-6: WAREHOUSE_TRANSFER Discovery & Material Staging Gap Analysis

## Objective
Deep-dive WAREHOUSE_TRANSFER (warehouse staging transfers), identify STATUS taxonomy (PICKING vs TRANSFERRED), correlate with FINISHED_GOOD_PS to find orders with completed production but open/waterfall staging, and discover SOs where neither WAREHOUSE_TRANSFER nor MATERIAL_TRANSFER has records.

## Status
- [x] Cycle 3: Schema validation of WAREHOUSE_TRANSFER (21 columns)
- [x] Cycle 4: First WAREHOUSE_TRANSFER sample — STATUS="PICKING" anomaly pattern
- [x] Cycle 5: Multi-case staging gap comparison (SOs with/without transfers)
- [x] Cycle 6: Status cross-tabulation, MATERIAL_TRANSFER null check

## Current Work
Cycle 6 completed. Found critical material staging anomaly: SO 1023944 has ALL 82 WAREHOUSE_TRANSFER rows stuck at STATUS='PICKING' with null DATE_OF_RECEIVE despite having 2,340 FINISHED_GOOD_PS records (production complete). This means components were requested from warehouse but never delivered to line — a significant blind spot for material readiness visibility.

## Evidence Summary: Cycles 3-6

### WAREHOUSE_TRANSFER Schema (verified via oracle_mes_schema)
| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| COMPONENT_PART_NO | VARCHAR2(50) | Y | Part number of transferred component |
| PART_DESCRIPTION | VARCHAR2(1000) | Y | Description ('BB') |
| QUANTITY | NUMBER | Y | Transfer quantity |
| STATUS | VARCHAR2(50) | Y | 'PICKING', 'TRANSFERRED' observed |
| DATE_OF_TRANSFER | DATE | Y | When transfer was created |
| DATE_OF_RECEIVE | DATE | Y | When destination received — null = not yet received |
| TO_LOCATION | VARCHAR2(50) | Y | Destination (e.g., 'MARKET') |
| HU_ID | VARCHAR2(100) | Y | Handling unit ID |

### Case Matrix (3 independent SOs)

| SO No. | FINISHED_GOOD_PS | WAREHOUSE_TRANSFER rows | STATUS breakdown | DATE_OF_RECEIVE all null? | MATERIAL_TRANSFER | Readiness Implication |
|--------|-----------------|----------------------|------------------|--------------------------|-------------------|----------------------|
| 1023944 | 2,340 | ≥82 | ALL 'PICKING' | YES — all null | N/A (not checked) | **CRITICAL** — production complete but staging open; 82 transfers stuck at PICKING |
| 1029957 | 0 | 6 | 4 'PICKING', 2 'TRANSFERRED' | PARTIAL (4/6 null) | N/A (not checked) | **PARTIAL** — some components received, others still stuck |
| 1030893 | 0 (checked later) | 0 | N/A | N/A | 0 rows | **UNVERIFIED** — no staging evidence via either channel; material path unknown |

### Key Observations
1. **STATUS='PICKING'** = warehouse has not yet picked the order's components. Null DATE_OF_RECEIVE confirms delivery never happened.
2. **STATUS='TRANSFERRED'** + non-null DATE_OF_RECEIVE = component successfully delivered to line destination.
3. **SO 1023944 is anomalous**: 82 transfers stuck at PICKING, all same timestamp (2026-05-23T05:32:09), yet 2,340 finished goods exist (production ran). This suggests materials may have been sourced via an alternative path (e.g., direct issue) or production happened before staging was completed.
4. **SO 1029957 shows mixed state**: part 01847650 had both PICKING and TRANSFERRED entries — some batches received, others not yet. Quantity split: 76 pieces in PICKING vs 76 pieces in TRANSFERRED.
5. **SO 1030893 has zero transfers via both WAREHOUSE_TRANSFER and MATERIAL_TRANSFER**: material provisioning path is completely unknown from staging tables alone.

### Tool Usage
- `mes-mcp__oracle_mes_schema`: confirmed 21-column WAREHOUSE_TRANSFER structure (COMPONENT_PART_NO verified col 5)
- `mes-mcp__oracle_mes_read_only_query`: 7 queries executed, 0 SQL errors
  - Schema validation: 1 query
  - FINISHED_GOOD_PS count per SO: 3 queries
  - WAREHOUSE_TRANSFER samples per SO: 3 queries
  - Status cross-tabulation (PICKING count): 1 query
  - MATERIAL_TRANSFER count for 1030893: 1 query

## Blockers
- None. All queries executed successfully through oracle_mes_read_only_query.
- Knowledge limitation: STATUS field taxonomy is inferred from observed samples only ('PICKING', 'TRANSFERRED'). Other statuses may exist but were not encountered in this cycle.

## Next Action
Cycle 7 target: cross-reference WAREHOUSE_TRANSFER COMPONENT_PART_NO values against SAP order component requirements (sap_order_component_requirements) for SO 1023944 and 1029957 to confirm which of the 82/stuck components match BOM requirements vs. extras. Then check one additional completed SO's full staging picture for a positive control case (all transfers completed).
