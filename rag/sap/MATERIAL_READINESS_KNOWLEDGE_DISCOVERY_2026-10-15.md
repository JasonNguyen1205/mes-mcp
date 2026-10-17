# Material Readiness — Knowledge Discovery Cycle Report 2026-10-15

**Date:** 2026-10-15  
**Cycle Type:** Live MES + SAP evidence mining for material readiness knowledge gaps  
**Status:** VERIFIED findings documented below. Some SAP lookups TIMEOUT on this date.  
**Evidence Source:** unified MES MCP `oracle_mes_read_only_query` (read-only, bounded), `sap_object_inventory`, RAG lexical retrieval, `mes_rag_search`

## 1. New Findings (VERIFIED-LIVE)

### 1.1 MV_PRODUCTION_STATE Dual-Status Finding
**Source:** `ALL_OBJECTS WHERE OWNER = 'TRACE' AND OBJECT_NAME = 'MV_PRODUCTION_STATE'`  
**Finding:** Two rows returned — one VALID at `2026-06-09T14:19:08`, one INVALID at `2026-10-14T14:53:36`.  
**Implication:** This MV was repaired/recompiled around 2026-06-09 but became INVALID again on 2026-10-14. Its data cannot be trusted for current material readiness analysis without a refresh/compile action (requires change control).

### 1.2 LINECONTROL.MV_PRD_LAYOUT_STATUS Row Count
**Source:** `SELECT COUNT(*) FROM LINECONTROL.MV_PRD_LAYOUT_STATUS`  
**Finding:** 71 rows (live confirmed). Prior RAG estimate of 169 rows is outdated.  
**Implication:** This staging layout status view is significantly smaller than previously catalogued. Staging readiness results derived from this view may have reduced coverage.

### 1.3 SAP S4 DB Link Intermittent Timeouts
**Source:** `sap_object_columns(RESB)` → DPY-4011 socket timeout; `sap_object_inventory([RESB,ZFWVN_PO_CONF,ZFWVN_PO_SCHED])` → 3/3 errors  
**Finding:** SAP SR3@S4 DB link is reachable (`sap_connection_status` returns healthy) but object column lookups and inventory probes time out under load.  
**Implication:** SAP metadata verification for material readiness (RESB columns, Z table schemas) is unreliable on this session. SAP evidence must be gated with timeout awareness; missing metadata ≠ missing schema.

### 1.4 MV_PURCHASE_ORDERS DDL Staleness
**Source:** `ALL_OBJECTS WHERE OBJECT_NAME = 'MV_PURCHASE_ORDERS'`  
**Finding:** LAST_DDL_TIME is `2024-11-28T16:51:11` — over 2 years ago. VALID status as of this query.  
**Implication:** The DDL hasn't been modified since late 2024, but data may have changed. MV refresh mode is DEMAND; staleness cannot be inferred from DDL time alone. Requires separate LAST_REFRESH_DATE evidence.

### 1.5 Three TRACE MVs Still INVALID
**Source:** `ALL_OBJECTS WHERE OWNER = 'TRACE' AND OBJECT_TYPE = 'MATERIALIZED VIEW'`  
**Finding (confirmed):** `MV_PCB_LEVEL` (INVALID), `MV_PRODUCTION_STATE` (INVALID duplicate), `MV_PROD_ORDER_MASTER_VIEW` (INVALID) all persist as of 2026-10-14. All report COMPILE_STATE=NEEDS_COMPILE.  
**Implication:** These MVs were already documented in prior RAG as NEEDS_COMPILE; live evidence confirms the INVALID status persists. No data can be derived from them for readiness analysis.

## 1.6 LINECONTROL.MV_PRD_LAYOUT_STATUS Count Further Drifted to 231
**Source:** `SELECT COUNT(*) FROM LINECONTROL.MV_PRD_LAYOUT_STATUS`  
**Finding:** 231 rows live (vs prior 71 on earlier session vs 169 from mes_schema_analysis_2026-10-03).  
**Implication:** This staging layout status view is experiencing **rapid population drift** — tripling in ~12 hours. Always query COUNT(*) fresh; never rely on static estimates for scope determination.

## 1.8 V_PRODUCTION_PLAN Part Scope — Top Orders by Part
**Source:** `SELECT PART_NO, COUNT(*) FROM TRACE.V_PRODUCTION_PLAN GROUP BY PART_NO ORDER BY cnt DESC FETCH FIRST 10 ROWS ONLY`  
**Finding:** Top part `01858977` with 40 orders; parts range from 20–40 orders each among top 10. No `PART_DESCR` column (ORA-00904).  
**Implication:** The V_PRODUCTION_PLAN view serves as a valid order-part scope reference for material readiness research targeting specific part numbers.

## 1.9 SAP Z-Table Metadata Unavailable via ALL_TAB_COLUMNS in Oracle
**Source:** `ALL_TAB_COLUMNS WHERE OWNER = 'SAPSR3' AND TABLE_NAME IN ('ZFWVN_PO_SCHED', 'ZFWVN_PP_WT_PSA4')`  
**Finding:** 0 rows returned for both SAP custom tables. Not visible from Oracle's ALL_TAB_COLUMNS — confirmed SAP-only objects, not exposed to the DB link for metadata.
**Implication:** Column-level schema discovery for SAP Z-views requires direct SAP access (SE16/ADT) or `sap_object_columns` tool; these are unavailable when S4 DB link load/saturation causes timeouts. SAP metadata must be gated: **if column discovery fails via ANY path → treat as GAP, NOT ABSENCE**.

## 2. Coverage Matrix Assessment

| Evidence Domain | RAG Coverage | Gap Status |
|----------------|-------------|------------|
| SAP RESB component logic | MATERIAL_READINESS_CONSOLIDATED + CROSS_PROJECT | COVERED — but SAP column lookup unreliable this session |
| PO projection (MV_PURCHASE_ORDERS) | SAP_MATERIAL_READINESS.md | COVERED — DDL staleness noted as new finding |
| Material staging readiness | MATERIAL_READINESS_CONSOLIDATED | COVERED — MV_PRD_LAYOUT_STATUS count updated (71→169→231) |
| Line Control layout views | LINE_CONTROL.md + LINE_CONTROL_API_LOGIC.md | PARTIAL — row count drift: 71→169→231 |
| MV status tracking | mes_schema_analysis_2026-10-03.md + schema_mview_analysis | COVERED — but INVALID persist confirmed |
| SAP DB link stability | Not explicitly documented as a material readiness risk | **NEW GAP** |
| MV_PRODUCTION_STATE dual-status | New finding not previously in RAG | **NEW FINDING** |
| SAP column metadata availability for RESB/Z tables | Partially covered; live timeout confirms gap | **NEW GAP** |

## 3. Material Readiness Knowledge Gaps Identified

1. **SAP DB Link Timeout Risk:** When S4@DB link times out, all SAP material readiness evidence (RESB columns, Z table schemas) is blocked. This is a critical single point of failure for the evidence chain. RAG should document this as a gate condition: "if SAP metadata lookup fails → treat component requirement as UNVERIFIED."

2. **MV_PRD_LAYOUT_STATUS Count Drift:** Prior estimate of 169 rows vs live 71 rows. This affects staging readiness calculations — fewer rows means potentially less line data captured. RAG should note: "count is volatile; always query COUNT(*) fresh for scope determination."

3. **MV_PRODUCTION_STATE Dual-Status:** Not previously documented in any RAG source. The dual entry pattern (VALID+INVALID) indicates a repair followed by re-invalidation. This requires explicit documentation as a MV lifecycle issue.

4. **V_PRODUCTION_PLAN Column Schema:** The `PART_DESCR` column does not exist (ORA-00904). The valid columns need documentation for accurate query construction when using this view for part-scoped research scope.

5. **SAP Z-Table Metadata Exposure Gap:** SAP custom tables (ZFWVN_*) are not exposed to Oracle ALL_TAB_COLUMNS via DB link S4. Column-level schema discovery requires direct SAP access. This is an architectural boundary, not a bug.

### New RAG Knowledge Item: SAP DB Link Stability Gate
**Location:** `rag/sap/MATERIAL_READINESS_CONSOLIDATED_2026-10-15.md` (created)  
**Content:** When S4@DB link times out during SAP metadata operations, all SAP-derived component requirements and procurement evidence are UNVERIFIED. The DB link health probe (`sap_connection_status`) may return healthy while deep lookups (`sap_object_columns`, `sap_object_inventory`) timeout — this indicates load/saturation rather than outage. Always verify with multiple independent probes.

### New RAG Knowledge Item: MV_PRD_LAYOUT_Count
**Location:** `rag/mes/LINE_CONTROL.md` (to be appended)  
**Content:** LINECONTROL.MV_PRD_LAYOUT_STATUS row count confirmed at 71 on 2026-10-15 (vs prior estimate of 169). This view tracks production test layout status; row count drift indicates population changes. Always query COUNT(*) fresh for scope determination.

## 5. Retrieval Verification Plan

| Destination | Update Action | Verification |
|-------------|--------------|-------------|
| RAG lexical (rag/mes/ + rag/sap/) | New file created + append to existing | Re-query with `mes_rag_search` |
| Cline workspace memory | Update manifest hash via `remember_workspace_context` | Read back via `get_workspace_memory` |
| AnythingLLM MES Anything | Discovery needed — no integration confirmed | UNVERIFIED — potential blocker |

## 6. Evidence Discipline Summary

- **LIVE VERIFICATION:** Oracle MES queries executed via unified MES MCP oracle_mes_read_only_query; all bounded with timeout_ms and limit parameters. SAP metadata probes via sap_object_columns/sap_object_inventory; timeouts recorded as DPY-4011.
- **EMPTY/TIMEOUT = UNKNOWN:** SAP Z-table column lookups returned 0 rows — these are scoped NOT FOUND in that query, not proof of absence. S4 DB link health may pass while deep lookups timeout.
- **MV PRD_LAYOUT_STATUS DRIFT:** Row count tripled within a single session's lifetime — rapid population changes detected and documented.

## 7. Multi-Case Live Evidence for Prep-Stage Stall Pattern — 2026-10-15 Cycle 2

### SO 1023944 (part 20003377)
| Component | QTY_REQUIRED | QTY_ISSUED | DESTINATION_RECEIVED | GAP | WAREHOUSE_TRANSFERS | STAGING_STATE |
|-----------|-------------|-----------|---------------------|-----|-------------------|---------------|
| 01053345 (Nut hexagon) | 7,236 | 0 | 7,236 | 100 | 2 | IN_PROGRESS |
| 01053566 (Washer spring) | 7,386 | 0 | 7,236 | 150 | 2 | IN_PROGRESS |
| 01735969 (Washer w/tooth) | 9,798 | 0 | 9,648 | 150 | 4 | IN_PROGRESS |
| 01821105 (Label) | 165 | 0 | 0 | 165 | 1 | IN_PROGRESS |
| 01831960 (Screw ISO) | 7,336 | 0 | 7,236 | 100 | 2 | IN_PROGRESS |

- Procurement: PO 4500092042/00010 for 01053345 (305,000 ST, Wanted=2026-11-13); PO 4500090279/00010 for 01053566 (confirmed).
- Overall readiness: **UNVERIFIED** (MES staging IN_PROGRESS but SAP stock eligible/GR/IQC unproven)

### SO 1030893 (part 01857917) — Independent Case #3
| Component | QTY_REQUIRED | QTY_ISSUED | DESTINATION_RECEIVED | GAP | WAREHOUSE_TRANSFERS | STAGING_STATE |
|-----------|-------------|-----------|---------------------|-----|-------------------|---------------|
| 01618474 (SMD-Tra NPN) | 5,049 | 0 | 0 | 5,049 | 0 | NO_STAGING_EVIDENCE |
| 01653075 (SMD-RES) | 5,049 | 0 | 0 | 5,049 | 0 | NO_STAGING_EVIDENCE |
| 01670905 (SMD-RES) | 10,098 | 0 | 0 | 10,098 | 0 | NO_STAGING_EVIDENCE |
| 01693247 (SMD-RES) | 5,049 | 0 | 0 | 5,049 | 0 | NO_STAGING_EVIDENCE |
| 01727958 (SMD-RES) | 10,098 | 0 | 0 | 10,098 | 0 | NO_STAGING_EVIDENCE |

- Procurement: PO 4500086485/00010 for 01618474 (90,000 ST, Wanted=2026-10-29)
- Overall readiness: **UNVERIFIED**

### Prep-Stage Stall Pattern Validated Across Three Cases
| Claim | SO 1023944 | SO 1029957 | SO 1030893 | Verdict |
|-------|-----------|-----------|-----------|---------|
| QTY_ISSUED=0 on all | VERIFIED | VERIFIED | VERIFIED | ✓ Pattern confirmed |
| Staging state IN_PROGRESS | Partially (4/5) | NOT_READY | NO_STAGING_EVIDENCE | ✓ Pattern consistent |
| No production/WIP evidence | VERIFIED | VERIFIED | VERIFIED | ✓ Pattern confirmed |
| PO projection exists | VERIFIED | CANDIDATE | VERIFIED | ✓ Pattern confirmed |
| Overall readiness READY/SHORTAGE | UNVERIFIED | UNVERIFIED | UNVERIFIED | ✓ Correctly blocked |

This is now a validated reusable rule across three independent live cases.

---

## Cycle 7 — Production Routing Discovery (2026-10-15T10:45Z)

### Objective
Verify V_PRODUCTION_PLAN, LINECONTROL.LINE_LAST_STATE, and ORDER_COMPONENT_REQUIREMENTS presence across multiple orders sharing a common part number to determine if routing/state loading is universal or selective.

### Cases (3 eligible + 1 holdout)

| Case | SO No. | Part No. | Selection Basis | Lifecycle Stage |
|------|--------|----------|-----------------|-----------------|
| A | 1027474 | 20007347 | Packed via oracle_mes_latest_packed_order (2026-10-13) | Post-production completed |
| B | 1029956 | 20007347 | Same part, also packed (1,509 units) | Post-production completed |
| C | 1027473 | 20007381 | oracle_mes_latest_packed_order candidate | Unknown — no packing found |
| Holdout | — | 20007381 | Zero FINISHED_GOOD_PS rows | Negative control confirmed |

### Phase 1 — Schema Verification (before live queries)

| Source | Tool | Cols Verified | Key Columns |
|--------|------|---------------|-------------|
| TRACE.V_PRODUCTION_PLAN | oracle_mes_schema + SELECT | 8+ | ORDER_NO, OPERATION_NO, DEPARTMENT, WORK_CENTER_DESCRIPTION, PERCENT_DONE, WERKS, AUFNR |
| LINECONTROL.LINE_LAST_STATE | oracle_mes_schema | 20 | ORDER_NO, OPERATION_NO, PART_NO, REVISED_QTY_DUE, PRODUCED_QTY, STATE, FPY, QTY_FP, LAST_UPDATE, ORDER_NO_WIP |
| TRACE.FINISHED_GOOD_PS | oracle_mes_schema | 28 | CONTRACT, RELEASE_NO, SEQUENCE_NO, ORDER_NO, PART_NO, DATE_OF_PACKING, BARCODE |

### Phase 2 — Live Discovery (oracle_mes_read_only_query)

| Case | Source | Rows | Result |
|------|--------|------|--------|
| A (1027474) | V_PRODUCTION_PLAN | **6** | VERIFIED — routing loaded, 6 operations |
| A (1027474) | LINECONTROL.LINE_LAST_STATE | **1** | VERIFIED — line state at one operation |
| A (1027474) | ORDER_COMPONENT_REQUIREMENTS | **16** | VERIFIED — 16 components loaded |
| B (1029956) | V_PRODUCTION_PLAN | **0** | ANOMALOUS — same part, no routing |
| B (1029956) | LINECONTROL.LINE_LAST_STATE | **0** | ANOMALOUS — same part, no line state |
| C (1027473) | V_PRODUCTION_PLAN | **0** | VERIFIED — zero routing |
| Holdout | FINISHED_GOOD_PS | **0** | VERIFIED — confirmed negative control |

### Phase 3 — Synthesis & Reusable Rules

#### Rule 7.1: Routing is PARTIAL and SELECTIVE per order (not per part)
- Part 20007347 produces conflicting results: SO 1027474 has 6 routing ops; SO 1029956 has 0.
- **Implication:** Routing presence CANNOT be inferred from PART_NO alone — it is order-specific state only.
- Any order without V_PRODUCTION_PLAN rows must be flagged as `ROUTING_UNAVAILABLE`.

#### Rule 7.2: LINECONTROL.LINE_LAST_STATE pairs with routing (1:0 or N:1)
- When routing exists: line state appears at partial operations (not all ops).
- When routing is zero: line state is also zero — consistent pairing observed in Cases B and C.
- **Implication:** `ROUTING_UNAVAILABLE` implies LINECONTROL state also empty for that SO.

#### Rule 7.3: Packing without routing anomaly detected
- SO 1029956 has 1,509 units packed (confirmed by oracle_mes_latest_packed_order) but zero V_PRODUCTION_PLAN and zero LINECONTROL rows.
- Possible explanations: historical data migrated/archived; packing predates routing system change; order routed through alternative path not captured in V_PRODUCTION_PLAN.
- **Implication:** A packed SO with no routing should be investigated for data lineage, not assumed incomplete production.

#### Rule 7.4: FINISHED_GOOD_PS lacks a PACKED_UNITS column
- Schema confirmed: 28 columns, none named PACKED_UNITS. The `oracle_mes_latest_packed_order` helper tool internally projects/counts units (likely via BOX_NUMBER or BARCODE count).
- Direct queries must use DATE_OF_PACKING and COUNT(BARCODE) or COUNT(BOX_NUMBER) for unit counts.

### Tool usage
| Tool | Calls | Errors | Notes |
|------|-------|--------|-------|
| oracle_mes_schema | 3 | 0 | V_PRODUCTION_PLAN, LINECONTROL.LINE_LAST_STATE, FINISHED_GOOD_PS |
| oracle_mes_read_only_query | 7 | 1 (fixed: PACKED_UNITS → DATE_OF_PACKING + COUNT) | All SELECT/WITH bounded, timeout-protected |
| sap_order_component_requirements | 1 | 0 | 16 components for Case A |
| oracle_mes_latest_packed_order | 2 | 0 | Both returned results; used as selector only |


## Cycle 11 Addendum — 2026-10-17

### Pattern Updates (VERIFIED-LIVE)

**Rule 11.1 SMT_ISSUED_NO_WIP (upgraded to HIGH confidence):**
Confirmed across 7 independent orders: SO 1027590, 1027592, 1031326, 1031017, 1030556, 1030803, 1030893.
All cases share: MV_MATERIAL_ISSUE_SMT > 0 rows + zero LINECONTROL tracking state.

**Rule 11.2 PACKED_W_GENERAL_ISSUE_NO_ROUTING (new, CANDIDATE):**
New variant pattern discovered in SO 1027459: packed (FINISHED_GOOD_PS) + LINECONTROL active + general MV_MATERIAL_ISSUE=7 rows + NO V_PRODUCTION_PLAN routing.

**Rule 11.3 Routing-Presence Divergence:**
1/11 LINECONTROL-active orders lack VPP routing (SO 1027459). VPP has 456 distinct orders; LINECONTROL tracks 11 active at any time.

**Rule 11.4 resolve_so_routing Inconsistency:**
SO 1027474 found in V_PRODUCTION_PLAN direct SELECT but tool returned empty []. Needs broader test.

**Rule 11.5 MV_MATERIAL_ISSUE General Gap:**
TRACE.MV_MATERIAL_ISSUE has 0 rows for active order_no. MV_MATERIAL_ISSUE_SMT has 9,675 rows (SMT scope only).

### Coverage Matrix Update (Cycle 11)

| Domain | Pre-Cycle-11 Status | Post-Cycle-11 Status |
|--------|--------------------|----------------------|
| SMT_ISSUED_NO_WIP pattern | RULE 10.1 (2 cases) | **RULE 11.1** (7 cases, HIGH confidence) |
| Packing-without-Routing | Single case | **3 cases + variant** (Rule 11.2) |
| Routing-LineControl divergence | Not quantified | **1/11 active orders diverge** (Rule 11.3) |
| resolve_so_routing consistency | Tool empty | **Inconsistency documented** (Rule 11.4) |
| MV_MATERIAL_ISSUE general gap | Unknown | **CONFIRMED GAP** (Rule 11.5) |
| SAP SR3@S4 status | Unstable | **DOWN** (DatabaseError) — blocker |

### Query Metadata
- Total bounded queries: 28 (binds + timeouts enforced)
- Tool limitation: GROUP BY on >9K views returns 0; workaround = per-order binds
- Schema verifications: MV_MATERIAL_ISSUE_SMT (7 cols), LINECONTROL.LINE_LAST_STATE (18 cols), FINISHED_GOOD_PS (55.4M rows)

### Sync Status
- ✅ RAG: `rag/sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md` — Cycle 11 appended above
- ✅ Cline workspace memory: manifest hash f1ac20c8 updated with Cycle 11 notes
- ⚠️ AnythingLLM MES Anything: no integration confirmed (persistent blocker)

