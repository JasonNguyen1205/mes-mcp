# MES Serial Genealogy — Agent Memory
Status: administrator-confirmed business semantics, supplemented by code-derived behavior and partial database verification. Evidence tiers are distinguished below. Updated 2026-10-03.

## Business identifiers
- **MES HU / internal serial**: administrator uses `MES_SERIAL*` as the business-family label. The live dictionary has no exact `MES_SERIAL%` prefix; it contains `MES_INTERNAL_UID` and related procedures. The MES HU/internal serial is printed and attached to the PCB.
- **Panel barcode**: identifies an individual panel coming out of SMT. At MI, the panel barcode is linked to the internal serial at the **Link Panel** station.
- **Outer product/customer serial**: customer/product-facing serial. The internal serial is linked to it at the **Link Barcode Housing** station.
- **GSID**: system that generates outer serial numbers and manages uniqueness / duplicate prevention.
- **Legacy serial family**: administrator calls it “STHIL”; the live dictionary spells the physical prefix `STIHL` (for example `STIHL_SERIAL_NUMBER`). Treat it as legacy context until migration and ownership boundaries are verified.

## Confirmed genealogy workflow
```text
SMT panel barcode
      |
      | Link Panel station (at MI)
      v
MES HU / internal serial (printed and attached to PCB)
      |
      | Link Barcode Housing station
      v
Outer product / customer serial
      ^
      |
GSID generates outer serial and enforces uniqueness
(physical `STIHL_*` objects; administrator terminology: “STHIL”)
```

## Agent interpretation rules
- Do not conflate panel barcode, internal serial/MES HU, and outer/customer serial; they are distinct identifier types.
- Use explicit link records/events to reconstruct genealogy; do not infer a link from matching text or timestamps alone.
- Preserve the station and process stage when describing a link: panel-to-internal occurs at MI / Link Panel; internal-to-outer occurs at Link Barcode Housing.
- GSID is the authority for outer serial generation and duplicate control according to the administrator's description. Verify exact allocation/validation API and database objects before implementing integrations.
- The administrator-termed STHIL / dictionary-spelled STIHL family is legacy context, not automatically the current source of truth.
- Never expose real serial values in general-purpose RAG. Use masked or synthetic examples.

## Remaining data model validation
- Map administrator-termed MES_SERIAL Unit/Serial semantics to physical `MES_INTERNAL_UID` and station-link records; no exact `MES_SERIAL%` object exists in the live dictionary.
- Fully verify panel barcode ↔ `BARCODE.BARCODE` (1,000/1,000 sample matches, full-table query timed out) and `MES_INTERNAL_UID.EXTERNAL_UID` ↔ `GSID_SERIAL_ID.SERIAL_ID` (100/1,000 sample matches).
- Validate the current-vs-history lifecycle for all unlink/relink paths, including the two unmatched order pairs and housing link exceptions.
- STIHL (administrator-termed STHIL)-to-GSID migration, synchronization, and historical lookup behavior remains unverified.

## Evidence distinction
The workflow and identifier semantics above are administrator-confirmed business facts. Some implementation behavior is now code-defined and some mappings are database-verified or sample-only; see `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md` for the evidence tiers.


## Administrator-confirmed production semantics — 2026-10-02

### MES_SERIAL is the administrator's Unit / Serial business anchor

- Administrator-confirmed: MES_SERIAL is the central Unit / Serial business family.
- Live dictionary finding: no physical TRACE object begins with `MES_SERIAL`; `MES_INTERNAL_UID` and associated PL/SQL are present. Preserve the distinction between the business-family label and physical object names.
- Station-link records connect product levels. Reconstruct genealogy from these records, preserving station/process context; do not treat a station link as a declared FK.
- Exact mapping of all station paths and lifecycle/cardinality remains under validation.

### Order relationships are many-to-many

- One lower-level order can be used by multiple higher-level orders.
- One higher-level order can use multiple lower-level orders.
- Model the business relationship as many-to-many and preserve the linking record/station/context.
- Do not force a single parent order, unique child order, or one-to-one relation. Do not infer order genealogy from order number similarity alone.

### History records explain removals from current tables

History tables retain information about records removed from current/main tables. A current-state query alone can therefore miss a valid past relationship.

Confirmed cases:

1. **Housing / PCB separation:** the housing-barcode link is deleted from the current link data. Consult the corresponding history data to reconstruct the former link.
2. **Packaging cancellation — carton:** when a carton is canceled, or a unit is removed from a carton, its row is deleted from Finish Good PS.
3. **Packaging cancellation — pallet:** when a pallet is canceled, the pallet-column data is deleted.

Interpretation rules:

- Distinguish current-state rows from historical records/events.
- A missing current link is not proof that the relationship never existed.
- Reconstruct prior state only when the relevant history record supports it; do not fabricate a link from timestamps or serial formats.
- Physical history tables and code paths now identified for housing (`LINK_BARCODE_HOUSING_HISTORY`), child-board links (`DATA_LINK_CHILDREN_HISTORY`), and packaging (`FINISHED_GOOD_PS_HISTORY`). Operation codes, full retention behavior, and row-level coverage remain to be verified.
- These semantics are administrator-confirmed business rules; some physical mappings are code-defined and sample-checked, but not every lifecycle path is fully validated.

## Latest live sample evidence — 2026-10-03

Sampling policy: take only the newest bounded rows, ordered by a discovered DATE/TIMESTAMP column. Identifier-like values are stable-HMAC pseudonymized; employee and remark fields are excluded.

- `TRACE.LINK_BARCODE_HOUSING`: 5 latest rows ordered by `DATE_OF_LINK DESC`; newest observed timestamp `2026-10-02 16:26:05`. Sample columns include `ORDER_NO`, `FRIWO_BARCODE`, `CUSTOMER_BARCODE`, `DATE_OF_LINK`, and `PART_NO`. The sample shows repeated order/part pseudonyms with distinct internal/customer barcode pseudonyms.
- `TRACE.LINK_BARCODE_PANEL`: 5 latest rows ordered by `DATE_OF_LINK DESC`; newest observed timestamp `2026-10-02 21:36:21`. Sample columns include `PANEL_BARCODE`, `PANEL_BARCODE2`, `PCB_BARCODE`, `DATE_OF_LINK`, `ORDER_NO`, and `PART_NO`. The sample shows one panel pseudonym associated with multiple distinct PCB pseudonyms at the same timestamp and order/part pseudonyms.
- These are bounded current-table observations, not proof of global uniqueness/cardinality or past state. Compare corresponding history tables before reconstructing removed links.

## Cross-column mapping probes — 2026-10-03 (sample evidence only)

These probes test administrator-described semantics against physical columns whose names differ. They are not full-table verified relationships:

- `LINK_BARCODE_PANEL.PCB_BARCODE` matched `BARCODE.BARCODE` in 1,000/1,000 first-row and 5,000/5,000 block-sampled rows; all sampled rows also matched on `ORDER_NO` and `PART_NO`. This is strong sample evidence for the PCB barcode-to-barcode-master candidate, but the full-table query timed out.
- `LINK_BARCODE_HOUSING.BARCODE_ID` numerically overlapped `BARCODE.BARCODE_ID` in 946/1,000 sampled rows, but trigger DDL proves independent sequences. Treat this as a sequence collision, not a key; order matched in 0 and part in 9.
- `MES_INTERNAL_UID.EXTERNAL_UID` matched `GSID_SERIAL_ID.SERIAL_ID` in 100/1,000 sampled rows; all 100 matched rows also agreed on `ORDER_NO_FA` and `PART_NO_FA`. This is consistent with an external/customer serial path, but full-table coverage is not established.
- In a 5,000-row housing block sample, `FRIWO_BARCODE` matched `FINISHED_GOOD_PS.INTERNAL_BARCODE` in 4,960 rows and `CUSTOMER_BARCODE` matched `FINISHED_GOOD_PS.BARCODE` on the same row in 4,954. All matched part numbers; 2,724 matched FG rows had NULL `ORDER_NO`. This is strong sample-only evidence, not full-table coverage.
- No matches were observed for `LINK_BARCODE_PANEL.PCB_BARCODE` → `MES_INTERNAL_UID.INTERNAL_UID`, or in a 5,000-row block sample for housing `FRIWO_BARCODE` → `BARCODE.BARCODE` and `CUSTOMER_BARCODE` → `GSID_SERIAL_ID.SERIAL_ID`. These are not proofs of absence and conflict with one code-defined supplier-link path; the active population/lifecycle needs investigation.
- A broader housing barcode → `MES_INTERNAL_UID.EXTERNAL_UID` probe timed out; no conclusion.

All counts and caveats are in `trace_cross_column_genealogy_sample_checks_2026-10-03.json`; no raw serials/barcodes were persisted. Keep administrator-confirmed station semantics separate from these sample-level physical mappings.

## Live dictionary and code implementation findings — 2026-10-03

- The administrator's `MES_SERIAL*` label is not an exact physical prefix in the current TRACE dictionary: no `MES_SERIAL%` object was found; `MES_INTERNAL_UID` and related code exist.
- The actual legacy prefix is `STIHL` (`STIHL_SERIAL_NUMBER`, `STIHL_SERIAL_EXPORT`, `STIHL_TRANSFER_STATE`, `TRS_STIHL_SERIAL_NUMBER_PKG`).
- `P_GENERATE_INTERNAL_BARCODE` creates the internal barcode string and inserts it into `BARCODE`. `P_SUPPLIER_LINK_GSID` links that generated internal code (`FRIWO_BARCODE`) to the GSID customer serial (`CUSTOMER_BARCODE`) and changes GSID `USED` state after an exactly-one eligibility check.
- `MES_INTERNAL_UID` is populated through a separate procedure (`P_GENERATE_MES_UID_BY_SUP_ID`); its `EXTERNAL_UID` is set from the supplied customer ID. `P_GET_TEMP_UID` uses `TEMPORARY_LINK_IUID` for `Children_PCB` routing.
- Unlink packages archive current housing/child links into history, remove current rows, clear relevant MES UID fields and set GSID `USED=2`. The GSID package allows `USED=2` in a controlled sequence relink path; generic unused-list selection returns `USED=0` only.
- Detailed code-derived behavior, sequence guardrails, and evidence levels are in `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md`.


## Superseding administrator clarification — identifier semantics (2026-11-16)

The following business semantics are explicitly confirmed by the MES administrator and supersede any earlier wording that treated these identifiers as unrelated business identities:

- **MES UID = internal barcode = FRIWO barcode** in the production genealogy. Treat these as names/roles for the same internal-unit identity in the applicable MES process. Do not report them as three independent serial identities.
- **Customer barcode** is the outer/customer-facing serial identity. Its population includes serials generated/managed by **GSID** and legacy **STIHL** serials. GSID and STIHL remain distinct serial-generation/legacy systems or serial families, but both can supply customer barcode values.
- **SAP Handling Unit (HU)** identity is represented in MES packaging by `FINISHED_GOOD_PS.BARCODE_BOX` and `FINISHED_GOOD_PS.BARCODE_PALETTE` (and corresponding HU history where applicable). A barcode-box value starts with `1`; a barcode-pallet value starts with `2`. Treat these prefixes as administrator-confirmed type conventions; still validate the full value and source field rather than classifying solely from a partial/malformed value.
- **Reworked production order:** a production order number starting with `6` denotes a reworked production order. Preserve the original order number and classify it as rework; do not normalize away the leading `6` or merge it with its source/original order without an explicit relationship record.

### Updated interpretation for genealogy and reports

- Canonical unit-level chain: panel/PCB barcode → MES UID/internal barcode/FRIWO barcode → customer barcode (GSID or STIHL family) → SAP HU packaging identity (box or pallet).
- The panel/PCB barcode remains a separate upstream manufacturing identifier; it is not interchangeable with the internal unit barcode.
- Customer barcode source classification (GSID vs STIHL) must use the source system/serial-family evidence when available. Do not infer the generator solely from the fact that a value is a customer barcode.
- Packaging reports should label BARCODE_BOX as SAP HU carton/box and BARCODE_PALETTE as SAP HU pallet; prefix `1` = box and prefix `2` = pallet.
- Order analytics and Material Readiness must flag order numbers beginning with `6` as rework orders and keep them distinguishable from normal production orders.

### Evidence boundary

All bullets in this addendum are administrator-confirmed business semantics. Existing code and database notes elsewhere in this document describe implementation paths and sampled physical joins; they must not be used to contradict these business definitions. Where code-level columns or paths appear inconsistent, retain the discrepancy as an implementation/data-validation task rather than silently changing the confirmed business meaning.


**Order-number normalization note:** apply the leading-`6` rework classification to the canonical MES ORDER_NO after the documented SAP AUFNR-to-MES normalization (remove SAP AUFNR leading zeroes while retaining the original AUFNR). Do not test the raw zero-padded AUFNR prefix and miss a rework order.


## MES/MOM canonical rule reference — 2026-11-16

The consolidated administrator-confirmed process rules and MES/MOM interpretation standard are maintained in [MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md](MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md). Apply that document as the canonical cross-cutting rule set for process analysis, genealogy, Material Readiness, mining and reporting.

Explicit panel rule: every SMT panel has its own Panel Barcode. This identifies the physical panel and remains distinct from the individual MES UID / internal barcode / FRIWO barcode. MI / Link Panel establishes the relationship between those identities; do not collapse them into one barcode identity.
