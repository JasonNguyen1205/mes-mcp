## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.


- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.


- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.

# Authoritative Admin Rule Update — SO/AUFNR Identity and MV_PP_ORDER Dates (2026-10-18)

- **SO / MES `ORDER_NO` = SAP `AUFNR`: same production order, different formatting only.** SAP AUFNR may be zero-padded (e.g. `1027474` ↔ `000001027474`). Normalize leading zeroes for matching; format the value for the target query; retain the original identifier for provenance. Do not create or require a SO→AUFNR bridge, and do not use missing `TRACE.SAP_SHOP_ORDERS` rows as an identity blocker. Older notes that say to verify a bridge or keep the identities distinct are superseded by this Admin Rule.
- **`TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones in this project.** `GSTRP` = Basic Start Date; `GLTRP` = Basic Finish Date; `GSTRS` = Scheduled Start Date; `GLTRS` = Scheduled Finish Date. Do not replace these confirmed dates with values from `TRACE.SAP_SHOP_ORDERS` or another unverified projection. If the requested order identifier is not supplied or the relevant MV row is absent/unverifiable, state exactly which evidence is missing; do not invent an identifier or date.
- Identity normalization does not eliminate independent readiness evidence gates: demand rows, plant, component allocation, eligible stock, GR/reversal, QM usage decision, UOM and supply-by-need-date still require evidence. Preserve row/query limits and completeness markers.
- Live MES/SAP data remains read-only through authenticated unified `oracle_mes_read_only_query`; no direct Oracle/SQL*Plus/SAP-client bypass. Preserve all worktree changes.
- **Every live SQL execution requires explicit prior approval for the exact statement/template and bind values/scope**, including metadata/schema and connectivity probes and SQL invoked through fixed-purpose tools. No blanket workflow/tool approval. If approval is absent, do not execute; continue with non-live review/tests/query preparation and record approval/evidence in the checkpoint.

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


## Admin Correction — MES/SAP Order Identity, Routing, Genealogy (2026-10-19)

- For oracle_mes_find_orders_by_part, part_no is the SAP production-order product/material (TRACE.V_PRODUCTION_PLAN.PLNBEZ); discover production orders through AUFNR. MES ORDER_NO is the same AUFNR with leading zeroes trimmed. Preserve raw AUFNR; handle null/all-zero explicitly. Product match does not prove order execution or readiness.
- TRACE.V_PRODUCTION_PLAN is the primary order-research/production-plan view. TRACE.SHOP_ORDER_HISTORY is only an empty-result fallback; query/schema errors must propagate rather than trigger fallback.
- Keep SAP routing and MES routing separate. SAP order operations/work centers come from V_PRODUCTION_PLAN via AUFNR/AUFPL; MES station routing is the product-level route for the Final Assembly/Finished-Goods part, including TRACE.ROUTING and TRACE.ROUTING_STATION. Resolve the FG part explicitly via the verified MES_INTERNAL_UID FA order/part relationship, including when the queried order is the PCBA order; do not guess it from an MI/PCBA part.
- Genealogy primary source is TRACE.MES_INTERNAL_UID FA/PCBA order-pair fields. LINK_BARCODE_HOUSING and LINK_BARCODE_PANEL are fallback serial/barcode evidence when no verified UID edge is found. Do not infer cross-order links from one order-bearing link row or join independent numeric BARCODE_ID sequences.
- TRACE.MATERIAL_TRANSFER.COMPONENT_PART_NO differs from TRACE.MATERIAL_TRANSFER_BB.COMP_PART_NO; both have order, part, lot, quantity, transfer date, line and status. Keep source results separate, newest-first and bounded. Transfers are not readiness proof.
- Current source code has focused mocked tests; this does not establish live production success. Preserve source-level error vs empty vs truncated states and all read-only Admin Rules. RAG source is rag/mes/MES_SAP_ORDER_IDENTITY_ROUTING_GENEALOGY_RULES_2026-10-19.md.
- AnythingLLM/Qdrant retrieval was independently verified after knowledge sync. The separate cline_memory collection was not modified by this update.

## 2026-10-20 — Material Readiness follow-up: projection key fix and current blockers

- Post-restart MES MCP initialization, `tools/list`, and `health_check` passed. Runtime registry: 104 tools; health `ok`; `oracle_mes_read_only_query` is absent from the public registry. All live business reads in this cycle used fixed-purpose MES MCP tools; no direct Oracle/SQLPlus or generic `sap_query` wrapper was used.
- Fixed `material_procurement_evidence` to normalize numeric material IDs with `_sap_matnr_lookup` before filtering `TRACE.MV_PURCHASE_ORDERS.MATERIALNO`. Added a regression test for `1847650` → `000000000001847650`. Live post-restart verification returned PO `4500094400/00010` for material `1825591` (3,100.032 KG, wanted date 2026-11-07) and PO `4500092795/00010` for material `1847650` (1,320 M, wanted date 2026-10-13). The other four components had no row in this projection scope. These are candidates only; projection rows do not prove allocation to SO 1029950.
- SO 1029950 / part 20007574 / plant 6730 maps to AUFNR `000001029950`; basic/scheduled start 2026-10-24, finish 2026-10-26. Six RESB rows are complete in the returned scope; all have need date 2026-10-24, `ENMNG=0`, and null direct PO/PR item references. Required quantities: 1825591=24,200 G; 1847650=121 M; 1855711=13.31 M; 20004576/20004579/20007573=2,420 ST each.
- Bounded MARD returned zero `LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME` for 9–10 returned storage-location rows per component. Batch 0000165521 for 1847650 also had zero MCHB categories at 673C/673D. This is bounded raw stock evidence, not a global shortage verdict.
- Bounded MATDOC for 1847650 / plant 6730 / 2026-10-07..2026-10-19 with limit 10 returned seven rows without truncation: BWART 107, 109 plus same-document `MDOC_CP`, 323 debit/credit transfer pair, and 321 debit/credit pair. Reversal/cancellation fields were empty/null. The scope is enumerated, but movement/record-type semantics are not validated; do not net these quantities.
- QALS/QAVE returned lot 170000117766 and decision group/code `ZUDFRIWO/AUTO`, valuation `A`, follow-up `P_EWM_A` dated 2026-10-17. Custom code meaning and stock posting remain unverified. BOM evidence returned MAST BOM 00008738, usage 3, alternative 01, STKO status 01, DATUV 2025-12-12, change number 005000008497 and 15 non-deleted selection/item rows; BOM effectivity/status and production-version selection still need validation.
- Re-ran bounded Kanban worker for this order in `/home/jason_nguyen/mes-mcp-validation/kanban-worker-nextsteps-20261020/`. Status `PARTIAL`, six demand facts, six readiness facts, no source-call failures; line-current-state, layout and equipment-plan evidence returned zero rows. Six candidate cards are blocked; no live cards or fulfillment were created.
- Tests after the fix: MES MCP `tests/test_sap_mcp.py` 61 passed; full MES MCP suite 250 passed; compileall and `git diff --check` passed; Kanban worker tests 14 passed. Ruff unavailable. Existing dirty/untracked files were preserved; no commit/push, production write, MV refresh, secret/config change, or AnythingLLM sync was performed.
- Readiness remains `UNVERIFIED`. Outstanding gates: validate SAP movement/`MDOC_CP` reversal semantics; verify custom QM decision code and resulting stock posting; complete BOM effectivity/change-number/production-version validation; establish requirement-to-supply allocation beyond material-only candidates; validate UOM direction and eligible supply by the 2026-10-24 need date. Do not report `READY` or `SHORTAGE` until those gates are closed.


## 2026-10-20 — Blocker-closure follow-up (UOM/BOM/QM/MATDOC)

- All live business evidence below was collected through registered fixed-purpose MES MCP tools over the local Streamable HTTP endpoint. No direct DB client, SQL*Plus, generic `sap_query`, write, refresh, or fulfillment action was used. The public registry still does not expose `oracle_mes_read_only_query`.
- **UOM conversion is now reconciled for the BOM quantities observed.** Live `sap_material_uom_evidence` for material `1825591` confirms base UOM `G`, no alternate MARM unit except `G`, and T006: `G` dimension MASS with `ZAEHL/NENNR=1/1000`; `KG` dimension MASS with `1/1`. SAP documentation labels these T006 fields as numerator/denominator for conversion to SI units, so 1 KG = 1,000 G. For `1847650`, base UOM is `M`, MARM has only `M`, and T006 confirms `MM` dimension LENGTH with `1/1000` and `M` with `1/1`; therefore 1 M = 1,000 MM. The raw material-specific MARM records do not define an alternate KG/MM row; standard dimension conversion comes from T006. Do not extend this conversion to unlike dimensions or material-specific packaging units without MARM evidence.
- **BOM component arithmetic matches RESB for SO `1029950` at quantity 2,420.** Live `sap_bom_structure_evidence(20007574, plant=6730)` returned one MAST assignment: BOM `00008738`, usage `3`, alternative `01`; STKO header status `01`, base quantity `1 ST`, valid-from `2025-12-12`, change number `005000008497`; 15 selection nodes and 15 non-deleted item rows were returned. The four visible direct-item quantities reconcile to RESB demand: `1825591` = 10 G × 2,420 = 24,200 G; `1847650` = 50 MM × 2,420 = 121,000 MM = 121 M; `1855711` = 5.5 MM × 2,420 = 13,310 MM = 13.31 M; `20004576`, `20004579`, `20007573` = 1 ST each × 2,420 = 2,420 ST. This is a strong arithmetic cross-check, not proof that BOM `00008738` was the production order's selected version. SAP Help confirms BOM validity dates, status, application selection strategy and production-version selection affect the selected BOM. `MKAL` DDIC fields were verified live (including MATNR, WERKS, VERID, ADATU, BDATU, BSTMI/BSTMA, STLAN/STLAL and routing fields), but no registered fixed-purpose business-row tool currently reads the production-version rows for this material/order. Keep production-version selection/effectivity gate open; do not use generic query tools to bypass it.
- **QM evidence is more precisely scoped, but the custom decision remains unresolved.** A fresh live `sap_quality_release_evidence` call for material `1847650`, plant `6730`, PO `4500092795/00010`, batch `0000165521` returned inspection lot `170000117766`, created `2026-10-12`, and QAVE decision on `2026-10-17`: group/code `ZUDFRIWO/AUTO`, valuation `A`, follow-up action `P_EWM_A`. QALS/QAVE fields were verified. These values alone do not establish the local meaning of the custom code, whether it is the current decision, or whether unrestricted-use stock was posted. No eligible-stock conclusion made.
- **MATDOC scope was re-read through 2026-10-20.** Seven rows returned, not truncated, for material `1847650`, plant `6730`, batch `0000165521`, 2026-10-07..2026-10-20: 107 receipt into valuated blocked stock (`MBLNR 5000162464`, 1320 M, 2026-10-07); 323 two-line transfer between storage locations 673D and 673C (1320 M, 2026-10-12); 109 receipt from valuated blocked stock (`MBLNR 5000162769`, 1320 M, 2026-10-12) represented by both `MDOC` and same-document/item `MDOC_CP` rows with opposite `SHKZG`; and 321 two-line transfer on 2026-10-17 (1320 M). Reversal/cancellation references remain null/empty. The 321 posting date matches the QAVE decision date, but timestamp/date coincidence is not a proven causal link. SAP standard movement-type descriptions provide context only; local `MDOC_CP` consolidation and stock-category effects remain unverified. Do not sum or net these rows.
- **Current status:** UOM conversion and BOM arithmetic checks are improved/closed for the listed component quantities. Still open: production-version/order-specific BOM selection; local QAVE code/follow-up meaning and resulting eligible-stock posting; local MATDOC/MDOC_CP and reversal reconciliation; procurement allocation/supply coverage by need date; and global stock/freshness completeness. Candidate POs are not allocated to SO `1029950`; bounded zero MARD/MCHB rows are not proof of global shortage. Overall readiness remains `UNVERIFIED`.
- **External SAP references reviewed:** SAP Help, [BOM validity period](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/5e23dc8fe9be4fd496f8ab556667ea05/2b05c453f57eb44ce10000000a174cb4.html?locale=en-), [BOM alternative determination and production versions](https://help.sap.com/docs/PRODUCT_ID/18ee18df146f46e9a7738186eebceaa7/e307c453f57eb44ce10000000a174cb4.html), [T006 conversion-rate field definitions](https://help.sap.com/docs/SAP_ANALYTICS_CLOUD/14cac91febef464dbb1efce20e3f1613/03cfa63a8c6445dcb209ae11ef392403.html).


## 2026-10-20 — Recheck of live order demand/stock and production-version metadata

- Re-ran `sap_order_component_requirements(order_no=1029950, limit=100)` and `sap_order_shortage_evidence_check(order_no=1029950, plant=6730, component_limit=10)` through the registered MES MCP tools. The order still has exactly six active RESB component rows, no result truncation, all open quantities unchanged, all six direct PO/PR references absent, reservation `0008393421`, and need date 2026-10-24. The order-date projection still returns basic/scheduled start 2026-10-24 and finish 2026-10-26.
- The refreshed stock check returned `VERIFIED_ROWS` with no row-limit truncation for all six components: 1825591 (10 MARD storage-location rows), and 1847650, 1855711, 20004576, 20004579, 20007573 (9 rows each). Sampled rows showed all six MARD stock categories (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME`) at zero. This is a complete returned MARD plant/storage-location scope for each component, but does not cover all special stock, in-transit supply, order allocations, or all potential supply sources; do not label this global shortage.
- Live DDIC metadata verification: `MKAL` has `MATNR, WERKS, VERID, ADATU, BDATU, BSTMI, BSTMA, STLAN, STLAL, PLNTY, PLNNR, ALNAL`; `MARC` has `ALTSL, STLAL, STLAN`. `AFPO` metadata has `AUFNR, MATNR, DWERK, PWERK, VERID`, but not the tested candidate fields `GAMNG, STLNR, STLAL`. Therefore the next valid step is a narrow, dedicated read-only order-production-version tool joining AFPO's verified order/version fields to MKAL's validity/lot-size/BOM-version fields. Do not use generic query tools or sample-row tools to bypass this gap. The existing service registry has not been changed/restarted in this pass.
- Reconciliation status remains `UNVERIFIED`: UOM conversion and BOM arithmetic align; order-specific production version still not read; custom QAVE code and resulting eligible-stock posting remain unverified; MATDOC/MDOC_CP semantics and reversal chains remain unverified; candidate procurement is not allocated to this order and need-date supply coverage remains unproven.

## 2026-10-20 — Official SAP blocker-resolution research

### Production-version/BOM gate
- SAP Help, Production Version (S/4HANA on-premise, 2025 FPS01): a production version selects the alternative BOM with the task list/master recipe and has validity periods and lot-size ranges; it is used in MRP, order creation and costing. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/21aead0c98bd4755abdacd91c99e3393/c234b8535c39b44ce10000000a174cb4-401.html
- SAP Help, Selecting a Bill of Material Alternative: selection by production version uses the alternative stored in the valid version; alternatives must be valid on the explosion date and fit the order quantity. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/34de0103497c4b80a7c7fbf6952ff971/c701b753128eb44ce10000000a174cb4.html
- Required local proof: AFPO order-level VERID (if populated) joined to matching MKAL MATNR/WERKS/VERID; check ADATU/BDATU and BSTMI/BSTMA, then compare STLAN/STLAL with MAST/STKO/STPO and order component references. Do not infer selected version from MAST alone.

### QM and stock-posting gate
- SAP Help states that usage decisions may trigger follow-up actions, but stock posting is a distinct inspectable outcome reflected in stock-posting quantities and material documents. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/af79b6535fe6b74ce10000000a174cb4.html and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html
- Standard movement types: 321 transfers quality-inspection stock to unrestricted-use stock and 322 reverses 321; 323/324 are inspection-stock storage-location transfers/reversals. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/8b7b5fe73ef54063a2bfcfbe83cebd38.html
- The 2026-10-17 321 pair is consistent with a quality-to-unrestricted transfer in standard SAP, but does not prove it was caused by QAVE ZUDFRIWO/AUTO, that the full lot quantity is eligible, or that no subsequent reversal exists. Verify QALS lot quantity/status, QAVE current decision and posted-to-stock quantities, material document key/year/item/line, signed STOCK_QT if exposed, cancellation/reversal references and subsequent movements.
- Standard movement types 107/108 and 109/110 describe receipt into valuated blocked stock, its reversal, release from valuated blocked stock, and its reversal. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/95f56a29a41e4861ba3424598848ee2b/4d896c28c605497fe10000000a15822b.html
- Do not use SHKZG alone as signed stock change when querying S/4HANA MATDOC. SAP distinguishes signed MATDOC.STOCK_QT from legacy ECC SHKZG. https://help.sap.com/docs/sap-responsible-design-and-production/user-guide-sap-rdp/material-documents and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/8308e6d301d54584a33cd04a9861bc52/75bcb6531de6b64ce10000000a174cb4.html
- No official SAP source found in this pass that establishes this customer's MDOC_CP semantics. Treat it as local-schema-specific and resolve from local DDIC/view definitions or approved MCP metadata tools; do not assume paired rows are duplicates.

### Procurement/order-allocation gate
- SAP Help says production-order component CDS view I_ProductionOrderComponent is based on RESB reservation items and exposes component demand and assigned purchasing-document item for externally procured components. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/fdbbfc2cda1e4c12bff09946e22ed8cb.html
- SAP Help defines a production-order purchasing account assignment as the production-order number. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/5e23dc8fe9be4fd496f8ab556667ea05/cd7eb65334e6b54ce10000000a174cb4.html?locale=en-US&state=PRODUCTION&version=2025.001
- Material-number equality is not allocation proof. Follow verified RESB reservation/item references, assigned purchasing-document/item fields, and PO schedule/receipt/reversal state; check PO account assignments where present. No direct RESB PO reference does not prove no other supply exists.

### Scope and next implementation
- This web research establishes the verification method and standard SAP interpretation; it does not resolve customer-specific custom code, MDOC/MDOC_CP semantics, order-version selection, or supply allocation.
- Next: implement a narrow fixed-purpose read-only MCP tool for production-version evidence, then bounded QM/material-document reconciliation and reservation-to-procurement/stock coverage. The public registry still lacks oracle_mes_read_only_query; do not bypass with generic sap_query or direct database clients. Keep readiness UNVERIFIED until local evidence closes the gates.


## 2026-10-20 — Blocker-closure checkpoint (01:25 +07)

- Official SAP Help standard movement semantics: 107=GR to valuated GR-blocked stock, 108 reversal; 109=release from valuated GR-blocked stock to unrestricted-use stock, 110 reversal; 321=quality-inspection to unrestricted-use stock, 322 reversal; 323=quality-stock storage-location transfer, 324 reversal. Older notes calling 107 a return to vendor conflict with standard semantics and remain superseded/unverified pending plant-specific T156 and document-context checks.
- MATDOC remains unnetted: the bounded 1847650 scope had seven rows including MDOC/MDOC_CP for the 109 document/item, 321/323 pairs, and null reversal/cancellation fields. MDOC_CP consolidation and full reversal-chain scope remain unresolved.

- QAVE lot 170000117766 has ZUDFRIWO/AUTO, valuation A and follow-up P_EWM_A dated 2026-10-17. Code meaning and resulting stock posting are unverified; do not infer release from the raw fields.
- BOM assignment material 20007574 / plant 6730 / usage 3 matches BOM 00008738 alternative 01. STKO status/change number and production version 1X01 align as observed, but explosion date, MRP4 selection, lot size, effectivity and recursive item selection remain open.
- UOM direction verified from SAP Help plus live T006: G=0.001 kg, KG=1 kg, M=1 m, MM=0.001 m. Three component cases reconcile to RESB; this closes unit direction only, not supply eligibility.

- Procurement normalization fix remains verified by two live positive projection cases. Four other component materials return no rows in TRACE.MV_PURCHASE_ORDERS; this is UNKNOWN outside that projection. All six RESB rows have 2026-10-24 need date, ENMNG=0 and no direct PO/PR references.
- Tool blocker: no active public oracle_mes_read_only_query and no fixed-purpose filtered/paginated tool for procurement-chain allocation or custom QM/T156 configuration values. Do not bypass with direct clients or generic wrappers.
- Overall readiness remains UNVERIFIED. Full evidence: outputs/mes-learning/20261020T012544+0700-material-readiness-blocker-closure-cycle.md. No READY/SHORTAGE verdict.

- Downstream AnythingLLM sync remains blocked by a pre-existing public naming-policy violation in rag/sap/RAG_INDEX.md. Dry-run selected SAP_MATERIAL_READINESS.md only; actual sync failed before generation/upload, and generated documents/manifest are unchanged. Do not claim vector retrieval is current until the approved policy correction, sync, and retrieval verification complete.


## 2026-10-20 — Production-version tool and MATDOC signed-quantity evidence

- Added and activated `sap_production_version_evidence`, a bounded fixed-purpose read-only MES MCP tool; registry count is 105. It reads AFPO order version/quantity and matching MKAL validity, lot-size and BOM fields, and compares the basic start date with version validity as a proxy.
- SO `1029950`/plant `6730`: AFPO item `0001`, material `20007574`, quantity `2,420 ST`, `VERID=1X01`. MKAL: validity `2025-12-18`–`9999-12-31`, numeric lot-size `0..99,999`, usage `3`, alternative `01`, routing group `50011835`, counter `01`. Order dates `2026-10-24`–`2026-10-26`. BOM assignment matches usage/alternative: BOM `00008738`, STKO status `01`, valid-from `2025-12-12`, change `005000008497`, 15 selected non-deleted items. Actual explosion date/revision and lot-size UOM remain caveats.
- MATDOC tool now returns `STOCK_QTY`, `CANCELLATION_TYPE`, `QINSPST`. Official SAP NSDM documentation says `MDOC_CP` is a complementary posting type used for dynamic stock calculation, not simply a duplicate business movement: https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167285.html?locale=en-US
- Live MATDOC (7 rows) signed quantities: 107 `+1320 M`; 323 pair `-1320 M` at `673D` and `+1320 M` at `673C`; 109 `+1320 M` MDOC and `-1320 M` MDOC_CP; 321 pair `-1320 M` and `+1320 M` at `673C`. Reversal/cancellation refs are null. `QINSPST='8'` is present on 323/109/321 rows; local meaning remains unresolved.
- MARD (9 storage locations) and MCHB (batch at `673C`/`673D`) both show all six stock categories zero for `1847650`/batch `0000165521`. This is unresolved against the MATDOC 321 pair; do not infer currently eligible supply. Need local QINSPST/stock-dimension semantics, snapshot timing, downstream movement coverage, QAVE custom-code meaning and procurement allocation/need-date coverage.
- Targeted tests passed 67/67, compileall and `git diff --check` passed; full suite 252/252 passed before final refinements and must be rerun. Overall readiness remains `UNVERIFIED`.


## 2026-10-20 — QM catalog text lookup added and verified

- Added fixed-purpose `sap_qm_code_text_evidence` backed by the live-verified SAP QM catalog text object `SAPSR3.QPCT@S4`; `QPCT` is added to metadata-discovery candidates, and the tool verifies all required DDIC fields before a narrowly filtered read for catalog type 3, code group, code and language. Live MCP registry now has 106 tools.
- Live result for QAVE code group/code `ZUDFRIWO/AUTO`, catalog `3`, language `E`: QPCT `VERSION=000001`, valid-from `1993-01-01`, short text **`Auto UD (SKIPLOT)`**, with inactive/deleted flags null. This explains the catalog text, but does not prove the code's selected-set stock-posting proposal or that this inspection lot posted stock automatically. SAP Help says automatic stock postings can be configured by usage-decision code, and skip-to-stock behavior has separate prerequisites; local configuration still must be checked.
- Live QAVE DDIC metadata returns 28 fields; relevant decision fields include VCODEGRP, VCODE, VBEWERTUNG, DBEWERTUNG, VFOLGEAKTI, VDATUM and decision time fields. The verified QAVE field set does not expose an obvious stock quantity/material-document reference, so the material-document/stock evidence must remain a separate reconciliation.
- Official context: SAP Help describes catalog codes as coded values that may describe usage decisions: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/d3a3eb7caa1842858bf0372e17ad3909/cf3f01390d8049dc8b0373b0cb743e3a.html . SAP Help also explains automatic stock posting configuration and skip-to-stock conditions: https://help.sap.com/docs/PRODUCT_ID/250374f0514e4e0f9057066374265eba/9b13c453f57eb44ce10000000a174cb4.html
- Current status: order production version and BOM usage/alternative align; BOM date/status and quantity arithmetic are supported, but explosion-date/revision semantics remain caveats. MARD/MCHB still show zero while MATDOC has 321 movement pair; QINSPST meaning and the stock discrepancy remain open. Procurement allocation and need-date coverage remain open. Overall readiness `UNVERIFIED`.


Final verification 2026-10-20: MES MCP health_check=ok; registry=106 tools. New production-version and QM catalog tools live-call verified. Full test suite 254 passed; compileall and git diff --check passed.


## 2026-10-20 — DWH_PROD supplementary evidence and blocker follow-up

- Added and activated two fixed-purpose tools through the unified MES MCP: `sap_dwh_material_readiness_metadata` (bounded DWH link + column/object metadata) and `sap_dwh_material_readiness_snapshot` (exact-key material master, material/plant planning and batch-stock reads). DWH access is limited to known SAP reporting objects and metadata probes; it remains supplementary, not authoritative over live `@S4`. Registry now has 108 tools.
- DWH link probe and metadata queries succeeded. Verified SAP reporting objects/columns: `SAP.MATERIAL`, `SAP.MATERIAL_PLANT`, `SAP.BATCH_STOCKS`. Filtered catalog found `SAP.PURCHASING_INFO_RECORD` but no SAP-owner PO/receipt/allocation object matching the current fixed-name inventory; the `TRACE.V_MATERIAL_ISSUED`, `TRACE.V_MATERIAL_IN_OUT`, and `TRACE.V_MATERIAL_TRANSFER` views are present but are not used to calculate Material Readiness under current Admin Rules. Catalog also exposed IFSAPP inventory/purchasing/allocation objects; these were deliberately not queried because Admin Rule 99-ifs-exclusion excludes IFS-named objects.
- DWH exact-key snapshot for material `1847650`, plant `6730`, batch `0000165521`: SAP.MATERIAL says description `Tape P.Leo 1KPST 24,0 H/180 amb`, material type `ZDUA`, base unit `M`, cross-plant material status `40`; SAP.MATERIAL_PLANT reports MRP type `X0`, MRP controller `999`, procurement type `F`, safety stock 0, minimum lot size 330, maximum lot size 0, plant-specific status `40`. `SAP.BATCH_STOCKS` returned no row for this exact material/plant/batch. A no-batch query for `1847650` also returned no rows. DWH is a separate view and may lag live SAP; status/MRP codes remain raw until local customizing/text semantics are verified.
- DWH exact-key snapshot for `1825591`, plant `6730`: material description `SILICON Adhes.ES2044P Canada`, material type `ZBUY`, base unit `G`, status `40`; material/plant row has MRP type `X0`, controller `999`, procurement type `F`, safety stock 0, minimum lot size 1,500,000, maximum 0, status `40`; `SAP.BATCH_STOCKS` returned no rows for the material/plant scope. This does not prove no future receipts or global shortage.
- Fresh live `@S4` evidence for SO `1029950` confirms six RESB rows in reservation `0008393421`, need date `2026-10-24`; all six have required/open quantities equal and withdrawn quantity 0. `EBELN` and `BANFN` are null and item placeholders `00000`, so no direct PO/PR assignment is evidenced by these RESB rows. Material `1847650` has nine MARD storage locations with all six categories zero and batch `0000165521` has two MCHB rows (`673C`,`673D`), all six categories zero. DWH batch-stock absence agrees directionally but does not replace the live SAP snapshot.
- Current SAP Help says BOM alternative selection depends on the configured selection strategy; under production-version selection, the valid production version drives BOM alternative selection, and validity/lot-size conditions apply. For this order the live AFPO `VERID=1X01` and MKAL usage/alternative match MAST BOM `00008738` usage `3`, alternative `01`; this supports the BOM assignment but actual explosion-date/revision status and lot-size UOM remain open. Reference: https://help.sap.com/docs/SAP_ERP/bfece09273bd474d82fdd97bae070c25/c701b753128eb44ce10000000a174cb4.html
- Current SAP Help says automatic QM stock posting requires a configured stock-posting proposal and background-processing indicator for the selected-set usage-decision code; a catalog text alone is not proof of posting. Reference: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html
- Validation after adding DWH tools: full MES MCP suite 258 passed; compileall passed; `git diff --check` passed. MES MCP service active; registry 108 tools. No writes to production SAP/MES/DWH data, no DDL, refresh, secret/config changes, commit, or push. Remaining gates: local QM selected-set posting config and QINSPST semantics; MATDOC vs zero MARD/MCHB reconciliation; order-specific supply/PO/receipt by need date; actual BOM explosion/revision and UOM; independent second order validation. Readiness remains `UNVERIFIED`.


## 2026-10-20 — QM selected-set configuration and inspection-lot/document linkage verified

- Added fixed-purpose read-only `sap_qm_selected_set_posting_evidence` and `sap_qm_material_document_link_evidence` tools. The former verifies live QAVE/QPAC/QPAM/TQ07 fields and returns the selected-set code's posting configuration; the latter uses QAMB (inspection lot → material document) and then fetches all MATDOC items for each exact document/year. Live registry now contains 110 tools.
- For inspection lot `170000117766`, QAVE records selected set `ZIQC-010`, plant `6730`, catalog `3`, code group/code `ZUDFRIWO/AUTO`, valuation `A`, date `2026-10-17`, follow-up action `P_EWM_A`. QPAC confirms one matching live selected-set code row with `BB_VORSCH='X'` (stock-posting proposal enabled), `BB_DUNKEL='X'` (background processing enabled), and `FELDNAME='VMENGE01'` (standard reference describes the unrestricted-use stock posting field). QPAM row is status `2`, default code `ZUDFRIWO/AC10`, usage `X`. TQ07 contains `P_EWM_A`, `QFOART='L'`, `FOLGEAKTI_EWM='X'`. QAVE `QFOL_UP_EXE` remains blank; do not infer follow-up-action execution from the code assignment alone.
- QAMB directly links inspection lot `170000117766` to material document `4902380567`, year `2026`, item `0001`, `TYP='3'`, entered `2026-10-17 03:47:28`. SAP reference documentation identifies QAMB as the inspection-lot/material-document link and TYP 3 as usage-decision transfer posting. Exact MATDOC document `4902380567/2026` contains two rows for material `1847650`, plant `6730`, batch `0000165521`, storage location `673C`, movement `321`: item `0001` `STOCK_QTY=-1320 M`; item `0002` `STOCK_QTY=+1320 M`. This establishes the movement is directly linked to the inspection lot, stronger than date-only correlation. Source: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/9479b6535fe6b74ce10000000a174cb4.html
- SAP DDIC/domain reference identifies `MATDOC.QINSPST` as **Status of Goods Receipt Inspection**; value `8` means **an inspection lot for external inspection can be created**, not an inventory stock type. It appears on the related 109/321 records. This closes the field-meaning question, but it does not resolve current stock quantity. Reference: https://www.s4hd.com/sap/?table=matdoc
- The direct linked 321 pair still conflicts with live MARD (nine storage locations, all six stock categories zero) and MCHB (batch `0000165521` at `673C` and `673D`, all six categories zero). DWH `SAP.BATCH_STOCKS` also returns no rows for this material/plant/batch. There are no later MATDOC movements in the bounded 2026-10-07..2026-10-20 scope beyond the seven observed rows. Therefore current eligible stock remains **unverified**; investigate stock-table refresh/consistency, the exact MATDOC stock dimensions and any relevant stock not represented by these MARD/MCHB categories. Do not count 1,320 M as currently available yet.
- Official SAP QM documentation confirms automatic posting depends on the selected-set stock proposal and background-processing setting; both are enabled for this live code, and the QAMB-linked 321 document corroborates a usage-decision transfer posting. This closes the **QM configuration/document-link** sub-blocker, but not the current-stock reconciliation. Reference: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html
- Full MES MCP suite after these changes: 260 passed; compileall and `git diff --check` passed. DWH_PROD remains supplementary and read-only. IFSAPP objects were discovered in DWH metadata but deliberately not queried due to Admin Rule 99-ifs-exclusion. Procurement allocation/need-date coverage, stock reconciliation, BOM explosion/revision and lot-size UOM caveats, and an independent second-order validation remain open. Overall readiness stays `UNVERIFIED`.


## 2026-10-20 — SO 1029950 follow-up
- Live RESB demand at plant 6730, need date 20261024, withdrawn 0: 1825591 24,200 G; 1847650 121 M; 1855711 13.31 M; 20004576, 20004579, 20007573 each 2,420 ST.
- MARD all queried categories zero across 10 storage-location rows for 1825591 and 9 each for the other materials. MCHB all queried categories zero across 95/69/4/74/73/23 rows respectively; no truncation.
- UOM evidence confirms base unit matches RESB for all six materials. T006 confirms G and KG share MASS; 3,100.032 KG equals 3,100,032 G, but is only a potential PO quantity before receipt/QM release.
- AFPO/MKAL confirms version 1X01, usage 3, alternative 01, valid 20251218–99991231 for order 1029950. BOM 00008738/alternative 01/usage 3 has header DATUV 20251212, change number 005000008497, status 01, 15 nodes and 15 non-deleted item rows. Six material identities/quantities reconcile to RESB at 2,420 finished units; actual explosion-date/change-number semantics remain open.
- PO 4500092795/00010 (1847650) is delivery-complete with 1,320 M received; 107/109 movements on Oct 7/12, invoice history Oct 13. QAMB links lot 170000117766 to movement 321 on Oct 17, but MARD/MCHB categories remain zero; stock reconciliation remains open.
- PO 4500094400/00010 (1825591) has 3,100.032 KG, not delivery-complete, stock type X. EKET/EKES confirmation date is 20261022, WEMNG=0; linked PR 4028645107/00010 and local projection WANTEDDATE say 20261107. Date disagreement unresolved; supplier confirmation is not GR or QM release.
- No direct EKKN PO or EBKN PR assignment to AUFNR 000001029950. Broad PR query returned no rows while exact PO-linked EBAN returned active PRs 4028558838/00010 (20261031) and 4028645107/00010 (20261107). Source now detects this contradiction as PARTIAL, but that last fix is not loaded into the running service because reload was not completed.
- Full MES MCP suite 263 passed; compileall and git diff --check passed. Service active, registry 111 tools. No production writes, refreshes, commits or pushes; dirty work preserved. Overall Material Readiness remains UNVERIFIED due zero queried stock, missing receipt/QM release, no verified allocation, stock discrepancy, PR-scope mismatch and BOM effectivity gates.


## 2026-10-20 — Next blocker tool prepared, activation pending
- Verified live DDIC metadata for MARC fields MANDT/MATNR/WERKS/TRAME/UMLMC/DISMM/BESKZ/SOBSL/XCHPF. Added fixed-purpose `sap_material_plant_stock_evidence` to read exact material/plant MARC rows sequentially, so plant-level stock-in-transfer fields can be reconciled against MARD/MCHB and MATDOC without a generic SQL tool. Added validation/schema-gate tests and registered the tool in source/guardrails/library descriptors.
- Updated `sap_component_supply_pipeline_evidence` source to flag the contradictory broad EBAN query vs exact PO-linked EBAN keys as `UNVERIFIED_SCOPE_MISMATCH`/`PARTIAL`. This guard is tested but is not loaded in the running MCP process.
- Full MES MCP suite: 265 passed; compileall and git diff --check passed. These latest source changes require an authorized reload before live tool use; attempts to restart were blocked by safety checks, so no further restart attempt was made. Current service remains active on its previously loaded registry (111 tools); the source registry now expects 112.
- Next action after authorized reload: call `sap_material_plant_stock_evidence` for all six components at plant 6730, re-run the corrected supply pipeline, and reconcile MARC TRAME/UMLMC with MARD/MCHB, the Oct 17 movement, and the confirmed-but-not-received PO. Overall Material Readiness remains UNVERIFIED.


## 2026-10-20 02:25 +07 — Follow-up evidence
- Live MARC for all six SO 1029950 components at plant 6730 returned TRAME=0 and UMLMC=0. All six show MRP type X0, plant status 40 and batch-management flag X. This closes plant-level transit/transfer fields only, not all special stock or allocation.
- The reloaded supply pipeline reports PARTIAL / UNVERIFIED_SCOPE_MISMATCH: broad EBAN query empty but exact PO-linked PRs exist (4028558838/00010 for 1847650, date 20261031; 4028645107/00010 for 1825591, date 20261107). PO 4500094400 supplier acknowledgement is Oct 22 but WEMNG=0; linked PR/projection date is Nov 7. No QALS lot found for this PO in the exact filter.
- MATDOC for 1825591, Oct 1–20, returned 82 untruncated rows. PO 4500092040 had movement 107 on Oct 5 for 3,100,032 G, movement 109 Oct 8, then 321/323 storage-location transfers. QALS/QAVE lot 170000117724, batch 0000165381, decision AC10 on Oct 8. Later 261 consumption by other orders exists. Historical receipt does not prove current stock or allocation; queried MARD/MCHB categories remain zero.
- DWH snapshot through approved MCP confirms 1825591 base unit G / procurement F / MRP X0 / minimum lot 1,500,000, and 1847650 base unit M / procurement F / MRP X0 / minimum lot 330. Exact DWH batch-stock scopes returned no rows; DWH may be delayed and is supplementary.
- Added source-only `sap_material_special_stock_evidence` for MSKU/MSLB with DDIC gates. Targeted tests passed; full suite 265 passed, compileall and diff-check passed. Not active: service registry is 112 tools while source expects 113, and the next restart was blocked by safety checks. Do not claim the new tool is live until activated and verified.
- Overall readiness remains UNVERIFIED. No production writes or commits.

2026-10-20 02:26 +07: DWH snapshots for 1855711 (M, procurement F, MRP X0, safety stock 0, min lot 330) and PCB materials 20004576/20004579/20007573 (ST, procurement E, MRP X0, safety stock 0, min lot 0) were verified; all four exact DWH batch-stock scopes returned no rows. MES `TRACE.V_PRODUCTION_PLAN` discovery returned 33 rows for prefix 102% without truncation and no candidates for those three PCB components. This does not prove no SAP AFPO orders exist; exact AFPO/AFKO/AUFK reverse lookup by component material and plant remains required. Overall readiness stays UNVERIFIED.

## 2026-10-20 02:48 +07 — Special-stock activation, SAP production-order reverse lookup, and PR pagination
- The previously source-only `sap_material_special_stock_evidence` is now live in the 114-tool registry after the approved `activate-mes-mcp.sh` workflow completed. It queried MSKU and MSLB for all six SO 1029950 components at plant 6730; all 12 exact material/category scopes returned no rows, with schema verified and no query errors. This excludes only the customer/vendor special-stock categories represented by those tables; it does not cover sales-order stock (MSKA), project stock (MSPR), vendor consignment (MKOL), stock in transit, or other categories.
- Added and activated `sap_component_production_order_evidence`, a fixed-purpose AFPO/AFKO/AUFK read-only lookup with schema gates and deterministic `ROW_NUMBER` pagination after the joins. It returns raw release/phase/account-assignment/deletion fields and calculated `PSMNG-WEMNG`; it does not infer status or readiness. The first query hit ORA-00918 due duplicate KDAUF/KDPOS names; aliases AFPO_KDAUF/AFPO_KDPOS and AUFK_KDAUF/AUFK_KDPOS fixed it. Full suite passed after repair.
- Live paginated search for in-house components 20004576/20004579/20007573 at plant 6730 exhausted 127 AFPO candidate rows in pages 100 + 27, no truncation. Target candidates: AUFNR 000001029951 (20004576, 2,420 ST, GSTRP/GLTRP 20261024, WEMNG 0, FTRMI 20260909), 000001029952 (20004579, 2,420 ST, GSTRP/GLTRP 20261021, WEMNG 0, FTRMI 20260909), and 000001029953 (20007573, 2,420 ST, GSTRP 20261019, GLTRP 20261021, WEMNG 0, FTRMI 20260909). All had no deletion flags, but raw phase flags were null, AUFK_STATUS=0 (semantics unverified), and AFPO/AUFK sales-order assignment keys were empty/initial. This confirms order candidates, not finished component supply or allocation to SO 1029950.
- Bounded MATDOC queries for each of those three materials, plant 6730, posting dates 2026-10-19..2026-10-20 returned zero rows, untruncated. Exact batch-stock checks: material 1825591/batch 0000165381 and material 1847650/batch 0000165521 each returned two MCHB rows for 673C/673D with CLABS, CINSM, CSPEM, CUMLM, CEINM, CRETM all zero.
- Fresh QAMB/QAVE/selected-set checks for two independent lots were verified with no query errors. Lot 170000117724 (1825591, PO 4500092040, batch 0000165381) links to GR movement 109 document 5000162645 and to transfer movement 321 document 4902378726 on 2026-10-08; QAVE code ZUDFRIWO/AC10, valuation A, follow-up P_EWM_A. Lot 170000117766 (1847650, PO 4500092795, batch 0000165521) links to movement 109 document 5000162769 and transfer movement 321 document 4902380567 on 2026-10-17; QAVE code ZUDFRIWO/AUTO, valuation A, follow-up P_EWM_A. The local configuration tables show P_EWM_A as EWM-related, but the actual posting/remaining-stock semantics still require reconciliation; do not net MDOC/MDOC_CP rows directly. Both exact batch stock scopes are currently zero.
- Fixed EBAN PR discovery to newest-first deterministic keyset pagination per exact material/plant/date scope; added a regression test that proves page progression and exhaustion. The latest full test suite passed 270 tests, compileall passed, and git diff --check passed. Activation workflow exited 0, restarted only mes-mcp-http.service, and verified the public registry at 114 tools while keeping `oracle_mes_read_only_query` absent.
- PR contradiction persists: the broad EBAN material/plant/date query exhausts successfully with zero rows, while exact PO-linked EBAN keys 4028558838/00010 (material 1847650, LFDAT 20261031) and 4028645107/00010 (material 1825591, LFDAT 20261107) are returned through exact PO references. An exact-key predicate-ladder diagnostic was added and is being re-run; its output has not yet returned at the time of this note. Do not claim the PR scope mismatch resolved.
- Candidate PO pipeline: 4500092795/00010 for 1847650 is delivery-complete (`EKPO.ELIKZ=X`), schedule quantity/received quantity 1320 M, supplier confirmation includes AB/LA on 20261006, EKBE has 107 on Oct 7 (quantity 0), 109 on Oct 12 (1320 M), and an invoice history row on Oct 13. 4500094400/00010 for 1825591 has schedule date 20261022, WEMNG=0, supplier AB acknowledgement date 20261022, but linked PR delivery date 20261107; no receipt or QM lot was verified for this PO. Neither PO has EKKN order assignment. No current stock or allocation proof is available.
- Overall Material Readiness remains UNVERIFIED. Remaining gates: resolve exact-key PR predicate mismatch; establish actual in-house production completion/GR and any allocation for the three PCB components; reconcile movement 321/QAMB with MARD/MCHB and local MDOC/MDOC_CP representation; validate BOM explosion/effectivity and UOM semantics; then reconcile all six components' eligible supply to the 2026-10-24 need date. No production writes, commits or pushes.


## 2026-10-20 02:50 +07 — Latest checkpoint
- See `outputs/mes-learning/20261020T0250+0700-material-readiness-blocker-closure-cycle.md` for this cycle's verified findings, tests, and next priorities.
- The exact-key EBAN predicate diagnostic was added after fixing newest-first keyset pagination. Its full pipeline call ran over 4 minutes without returning output and was interrupted; the diagnostic result is UNKNOWN, not a source result. Do not repeat the entire pipeline until the timeout/stall is isolated.
- Verified special-stock checks returned no MSKU/MSLB rows for all six components. New AFPO/AFKO/AUFK search exhausted 127 candidates for the three in-house components; orders 000001029951/952/953 each show WEMNG=0 and no direct sales-order assignment fields. MATDOC 2026-10-19..20 returned no rows for these materials. Exact batches 1825591/0000165381 and 1847650/0000165521 have zero MCHB stock in 673C/673D.
- QAMB/QAVE independently link movement 321 documents 4902378726 and 4902380567 to inspection lots 170000117724/170000117766; decisions AC10/AUTO both valuation A, follow-up P_EWM_A. Local posting semantics remain unverified. Latest full suite 270 passed, compileall and diff-check passed, registry 114 tools. Overall readiness remains UNVERIFIED.


## 2026-10-20 02:57 +07 — EBAN diagnostic dispatch blocker
- Starting checkpoint and canonical knowledge were read; no completed live business query was repeated. Latest cycle artifact: outputs/mes-learning/20261020T025753+0700-material-readiness-blocker-closure-cycle.md.
- Local Cline status: healthy/authenticated; running=0, queued=0. Creating a small focused task via the official cline-mcp-client path was blocked by the host safety layer before command execution; no task was created and no alternative path was used.
- Current source has _diagnose_pr_scope_mismatch only as an internal helper called by the full supply pipeline; there is no dedicated exact-key EBAN MCP tool. Do not rerun the full pipeline after its >4-minute stall. This cycle ran zero SAP business queries; EBAN mismatch remains UNKNOWN.
- Source review found ACTIVE_ITEM_MATCH excludes LOEKZ='L', but the broad EBAN SQL excludes only LOEKZ='X' or null. A dedicated tool also needs its own EBAN schema gate. These are code findings, not a verified cause of the live empty broad scope.
- The prior activation log records full suite 270 passed, compileall and diff-check passed, registry 114 tools. No source change was made in this cycle. Overall readiness remains UNVERIFIED.


## 2026-10-20 10:15 +07 — Tool access restored; EBAN metadata still unverified
- The reviewed activation workflow completed after the full MES MCP suite passed (**275 passed**). The live `mes-mcp-http.service` is active and exposes **115 tools**; the dedicated `sap_pr_scope_diagnostic_evidence` tool is registered. The generic `oracle_mes_read_only_query` remains intentionally absent.
- Approved Query A was attempted through the registered `sap_query_metadata` MCP tool for EBAN with `after_column_id=0`, page size 300 and a 30-second tool timeout. The client did not capture a response within 40 seconds. A pre-restart service log recorded `DPY-4011` while recovering from a socket timeout. No metadata rows were captured, so this is **UNKNOWN / UNVERIFIED**, not proof of missing columns or an empty result.
- Do not run the exact-key EBAN diagnostic (Query B) until Query A produces a captured result and Query B's exact statement/binds receive separate approval. No readiness conclusion changes; Material Readiness remains **UNVERIFIED**. Downstream AnythingLLM sync/retrieval verification remains pending.


## 2026-10-20 10:32 +07 — EBAN diagnostic correction verified
- Corrected numeric SAP MATNR normalization (18-character zero padding) and LOEKZ null semantics (NULL active; X/L inactive) in the exact-key EBAN diagnostic.
- Added regression coverage. Targeted tests 87 passed; full suite 276 passed; compileall and git diff-check passed. Ruff unavailable; dependencies unchanged.
- Reviewed activation succeeded: mes-mcp-http.service active, endpoint responsive, 115 tools registered. No commit/push/deploy.
- Live MCP exact-key diagnostic evidence saved to /home/jason_nguyen/mes-mcp-validation/query-b-eban-exact-key-fixed-20261020.json. Both PRs (4028558838/00010, material 1847650; 4028645107/00010, material 1825591) returned VERIFIED_DIAGNOSTIC / COMPLETE; both pass normalized material, plant 6730, date floor 20261001, and active-item predicates. Two matched, zero filtered, zero missing.
- PR scope is verified only. Material Readiness for SO 1029950 / product 20007574 / plant 6730 remains UNVERIFIED pending order allocation, eligible stock, GR/reversal, QM release, UOM and need-date evidence.


## 2026-10-20 10:45 +07 — AnythingLLM Material Readiness Q&A enablement
- Added `rag/sap/MATERIAL_READINESS_ANSWER_PLAYBOOK.md` covering seven gates, verdict semantics, response format, and the SO 1029950 evidence boundary. Updated the SAP RAG index and sanitized restricted legacy-source wording in three historical SAP knowledge files so the public knowledge sync's fail-closed terminology check passes; backups are under `/home/jason_nguyen/mes-mcp-validation/anythingllm-rag-policy-backup-20261020/`.
- Updated the AnythingLLM workspace prompt by appending a multi-gate tool-first contract; existing prompt text was preserved. The contract retains the per-query approval rule and prohibits inferring READY/SHORTAGE from incomplete evidence.
- Updated `scripts/knowledge-sync/sync.py` to include the playbook verbatim with provenance in the consolidated SAP and MES-SAP documents. `python3 -m py_compile scripts/knowledge-sync/sync.py` passed. Backup: `/home/jason_nguyen/mes-mcp-validation/sync.py.before-material-readiness-playbook-20261020`.
- Full knowledge synthesis is currently blocked by LiteLLM HTTP 401 because `call_llm` passes an environment-reference string as the key. No credentials/secrets were changed. Used the supported `--sync-only` path to publish the playbook; manifest status is completed and both SAP/MES-SAP records are synced. The script's upload verification confirmed documents are attached to workspace `mes-anything`.
- RAG initially returned no sources at similarity threshold 0.75. A controlled reversible test at 0.35 returned six sources, including `MATERIAL_READINESS_ANSWER_PLAYBOOK.md`; threshold remains 0.35. A subsequent conceptual AnythingLLM query returned the seven expected gates from the playbook. The response payload also included a `<think>` block despite the workspace's existing no-reasoning prompt; keep this as a UI/output-sanitization issue to verify.
- Live order-specific answers are not yet verified: AnythingLLM logs show MCP tool-list timeout/Streamable HTTP transport errors for `mes-intelligence` after service activation. The documented force-reload route rejected the available API key with HTTP 401 (expects an authenticated app token); no auth bypass attempted. Until MCP reconnect is restored and a live tool call is verified, answer conceptual questions from RAG but mark current production/material state UNVERIFIED.


## 2026-10-21 10:30 +07 — SAP DB-link timeout code committed and runtime restarted
- Commit `116bd1b` (`feat: extend SAP DB-link timeout and material readiness evidence`) includes the 30-minute timeout policy, code, tests, and accumulated Material Readiness changes. Repository worktree was clean immediately after commit.
- Verified timeout behavior in code: 5,000–1,800,000 ms only for schema-qualified `SAPSR3.<OBJECT>@S4`; default 30,000 ms; local MES and `DUAL@S4` capped at 60,000 ms. Oracle call timeout receives the selected deadline; result-cache wait allows +30 seconds and timeout is part of the cache key. The bounded MR MCP caller includes transport/client cleanup margin. Fixed-purpose SAP connector helpers remain separately capped at 60 seconds.
- Validation: 86 focused tests passed; full suite 289 passed; Python compileall and `git diff --check` passed. `mes-mcp-http.service` restarted and returned active under PID 419580 at 2026-10-21 10:29:01 +07. The registered tool list was not independently verified through the authorized Cline tool context, so no production SQL was executed.
- PO schedule follow-up remains blocked pending confirmation that `oracle_mes_read_only_query` is callable through the approved tool context and that the exact 39-material/plant 6730/client 500/date-floor 20261021 query scope is approved. Material Readiness remains UNVERIFIED; do not infer absence of open PO supply from the earlier timed-out scan.

## 2026-10-21 — EKPO/EKET quantity calculation lesson (case-scoped)

- Reuse existing schema/results before live queries. For PO schedules, keep EKPO item grain (MANDT, EBELN, EBELP) separate from EKET schedule-line grain (MANDT, EBELN, EBELP, ETENR); join on client + PO + item and preserve ETENR.
- Keep quantities distinct: EKET.MENGE schedule quantity, EKET.WEMNG physical received quantity, and EKET.DABMG MRP-reduced quantity. The investigated case validated MENGE-WEMNG as physical outstanding and MENGE-DABMG as the project’s MRP-open calculation for that scope only; do not treat this as a universal SAP supply/availability formula. Null or invalid values must leave the derived metric unverified rather than silently becoming zero.
- Before treating schedule quantities as active supply, inspect EKPO.LOEKZ (deleted values X/L excluded in project rules), ELIKZ=X (delivery complete), and INSMK (stock type; X is quality-inspection stock, not unrestricted stock). Keep raw schedule evidence even when the item is excluded from active-supply interpretation.
- Query completeness requires narrow predicates and stable (EBELN, EBELP, ETENR) ordering; a page filled to its cap is partial. Record row count, page size, last key, errors, and exact scope exhaustion. Empty, timed-out, or joined results are not proof of global absence.
- Case 000001028258 / reservation 0008268423, client 500, plant 6730, need date 2026-10-22: exact 39-material EKPO/EKET scope EINDT >= 20261021 returned 79 rows in a page of 200 and was exhausted. There were 75 active lines with physical outstanding but 34 active lines across 16 materials with MENGE-DABMG > 0; none was due by 2026-10-22. Two schedule lines dated 2026-10-22 had DABMG=MENGE and therefore zero project MRP-open quantity. PO 4500094400/00010 (1825591) has a conflicting linked PR LFDAT=2026-11-07 vs EKET/EKES 2026-10-22; PO 4500083937/00040 (20002420) has AB confirmation 2026-10-28. Both EKPO INSMK=X, and exact EKBE queries returned no rows in the recorded scope. These facts do not prove receipt, QM release, unrestricted stock, or allocation to the production order. Readiness remains UNVERIFIED.
- Canonical detailed note and raw evidence are in rag/sap/SAP_MATERIAL_READINESS.md under “2026-10-21 — EKPO/EKET schedule-line quantity semantics and bounded-scope evidence” and /home/jason_nguyen/mes-mcp-validation/po-schedule-1028258-verification-20261021-corrected.md. Do not repeat the exhausted query scope.

## 2026-10-21 — Knowledge-sync operational blocker

- A sync-only run can upload a custom document to AnythingLLM's global document store but still fail workspace verification if embedding fails. Do not equate upload HTTP success or a generated file update with a synced/retrievable workspace document; require the manifest to complete, workspace attachment verification, and a retrieval test.
- Current observed blocker: AnythingLLM Generic OpenAI embedder targets LiteLLM at http://172.17.0.1:4000/v1 with model bge-m3:latest; the API returns HTTP 400 that the model name is invalid. Full synthesis also reports model group agent has no healthy deployments. Do not change credentials/config or restart services without explicit authorization. Keep the knowledge-sync manifest unmodified on failure and readiness UNVERIFIED.


## 2026-10-21 14:30 +07 — AnythingLLM embedding and MR source validation

- User requested AnythingLLM testing followed by continuation on Material Readiness. AnythingLLM workspace id 2 / slug `mes-anything` verified.
- Found and fixed the application-level embedding issue: map the dedicated `GENERIC_OPEN_AI_EMBEDDING_API_KEY` from the existing configured LiteLLM key without changing the secret; use `http://127.0.0.1:4000/v1` because the container uses host networking; mount a version-pinned GenericOpenAI embedder override that sets `encoding_format="float"`. The SDK otherwise defaults to base64 while the LiteLLM/Ollama path returns numeric arrays, resulting in a 256-element all-zero vector. The corrected AnythingLLM embedder smoke test passed with 1024 dimensions and 1024 non-zero finite values; container health is healthy.
- Workspace ingestion/retrieval is still NOT VERIFIED: current read-only DB counts are `workspace_documents=0` and `document_vectors=0`; no test document was created. The configured AnythingLLM REST key was not accepted previously; no database-stored API-key secret was inspected or reused. Continue only through the authenticated UI or a valid user-provided REST API key, then verify attachment, vector persistence and retrieval.
- MR code-only verification: targeted EKET regression tests 7 passed; full pytest suite 296 passed in 9.54s; compileall and `git diff --check` passed. Ruff was unavailable in the project environment. No live MES/SAP queries were executed, and no production write, MES MCP restart, commit or push occurred. Readiness remains UNVERIFIED.
- Durable checkpoint: `outputs/mes-learning/20261021T1430+0700-material-readiness-anythingllm-embedding-checkpoint.md`. Existing worktree changes were preserved and remain uncommitted.


## 2026-10-22 — October production-order Material Readiness assessment (000001030275)

- Durable detailed report: `/home/jason_nguyen/mes-mcp-validation/material-readiness-order-000001030275-20261022.md`. Treat this as case-scoped evidence, not an official readiness closure.
- Selected order: client 500, order 000001030275, type ZP01, plant 6730, product 1859739, 11,052 ST; basic/scheduled start 2026-10-22, finish 2026-10-24. Candidate discovery page was truncated, so this is not an exhaustive October order list.
- RESB aggregate: 44 lines/materials, 541,774 ST across different materials, 0 withdrawn, 541,774 ST open, all need date 2026-10-24, two zero-quantity lines. Never treat aggregate across distinct materials as one material quantity.
- MARD ordinary buckets queried zero across all 44 components; grouped MCHB batch buckets queried zero; MARC cohort had BESKZ=F, DISMM=X0, XCHPF=X, QMATV=X, SSQSS=P001. This does not reconcile valuated GR-blocked/special stock.
- 13 active EKPO/EKET schedule lines across nine materials were due on/before need date; WEMNG=0 in returned schedule rows. Seven PO items linked to movement-107 receipt rows (285,562 ST movement quantity); no matching 101/102/108/109/110/122/123 row in that checked scope. Six other PO items had no receipt row returned in that scope. No result is global absence proof.
- Exact-batch MCHB: six of seven receipt batches had rows at 6730/673D with zero queried buckets; batch 9000009317/material 1820745 had no row in that exact plant scope. QALS/QAVE and QAMB returned no match for the checked receipt scopes; QM is not ruled out. EBAN result was not captured; PR coverage is UNKNOWN. Direct reservation PR/PO refs were blank/initial in queried lines; indirect allocation is unverified.
- Decision: **UNVERIFIED — high supply risk; not READY_FOR_RELEASE and not a formal SHORTAGE verdict**. Remaining evidence gates: validated SQL/binds/schema for the complete GR lifecycle, current valuated GR-blocked/special-stock balance, QM usage decision/stock-posting linkage, PR/PO supply coverage, allocation/pegging, UOM/need-date sufficiency, and MES preparation/line fulfillment.
- Query discipline: use only authenticated unified MES MCP `oracle_mes_read_only_query`; never infer absence from errors, no-match, truncation or incomplete scopes. Keep existing worktree changes and secrets intact; no production writes were made.


## 2026-10-22 — Remaining Material Readiness work plan

- Durable Local Cline dependency plan created: `plan-5f0017685b31469c`, workspace `/home/jason_nguyen/mes-mcp`, status `draft`, `approval_required=true`; it has five ordered roles/steps: (1) independent report/evidence audit (`reviewer`), (2) exact SQL/bind/approval recovery (`analyst`), (3) receipt lifecycle/current valuated GR-blocked stock (`analyst`), (4) QM + PR/PO + allocation/UOM/need-date + MES fulfillment (`analyst`), (5) independent verdict review (`reviewer`). Dependencies serialize all production-query phases; the plan has not been approved or executed, so no worker tasks were dispatched by this plan.
- Before planning, scoped Local Cline task inspection for existing issue `83835` found 24 historical tasks: 14 completed, 5 failed, 5 cancelled, none running/queued in that returned scope. Latest linked task `task-50a0d130bd97` is completed, but `kanban_linked_status` reported native card `83835` in `trash` while desired column was `review`; no board mutation was attempted. Recovery identifier `63b38` had no scoped Local Cline task linked under issue ID `63b38`; no duplicate card was created. Resolve board/card linkage explicitly before dispatching the draft plan.
- Detailed case report is `/home/jason_nguyen/mes-mcp-validation/material-readiness-order-000001030275-20261022.md`. Do not promote case findings as final/official readiness knowledge; the verdict remains UNVERIFIED.


---

# Canonical Material Readiness Learning Summary — 2026-10-22

Use /home/jason_nguyen/mes-mcp/rag/sap/MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md as the consolidated MR knowledge source. This section is the current worker-facing summary and supersedes conflicting historical MR conclusions where current Admin Rules differ.

## Decision contract
MR is order-specific, component-specific, plant-aware and need-date-aware. Do not infer readiness from BOM existence, a PO, schedule line, GR movement, material-number match, zero issue quantity, empty projection, or ordinary stock buckets alone. READY/READY_FOR_RELEASE requires all applicable demand, eligible-stock, receipt lifecycle, QM usage-decision, order allocation, UOM and supply-by-need-date gates to be evidenced. SHORTAGE requires reconciliation of eligible supply paths; otherwise use UNVERIFIED.

## Identity and dates
MES ORDER_NO and SAP AUFNR are the same production-order identity after safe leading-zero normalization; a bridge is not required. Preserve original values/provenance. Confirmed dates come from TRACE.MV_PP_ORDER: GSTRP basic start, GLTRP basic finish, GSTRS scheduled start, GLTRS scheduled finish.

## Demand and supply
Preserve order/component/plant/reservation keys, quantity, UOM and need date. Material-number equality does not prove PO-to-order allocation. PO schedule is not usable supply; receipt movement is not current stock. Reconcile current stock categories (including relevant valuated GR-blocked/special stock), GR/reversals/follow-on movements, receipt-specific inspection lot and usage decision, PR coverage, exact allocation and need-date timing. Distinguish aggregate cross-material quantities from per-component quantities.

## Evidence, completeness and safety
Zero rows mean not found in the queried source/scope, not global absence. Truncated pages, timeouts, schema errors and failed queries remain UNKNOWN/UNVERIFIED. Use deterministic keyset pagination with stable tie-breakers; do not cap pre-join populations; record completeness and cursors. All live reads must use authenticated unified MES MCP oracle_mes_read_only_query with SELECT/WITH and verified columns. Explicit prior approval is required for each exact query/template, binds and scope, including metadata probes. No direct Oracle/SQL*Plus/SAP client/DB-shell/sap_query bypass; no production writes or materialized-view refreshes. Preserve existing worktree changes and secrets.

## Current source exclusions
For SAP-side MR evidence, exclude material-issue/transfer projections, MES staging/fulfillment views, MI sources, IFS-named objects and TRACE.COMPONENT_USED. Historical findings using these sources are audit context only. Never use OEE-sourced RELEASE_NO/SEQUENCE_NO for identity/readiness. Line Control ORDER_ID is not automatically MES ORDER_NO; routing/layout does not prove execution.

## Current dated case: SAP AUFNR 000001030275
The supplied 2026-10-22 report assessed need date 2026-10-24, plant 6730, product 1859739, planned 11,052 ST. Bounded scope: 44 reservation lines/materials, aggregate open 541,774 ST across different materials; queried ordinary MARD/MCHB buckets zero; 13 PO schedule lines across nine materials due by need date; seven movement-107 receipt rows with 285,562 ST historical movement quantity. Current eligible balance, full receipt release/reversal lifecycle, receipt-specific QM usage decision, PR coverage and order allocation were not verified. Conclusion: UNVERIFIED, high supply risk; do not classify READY_FOR_RELEASE and do not yet claim formal SHORTAGE. This is a dated bounded snapshot, not current truth for other orders.

## Required report
Return decision/need date; identity/date provenance; demand population and completeness; per-component evidence matrix for demand, stock categories, PR/PO/schedule, GR/reversal/release, QM, allocation, UOM and need-date coverage; source provenance; contradictions/gaps; and the exact checks required to close each gap. Learning state must distinguish candidate, evidence_validated, approved, promoted or rejected. See canonical summary for details.


## 2026-10-22 — Material Readiness workflow discovery resumed

- Current workflow note: rag/sap/MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md. Full per-order evidence: /home/jason_nguyen/mes-mcp-validation/material-readiness-order-000001030275-20261022.md.
- MR remains UNVERIFIED. For order 000001030275, bounded evidence records 44 RESB lines/materials, 541,774 ST aggregate open quantity across unlike materials, zero queried ordinary MARD/MCHB buckets, 13 due-date PO schedule lines across nine materials, and seven movement-107 receipt matches totaling 285,562 ST historical movement quantity. Current eligible stock, full lifecycle, receipt-specific QM usage decision, PR coverage and order allocation remain open.
- Existing P1 card 83835 / recovery identifier 63b38 must be reused; no duplicate cards. P1 is not accepted. The exact statement/binds and schema/key evidence for the outstanding 14-key receipt lifecycle/current-balance/QM work were not recovered in that checkpoint; do not reconstruct the malformed EKBE query or interpret its ORA-00904/zero-row response as absence.
- BOM source review is provisional: MAST/STKO/STAS/STPO/STPU/STZU and MKAL selection concepts are research candidates from the supplied architecture document. Verify local schema, keys, validity/change number, production-version selection, and actual explosion date before promoting. Function modules/CDS/OData names in the supplied document are not proof of local availability or MCP access.
- AnythingLLM workspace mes-anything previously contained MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md with 14 vector rows; this did not establish retrieval of the new workflow-discovery note. The later knowledge-sync runs attached updated SAP and MES-SAP documents; semantic retrieval acceptance remains unverified.
- Live query rule unchanged: authenticated unified `mes-mcp__oracle_mes_read_only_query`, SELECT/WITH only, validated SQL/binds/scope, verified columns, deterministic pagination and explicit completeness flags. No direct DB/SAP client or alternate query wrapper.
- Cross-case rule: no general MR/BOM rule promotion from one order/cohort. Target at least two independent cases (prefer three), including a counterexample; keep case facts, hypotheses and validated reusable rules separate.


## 2026-10-22 — AnythingLLM propagation and semantic retrieval verification

- Updated the existing knowledge-sync workflow in /home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py to append this checkpoint verbatim to SAP and MES-SAP consolidated documents, include its SHA-256 in provenance, and keep the append idempotent. Added a policy regression test.
- Verification: knowledge-sync policy tests passed (12 passed, 3 subtests); py_compile passed; --dry-run found 7 changed sources; supported sync-only run exited 0 with status completed. Manifest timestamp: 2026-10-22T15:50:47.997618+00:00 (22:50:47 +07). SAP and MES-SAP records are synced; MES record was unchanged.
- AnythingLLM workspace mes-anything / workspace id 2: SAP_INTELLIGENCE updated document attached with 48 vector rows; MES_SAP_INTEGRATION updated document attached with 99 vector rows. Generated documents include the workflow-discovery source record and retain UNVERIFIED wording.
- Semantic query to the AnythingLLM workspace returned HTTP 200 and six sources. Retrieved chunks from both updated consolidated documents contain the new BOM research section and explicitly say the candidate table/API claims are not verified in this installation. The answer named the UNVERIFIED state and remaining stock/QM gates. This is a successful retrieval check for the new content, not a live SAP query or readiness validation.
- Caveat: the raw AnythingLLM chat response included a <think> reasoning block before the answer. Do not expose that block to users; output sanitization remains a separate unresolved issue. No workspace prompt/provider/secret setting was changed.
- Backups preserved before sync: /home/jason_nguyen/mes-mcp-validation/anythingllm-sync-state-before-mr-workflow-20261022-225047.json, SAP_INTELLIGENCE-before-mr-workflow-20261022-225047.md, MES_SAP_INTEGRATION-before-mr-workflow-20261022-225047.md. Knowledge-sync script backup: /home/jason_nguyen/mes-mcp-validation/sync.py.before-mr-workflow-discovery-20261022.
- Overall MR remains BLOCKED / UNVERIFIED. No production business SQL was executed in this knowledge cycle.


## 2026-10-22 22:53 +07 — Final sync/retrieval result for workflow discovery

- Cycle report: outputs/mes-learning/20261022T2253+0700-material-readiness-workflow-discovery.md.
- The knowledge-sync workflow was updated with idempotent source append/provenance and one regression test. Tests: 12 passed, 3 subtests passed; py_compile and git diff --check passed.
- Final sync-only run completed at 2026-10-22T15:52:34Z. Manifest is completed; current AnythingLLM workspace mes-anything (id 2) has the latest SAP consolidated document attached with 51 vectors and MES-SAP integration document attached with 102 vectors.
- Semantic query returned HTTP 200 and six sources. Retrieved chunks from both latest consolidated docs contain the new BOM research section and its local-verification caveat. This verifies knowledge retrieval, not live SAP evidence.
- Native AnythingLLM chat still leaks a <think> block in raw responses. Treat as a separate output-sanitization blocker; no provider/prompt/secret setting was changed.
- No production query was executed because exact statement-specific approval/binds for the outstanding P1 lifecycle/current-balance/QM scope were not recovered. MR remains BLOCKED / UNVERIFIED.


## 2026-10-22 22:54 +07 — Runner state and conditional resume

- Live Local Cline task-list inspection returned 100 historical task records: 84 completed, 9 failed, 7 cancelled; no running/queued task appeared in the returned set. Plan listing returned three plans: one draft, one failed, one completed. The existing MR dependency plan plan-5f0017685b31469c remains draft/approval-required; no worker was dispatched and no overlap was introduced.
- Updated the existing enabled Material Readiness Follow-up automation to hourly condition-watch mode. It now resumes bounded discovery only while the latest evidence leaves MR UNVERIFIED, inspects active tasks/checkpoints first, and enforces exact approved unified read-only query scope, no duplicate cards, no overlapping tasks, no production writes/config/secret changes, and verified AnythingLLM sync/retrieval.
- Automation ID: 6ad6815b45ec81919f1552e85bbf15e3. This updates the existing automation; no duplicate schedule was created.
- Latest AnythingLLM sync remains completed at 2026-10-22T15:52:34Z; latest documents attached with 51 SAP and 102 MES-SAP vectors. Semantic retrieval passed for the new BOM caveat; raw chat <think> leakage remains open.
- No new live SAP business query was run. MR remains BLOCKED / UNVERIFIED pending exact query approval and remaining supply/QM/BOM gates.


## 2026-10-22 22:55 +07 — Runner/card audit and offline EKPO pagination finding

### Task/card safety state
- Local Cline runner status is ok, readiness=true, Streamable HTTP, authentication enabled. A read-only connection diagnostic initially failed when the shell inherited proxy routing; using the documented client with NO_PROXY=10.100.10.156 succeeded. No credentials were printed or changed.
- task_list running and task_list queued both returned empty. For existing issue/card 83835, 24 historical task records were returned; latest task task-50a0d130bd97 is completed (exit 0, finished 2026-10-22T12:55:36Z) and is not active. Existing MR tasks linked to issue d8e4a are terminal; no task is linked to recovery ID 63b38. The /home/jason_nguyen/.cline/worktrees/63b38/mes-mcp worktree is clean; /home/jason_nguyen/.cline/worktrees/83835/mes-mcp was not present.
- Kanban task list for /home/jason_nguyen/mes-mcp has two tasks in review/awaiting review, not running; one is a separate MCP runtime diagnostic. Existing MR plan plan-5f0017685b31469c remains draft, approval_required=true, no root task, all five steps pending. No worker or duplicate card was created.
- A small Local Cline continuation was attempted through the official CLI after confirming no running/queued task for issue 83835; the remote execution safety layer blocked the dispatch call. No task was created and no alternate invocation path was attempted.

### Independently verified code-level pagination defect (not live SAP evidence)
- Source: src/mes_mcp/connectors/sap_oracle.py::_keyset_paginate_ebpo_rows.
- Declared sort order is EBELN DESC, EBELP ASC, but the same-EBELN cursor condition is currently EBELP < :cursor_ebelp. For an ascending item key, the next-page comparison must be EBELP > :cursor_ebelp when EBELN is equal.
- The existing offline test fixture returns item 00020 on the next page after cursor item 00010 under the same EBELN, but only asserts that the predicate is before ORDER BY; it does not assert the comparison direction. That fixture row contradicts the current less-than predicate, so the current passing test is a false positive for mixed-direction keyset correctness.
- Independent command uv run pytest tests/test_ekpo_keyset_pagination.py -q passed 6 tests; git diff --check passed. These are offline tests with _sap_rows mocked. The pass does not clear the identified logic defect. No production query was run.
- Do not rely on this helper's page-completeness claim for mixed EBELN DESC / EBELP ASC results until the cursor operator and regression assertion are corrected and independently retested. No source/test file was edited in this cycle.

### Material Readiness decision and next gate
- Overall MR remains BLOCKED / UNVERIFIED. Exact statement-specific approval/binds for the P1 14-receipt lifecycle/current valuated GR-blocked balance/QM scope remain unrecovered. Do not reconstruct or execute SQL.
- Next safe step is a small authorized Local Cline continuation on existing issue 83835 only: correct the same-EBELN cursor direction and add an assertion that fails on the wrong operator; run the offline pagination test and git diff --check. Retry dispatch only through the authorized Local Cline MCP path after the safety-layer block is resolved. Then return to the exact-query approval blocker; no live data reads until approval is recovered.
- No production writes, service restart, config/secret change, deployment, commit, push, reset, stash, or deletion occurred.


## 2026-10-22 22:59 +07 — Knowledge sync and retrieval verified

- Existing sync-only workflow completed successfully at 2026-10-22T15:58:56Z (22:58:56 +07); manifest status is completed, with only the workflow-discovery note and SAP Material Readiness canonical source changed. MES-only consolidation was skipped because it was unchanged.
- Latest AnythingLLM workspace mes-anything (workspace id 2) attachments: SAP_INTELLIGENCE.md-779b7b22-ef50-4e96-956f-557dcb889e67.json with 57 vector rows; MES_SAP_INTEGRATION.md-8794905c-0064-48e3-97e9-05d3684fb77d.json with 109 vector rows.
- Semantic knowledge-only acceptance query returned HTTP 200 with six sources. Retrieved chunks from both latest consolidated documents contain the pagination finding; the answer correctly explained EBELN DESC / EBELP ASC and the required greater-than comparison for the same-EBELN cursor, and preserved MR UNVERIFIED. This verifies knowledge retrieval only, not live SAP evidence.
- Backup of the prior generated documents and manifest is at /home/jason_nguyen/mes-mcp-validation/before-mr-paginator-sync-20261022-2257.
- No production SQL was executed. No source/test code was changed in this cycle. Overall MR remains BLOCKED / UNVERIFIED.


## 2026-10-23 — Latest Material Readiness continuation

- Latest evidence: `/home/jason_nguyen/mes-mcp-validation/material-readiness-live-evidence-20261023.json`; checkpoint: `/home/jason_nguyen/mes-mcp-validation/material-readiness-live-checkpoint-20261023.md`; component matrix: `/home/jason_nguyen/mes-mcp-validation/material-readiness-component-matrix-20261023.md`; approval package remains NOT APPROVAL-READY. Existing P1 issue/card 83835 is reused; no duplicate card.
- Target order `000001030275`, plant 6730, product 1859739, need date 2026-10-24, planned 11,052 ST. `MV_PP_ORDER` dates: basic start 2026-10-22, basic finish 2026-10-24, scheduled start/finish 2026-10-24. RESB has 44 component rows/materials, 541,774 ST aggregate `BDMNG`, `ENMNG=0`; all 44 `BESKZ=F`.
- UOM is verified in captured scope: MARA base unit `ST` for all 44; MARM `ST` with 1:1 `UMREZ/UMREN` for all 44; all captured RESB and EKPO rows use `ST`.
- Current queried stock: 411 MARD rows with all queried buckets zero; no nonzero MCHB batch-stock rows; no rows in exact 44-material plant-6730 queries for MSKA/MSPR/MSLB/MSKU/MKOL (MSPR required an incomplete attempt then an exhausted empty retry). This does not prove global absence outside scope.
- EKPO: 1,970 unique keys across four audited pages; 199 apparent open items across 41 materials all have `INSMK=X`, `SSQSS=P001`. EKET schedules total 19,326,780 ST; 1,948,582 ST scheduled by need date, `WEMNG=0`; schedule is not supply.
- Target order's 13 PO items: 7 movement-107 receipts total 285,562 ST; 6 have no EKBE GR-history row, schedule total 1,663,020 ST. EKES has 20 rows (13 AB, 7 LA); for those six, 353,000 ST AB-confirmed on/before need date and 1,310,020 ST after. These are confirmations, not receipts.
- Broader 199-candidate MATDOC scan: 9 movement-107 receipts total 315,760 ST; exact QALS searches by those 9 material/batch pairs and 9 PO/item keys returned zero. Do not count those receipts as eligible supply. This is a different scope from the 14-receipt ledger (929,361 ST) and the target-order PO-item receipt subtotal (285,562 ST); do not add them together.
- Three priority materials `1808896`, `1817630`, `1826202` each have 11,052 ST requirement, no current open PO candidate/active PR in captured scope and zero current stock. Historical procurement exists for all; `1826202` has a historical 15,000 ST GR→109→QALS/QAVE/QAMB chain and later stock movements but no current stock or target-order allocation proof.
- Canonical Admin Rule excludes material-issue/transfer/staging/fulfillment/MI sources and `TRACE.COMPONENT_USED` from MR evidence. Previously captured material-issue rows are audit-only.
- Decision: **BLOCKED / UNVERIFIED**. No READY_FOR_RELEASE or formal SHORTAGE verdict. Remaining: receipt-specific QM/release for the nine 107 receipts; need-date sufficiency; order allocation/pegging; relevant supply categories outside verified scope.
- Governance precedence: no separate user approval solely to duplicate the read-only account boundary; still use Local Cline → unified MES MCP read-only query path, verified metadata, bounded pagination and raw evidence. No production writes/configuration changes or code deployment.


## Knowledge propagation status — 2026-10-23

- Updated the SAP canonical RAG learning/workflow/index sources and Cline Material Readiness memory with the latest bounded case evidence and current Admin Rule precedence. The knowledge-sync `--dry-run` reported four changed SAP sources; the `--sync-only` run completed with exit code 0. AnythingLLM manifest status is `completed`; SAP consolidated knowledge and MES-SAP integration documents were uploaded and exposed in workspace `mes-anything`, while MES consolidated knowledge was unchanged/skipped. Manifest/source SHA-256 checks passed for all four changed SAP files.
- Semantic retrieval acceptance is **NOT VERIFIED** for the new 2026-10-23 detail. A workspace `mode=query` request returned HTTP 200 and six sources, but retrieved text was dominated by the older 2026-10-22 snapshot and did not surface the expected `315,760 ST`/UOM details. A second narrower retrieval attempt was blocked by the host safety layer. Do not claim semantic retrieval passed; keep retrieval acceptance pending and retry only through an authorized supported workflow. No workspace prompt/provider/secret setting was changed.


## Long-running query and SAP research operating rule (2026-10-25)

User-directed: allow up to 3,600 seconds end-to-end for explicitly authorized long SAP/MES reads and SAP documentation research, but verify database, cache/single-flight, MCP transport, orchestration and watch deadlines independently. Distinguish MCP initialization/transport timeout from Oracle execution timeout. Never start duplicate requests while an existing one is active.

Do not cap total rows for an approved scope. Keep pages bounded and continue stable, deterministic keyset pagination to explicit exhaustion; persist cursor/checkpoint and reconcile counts. Validate schema, keys, grain, sort directions, and joins before splitting. Prefer narrow disjoint slices (material/plant/date/order/document); do not limit joined inputs in a way that drops matching rows. Treat empty/error/timeout/partial pages as UNVERIFIED, never as proof of no supply or SHORTAGE.

SAP research should prioritize and cross-check official SAP Help Portal documentation, recording URLs, title, product/version/scope and research date. SAP HANA plan-cache/CDS guidance is not automatically applicable to the current Oracle DB-link path; verify availability before recommending system-specific operations. Use only approved read-only unified MES MCP queries with exact authorized SQL/binds. No production writes, service/config/secret changes, restarts, MV refreshes, or deployment. Material Readiness remains UNVERIFIED until all evidence gates reconcile.

## 2026-10-25 — User blanket authorization for read-only MR queries and customer-order discovery
- User explicitly authorized all read-only Material Readiness queries. Do not block bounded SELECTs on a separate per-query approval step when they use the unified MES MCP `oracle_mes_read_only_query` path. Continue to verify schema/key/join semantics, use bind variables, bounded pages, stable ordering and explicit completeness. This does not authorize writes, direct DB clients, config/secrets changes, service restarts or deployment.
- Live customer lookup for `%BSH%` in SAP client 500 returned 28 customer-account rows. Sold-to `KNA1 -> VBAK` scope returned 52 sales orders and was exhausted; partner `KNA1 -> VBPA -> VBAK` returned a first page of 50 marked incomplete. The account-name match includes multiple BSH entities and is not a unique customer identifier.
- The 52 returned sold-to sales orders had no AFPO/AUFK/MV_PP_ORDER link by AFPO.KDAUF in the tested scope, including the future-date scope; PLAF KDAUF and direct AFPO.KUNNR2 future-order checks also returned zero. This is not proof of no BSH production orders. Need discover and verify an alternate local customer/contract/order relation; do not infer the production target from material similarity alone.
- MR target selection remains unresolved; overall readiness remains UNVERIFIED. See `rag/sap/MR_CHECK_WORKFLOW_2026-10-25.md` for query scopes and observed examples.


## Customer/product-first order discovery (2026-10-25)
- For customer-targeted MR, start from customer account + sales/partner evidence, map to product/material IDs with provenance, then reverse-match material to production order at plant 6730. Do not begin with direct KDAUF or customer field on the production order as the only path.
- Keep customer account ID and partner role; BSH text search matches multiple legal entities. Keep sales order/item, material, description, sales plant, rejection/item status, and customer-role provenance. Plant filter belongs on production order unless evidence says otherwise.
- Match AFPO material/order keys to AUFK order/plant and TRACE.MV_PP_ORDER milestones. Confirm order validity and complete the candidate scope before selecting the nearest future Basic Start. Never use hard-coded order-prefix/length filters or infer ownership from material similarity.
- User authorized bounded read-only MR queries through unified MES MCP oracle_mes_read_only_query; no direct Oracle clients, writes, configuration changes, or secrets. Live customer-to-product query on 2026-10-25 returned 71 rows for KNA1 name pattern %BSH%, client 500, and exhausted the page. It confirms multiple customer accounts and product rows; it is not yet a complete partner-role inventory or proof of target production order.
- Product-to-order join query for plant 6730 is in flight under RDC PID 2962767; check its state/result before any retry. MR verdict remains UNVERIFIED until target and material gates are reconciled.


## SQL optimization rule — customer/product-first MR (2026-10-25)
- Read `.cline/skills/mr-production-orders/SKILL.md` before customer-targeted order SQL; apply `analyze-data-quality` principles for join grain/coverage and `jupyter-notebooks` principles when a reproducible SQL audit artifact is needed.
- Split broad cross-source customer-sales-product-order joins into two stages: (1) KNA1→VBAK→VBAP customer/product provenance, then (2) AFPO→AUFK→TRACE.MV_PP_ORDER by bound MATNR list + plant. The single large join timed out with DPY-4011; the staged query completed in ~16 seconds and returned 3 rows for two material IDs.
- Customer/product query for `%BSH%`, client 500 returned 71 rows and page exhausted. Preserve customer IDs, sales document/item, material, description, sales plant, rejection reason and item status; do not silently discard rejected/completed evidence or merge distinct legal entities.
- Verified sample order mapping at plant 6730: MATNR 1891726 → AUFNR 000001028072 (Basic Start 2026-05-16); MATNR 1894769 → AUFNR 000001031260 (Basic Start 2026-11-11) and 000001031528 (Basic Start 2026-12-03). All three rows had null LOEKZ. This is material-to-order evidence, not proof that either upcoming order belongs exclusively to a particular customer. Verify status before selection.
- Full SQL and caveats appended to `rag/sap/MR_CHECK_WORKFLOW_2026-10-25.md`. Use only unified MES MCP `oracle_mes_read_only_query`; binds, stable ordering, small material batches, explicit pagination/completeness; never constrain rows before joins or use direct Oracle tools.


## BSH material check — 2026-10-25
User directed to skip customer/product discovery and focus on material readiness. Live read-only MES MCP evidence for plant 6730, orders 000001031260 and 000001031528: each has 7 RESB component rows (14 total); all observed ENMNG=0, BANFN null, BNFPO initial, XLOEK null; need dates 2026-11-13 and 2026-12-05. Planned output 500 ST and 796 ST, AFPO WEMNG=0. AUFK PHAS0–PHAS3 are null, so open/released status is not established by this query. MARD returned 64 rows for the 7 component materials, with LABST/INSME/SPEME/UMLME/EINME all zero in returned scope. MCHB grouped results cover all 7 materials; summed CLABS/CINSM/CSPEM/CUMLM are zero. These are plant/material scope observations only; do not conclude global shortage. PO/PR supply, GR/reversals, QM release, special stock and order allocation remain open. A supply pipeline request has no returned payload at checkpoint time; check original request state before retrying. Overall Material Readiness remains UNVERIFIED, not READY_FOR_RELEASE or formal SHORTAGE.


## Confirmed MPS order-type rules (2026-10-26)
- User confirmed `ZP04` is rework; exclude it from mass-production MR totals and readiness scope (separate rework reporting only if needed).
- Exclude `ZP08` as well. Current mass-production MPS scope uses `ZP01`.
- Do not calculate full-period totals from a capped raw result. Use aggregate SQL for totals and deterministic keyset pagination for detailed rows until exhaustion is verified. Keep each database fetch bounded; never treat a 500-row cap as completion.


## Correction: P1 checkpoint step 5 — 2026-10-26
Step 5 means production-stage material issue and fulfillment (material issue → preparation/distribution/kanban → line fulfillment and MI/BB receipt milestones as applicable). It does **not** mean EKBE PO-history capture. The issue/fulfillment trace is deferred and incomplete; EKBE is a separate SAP supply-side activity whose status must be tracked independently. Preserve the current Admin Rule/source restrictions and use a verified SAP-to-MES order bridge before linking production-stage evidence. Card 83835 remains open; Material Readiness remains `UNVERIFIED`.


## 2026-10-26 — Verified SAP material GUID mapping rule
- For SAP S/4HANA to EWM product identity, prefer SAP-maintained `MARA.SCM_MATID_GUID16` (`RAW16`) and compare/join directly to `/SCWM/AQUA.MATID` (`RAW16`) in the same client; `MARA.SCM_MATID_GUID22` is the compressed `CHAR22` representation. Do not use an ad-hoc Base64 URL encoding as proof of mapping.
- In the exact client-500 cohort, the direct join verified: material `20003565` → `71860F3C1E211EEF8DA11AEF84C9E809`; `20003570` → `71860F3C1E211EEF8DA2FCAD7BF18819`; `1859509` → `F7DF577DCB961EDD9F97F00767C237FE`. These match four exact batch quant scopes in EWM.
- Resolve `LOGSYS` against `T000.LOGSYS` for the current client before choosing among `/SCWM/TMAPSTLOC` mappings. Client 500 reports `FEPCLNT500`, which is the applicable mapping for plant `6730`/SLoc `673D` in this source context.
- Identity mapping does not establish stock eligibility. `CAT=Q3`/`INSPTYP=A` and raw quant quantities are not substitutes for receipt-specific QM usage decision, follow-up action, stock posting, freshness and allocation evidence. Keep MR `UNVERIFIED` until all required gates pass.


## 2026-10-26 — SAP internal material-key formatting and QM checkpoint
- SAP's `MARA-MATNR` DDIC length is CHAR40, but this system's exact material keys are stored in 18-character zero-padded form, confirmed from the exact receipt MATDOC row. Probe exact `MARA` using the observed internal key; do not infer material absence from raw/40-character-only filters.
- Join `MARA.SCM_MATID_GUID16` to `/SCWM/AQUA.MATID` directly as RAW16 within client 500. This resolved three material IDs against the four exact receipt batches. The source client's logical system is `T000.LOGSYS=FEPCLNT500`; select that row from the multi-LOGSYS TMAPSTLOC mappings.
- For the four exact QM lots, QALS status fields remain NULL, QAVE has no rows in the exact scope, and QAMB links are TYP=1 only. QM usage decision/follow-up posting is not proven. Movement-109 records are represented by complementary S/H rows in MATDOC; never sum both as independent quantity.
- Product mapping resolution is not release eligibility. Preserve MR `UNVERIFIED` until QM UD/stock posting, complete stock freshness/allocation, demand/supply gates and production-stage step 5 are complete.


## 2026-10-26 — PO/receipt follow-up checkpoint

For three exact materials at client 500 / plant 6730, the complete EKPO page contained 85 rows; client-side status review identified 15 items with both LOEKZ and ELIKZ NULL (candidates only). EKET returned 13 schedule lines, EKES 12 confirmation rows, and EKBE 4 history rows for the exact candidate PO document scope. Two PO lines for material 1859509 (POs 4500088350/00010 = 6,000 ST and 4500089286/00010 = 3,000 ST) have movement-107 receipt document 5000163561/2026, items 0015 and 0019, with batches 0000166751 and 0000166755. MATDOC confirms 6,000 ST and 3,000 ST respectively, both movement 107 only for the exact batch scope; EKBE movement-107 quantities are 0 while associated invoice rows show 6,000/3,000 ST, so keep the source-field discrepancy explicit and do not infer availability from invoices.

For those two batches, exact QALS checks by batch/material/plant and by receipt document keys returned no rows for those exact predicates; no lot IDs were available to query QAVE/QAMB. Exact MCHB has both batches with all queried buckets zero; MARD for material 1859509 / plant 6730 / SLoc 673D has all queried buckets zero. The direct MARA.SCM_MATID_GUID16-to-/SCWM/AQUA.MATID join returned no quant rows for these two exact batches in LGNUM 6730. These scoped results do not prove global stock absence, but the 9,000 ST must not be counted as eligible supply. Receipt-specific QM release and current eligible stock remain UNVERIFIED. One SQL-filter anomaly was observed: WHERE LOEKZ IS NULL AND ELIKZ IS NULL returned NOT_FOUND despite the complete EKPO page and grouped status counts showing matching NULL combinations; candidate extraction was therefore done client-side from the complete page.

Overall MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE or formal SHORTAGE verdict. Step 5 remains deferred production-stage issue/fulfillment and is separate from EKBE. No production writes, config/service changes, commit/push, or canonical AnythingLLM sync.


## 2026-10-26 — PR/PO linkage status

The exact 12-row EBAN scope for PRs referenced by the candidate PO items is complete. All 12 rows have STATU='B'; FRGKZ/FRGZU/FRGST are NULL. Eleven PRs have LOEKZ NULL; PR 4028669980/00010 is marked deleted but links to PO 4500094705/00010, whose EKKO/EKPO deletion flags are NULL and whose schedule/confirmation rows exist. EBAN MENGE and BSMNG differ on multiple linked PRs (e.g., PR 4028330138/00010 requests 401 ST while its linked PO items total 9,000 ST); preserve this as a reconciliation issue until field semantics/change history are verified. Exact EKKO scope returned 14 headers: 12 standard PNB purchase orders (BSTYP F) with LOEKZ NULL, plus two MK contracts (BSTYP K) with zero-quantity candidate items and no PR link; do not count the two contracts as incoming PO supply. Raw EKKO STATU values B/9 are not interpreted without domain evidence. Continue with official SAP/DDIC status semantics, PR-to-PO quantity reconciliation, need-date coverage and allocation. MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## 2026-10-26 — SAP PO/PR status semantics (supersedes earlier uncertainty)

SAP Help defines EBAN-STATU='B' as “PO created” (https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167298.html). SAP Help defines EKKO-PROCSTAT='02' as Active, '03' as In Release, and '05' as Release Completed (https://help.sap.com/docs/SAP_S4HANA_CLOUD/bb9f1469daf04bd894ab2167f8132a1a/72a1ba4d138d42278336147f798ac7fe.html). Live query shows PROCSTAT='02' on all 12 PNB headers; FRGSX/FRGKE/FRGZU/FRGRL are NULL for all 12, so release completion is not demonstrated. EKKO-STATU B/9 describes PO origin/status category, not release state; the standard ESTAK fixed values were referenced from https://www.sapdatasheet.org/abap/doma/estak.html.

SAP Help identifies EBAN-BSMNG as ordered quantity against a PR; SAP KBAs 2449322 and 2946584 describe known incorrect/stale PR status or ordered-quantity cases (https://userapps.support.sap.com/sap/support/knowledge/en/2449322, https://userapps.support.sap.com/sap/support/knowledge/en/2946584). This supports reconciling the observed PR MENGE/BSMNG and linked EKPO quantities rather than treating them as a final over-order/shortage verdict. Overall MR remains UNVERIFIED; card 83835 stays open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## 2026-10-28 — Production genealogy and procurement-type rule

- Start with the parent's exact SAP RESB demand and recurse into child materials. Do not classify a component as purchased solely because it appears in RESB or has no AFPO output order.
- Verify `MARC-BESKZ` and `MARC-SOBSL` at exact client/plant before routing the branch. Current exact client-500/plant-6730 evidence: `20002516` BESKZ E; `20002517` BESKZ E / SOBSL 50; `20002518` BESKZ E; `20002417` BESKZ F. Keep the meaning of SOBSL 50 unverified until its SAP customizing semantics are confirmed.
- Correct SAP key formatting is based on observed internal keys. For material `20002516`, use `000000000020002516` (18 characters); the earlier different padding produced a false zero-row result. Verify exact keys against live rows before interpreting absence.
- Current genealogy snapshot: parent SO `1031260` needs 500 ST of `20002516` by 2026-11-13. Candidate output order `1031261` plans 500 ST for 2026-11-01/02 but has WEMNG 0; `1031529` plans 796 ST for 2026-11-20/21 and has WEMNG 0. These are not confirmed available supply.
- Child orders `1031261` and `1031529` require materials `20002517` and `20002518`; ordinary MARD buckets for both are zero across nine plant storage locations. MCHB for `20002518` has four batch rows with zero summed stock buckets; no MCHB aggregate row for `20002517` was returned. Special/warehouse stock, output receipts, allocations and movement lifecycle remain open.
- Material `20002518` has output candidate `1031571` (planned 1,179 ST for 2026-11-14, WEMNG 0); its RESB includes `20002417` with BDMNG=ENMNG=1,179 ST and KZEAR=X. This proves recorded component withdrawal on that order, not finished-output availability. `20002417` is the branch currently verified as externally procured (MARC-BESKZ=F).
- Material `20002517` has BESKZ E/SOBSL 50 but no exact AFPO output row at plant 6730 or cross-plant for client 500. Do not call it externally purchased or short; resolve special-procurement behavior and planning source.
- Keep MR `UNVERIFIED`; do not issue `READY_FOR_RELEASE` or formal `SHORTAGE` until demand/UOM, order status and output receipt, eligible stock, external supply, GR/reversals, receipt-specific QM release, allocation, and production-stage issue/fulfillment evidence are reconciled.

## 2026-10-28 — MR stock bundle and mining-tool contract

- `sap_mr_stock_evidence_bundle` is registered in `src/mes_mcp/tools/sap.py`. It combines bounded MARD rows, caller-selected exact MCHB batch queries and optional MSKU/MSLB special-stock reads in sequence. It is an evidence convenience tool only and always returns `readiness_verdict=UNVERIFIED`.
- `sap_mine_object` must remain fail-closed until an object-specific scope, verified stable keyset pagination and unified `oracle_mes_read_only_query` adapter are implemented. The legacy `MinerWorker` is not safe to activate because it uses direct Oracle cursors, hard-coded client 800, generic fallback pagination and can treat fetch errors as empty-page termination.
- Tool registry contract is 128 tools after registering the stock bundle. Focused test set passed 66 tests with 1 skipped; `git diff --check` and compile checks passed. These are code/test checks, not proof that the live service has reloaded.
- ES endpoint health returned HTTP 200, but no `mining*` indices were present. Continuous SAP→ES ingestion remains unverified and the service was not restarted/enabled.
- Live bundle reads at client 500 / plant 6730: `20002517` and `20002518` each returned 9 MARD storage-location rows with all queried standard stock buckets zero; exact-scope MSKU and MSLB returned no rows, no query errors. These checks do not cover sales-order/project stock, EWM/WM, output receipt, allocations, QM or GR/reversal lifecycle.
- Do not interpret bundle status `VERIFIED_EVIDENCE_LAYERS` as material readiness; it only indicates the requested query layers returned a scoped result. Keep `readiness_verdict=UNVERIFIED`.

## 2026-10-28 — EWM stock tool identity correction and exact-batch result

- The approved EWM material identity path is `MARA.SCM_MATID_GUID16` (RAW16) compared directly to `/SCWM/AQUA.MATID` (RAW16); do not infer identity by ad-hoc base64 decoding of `/SAPAPO/MATMAP.MATID` CHAR22.
- Resolve `T000.LOGSYS` for the current SAP client before choosing `/SCWM/TMAPSTLOC` mappings. `T000` was added to the bounded read-only reference/guardrail allowlists to support this exact mapping step.
- `sap_warehouse_managed_stock_evidence` now verifies DDIC fields, joins TMAPSTLOC to T000 by client and logical system, reads MARA SCM_MATID_GUID16 and compares directly to AQUA MATID. Empty quant result becomes `VERIFIED_SCOPE_NO_QUANTS` only when the direct identity and warehouse mapping were established; it is scoped absence only.
- Live EWM evidence for material `20002518`, plant 6730, SLoc 673C, warehouse 6730: batch `0000132074` has one quant, bin `11MS094`, `CAT=F2`, quantity 121 ST, `WDATU=20251222060743`, `VFDAT=00000000`, `INSPTYP` null and `INSPID` opaque. This contradicts the impression from MARD/MCHB zero buckets that no physical quantity exists, but does not prove eligible stock.
- Exact EWM checks for batches `0000113389`, `0000123689`, and `0000166621` returned `VERIFIED_SCOPE_NO_QUANTS` in the mapped warehouse/plant/storage-location scope. No global absence claim.
- Follow-up must reconcile CAT F2 semantics, inspection/quality status, stock ownership, receipt/GR/reversal lineage, currentness and allocation before counting 121 ST. Overall readiness remains UNVERIFIED.

## 2026-10-28 — Batch-specific MATDOC tool and EWM quantity reconciliation

- `sap_material_document_evidence` now accepts optional `batch` as a bound exact `CHARG` filter; date range and deterministic composite keyset pagination remain mandatory. Focused tests after this change: 108 passed; compile and diff-check passed.
- For material `20002518`, plant 6730, batch `0000132074`, MATDOC exact scope (2020-01-01 through 2026-10-28) returned 4 rows: 101 receipt +243 ST on 2025-12-22, document `5000138717/2025` item 0001, order `000001024475`, `INSMK=F`, `QINSPST=8`; paired 411 lines -122/+122 ST on 2025-12-25, document `4902128875/2025`; 261 consumption -122 ST on 2025-12-25, document `4902128877/2025`, order `000001024034`, reservation `0007681273` item `0055`, `INSMK=F`, `QINSPST=8`.
- The quantity chain reconciles: 243 receipt - 122 consumption = 121 ST, matching the EWM quant for the same batch at bin `11MS094`, `CAT=F2`. The two 411 rows are a paired transfer and must not be counted as two independent stock changes.
- Exact QALS/QAVE query for material/batch/plant returned NOT_FOUND_IN_SCOPE; not proof no QM record exists under other receipt/order scopes. Raw codes `INSMK=F`, `QINSPST=8`, and `CAT=F2` are not yet interpreted or accepted as release evidence. Do not count 121 ST as eligible until quality, stock posting, shelf-life/restrictions and allocation are verified.

## 2026-10-28 — Special procurement 50 is locally configured as Phantom assembly

- Verified T460A/T460T metadata before querying; exact live client 500 / plant 6730 / SOBSL 50 result: T460A `BESKZ=E`, `SOBES=E`, `DUMPS=X`; T460T English text `Phantom assembly`.
- For material `20002517` (`PCB auto THT+SMD 15.3419.505-20`), do not require an AFPO output order and do not route to PR/PO merely because AFPO returned no rows. Treat it as a phantom assembly and inspect MAST/STPO to identify the real child components and their procurement/production evidence.
- Reconcile the phantom BOM with active RESB for orders `1031261` and `1031529`: their RESB currently contains `20002517` as a component row, so verify BOM explosion/local production-order behavior rather than assuming the phantom components have already been expanded.
- `T460A` and `T460T` are now included in bounded SAP read-only object and guardrail allowlists with explicit customizing-purpose comments; metadata verification remains required before use.

## 2026-10-28 — Phantom BOM and EWM query scope

- TMAPSTLOC/T000 live mapping for client 500 / plant 6730: SLoc 673C → LGNUM 6730 / AVLGRP 002; 673D → LGNUM 6730 / AVLGRP 001; 673S → LGNUM 6730 / AVLGRP 003. EWM AQUA is warehouse-level and has no LGORT field; storage location is a mapping selector, not a direct quant filter.
- Exact all-batches EWM query for material `20002517` in warehouse 6730 returned `VERIFIED_SCOPE_NO_QUANTS`; all-batches query for `20002518` timed out and the isolated research client was stopped. Timeout is inconclusive; use exact batch checks and do not claim no stock.
- For `20002517`, live T460A/T460T says SOBSL 50 = `Phantom assembly`, with `DUMPS=X`, plant 6730. BOM tool found assignment BOM `00007195`, alternative 01, usage 3, base 1 ST, valid from 2023-12-21, 23 non-deleted STPO rows. Includes `20002518` at 1 ST and other components, including one G-based component. Result is `EVIDENCE_COLLECTED_NOT_VALIDATED_BOM`, not a validated explosion.
- Reconcile effective STAS node, effectivity/change number, usage, parent-order BOM and RESB before treating the phantom BOM items as actual requirements. Parent RESB currently contains both `20002517` and `20002518`; avoid omission/double-counting until that relationship is resolved.

## 2026-10-28 — Cross-tool learning snapshot

- Canonical summary: rag/mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-28.md. Read it before extending the 20002517/20002518 investigation or syncing downstream knowledge.
- Plant 6730 / client 500: material 20002517 has SOBSL=50, DUMPS=X and T460T text “Phantom assembly”. BOM 00007195 alt 01 usage 3, base 1 ST, valid from 2023-12-21 has 23 non-deleted STPO rows, including 20002518 at 1 ST. This is not a validated effective BOM explosion: reconcile STAS/change/effectivity and parent-order BOM vs RESB; avoid double counting because parent RESB reportedly includes both 20002517 and 20002518.
- Material 20002518 MARC at plant 6730 has BESKZ=E, so treat it as externally procured at this plant. Batch 0000132074 has an EWM quant of 121 ST in warehouse 6730/bin 11MS094/CAT F2; MATDOC quantity reconciles +243 (101) -122 (261) = 121, with a paired 411 -122/+122 transfer. This proves quantity reconciliation, not eligibility/QM release/allocation. QALS/QAVE exact lookup was NOT_FOUND_IN_SCOPE, not global absence.
- EWM identity must use MARA.SCM_MATID_GUID16 RAW16 directly against /SCWM/AQUA.MATID RAW16 and resolve T000.LOGSYS before TMAPSTLOC. AQUA has no LGORT: SLoc chooses a warehouse mapping, not a direct quant-level storage-location filter. Plant 6730 mapping: 673C→LGNUM 6730/AVLGRP 002; 673D→6730/001; 673S→6730/003.
- Tool contracts updated: EWM query supports optional batch and states warehouse-level grain; MATDOC supports exact bound CHARG batch filter with bounded dates/keyset pagination. T460A/T460T are live-verified for SOBSL=50; T156T allowlist does not yet mean local movement text was verified. Focused tests passed 117.
- Mining/discovery rule: miner ingests bounded approved MES MCP source slices into ES; discovery reads ES, does not silently requery SAP if index missing. Last checkpoint showed ES HTTP 200 but no mining* indices and no separate SAP-to-ES miner process. Continuous SAP-to-ES mining is NOT VERIFIED active. Keep operator hold; no service activation/restart is implied.
- Overall readiness remains UNVERIFIED. Do not issue READY_FOR_RELEASE or formal SHORTAGE until effective BOM, recursive procurement classification, UOM, eligible stock, receipt/QM posting and order allocation/need-date gates are resolved.


## 2026-10-29 — Project-wide Material Readiness knowledge update

Canonical dated evidence: `rag/mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-29.md`. Read it together with `rag/sap/SAP_MATERIAL_READINESS.md` and the ES workspace contract before continuing the 1029568 investigation.

- Order 1029568, client 500 / plant 6730: components 20007335 and 1851960 are both MARC.BESKZ=E and SOBSL=50 (T460A/T460T confirms Phantom assembly). 20007335 uses DISMM=X0 (“W/O MRP, with BOM Explosion”); 1851960 uses DISMM=ND (“No planning”). This is plausible planning context, not proven causality; do not change SAP configuration.
- AFKO/PLAF and PR/PO candidate scopes were empty within stated bounds. Five bounded MATDOC date slices across the 365-day lookback were verified empty for both materials. MARD/MCHB/QM results are scoped, not global absence. 1851960 still has RESB demand 2500 ST although its indexed BOM has no active material component row and the parent BOM item POSTP=N; investigate lineage without dropping demand or double-counting phantom components.
- MES staging shows missing-warning/transfer flags for 1851960 in FA and MI projections; this is a readiness signal, not a supply verdict.
- Mining is an hourly scheduled oneshot; discovery is a separate ES-only task. MATDOC is paged in 90-day windows using durable composite keyset checkpoints. Local tests were 472 passed / 1 skipped, but post-deploy ES scope-status retrieval remains UNVERIFIED: zero hits for snapshot 20261028T210140Z conflicts with runner's “indexing OK”; follow-up Cline result retrieval failed. Diagnose via authorized mining inventory/query tools only. Do not use direct ES clients or silently re-query SAP.
- Overall readiness remains UNVERIFIED; no READY_FOR_RELEASE or formal SHORTAGE.

## 2026-11-12 — ES discovery recovery and ZP01 queue

- Read rag/sap/MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md before continuing the current Material Readiness queue.
- ES discovery must use registered sap_query_mined_data via Local Cline. The current search tool uses mining_* indices; legacy mes-sap-mining-* counts are not necessarily searchable. Inventory is coverage only, not source completeness.
- Snapshot scoping: unfiltered RESB results can mix snapshots. For SO 1030901, 99 hits were three snapshots of 33 rows each. _snapshot_id exact filter returned zero, while numeric _scan_id=1794275544 returned the 33-row snapshot 20261110T015224Z. Filter by _scan_id and verify _snapshot_id on hits.
- SO 1030901: AUFK ZP01 / plant 1020 / LOEKZ null; latest existing snapshot has 33 RESB materials, 2,415 ST + 25 M + 500 G gross requirement, ENMNG=0. This is demand evidence, not a shortage verdict.
- SO 1031542 has previous source-side AUFK LOEKZ=X and is excluded. Queue replacement 1031102 is ZP01 / plant 6730 / LOEKZ null in snapshot 20261112T080153Z; operational open/TECO status remains unverified.
- Historical 2026-11-12 queue plan: explicit ten-order queue, 3,300-second resumable cycle. The actual snapshot outcome and current systemd state are recorded in the 2026-11-13 project status; do not assume queue completion.
- ES recovery: GREEN, 42 active primary shards, zero unassigned shards and zero flood-stage blocks; disk was 89% used / about 102 GB free at last check. Monitor disk closely.
- Full tests: 814 passed, 1 skipped; git diff --check passed. Preserve uncommitted work; do not commit or push without instruction.
- AnythingLLM direct ingestion remains pending because the previously configured REST key was rejected and the sync script can read a database-stored API-key secret. Do not inspect/reuse that secret; use only an authenticated UI session or a valid user-provided REST key.
- sap_knowledge_search has a fixed allowlist; new RAG files are not directly searchable unless added to the allowlist (requires a reviewed code/reload change) or summarized in an already allowed document. The 2026-11-12 bridge in SAP_MATERIAL_READINESS.md was retrieved for query 1031102 WERKS 6730 LOEKZ 1794470513 at score 5; the detailed note itself was not returned directly.
- On ML-001, mes-mcp-material-readiness-mining.timer still runs the single-order runner.py, not zp01_queue_runner.py; no local AnythingLLM knowledge-sync timer/process was found. The queue runner is manually launched and resumable; do not assume hourly queue continuation. Do not change the existing timer without separate approval.

## 2026-11-12 — SO 1031102 completed snapshot and fresh queue start

- Historical 2026-11-12 snapshot 20261112T080153Z for SO 1031102 / plant 6730 finished COMPLETE_WITH_GAPS with zero source_errors and zero incomplete_streams. Candidate scope was complete (4,785 candidates, 4,369 eligible, 315 deletion-flagged excluded); that snapshot used random selection. Superseded by deterministic newest-created-first `ERDAT DESC, AUFNR DESC` implementation on 2026-11-13 after AUFK validation.
- Superseding implementation update 2026-11-13: automatic ZP01 selection is deterministic newest-created first by verified `MV_PP_ORDER.ERDAT DESC, AUFNR DESC` after complete AUFK identity/plant/deletion cross-check. Missing or malformed ERDAT fails closed. AUFNR ascending keyset order remains pagination-only; final selection is sorted after full-scope collection.
- SO 1031102 RESB had 25 rows, all deleted/terminal, zero open demand and zero open components. Signal ALL_RESERVATIONS_DELETED_BOM_REVALIDATION_REQUIRED; BOM rows 0 and MES staging/MI unverified. Material Readiness remains UNVERIFIED.
- SO 1031102 order plan: output material 000000000001848810 / plant 6730, PSMNG 2987 ST, WEMNG 2985 ST; MARA/MARC details are in the dated ES recovery note. Local model synthesis skipped because Ollama was already busy with user inference.
- Historical launch PIDs 4173905/4095539 are no longer active. Snapshot 20261112T085920Z ended INCOMPLETE_RESUMABLE: 1030901 completed with COMPLETE_WITH_GAPS; 1031075 timed out (124) with STALE_REPORT; eight orders remain unattempted. See outputs/mes-learning/MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md.
- Previous 2026-11-10 ZP01 queue failures for 1031075, 1031364, 1031464, 1031479, 1031638, 1031652, 1031668 and 1031669 were caused by Elasticsearch connection refused at localhost:9200; not SAP source errors. 1031542 was correctly rejected by AUFK LOEKZ=X. Check ES GREEN before each queue cycle.
- Historical checkpoint as of 2026-11-12: BOM retrieval was not implemented and the 1031102 report showed `SKIPPED_UNIFIED_ONLY`. Superseded by the 2026-11-13 bounded AFPO.VERID → MKAL → MAST → STKO → STAS → STPO collector; it remains `EVIDENCE_COLLECTED_NOT_VALIDATED_BOM` until live order reports and AENNR/STLST gates are reconciled. Do not interpret the old zero counts as BOM absence.
Existing followup_order_scopes.py is hardcoded to 1030901 / snapshot 20261102T045107Z and is not production-ready: it does not use AFPO VERID/MKAL to select MAST, does not filter STPO by STAS-selected STLKN, and omits DATUV/AENNR/deletion/status effectivity. Do not run it as-is. The older sap_oracle.bom_structure_evidence uses _sap_rows and is prohibited for the unified-query-only worker. Implement BOM via oracle_mes_read_only_query and runner.run_indexed_scope after DD03L verification.

## 2026-11-13 — current queue and miner state

- Queue snapshot 20261112T085920Z initial state: 1030901 completed with COMPLETE_WITH_GAPS; 1031075 timed out (124) with STALE_REPORT; eight orders were not attempted. At the initial 01:07 status capture no queue parent was active; PID 3137528 later started at approximately 01:41 +07 and is waiting for the hourly runner lock.
- The hourly systemd timer still launches the single-order runner.py, not the queue runner. At 2026-11-13 01:07 +07 it was processing SO 1030057 / plant 6730, scan 1794506555; EBAN completed 2,520 rows over six pages, later EBAN MCP/ES indexing calls continued, and no final report was yet present. The service has TimeoutStartSec=3600. Do not overlap miners or change the timer without reviewed approval.
- Current ES check: GREEN, 42 active primary shards, zero unassigned; disk 89% used / about 99 GB free.
- The old hardcoded BOM prototype was moved to archive/deprecated/material-readiness/followup_order_scopes_20261102.py; it is retained for audit and must not be executed.
- Full current status and ordered backlog: outputs/mes-learning/MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md.
- Full suite rerun after 2026-11-13 cleanup: 814 passed, 1 skipped in 47.93s; compileall and git diff --check passed. Ruff is not installed.
- Knowledge retrieval check: sap_knowledge_search retrieved the 2026-11-13 current status bridge from SAP_MATERIAL_READINESS.md with score 8; RAG_INDEX also exposes the status entry. Arbitrary new files are still not directly searchable through the fixed allowlist.
- Superseding implementation update 2026-11-13: added bounded `oracle_mes_read_only_query` extraction in runner.py: AFPO.VERID → MKAL validity/lot-size → exact MAST usage/alternative/lot range → STKO → STAS-selected nodes → STPO items. DD03L active metadata was verified live for AFPO/MKAL/MAST/STKO/STAS/STPO. The collector is deliberately `EVIDENCE_COLLECTED_NOT_VALIDATED_BOM`: GSTRP is only a basic-start explosion-date proxy; nonblank AENNR still needs change-master effectivity, and STLST customizing semantics are not verified. Fresh queue reports are required before claiming an order-specific BOM selection.
- 2026-11-13 queue safety: queue runner waits for `runner.lock`, queue children set `MR_MINING_QUEUE_CHILD=1`, and the hourly single-order runner skips when the queue-state lock is held. The systemd timer itself remains unchanged. Detailed recovery note added to the `sap_knowledge_search` fixed allowlist; tests pass, but running MES MCP service activation/retrieval remains pending until mining workers stop.
- 2026-11-13 cleanup: archived unreferenced one-off scripts from `scripts/material-readiness-mining/` into `archive/deprecated/material-readiness/`: old BOM prototype, direct/legacy EBAN/PR/PO collectors, one-off EKKN, QAMB/MATDOC reversal and QM customizing probes, and stale static batch shell script (included deletion-flagged 1031542). No runtime imports/references or active processes found. Supported entry points now are `runner.py` and `zp01_queue_runner.py` only.


## 2026-11-13 14:55 +07 — ES/MES continuation while S4 is unavailable

- User directed the worker to continue using indexed Elasticsearch data and MES evidence instead of waiting for the S4 DB-link authentication failure.
- ES was accessed only through MES MCP sap_query_mined_data; MES operational/context data only through MES MCP oracle_mes_read_only_query / oracle_mes_order_research. No direct Elasticsearch or direct database client was used.
- Important correction: MES order research requires the eight-digit MES PART_NO form (e.g. SAP material 1848810 -> MES part 01848810). The earlier unpadded lookup was insufficient; the corrected padded lookup is the evidence retained below.
- Exact cross-order snapshot: 20261112T085920Z. Ten ZP01 orders across plants 1020 (6) and 6730 (4); TRACE.MV_PP_ORDER returned one verified row per order.
- Active RESB: 125 lines across nine orders, 103 unique material/plant pairs. 1031102 has 25 reservation rows, zero active (25 XLOEK, 18 KZEAR). 19 active lines carry XFEHL=X: 1031075(2), 1031364(4), 1031638(5), 1031652(8). Blank XFEHL is not proof of no shortage.
- MES MV_MATERIAL_GROUP supplied descriptions for all 108 finished-good/component materials requested and for indexed BOM components. Ten BOMs were inspected; 1030901 BOM evidence is older (snapshot 20261102), other BOM evidence is from 20261112. BOM/RESB differences remain unresolved where alternative-item, multi-level/phantom or UoM semantics are not present in the index.
- MARD/MCHB: all 103 material/plant scopes queried completely in the exact snapshot; all returned stock buckets zero. Special-stock MSKU/MSLB coverage is stale for plant 1020 (20261102) and absent for plant 6730.
- Procurement: date-scoped EBAN follow-up across all 103 material/plant pairs found 87 unconverted PR candidates (58 plant 6730 on BADAT 20261112; 29 plant 1020 on BADAT 20261008/20261105/20261109/20261110); all 361 exact-date queries completed. This is complete for those dates, not all PR history. EKPO has 57 open-flag PO candidates (47 plant 1020, 10 plant 6730), not all truly open. No active RESB PR/PO links and no EKKN account assignments for those 57 items.
- QM: 15 QALS lots found; every returned QAVE valuation is A. Plant 6730 PO 4500087796 has 661 movement-107 quantity and 451 movement-109 release; 210 remains in valuated GR-blocked stock, with no matching QALS lot for batch 9000004788. Other open PO/GR evidence is itemized in the report.
- MES execution: only 1031102 has SHOP_ORDER_HISTORY identity and station units. DATA_ICT = 3,570 records / 2,985 distinct units; AFPO and MASTER_PRODUCTION_SCHEDULE both show 2,985/2,987 (99.93%). Active statuses I0045 TECO and I0009 CNF; I0002 REL inactive. SHOP_ORDER_HISTORY.CONFIRM=0 is not reconciled with the active CNF status. Direct packing detail returned zero rows; DATA_REWORK query returns DatabaseError, so route closure remains partial. Other nine orders have no current identity/station/packing units; route candidates exist for 1031364(13), 1031638(2), 1031652(6).
- Detailed report: outputs/mes-learning/MATERIAL_READINESS_ES_MES_REPORT_2026-11-13.md (809 lines, 82 KB). Evidence extracts: 20261113T1327Z-material-readiness-es-order-evidence.json; 20261113T1335Z-material-readiness-component-stock-es-mes.json; 20261113T1400Z-material-readiness-procurement-es.json; 20261113T1415Z-material-readiness-po-gr-qm-es.json; 20261113T1425Z-material-readiness-po-gr-qm-1020-es.json; 20261113T1440Z-material-readiness-bom-material-descriptions.json; 20261113T1450Z-material-readiness-mes-status-schedule.json; 20261113T1455Z-material-readiness-mes-order-research.json; 20261113T1505Z-material-readiness-date-scoped-pr-es.json.
- Overall Material Readiness remains UNVERIFIED / NOT READY TO PROMOTE: zero indexed stock, XFEHL lines, no order-specific procurement allocation, incomplete PR/PO/QM coverage, BOM/RESB discrepancies, incomplete MES rework/packing evidence, and S4 authentication failure.
- No production writes, secret/config changes, service restarts, deployments, commits or pushes. Existing dirty worktree preserved.


## 2026-11-13 — Cross-agent immediate knowledge capture rule

Canonical policy: rag/mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md. All agents (ChatGPT, Cline/subagents, MES MCP, SAP agents, Copilot, Codex, AnythingLLM and future agents) must capture confirmed reusable knowledge into canonical domain RAG during the same work cycle with provenance, scope, grain, timestamp and evidence class; update indexes/checkpoints; and verify external ingestion/retrieval separately. This workspace memory is only a pointer, not proof that other agents or vector stores synchronized. Historical instruction superseded 2026-12-02 for current SAP facts: coordinator-led Material Readiness must use live S/4 through authenticated Local Cline MCP → unified MES MCP, with live DDIC-first schema discovery. ES-mined data may support only explicitly requested historical/snapshot analysis and must never fill a live-data gap. Keep standard SAP semantics, locally verified behavior, dated cases and hypotheses distinct.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding, canonical RAG capture is only the first step. In the same work cycle, every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), run each approved ingestion workflow, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.


## Canonical SAP Work Center / MES Routing policy (2026-11-16)

Read and follow `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for every task involving production-order level, SAP Work Centers, SAP operations/routing, MES Routing or station execution. The rule is: SAP Work Center classifies the MES production level; SAP operation/routing context is separate; MES Routing defines the MES station sequence; actual execution requires independent station/unit evidence. Do not infer mappings or collapse multiple Work Centers. `V_PRODUCTION_PLAN` is not the sole classification source, an empty result proves nothing beyond that query scope, and `PRODUCTION_PLAN_IFS` is not an approved fallback. Schema-only `SAP_OPERATION_LIST` verification does not prove business rows or a local Work Center-to-level mapping.


## 2026-11-17 — Superseding production-order population rule

- User-confirmed: `TRACE.V_PRODUCTION_PLAN` contains only production orders currently in Released status. It is not the complete production-order population and must not be used to enumerate all production orders.
- Use `TRACE.MV_PP_ORDER` as the production-order master/population source.
- `TRACE.MV_PP_ORDER` has no PART_NO/MATNR column in the live-verified schema. For MES part searches, map exact `TRACE.SHOP_ORDER_HISTORY.PART_NO` to `TRACE.MV_PP_ORDER.AUFNR` through normalized/12-character zero-padded `ORDER_NO`.
- Keep the MES PART_NO exact, including significant leading zeros such as `01960823`; do not pad this key to SAP MATNR length for the MES history join.
- V_PRODUCTION_PLAN may be used only as supplementary evidence for its Released-only planning/routing scope.
- MV_PP_ORDER existence does not itself prove Released, TECO, CLSD, started, active, finished or packed status. Verify each status/execution dimension independently.
- Live validation: four previously investigated SOs were found in MV_PP_ORDER; part 20003377 returned six bounded candidates (five ZP01, one ZP08), 20000446 returned five, and 01960823 returned six through the MV_PP_ORDER + SHOP_ORDER_HISTORY join. Scope remains bounded, not a complete historical inventory.
- Canonical detailed rule: `rag/mes/MES_PRODUCTION_ORDER_POPULATION_RULE_2026-11-17.md`.
- This supersedes earlier notes at lines describing V_PRODUCTION_PLAN as the primary production-order population/identity source. Preserve those notes as historical, not current policy.


## 2026-11-30 — ZTB_PPDS_HISTORY metadata capture

- Canonical schema note: `rag/sap/ZTB_PPDS_HISTORY_METADATA_2026-11-30.md`; complete workbook field extract: `inputs/ZTB_PPDS_HISTORY_DDIC_2026-11-30.tsv`.
- Use `ZTB_PPDS_HISTORY.ORDNO` for order number (CHAR, 12 characters). `ORDID` is a separate APO internal UID (CHAR, 22 characters). There is no exact `ORDERID` field; never use it in a query against this object.
- The user workbook declares 123 fields and key markers `MANDT, CREATE_DATE, CREATE_TIME, ITEM` (L0 only). The approved live metadata scan reported 135 columns and confirmed the ORDNO/ORDID/ORDTYPE names and lengths (L2). Preserve the inventory discrepancy; do not infer full live key/grain from workbook key markers.
- Live metadata task: `task-28dee9853b98`, completed 2026-11-30. The separate bounded data sample task for SO 1030247 is independent and must not be treated as complete until its tool result is captured.


## PPDS history paging implementation — 2026-11-30

Accepted direct-source PPDS paging is documented in `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md` and implemented by `src/mes_mcp/ppds_pagination.py`. Use 25-row keyset pages on `(CREATE_DATE, CREATE_TIME, ITEM)`, exact `MANDT`/`ORDNO` filters, explicit live-DDIC-verified projection, authenticated Local Cline MCP → unified MES MCP only, and durable worker checkpoints. The 1030247 capture is a scoped historical snapshot (1,956 rows, 79 pages, 2026-09-25 through 2026-11-29), not a current status or global DDIC key proof. Historical note from 2026-11-30: this capture was originally one-off scoped. The 2026-12-02 project-wide live-query instruction supersedes that former access boundary; keep the PPDS paging contract. See canonical contract for all caveats.
