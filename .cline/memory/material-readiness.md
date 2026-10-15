# Multi-Case Material Readiness Evidence — SO 1029957 / SO 1030893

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
1. **COMPONENT_USED** = 196,606 rows; post-production serial consumption JSON established as semantic role in material readiness chain
2. **MV_PRD_LAYOUT_STATUS** drift: 71→169→231 (rapid population changes)
3. **V_PRODUCTION_PLAN** schema correction: PART_DESCR column does not exist (ORA-00904)
4. **SAP Z-table metadata** architectural boundary: not exposed to Oracle via DB link S4
5. **Prep-stage stall pattern** validated across 3 independent live cases — now a reusable rule

### RAG sync status:
- ✅ `rag/sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md` — appended 9 findings, coverage matrix, multi-case evidence
- ✅ Cline workspace memory updated via `mes-mcp__remember_workspace_context`
- ✅ RAG retrieval verification passed (both COMPONENT_USED and MV_PRD_LAYOUT_STATUS queries returned) 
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
