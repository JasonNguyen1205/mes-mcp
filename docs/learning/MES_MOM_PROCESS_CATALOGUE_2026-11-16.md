# MES/MOM Process Knowledge Catalogue

**Version:** 1.0
**Created:** 2026-11-16
**Last reviewed:** 2026-11-27
**Source:** Admin-confirmed MOM rules, SAP routing model, P7 code map, RAG domain knowledge
**Status:** CANDIDATE — semantics verified against admin-confirmed process rules; bounded production-row validation completed for specific genealogy/packing/routing scopes, while Work Center mapping, MI inspection, SO route effectivity and broader process coverage remain open.

---

## 1. Canonical Process Categories

### 1.1 Production-Level Classification

| Category | Evidence Class | Key Semantic Rule | Validation Gap |
|----------|---------------|-------------------|----------------|
| SMD (Semiconductor Die) | SAP Work Center classifies production level; SAP operation context separate from MES Routing/station sequence; actual execution requires independent station evidence | `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` | Local Work Center-to-level mapping not yet verified in live reference data |
| SMT (Surface-Mount Technology) | Same five-evidence-dimension rule as above | Same routing model | Same gap — no approved plant config mapping |
| MI (Material Inspection) | Distinct process scope; GSID/STIHL are customer barcode families and must not be conflated with MI | MOM rules §4.2 and Admin Confirmed Process Rules | MI inspection/acceptance evidence remains UNVERIFIED; panel-to-UID identity is verified separately |
| Final Assembly | Same rule; SAP Work Center is the classifier, not PART_NO or V_PRODUCTION_PLAN alone | Routing model + MOM rules | Policy documented; live Work Center-to-level mapping and SO route effectivity remain UNVERIFIED |

**Evidence Classes Used:** USER_CONFIRMED_RULE, SCHEMA_VERIFIED, LIVE_ROWS_VERIFIED_FOR_SCOPE, MAPPING_VERIFIED, MES_ROUTE_VERIFIED, EXECUTION_VERIFIED_FOR_SCOPE, CANDIDATE, UNVERIFIED, NOT_FOUND_IN_THIS_SCOPE, TIMEOUT, BLOCKED.

### 1.2 Traceability & Genealogy

| Process | Evidence Class | Key Semantic Rule | Validation Gap |
|---------|---------------|-------------------|----------------|
| FA↔PCBA order link | TRACE.MES_INTERNAL_UID + LINK_BARCODE_HOUSING/PANEL exact keys | oracle_mes_resolve_so_genealogy; oracle_mes_so_unit_traceability (code/test; MES MCP process started after code changes 2026-11-26 16:33; current live descriptor and high-level route smoke not reverified) | Historical bounded 21-product case verifies Panel→PCB→FRIWO/Internal UID→customer EXTERNAL_UID 21/21; superseded for newer cohort by 353-unit evidence in §7.1; full SO population incomplete |
| Unit serial identity | MES UID / internal / FRIWO are canonical; physical SMT Panel Barcode is SEPARATE | MOM rules §3.1; MES_SERIAL_LOGIC_ANALYSIS | Historical 21-unit sample verified LINK_BARCODE_PANEL.PCB_BARCODE = FRIWO/Internal UID; superseded by 353/353 panel→UID evidence in §7.1. Panel barcode remains a separate physical panel identity. |
| HU box/pallet mapping | BARCODE_BOX / BARCODE_PALETTE fields; customer GSID/STIHL families separate | MOM rules §4.2; MATERIAL_DATA_TERMINOLOGY; oracle_mes_so_unit_traceability (code/test; service started after changes 2026-11-26 16:33; live tool-level acceptance unverified) | Historical 21-unit sample: 17/21 current FG pairs. Superseded by 2026-11-27 cohort evidence: 256/353 current FG pairs, 18 Box IDs, one Pallet ID; 97 exact-key current-FG not-found with unresolved disposition. See §7.1. |

### 1.3 Rework Classification

| Rule | Evidence Class | Description | Validation Gap |
|------|---------------|-------------|----------------|
| Normalized MES ORDER_NO starting with "6" = rework | USER_CONFIRMED_RULE | MOM rules classification rule; source-confirmed by administrator | No bounded query tested the full distribution of 6X orders vs non-6X orders yet |

### 1.4 Routing vs Execution (Five-Dimension Model)

| Dimension | Source | Semantic Rule | Validation Gap |
|-----------|--------|---------------|----------------|
| Dimension 1: SAP Work Center classification | SAPSR3 work-center metadata | Classifies MES production level; not execution evidence | Local mapping verified only via schema, not business rows |
| Dimension 2: SAP operation/routing context | SAPSR3 routing tables | Separate from Work Center classification; separate from MES Routing | Business-row verification pending allowlist approval |
| Dimension 3: Part-level shared/standard MES Routing (baseline) | TRACE.ROUTING by exact PART_NO | Defines the Part-level baseline when rows exist; multiple SOs may reuse it; does NOT prove an SO-specific plan or execution | Verified for existing parts via resolve_so_routing tool |
| Dimension 4: SO-level planned route | TRACE.V_PRODUCTION_PLAN by exact ORDER_NO | Defines the order-specific planned station sequence; planning only — does NOT prove actual execution | Verified for existing orders via resolve_so_routing tool |
| Dimension 5: Actual station/test/rework execution | TRACE station/evidence views, LINECONTROL | Independent evidence layer; proves actual execution | Verified per-order through so_production_evidence and timeline tools |

### 1.5 Material Readiness (Current Source Boundaries)

| Source Category | Status | Exclusion Policy |
|-----------------|--------|-----------------|
| BOM structure (MAST/STPO) | APPROVED for discovery | Must use bounded SAPSR3 objects@S4 through unified path |
| Production version (MKAL/AFPO) | VERIFIED — production-version selection confirmed for test orders 1031102, 1031364 | Limited to 2-row sample; not generalizable |
| Component demand (RESB) | VERIFIED | Must use unified query path with binds and row bounds |
| Material-issue projections | EXCLUDED per operator hold | Until re-enabled by user |
| Transfer/issue history, MES staging | EXCLUDED per operator hold | Same as above |
| MI sources | EXCLUDED per operator hold | Same as above |
| IFS-named objects | ALWAYS EXCLUDED (99-ifs-exclusion.md) | All tables containing "IFS" substring in identifier |
| TRACE.COMPONENT_USED | EXCLUDED from MR | Source exclusion in project policy |

### 1.6 UOM Semantics (Plant-Specific)

| Code | Meaning | Scope |
|------|---------|-------|
| ST | 1 piece | Plant convention — not universal SAP standard |
| ST3 | 1,000 pieces | Plant convention; verify via T006/T006A + material MARM |
| G | gram | SI mass unit; dimension verified via SAP central definitions |

---

## 2. Process Map — Evidence Flow

```
[Customer PO] → [SAP Order/AUFNR] → [MES ORDER_NO] → [Routing/Stations]
      ↓                ↓                   ↓              ↓
   V_PRODUCTION_PLAN   AFPO/MKAL        MV_PP_ORDER    resolve_so_routing
   (planning)          (prod-version)   (dates)         → production-level
                                                          + station sequence
      ↓                                                        ↓
[Production Execution] ← [Station evidence/test/rework]
   ✓ so_production_evidence
   ✓ so_timeline
   ✓ LINECONTROL state
   ✓ Finished-good/packing tables
```

### 2.1 Evidence Chain for Each Process Step

| Step | Required Evidence Source | Optional Evidence | Status Label Default |
|------|-------------------------|-------------------|---------------------|
| Order creation | MV_PP_ORDER, AFPO | V_PRODUCTION_PLAN | UNVERIFIED |
| Routing assignment | resolve_so_routing (SAP + MES) | SAP_OPERATION_LIST@S4 (pending) | UNVERIFIED until schema→rows verified |
| Component staging | so_material_transfer | MV_MATERIAL_ISSUE (excluded from MR) | CANDIDATE |
| Execution at station | LINECONTROL events, test/rework views | so_production_evidence | EXECUTION_VERIFIED_FOR_SCOPE when rows present |
| Quality disposition | QM views, inspection lots | QAVE usage decisions | UNVERIFIED until QM release verified |
| Finished/packing | FINISHED_GOOD_PS, packing tables | LINECONTROL output | LIVE_ROWS_VERIFIED_FOR_SCOPE when rows present |

---

## 3. Report Contracts (6 Contracts)

See `MES_REPORT_CONTRACTS.md` for detailed report schemas, data sources, evidence requirements, and tool mappings.

---

## 4. Governance Rules Applied

- **Production read-only:** Documentation edits do not execute SQL. When live evidence is required, use only bounded read-only queries through the authenticated Local Cline MCP and approved Unified MES MCP path; no DML/DDL or production writes. Keep source-specific evidence labels — do not classify every semantic as CANDIDATE by default.
- **Evidence labels:** All claims use the seven standard labels from `MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`.
- **IFS exclusion:** Per `99-ifs-exclusion.md`, no IFS-named tables appear in this catalogue.
- **Work Center five-dimension model:** SAP Work Center classification, SAP operation/routing context, Part-level shared/standard MES Routing, SO-level planned route, and actual execution evidence are five separate dimensions. Never collapse.
- **Material Readiness operator hold:** Current sources exclude issue/projection, transfer/issue history, staging/fulfillment, MI, and IFS-named objects.
- **Rework classification:** Normalized ORDER_NO starting with 6 = rework (admin-confirmed).

---

## 5. Candidate vs Verified Semantics

### Verified (ADMIN-CONFIRMED)
- MOM process rules: `.cline/memory/mes-mom-admin-confirmed-rules-20261116.md`
- Work Center five-dimension model: `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`
- S/4 DB-link timeout policy (default 30s, narrow scope up to 30min)
- SO/AUFNR identity normalization with MV_PP_ORDER for date milestones

### Verified (LIVE SOURCE CHECKED)
- Production-version BOM gate: orders 1031102 and 1031364 — MKAL version 1X01 valid, MAST BOM assignment confirmed
- Live row count: page_exhausted=true for all four checked scopes

### Candidate (Needs Case Verification)
- Local Work Center-to-production-level mapping
- Cross-family HU box/pallet barcode mapping
- Full 6X rework order distribution analysis
- SAP operation/business-row access paths

---

## 6. RAG Index Entries

This catalogue is indexed in:
- `rag/mes/RAG_INDEX.md` (MES domain index) — entry added below
- `docs/MES_AGENT_MODULE_CATALOG.md` — cross-reference added


## 7. Evidence refresh — 2026-11-27

This addendum supersedes older sample-size and packing-coverage statements only for the exact newer scope below. Earlier 21-unit observations remain historical evidence and are not deleted.

### 7.1 FA/PCBA genealogy and packing

Scope: FA SO 1030247 / Part 20003377 ↔ PCBA SO 1030248 / Part 20007381.

- 353/353 exact panel → PCB → FRIWO/Internal UID links verified. 353/353 exact Internal UID → Customer Barcode links verified. Keep physical Panel Barcode distinct from unit UID.
- Station evidence: 1,138 events across 353 UIDs; ICT 480 events/353 UIDs, High Voltage 359/353, Final Test 299/270. All nine bounded source queries completed. DATA_AOI, DATA_AOI_REWORK, DATA_MI, DATA_ATS, DATA_BURN_STATION and DATA_REWORK were complete-empty in this exact cohort only.
- 256/353 units have exact current FINISHED_GOOD_PS pairs; 97 are NOT_FOUND by exact current internal/customer keys. Their disposition remains unresolved; do not infer unpacked, scrapped, failed, physically missing or current station.
- Packing: 256 PCS, 18 distinct Box IDs and one Pallet ID. Seventeen boxes contain 15 PCS each; Box No. 817 contains one PCS. Exact Pallet 00000020000000098254 returned 256 rows in one exhausted page, 256 distinct Customer Barcodes, 256 distinct Internal UIDs, no duplicates; all Customer Barcodes have 19 characters.
- Exact live key examples: Customer Barcode 9675954026294012396 → Internal UID 20007381-0000001-1030248-101; Box 10000002120617 → Customer Barcode 9675954026294012577 / Internal UID 20007381-0000187-1030248-101 / Pallet 00000020000000098254. Preserve the full 14-digit Box ID and 20-digit Pallet ID.
- The raw MES_INTERNAL_UID CURRENT_LOCATION value is not current physical station evidence without timestamp/update-semantics validation. Use per-unit station timelines for execution evidence.

### 7.2 Routing and MI evidence

- Correct station dictionary join is TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX. The bounded eight-Part query returned 78 rows, exhausted, with no unmatched dictionary rows or duplicate route-row keys. Do not join by contract + route index.
- SAP Work Center-to-production-level mapping remains UNVERIFIED. Keep Work Center classification, SAP operation/routing, Part-level shared MES route, SO-level planned route and actual station execution separate.
- Panel-to-UID identity links at MI / Link Panel are verified in the cohort; actual MI inspection/acceptance remains UNVERIFIED because DATA_MI was empty in this exact station-event scope. Empty DATA_MI rows do not prove MI was skipped or not performed elsewhere.
- Historical DDL snapshot (2026-10-03) for TRACE.V_PRODUCTION_SCHEDULE_MI contains DATA_ICT references, PRODUCTION_PLAN_IFS and SAP_WORK_CENTER, but no DATA_MI reference. Its QTY/FULLFILL/STATUS derive from ICT pass-count and packing/date logic. Treat it as a schedule/packing projection, not MI inspection/acceptance evidence. This is historical DDL-derived candidate knowledge; the live view definition was not reverified on 2026-11-27.
- SO-specific route effectivity/planned route remains separate from Part-level shared route; do not infer the SO plan from Part-level route alone.

### 7.3 Current Material Readiness examples

- ZP01 overall verdict remains UNVERIFIED; release BLOCKED_NOT_READY_FOR_RELEASE; SHORTAGE NOT_PROVEN. The automated MR miner remains paused.
- PO 4500021658/00010 is historical 500 ST receipt evidence; its referenced PR exact key was NOT_FOUND, EKKN had no exact assignment, and current checked stock buckets were zero. Do not count it as current supply.
- PO 4500095037/00010 is a future-supply candidate for material 000000000001855372: 800 ST remaining by EKET arithmetic due 2026-12-17, but no EKES confirmation for the remaining 800, no EKKN assignment, current checked stock zero, PR 372 ST vs PO 1,200 ST mismatch, and raw release/QM fields unmapped. It is NOT YET ELIGIBLE / NOT ALLOCATED.
- Detailed evidence is in the 2026-11-27 ZP01 case reports and JSON artifacts under outputs/mes-learning; the current execution handoff is MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-27.md.

