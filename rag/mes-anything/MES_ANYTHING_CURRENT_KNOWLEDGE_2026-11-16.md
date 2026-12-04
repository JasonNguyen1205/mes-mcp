# MES Anything — Current Consolidated Knowledge

**As of:** 2026-11-16  
**Authority:** Current user-confirmed rules + verified project evidence  
**Purpose:** One cross-agent summary of current MES/SAP business knowledge, architecture, evidence status and superseded interpretations.

**Canonical detailed sources**
- ../mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md
- ../mes/ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md
- ../sap/MATERIAL_READINESS_ES_DISCOVERY_WORKFLOW.md
- ../sap/SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md
- ../sap/MATERIAL_READINESS_ORDER_000001030275_2026-10-22.md
- MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md

## 1. Authority and evidence labels

Use this order of authority:

1. Current user-confirmed Admin Rules and explicit business corrections.
2. Current canonical RAG policy documents.
3. Verified schema metadata.
4. Bounded live source rows with exact scope, source timestamp and completeness.
5. Repository-derived behavior and external SAP references (context only).
6. Agent inference or hypothesis (never promote without evidence).

Evidence labels:
- USER_CONFIRMED_RULE: explicit user business rule.
- SCHEMA_VERIFIED: dictionary metadata verified; not proof of business rows.
- LIVE_ROWS_VERIFIED_FOR_SCOPE: rows observed for a bounded query scope.
- MAPPING_VERIFIED: relationship/code mapping validated with source rows and independent checks.
- REFERENCE_ONLY: official/public SAP reference or repository-derived design, not company live truth.
- UNVERIFIED, NOT_FOUND_IN_THIS_SCOPE, TIMEOUT, BLOCKED: uncertainty must remain explicit.

An empty query, failed query, timeout, missing index or stale snapshot must never be converted into a global absence claim.

## 2. Current architecture

- Active application boundary: one unified MES MCP in /home/jason_nguyen/mes-mcp.
- Engineering/worker execution: Local Cline MCP, invoked through the authorized RDC workflow.
- MES live Oracle access: Local Cline bridge to the unified oracle_mes_read_only_query path.
- SAP Material Readiness discovery worker: Elasticsearch-indexed SAP snapshots through the registered MES MCP sap_query_mined_data tool. The automated worker remains paused unless separately authorized. Coordinator-led live S/4 read-only evidence is mandatory whenever current SAP state is required, through authenticated Local Cline MCP -> unified MES MCP oracle_mes_read_only_query only. Discover unclear structure from live DDIC first; ES is not a fallback. Keep live and indexed evidence separate.
- SAP schema/reference context and approved semantic SAP tools live inside the unified MES MCP; there is no separate active SAP MCP service boundary.
- SAP business-row queries are restricted to SAP_OBJECTS and the explicitly approved namespaced-object set. Metadata-only candidates are separate; unknown objects are rejected. The automated Material Readiness discovery worker remains ES-only and paused; a separate coordinator-led live-S/4 read-only evidence step is allowed through the approved unified MES MCP path when required by the evidence plan.
- RAG is business semantics and engineering knowledge, not current production truth.
- Elasticsearch is mined source data; index existence does not prove freshness or completeness.
- AnythingLLM is a consumer/presentation layer, not a schema, identity or readiness authority.
- Qdrant/vector retrieval and AnythingLLM synchronization must be verified separately; editing a Markdown file does not prove downstream retrieval was refreshed.

## 3. Production-order identity and dates

**USER_CONFIRMED_RULE**

MES SO / ORDER_NO and SAP AUFNR identify the same production order. SAP formatting may contain leading zeroes.

Example:
- MES ORDER_NO: 1027474
- SAP AUFNR: 000001027474

Rules:
- Normalize leading zeroes only for comparison; preserve source values and provenance.
- Handle NULL and all-zero identifiers explicitly.
- Do not require a separate SO-to-AUFNR bridge row as a prerequisite for identity resolution.
- Do not use PART_NO alone to establish an SO relationship.
- Preserve CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO at source grain wherever available. Apply the Admin Rule before displaying release/sequence identifiers.

Confirmed MES production-order date source: TRACE.MV_PP_ORDER.

| Field | Meaning |
|---|---|
| GSTRP | Basic Start Date |
| GLTRP | Basic Finish Date |
| GSTRS | Scheduled Start Date |
| GLTRS | Scheduled Finish Date |

These fields are NVARCHAR2(8) in the verified view; interpret as YYYYMMDD. Keep basic and scheduled dates separate.

## 4. MES production-order lifecycle

Verified TRACE.MV_PP_STATUS_HISTORY code mapping:
- I0002 = REL
- I0009 = CNF
- I0045 = TECO
- I0046 = CLSD

Rules:
- Use active/inactive status history and timestamps; do not infer current status from one row.
- SHOP_ORDER_HISTORY.CONFIRM is not SAP system status CNF.
- Order lifecycle states planned, started, production-active, finished and packed are distinct.
- Do not infer a delay reason solely from a date difference.

Observed historical case: SO 1031102 had REL active 22-Oct-2026 06:33, CNF active 04-Nov-2026 12:54, REL inactive and TECO active 05-Nov-2026 06:52. Its basic finish was 29-Oct-2026; the later TECO timestamp does not establish why the order closed after basic finish.

## 5. Production level, SAP Work Center, routing and execution

**USER_CONFIRMED_RULE**

The four separate layers are:

1. Production-level classification: MES uses the SAP Work Center associated with the SAP Production Order to identify the production level, e.g. SMD/SMT, MI, Final Assembly.
2. SAP operation/routing context: SAP operations, task-list and Work Center details; not the MES station sequence.
3. MES Routing: MES route/revision and ordered MES stations.
4. Actual execution: station events, test results, rework and material/packing evidence.

Never substitute one layer for another.

Current evidence:
- TRACE.V_PRODUCTION_PLAN metadata was verified, including ORDER_NO, PART_NO, OPERATION_NO, WORK_CENTER_NO, AUFNR, AUFPL, WERKS, planning dates and MES order keys.
- A bounded live query for SO 1031101 and 1031102 returned no rows. This does not prove no SAP operations, Work Center, production level or MES Routing.
- TRACE.SAP_OPERATION_LIST schema-only verification on 2026-11-16 confirmed 21 columns including WERKS, AUFNR, VORNR, AUFPL, WORK_CENTER_NO, ARBPL, ARBID, KTEXT, STEUS, PLNNR, and MES context fields.
- A bounded live query on TRACE.SAP_OPERATION_LIST using TRIM(AUFNR) for FA 000001031101 and PCBA 000001031102 returned 0 rows (NOT_FOUND_IN_THIS_SCOPE). This is not evidence of global absence or proof that no Work Center exists. The separate ALL_OBJECTS metadata check was not completed successfully (one attempt used invalid TABLE_NAME; the corrected attempt was blocked before execution), so exact object-type metadata remains UNVERIFIED. No local Work Center-to-level mapping has been verified.
- ARBPL, ARBID and WORK_CENTER_NO are distinct columns until row-level equivalence is proven.
- TRACE.SAP_OPERATION_LIST has been added as an exact read-only allowlist entry under the user's standing authorization dated 2026-11-16. No wildcard or broad schema grant was added. Its business rows must still be queried only through the approved read-only bridge.
- The semantic resolver reports source errors separately and does not fall back to a different planning object.

For full rules, read ../mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md.

## 6. MES genealogy and unit traceability

Verified source structures:
- TRACE.MES_INTERNAL_UID contains order/part links for SMD, THT, PCBA, FA and temporary products, plus panel-side/PUID/temporary UID/EUID/customer UID, serial, status, location and timestamps.
- TRACE.LINK_BARCODE_PANEL links panel ID/barcodes to PCB barcode, order and part.
- TRACE.LINK_BARCODE_HOUSING links contract/order/release/sequence and housing/customer barcodes.

Historical live case:
- FA SO 1031101, part 01897620, description: FM FW7814/12/No 15.4499.555-00, planned qty 2,987.
- PCBA SO 1031102, part 01848810, description: PCB complete 15.4499./10, planned qty 2,987.
- MES_INTERNAL_UID showed 2,983 UID rows linking FA 1031101 to PCBA 1031102; 4 additional rows had the PCBA order but no FA order.
- LINK_BARCODE_PANEL had 2,987 rows, 2,987 distinct panel IDs and PCB barcodes, and 149 distinct panel barcodes for PCBA 1031102.
- The 2,983 versus 2,987 populations are not automatically the same denominator. Reconcile at serial/UID level before making a yield or completeness claim.
- MES_INTERNAL_UID is genealogy evidence, not station execution evidence.
- The earlier LINK_BARCODE_HOUSING query was not validly executed; housing linkage remains unverified.
- Direct-order and genealogy-derived execution evidence must be reported separately.

## 7. Actual station execution, quality and FPY

Potential MES execution sources include DATA_ICT, DATA_AOI, DATA_AOI_REWORK, DATA_MI, DATA_ATS, DATA_HIGH_VOLTAGE, DATA_FINAL_TEST, DATA_BURN_STATION, DATA_REWORK, and FINISHED_GOOD_PS.

Rules:
- Schema presence does not prove rows for an order.
- Empty result = NOT_FOUND_IN_THIS_SOURCE_SCOPE, not proof the station did not run.
- PASS counts are not FPY without an explicit population, denominator, first-attempt identity, station semantics and rework/retest reconciliation.
- A rework record is not automatically a failure.
- Packing evidence does not prove every route station was executed.
- SHOP_ORDER_HISTORY has no TEST_TIME; do not invent station timestamps from it.

Previous ICT/AOI checks for selected orders returned empty results, but query/schema scope still needs validation before interpreting this as no execution.

## 8. Line Control intelligence

Repository-derived Line Control flow:

    Production Line
      -> Line Control GetLineData(line)
          -> orderNo + partNo (running model)
      -> MaterialFullfill(orderNo)
          -> Material Fulfillment

Knowledge learned from the LineControlApp repository includes line identity, LINE_EVENTS, LINE_LAST_STATE, event lifecycle, timeline, order/operation context, hourly output/PPH, FPY quantities, line layout, material fulfillment and Kanban.

Rules:
- Line Control ORDER_ID is not assumed to equal MES ORDER_NO.
- Repository-derived endpoint/model behavior is not proof of server-side production semantics.
- Routing/layout does not prove execution.
- PPH and FPY formulas require live/source validation.
- The Line Control API repository previously reviewed had README-only content; implementation knowledge came primarily from the application repository.
- rag/mes/LINE_CONTROL_API_LOGIC.md is the detailed reference.

## 9. Material Readiness — canonical business model

Material Readiness is a component-by-component evidence decision, not a stock lookup.

Required chain:

    Production Order
      -> Component Demand / Reservation
      -> MRP elements
      -> Eligible stock + procurement
      -> PO schedule / supplier confirmation
      -> Goods receipt / reversals / subsequent movements
      -> Batch and quality inspection / usage decision
      -> Eligible supply by need date
      -> Order-specific allocation
      -> MES preparation / Kanban / staging / fulfillment / consumption

Required gates:
1. Order identity, plant, product, production version and date milestones.
2. Complete component demand, reservation grain, open quantity and UOM.
3. Stock by plant/storage location/batch and relevant stock category.
4. PR, PO, item, schedule line, confirmation and deletion/completion flags.
5. Goods receipt, reversals, returns and subsequent movement lifecycle.
6. Inspection lot, usage decision, quality stock and release evidence.
7. Order-specific allocation; material equality alone is not allocation.
8. Supply quantity/date reconciliation by component.
9. MES staging/fulfillment/consumption as a separate post-release dimension.
10. Source/index freshness, pagination and completeness.

Readiness statuses:
- READY_FOR_RELEASE: all mandatory gates evidenced.
- AT_RISK: supply expected but timing/quality/quantity/allocation risk remains.
- SHORTAGE: shortage established after relevant supply paths are reconciled.
- UNVERIFIED: missing, stale, incomplete or contradictory evidence.

Never infer shortage from missing data, usable stock from a PO schedule, quality release from material/batch coincidence, or order allocation from material-number equality.

### SAP object families discovered

Schema/reference candidates include:
- Production order: AUFK, AFKO, AFPO, AFRU.
- Component demand: RESB.
- Procurement: EBAN, EKKO, EKPO, EKET, EKES, EKBE, EBKN, EKKN.
- Inventory: MARA, MAKT, MARC, MARD, MARM, MCHB, MBEW, special-stock families.
- Goods movements: MATDOC and historical/compatibility movement objects where approved.
- Quality: QALS, QAVE, QAMB, QM code/reference objects.
- BOM: MAST, MKAL, STKO, STAS, STPO, and related reference objects.
- Planning: PLAF, MRP-related objects and production-order dates.

These are candidate objects, not blanket authorization or proof of deployed columns. Use the SAP business-row allowlist and verify fields/grain before query.

### SAP semantic rules already learned

- MRP compares dated requirements against eligible supply; total material stock is not automatically order-available.
- PRs/planned orders are proposals; PO schedule lines and supplier confirmations are different evidence types.
- EKET is PO schedule-line context; EKES is supplier-confirmation context; EKBE is PO history.
- Supplier confirmation is not actual goods receipt.
- Goods movement 107/108 and 109/110 have different blocked-stock/release semantics; use the approved project reference and actual movement rows.
- Stock type 10 is valuated GR-blocked stock and must not be silently counted as unrestricted available stock.
- Goods receipt movement history is not current usable stock; reconcile reversals, subsequent movements, stock buckets, quality and allocation.

## 10. Historical Material Readiness case — order 000001030275

**Assessment date:** 2026-10-22; **need date:** 2026-10-24; **plant:** 6730. This is a historical bounded investigation, not a current status.

Verified for the captured scope:
- Order type ZP01, finished product 000000000001859739, planned quantity 11,052 ST.
- 44 reservation lines for 44 distinct materials; aggregate open reservation quantity 541,774 ST across different materials (not one component quantity).
- Queried MARD stock buckets were zero for all 44 materials; queried MCHB batch-stock bucket totals were zero.
- 13 active PO schedule lines were due on/before the need date across nine materials.
- Seven movement-107 receipts were found, totaling 285,562 ST of historical receipt movement quantity.
- No matching release/reversal movement was found in the checked PO-item scope.
- Exact-scope QALS/QAVE/QAMB results were empty; this is not proof QM is unnecessary.
- PR coverage, valuated GR-blocked stock, special stock, receipt-specific quality release and order allocation were not fully verified.
- No matching AFRU confirmation rows were returned in the checked order/client scope; this does not prove no production activity exists elsewhere.

Decision at that time: UNVERIFIED — High supply risk; do not classify as READY_FOR_RELEASE, but do not claim formal SHORTAGE until missing supply paths are reconciled.

The report ../sap/MATERIAL_READINESS_ORDER_000001030275_2026-10-22.md contains the 13 PO schedule lines and bounded receipt/QM evidence. Important: the supplied source did not include the full 44-material number/description table. Material descriptions are therefore missing, not inferred; retrieve them before presenting a detailed component report. Its October need date and result must not be presented as current.

## 11. SAP BOM retrieval — reference knowledge, not live company verification

The supplied BOM research describes:
- Persistence structure: MAST material-to-BOM assignment, STKO header, STAS alternative/item selection, STPO item detail, STPU sub-items, STZU permanent data.
- Production version selection and validity/lot-size rules must be reconciled before selecting a BOM alternative.
- Engineering change/effectivity dates, BOM status, item deletion, phantom assemblies, scrap, UOM conversions and alternative selection can invalidate a naive raw-table explosion.
- Public S/4HANA reference options include CDS entities such as I_BillOfMaterial and I_BillOfMaterialItemBasic, hierarchy modeling, and OData API_BILL_OF_MATERIAL_SRV.
- Classical function modules such as CS_BOM_EXPL_MAT_V2 are described as procedural alternatives.

All of this is REFERENCE_ONLY until verified against the company's deployed SAP release, configuration, DDIC metadata and approved access. Do not bypass the unified read-only path or build a production BOM explosion from raw joins without validating selection/effectivity semantics.

## 12. SAP mining and Elasticsearch discovery

Two separate responsibilities:
- Miner: bounded SAP source acquisition, pagination, checkpoints, extraction timestamps, errors and idempotent indexing.
- Automated discovery worker: Elasticsearch-indexed data only via sap_query_mined_data; it investigates business relationships and promotes evidence, and remains paused unless separately authorized. The MES/MOM coordinator may run a separate approved live-S/4 read-only evidence step when current SAP facts are required.

Historical observations requiring refresh before reuse:
- A checkpoint around 20261115T180244Z, scan 1794765764, was reported for the miner.
- Fourteen plant-6730 material scopes were previously processed for the listed readiness objects; earlier scope counts included EBAN 14, MARD 14, MCHB 14, QALS 14, EKPO ~188, EKKO ~145, EKET ~174, EKES ~173, EKBE ~173, AFKO 2, AFPO 7 and PLAF 2.
- MATDOC/QAVE/QAMB were stale relative to the November 15 snapshot in that run.
- An earlier index inventory reported 41 green data indices and about 2.89M documents, but index existence is not source completeness.
- Material descriptions were not available in the checked MAKT index scope for two sampled materials; missing descriptions must be marked missing, never invented.
- ES searches must use exact current snapshot/scan scope and verify the returned hit metadata. Do not assume _snapshot_id and _scan_id filters behave identically across objects.
- A failed query, empty scope, stale index or pagination gap remains an evidence gap.

Do not reuse the above counts or snapshots as current. Recheck the miner checkpoint, index freshness and scope status before any new report.

## 13. Agent learning and knowledge promotion

The Learning Cycle is:
draft -> evidence_validated -> approved -> promoted, with rejected retained for contradicted hypotheses.

Rules:
- Agents can discover and propose; only the coordinator promotes trusted knowledge or changes code.
- Every finding records source, scope, grain, date, confidence and limitations.
- A schema discovery is not business semantics.
- A reference source is not local live truth.
- A historical report is not current state.
- Knowledge promotion must update the relevant RAG index and downstream stores; retrieval must be tested before claiming sync.
- All agents use this file plus the canonical detailed policy documents; no agent maintains a competing copy of production-level routing rules.

## 14. Superseded knowledge and correction ledger

The following historical guidance must not be used as current authority:

1. Separate active SAP MCP architecture: superseded by the current single unified MES MCP boundary.
2. V_PRODUCTION_PLAN as the sole production-level/order-routing classifier: withdrawn.
3. Empty V_PRODUCTION_PLAN result means no routing/Work Center/production level: false.
4. Automatic fallback to the excluded legacy-named production-plan object: withdrawn.
5. MES Routing and SAP operation/routing are the same route: false.
6. TRACE.ROUTING by PART_NO is the Part-level standard/expected MES route (USER_CONFIRMED_RULE, 2026-11-25); it IS confirmed as the expected routing when rows exist for that PART_NO. It does NOT prove that a particular SO was planned to follow it or actually traversed it.
7. V_PPRODUCTION_PLAN-first SO identity rule: superseded by the SO/AUFNR Admin Rule.
8. SHOP_ORDER_HISTORY.CONFIRM means system status CNF: false.
9. SAP schema visibility authorizes business-row access: false.
10. A PO schedule/confirmation or movement-107 receipt alone proves usable stock: false.
11. Material equality alone proves order allocation: false.
12. PASS count equals FPY: false.
13. Line Control ORDER_ID equals MES ORDER_NO: unverified, never assume.

Historical source files remain for audit where useful, but their conflicting statements are superseded by this correction ledger and the linked canonical policies.


## Standing user authorization for read-only allowlist additions (2026-11-16)

The coordinator may add exact, narrowly scoped tables to the read-only allowlist when required for approved MES/SAP research, without asking for per-table confirmation, until the user changes this instruction. Every addition must state the business purpose, date and evidence source, and have a regression test. Do not use wildcard/schema-wide grants or arbitrary object names. Keep SELECT/WITH only, verified columns, binds, bounded results, timeouts and the unified read-only path. This authorization never permits writes, DDL/DML, production changes, secrets/config changes, service restarts, worker changes or bypassing the SAPSR3 SAP_OBJECTS/namespaced-object business allowlist. Metadata visibility does not grant business-row access.


## MES/MOM administrator-confirmed process rules — 2026-11-16

Mandatory shared policy: `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`. All agents/sub-agents must load it before process, genealogy, routing, packaging, production-order or Material Readiness analysis.

- Each SMT panel has its own Panel Barcode; it identifies the physical panel, not an individual unit.
- MI / Link Panel links the Panel Barcode to the unit identity.
- MES UID = internal barcode = FRIWO barcode for the individual unit identity; do not count/report them as three independent serials.
- Customer Barcode includes GSID and legacy STIHL serial families; classify the generator only from source evidence.
- SAP HU Box = FINISHED_GOOD_PS.BARCODE_BOX (prefix convention 1); SAP HU Pallet = FINISHED_GOOD_PS.BARCODE_PALETTE (prefix convention 2). Validate source field and full value.
- Normalize SAP AUFNR to canonical MES ORDER_NO by removing leading zeroes while retaining raw AUFNR; normalized ORDER_NO beginning with 6 is Rework. Do not infer its original order without an explicit link.
- Genealogy sequence: SMT Panel Barcode -> MI/Link Panel -> MES UID/internal/FRIWO -> Link Barcode Housing -> customer barcode -> packing -> SAP HU box/pallet.
- Apply MES/MOM evidence discipline: distinguish SAP operations/work centers, MES routing and actual station execution; distinguish BOM demand, reservation, procurement, movement, staging, consumption and stock; preserve history/current-state and N:N genealogy; no inference from identifier similarity.
- Material reports require material number and verified material description, plant, order, quantities, UOM and evidence; never turn missing data into zero or confirmed shortage.
- Repository/RAG source updates are not proof of AnythingLLM/Qdrant ingestion or downstream retrieval. Verify each consumer independently.

Working memory: `.cline/memory/mes-mom-admin-confirmed-rules-20261116.md`.
