# MES Core Logic — Verified Knowledge for RAG
Status: consolidated business logic; evidence tiers are explicit. Updated 2026-10-03.

## Production level, SAP Work Center, SAP operations and MES Routing

The former V_PRODUCTION_PLAN-first order-level routing interpretation is superseded. Read `MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for the canonical rule:

- SAP Work Center associated with the SAP Production Order is the MES production-level classification input (SMD/SMT, MI, Final Assembly, etc.).
- SAP operation/routing context is separate from MES Routing.
- MES Routing defines MES station sequence.
- Actual station execution requires independent station/unit evidence.
- `TRACE.V_PRODUCTION_PLAN` is a planning projection with verified columns, not the sole production-level classifier. A bounded empty result does not establish that the order has no Work Center, production level or MES Routing.
- Do not use the excluded legacy-named production-plan view as a fallback for an empty `V_PRODUCTION_PLAN` result.
- No local Work Center-to-production-level code mapping is approved until business rows/reference data are verified.


## 1. Identity and genealogy

### Administrator-confirmed business rules
- MES HU / internal serial is the unit-level identity attached to the PCB.
- SMT panel barcode is linked to the internal serial at MI, station **Link Panel**.
- Internal serial is linked to the outer/customer serial at **Link Barcode Housing**.
- GSID generates outer serials and owns duplicate prevention. The administrator calls the legacy predecessor “STHIL”; the live dictionary spells the physical prefix `STIHL`.
- Never conflate panel barcode, PCB/internal serial, and outer/customer serial.

### Database mappings observed in TRACE inventory
- `LINK_BARCODE_PANEL` (31,879,851 estimated rows): columns `PANEL_ID`, `PANEL_BARCODE`, `PANEL_BARCODE2`, `PCB_BARCODE`, `DATE_OF_LINK`, `ORDER_NO`, `PART_NO`. This is the physical candidate for the Link Panel edge. Indexes include function-based keys and an `ORDER_NO` index; inventory did not expose the expression definitions. A 5-row latest sample showed one panel value linked to multiple PCB values at one timestamp/order/part. This demonstrates panel-to-multiple-PCB observations, not global cardinality.
- `LINK_BARCODE_HOUSING` (46,443,799 estimated rows): columns `FRIWO_BARCODE`, `CUSTOMER_BARCODE`, `DATE_OF_LINK`, `ORDER_NO`, `PART_NO`, plus contract/release/sequence and barcode ID. `FRIWO_BARCODE` has a unique index; `CUSTOMER_BARCODE` has a non-unique index. A 5-row latest sample was observed. Treat FRIWO_BARCODE as the indexed internal-side candidate and CUSTOMER_BARCODE as the outer/customer-side candidate, consistent with administrator terminology; validate the actual MES HU mapping before hard-coding it.
- `LINK_BARCODE_HOUSING_HISTORY` has the same link identifiers plus `DATE_OF_REMOVE`; it is the physical history candidate for removed housing links. It has no listed index in the inventory.
- `LINK_BARCODE_PANEL_BACKUP` has the same panel/PCB columns but its business role and retention are not established. Do not treat it as authoritative history without further evidence.
- The live full dictionary found no physical object beginning `MES_SERIAL%`; `MES_INTERNAL_UID` and related PL/SQL exist. Treat MES_SERIAL as the administrator's business-family label, not an exact object prefix. Physical name and implementation findings are in `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md`.
- Code-defined: `P_SUPPLIER_LINK_GSID` creates an internal barcode through `P_GENERATE_INTERNAL_BARCODE`, then inserts `LINK_BARCODE_HOUSING.FRIWO_BARCODE` (internal code) and `CUSTOMER_BARCODE` (GSID serial), and updates GSID `USED` only after an exactly-one eligibility check.
- Code-defined: `P_GENERATE_MES_UID_BY_SUP_ID` creates `MES_INTERNAL_UID` separately, storing PCBA/FA order/part, `EXTERNAL_UID`, and `CURRENT_LOCATION='LINK'`; do not assume this is the same write path as `P_SUPPLIER_LINK_GSID`.
- Sample-only: `LINK_BARCODE_PANEL.PCB_BARCODE` matched `BARCODE.BARCODE` in 1,000/1,000 first-row and 5,000/5,000 block-sampled rows, with matching order/part; full-table join timed out. `MES_INTERNAL_UID.EXTERNAL_UID` matched `GSID_SERIAL_ID.SERIAL_ID` in 100/1,000 sampled rows, all with matching FA order/part. A 5,000-row block sample of current `LINK_BARCODE_HOUSING` found zero FRIWO-to-BARCODE or CUSTOMER-to-GSID matches despite a code-defined supplier-link path; its current population/lifecycle remains unresolved.
- `LINK_BARCODE_HOUSING.BARCODE_ID` is assigned by its own sequence and is not a key to `BARCODE.BARCODE_ID`. Similar numeric IDs across tables can be sequence collisions.

### Shop Order / SAP Production Order identity
- MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identifier after safe leading-zero normalization. Preserve original values and provenance; handle NULL and all-zero values explicitly.
- Do not require `TRACE.SAP_SHOP_ORDERS` or another bridge row as a prerequisite for identity resolution.
- `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones: `GSTRP` Basic Start, `GLTRP` Basic Finish, `GSTRS` Scheduled Start, `GLTRS` Scheduled Finish.
- Use `TRACE.SHOP_ORDER_HISTORY` for its verified MES order-description/context fields; keep its grain and fields separate from SAP status and operation evidence.
- A missing row in a plan projection or bridge does not invalidate the canonical SO/AUFNR identity. Query errors are not empty results.

## 2. Order genealogy and production identity

- Administrator-confirmed: lower-level order ↔ higher-level order is many-to-many. One lower-level order may feed multiple higher-level orders; one higher-level order may consume multiple lower-level orders. Preserve the linking record, direction, station/process, and time. Never impose a single-parent tree.
- `LINK_ORDER_PCB` has `ORDER_NO`, `PART_NO`, `QTY`, `CHILD_ORDER_NO`, `CHILD_PART_NO`, `CHILD_QTY`, `LINK_DATE`, with a composite primary key on `ORDER_NO, CHILD_ORDER_NO`. This is a strong physical candidate for order-to-child-order/PCB linkage; the exact operational interpretation should be confirmed against rows/process usage before treating it as the universal order genealogy table.
- `LINKED_ORDER_NO` stores `ORDER_NO`, `LINKED_ORDER_NO`, `OBJVERSION`, `LINKED_DATE`, but has no listed index/constraint. Full-table join validation supports `LINK_ORDER_PCB.ORDER_NO = LINKED_ORDER_NO.ORDER_NO` and `CHILD_ORDER_NO = LINKED_ORDER_NO.LINKED_ORDER_NO` for 171/173 pairs; two pairs have neither component in the target. `LINKED_ORDER_NO` is broader with duplicates and high fan-out; not a simple mirror. See `trace_verified_relationships_2026-10-03.json`.
- Production-order identity may require `CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO`; do not join on ORDER_NO alone where those dimensions exist.
- SAP order replicas and planning objects are separate from MES station events. `MV_PP_ORDER` includes AUFNR/OBJNR/order dates/quantities and is a local materialized view; it is not itself evidence of unit genealogy.

## 3. Packaging and finished-goods state
- `FINISHED_GOOD_PS` is the current packaging/finished-goods candidate (inventory estimate 54,471,648 rows). It includes `BARCODE` (primary key), `BARCODE_BOX`, `BOX_NUMBER`, `BARCODE_PALETTE`, `PALETTE_NUMBER`, packing timestamps, `INTERNAL_BARCODE`, `SERIAL_NUMBER`, order identity fields, and `PRODUCT_INFO` BLOB.
- Indexed lookup paths include primary key `BARCODE`, indexes on `BARCODE_BOX`, `BARCODE_PALETTE`, `INTERNAL_BARCODE`, `ORDER_NO`, `SERIAL_NUMBER`, and other reporting keys. Use these indexes for targeted relationship checks; do not full-scan this 54M-row table for exploratory joins.
- `FINISHED_GOOD_PS_HISTORY` contains corresponding packaging identifiers plus `DATE_OF_DELETION`; its listed primary key is `BARCODE_ID`. It is the history candidate for removed/canceled packaging records.
- Administrator-confirmed: cancel carton or remove unit from carton deletes the corresponding current Finish Good PS row; cancel pallet clears the pallet-column data. `TRACE.FINISHED_GOOD_PS` is the sole source for current packed status and current packed counts. `TRACE.FINISHED_GOOD_PS_HISTORY` contains rows that were once packed but later removed; never union it into current packing results or use it as a fallback for current packed status. Use history only for a separate historical/removal investigation. Current-state absence is not proof that a unit was never packed.
- `FINISHED_GOOD_TR` is a separate table with overlapping packaging columns; its exact lifecycle/authority is not yet confirmed. Its `BARCODE` string matches `BARCODE.BARCODE` in 317,506/317,964 full-table rows; 317,317 also agree on order and part. Its numeric `BARCODE_ID` is generated by an independent sequence and must not be joined to the master `BARCODE_ID`. Do not merge it with current/history without validating its role.
- Never infer carton/pallet membership from serial format or timestamp proximity. Use explicit barcode/container fields and history evidence.

## 4. Process, test and traceability records

- TRACE contains process/test families such as `DATA_AOI`, `DATA_ICT`, `DATA_MI`, `DATA_ATS`, `DATA_HIGH_VOLTAGE`, `DATA_FINAL_TEST`, `DATA_REWORK`, `DATA_POTTING`, `DATA_VARNISH`, and `DATA_ATE`. These are process-domain candidates; map their serial/order/station/time columns individually before joining.
- For a unit timeline, use explicit unit/serial identifiers plus event timestamps and station/process fields. Keep multiple attempts, rework, and repeated tests as separate events; do not collapse to one row per unit unless the KPI definition explicitly requires it.
- Distinguish test result, process completion, and production output. A test pass is not automatically proof of shipment/packaging or order completion.
- For test tables with BLOB result payloads, parse only bounded valid JSON; redact sensitive nested keys and pseudonymize identifiers. For invalid, non-UTF8, or oversized payloads, retain status/metadata only, never raw bytes.

## 5. Current state versus history

- Current link/packaging tables represent present state, not complete lifetime genealogy.
- Administrator-confirmed removals: housing/PCB separation removes the current housing link; carton cancellation/unit removal deletes Finish Good PS row; pallet cancellation clears pallet field.
- Reconstruct historical relationships only from corresponding history records with supporting identifiers and event dates. A missing current row is not evidence that the relationship never existed.
- Preserve event chronology: link time, removal/deletion time, and subsequent relink are distinct events. Do not overwrite earlier edges with the latest edge when producing an audit timeline.

## 6. Evidence and confidence policy for agents

- **Business-confirmed:** semantics explicitly supplied by MES administrator (identity meanings, station stages, many-to-many order relation, deletion/history behavior, GSID / administrator-termed STHIL roles).
- **Dictionary-verified:** physical columns, indexes, PK/constraints, object types, and approximate statistics in the inventory.
- **Code-defined:** implemented joins, inserts, deletes, history writes and state transitions read from PL/SQL/trigger DDL; code behavior is not automatically proof that all existing rows conform.
- **Database-verified:** full-table or full-join value/cardinality checks with aggregate evidence and reproducible SQL.
- **Observed sample:** bounded sample rows and timestamps; these do not prove global uniqueness or cardinality.
- **Candidate mapping:** plausible physical table/column edge supported by naming and schema shape, but not proven.
- **Do not promote** a candidate to a verified join merely because column names match, an index exists, or bounded sample rows overlap.
- Any relation discovery must report source/target columns, type compatibility, index path, query bounds, overlap counts, duplicate/cardinality observations, time window, and whether history was included. Mask/pseudonymize all identifiers in RAG.

## 7. Query strategy for large tables

- Start from a known serial/order/barcode and use indexed equality predicates; use bounded result limits and explicit time windows where possible.
- For `FINISHED_GOOD_PS` and `LINK_BARCODE_HOUSING` (tens of millions of rows), avoid broad distinct scans, unbounded joins, and sort-heavy latest-first queries without a suitable index.
- A sample limit of 3 is for schema inventory illustration only. It is not a relationship-discovery method. Validate relationships with targeted indexed probes and aggregate cardinality checks; retain the query plan or explain the access path.
- Treat `NUM_ROWS` and `LAST_ANALYZED` as optimizer statistics, not exact live counts.


## 8. Additional verified relations and full scope

- `SAP_OPERATION_LIST.ORDER_NO` → `SAP_SHOP_ORDERS.ORDER_NO`: all 661 distinct operation-list orders match the 808 distinct shop-order records; 1,971 joined rows remain 1,971 distinct order/operation pairs; `PART_NO` agrees on all joined rows; max 8 operations/order.
- `LINECONTROL.V_LINE_EVENTS` uses `LINE_EVENTS.LINE_ID = TRACE.LINE.LINE_ID` and `STATE_ID = LINE_STATE.ID`; live checks found 117,211/117,251 line matches (40 orphans) and 117,251/117,251 state matches. The comment join is `COMMENT_ID=ID AND LINE_ID=LINE_ID`; only 6,076/7,574 non-null comment rows matched both fields.
- `LINECONTROL.V_LINE_EVENTS_DETAIL` joins `TO_CHAR(LINE_EVENTS.ORDER_ID)` to `previous-ERP production-plan object.ORDER_NO`; only 138/117,251 sampled source rows matched at query time. Do not assume ORDER_ID is generally a production order number.
- Full non-APEX dictionary scope is 1,421 ALL_OBJECTS rows / 1,290 distinct owner-name identities / 2,740 dependency edges; 312 are distinct logical tables/views/materialized views (332 dictionary rows including duplicate MV TABLE rows). Candidate overlap validations are partial; see `mes_schema_analysis_2026-10-03.md`.

- `DATA_MI.BARCODE` → `DATA_ICT.BARCODE`: full source coverage 362/362 with order/part equality. `DATA_MI.BARCODE` → `DATA_ATS.BARCODE`: 172/362 partial matches, all with order/part equality. See `verify_data_mi_ict_ats_barcode_2026-10-03.sql`.
- Large-table block samples show high barcode overlap between `DATA_ATS` and `DATA_ICT` (4,998/5,000) but only 3,130 same-order/part rows; `DATA_LASER_MARKING` to `DATA_HIGH_VOLTAGE` had 4,908/5,000 barcode/order/part matches. Do not infer station succession from barcode overlap alone; see `trace_process_station_barcode_checks_2026-10-03.json`.

- Code-defined panel link: `TRS_LINK_BARCODE_PANEL_PKG` stores `PANEL_BARCODE`, `PANEL_BARCODE2`, `PCB_BARCODE`, link time and derived order/part. Its duplicate-check function is separate from the insert procedure; no unique constraint enforces it. `LINK_BARCODE_PANEL_BACKUP` shares the sequence but its purpose is unresolved; a 100-row sample matched PCB barcodes to current links, 0 panel IDs and 22 panel-code pairs.
- Housing-to-finished-good block sample: `FRIWO_BARCODE` matched `FINISHED_GOOD_PS.INTERNAL_BARCODE` in 4,960/5,000 rows; `CUSTOMER_BARCODE` matched `FINISHED_GOOD_PS.BARCODE` on the same FG row in 4,954/5,000. All matched part numbers; 2,724 matching FG rows had NULL `ORDER_NO`. Strong sample evidence only; see `trace_cross_column_genealogy_sample_checks_2026-10-03.json`.

## LINECONTROL integration findings (2026-10-03)

- `LINECONTROL.LINE_EVENTS.LINE_ID` resolves to `TRACE.LINE.LINE_ID` in trigger code; current full-table check maps 117,211/117,251 rows, with 40 events on one unmatched line ID. `STATE_ID` resolves to `LINECONTROL.LINE_STATE.ID` in the trigger and maps 117,251/117,251 rows.
- `LINECONTROL.LINE_LAST_STATE` is a current line/order/part bridge consumed by TRACE output-timeline and MI/BB material-transfer routines. It also carries `ORDER_NO_WIP`; do not collapse WIP order into primary order.
- `LINE_EVENTS.ORDER_ID` is NUMBER. Trigger copies `TO_CHAR(ORDER_ID)` into `LINE_LAST_STATE.ORDER_NO`; treat order normalization as an explicit mapping problem, not assumed equality to SAP order numbers.
- `MV_PRD_LAYOUT_STATUS` is refreshed by `P_GET_LINE_LAYOUT_STATUS`; only 9/17 current line-state rows match its `(ORDER_NO, PART_NO)` pair.
- Current/backup/history layout tables have extensive overlapping IDs and `(PART_NO, POSITION, STATION_NAME)` keys, but `DELETE_DATE` and `MODIFY_DATE` are null for every history row. Their lifecycle semantics remain unresolved.
- Four SKILL tables are empty; zero-overlap results on them are not evidence against relationships.
- Details: `linecontrol_runtime_relationship_analysis_2026-10-03.json`, `schema_code_relationship_analysis_2026-10-03.json` and `verify_linecontrol_relationships_2026-10-03.sql`.

## Current/history and conversion lineage confirmed from PL/SQL

- `FINISHED_GOOD_PS_HISTORY` receives copied current rows before deletion in finished-good packaging and NG/rework paths. Some paths deduplicate by barcode; others insert snapshots. Its trigger is a no-op and `BARCODE_ID` is copied, not generated; history `BARCODE_ID` is nonunique. Do not assume one history row per barcode or that all history means carton cancellation.
- `LINK_BARCODE_HOUSING_HISTORY` receives a copy before unlink or customer-barcode update; `DATE_OF_REMOVE` is set on the unlink path. Supplier unlink can place a supplier barcode in the `FRIWO_BARCODE` field, so the column role is operation-dependent.
- `TRANSFER_BARCODE_HISTORY` stores directional old/new barcode and order/part context for conversion lineage. It is not a current-state mirror.
- `LINK_BARCODE_PANEL_BACKUP` shares the panel sequence, but its copy/lifecycle role remains unproven; 100-row sample overlap is not full-table coverage.
- Large history-to-current queries without suitable indexes may time out. A timeout is not zero overlap; use code evidence, bounded/indexed samples and preserve evidence tier.

- Same-named `ID`/`IDX` values are not cross-table keys by default. Multiple DATA_*, SI_*, GSID_SN_TRANSFER_LOG, NG_CODE, TARGET_FPY and CERTIFY triggers each allocate from table-specific sequences; overlapping numbers are sequence-space collisions. See `trace_surrogate_key_sequence_map_2026-10-03.json`.


## Factory contract — administrator-confirmed (2026-10-04)

- The current factory contract is `7`.
- For current-factory MES analysis, use `CONTRACT = '7'` as the default factory scope when the queried object carries a contract dimension. Do not silently substitute contract `0` or infer that a part-level route under another contract is the applicable route for this factory.
- Preserve contract in composite production identity and joins wherever available (`CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO`). If a source object has no contract column, document the scope limitation and validate its order/part linkage through an explicit bridge.
- This is an administrator-confirmed business rule, not a claim that every historical record in MES belongs to contract 7. Historical records and cross-factory analysis must retain their recorded contract.
- For SO-specific routing, verify the order's contract and the effective MES route/revision under contract 7 before declaring required station gates. A part-level route that happens to carry `CONTRACT = '0'` is still the Part-level shared/standard baseline when rows exist; it does not prove this order was planned to follow it or actually traversed it. SO-specific planning and actual execution are separate resolution steps.

## MES_learning repository-derived knowledge — reviewed 2026-10-07

The repository `JasonNguyen1205/MES_learning` is an additional historical/technical knowledge source. Its content is context, not live production evidence. Current-state claims still require live Oracle/MES MCP verification.

### System/domain model
- TRACE is the core traceability/quality schema; LINECONTROL manages production-line state, events, layout, skills and real-time output tracking.
- The repository documents an Oracle-based MES covering barcode-level traceability, FPY/OEE, material feed, test integration, production planning and SAP integration through database links/materialized views.
- Object naming convention documented there: `V_*` = views, `P_*` = stored procedures, `MV_*` = materialized views, `@trace` = DB link to TRACE, `@S4` = DB link to SAP S/4 planning/master data.

### Station/test semantics from MES_learning
- Common DATA_* pattern includes `IDX`, `BARCODE`, `STATUS`, `INPUT_DATE`, `MACHINE_ID`, `PART_NO`, `ORDER_NO`, `RESULT_DATA`, and `FT/FIRST_TIME` as applicable.
- `DATA_ICT` uses `FIRST_TIME`; the repository documents other active test stations such as ATS, ATE, AOI, Final Test variants, High Voltage, Frequency, Screwing, Visual Inspection, ATE Pre-Potting, Pin Check, PCBA Height Check, Check LED, Vacuum Test, Leakage Current and Fan Test using `FT` unless otherwise documented.
- `RESULT_DATA` representation is station-specific: JSON for most stations, TSV for `DATA_ATE`, and LZ-compressed JSON for `DATA_AOI`. These are repository-derived schema/implementation facts and should be verified against current live schema before assuming unchanged behavior.
- Repository FPY guidance uses distinct barcodes. Internal FPY counts first-time passes over first-time scans; `FIRST_TIME`/`FT` must not be reused as output-count logic.

### Packing semantics
- `FINISHED_GOOD_PS` is documented as the end-of-line finished-goods packing register, linking a finished unit barcode to box and pallet HU identifiers.
- Unit/box/pallet counting should use distinct physical identifiers (`BARCODE`, `BARCODE_BOX`, `BARCODE_PALETTE`) rather than human-readable labels such as `BOX_NUMBER`.
- The repository distinguishes current `FINISHED_GOOD_PS` from `FINISHED_GOOD_PS_HISTORY`. Its implementation notes show history can receive copies before deletion/removal, so history represents prior state/events and must not be silently merged into current-state packing counts.
- This agrees with the newer administrator-confirmed rule already recorded above: current packing status/counts come only from `TRACE.FINISHED_GOOD_PS`; history is for separate removal/history investigations.

### Line/OEE semantics
- Repository material documents a 06:00-to-06:00 production-day/shift convention and PPH (`Parts Per Hour`) as a production-rate target concept.
- LINECONTROL views demonstrate that production output can combine Finished Good packing with station-specific sources such as `DATA_ICT`, and line descriptions resolve through `TRACE.LINE.LINE_ID -> LINE_DESCRIPTION`.
- Do not copy view-level aggregation blindly into MES MCP: these are implementation examples for specific LINECONTROL reports, not universal KPI contracts.

### Data integrity / learning-loop rules
- `MES_learning/docs/learning/README.md` explicitly separates live Oracle evidence from RAG/known rules and requires a bounded live query plus evidence normalization before promoting a learning candidate.
- It identifies four report-evidence layers: order master, planning, actual production, and finished/packing. This report evidence chain is distinct from the five SAP/MES routing dimensions in MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md.
- A planned order is not automatically a production-active order; an undocumented plant rule should become an explicit question rather than an inferred rule.
- Raw live production learning artifacts belong in ignored runtime output, while reviewed/curated rules belong in `rag/mes/`.

### Knowledge boundary
- The repository contains useful older schema inventories, view definitions, SQL examples, Redis/OEE implementation and agent instructions, but some facts are dated (many generated in 2023-2026-03). Do not use repository row counts, indexes, or historical view definitions as current production facts without live verification.
- Superseded: the historical `V_PPRODUCTION_PLAN`-first Shop Order identity rule and `V_PRODUCTION_PLAN`-first production-level/routing interpretation are not current authority. Apply `ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md` for SO/AUFNR identity and dates, and `MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for SAP Work Center production-level classification, SAP operation context, MES Routing and actual execution.
