## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.

This directive supersedes every older instruction that pauses live S/4, defaults SAP research to Elasticsearch mining, or treats the 2026-11-30 PPDS exception as the only permitted live scope.

- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.

# MES/MOM Unified Agent Knowledge Brief — 2026-11-27

**Purpose:** shared operational brief for every MES/MOM agent, sub-agent, report planner and learning worker. This is an agent-facing synthesis, not a replacement for canonical domain documents or live evidence.

## 1. Execution and source boundaries
- MES Anything is an evidence-backed manufacturing intelligence platform, not a SQL chatbot.
- Resolve entity/grain first; plan evidence; query only through approved authenticated Local Cline MCP → unified MES MCP read-only tools; reconcile sources; report provenance, completeness, uncertainty and contradictions.
- MES MCP owns MES execution/traceability semantics. SAP context is a separate domain within the unified application. AnythingLLM is an interaction/knowledge consumer; Local Cline MCP is the engineering/research worker. Logical agent roles are not separate deployed agents unless runtime evidence proves deployment.
- Preserve all dirty/untracked/deleted work. Never reset, clean, stash, checkout, discard, commit or push unless explicitly authorized.
- Production data is read-only. No DML/DDL, production writes, MV refresh, service restart/reload, deployment, configuration/secret change or worker/miner activation without separate explicit authorization.
- **Current project instruction (2026-12-02):** mandatory live SAP S/4 read-only queries for current SAP facts through authenticated Local Cline MCP → unified MES MCP. Discover unclear schema from live DDIC first. SAP ES is not a fallback; use only for explicitly requested snapshot/history analysis. MES reads remain on the approved authenticated Local Cline MCP → unified MES MCP read-only path.
- Never bypass allowlists, source guards, operator holds or transport controls. No direct Oracle/SQL*Plus/SAP/HANA clients, raw DB shells, direct MES MCP HTTP, direct Elasticsearch or alternate production transport.

## 2. Business identity and order rules
- MES SO / ORDER_NO and SAP AUFNR are the same production-order identity after safe leading-zero normalization. Preserve the exact source identifier and provenance; no additional identity bridge is required.
- TRACE.MV_PP_ORDER is the authoritative production-order population source. TRACE.V_PRODUCTION_PLAN is Released-only and must not enumerate all orders.
- Confirmed MV_PP_ORDER dates: GSTRP = Basic Start; GLTRP = Basic Finish; GSTRS = Scheduled Start; GLTRS = Scheduled Finish.
- Preserve internal identity CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO in filters, joins, grouping and provenance. Do not display RELEASE_NO or SEQUENCE_NO in user-facing output unless explicitly requested.
- Never resolve an order from PART_NO alone. Preserve order/part/contract scope and distinguish direct from genealogy-derived evidence.
- A normalized order number beginning with 6 is a rework-order classification rule; do not conflate it with the original production order.
- SMT Panel Barcode is a physical panel identity, not MES UID/internal/FRIWO unit identity. MES UID = Internal Barcode = FRIWO Barcode under the confirmed local rule. Customer Barcode is a separate customer-facing serial domain; GSID and STIHL remain distinct customer-serial families.
- SAP HU Box and Pallet are separate packaging levels. Preserve full raw identifiers and source formatting; never shorten identifiers in detailed traceability output.
- Genealogy may be many-to-many. Preserve all verified edges; do not assume one FA order maps to exactly one PCBA/MI/SMT order.

## 3. Planning, routing and execution
Keep these layers separate: production-order identity/population/dates; SAP Work Center classification; SAP order-operation context; MES Routing/station sequence and revision; actual station/unit execution.
- SAP Work Center classifies MES production level; it is not the MES station route.
- MES Routing defines expected station sequence. Actual execution must be proven by station/unit evidence.
- Verified station dictionary join: TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX.
- V_PRODUCTION_PLAN is a planning projection, not the sole production-level classifier. PRODUCTION_PLAN_IFS is not an approved fallback for route truth.
- A candidate route does not prove route effectivity for the order's production period or prove units passed each station.
- WIP must be evaluated against applicable route revision and observed unit/station evidence. Route changes can invalidate naive WIP-delta interpretation. Preserve negative raw deltas; do not treat them as physical location/WIP buckets without validation.
- Line Control ORDER_ID is a distinct bridge identifier, not automatically MES ORDER_NO. LINE_EVENTS are historical events; LINE_LAST_STATE is a snapshot with freshness limits. Empty/stale state does not prove a line never ran.
- PPH alone is not OEE. OEE requires aligned availability, performance and quality numerators/denominators over the same time/entity grain.

## 4. Traceability, ICT and packing
- Prefer exact-key identity chains: Panel/PCB → MES_INTERNAL_UID → Customer Barcode, then exact UID/customer keys into current finished-good/packing records.
- Keep Panel, Internal UID, Customer Barcode, Box and Pallet as separate entity types. Do not normalize/reconstruct barcode strings or use broad OR joins across identity columns.
- Current FINISHED_GOOD_PS is current-state evidence, not a complete historical disposition ledger. A unit absent by exact current keys is NOT_FOUND_IN_THIS_SCOPE; do not infer unpacked, scrapped, failed, missing, shipped or current station.
- Packing evidence is separate from station execution and final-test evidence. Packed does not prove every route step; station evidence does not prove packing.
- For ICT, query the linked PCBA order when FA genealogy points to that PCBA. Preserve every attempt and raw RESULT_DATA payload. Latest attempt ordering uses verified INPUT_DATE + IDX.
- Preserve raw ICT STATUS, FIRST_TIME, measurements, limits, empty/null distinctions, ordered steps and openFail payload. Do not globally map raw STATUS to PASS/FAIL or interpret marker/unit semantics without approved mapping.
- Separate unique units, attempts, first-time/retest, latest status, ever-pass and downstream disposition. ICT alone does not prove Final Test, finished-good creation, packing or shipment.
- openFail-to-step matching remains candidate unless independently validated. Keep raw openFailBody and ictResultDetail.measV separate.
- MI identity linking is not MI inspection/acceptance. Historical V_PRODUCTION_SCHEDULE_MI is a schedule/packing projection based on ICT/packing logic, not MI inspection evidence; current view DDL is not reverified.

## 5. Quality, WIP and performance
- FPY requires explicit population, station, attempt identity, first-attempt semantics, pass/fail mapping, rework treatment and denominator. STATUS=PASS or latest passing attempt is not automatically FPY.
- A rework record is not automatically a failure. Keep retest and first-time events distinct.
- Report raw observations if semantic gates are missing; do not fabricate FPY, yield, scrap, quality disposition or OEE.
- Production Health COMPLETE means requested evidence scope is complete, not line health or order completion.
- Assembly 2 Stop Line explanation is user-confirmed: production ceased but operator did not press Stop Line. Auto Stop is deferred unless explicitly requested.

## 6. Material Readiness lifecycle and gates
**User-confirmed rule:** Material Readiness is a pre-production decision gate and must be checked during production-order preparation. If reliable MES execution evidence confirms an order is already running, do not require or repeat the pre-production readiness assessment as a release prerequisite. For a running order, monitor execution evidence instead: material staging/preparation, line fulfillment, consumption and discrepancies.

Lifecycle:
- Preparation / not started: Material Readiness required.
- Released but not running: readiness and release-risk assessment still required.
- Running: pre-production readiness no longer applies as a prerequisite; monitor actual execution/material fulfillment.
- Completed / closed: historical material, issue, consumption and discrepancy analysis.

Do not equate Released with Running. Require actual MES execution evidence to classify Running; do not infer it from release, schedule dates or stale line snapshots.

Keep separate gates: BOM/component demand and UOM; reservation and order-specific allocation; PR/PO reference chain and schedule/confirmation; GR/reversals; eligible stock by stock category/batch/plant; QM/batch release; need-date coverage; MES staging/kitting/Kanban/line fulfillment/consumption.
- Never allocate a PO by material number alone.
- Never infer ETA from wanted date, eligible stock from GR alone, or READY/SHORTAGE without complete denominator and all mandatory evidence.
- Keep SAP/plant readiness separate from MES line staging/fulfillment.
- Missing, unmapped, partial, timed-out or denied evidence = UNVERIFIED / AT_RISK, not zero or shortage.
- Future scheduled supply is not eligible/current supply until delivery/receipt, quality, allocation and need-date gates pass.
- Material transfer/issue projections, TRACE.COMPONENT_USED, staging and MI are separate evidence classes; schema existence or transfer rows do not prove issue/consumption semantics.
- Material Readiness miner/operator hold remains in force unless user explicitly changes it.

## 7. Evidence, pagination and reporting
Every report must retain source tool/function, source object/schema, exact filters/binds and keys, row count/grain, observation and snapshot timestamps, page/cursor, page_exhausted and scope_complete separately, timeout/errors/freshness, raw identifiers/payloads, contradictions and limitations.

Evidence labels: USER_CONFIRMED_RULE; SCHEMA_VERIFIED; LIVE_ROWS_VERIFIED_FOR_SCOPE; EXECUTION_VERIFIED_FOR_SCOPE; MAPPING_VERIFIED; MES_ROUTE_VERIFIED; CANDIDATE; UNVERIFIED; NOT_FOUND_IN_THIS_SCOPE; TIMEOUT; BLOCKED.
- Page size is not total scope. Use deterministic stable keyset pagination and verify terminal cursor/exhaustion.
- A page may be exhausted while caller-managed multi-page scope remains incomplete.
- Empty, partial, timed-out, failed or denied query is not proof of global absence.
- Do not silently truncate full barcode/serial results. Preserve all raw values in machine-readable artifacts.

Report families: Traceability; Production Order; Production Health; Efficiency/OEE; Technical/Process; Continuous Improvement.
- Traceability: exact identity + genealogy + route + station/test/rework + finished-good/packing; unresolved links explicit.
- Production Order: order/part identity, dates, routing, execution, quality/WIP/material; Material Readiness is separate.
- Production Health: date/shift population, production, WIP, packing and quality; apply site 06:00→06:00 production-day boundary where relevant.
- Efficiency/OEE: no score until availability/performance/quality inputs and denominators align.
- Technical/Process: separate facts from root-cause hypotheses.
- Continuous Improvement: at least three independent cases where feasible, counterexamples and denominator checks; do not generalize from one case.
- COMPLETE means evidence completeness only. READY_FOR_RELEASE and SHORTAGE require complete Material Readiness reconciliation; otherwise AT_RISK / UNVERIFIED.

## 8. Learning Cycle and promotion
Use the existing Discover → Understand → Validate → Approve → Promote workflow; states are draft, evidence_validated, approved, promoted, rejected.
- Discover from SOPs, docs, source code, schema and bounded data.
- Model objects, actors, inputs/outputs, state transitions, relationships, exceptions and ownership.
- Validate across independent cases and counterexamples where feasible. Single-case conclusions remain case-specific.
- Approval is a human/business decision. Never promote model inference or candidate mappings.
- After approved canonical RAG promotion, invoke the approved knowledge-sync workflow and verify exact source/version ingestion and retrieval for every target.
- Cline memory, canonical RAG, AnythingLLM and Qdrant are distinct consumers. Do not claim sync without per-target retrieval evidence.

## 9. Mandatory agent behavior and source map
- Identify exact entity, report family, lifecycle state and evidence scope before work.
- Read this brief plus the relevant canonical domain rules and report contracts.
- State verified, candidate, not-found-in-scope and blocked findings separately.
- Never invent process steps, joins, quantities, identifiers, status mappings or report completion.
- Read alongside: rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md; docs/MES_MOM_PROCESS_GOVERNANCE.md; docs/MES_AGENT_MODULE_CATALOG.md; docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md; docs/learning/MES_MOM_PROCESS_MATRIX_2026-11-25.md; docs/learning/MES_MOM_VALIDATION_LEDGER_2026-11-25.md; docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md; rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md; rag/mes/MES_CORE_LOGIC.md; rag/mes/SERIAL_GENEALOGY.md; rag/mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md; rag/mes-anything/MES_MCP_CODE_MAP_2026-11-16.md; .cline/skills/mes-reporting/SKILL.md; .cline/skills/material-readiness/SKILL.md.


## PPDS history direct-source paging — 2026-11-30

Accepted implementation: `src/mes_mcp/ppds_pagination.py`; canonical contract: `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md`; Cline dynamic memory: `.cline/memory/ppds-history-paging-20261130.md`. For specifically approved PPDS scopes, use direct `SAPSR3.ZTB_PPDS_HISTORY@S4` via authenticated Local Cline MCP → unified MES MCP read-only query, never ES as a source substitute. Page size 25; strict ascending keyset `(CREATE_DATE, CREATE_TIME, ITEM)`; exact `MANDT` and `ORDNO` binds; explicit projection from current live DDIC; durable `MinerWorker.run_scope` / `DurablePaginationStore` checkpointing. Cursor uniqueness is scoped empirical evidence, not global DDIC primary-key proof. The order 1030247 capture: 1,956 rows / 79 pages / 122 workbook-derived columns / 25-Sep–29-Nov 2026; projection still needs reconciliation with 135 live metadata columns. The 2026-12-02 project-wide live-query instruction supersedes the former one-off access boundary; the PPDS cursor/projection constraints remain specific to this object.


## Validated MES/MOM learning and unresolved questions — 2026-12-02

For MES/MOM order identity, routing, genealogy, traceability, final-test, packing and Material Readiness work, agents MUST also load `.cline/memory/mes-mom-validated-learning-20261202.md` and consult `rag/mes/MES_MOM_VALIDATED_LEARNING_2026-12-02.md`. The canonical record contains scope-qualified evidence for SO 1030247 / Part 20003377, the ZP01 ten-order cohort and semantic guardrails. UQ-005 is closed by the 2026-12-02 user clarification; continue only UQ-001–UQ-004 and UQ-006–UQ-014. Do not infer MES Part from `AFPO.MATNR`, do not treat `CURRENT_LOCATION` as live location, do not map raw `STATUS=0/1` globally, and do not treat `MATERIAL_STATE='NOT IN SAP'` or `PERCENT_DONE` as authoritative readiness / completion. Keep raw facts, case-specific observations and unresolved semantics distinct.
