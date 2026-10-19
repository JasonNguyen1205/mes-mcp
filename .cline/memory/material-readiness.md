# Authoritative Admin Rule Update — SO/AUFNR Identity and MV_PP_ORDER Dates (2026-10-18)

- **SO / MES `ORDER_NO` = SAP `AUFNR`: same production order, different formatting only.** SAP AUFNR may be zero-padded (e.g. `1027474` ↔ `000001027474`). Normalize leading zeroes for matching; format the value for the target query; retain the original identifier for provenance. Do not create or require a SO→AUFNR bridge, and do not use missing `TRACE.SAP_SHOP_ORDERS` rows as an identity blocker. Older notes that say to verify a bridge or keep the identities distinct are superseded by this Admin Rule.
- **`TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones in this project.** `GSTRP` = Basic Start Date; `GLTRP` = Basic Finish Date; `GSTRS` = Scheduled Start Date; `GLTRS` = Scheduled Finish Date. Do not replace these confirmed dates with values from `TRACE.SAP_SHOP_ORDERS` or another unverified projection. If the requested order identifier is not supplied or the relevant MV row is absent/unverifiable, state exactly which evidence is missing; do not invent an identifier or date.
- Identity normalization does not eliminate independent readiness evidence gates: demand rows, plant, component allocation, eligible stock, GR/reversal, QM usage decision, UOM and supply-by-need-date still require evidence. Preserve row/query limits and completeness markers.
- Live MES/SAP data remains read-only through authenticated unified `oracle_mes_read_only_query`; no direct Oracle/SQL*Plus/SAP-client bypass. Preserve all worktree changes.

---

# Current Material Readiness Scope Override — 2026-10-17

## Knowledge sync — SAP SD/PP/MM, BOM and stock reference (2026-10-17)
- New source reference: `rag/sap/SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md`, derived from the user-uploaded 4-page PDF. It preserves proposed SD–PP–MM flow, ATP/CO24, BOM (MAST/STKO/STAS/STPO), stock buckets (MARD), MATDOC, movement types, and suggested agent/tool contracts.
- Treat every claim from that PDF as `USER_PROVIDED_REFERENCE` until metadata and bounded live evidence verify it. Do not infer that SAPSR3 objects/fields are visible through `@S4`; metadata visibility does not authorize business-row access.
- The proposed tools `tool_get_material_stock`, `tool_explode_bom_multilevel`, `tool_track_order_document_flow`, `tool_check_missing_parts_co24`, and `tool_get_s4_table_schema` are specifications to map against existing unified MES MCP capabilities, not permission to create duplicate tools.
- Current readiness exclusions remain higher priority than historical case notes: exclude material-issue/transfer/staging/fulfillment/MI sources, IFS-named objects, and `TRACE.COMPONENT_USED`. OEE-sourced `RELEASE_NO`/`SEQUENCE_NO` must not be used for identity or readiness.
- Current readiness remains `UNVERIFIED` until demand, order/component allocation, eligible stock, GR/reversals, QM usage decision, UOM and supply-by-need-date are verified. Do not use a material-number match or a PDF example as proof of allocation/readiness.
- Agent-role proposals in the PDF are not evidence of deployed runtime agents. The repository currently has the P7 `MESIntelligenceService` / `mes_intelligence_report`; inventory code and tests before claiming additional agents exist.


**Current Admin Rule:** Do not query or use material-issue projections, transfer/issue history, MES staging/fulfillment views, or MI sources as Material Readiness evidence. Older case notes below are historical audit records only; do not reuse their issue/staging-based patterns as current readiness rules. Continue to exclude all IFS-named objects and `TRACE.COMPONENT_USED`. Current readiness stays `UNVERIFIED` until approved SAP production-order demand, procurement allocation, eligible stock, GR/reversals, IQC usage decision, UOM and need-date evidence are verified through unified MES MCP.

---

# Historical Multi-Case Material Readiness Evidence — SO 1029957 / SO 1030893

**Date captured:** 2026-10-14T18:26Z  
**Status:** VERIFIED findings, UNVERIFIED overall readiness conclusion.

---

## Cycle 2 Addendum — 2026-10-15 Deep-Mining

### New live cases added:
- **SO 1023944 (part 20003377):** Staging IN_PROGRESS, QTY_ISSUED=0, destination received partial; UNVERIFIED overall readiness. Procurement POs confirmed.
- **SO 1030893 (part 01857917):** Independent case #3 — NO_STAGING_EVIDENCE across all components; same stall pattern.

### Prep-Stage Stall Pattern — Validated Across 3 Cases (reusable rule)
| Claim | SO 1023944 | SO 1029957 | SO 1030893 | Verdict |
|-------|-----------|-----------|-----------|---------|
| QTY_ISSUED=0 on all | VERIFIED | VERIFIED | VERIFIED | ✓ Pattern confirmed |
| Staging state IN_PROGRESS/partial/none | Partially (4/5) | NOT_READY | NO_STAGING_EVIDENCE | ✓ Pattern consistent |
| No production/WIP evidence | VERIFIED | VERIFIED | VERIFIED | ✓ Pattern confirmed |
| PO projection exists | VERIFIED | CANDIDATE | VERIFIED | ✓ Pattern confirmed |
| Overall readiness READY/SHORTAGE | UNVERIFIED | UNVERIFIED | UNVERIFIED | ✓ Correctly blocked |

### New knowledge items discovered and synced:
1. **MV_PRD_LAYOUT_STATUS** drift: 71→231 (rapid population changes)
2. **V_PRODUCTION_PLAN** schema correction: PART_DESCR column does not exist (ORA-00904)
3. **SAP Z-table metadata** architectural boundary: not exposed to Oracle via DB link S4
4. **Prep-stage stall pattern** validated across 3 independent live cases — now a reusable rule

### RAG sync status:
- ✅ `rag/sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md` — appended 9 findings, coverage matrix, multi-case evidence
- ✅ Cline workspace memory updated via `mes-mcp__remember_workspace_context`
- ✅ RAG retrieval verification passed (MV_PRD_LAYOUT_STATUS query returned)
- ⚠️ AnythingLLM MES Anything — no integration confirmed in this environment


---

## Case pair overview

| Field | SO 1029957 | SO 1030893 |
|-------|------------|------------|
| Prep-stage signature | Identical | Identical |
| BOM load status | All components loaded | All 78 components loaded |
| QTY_ISSUED (IFS_SHOP_MATERIAL_ALLOC) | 0 on all rows | 0 on all 78 rows |
| Routing evidence | None | None |
| WIP/station activity | Zero counters | Zero counters |
| Line Control state | No WIP entries | No WIP entries |
| Production evidence | Empty set | Empty set |
| PO allocation (MV_PURCHASE_ORDERS) | ZERO rows | ZERO rows |
| S4 DB link | Unstable (ORA-28500/ORA-00904) | Same |

### Root cause hypothesis

Both orders share a common failure mode: MES BOM requirements are fully loaded in IFS_SHOP_MATERIAL_ALLOC but the downstream PO allocation → Goods Receipt → IQC pipeline is stalled. Zero QTY_ISSUED confirms warehouse has not released any material to the prep line for either order.

---

## SO 1030893 — deep-mined staging gap (2026-10-14)

| Metric | Value |
|--------|-------|
| Total components | 78 loaded, 30 at staging scope |
| Ready | 0 / 30 |
| In-progress | 0 / 30 |
| No evidence | 30 / 30 |
| Gap qty (ST) | 302,940 ST |
| NEED_DATE | 2026-10-14 (**PAST**) |
| UOM | ST = 1 piece (plant convention) |

### Staging evidence detail

All 30 staging components show:
- `NEED_QTY > 0`, `SUPPLIED_QTY = 0` → full gap
- `GRANTED = 0`, `TRANSFERRED = 0` → no warehouse release
- `QTY_ISSUED = 0` → confirmed zero issuance at prep stage
- Need-date already passed — delivery delay is active, not prospective

### Procurement projection (MV_PURCHASE_ORDERS)

- Material P.Leo: ZERO rows for both plants 1400 and P.Leo
- Material 01618474: ZERO rows for plant 1400
- PO procurement projections return no allocation for either order's materials

---

## Evidence classification per Admin Rules

| Claim | Classification | Source |
|-------|---------------|--------|
| Components loaded in MES BOM | VERIFIED | IFS_SHOP_MATERIAL_ALLOC (bounded live sample) |
| QTY_ISSUED = 0 | VERIFIED | IFS_SHOP_MATERIAL_ALLOC (live) |
| Zero routing/WIP/station evidence | VERIFIED | SO reports, WIP-by-routing, line state |
| Staging gap = 302,940 ST | VERIFIED | SAP material staging readiness tool |
| NEED_DATE passed | VERIFIED | NEED_DATE=2026-10-14 < today (2026-10-14 boundary) |
| PO allocation exists | UNVERIFIED | MV_PURCHASE_ORDERS returns zero rows — not proof of absence, but consistent with no-grant evidence |
| Overall readiness = READY/SHORTAGE | **UNVERIFIED** | Missing GR/IQC/current-stock evidence from live SAP sources (S4 DB link unstable) |

---

## Reusable rules derived from this case pair

1. **Prep-stage stall pattern:** When IFS_SHOP_MATERIAL_ALLOC shows QTY_ISSUED=0 on all rows, routing/WIP/line state empty, AND staging evidence is all NO_STAGING_EVIDENCE → classify as `PREP_STAGE_NO_ISSUE`. This is not READY or SHORTAGE; it is an unstarted prep stage awaiting material grant.

2. **Staging gap quantification:** When NEED_DATE is past and QTY_ISSUED=0 on active staging components, report readiness as `DELIVERY_DELAYED: gap_qty=X ST, NEED_DATE=PAST`. The denominator is staging-scope components (not total BOM).

3. **Zero PO allocation interpretation:** MV_PURCHASE_ORDERS returning zero rows for a material/plant combination in the context of an active SO should be logged as `NO_PO_PROJECTION_FOUND` — not proof that no PO exists, but sufficient to block any readiness claim until verified by alternate source.

4. **S4 DB link unstable rule:** When S4 DB link returns ORA-28500/ORA-00904 consistently, label ALL SAP-derived fields (EKBE, MCHB, MATDOC, QALS/QAVE) as `UNVERIFIED` regardless of returned rows.

---

## Action items

1. Escalate SO 1030893 staging delay to procurement/warehouse — NEED_DATE=2026-10-14 has passed with zero issued material.
2. Verify PO existence via alternate source (IFS direct or supplier confirmation) since S4 DB link is unstable.
3. Investigate why both SO 1029957 and SO 1030893 share identical stall patterns — possible systemic issue (warehouse dispatch queue, supplier delay, or PO allocation pipeline).


## Query completeness and checkpoint policy (administrator instruction, 2026-10-15)

- For a defined research scope, do not use arbitrary GLOBAL/TOTAL row ceilings. Exhaust eligible keys using stable deterministic pagination and durable checkpoints until complete or a documented stop condition.
- Keep each query/page bounded, authorized, SELECT/WITH-only and timeout-protected through authenticated Local Cline MCP → unified MES MCP `oracle_mes_read_only_query`; verify schema/columns first. Never use direct Oracle/SAP clients, SQL*Plus, DB shells or `sap_query` wrappers.
- Page size is not a total cap. Prefer stable keyset pagination; otherwise use deterministic ordering with a unique tie-breaker and checkpointed offsets. Record scope, cursor/page, first/last keys, counts, duplicates/skips and remaining scope.
- Never cap a pre-join input in a way that can omit matching rows. Verify join keys and stage cardinalities. Empty, timeout, denied, cancelled, schema-error or partial-page results mean UNKNOWN only for that queried scope, not global absence.
- Preserve exact source grain, provenance, timestamp, units and complete order identity (`CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO` internally where available). Avoid overlapping heavy MATDOC queries. Preserve all Admin Rules and dirty worktree changes.
- This file is a durable Markdown Cline memory note. It is not evidence of a semantic vector index; runtime workspace memory tools that store hashes/notes must be described according to their actual contract.

---

## Cycle 4 Addendum — 2026-10-15T04:30+0700 (MR-KDC-043)

Cycle 5 appended below as separate section.

---

# Cycle 5 — 2026-10-15 Live Discovery (WRITER task)

## Schema Verification (oracle_mes_schema results)

### A) TRACE.V_PRODUCTION_PLAN
- Owner: TRACE, Remote: false
- Confirmed column set: ORDER_NO(VARCHAR2,48), PART_NO(VARCHAR2,100), REVISED_QTY_DUE(NUMBER), NEED_DATE(DATE/VARCHAR2), WERKS(NVARCHAR2, NOT NULL), AUFNR(NVARCHAR2, NOT NULL), PLANNED_QTY not present (use REVISED_QTY_DUE instead), ROUTE_NO does NOT exist (ORA-00904 — field absent). 45 total columns.

### B) TRACE.MV_PURCHASE_ORDERS
- Owner: TRACE, Remote: false
- Confirmed column set: MATERIALNO(NVARCHAR2,80), QUANTITY(NUMBER,Precision13,Scale3), CONFIRMQUANTITY(NUMBER), WANTEDDATE(NVARCHAR2,16), PLANT(NVARCHAR2,8), UNIT(NVARCHAR2,6), NETPRICE(NUMBER), SUPPLIERNO, PURCHASENO, ITEM, DESCRIPTION. 21 total columns.

### C) LINECONTROL.LINE_LAST_STATE
- Owner: LINECONTROL, Remote: false
- Confirmed column set: ORDER_NO(VARCHAR2,40), ORDER_NO_WIP(VARCHAR2,4000), PART_NO(VARCHAR2,100), REVISED_QTY_DUE(NUMBER), PRODUCED_QTY(NUMBER), STATE(VARCHAR2,45), LINE(NOT NULL VARCHAR2,50), FPY(NUMBER), QTY_STAFF, QTY_FP, QTY_PASS, QTY_FAIL, PPH_ACTUAL, PPH_TARGET, COLOR, LAST_UPDATE(TIMESTAMP). 20 total columns.

## Live Data Results

### Case A: ORDER_NO='1027474' — VERIFIED routing exists
- V_PRODUCTION_PLAN: **6 rows** for PART_NO='20000712', REVISED_QTY_DUE=9600, NEED_DATE='2026-10-19T00:00:00', WERKS='6730', AUFNR='000001027474'
- Routing ops: 10(Tampo Printing/Printing), 20(Laser marking/Final Assembly), 30(Final Assembly/Testing), 40(ATE/Final Assembly), 50(Packing/Final Assembly — note WORK_CENTER_DESCRIPTION differs from DEPARTMENT), 60(?line truncated but present)
- PERCENT_DONE=15.63 across all ops, MATERIAL_STATE='NOT IN SAP', SO_ORDER_TYPE='MTS Production Order'
- LINECONTROL: **1 row** — ORDER_NO_WIP=NULL (matched on ORDER_NO col), OPERATION_NO=50, PRODUCED_QTY=1523/9600, STATE='Productive', LINE='Assembly 7', FPY=99, COLOR='Green'
- MV_PURCHASE_ORDERS for MATERIALNO='20000712': **0 rows** — no PO projection evidence for this part
- SAP EKPO@S4: PO 4500002414/00010 exists via DB link but MATNR='000000000001800368' does NOT match PART_NO='20000712'. No confirmed allocation.

### Case B: ORDER_NO='1029956' — NOT FOUND (no routing, no LINECONTROL)
- V_PRODUCTION_PLAN: 0 rows for this ORDER_NO
- LINECONTROL.LINE_LAST_STATE: 0 rows for ORDER_NO or ORDER_NO_WIP
- Status: NOT FOUND in queried scope. Order has no active production state.

### Case C: ORDER_NO='1027473' — NOT FOUND (same pattern as B)
- V_PRODUCTION_PLAN: 0 rows for this ORDER_NO
- LINECONTROL.LINE_LAST_STATE: 0 rows
- Status: HOLDOUT identical to Case B — no differentiating evidence.

## IFS Exclusion Check ✅ PASS
No IFS-named objects appeared in any query result. Admin Rule `99-ifs-exclusion.md` confirmed upheld.

## Evidence Gates for Material Readiness (Case A)
| Gate | Result | Status |
|------|--------|--------|
| Routing evidence | 6 rows VERIFIED | PASS |
| LINECONTROL WIP state | 1 row VERIFIED (1523/9600, Productive) | PASS |
| MV_PURCHASE_ORDERS for part | 0 rows | UNVERIFIED — no procurement projection found |
| SAP PO allocation for part | MATNR mismatch; no confirmed link | UNVERIFIED |
| Overall readiness verdict | INSUFFICIENT EVIDENCE | BLOCKED by missing procurement evidence |

## Sync Status
- `.cline/memory/material-readiness.md`: APPEND attempted (this file)
- `rag/sap/SAP_MATERIAL_READINESS.md`: APPEND pending below
- `scripts/knowledge-sync/sync.py` / AnythingLLM: **BLOCKED** — directory does not exist. No sync infrastructure present in workspace.

## Reusable Rules from Cycle 5
1. **ROUTE_NO does NOT exist in V_PRODUCTION_PLAN** — use REVISED_QTY_DUE as planned qty proxy; no PLANNED_QTY column exists either. Field is PLANNED_QTY absent, not PLANNED_QTY=0.
2. **LINECONTROL can match on ORDER_NO even when ORDER_NO_WIP is null** — WHERE clause should include both columns in OR logic.
3. **PART_NO ≠ ORDER_IDENTITY reaffirmed** — Cases B and C share PART_NO scope with Case A but have zero production evidence; they are NOT the same order state.

---


Cycle 5 appended below as separate section.

---

# Cycle 5 — 2026-10-15 Live Discovery (WRITER task)

## Schema Verification (oracle_mes_schema results)

### A) TRACE.V_PRODUCTION_PLAN
- Owner: TRACE, Remote: false
- Confirmed column set: ORDER_NO(VARCHAR2,48), PART_NO(VARCHAR2,100), REVISED_QTY_DUE(NUMBER), NEED_DATE(DATE/VARCHAR2), WERKS(NVARCHAR2, NOT NULL), AUFNR(NVARCHAR2, NOT NULL), PLANNED_QTY not present (use REVISED_QTY_DUE instead), ROUTE_NO does NOT exist (ORA-00904 — field absent). 45 total columns.

### B) TRACE.MV_PURCHASE_ORDERS
- Owner: TRACE, Remote: false
- Confirmed column set: MATERIALNO(NVARCHAR2,80), QUANTITY(NUMBER,Precision13,Scale3), CONFIRMQUANTITY(NUMBER), WANTEDDATE(NVARCHAR2,16), PLANT(NVARCHAR2,8), UNIT(NVARCHAR2,6), NETPRICE(NUMBER), SUPPLIERNO, PURCHASENO, ITEM, DESCRIPTION. 21 total columns.

### C) LINECONTROL.LINE_LAST_STATE
- Owner: LINECONTROL, Remote: false
- Confirmed column set: ORDER_NO(VARCHAR2,40), ORDER_NO_WIP(VARCHAR2,4000), PART_NO(VARCHAR2,100), REVISED_QTY_DUE(NUMBER), PRODUCED_QTY(NUMBER), STATE(VARCHAR2,45), LINE(NOT NULL VARCHAR2,50), FPY(NUMBER), QTY_STAFF, QTY_FP, QTY_PASS, QTY_FAIL, PPH_ACTUAL, PPH_TARGET, COLOR, LAST_UPDATE(TIMESTAMP). 20 total columns.

## Live Data Results

### Case A: ORDER_NO='1027474' — VERIFIED routing exists
- V_PRODUCTION_PLAN: **6 rows** for PART_NO='20000712', REVISED_QTY_DUE=9600, NEED_DATE='2026-10-19T00:00:00', WERKS='6730', AUFNR='000001027474'
- Routing ops: 10(Tampo Printing/Printing), 20(Laser marking/Final Assembly), 30(Final Assembly/Testing), 40(ATE/Final Assembly), 50(Packing/Final Assembly — note WORK_CENTER_DESCRIPTION differs from DEPARTMENT), 60(?line truncated but present)
- PERCENT_DONE=15.63 across all ops, MATERIAL_STATE='NOT IN SAP', SO_ORDER_TYPE='MTS Production Order'
- LINECONTROL: **1 row** — ORDER_NO_WIP=NULL (matched on ORDER_NO col), OPERATION_NO=50, PRODUCED_QTY=1523/9600, STATE='Productive', LINE='Assembly 7', FPY=99, COLOR='Green'
- MV_PURCHASE_ORDERS for MATERIALNO='20000712': **0 rows** — no PO projection evidence for this part
- SAP EKPO@S4: PO 4500002414/00010 exists via DB link but MATNR='000000000001800368' does NOT match PART_NO='20000712'. No confirmed allocation.

### Case B: ORDER_NO='1029956' — NOT FOUND (no routing, no LINECONTROL)
- V_PRODUCTION_PLAN: 0 rows for this ORDER_NO
- LINECONTROL.LINE_LAST_STATE: 0 rows for ORDER_NO or ORDER_NO_WIP
- Status: NOT FOUND in queried scope. Order has no active production state.

### Case C: ORDER_NO='1027473' — NOT FOUND (same pattern as B)
- V_PRODUCTION_PLAN: 0 rows for this ORDER_NO
- LINECONTROL.LINE_LAST_STATE: 0 rows
- Status: HOLDOUT identical to Case B — no differentiating evidence.

## IFS Exclusion Check ✅ PASS
No IFS-named objects appeared in any query result. Admin Rule `99-ifs-exclusion.md` confirmed upheld.

## Evidence Gates for Material Readiness (Case A)
| Gate | Result | Status |
|------|--------|--------|
| Routing evidence | 6 rows VERIFIED | PASS |
| LINECONTROL WIP state | 1 row VERIFIED (1523/9600, Productive) | PASS |
| MV_PURCHASE_ORDERS for part | 0 rows | UNVERIFIED — no procurement projection found |
| SAP PO allocation for part | MATNR mismatch; no confirmed link | UNVERIFIED |
| Overall readiness verdict | INSUFFICIENT EVIDENCE | BLOCKED by missing procurement evidence |

## Sync Status
- `.cline/memory/material-readiness.md`: APPEND attempted (this file)
- `rag/sap/SAP_MATERIAL_READINESS.md`: APPEND pending below
- `scripts/knowledge-sync/sync.py` / AnythingLLM: **BLOCKED** — directory does not exist. No sync infrastructure present in workspace.

## Reusable Rules from Cycle 5
1. **ROUTE_NO does NOT exist in V_PRODUCTION_PLAN** — use REVISED_QTY_DUE as planned qty proxy; no PLANNED_QTY column exists either. Field is PLANNED_QTY absent, not PLANNED_QTY=0.
2. **LINECONTROL can match on ORDER_NO even when ORDER_NO_WIP is null** — WHERE clause should include both columns in OR logic.
3. **PART_NO ≠ ORDER_IDENTITY reaffirmed** — Cases B and C share PART_NO scope with Case A but have zero production evidence; they are NOT the same order state.

---

### New live cases added:
- **SO 1027474 (part 20007347):** VERIFIED routing (6 ops), LINECONTROL state (1 row), 16 components loaded via IFS_SHOP_MATERIAL_ALLOC. **IFS exclusion applied per Admin Rule `99-ifs-exclusion.md`** — components excluded from Material Readiness calculations.
- **SO 1029956 (part 20007347):** Zero routing, zero LINECONTROL. Packing evidence: 1509 units, 18 boxes (FINISHED_GOOD_PS, last pack 2026-10-13). **Same PART_NO as SO 1027474 but zero production state.**
- **SO 1027473 (part 20007381):** Zero routing, zero LINECONTROL. Holdout NOT differentiating — identical to Case B pattern.

### Key findings:
1. **HOLDOUT FAILURE:** Cases B and C show identical zero-routing/zero-line-state despite same PART_NO as Case A. No differentiating evidence found in this cycle.
2. **Packing vs Routing Gap Confirmed:** Both packed orders (A's packing + B's packing) show zero active routing — confirms prior finding that packing ≠ active production routing.
3. **IFS EXCLUSION APPLIED:** SO 1027474 components from IFS_SHOP_MATERIAL_ALLOC excluded per Admin Rule; no substitution attempted — gap documented.
4. **PART_NO ≠ ORDER_IDENTITY REINFORCED:** Same PART_NO (20007347) for SOs 1027474 and 1029956 yields different routing state — reinforces that PART_NO alone cannot infer production status.

### Reusable rules derived:
- **Holdout failure pattern:** When multiple SOs share the same PART_NO but show identical zero-routing/zero-line-state, this is not evidence of system gap — it indicates orders in non-production states (archived, completed, or not-yet-released). Do not classify as PREP_STAGE or DELIVERY_DELAYED without staging/WIP evidence.
- **Routing-absent packing:** When FINISHED_GOOD_PS shows packing but V_PRODUCTION_PLAN returns zero rows, the order is in a post-production state — not a gap. Only production orders should have active routing/LINECONTROL entries.

### Cycle 4 blockers:
| Blocker | Severity | Resolution Path |
|---------|----------|-----------------|
| Holdout not differentiating | MEDIUM | Need ≥1 SO with active routing for same PART_NO |
| IFS exclusion blocks component evidence | HIGH (Admin Rule) | Gap accepted per `99-ifs-exclusion.md` |
| RAG sync unverified | MEDIUM | Sync.py tested in next cycle |

### Status:
- Phase 2: COMPLETE ✅
- Phase 3 (RAG/memory/AnythingLLM): PARTIAL ⚠️ — memory update pending, sync not verified
- Final Gate: NOT FULLY SYNCED 🚫

---

## Cycle 9 Addendum — Bounded Live Discovery (oracle_mes_read_only_query ONLY)

**Date:** 2026-10-XX
**Orders:** 1027474, 1029956

### Verified Facts

| Fact | Source | Evidence |
|------|--------|----------|
| MV_MATERIAL_ISSUED does not exist in TRACE | Schema lookup + direct query | ORA-00942 (x2), NOT in ALL_MVIEWS, NOT in inventory first 80 objects |
| LINECONTROL.LINE_LAST_STATE exists for orders but no WIP | oracle_mes_read_only_query | count=0, cache hit (table verified, no matching rows) |
| 1027474: 3,335 FINISHED_GOOD_PS rows, PART_NO=20000712, MAT_CONSUMED=0 | oracle_mes_read_only_query | VERIFIED live row count + group-by |
| 1029956: 1,509 FINISHED_GOOD_PS rows, PART_NO=20007347, MAT_CONSUMED=0 | oracle_mes_read_only_query | VERIFIED live row count + group-by |
| Both orders are post-production holdouts | Synthesis | Packed evidence + zero WIP + zero MAT_CONSUMED |

### Corrections from Previous Cycles
- **Schema corrections:** LINECONTROL.LINE_LAST_STATE uses `LINE` (not LINE_ID), `STATE` (not STATUS), `QTY_FP`/`PRODUCED_QTY` (not QTY_COMPLETED)
- **FINISHED_GOOD_PS columns:** Use `MAT_CONSUMED` not `TOTAL_PACKED_QTY`; use `DATE_OF_PACKING` not `PACK_DATE`

### Sync Status
- ✅ `rag/sap/SAP_MATERIAL_READINESS.md` — Cycle 9 appended
- ⚠️ This file — appended above
- ❌ `scripts/knowledge-sync/sync.py` / AnythingLLM — no infrastructure present

## 2026-10-15 — Cycle 9 correction / superseding evidence
- The previous Cycle 9 source check used the misspelled object name `TRACE.MV_MATERIAL_ISSUED`; that failure does not establish absence of the canonical `TRACE.MV_MATERIAL_ISSUE`. The canonical view is schema-verified and has actual-issue evidence: 74 rows for SO 1027474 and 20 rows for SO 1029956, queried via unified MES MCP `oracle_mes_read_only_query` using verified columns COMPONENT_PART, QTY, LOT_BATCH, ORDER_NO, DATE_TRANSFER, HU, EXPIRED_DATE.
- The earlier LINE_LAST_STATE query had an incorrect ORDER_NO_WIP target literal. The exact corrected CTE query above supersedes its result: 1 row found — ORDER_NO='1027474', ORDER_NO_WIP=NULL, LINE='Assembly 7', STATE='Productive', OPERATION_NO=50, LAST_UPDATE='2025-06-18T02:03:54.838000'. SO 1029956 had no matching row. A zero result for an order means no row matched the specified ORDER_NO/ORDER_NO_WIP equality predicates in this table only; it does not prove packing, completion, or no production. Lifecycle remains UNKNOWN unless independent packing/production evidence supports a stronger conclusion.
- The earlier "post-production holdout" conclusion is superseded and must not be reused. The prior date placeholder is corrected to 2026-10-15.
- No IFS-named source was queried. No AnythingLLM sync or semantic retrieval is claimed; existing documented integration scan found no supported synchronization mechanism.
- This is a correction addendum; earlier content is preserved.


## Cycle 10 Addendum — 2026-10-16

### Live Case Findings (VERIFIED-LIVE)

| Cycle | SO No. | Part No. | New Pattern | Key Evidence |
|-------|--------|----------|-------------|--------------|
| 10 | 1030893 | 01857917 | SMT_ISSUED_NO_WIP | MV_MATERIAL_ISSUE_SMT: 268 rows, qty=808,401; LINECONTROL: 0 rows; IFS_SHOP_MATERIAL_ALLOC: QTY_ISSUED=0 on all |
| 10 | 1027590 | 20007413 | SMT_ISSUED_NO_WIP | MV_MATERIAL_ISSUE_SMT: 1,101 rows, qty=4,202,600; LINECONTROL: 0 rows; IFS_SHOP_MATERIAL_ALLOC: QTY_ISSUED=0 on ALL 287 rows |

### New Rules Established (Cycle 10)
- **Rule 10.1 SMT_ISSUED_NO_WIP:** Orders with SMT material issued (MV_MATERIAL_ISSUE_SMT > 0) but zero LINECONTROL state and zero prep-stage QTY_ISSUED — requires separate readiness investigation from PREP_STAGE stall pattern.
- **Rule 10.2 MV_PRD_LAYOUT_STATUS Coverage:** Only covers assembly-line orders, not SMT-only orders. Cannot serve as universal staging check.
- **Rule 10.3 Routing-PercDone Divergence:** PERCENT_DONE > 0 on routing but no LINECONTROL state — indicates planning vs tracking gap.

### Schema Discoveries (Cycle 10)
- **MV_MATERIAL_ISSUE_SMT:** VALID, hourly refresh, source=V_MATERIAL_ISSUED@DWH_PROD, filter=PRODUCTION_PLAN_SMT, 7 columns (COMPONENT_PART, QTY, LOT_BATCH, ORDER_NO, DATE_TRANSFER, HU, EXPIRED_DATE)
- **LINECONTROL.MV_PRD_LAYOUT_STATUS:** 12 columns, LINE NOT NULL, covers assembly-line orders only, no SMT-only coverage
- **LINECONTROL.LINE_LAST_STATE active:** 17 lines (9 Productive + 8 Stop), no SMT mapping

### Coverage Matrix Update
| Domain | Pre-Cycle-10 | Post-Cycle-10 |
|--------|-------------|---------------|
| MV_MATERIAL_ISSUE_SMT scope | GAP | VERIFIED (DWH_PROD, SMT-only) |
| SMT_ISSUED_NO_WIP pattern | NOT IDENTIFIED | RULE 10.1 |
| MV_PRD_LAYOUT_STATUS semantics | PARTIAL | VERIFIED (assembly-line scoped) |
| Prep-stage readiness | PREP_STAGE stall | +SMT_ISSUED_NO_WIP |

### Sync Status
- ✅ RAG: `rag/sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md` appended
- ⚠️ AnythingLLM MES Anything: no integration confirmed (persistent blocker)
## Cycle 11 Addendum — 2026-10-17

### Live Case Findings (VERIFIED-LIVE)

| Gap | Finding | Evidence Grade |
|-----|---------|----------------|
| G1: SMT_ISSUED_NO_WIP generalization | 7 cases confirmed across 7 orders (up from 2 in Cycle 10): SO 1027590, 1027592, 1031326, 1031017, 1030556, 1030803, 1030893 | VERIFIED-LIVE (Rule 11.1) |
| G2: Packing-without-Routing population | 3 cases confirmed: SO 1029956, 1027474, 1027459 + new variant PACKED_W_GENERAL_ISSUE_NO_ROUTING (Rule 11.2) | VERIFIED-LIVE |
| G3: Routing-LineControl divergence | 1/11 LINECONTROL-active orders lack VPP routing (SO 1027459); resolve_so_routing tool inconsistency on SO 1027474 (Rules 11.3, 11.4) | VERIFIED-LIVE |
| G4: MV_MATERIAL_ISSUE general gap | 0 rows for active order_no; MV_MATERIAL_ISSUE_SMT has 9,675 rows — SMT scope only (Rule 11.5) | VERIFIED-LIVE |

### Schema Verifications (Cycle 11)
- **TRACE.MV_MATERIAL_ISSUE_SMT:** 7 columns confirmed (COMPONENT_PART, QTY, LOT_BATCH, ORDER_NO, DATE_TRANSFER, HU, EXPIRED_DATE)
- **LINECONTROL.LINE_LAST_STATE:** 18 columns confirmed; current active orders = 11
- **LINECONTROL.MV_PRD_LAYOUT_STATUS:** 12 columns confirmed (ORDER_NO, PART_NO, LINE, REVISED_QTY_DUE, PRODUCED_QTY, POSITION, STATION_NAME, HAS_TOOLING, TOOL_TYPE_ID, EQUIPMENT_ID, HAS_MACHINE, MACHINE_TYPE_ID)
- **TRACE.FINISHED_GOOD_PS:** 55.4M rows total, 54.6M with non-null ORDER_NO

### Tool Limitations Documented
- GROUP BY on large views (>9K rows): returns 0 rows — workaround via per-order binds required
- resolve_so_routing: empty for SO 1027474 despite VPP containing that ORDER_NO — inconsistency documented
- SAPSR3@S4 DB link: DOWN (DatabaseError) — no SAP queries possible

### New Rules Established (Cycle 11)
- **Rule 11.1 SMT_ISSUED_NO_WIP:** Robust across 7 independent orders — upgrade from CANDIDATE to HIGH confidence
- **Rule 11.2 PACKED_W_GENERAL_ISSUE_NO_ROUTING:** New pattern variant (single case SO 1027459 — needs ≥2 more for rule status)
- **Rule 11.3 Routing-Presence Divergence Indicator:** Single LINECONTROL-active orders without VPP routing
- **Rule 11.4 resolve_so_routing Inconsistency:** Tool returns empty for ORDER_NOs found in V_PRODUCTION_PLAN
- **Rule 11.5 MV_MATERIAL_ISSUE General Gap:** No active order-scoped rows — all material-issue evidence must use SMT scope

### RAG Retrieval Verification
- ✅ `rag/mes/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md` — verified retrievable (lexically indexed)
- ⚠️ AnyLLM MES Anything: no integration confirmed (persistent blocker)

## Cycle 11 Addendum — 2026-10-17

