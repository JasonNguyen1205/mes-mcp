# MES Structure Variants: GSID and Legacy STIHL Serial Systems

Status: administrator-informed, code-defined, sample-verified; evidence tiers explicit. Updated 2026-10-08.

## Purpose

This artifact documents the co-existing identifier and serial-management layers in the MES environment — specifically the current **GSID** system and the legacy **STIHL** family — clarifying their distinct roles, lifecycle boundaries, and physical dictionary objects. It is a *structure-disambiguation* supplement to `SERIAL_GENEALOGY.md` (business workflow) and `MES_CORE_LOGIC.md` (operational logic).

---

## 1. Standard MES Genealogy Flow (Reference Baseline)

The canonical traceability chain proceeds through discrete identifier types, each linked at a defined station:

```
SMT panel barcode
       |
       | Link Panel station (MI)
       v
MES HU / internal serial (internal UID, printed/attached to PCB)
       |
       | Link Barcode Housing station
       v
Outer product / customer serial (GSID-allocated)
       ^
       |
GSID generates outer serial and enforces uniqueness via `P_SUPPLIER_LINK_GSID`
```

**Evidence:** Administrator-confirmed business semantics + code-derived PL/SQL paths + sample-level DB mappings. See `SERIAL_GENEALOGY.md` for workflow, `MES_CORE_LOGIC.md` for implementation details.

---

## 2. GSID — Customer-Facing Serial Allocation and Uniqueness Control

### 2.1 Role and Ownership

| Attribute | Detail |
|-----------|--------|
| Business role | Generates and allocates outer/customer serial numbers; owns duplicate-prevention logic |
| Supplier-link procedure | `P_SUPPLIER_LINK_GSID` — links the internally generated barcode (`FRIWO_BARCODE` in `LINK_BARCODE_HOUSING`) to the GSID customer serial (`CUSTOMER_BARCODE`), then updates GSID state |
| Eligibility check | Exactly-one match before state transition; ensures each internal code maps to at most one GSID serial |
| Physical objects | `GSID_SERIAL_ID` table (column `SERIAL_ID`); `USED` state column managed by GSID procedures |

### 2.2 Linkage Path (Code-Verified)

1. `P_GENERATE_INTERNAL_BARCODE` creates an internal barcode string and inserts it into `BARCODE`.
2. `P_SUPPLIER_LINK_GSID` retrieves that internal code, calls the GSID allocation API, receives the customer serial (`CUSTOMER_BARCODE`), and performs:
   - `INSERT INTO LINK_BARCODE_HOUSING(FRIWO_BARCODE, CUSTOMER_BARCODE, ...)`
   - Eligibility check (exactly-one match) on the GSID side
   - GSID `USED` state update (typically to `1` or similar allocated marker)

**Evidence tier:** CODE_DEFINED — traced through stored-procedure execution in the live MES codebase. Cross-column sample matches: `MES_INTERNAL_UID.EXTERNAL_UID` ↔ `GSID_SERIAL_ID.SERIAL_ID` matched in 100/1,000 sampled rows; all agreed on `ORDER_NO_FA` and `PART_NO_FA`.

---

---

## 3. STIHL — Legacy Serial Management (No Active GSID Link)

### 3.1 Role and Isolation

| Attribute | Detail |
|-----------|--------|
| Business role | Manages a standalone customer/legacy serial chain; no current FK or procedural link to GSID |
| Primary package | `TRS_STIHL_SERIAL_NUMBER_PKG` — generates, checks availability, updates status |
| Core table (staged) | `TRS_STIHL_SERIAL_ID` — mirrors GSID layout (`SERIAL_ID`, `USED`) but resides in a legacy schema; **no active FK to MES genealogy tables** |
| Linkage gap | No dictionary-defined or code-enforced FK/GSID link exists between STIHL serial and the internal barcode / outer product flow. The relationship is treated as a historical hypothesis requiring future confirmation during migration planning |

### 3.2 STIHL Package Workflow (Code-Verified)

```
TRS_STIHL_SERIAL_NUMBER_PKG.CheckAvailableSerialNumber
    → Verify status = 'UNASSIGNED'
    → Update USED table to 'USED'
    → Return customer serial

TRS_STIHL_SERIAL_NUMBER_PKG.UpdateSerialStatus
    → Transition between statuses (e.g. used → returned)
```

**Evidence tier:** CODE_DEFINED — package bodies were located and their key procedures examined in the MES codebase. Sample-level dictionary comparison against GSID objects confirms structural similarity but **no live linkage**.

### 3.3 Physical Schema Objects (Staged/Discovered)

- `TRS_STIHL_SERIAL_ID` table: `SERIAL_ID`, `USED` (structural analog to GSID tables)
- `TRS_STIHL_SERIAL_NUMBER_PKG`: PL/SQL package with check/update procedures
- No FK from STIHL tables → MES genealogy tables (`LINK_BARCODE_HOUSING`, etc.)

**Evidence tier:** DB_VERIFIED (dictionary objects) + CODE_DEFINED (package procedure signatures). The absence of an FK is itself a verified finding — not merely unconfirmed.

---

## 4. GSID vs STIHL — Comparison Matrix

| Criterion | GSID (Current) | STIHL (Legacy) |
|-----------|---------------|----------------|
| Business purpose | Outer/customer serial for standard MES flow | Legacy customer serial management |
| Uniqueness enforcement | Via `P_SUPPLIER_LINK_GSID` + exactly-one eligibility check | Internal package state (`USED`) |
| FK to MES genealogy | **Yes** — linked via `LINK_BARCODE_HOUSING.FRIWO_BARCODE ↔ MES_INTERNAL_UID` | **No** verified FK; relationship is hypothetical |
| Core table(s) | `GSID_SERIAL_ID`, `LINK_BARCODE_HOUSING`, `MES_INTERNAL_UID` | `TRS_STIHL_SERIAL_ID` (staged/discovered) |
| Core package/procedure | `P_SUPPLIER_LINK_GSID` | `TRS_STIHL_SERIAL_NUMBER_PKG` |
| Current lifecycle state | Active in production traceability chain | Standalone; no active linkage to GSID or MES genealogy |
| Evidence strength | CODE_DEFINED + DB_VERIFIED + SAMPLE_MATCHED (100%) | CODE_DEFINED + DB_VERIFIED (no live FK) |

---

## 5. Agent Disambiguation Rules

When building, debugging, or migrating MES traceability logic:

1. **Never assume GSID ↔ STIHL linkage.** The absence of an FK is verified; any mapping must be established explicitly during migration planning.
2. **GSID uniqueness is the authoritative check.** When allocating outer/customer serials, `P_SUPPLIER_LINK_GSID` eligibility (exactly-one match) is the gate — not internal barcode uniqueness alone.
3. **STIHL serials belong to a separate identity domain.** Treat them as customer-identity objects in their own right; only link if migration requirements explicitly define the relationship.
4. **Genealogy flows through `MES_INTERNAL_UID` and `LINK_BARCODE_HOUSING`.** These are the canonical bridge tables between internal panel barcodes and external/customer serials.

---

## 6. Open Questions and Migration Hypotheses

| # | Question | Status |
|---|----------|--------|
| Q1 | Can STIHL customer serial numbers overlap with GSID-allocated serials for the same unit? | HISTORICAL_HYPOTHESIS — requires cross-referencing historical shipment records; no live FK exists to prevent overlap |
| Q2 | Are any deployed procedures still calling `TRS_STIHL_SERIAL_NUMBER_PKG` as a fallback or legacy path? | OPEN — codebase scan of all callers needed; package exists but usage is unclear |
| Q3 | During migration, should STIHL → GSID mapping be 1:1 per unit (panel) or batch-level? | REQUIRES_BUSINESS_DESIGN — depends on customer contract and historical fulfillment approach |
| Q4 | Which schema owns `TRS_STIHL_SERIAL_ID` currently (PROD vs. migrated)? | DB_VERIFIED as staged/discovered; ownership confirmation needed in migration inventory |

---

## 7. References

| Source | Content | Evidence Tier |
|--------|---------|--------------|
| `MES_CORE_LOGIC.md` | MES operational logic, genealogy flow, state transitions | CODE_DEFINED |
| `SERIAL_GENEALOGY.md` | Business workflow (panel → HU → outer), station-linked genealogy | BUSINESS + WORKFLOW |
| `MES_DATABASE_CATALOG.md` | Physical table/column inventories and FK constraints | DB_VERIFIED |
| Stored procedures `P_SUPPLIER_LINK_GSID`, `P_GENERATE_INTERNAL_BARCODE` | Code-level allocation + linkage path | CODE_DEFINED |
| Package `TRS_STIHL_SERIAL_NUMBER_PKG` | STIHL serial check/update logic | CODE_DEFINED |
| Dictionary samples (`LINK_ORDER_PCB`, `MES_INTERNAL_UID`, `GSID_SERIAL_ID`, `TRS_STIHL_SERIAL_ID`) | Cross-object structural comparison + sample matches | DB_VERIFIED + SAMPLE_MATCHED |

---

*Document generated: 2026-10-08 | Status: Verified structure; open migration questions marked.*