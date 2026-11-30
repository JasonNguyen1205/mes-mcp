# MES/MOM Unified Knowledge Baseline — 2026-11-25

**Version:** 1.0
**Status:** CONSOLIDATED CANDIDATE — review required before promotion to canonical RAG
**Workspace:** `/home/jason_nguyen/mes-mcp`
**Purpose:** Provide one cross-domain reference for MES/MOM process semantics, identity, routing, execution, genealogy, material, quality, packing, reporting, agent workflow, and evidence governance.
**Knowledge boundary:** Live SAP S/4HANA queries are re-enabled by user instruction dated 2026-11-25 and may be used through the approved unified MES MCP read-only query path when current SAP evidence is required. SAP facts already recorded below remain sourced from their original indexed snapshots or dated documents unless explicitly marked LIVE_OBSERVATION. Current MES facts may only be verified through approved MES MCP read-only tools. No direct Oracle, SQL*Plus, direct Elasticsearch, or SAP client access.

---

## 1. Authority, evidence and promotion policy

### 1.1 Evidence precedence

1. **Administrator-confirmed local process semantics** govern interpretation of the MES business process.
2. **Scoped MES rows** establish only the queried source, keys, filters, time and observation.
3. **Indexed SAP evidence** establishes only the indexed snapshot, source coverage and indexed timestamp; it is not live SAP state.
4. **Code and tool descriptors** establish implementation or declared contracts, not proof that a live source returned valid business rows.
5. **Historical reports and snapshots** remain valid only for their recorded scope and date.
6. **General MES/MOM concepts** may organize the model but must not invent local stations, fields, statuses, mappings or process steps.

When evidence conflicts with administrator-confirmed semantics, preserve the confirmed meaning and register the implementation/data discrepancy for bounded validation. Never silently rewrite the business rule.

### 1.2 Evidence labels

Use explicit states: `USER_CONFIRMED_RULE`, `VERIFIED`, `LIVE_ROWS_VERIFIED_FOR_SCOPE`, `SCHEMA_VERIFIED`, `CODE_VERIFIED`, `CANDIDATE`, `INFERRED`, `PARTIAL`, `NOT_FOUND_IN_SCOPE`, `ERROR`, `BLOCKED`, and `UNVERIFIED`.

- Empty rows mean not found in the exact source/scope, not global absence.
- Query errors, timeouts, incomplete pages and stale snapshots are not empty results.
- Planning, route definitions, procurement schedules, transfers, PASS events and packing totals each prove only their own evidence class.
- Preserve source grain, raw identifiers, event time, ingestion/index time, UOM, pagination and completeness.

### 1.3 Current SAP/S4 access rule — live read-only re-enabled (2026-11-25)

- Live SAP S/4HANA / `@S4` queries are re-enabled by explicit user instruction. Use the approved unified MES MCP `oracle_mes_read_only_query` path through authenticated Local Cline MCP whenever current SAP evidence is required.
- Enforce SELECT/WITH-only, verified active DDIC metadata, approved object/schema allowlists, binds, narrow predicates, deterministic bounded pagination, explicit timeouts and complete provenance. Allowlist rejection or metadata failure is a hard blocker; never switch access paths or widen allowlists.
- Use `sap_query_mined_data` for already-indexed SAP ES snapshots and historical mining; distinguish these from live observations. The INDEXED_SAP_ES specialist remains limited to indexed ES and general SAP reference.
- Use approved MES MCP read-only tools for MES production evidence.
- Do not use direct database clients, direct Elasticsearch clients, SAP/HANA clients, tnsping, DB shells, arbitrary query wrappers or production writes. DML/DDL, MV refreshes, config/secrets changes, service restarts and deployment require separate explicit authorization.
- Canonical detailed rule: `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.
- RAG is professional knowledge, not current production truth.

---

## 2. Canonical identity model

### 2.1 Production order identity

- Preserve the original SAP `AUFNR` exactly.
- Derive canonical MES `ORDER_NO` by removing leading zeroes from SAP AUFNR, handling null and all-zero values explicitly.
- Apply rework classification to the normalized MES ORDER_NO: a canonical order number starting with `6` is a rework production order.
- Preserve the rework order as a distinct order. Do not infer or merge a parent/original order without an explicit source relationship.
- MES `SHOP_ORDER_HISTORY.PART_NO` is the exact MES Part No. Do not substitute an 18-character SAP material key.
- A Part No/order discovery match is identity evidence only; it does not prove release, execution, packing or material readiness.

### 2.2 Unit, panel, customer and handling-unit identities

Administrator-confirmed genealogy chain:

`SMT Panel Barcode → MES UID / Internal Barcode / FRIWO Barcode → Customer Barcode (GSID or STIHL) → SAP HU Box / SAP HU Pallet`

- SMT Panel Barcode identifies the physical panel. It is not an individual product UID.
- MI / Link Panel creates the panel-to-individual-unit identity relationship.
- MES UID, Internal Barcode and FRIWO Barcode are aliases for one individual unit identity. Never count them as three serials.
- Link Barcode Housing associates the internal-unit identity with the customer-facing barcode.
- Customer Barcode is a separate identity family. Retain GSID versus STIHL family only where source evidence supports it.
- SAP HU Box is represented by `FINISHED_GOOD_PS.BARCODE_BOX`; SAP HU Pallet by `FINISHED_GOOD_PS.BARCODE_PALETTE`. Prefixes 1 and 2 are conventions; validate the source field and full value.
- Preserve full barcode values and unit-to-box / box-to-pallet membership. Do not truncate, reconstruct, or infer missing links.
- Not every unit necessarily has every link at every lifecycle stage. Retain source record, station, timestamp and current/history status.

### 2.3 Identity and genealogy join safeguards

- Primary FA↔PCBA order-pair evidence: `TRACE.MES_INTERNAL_UID` fields `ORDER_NO_FA`, `PART_NO_FA`, `ORDER_NO_PCBA`, `PART_NO_PCBA`.
- Housing and panel link tables are source-scoped fallbacks; a record carrying one ORDER_NO does not by itself prove a second linked order.
- Never join unrelated tables on numeric `BARCODE_ID` values without a verified business-key mapping.
- Current link tables may omit removed links. Use history only when the matching history row establishes the relationship.
- FA, MI/PCBA and SMT orders remain distinct; relationships may be N:N.

---

## 3. Routing and production execution model

Keep five evidence dimensions independent:

| # | Dimension | Meaning | What it proves | What it does not prove |
|---|-----------|---------|----------------|----------------------|
| 1 | **SAP Work Center classification** | SAP Work Center associated with the production order classifies production level (e.g. SMD/SMT, MI, Final Assembly) | Production-level classification only when local mapping is verified | MES station sequence or actual execution |
| 2 | **SAP operation/routing context** | SAP order operation/task-list context, e.g. AUFNR, AUFPL, VORNR, plant and Work Center fields | SAP operation context | MES route or actual station execution |
| 3 | **Part-level shared/standard MES Routing** | `TRACE.ROUTING` filtered by exact PART_NO defines the Part-level baseline when rows exist; multiple SOs share this definition | Expected routing for any SO with this Part No | Proof that a specific unit visited a station or was planned to follow it |
| 4 | **SO-level planned MES route** | `TRACE.V_PRODUCTION_PLAN` by exact ORDER_NO defines the order-specific planned station sequence | Order-specific planned path | Actual station execution |
| 5 | **Actual execution** | Station, test, rework, confirmation and line events | Observed execution events in the queried scope | Complete route closure unless all required gates/population are covered |

Rules:
- Do not equate `WORK_CENTER_NO`, `ARBPL` and `ARBID` without row-level evidence.
- Preserve multiple Work Centers by operation; do not flatten an order to one Work Center.
- SAP operation context does not define the MES station sequence.
- Resolve the MES route for the target SO/part and effective revision/validity period. Do not borrow a route from another part, SO, revision or time.
- Part-level ROUTING when rows exist is the definitive Part-level routing baseline; it is **not** a candidate — only revise effectiveness needs independent confirmation.
- Compare expected route stations with observed events, but route presence is not execution proof and missing events are not proof of bypass.
- For FA ICT analysis, query every verified linked PCBA/MI SO unless the scope is explicitly serial-based.
- Keep attempts, retests, rework, final disposition and timestamps as separate event evidence.

---

## 4. Process catalogue and evidence ownership

| Domain | Main objects / inputs | Expected outputs | Evidence owner / path | Key boundary |
|---|---|---|---|---|
| Production planning and order lifecycle | SAP AUFNR, MES ORDER_NO, Part No, quantity, plant, dates, status | Order identity, planned/basic/scheduled milestones, lifecycle | MES `TRACE.MV_PP_ORDER`, `TRACE.SHOP_ORDER_HISTORY`; SAP indexed ES only | Planning is not execution |
| Production-level classification | SAP Work Center and operation context | SMD/SMT, MI, Final Assembly classification | Indexed SAP ES; mapping must be locally verified | Do not classify from Part No or plan view alone |
| MES Routing | MES product/order, route/revision, station metadata | Expected station sequence | Approved MES routing resolver | Preserve revision/effectivity |
| SMT | Physical panel and Panel Barcode | Panel identity and downstream panel-to-unit edge | Admin-confirmed semantics; Link Panel evidence | Panel is not MES UID |
| Material Inspection (MI) | Panel Barcode, MI/Link Panel event, MES UID | Panel-to-unit link and MI inspection evidence | MI-specific source contract must be verified | MI is a distinct process scope, not a barcode alias or production-level shortcut |
| Final Assembly | MES UID, Link Barcode Housing, customer barcode family, FA route | Internal-unit/customer identity link and FA execution | Genealogy + station evidence | Separate from MI; retain GSID/STIHL family |
| Production execution | SO, UID, route, station/test/rework/line events | Event timeline and observed execution | Approved MES production evidence, timeline and line-event tools | Preserve event grain and attempt identity |
| Traceability/genealogy | Panel, UID, customer barcode, FA/PCBA orders, box/pallet HU | Forward/backward identity and packaging chain | `MES_INTERNAL_UID`, source-scoped housing/panel links, `FINISHED_GOOD_PS` | No inferred links from similar IDs or timestamps |
| Material planning/readiness | Order, production version/BOM, RESB, stock, PR/PO, GR/reversal, QM, UOM, need date, allocation | Component-level supply coverage and readiness | SAP indexed ES through approved MES MCP; MES line-side evidence through approved MES MCP | Keep all supply/evidence classes separate |
| Quality/rework | Test attempts, PASS/FAIL, retest, defect, rework order, inspection lot/usage decision | First-pass/final disposition and quality gate | MES station/test evidence; SAP QM indexed ES | PASS is not automatically FPY |
| Packing/finished goods | Finished unit, customer/internal barcode, box/pallet HU, pack/unpack events | Packed PCS and unit/box/pallet genealogy | `TRACE.FINISHED_GOOD_PS` and approved packing tools | PCS, boxes and pallets are separate measures |
| Line Control/performance | Line ID, Line Control ORDER_ID, MES ORDER_NO, station, events, PPH, downtime | Line state, event history, throughput and performance | Approved Line Control read-only tools | ORDER_ID and ORDER_NO are distinct |
| Engineering/continuous improvement | Approved changes, route/config revisions, recurring anomalies | Versioned learnings, corrective actions and trends | Learning cycle, evidence contracts, report orchestrator | Promote only after independent cases and counterexamples |

### 4.1 Material-transfer semantics

- `TRACE.MATERIAL_TRANSFER` component field is `COMPONENT_PART_NO`.
- `TRACE.MATERIAL_TRANSFER_BB` component field is `COMP_PART_NO`.
- Both sources carry order, part, lot/batch, quantity, transfer date, line and status fields as documented.
- A transfer row proves transfer evidence only. It does not prove consumption by a unit or current line-side readiness.
- Keep material requirement, reservation, procurement, stock, goods receipt/reversal, line-side delivery, consumption/backflush and return as separate evidence classes.

### 4.2 Station remaining and WIP

- `TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC` is the documented business-logic entry point for per-station remaining quantity.
- The procedure output does not contain a literal REMAINING_QTY field; derive `REVISED_QTY_DUE - QTY` and label it as a derivation.
- QTY precedence is `COALESCE(T2.QTY, T4.QTY, T5.QTY)`; the applicable branch/source coverage must be retained.
- Preserve negative remaining values as over-credited quantity; do not clamp to zero.
- The result is aggregate station evidence, not a serial-level WIP ledger.
- BB routing-delta WIP uses previous counter minus current station counter, with SCRAP queried separately. It is not serial-level location proof; packed bucket behavior in the historical UI implementation requires validation.

---

## 5. Quality, rework and KPI interpretation

- Keep event count, distinct units, attempt count, first attempt, retest, rework and final disposition separate.
- A PASS event does not establish first-pass yield; station-specific attempt ordering and denominator must be verified.
- Rework is not automatically failure. Preserve the rework order and its distinct process history.
- Do not infer FPY across stations or merge station populations.
- OEE = Availability × Performance × Quality only when each component, denominator and time grain is independently verified.
- Missing downtime/available-time, target rate, quality denominator, station population or aligned time windows means OEE is UNVERIFIED, not zero.
- Do not label order quantity minus packed quantity as scrap, shortage, loss or WIP without supporting disposition records.

---

## 6. Packing and finished-goods reporting

Report separately:
1. Packed PCS / distinct finished units.
2. Distinct SAP HU boxes.
3. Distinct SAP HU pallets.
4. Full unit-to-box membership.
5. Full box-to-pallet membership.
6. Pack, unpack, cancellation and history events where available.

Reconcile aggregate totals to detail rows. Preserve every full barcode and source identifier verbatim. A box or pallet count is not a packed-piece quantity. Packing evidence alone does not prove full route completion or material readiness.

---

## 7. Material Readiness evidence model

### 7.1 Required gates

A defensible order/component readiness result must independently reconcile:
1. Order identity, plant, planned/basic/scheduled dates and status.
2. Effective production version and BOM selection, including alternative, node selection, effectivity/change number and UOM.
3. Component demand and active reservation quantities.
4. Eligible unrestricted and relevant special stock.
5. PR/PO status, release, schedule and order/material allocation.
6. Goods receipt, reversal/cancellation and current stock posting.
7. Receipt-specific QM inspection lot and usage decision where applicable.
8. UOM conversion and quantity comparability.
9. Need-date sufficiency.
10. MES staging, kanban, line-side fulfillment, consumption and return only when approved source contracts exist.

A PO schedule is not stock. Material-number equality is not order allocation. A goods receipt is not necessarily unrestricted supply. Transfer evidence is not consumption. No single gate substitutes for another.

### 7.2 Current 10-order indexed snapshot — 2026-11-25 refresh

- Ten approved ZP01 orders across plants 1020 and 6730 were reconciled from already-mined ES via Local Cline → MES MCP `sap_query_mined_data`.
- `MV_PP_ORDER`: 123 rows, COMPLETE; latest indexed timestamp 2026-11-16 07:02:49 UTC. The exact order/RESB evidence uses snapshot `20261112T085920Z`; these are historical indexed rows, not live SAP state.
- 150 RESB rows; 125 active rows across nine orders. Order 1031102 has 25 rows and zero active rows.
- Active demand remains separated by UOM: 38,970 ST; 80.608 M; 500 G.
- 19 active `XFEHL=X` lines occur across orders 1031075, 1031364, 1031638 and 1031652.
- No active RESB line carries BANFN/BNFPO or EBELN/EBELP; order-specific procurement allocation is not established.
- 103 active material/plant pairs have COMPLETE MARC/MARD/MCHB indexed scope. Retrieved standard and batch stock buckets contain zero non-zero values in those scopes. This is not a complete special-stock or current-stock proof.
- MSKU/MSLB special stock is incomplete: plant 1020 evidence is older (2026-11-02); plant 6730 has no indexed rows.
- Procurement: 87 date-scoped unconverted PR candidates; 57 open-flag PO candidates. PR release is unverified; PO open flags do not mean awaiting receipt. Per-material EBAN coverage remains incomplete for 56 pairs.
- Fifteen QALS lots were found; every returned QAVE valuation is A. This does not prove all relevant receipts/batches have a matching inspection lot or released usage decision.
- AFPO conflict: order 1030901 has blank selected-snapshot VERID; order 1031075 has duplicate same-business-key AFPO documents with VERID EF01 versus blank. Do not guess the selected BOM version.
- Example receipt exception: PO 4500087796/00950, material 000000000001823772, has 661 ST schedule, movement 107=661 and 109=451; 210 ST remains in valuated GR-blocked stock. Batch 9000004788 has no matching QALS lot in the indexed scope.
- Historical MES evidence for 1031102 includes 3,570 DATA_ICT records / 2,985 distinct units and 2,985/2,987 AFPO and MASTER_PRODUCTION_SCHEDULE coverage. It is not a new live MES verification. Packing detail returned zero rows and DATA_REWORK had a database error in that historical scope.

**Decision:** overall Material Readiness remains `UNVERIFIED`. Neither READY_FOR_RELEASE nor definitive SHORTAGE is supported. The snapshot, source timestamps, AFPO conflicts, procurement coverage and MES evidence boundaries must accompany any reuse of these findings.

---

## 8. Six report families and their acceptance boundaries

| Report | Purpose | Required evidence / hard limit |
|---|---|---|
| Traceability | Unit/order genealogy, route, station and packing | Verified identity edges, route-specific station evidence and packaging membership; unresolved links stay explicit |
| Production Order | Order identity, dates, routing, execution, quality and material context | Planning + normalized identity + MES route + execution; readiness is a separate gated verdict |
| Production Health | Date/shift production, WIP, packing and quality | MES production day 06:00→06:00; verified station population and KPI denominators |
| Efficiency / OEE | Availability × performance × quality | All three components, target/actual rate, downtime/available time and quality denominator aligned at same grain |
| Technical / Process | Anomaly, routing mismatch, quality deviation and affected units | Hypotheses remain hypotheses until independently corroborated |
| Continuous Improvement | Trends and recurring patterns | At least three valid independent data points and counterexample review |

All six contracts are currently DRAFT / CODE-MAPPED; live validation for arbitrary scopes is not established. Tool registration is not proof of usable live evidence. The registered throughput handler that intentionally returns UNVERIFIED is not an OEE input.

---

## 9. Shared agent execution and report workflow

Every agent and report should follow the same sequence:

1. Parse the request and identify intent/report family.
2. Resolve entity type and preserve exact identifiers (AUFNR, ORDER_NO, Part No, barcode, HU, line, station, contract, release, sequence, date/shift).
3. Build an evidence plan with source, keys, filters, time window, expected grain and required pages.
4. Apply source-policy gate: MES read-only MCP for MES; already-mined SAP ES via approved bridge; RAG only for conceptual knowledge.
5. Execute only semantically appropriate registered tools; do not replace a failed tool with a prohibited or unrelated path.
6. Collect bounded, deterministic pages and retain raw evidence, cursor, hit count, source status and completeness.
7. Reconcile identity, grain, quantity/UOM, event order, current/history, duplicates and contradictions.
8. Separate observation, administrator-confirmed rule, code behavior, inference and unresolved gap.
9. Derive verdict/KPI only when every required gate and denominator is satisfied.
10. Render the report contract with full identifiers, source provenance, extraction/index timestamps, filters, row counts, pagination and caveats.
11. Persist a durable checkpoint and promote reusable knowledge only after independent validation and approval.

The workflow must be implemented in shared tools/skills/contracts, not copied as divergent prompt-only rules. RAG must never be treated as current operational truth.

---

## 10. Knowledge learning, synchronization and consumer acceptance

- Candidate learning remains in project learning/checkpoint documents until evidence review and approval.
- A promotion event must be idempotent and carry source/content hashes and provenance.
- Event lifecycle must reflect observed state only: DISPATCHED → RUNNING → INGESTED → RETRIEVAL_VERIFIED, or FAILED/BLOCKED.
- A process launch, HTTP health check, upload response or vector count alone is not retrieval acceptance.
- For each consumer, verify the exact document/version and retrieve a distinctive source passage through the actual consumer RAG path.
- Preserve retries, failure reasons and rollback provenance without writing secrets or sensitive payloads to logs.
- Do not report successful ingestion or retrieval until those checks return evidence.

---

## 11. Highest-priority unresolved validation gaps

1. MI Link Panel panel-to-UID source mapping, cardinality and history/cancellation lifecycle.
2. Link Barcode Housing internal UID-to-customer barcode mapping across GSID and STIHL populations.
3. Full box/pallet membership, pack/unpack/cancel history and aggregate/detail reconciliation.
4. Work Center-to-production-level local mapping and multiple-operation behavior.
5. MES route revision/effectivity and expected-versus-observed station coverage.
6. Complete station/test/rework evidence, attempt ordering, first-pass and final disposition semantics.
7. Line Control ORDER_ID to MES ORDER_NO mapping; OEE denominator, downtime and target-rate evidence.
8. Material Readiness: BOM effectivity, missing AFPO version, duplicate AFPO conflict, special stock, incomplete EBAN, GR/reversal, receipt-specific QM, allocation, UOM/need-date and MES line-side gates.
9. Runtime acceptance of all six reports with exact filter preservation and full barcode/identifier output.
10. Automatic publisher event lifecycle, successful ingestion and exact-source retrieval through each intended consumer.
11. AnythingLLM workspace tool routing, source citations, latency/error behavior, permission boundaries and negative tests.
12. Cross-agent workflow enforcement and regression tests for source-policy and evidence semantics.

No candidate rule is promoted to canonical RAG by this document. Close gaps with scoped evidence and record source, timestamp, query filters, completeness and counterexamples.

---

## 12. Source provenance

This baseline was synthesized directly on FVN-ML-001 through Remote Desktop Commander from the following project artifacts:

- `docs/learning/MES_MOM_PROCESS_MATRIX_2026-11-25.md`
- `docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md`
- `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md`
- `docs/learning/MES_MOM_PROCESS_LEARNING_2026-11-16.md`
- `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`
- `rag/mes/MES_EVIDENCE_GATED_WORKFLOW.md`
- `rag/mes/MES_SAP_ORDER_IDENTITY_ROUTING_GENEALOGY_RULES_2026-10-19.md`
- `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`
- `rag/mes/MES_ROUTING_AND_STATION_LOGIC.md`
- `rag/mes/SO_GENEALOGY_RULES.md`
- `rag/mes/FPY_PASS_FAIL_LOGIC.md`
- `rag/mes/REPORTING_EVIDENCE_RULES.md`
- `rag/sap/MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md`
- `outputs/mes-learning/MATERIAL_READINESS_ES_REFRESH_2026-11-25.md`
- `docs/learning/MES_ANYTHING_EXECUTION_PLAN_2026-11-25.md`
- `docs/learning/MES_ANYTHING_EXECUTION_GAP_REGISTER_2026-11-25.md`

This is a curated synthesis of the cited project records, not a fresh production-data extraction. Where a source is historical, candidate, partial or unverified, that status is retained.


## 13. Bounded live MES genealogy update — 2026-11-25

A controlled read-only validation was executed for FA SO 1030247 / Part 20003377 and PCBA SO 1030248 / Part 20007381 through authenticated Local Cline MCP → MES MCP.

- `LINK_BARCODE_PANEL`: 21 returned rows, 21 distinct PCB barcodes, 11 distinct panel barcode pairs; page incomplete.
- `MES_INTERNAL_UID`: 21 returned rows, all match PCBA 1030248 / 20007381; FA order/part and external/customer UID fields are null in this bounded page; page incomplete.
- `LINK_BARCODE_HOUSING`: 21 returned rows, 21 distinct FRIWO/customer pairs; each FRIWO string embeds PCBA order/part 1030248 / 20007381; page incomplete.
- The first 21-row pages were independently ordered, not keyed to the same unit set. Their initial zero intersections are not evidence of a missing link. A targeted lookup on the exact 21 Housing FRIWO values later returned 21/21 exact matches to MES_INTERNAL_UID.INTERNAL_UID; the same rows had EXTERNAL_UID matching Housing CUSTOMER_BARCODE 21/21. CUSTOMER_UID exact lookup returned 0. The exact panel-to-PCB lookup on these same 21 values is still pending.
- Exact Housing→FINISHED_GOOD_PS join on both FRIWO_BARCODE=INTERNAL_BARCODE and CUSTOMER_BARCODE=BARCODE matched 17 of 21 Housing rows on the same FG row. The 17 matches include full box/pallet identifiers and packing timestamps; four rows did not match in this exact bounded join.
- All queries returned VERIFIED but `page_exhausted=false` and `scope_complete=false`. A bounded zero-match is not global absence.

Raw evidence and all returned barcode values are preserved in `outputs/mes-learning/MES_MOM_GENEALOGY_VALIDATION_1030247_1030248_2026-11-25.json` and the companion Markdown report. The finished-good join envelope is in `MES_MOM_GENEALOGY_FG_BRIDGE_1030247_2026-11-25.json`.

**Status:** Housing→finished-good is verified for 17/21 sampled rows; Housing→MES_INTERNAL_UID→EXTERNAL_UID/customer barcode is verified for 21/21 targeted values. The exact MI/panel edge and complete population pagination remain pending, so full end-to-end MI→UID→Housing genealogy remains UNVERIFIED. Admin-confirmed conceptual semantics are not being overturned by these bounded physical-value checks.


### MES_INTERNAL_UID exact join limitation — 2026-11-25

An exact left join from the 21 Housing rows to `MES_INTERNAL_UID` using an OR across `INTERNAL_UID`, `EXTERNAL_UID`, and `CUSTOMER_UID` timed out after 30 seconds (`DPY-4024`, `result_status=UNVERIFIED`, `cache=miss_error`). This is an error, not a zero-match result. A 2026-10-03 dictionary snapshot lists indexes on `INTERNAL_UID` (PK) and `CUSTOMER_UID` (unique), but not `EXTERNAL_UID`; because this is historical metadata, it is a query-design hint rather than a current index guarantee. The next safe attempt is to split exact indexed-key lookups into separate bounded queries and avoid the unindexed OR predicate.


### 13.1 Exact MES UID reconciliation — 2026-11-25

A targeted indexed-key lookup for the same 21 Housing barcode pairs established:
- `FRIWO_BARCODE = MES_INTERNAL_UID.INTERNAL_UID`: **21/21 exact matches**.
- `CUSTOMER_BARCODE = MES_INTERNAL_UID.EXTERNAL_UID`: **21/21 exact matches**, compared from the same returned UID rows.
- `CUSTOMER_BARCODE = MES_INTERNAL_UID.CUSTOMER_UID`: **0/21**; the exact CUSTOMER_UID lookup returned NOT_FOUND for these values.
- All 21 UID rows carry both PCBA order/part 1030248 / 20007381 and FA order/part 1030247 / 20003377.

This confirms the Housing→MES UID→customer external barcode relationship for the bounded 21-product case. The broad OR-join attempt timed out and is superseded by the separate indexed lookups; it was not a no-match finding. The exact `LINK_BARCODE_PANEL.PCB_BARCODE` lookup for these same 21 values is pending. The initial panel query was a separate timestamp-ordered page and must not be used to infer missing unit links.


### 13.2 Exact MI / panel edge and bounded identity-chain closure — 2026-11-25

A targeted exact-key lookup of the same 21 FRIWO/Internal UID values against `TRACE.LINK_BARCODE_PANEL.PCB_BARCODE` returned 21/21 matches, all for PCBA SO 1030248 / Part 20007381. The 21 PCB rows map to 19 distinct panel barcode pairs; two pairs appear twice in the returned sample.

For this same 21-product sample, the following exact identity chain is now verified:
- `LINK_BARCODE_PANEL.PCB_BARCODE = FRIWO_BARCODE`: 21/21.
- `FRIWO_BARCODE = MES_INTERNAL_UID.INTERNAL_UID`: 21/21.
- `CUSTOMER_BARCODE = MES_INTERNAL_UID.EXTERNAL_UID`: 21/21.

The exact two-column Housing→FINISHED_GOOD_PS match is 17/21. Those 17 rows represent 17 PCS across 4 distinct Box IDs and 1 Pallet ID; all 17 rows carry full box/pallet identifiers and packing timestamps. Four Housing rows have no match in that exact two-column FG join/page; their disposition is unresolved.

**Conclusion:** the end-to-end panel→PCB→FRIWO/Internal UID→customer external barcode chain is VERIFIED for this bounded 21-product sample. Finished-good packaging is VERIFIED for 17 of those 21. Do not extrapolate to the full SO population; all source queries remain page-limited and order-level completeness is not certified.


### 13.3 Four Housing identifiers not found in finished goods — 2026-11-25

For the four Housing rows that did not match the combined exact FRIWO+customer pair join, two independent exact-key lookups returned NOT_FOUND:
- `FINISHED_GOOD_PS.INTERNAL_BARCODE` lookup: 0/4.
- `FINISHED_GOOD_PS.BARCODE` lookup: 0/4.

These four exact identifiers are not found in the finished-good table by either key in these bounded lookups. Their production disposition is unknown; do not infer un-packed, scrapped, failed, or missing status without separate MES WIP/production evidence. The other 17 of the 21 sampled products have exact finished-good rows with Box/Pallet IDs and timestamps.


### History-table limit for the four unmatched products

The historical inventory snapshot shows `FINISHED_GOOD_PS_HISTORY` has only a nonunique `BARCODE_ID` index; no index is listed for `BARCODE`, `INTERNAL_BARCODE`, `ORDER_NO` or `PART_NO`. Earlier broad history/current queries timed out. No broad history scan was attempted. The four identifiers remain not found in current `FINISHED_GOOD_PS` by either exact key; their historical disposition is unresolved pending a selective indexed access path.


### 13.4 Reusable unit-traceability tool and report integration — 2026-11-25

- Added code-level oracle_mes_so_unit_traceability: a bounded FA/PCBA unit matrix using exact keys across MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING and current FINISHED_GOOD_PS. It returns full unit barcode rows, panel pairs, customer mapping, Box/Pallet IDs, timestamps, per-source counts/errors/truncation, and explicit history/completeness limitations.
- Extended oracle_mes_internal_barcode_traceability to include exact LINK_BARCODE_PANEL.PCB_BARCODE links.
- Registered the new tool in the MES MCP tool bundle and report runtime. The Traceability report runtime calls oracle_mes_so_report with include_unit_traceability=true; so_report reuses its already-resolved MES_INTERNAL_UID FA→PCBA edge and nests the unit matrix under semantic_order_report.result.unit_traceability. Shared Cline mes-mcp and mes-reporting skills, report contracts, process catalogue and process matrix were updated.
- Regression coverage is in tests/test_so_unit_traceability.py, including exact joins, missing current FG rows, ambiguous/no PCBA edge, partial source errors, per-barcode panel links and tool descriptor registration.
- LINK_ORDER_PCB exact lookups by both FA and PCBA order/part returned NOT_FOUND for this sample. The adapter therefore uses the existing MES_INTERNAL_UID genealogy resolver when PCBA order is omitted, or an explicit PCBA order supplied by the caller; it does not assume LINK_ORDER_PCB provides this edge.
- The initial unit-traceability and report integration were activated after the user-authorized 2026-11-25 restart and verified through health_check plus both live tool calls. The later keyset-pagination signature is a separate local code change; it still requires runtime reload and page-1/page-2 smoke testing before agents may rely on the cursor parameter.


### 13.5 Report integration refinement — 2026-11-25

The standalone oracle_mes_so_unit_traceability tool remains available for direct agent calls. For the structured Traceability report, oracle_mes_so_report accepts include_unit_traceability=true and reuses the genealogy edge it has already resolved; it calls the unit matrix with explicit PCBA order/part and nests the result under unit_traceability. This avoids executing the order resolver twice. The report runtime preserves nested unit rows and completeness metadata in its evidence payload. The active MES MCP service was not reloaded; this integration is code/test evidence only.\n

### 13.6 Traceability report confidence gate — 2026-11-25

When include_unit_traceability is requested, a nested unit-traceability status of PARTIAL, UNVERIFIED, AMBIGUOUS, ERROR or NOT_FOUND_IN_EXACT_UID_SCOPE downgrades the semantic report source to PARTIAL. The report status becomes AT_RISK when other evidence sources complete but unit-level traceability is incomplete. so_report confidence is capped at medium unless both the unit identity chain and packaging are VERIFIED. A complete query page is not equivalent to complete genealogy or packaging.\n

## 11.1 Unit traceability keyset pagination contract — 2026-11-25

oracle_mes_so_unit_traceability now accepts optional after_internal_uid. The first page uses the exact FA/PCBA order-pair scope ordered by MES_INTERNAL_UID.INTERNAL_UID; subsequent pages add INTERNAL_UID > :after_internal_uid. The response returns the next cursor only when the UID page has more rows and all linked Panel, Housing and current Finished Good sources are safely below their 1000-row caps and error-free.

limit controls unit rows (1–250), not linked source rows. A linked-source error or saturated 1000-row source blocks continuation. A terminal continuation page may report page_exhausted=true, but scope_complete=false because the caller must reconcile all preceding pages. Only a single unpaged terminal response can independently claim scope_complete=true. Preserve all page rows, exact cursor values, source envelopes and barcode values; do not infer full SO totals from one page.



## 11.2 Live keyset traversal — FA SO 1030247 / PCBA SO 1030248 — 2026-11-25

The newly activated keyset cursor was exercised through authenticated Local Cline MCP. Page 1 returned 250 unit rows and cursor 20007381-0000352-1030248-101. Page 2 passed that cursor unchanged and returned 103 rows with page_exhausted=true. The two pages reconcile to 353 distinct, strictly ordered INTERNAL_UIDs with zero duplicates and no source errors or linked-source overflow. This is a fully exhausted traversal of the exact FA/PCBA UID scope; separate requests did not share a transaction-level Oracle SCN, so concurrent changes between pages cannot be ruled out.

For these 353 units: Panel 353/353, Housing 353/353, Customer EXTERNAL_UID match 353/353, exact current FINISHED_GOOD_PS pairs 256, current-FG unmatched 97, customer mismatch 0, 18 distinct Box IDs, one Pallet ID, 221 Panel barcode pairs and 256 packing timestamps. The exact full barcode/Box/Pallet membership is preserved in the 353-row CSV and aggregate JSON. The 97 current-FG unmatched units remain disposition-unresolved; no historical table scan was run. UID pagination is complete for this order-pair scope; packaging is PARTIAL, not VERIFIED.



## 11.3 Structured report integration with keyset continuation — 2026-11-25

A post-reload call to oracle_mes_so_report(include_unit_traceability=true) returned a nested unit_traceability dictionary with continuation metadata. It embedded page 1 only (250 units, page_exhausted=false, scope_complete=false, safe_to_continue=true, next cursor 20007381-0000352-1030248-101). Report confidence remained medium with unit_identity_chain=true and unit_packaging=false. The report therefore does not silently claim full population coverage; use standalone unit-traceability pages and reconcile them for complete order-pair coverage. The raw and parsed report smoke outputs are saved under outputs/mes-learning/MES_MCP_KEYSET_REPORT_SMOKE_1030247_2026-11-25.*.



## 11.4 Unit station-history counterexample and CURRENT_LOCATION boundary — 2026-11-25

Two exact per-unit timeline calls were completed through oracle_mes_internal_barcode_traceability. The current-FG-unmatched unit 20007381-0000004-1030248-101 has three PCBA DATA_ICT STATUS=0 events followed by STATUS=1, then FA DATA_HIGH_VOLTAGE STATUS=1 and DATA_FINAL_TEST STATUS=1, but no current FINISHED_GOOD_PS row. A packed comparison unit has the same station sequence pattern and a current FG row with exact Box/Pallet IDs. This proves current-FG absence alone is not evidence that the unit was not processed or failed; the unmatched disposition remains unresolved.

All 353 reconciled MES_INTERNAL_UID rows show CURRENT_LOCATION=PRINT-LABEL and the same CREATED_DATE (2026-10-19T14:53:25). Without a validated update timestamp/lifecycle definition, do not interpret this field as actual current physical station/location. See MES_MCP_UNIT_STATION_COMPARISON_1030247_2026-11-25.md and the per-unit raw/JSON artifacts.
