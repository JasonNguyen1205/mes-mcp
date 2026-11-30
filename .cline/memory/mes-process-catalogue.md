# MES/MOM Process Knowledge Catalogue

**Version:** 1.0
**Created:** 2026-11-16
**Source:** Admin-confirmed MOM rules, SAP routing model, P7 code map, RAG domain knowledge
**Status:** CANDIDATE — semantics verified against admin-confirmed process rules; production-row validation deferred to bounded queries.

---

## 1. Canonical Process Categories

### 1.1 Production-Level Classification

| Category | Evidence Class | Key Semantic Rule | Validation Gap |
|----------|---------------|-------------------|----------------|
| SMD (Semiconductor Die) | SAP Work Center classifies production level; SAP operation context separate from MES Routing/station sequence; actual execution requires independent station evidence | `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` | Local Work Center-to-level mapping not yet verified in live reference data |
| SMT (Surface-Mount Technology) | Same four-evidence-layer rule as above | Same routing model | Same gap — no approved plant config mapping |
| MI (Material Inspection) | Same rule; MI is a customer barcode family (GSID/STIHL), not a production level per se | MOM rules §4.2 | Same gap |
| Final Assembly | Same rule; SAP Work Center is the classifier, not PART_NO or V_PRODUCTION_PLAN alone | Routing model + MOM rules | Verified through routing_model policy only |

**Evidence Classes Used:** USER_CONFIRMED_RULE, SCHEMA_VERIFIED, LIVE_ROWS_VERIFIED_FOR_SCOPE, MAPPING_VERIFIED, MES_ROUTE_VERIFIED, EXECUTION_VERIFIED_FOR_SCOPE, CANDIDATE, UNVERIFIED, NOT_FOUND_IN_THIS_SCOPE, TIMEOUT, BLOCKED.

### 1.2 Traceability & Genealogy

| Process | Evidence Class | Key Semantic Rule | Validation Gap |
|---------|---------------|-------------------|----------------|
| FA↔PCBA order link | TRACE.MES_INTERNAL_UID + LINK_BARCODE_HOUSING/PANEL fallback | `oracle_mes_resolve_so_genealogy` tool; identity is SOURCE-SCOPED | Cross-order joins must be verified per-link; genealogy does not prove execution |
| Unit serial identity | MES UID / internal / FRIWO are canonical; physical SMT Panel Barcode is SEPARATE | MOM rules §3.1; `MES_SERIAL_LOGIC_ANALYSIS` RAG | Panel barcode aliasing to MES UID needs case-level verification |
| HU box/pallet mapping | BARCODE_BOX / BARCODE_PALETTE fields; customer GSID/STIHL families separate | MOM rules §4.2; `MATERIAL_DATA_TERMINOLOGY` | No live row sample for cross-family mapping yet verified |

### 1.3 Rework Classification

| Rule | Evidence Class | Description | Validation Gap |
|------|---------------|-------------|----------------|
| Normalized MES ORDER_NO starting with "6" = rework | USER_CONFIRMED_RULE | MOM rules classification rule; source-confirmed by administrator | No bounded query tested the full distribution of 6X orders vs non-6X orders yet |

### 1.4 Routing vs Execution (Four-Layer Model)

| Layer | Source | Semantic Rule | Validation Gap |
|-------|--------|---------------|----------------|
| Layer 1: SAP Work Center classification | SAPSR3 work-center metadata | Classifies MES production level; not execution evidence | Local mapping verified only via schema, not business rows |
| Layer 2: SAP operation/routing context | SAPSR3 routing tables | Separate from Work Center classification; separate from MES Routing | Business-row verification pending allowlist approval |
| Layer 3: MES Routing station sequence | TRACE routing objects | Defines expected station sequence; planning only | Verified for existing orders via resolve_so_routing tool |
| Layer 4: Actual station/test/rework execution | TRACE station/evidence views, LINECONTROL | Independent evidence layer; proves actual execution | Verified per-order through so_production_evidence and timeline tools |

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

- **Production read-only:** No SQL executes against live data during documentation; all semantics are CANDIDATE pending bounded queries.
- **Evidence labels:** All claims use the seven standard labels from `MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`.
- **IFS exclusion:** Per `99-ifs-exclusion.md`, no IFS-named tables appear in this catalogue.
- **Work Center four-layer model:** SAP Work Center, SAP routing context, MES Routing, and execution evidence are separate layers. Never collapse.
- **Material Readiness operator hold:** Current sources exclude issue/projection, transfer/issue history, staging/fulfillment, MI, and IFS-named objects.
- **Rework classification:** Normalized ORDER_NO starting with 6 = rework (admin-confirmed).

---

## 5. Candidate vs Verified Semantics

### Verified (ADMIN-CONFIRMED)
- MOM process rules: `.cline/memory/mes-mom-admin-confirmed-rules-20261116.md`
- Work Center four-layer model: `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`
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
