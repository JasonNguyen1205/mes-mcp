# MES serial, barcode, GSID and legacy STIHL logic — 2026-10-03

## Evidence labels

- **Administrator-confirmed:** business semantics stated by the MES administrator.
- **Code-defined:** behavior read from live `DBMS_METADATA.GET_DDL` for TRACE procedures, package bodies and triggers.
- **Database-verified:** full-table or full-join aggregate checks; no raw identifiers were emitted.
- **Sample-only:** bounded first-row probes; not proof of absence or full coverage.
- **Inference:** interpretation of code/data that still needs process-owner confirmation.

## Physical object-name findings

- The live TRACE dictionary has no object whose name starts with `MES_SERIAL`. The administrator's “MES_SERIAL*” is a business-family label, not a verified physical prefix. Physical objects include `MES_INTERNAL_UID`, `GSID_SERIAL_ID`, `HUID_SERIAL`, `BARCODE`, `LINK_BARCODE_PANEL`, `LINK_BARCODE_HOUSING`, and child-link/history tables.
- The legacy prefix is spelled `STIHL` in the dictionary (not `STHIL`). Relevant objects include `STIHL_SERIAL_NUMBER`, `STIHL_SERIAL_EXPORT`, `STIHL_TRANSFER_STATE`, `TEMP_STIHL_SERIAL_EXPORT`, and `TRS_STIHL_SERIAL_NUMBER_PKG`.

## Code-defined internal barcode generation and housing link

### `P_GENERATE_INTERNAL_BARCODE`

- Reads the maximum `BARCODE.SERIAL_NUMBER` for the order and the routing revision.
- Builds the internal barcode as `PART_NO || '-' || LPAD(serial, 7, '0') || '-' || ORDER_NO || '-' || LPAD(factory, 3, '0')`.
- Inserts the generated value into `TRACE.BARCODE` with order, part, serial, factory/routing revision and creation time; commits.
- `BARCODE.BARCODE_ID` is assigned by `BARCODE_TRG` from `BARCODE_SEQ` when the ID is null.

### `P_SUPPLIER_LINK_GSID`

- Determines factory from the production-plan department (`E3500` / `V3500`), calls `P_GENERATE_INTERNAL_BARCODE`, then `P_TRANSFER_BEFORE_LINK_DATA`, then `TRS_SUPPLIER_LINK_PKG.INSERT_DATA_ICT_SP_PRC`.
- Reads the GSID row by `P_CUSTOMER_CODE`, order and part; only `USED=0` or `USED=2` is eligible.
- Inserts `LINK_BARCODE_HOUSING(FRIWO_BARCODE, CUSTOMER_BARCODE, ...)` with the generated internal code as `FRIWO_BARCODE` and the supplied GSID serial as `CUSTOMER_BARCODE`.
- Requires exactly one eligible GSID row before updating `GSID_SERIAL_ID.USED=1`; otherwise rolls back to the savepoint. This is code-level duplicate/eligibility control.
- `LINK_BARCODE_HOUSING.BARCODE_ID` is assigned by its own trigger/sequence (`LINK_BARCODE_HOUSING_SEQ`), not by `BARCODE_SEQ`. It is not a join key to `BARCODE.BARCODE_ID`.

## GSID state semantics from package code

- `GSID_COMMON_PKG.GET_UNUSED_SERIAL_ID_FCN` returns rows with `USED=0` for the requested order.
- Link procedures accept `USED=0` or `USED=2`, then set the serial to `USED=1` after a successful link.
- `TRS_LINK_BARCODE_HOUSING_PKG.DELETE_LINK_BARCODE_PRC` sets the linked GSID row to `USED=2` after removing the current housing link.
- `CHECK_SID_WITH_SEQ_PRC` explicitly accepts `USED=0 OR USED=2`; therefore `USED=2` is not simply “permanently consumed.” **Inference:** it represents an unlinked/released state eligible for a controlled sequence-based relink path, while the generic unused-list function still returns only `USED=0`.

## MES_INTERNAL_UID is a distinct path

### `P_GENERATE_MES_UID_BY_SUP_ID`

- Prevents duplicate `INTERNAL_UID` values by checking `MES_INTERNAL_UID` first.
- Derives `ORDER_NO_PCBA` from the third segment of the supplier ID; when that segment ends in `S`, extracts part and serial segments.
- Gets `PART_NO_FA` from `previous-ERP production-plan object` using the supplied FA order.
- Inserts `INTERNAL_UID`, PCBA/FA order and part, `EXTERNAL_UID=P_CUSTOMER_ID`, link date, `CURRENT_LOCATION='LINK'`, serial and creation date; commits.
- This routine does not call `P_SUPPLIER_LINK_GSID`; treat it as a separate UID creation path until a complete row-level bridge is established.

### `P_GET_TEMP_UID`

- Checks `MODEL_PROPERTIES.ROUTING_STATION='Children_PCB'` for the part prefix.
- For that routing, returns `MES_INTERNAL_UID.TEMPORARY_LINK_IUID`; otherwise returns the input barcode unchanged.

## Child-board genealogy and removal

- `TRS_LINK_CHILDREN_BOARD_PKG.INSERT_LINK_BARCODE_PRC` writes `DATA_LINK_CHILDREN_BOARD(CHILDREN_BARCODE, MAIN_BARCODE, DATE_OF_LINK)`; the extended procedure also writes `MAIN_ORDER_NO` and `MAIN_PART_NO`.
- `INSERT_LINK_CHILD_PRC` reads the order part and updates each child `MES_INTERNAL_UID` row with `TEMPORARY_LINK_IUID`, `ORDER_NO_TEMP`, `PART_NO_TEMP` and `LINK_DATE_TEMP_IUID`.
- `DELETE_LINK_CHILDREN_PRC` first checks whether the main barcode is still linked in `LINK_BARCODE_HOUSING`. If not, it copies current rows to `DATA_LINK_CHILDREN_HISTORY` with `DATE_OF_REMOVE`, deletes the final-result row and removes current child links. If the housing link remains, it refuses the deletion.

## Housing unlink/history behavior

- `TRS_LINK_BARCODE_HOUSING_PKG.DELETE_LINK_BARCODE_PRC` copies the current housing row into `LINK_BARCODE_HOUSING_HISTORY`, setting `DATE_OF_REMOVE=SYSDATE`, then deletes the current row.
- It clears `MES_INTERNAL_UID.EXTERNAL_UID` and `ORDER_NO_FA` for the matching internal UID, deletes child-board links for the customer barcode, changes the GSID state to `USED=2`, and checks that no `USED=1` row remains before completing.
- `P_UNLINK_SPATRONIC` similarly archives the housing link, sets GSID `USED=2`, transfers station data before deleting the internal barcode from `BARCODE`, removes current housing/supplier-link/MES UID/supplier-machine ICT rows, and commits.
- These code paths support the administrator's current-vs-history semantics; exact retention and all unlink paths still need a full procedure inventory.

## HUID / packaging path

- `TRS_HUID_LOADING_PKG` allocates an unused `HUID_SERIAL` by type, sets `USED=1`, records order/part/time, and writes `HU_HISTORY` with station/reason (for example `PACKING` / `PACKED`).
- The package's HU reporting joins `HUID_SERIAL.HUID` to `FINISHED_GOOD_PS.BARCODE_BOX` and `BARCODE_PALETTE`.
- This is a separate packaging identity domain from GSID serial generation; do not equate HUID, GSID serial, internal barcode and `BARCODE_ID`.

## Legacy STIHL export path

- `TRS_STIHL_SERIAL_NUMBER_PKG` inserts legacy serial records into `STIHL_SERIAL_NUMBER` with serial number, barcode, part, order, print state and input date.
- Export logic joins `LINK_BARCODE_HOUSING.SN_EPPENDORF` to `STIHL_SERIAL_NUMBER.SERIAL_NUMBER` and `MODEL_PROPERTIES` by part/order; another export path joins `FINISHED_GOOD_PS.SERIAL_NUMBER` to `STIHL_SERIAL_NUMBER.SERIAL_NUMBER`.
- Export filters by `STIHL_TRANSFER_STATE.TRANSFER_STATE != 1`; after export it sets transfer state to 1 and records transfer date. This is a legacy export/transfer lifecycle, not the GSID `USED` lifecycle.

## Sequence collision guardrails

- `BARCODE.BARCODE_ID`, `FINISHED_GOOD_TR.BARCODE_ID`, `SEMI_GOOD_SMD.BARCODE_ID`, `FINISHED_GOOD_PS.BARCODE_ID`, and `LINK_BARCODE_HOUSING.BARCODE_ID` are assigned by different trigger/sequence pairs.
- Full ID joins between `FINISHED_GOOD_TR` and `BARCODE` / `SEMI_GOOD_SMD` produced many numeric matches but zero matching barcode strings (and zero order/part agreement for the latter). These are sequence-space collisions, not entity relationships.
- Use business barcode strings or a separately proven key, not similarly named numeric surrogate IDs.

## Data checks and remaining gaps

- **Database-verified:** `FINISHED_GOOD_TR.BARCODE` → `BARCODE.BARCODE` matched 317,506/317,964 rows; 317,317 also agreed on order and part. There are 458 unmatched rows and 34 duplicate source barcode groups.
- **Sample-only:** `LINK_BARCODE_PANEL.PCB_BARCODE` → `BARCODE.BARCODE` matched 1,000/1,000 first-row samples and 5,000/5,000 block-sampled rows; all matched order and part. The full-table query exceeded a 60-second call timeout; do not label this mapping fully verified yet.
- **Sample-only:** `MES_INTERNAL_UID.EXTERNAL_UID` → `GSID_SERIAL_ID.SERIAL_ID` matched 100/1,000 sampled rows; all 100 matched rows agreed on `ORDER_NO_FA` and `PART_NO_FA`.
- **Rejected:** housing `BARCODE_ID` to `BARCODE.BARCODE_ID` numeric overlap is generated by independent sequences; do not join on it.
- **Strong sample mapping to finished goods:** in the same 5,000-row housing block sample, 4,960 `FRIWO_BARCODE` values matched `FINISHED_GOOD_PS.INTERNAL_BARCODE`; 4,954 rows matched both FRIWO/internal and CUSTOMER/`FINISHED_GOOD_PS.BARCODE` on the same FG row. All 4,954 matched `PART_NO`; only 2,230 matched `ORDER_NO` because 2,724 matching FG rows had `ORDER_NO` NULL. This is sample-only, not full-table verification.
- **Unresolved code/data discrepancy:** the same sample found zero `FRIWO_BARCODE` → `BARCODE.BARCODE` and zero `CUSTOMER_BARCODE` → `GSID_SERIAL_ID.SERIAL_ID` matches, despite the supplier-link procedure implementing that path. The code path may be limited to another population/lifecycle; do not assume it explains all current rows. No raw identifiers were persisted.

Supporting artifacts: `trace_surrogate_key_sequence_map_2026-10-03.json`, `trace_cross_column_genealogy_sample_checks_2026-10-03.json`, `trace_verified_relationships_2026-10-03.json`, and the corresponding read-only SQL files.

## Dependency graph

- `serial_genealogy_dependency_graph_2026-10-03.svg` / `.dot` show the focused TRACE serial/barcode/GSID/HUID/STIHL dependency subgraph (220 nodes, 246 edges). Edges are Oracle object dependencies, not all row-level joins.

## Finished-good current/history lineage

- `TRS_FINISHED_GOOD_PS_PKG` and `TRS_NG_PKG` explicitly insert a copy of selected `FINISHED_GOOD_PS` columns into `FINISHED_GOOD_PS_HISTORY` before deleting the current row. The copied columns include `BARCODE_ID`, `BARCODE`, order/part, box/pallet fields, internal barcode, serial number and `PRODUCT_INFO`; `DATE_OF_DELETION` is stored as formatted text (`TO_CHAR(SYSDATE, ...)`).
- `FINISHED_GOOD_PS_HISTORY_TRG` is enabled but its body is a no-op; the history `BARCODE_ID` is copied by the package, not generated by that trigger. History has a nonunique index on `BARCODE_ID`, so do not treat it as a unique key.
- One package path checks whether history already exists by `BARCODE` before inserting; other paths can insert snapshots. Preserve history row grain and deletion timestamp; do not assume one history row per barcode.
- Bounded check: first 1,000 history rows had no current-row ID match; first 1,000 current rows had one history ID+barcode match. This is expected for a mostly deleted history population and is not a coverage estimate. The earlier broad semantic sample that returned ORA-01002 is superseded by this safe indexed-key sample and the code-defined insert path.
- Reproducible SQL: `sample_finished_good_ps_history_lineage_2026-10-03.sql`.

## MI panel-link implementation and backup table

- `TRS_LINK_BARCODE_PANEL_PKG.INSERT_LINK_BARCODE_PRC` derives order and part from `P_PCB_BARCODE` via `GET_MODEL_SO_BY_BARCODE_FNC`, then inserts `PANEL_BARCODE`, `PANEL_BARCODE2`, `PCB_BARCODE`, link timestamp, order and part into `LINK_BARCODE_PANEL`; it also calls `TRS_HELPER.UPDATE_EXTERNAL_DATA_PRC`.
- `CHECK_DUPLICATE_BARCODE_FCN` checks either panel barcode field (`P_FLAG='PANEL'`) or PCB barcode (`P_FLAG='SINGLE'`) and returns `DUPLICATION` / `NO DATA`. The insert procedure itself does not call this check; enforcement depends on its caller. The table has no declared constraints and the indexes are nonunique, so the function is application-level logic, not a database uniqueness guarantee.
- `LINK_BARCODE_PANEL.PANEL_ID` is generated from `LINK_BARCODE_PANEL_SEQ`. The backup table trigger uses the same sequence, but no package/procedure source reference to `LINK_BARCODE_PANEL_BACKUP` was found beyond its trigger; shared sequence does not prove row-copy semantics.
- Bounded backup probe: 100/100 sampled backup `PCB_BARCODE` values exist in current panel links; 0 share `PANEL_ID`, and 22 share both panel barcode fields. This suggests shared PCB identity but potentially different panel-link versions; backup purpose/lifecycle remains unresolved.
- Reproducible SQL: `sample_link_barcode_panel_backup_overlap_2026-10-03.sql`.


## Housing-link history and barcode-transfer lineage — code confirmation

- `TRS_LINK_BARCODE_HOUSING_PKG.DELETE_LINK_BARCODE_PRC` copies the current housing link to `LINK_BARCODE_HOUSING_HISTORY`, sets `DATE_OF_REMOVE=SYSDATE`, then deletes the current row. It also clears `MES_INTERNAL_UID` external/order fields, removes child-board links, and updates GSID usage state.
- `UPDATE_CUSTOMER_BARCODE_PRC` writes a history copy before changing `FRIWO_BARCODE`. `P_UNLINK_SPATRONIC` copies the link to history with a supplier barcode placed in the `FRIWO_BARCODE` field, then removes current barcode/link/supplier/internal-UID and supplier-machine ICT records. Treat source barcode role according to the operation, not column name alone.
- `LINK_BARCODE_HOUSING_HISTORY` is therefore a lifecycle/audit sink, not a second current-link table. It has no listed index; a broad value-overlap query against the 46M-row current table timed out at 60 seconds. This is an execution limit, not a negative relationship result.
- `TRS_COMMON_PKG.INSERT_CONVERT_DATA_HISTORY` writes directional `OLD_BARCODE`/`NEW_BARCODE`, old/new order and part, and transfer time into `TRANSFER_BARCODE_HISTORY`. Supplier-link and data-ATE routines read or remove rows by old/new barcode. Interpret this as conversion lineage; do not equate either endpoint to current state without time- and process-scoped checks.
- `LINK_BARCODE_PANEL_BACKUP_TRG` uses `LINK_BARCODE_PANEL_SEQ` when assigning a missing panel ID. This does not establish copy semantics; the sampled backup/current PCB overlap remains sample-only.
- Code evidence: `schema_code_relationship_analysis_2026-10-03.json`; the attempted broad history query is recorded as a timeout in the run log, not as zero overlap.


## Superseding administrator clarification — UID, serial, HU and rework order semantics (2026-11-16)

- MES UID, internal barcode and FRIWO barcode are the same internal-unit identity in the MES production genealogy; do not model or report them as three independent serials.
- Customer barcode is the outer/customer-facing serial identity. It includes values from both GSID and legacy STIHL serial families. Keep GSID and STIHL as distinct source/generation families, while recognizing both as customer-barcode populations.
- SAP HU identity is represented by FINISHED_GOOD_PS.BARCODE_BOX and FINISHED_GOOD_PS.BARCODE_PALETTE. Box barcode starts with `1`; pallet barcode starts with `2`. Prefix is a type convention, with source-field validation preferred.
- A production order number starting with `6` is a reworked production order. Preserve the original order identifier and classify it as rework; do not merge it with another order absent an explicit link.
- Canonical reporting chain: panel/PCB barcode → MES UID/internal barcode/FRIWO barcode → customer barcode (GSID or STIHL) → SAP HU box/pallet.
- These are administrator-confirmed business semantics. Existing code/data evidence documents implementation details and discrepancies; it must not be used to negate these definitions. Record mismatches as validation tasks.


**Order-number normalization note:** apply the leading-`6` rework classification to the canonical MES ORDER_NO after the documented SAP AUFNR-to-MES normalization (remove SAP AUFNR leading zeroes while retaining the original AUFNR). Do not test the raw zero-padded AUFNR prefix and miss a rework order.


## MES/MOM canonical rule reference — 2026-11-16

The consolidated administrator-confirmed process rules and MES/MOM interpretation standard are maintained in [MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md](MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md). Apply that document as the canonical cross-cutting rule set for process analysis, genealogy, Material Readiness, mining and reporting.

Explicit panel rule: every SMT panel has its own Panel Barcode. This identifies the physical panel and remains distinct from the individual MES UID / internal barcode / FRIWO barcode. MI / Link Panel establishes the relationship between those identities; do not collapse them into one barcode identity.
