# MES Order Analysis — 1023944 / 20003377

Evidence snapshot: read-only Oracle queries on 2026-10-03. This is order-specific RAG context, not a substitute for rerunning live queries.

## Identity and packaging
- TRACE.SHOP_ORDER_HISTORY resolves ORDER_NO 1023944 to CONTRACT 7, PART_NO 20003377, RELEASE_NO='*', SEQUENCE_NO='*', previous-ERP logical object V11, revised quantity 2,400, part description "PSU BAXTER500/CA/28 15.5743.511-00".
- TRACE.FINISHED_GOOD_PS contains 2,340 current packed rows for this order/part; first packing 2026-05-29 13:35:29; last packing 2026-09-12 16:07:40; 157 distinct boxes and 13 pallets.
- Packaging is evidence of packed units, not proof that all planned units completed every required operation.

## MES routing
- TRACE.ROUTING has six rows for PART_NO 20003377, CONTRACT='0', REVISION=1, ORDER_STATION 1–6, IDX 65037–65042, STATION_ID sequence 1, 41, 7, 8, 10, 11.
- This route lookup is part-based and uses contract 0; it is not a proven order-specific routing snapshot. The ROUTING_STATION and STATION joins returned no matching descriptions for these keys in this query. Do not invent station names or test requirements from station IDs.
- Before determining required test stations, resolve the applicable MES route revision and its station-name/table mapping. Mark unresolved routing metadata as a gap, not as a skipped station.

## Observed station/test data
- TRACE.DATA_HIGH_VOLTAGE has 2,531 records across 2,444 distinct barcodes for order 1023944 / part 20003377 / contract 7 / release and sequence '*'. Event window: 2026-05-28 16:05:20 to 2026-09-11 16:31:55.
- DATA_HIGH_VOLTAGE status/FT groups: status=0, FT=0: 15 records / 13 units; status=0, FT=1: 30 / 30; status=1, FT=0: 111 / 109; status=1, FT=1: 2,375 / 2,375.
- FT appears to distinguish first-time records by column name, but its business semantics and status coding require validation. Conditional record-level FT=1 status=1 ratio is 2,375/2,405 = 98.75%; do not publish as official FPY until status and FT definitions are confirmed.
- Exact-order/part queries returned no rows in DATA_ICT, DATA_AOI, DATA_AOI_REWORK, DATA_ATS, DATA_FINAL_TEST, DATA_BURN_STATION, DATA_REWORK, MATERIAL_TRANSFER, MATERIAL_TRANSFER_BB, or MATERIAL_TRANSFER_SMD. Absence in these queried objects does not prove the station/material activity did not occur elsewhere.
- No DATA_REWORK rows were found for this order/part. Do not conclude zero rework without validating the rework view/history and key normalization.

## Analysis rules for this order
- Use MES routing, not SAP routing, to define expected stations. Preserve route order and revision; distinguish required-but-no-record from not-applicable.
- Material genealogy must follow verified MES material/lot-to-unit/order links. MATERIAL_TRANSFER tables queried here had no exact order/part rows; continue checking the actual MI/material genealogy source before reporting component lots.
- Keep every station attempt as a separate event. Calculate FPY from first eligible attempt per unit/station using validated MES flags and result codes; exclude retests/rework from numerator and denominator according to the confirmed KPI definition.
- Build timeline from event timestamps per barcode, then aggregate by order. Include routing position, station, attempt, pass/fail, rework in/out, material link, and packing. Do not infer chronology from table names or barcode overlap alone.
- Label every output as VERIFIED LIVE, CANDIDATE, or NOT FOUND IN QUERIED SOURCE, with source object, filters, and query time.


## Conversation updates — order hierarchy and station KPI rules (2026-10-04)
- **Order role is critical:** SO 1023944 / part 20003377 is the Final Assembly (FA) order. ICT belongs to the upstream PCBA/MI production flow, so ICT records must be queried using the linked PCBA order, not by filtering ICT on FA SO 1023944.
- For this genealogy, the previously identified PCBA/MI order is SO 1026475 / part 20007381. The associated SMT order is SO 1026527 / part 20007379. Treat these as the current observed order links; re-verify the live order-link records before using them for a new report.
- **Different part numbers across stages are expected:** the SMT part (20007379), PCBA part (20007381), and FA part (20003377) represent different manufacturing levels. Do not flag this difference as a part-number inconsistency without a BOM/process rule proving it is invalid.
- **ICT first-pass flag:** use column `FIRST_TIME` for ICT. Do not use `FT` for ICT FPY. Query ICT by the linked PCBA/MI SO and its correct part/contract context, then calculate first-pass result from `FIRST_TIME` plus the validated pass/fail field.
- **Other stations:** `FT` was observed in some station datasets, but its semantics must be validated per table/station before treating it as a first-attempt flag. Do not generalize ICT's `FIRST_TIME` rule to all stations or generalize `FT` to ICT.
- **Failure classification:** use station `RESULT_DATA` to classify test failure modes; use rework records/events to identify rework. `STATUS` may support overall pass/fail only after its coding is validated. Do not infer defect categories from status alone.
- **ATE payload decoding:** `TRACE.DATA_ATE.RESULT_DATA` is a BLOB with an Excel-like row layout. `HEADER_REV` (not `HEADER_REVISION`) identifies the applicable header/layout for decoding. Decode payload against the matching header revision before assigning defect names/columns. Pre-potting data uses a separate layout and has no header revision; do not apply the ATE header mapping to pre-potting.
- **Evidence limitation:** prior ICT lookup filtered on FA SO 1023944 and returned no rows; that is not evidence of no ICT activity. No reliable ICT FPY value for the relevant PCBA order has yet been verified in this conversation. Do not reuse the previously mentioned 62.2% figure; it belonged to another order.
- **Analysis sequence:** resolve FA SO → linked PCBA/MI SO → linked SMT SO; use each stage's own order/part for its station datasets; use MES routing for expected stations; preserve per-unit attempts and timestamps; then roll up to FA genealogy. Clearly label live-verified results vs candidate links and unresolved KPI semantics.


## Additional learning: N:N relationships between production-order levels

- Sales/Shop Orders (SOs) across product/process levels have a many-to-many (N:N) relationship. Do not assume one FA SO maps to exactly one PCBA/MI SO or one PCBA/MI SO maps to exactly one SMT SO.
- One higher-level SO may link to multiple lower-level SOs; a lower-level SO may also be linked to multiple higher-level SOs.
- For genealogy or SO-level KPI aggregation, retrieve the complete linked SO population in the correct direction and verify it using actual link evidence. Do not infer relationships by changing part numbers or relying on SO names/levels.
- For ICT, identify every PCBA/MI SO linked to the target FA SO, then query ICT for each PCBA/MI SO using `FIRST_TIME`. Do not collapse the result into one SO before validating relationship cardinality.
- Reports must retain source mapping (higher-level SO, lower-level SO, level, part number, and link evidence) and avoid double-counting during aggregation. If link-table/evidence retrieval is unavailable, state that the mapping is unverified; do not fabricate it.

## FPY scope based on unit serials with verified SO genealogy links

When SO relationships across manufacturing levels are N:N, the FPY population can be defined by the set of unit serials with verified genealogy links to the target SO, rather than relying only on the SO recorded directly in a station table. Workflow:
1. Retrieve the complete set of unit serials with verified genealogy links to the target SO. Retain link direction, level, source/target SO, and link evidence.
2. Use that unit-serial set as the scope for each station query; apply the correct serial key and join rule for each table.
3. Calculate FPY at unit serial × station grain. Select the first run according to the validated business definition/source field and classify pass/fail using station-specific logic. Do not assume FT or STATUS has the same meaning across all tables.
4. Report separately the number of serials in genealogy, serials with station records, serials with valid results, and first-pass serials. State the FPY denominator explicitly. Do not use row count as unit count.
5. For N:N relationships, deduplicate serials within the same FPY population without losing SO-to-serial mapping needed for genealogy analysis. If one serial links to multiple target SOs/populations, define an allocation rule or report by distinct serial to avoid double-counting.
6. If the genealogy table/link path or serial key between tables is not verified, mark the FPY population as unverified. Do not infer it from part number or level name.

Suggested formula, after station semantics are confirmed: FPY = distinct unit serials passing on the first eligible run / distinct unit serials with a valid first eligible run at the station × 100%. Explicitly document handling of serials with no record, multiple runs with identical timestamps, rework, and invalid data.


## FPY tool supports two explicit scopes

- oracle_mes_station_fpy(mode=mapped_so): report FPY separately for the target SO and each directly linked SO found in TRACE.LINK_ORDER_PCB; never pool different SOs into one rate. Current implementation uses direct edges only; it does not infer transitive links across multiple levels.
- oracle_mes_station_fpy(mode=serial_scope): calculate only over the supplied, verified distinct unit serial list. Do not expand the scope to all serials belonging to mapped SOs. Report coverage and missing serials.
- Choose the mode explicitly and state its denominator. The two outputs answer different questions and must not be compared as if they used the same population.


## SO 1023944 — live Oracle verification: material, station outcomes, rework (2026-10-04)

Scope: current-factory Contract 7 where the source carries contract. SO 1023944 / part 20003377 is FA. MES genealogy evidence identifies PCBA/MI SO 1026475 / part 20007381; a prior mapping also identified SMT SO 1026527 / part 20007379, but this update's direct material transfer query found rows only for 1026475.

### Material transfer findings
- Read-only live query of TRACE.MATERIAL_TRANSFER with ORDER_NO='1026475' and CONTRACT='7' returned 235 transfer rows, 38 distinct component part numbers, and 79 distinct component+lot combinations. Date range: 2026-05-25 09:40:59 through 2026-05-27 17:11:53. All sampled rows show line MI_2A, source MI_PREP, destinations such as Insert Components 1–11.
- Query of MATERIAL_TRANSFER_BB and MATERIAL_TRANSFER_SMD for SOs 1023944/1026475/1026527 returned no rows in that exact filter. Do not interpret as proof that no material was used; these are source/filter-specific results.
- Transfer rows contain repeated events for the same component+lot (e.g. 20003975 / lot 0000126632 and 20003976 / lot 0000126633 each appear 40 times). Do not sum QUANTITY/DELIVERY across repeated rows as consumed quantity without validating event semantics. For exports, preserve each transfer event and separately provide deduplicated component+lot view; MAX(quantity) is not total consumption.
- Material evidence currently supports issue/transfer toward MI line destinations, but the complete chain to IDX split, supermarket, Kanban fill and exact serial consumption has not been established.

### Station outcome findings (raw event aggregates; status semantics must be explicitly stated)
- ICT is queried on linked MI SO 1026475 / part 20007381 and uses FIRST_TIME. Aggregates: STATUS=0,FIRST_TIME=0: 499 events/289 barcodes; 0,1: 903/903; 1,0: 1001/939; 1,1: 1483/1483. Date range across these records: 2026-05-26 14:34:57 to 2026-06-03 16:28:13.
- PRE-POTTING on SO 1023944 / part 20003377: STATUS=0,FT=0: 1664 events/583 barcodes; 0,1: 909/909; 1,0: 1015/965; 1,1: 1496/1496. Date range 2026-05-26 16:04:03 to 2026-09-23 14:09:26.
- HIGH VOLTAGE on SO 1023944: STATUS=0,FT=0: 15/13; 0,1: 30/30; 1,0: 111/109; 1,1: 2375/2375. Date range 2026-05-28 16:05:20 to 2026-09-11 16:31:55.
- ATE on SO 1023944: STATUS=0,FT=0: 686/288; 0,1: 536/536; 1,0: 571/532; 1,1: 1862/1862. Date range 2026-05-29 10:36:59 to 2026-09-11 19:39:41.
- These are raw grouped records, not unique-unit FPY. Validate STATUS polarity and FT/FIRST_TIME semantics with representative RESULT_DATA and process rules before labelling PASS/FAIL or calculating FPY. In particular, FT=1/FIRST_TIME=1 should not be assumed to mean final pass without validation.

### Rework findings
- TRACE.DATA_REWORK for linked MI SO 1026475 returned 47 events total across two PART_NO values: part 20007381 has 40 events / 38 distinct barcodes / 10 NG_CODE values, from 2026-05-28 08:17:55 to 2026-08-24 09:14:46; part 20003377 has 7 events / 7 barcodes / 2 NG_CODE values, from 2026-08-13 12:35:35 to 2026-08-24 09:21:19.
- SCRAP=1 was present on 6 rows in each part grouping (12 rows total). This is a row count, not necessarily 12 unique scrapped units; reconcile barcode and final disposition. Rework events do not by themselves prove rework succeeded or failed.
- Keep DATA_REWORK, station fail attempts, retests and final disposition as separate evidence layers. Do not infer final outcome from first failure or a rework event alone.

### Analysis guardrails
- Current route name mapping for part 20003377 candidate rev 1: ICT → PRE-POTTING → LINK → HIGH VOLTAGE → ATE → BOX BUILD, resolved from ROUTING_STATION under contract 7. Still verify the effective route/revision for SO 1023944 before declaring mandatory gates.
- Material transfer is linked to MI SO 1026475; preserve FA/PCBA/SMT genealogy edges and avoid assuming 1:1.
- All above are read-only query results from 2026-10-04; they are not transactional updates to MES.


## Packaging barcode → SAP HU/shipment trace (administrator clarification, 2026-10-04)
- Administrator confirms the **Box-HU barcode originates in the MES packaging data** and is linked to SAP. Start shipment trace from packaging, not by guessing a SAP table first.
- Primary MES source: `TRACE.FINISHED_GOOD_PS` (current packaging rows). Relevant columns verified from local Oracle metadata:
  - unit identity: `BARCODE`, `INTERNAL_BARCODE`, `BARCODE_ID`, `SERIAL_NUMBER`
  - box identity: `BARCODE_BOX`, `BOX_NUMBER`, `DATE_OF_PACKING`
  - pallet identity: `BARCODE_PALETTE`, `PALETTE_NUMBER`, `DATE_OF_PACKING_PALETTE`
  - order/product: `ORDER_NO`, `PART_NO`, `CONTRACT`
  - shipment fields: `INVOICE_NUMBER`, `DATE_OF_SHIPPING`, `SHIPMENT_ID`, `VERIFIED_PALLET`
- Historical source: `TRACE.FINISHED_GOOD_PS_HISTORY`; include it when current rows do not contain a barcode or when cancellation/deletion history matters. Do not treat absence in current table as proof that it was never packed.
- HU registry/history sources verified:
  - `TRACE.HUID_SERIAL(HUID, HU_TYPES, USED, USED_TIME, SEND, SEND_TIME, ORDER_NO, PART_NO, QUANTITY, MANUFACTURER_BATCH, SAP_BATCH, ...)`
  - `TRACE.HU_HISTORY(HU, TYPES, LOG_DATE, PART_NO, ORDER_NO, STATION, REASON, QUANTITY, LOT_BATCH)`
  - `TRACE.WAREHOUSE_TRANSFER(HU_ID, ORDER_NO, LOT_BATCH_NO, QUANTITY, STATUS, FROM_LOCATION, TO_LOCATION, DATE_OF_TRANSFER, DATE_OF_RECEIVE, ...)`
- Shipment master candidate: `TRACE.PACKING_MASTER_LIST` includes `BARCODE_PALLET`, `TRACE_PALLET_BARCODE`, `SHIPMENT_ID`, `PACKING_LIST_NUMBER`, `CONTAINER_NO`, `SHIPPING_DATE`, `SHIP_QTY`, `CARTON_QTY`, `REAL_PALLET_QTY`. Validate keys before joining.
- Preferred trace path: SO → `FINISHED_GOOD_PS.BARCODE_BOX` (Box-HU) → packaging row(s) → `BARCODE_PALETTE` (Pallet-HU) → SAP-linked HU/shipment identifiers (`SHIPMENT_ID`, invoice, packing list/delivery reference) → SAP via DB link `S4`. Verify the exact SAP object and key from live data/catalog before querying; do not assume VEKP/VEPO or any SAP table is available through the HANA gateway.
- Preserve cardinality: one box may contain many unit rows; one pallet may contain many boxes. Deduplicate at the correct grain and report box, pallet, unit, and shipment counts separately.
- For SO 1023944, prior current-table snapshot: 2,340 unit rows, 157 boxes, 13 pallets; packing dates 2026-05-29 13:35:29 through 2026-09-12 16:07:40. These are MES current packaging facts, not SAP shipment confirmation.
- SAP S4 connectivity probe `SELECT 1 FROM DUMMY@S4` is verified. SAP business-table/catalog mapping remains unverified. Never report shipment as SAP-confirmed until Box-HU/Pallet-HU keys are successfully matched to SAP records.
