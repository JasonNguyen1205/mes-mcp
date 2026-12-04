# MES/MOM Intelligence — Discovery & Knowledge Consolidation

**Cycle:** 1 → 3 (in progress)  
**Started:** 2026-11-17  
**Authority:** .cline/topics/mes-mom-intelligence/ only  

## Cycle 1 Summary (VERIFIED)
- [x] MV_PP_ORDER: 24 rows, all ZP01, COMPLETE
- [x] AUFK: 24 rows, all ZP01, COMPLETE  
- [x] AFPO: 54 items, COMPLETE
- [x] AFKO: 60 rows (3 BOM families), COMPLETE
- [x] RESB: 842 component-demand rows (unconfirmed)
- [x] Mining inventory: 41 indices, 2.8M docs
- [x] SAP Community web research on ZP01 semantics
- [x] LINECONTROL: no current state for 1030731
- [ ] S4 link recovery (BLOCKED — DatabaseError)

## Cycle 2 Status
- [x] Comprehensive findings saved to handoff
- [x] Gap register updated with 10 gaps, 2 blockers
- [x] AFKO BOM family analysis complete

## Cycle 3 Results (VERIFIED LIVE MES)

### MV_PP_ORDER Schema Correction (NEW FINDING)
- Order column is `AUFNR` (NVARCHAR2(12)), NOT `ORDER_NO`
- All rows in page = ZP01, first AUFNR=000001026602
- SO 1030731/AUFNR → NOT_FOUND; SO 1029950/AUFNR → NOT_FOUND
- Page truncated at 30 rows; scope not exhausted

### SHOP_ORDER_HISTORY Mapping (VERIFIED)
| ORDER_NO | PART_NO | Source |
|----------|---------|--------|
| 1030731 | 01899018 | VERIFIED |
| 1029950 | 20007574 | VERIFIED |

### SO 1030731 (PART_NO 01899018) — Substantial Production Evidence
- **Packing:** 1944 units, 8 boxes, 2 pallets (2026-10-29 → 2026-11-03)
- **HV test:** 2012 records, 1949 units, FPY=98.61% (1984 pass / 2012 total)
- **WIP routing:** ICT(0) → WELDING(-1949) → HV(0) → ATE(3) → BOX_BUILD(2)
- **Routing:** 6 stations: SEQ1(IDX=1,DISPLAY_STATUS=1) → SEQ6(IDX=11,DISPLAY_STATUS=1)
- SAP_OPERATION_LIST: empty (no operation rows for this order)

### SO 1029950 (PART_NO 20007574) — EMPTY Evidence
- All MES sources empty: HV/ICT/AOI/HV/FINAL_TEST/BURN/ATS/MI = zero records
- Genealogy: empty (MES_INTERNAL_UID count=0)
- No packing evidence
- **Interpretation:** No production evidence in any queried source; not proof of non-execution

### Genealogy-Linked SOs (via MES_INTERNAL_UID — 10 edges total)
| SO | PART_NO | Evidence | Status |
|----|---------|----------|--------|
| 1030732 | 01851658 (PCBA) | ICT: 2697 records, 2515 units, FPY=99.29% | Direct edge depth 1 |
| 1031128 | 01897974 (FA) | HV: 1932 records, 1889 units; Packing: 1885 units | Transitive depth 2+3 |
| 1031129 | 01851658 (PCBA) | ICT: 2200 records, 2100 units, FPY=95.82% | Transitive depth 3 |

### DATA_REWORK DatabaseError — DIAGNOSED
- Table exists with 20 verified columns (IDX, BARCODE, PART_NO, ORDER_NO, etc.)
- **Consistent DatabaseError across ALL 5 orders** — system-level issue, not order-specific
- Schema: IDX(1,PKey), BARCODE(VARCHAR2), NG_CODE(NUMBER), AREA(VARCHAR2), BLOCK_STATUS(NUMBER), CORRECTIVE_ACTION(VARCHAR2), FAIL_PARAMETER(VARCHAR2)

### Key Findings
1. MV_PP_ORDER key is AUFNR (not ORDER_NO); SO-to-AUFNR bridge needs SHOP_ORDER_HISTORY + SAP cross-check
2. 1030731 has substantial HV/packing evidence but ICT/AOI/MI/FINAL_TEST/BURN are empty
3. 1029950 has zero production evidence across ALL sources
4. Genealogy path: 1030731 → 1030732(FA→PCBA), 1031128 → 1031129, cross-linked
5. DATA_REWORK consistently fails with DatabaseError — needs DBA investigation

## Blockers
- BLK-001: S4 DB link down — blocks SAP business-row queries
- BLK-002: Workspace write approval pending (e88f1be2e57e)
- BLK-003: DATA_REWORK DatabaseError consistent across all orders — runtime issue

## Next Action
Cycle 4: ES mining BOM items + EKBE/EKET for confirmation status on ZP01 orders. Also expand to one recent SO from MV_PP_ORDER AUFNR pagination to establish SO-AUFNR bridge pattern.
