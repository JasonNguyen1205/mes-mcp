---
is_current: false
category: historical_case_learning
event_date: "2026-12-02"
---

# MES/MOM Validated Learning and Unresolved Questions — 2026-12-02

**Status:** `KNOWLEDGE_CAPTURED` (canonical source prepared; downstream ingestion must be verified separately)  
**Evidence cut-off:** 2026-12-02  
**Scope:** MES SO 1030247 / Part 20003377 and the ZP01 ten-order Material Readiness cohort. This is a dated, scope-specific evidence record; it does not replace administrator-confirmed process rules.

<!-- rag-status: current -->

## 1. Evidence and authority model

- `USER_CONFIRMED_RULE`: explicit local business rule confirmed by the process owner.
- `LIVE_ROWS_VERIFIED_FOR_SCOPE`: rows read through authenticated Local Cline MCP → unified MES MCP read-only path for the stated filters and time.
- `MAPPING_VERIFIED`: exact-key relationship reconciled across source objects for the stated scope.
- `CASE_SPECIFIC`: valid only for the named order / Part / snapshot; do not generalize.
- `CANDIDATE`: discovery hint requiring independent identity or effectivity validation.
- `UNVERIFIED`: required semantics or evidence are not established.
- `NOT_FOUND_IN_THIS_SCOPE`: no matching row was found for exact queried keys; not proof of global absence.
- `BLOCKED`: evidence cannot be completed under current access or operational constraints.

Production data remains read-only. No live SAP S/4HANA / `@S4` query was performed for this learning cycle. SAP statements below use only the already-indexed SAP Elasticsearch snapshot dated `2026-11-12T08:59:20Z`.

<!-- rag-status: current -->

## 2. Order identity and MES Part mapping

### 2.1 Order identity — `USER_CONFIRMED_RULE`

- MES `ORDER_NO` and SAP `AUFNR` identify the same production order after safe leading-zero normalization. For SAP `AUFNR`, left-pad to 12 characters for comparison; preserve raw and normalized values in evidence.
- `SHOP_ORDER_HISTORY` is **not** required to prove order identity. It supplies MES Part / Release / Sequence / previous ERP mapping.
- Preserve internal identity `CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO` in filters, joins, grouping and provenance. Do not display `RELEASE_NO` or `SEQUENCE_NO` unless requested.

### 2.2 Part mapping — `USER_CONFIRMED_RULE`

- Never infer MES `PART_NO` from SAP `AFPO.MATNR`. `AFPO.MATNR` is a SAP order-item material candidate only.
- Use `SHOP_ORDER_HISTORY` or a verified `MES_INTERNAL_UID.PART_NO_FA` relationship to establish MES Part identity.
- A route found by searching an `AFPO.MATNR`-derived Part candidate is `CANDIDATE`, not route coverage.

<!-- rag-status: current -->

## 3. Keep planning, routing and execution layers separate

`USER_CONFIRMED_RULE`:

1. `TRACE.ROUTING` — Part-level expected MES station sequence and route revision.
2. `TRACE.V_PRODUCTION_PLAN` — SO-level planning / Work Center projection.
3. SAP order operations and Work Centers — SAP operation context and production-level classification.
4. Actual station / unit execution tables — evidence that a particular unit actually visited or completed a station.

No layer substitutes for another. Do not borrow a route across Parts or assume a route revision is effective without order / release / sequence / date-effectivity evidence. A planning row does not prove station execution; a route row does not prove a unit passed a station.

<!-- rag-status: historical -->

## 4. Case study: SO 1030247 / Part 20003377

All facts in this section are `LIVE_ROWS_VERIFIED_FOR_SCOPE` or `CASE_SPECIFIC` for the exact scope stated; they are not global process rules.

### 4.1 Order and route layers

- `MV_PP_ORDER` and `V_PRODUCTION_PLAN` identify SO / AUFNR `1030247`, plant `6730`, previous ERP `V14`, planned quantity `494`, need date `2026-12-30`.
- `V_PRODUCTION_PLAN` contains four SO-level planning rows: Testing WC `90007`, ATE WC `90013`, Assembly WC `90006`, Packing WC `90008`.
- Part-level `TRACE.ROUTING` contains seven stations: ICT, Pre-Potting, Link, High Voltage, ATE, Final Test, Box Build.
- The four Work Center planning rows and seven MES route stations are distinct layers. Their crosswalk and route effectivity for this order remain unresolved (`UQ-007`).

### 4.2 Cross-order FA-to-PCBA genealogy — `MAPPING_VERIFIED`

For FA SO `1030247` / Part `20003377`:

`MES_INTERNAL_UID` (`ORDER_NO_FA`, `PART_NO_FA`) → `ORDER_NO_PCBA` / `PART_NO_PCBA` (`1030248` / `20007381`) → `PANEL_SIDE_A_UID` + `PANEL_SIDE_B_UID` → `LINK_BARCODE_PANEL` → `PCB_BARCODE` → `DATA_ICT` under the linked PCBA SO / Part.

- There are 353 FA UIDs in the queried scope; all 353 link to PCBA SO `1030248` / Part `20007381`.
- Each of the 353 UID records has a verified panel-side pair that maps through `LINK_BARCODE_PANEL` to a PCBA barcode and at least one `DATA_ICT` record.
- Querying `DATA_ICT` only by the FA order misses this cross-order genealogy. Future MI / PCBA traceability must follow verified genealogy keys rather than assume ICT is recorded against the FA order.

### 4.3 Unit execution and current finished-good state

- All 353 UIDs have evidence rows in `DATA_ATE_PRE_POTTING`, `DATA_HIGH_VOLTAGE` and `DATA_ATE` for this scope.
- Current `FINISHED_GOOD_PS` contains 256 packed units, 18 boxes and 1 pallet. All 256 have HV, ATE and Final Test evidence and at least one Final Test `STATUS=1` row.
- 97 of the 353 UIDs are `NOT_FOUND_IN_THIS_SCOPE` in current `FINISHED_GOOD_PS`. Do not infer that these units are scrapped, failed, unpacked, missing, shipped, or at a particular station.
- Of those 97, 14 have Final Test records. Their latest-attempt raw status distribution is 13 `STATUS=1` and 1 `STATUS=0`; 83 have no Final Test record. `DATA_REWORK` returned no rows in this order scope. Disposition of the 83 and the one latest-`STATUS=0` unit is unresolved.
- Planned quantity 494 versus 353 observed UIDs leaves 141 units outside the current UID / FG population. This is a quantity-reconciliation gap, not proof of missing production.

<!-- rag-status: current -->

### 4.4 `CURRENT_LOCATION` is stale because upstream has not updated it — `USER_CONFIRMED_RULE`

All 353 `MES_INTERNAL_UID` rows had `CURRENT_LOCATION='PRINT-LABEL'` and the same `CREATED_DATE` (`2026-10-19 14:53:25`) in this case. The user clarified on 2026-12-02 that the upstream process has not updated this field. Therefore, its value is stale/non-maintained metadata and must not be interpreted as current station, WIP location, or unit disposition. This clarification resolves UQ-005 as a knowledge question. If the user later requests remediation, separately trace the upstream write/update mechanism; do not infer a current location from this field.

<!-- rag-status: historical -->

### 4.5 Status mapping authority and scope conflict

- All 353 UIDs have PCBA ICT evidence via the genealogy chain. Preserve raw ICT `STATUS` values and all attempts.
- Existing `rag/mes/MES_TEST_DATA_SEMANTICS.md` states that, for its reviewed station datasets, `STATUS=0` means FAIL and `STATUS=1` means PASS. That source is explicitly marked partial and does not establish a universal mapping for every table or every process.
- The unified agent brief separately instructs agents not to globally map raw `STATUS` without an approved mapping. Treat this as an authority / scope conflict to resolve, not as permission to discard the narrower observed mapping.
- 45 of the 97 not-in-FG UIDs have both ICT `STATUS=0` and `STATUS=1` records in the linked PCBA scope. Under the existing station-semantics note this is consistent with mixed outcomes / retest attempts, but attempt identity, first-time semantics and disposition must still be validated.
- Do not extrapolate the ICT / ATS / ATE mapping to Final Test, Rework or other sources unless the exact table is covered by an approved mapping. Keep attempt chronology, first-time / retest, latest status, ever-pass and downstream disposition separate.

## 5. ZP01 ten-order Material Readiness cohort

All findings below are limited to the ten specified orders and the mined snapshot. They do not establish current live SAP state.

- SAP mined `AFPO` snapshot `2026-11-12T08:59:20Z` is marked complete for all ten orders and provides SAP `MATNR`, plant and order-item quantity. `MV_PP_ORDER` / normalized `AUFNR` identity was verified for all ten.
- Only SO `1031102` has a `SHOP_ORDER_HISTORY` MES Part mapping (`01848810`). The other nine lack verified MES Part mapping. Do not substitute `AFPO.MATNR`.
- `V_PRODUCTION_PLAN` returned no exact SO-level rows for all ten. Part-level route coverage for the nine unmapped orders is `UNVERIFIED`.
- No current `MES_INTERNAL_UID` or `FINISHED_GOOD_PS` rows were found for the ten orders in the queried scope (`NOT_FOUND_IN_THIS_SCOPE`).
- SO `1031102`: mined `AFPO.PSMNG=2,987`, `AFPO.WEMNG=2,985`; mined `MATDOC` movement type 261 issue evidence totals `54,061.298`, matching `RESB.ENMNG` for the sampled scope. UOM, movement / reversal handling, order allocation and semantic equivalence still require validation before this is used as readiness proof.
- Other nine orders had `WEMNG=0` and no MATDOC 261 rows in the mined snapshot; planned basic start dates were in January 2027. This is dated mined evidence only.
- Across the ten orders, 125 active `RESB` lines and 100 unique materials were found. Direct PR / PO references were absent in the queried RESB scope.
- The queried `MARD` snapshot showed zero storage stock for the materials. This does **not** prove shortage: snapshot freshness, storage-location coverage, stock categories, batch restrictions, special stock, QM release and order allocation remain to be reconciled.
- A sample PO / GR / QM chain was material-level evidence only; it did not prove order-specific allocation. No live SAP query was performed.

Material Readiness must remain `UNVERIFIED` / `AT_RISK` until demand, UOM, reservation / order allocation, PR / PO / schedule / confirmation, GR / reversal, eligible stock, QM, need-date and MES staging / fulfillment gates are reconciled. Keep SAP / plant readiness separate from MES line staging.

<!-- rag-status: current -->

## 6. Semantic guardrails

- `MATERIAL_STATE='NOT IN SAP'` is a legacy literal; it is not a material, stock or readiness status.
- `V_PRODUCTION_PLAN.PERCENT_DONE` is unverified and excluded from authoritative resolver output. A numerical coincidence with `269/494` does not prove its formula or business meaning.
- `MES_INTERNAL_UID.CURRENT_LOCATION` is not current location evidence: the user confirmed on 2026-12-02 that upstream has not updated the field. Treat it as stale/non-maintained metadata and do not use it for WIP/station location or disposition.
- `MES_TEST_DATA_SEMANTICS.md` records `STATUS=0` as FAIL and `STATUS=1` as PASS for reviewed station datasets, but is marked partial. The unified agent brief prohibits global mapping without approved scope. Preserve raw values; apply only table-specific, source-supported mappings and resolve the authority conflict. Do not extrapolate to Final Test / Rework or calculate FPY without validated attempt and denominator semantics.
- Current `FINISHED_GOOD_PS` is current-state evidence, not a complete historical disposition ledger. Absence means `NOT_FOUND_IN_THIS_SCOPE` only.
- `DATA_ATE_PRE_POTTING`, `DATA_HIGH_VOLTAGE`, `DATA_ATE`, Final Test and `DATA_REWORK` evidence must not be conflated; each has its own source, grain and status semantics.

<!-- rag-status: historical -->

## 7. Unresolved-question register

| ID | Priority | Unclear item | Evidence required | Safe next action |
|---|---|---|---|---|
| UQ-001 | P0 | Disposition and station history of 83 UIDs with no Final Test record | Exact UID-level station, rework, quality and audit history; operator-confirmed disposition | Query exact UID keys through read-only MES MCP; escalate unresolved units to process / quality owner |
| UQ-002 | P0 | Why one of the 97 not-in-FG UIDs has latest Final Test `STATUS=0` | Full attempt chronology, approved status mapping, hold / rework / scrap disposition | Retrieve all attempts for that UID; do not infer failure disposition |
| UQ-003 | P1 | Why 13 units with latest Final Test `STATUS=1` are absent from current FG | Exact UID keys, packing / FG creation events, interface delay and audit trail | Trace exact UIDs through packing and FG lifecycle sources |
| UQ-004 | P1 | What explains 141 planned units not represented in the 353 UID population | Confirmations, release / split / cancel / quantity-change history, complete UID-generation scope | Reconcile order quantity against confirmations and UID-generation events |
| UQ-005 | CLOSED (2026-12-02) | `CURRENT_LOCATION` is stale because upstream has not updated it; the observed `CREATED_DATE` remains raw row metadata and does not establish current station/WIP location or event time | User clarification on 2026-12-02 plus the 353-row case observation | Exclude `CURRENT_LOCATION` from location/disposition decisions; preserve `CREATED_DATE` as raw source metadata and do not infer its business semantics without separate evidence |
| UQ-006 | P1 | Authority / scope conflict: `MES_TEST_DATA_SEMANTICS.md` documents `STATUS=0` FAIL / `STATUS=1` PASS for reviewed station datasets, while the unified agent brief prohibits global mapping without approved scope; Final Test coverage is unclear | Table-specific status dictionary / code path, document approval and date, attempt identity, first-time / retest semantics and quality-owner sign-off | Apply only the narrow reviewed-station mapping where the source clearly covers the table; keep raw values and do not extrapolate to Final Test / Rework or FPY |
| UQ-007 | P1 | Crosswalk between four `V_PRODUCTION_PLAN` WCs and seven `TRACE.ROUTING` stations; effective route revision | Verified WC-to-level / station crosswalk, route revision and order-period effectivity | Inspect exact order / release / sequence and effective-date evidence |
| UQ-008 | P1 | Why nine ZP01 orders lack `SHOP_ORDER_HISTORY` MES Part mapping | Authoritative MES source or ingestion mapping and release / sequence evidence | Search approved MES history / mapping sources; never substitute `AFPO.MATNR` |
| UQ-009 | P1 | Reconcile SO 1031102 `PSMNG`, `WEMNG`, `RESB.ENMNG` and MATDOC 261 | Consistent UOM, reversal / cancellation treatment, order allocation, snapshot grain | Reconcile exact material / order / movement keys using live S/4 after DDIC discovery; use ES only if the user separately requests historical snapshot comparison |
| UQ-010 | P1 | Link RESB components to PR / PO / schedule / GR / reversal / QM / batch / stock and order allocation | Direct purchasing-document keys, schedule lines, material documents, QM and allocation references | Build exact-key supply chain from live S/4 after DDIC discovery; material-only PO examples are insufficient |
| UQ-011 | P1 | Why queried MARD snapshot shows zero stock for 100 materials | Snapshot timestamp, all relevant storage locations, stock types, batch / special stock and QM status | Use live S/4 DDIC and current stock evidence to establish storage-location/stock-category scope; do not classify shortage from zero rows |
| UQ-012 | P2 | Authoritative MES Part / route keys and route revision effectivity by release / sequence | Multi-order validation, effective dates, counterexamples and owner confirmation | Validate across independent orders before generalizing |
| UQ-013 | P2 | Completeness contract of `FINISHED_GOOD_PS`, box / pallet counts and historical versus current records | Exact key, grain, lifecycle, retention and audit behavior | Inspect schema / code and reconcile a second independent packed order |
| UQ-014 | P2 | Approved status semantics for Pre-Potting, HV, ATE, Final Test and Rework | Raw payloads, status dictionaries, attempt semantics and quality-owner approval | Build per-source status mapping; do not collapse source-specific meanings |

## 8. Next safe research sequence

1. Close `UQ-001` through `UQ-004` and `UQ-006`–`UQ-007` using exact UID / genealogy keys and approved read-only MES MCP queries. UQ-005 is closed. Avoid broad joins and retain every attempt.
2. Close `UQ-008` through `UQ-012` using live SAP S/4 read-only evidence through authenticated Local Cline MCP → unified MES MCP, with live DDIC discovery first wherever schema/columns/keys/joins are unclear. Do not substitute SAP ES mining. Use indexed snapshots only when explicitly requested as historical/snapshot evidence.
3. Obtain process / quality-owner approval for status and disposition semantics before promoting any PASS / FAIL / scrap / rework interpretation.
4. Update detailed canonical domain rules only after independent validation; keep this dated document as an evidence snapshot.

## 9. Provenance and limitations

- MES facts were retrieved on 2026-12-02 through authenticated Local Cline MCP → unified MES MCP read-only queries.
- Historical SAP facts in Section 5 came only from the already-indexed SAP Elasticsearch snapshot `2026-11-12T08:59:20Z`; no live SAP / S/4 query was performed for that 2026-12-02 learning cycle. This is historical provenance, not a restriction on future live queries.
- Detailed sources: `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`; `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`; `rag/mes/SERIAL_GENEALOGY.md`; `rag/sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md`; `.cline/memory/mes-mom-unified-agent-brief-20261127.md`; `outputs/mes-anything-roadmap/2026-12-01/P1/uid-disposition-lifecycle-closure.md`; `outputs/mes-anything-roadmap/2026-12-01/P3/material-readiness-evidence-closure.md`.
- This record does not claim global process semantics, full order-cohort completion, current live SAP freshness, or Production Readiness.
