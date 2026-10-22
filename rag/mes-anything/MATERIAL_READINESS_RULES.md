# Material Readiness Rules & Learnings

**Date:** 2026-10-09
**Case:** FG 1962199 vs 20001039 — Component 1831787 (SMD trimming resistor, ±30%) vs Alt 20007396 (±10%)

---

## Identity & Normalization

- Raw component ID `1831787` must be padded to SAP format `000000000001831787` for SAPSR3 queries.
- MES uses 6-digit-padded form `01831787` (COMP_PART_NO).
- SAP uses 18-char zero-padded material number `000000000001831787`.
- Never assume interchangeability between materials with different tolerance specs.

## Component Demand Sources (Never Confuse)

1. **Case-brief demand** — reported requirement (e.g., "20,000 pcs ASAP", "40,000 by W42"), NOT verified live order demand.
2. **BOM/RESB demand** — SAP component requirements for specific production orders.
3. **MES COMP_PART_NO allocation** — TRACE rows linked to parent PART_NO; proves material is specified in BOM for that parent, not current demand.
4. **Production-order discovery** — do not infer order eligibility from ORDER_NO length or prefix. Establish the source grain and customer/product/order relationship first, then use verified status and production-date fields to select the target. Historical/closed orders should be classified by verified status and provenance, not blanket identifier exclusions.

## Supply Evidence Tiers

Each must be verified separately; none is interchangeable proof:

| Tier | Source | What it proves | Limitations |
|------|--------|---------------|-------------|
| 1 | MES SAP_SHOP_ORDERS (current orders) | Active production orders for FG | Empty = no current orders, not demand |
| 2 | SAP MARD at plant | Plant-wide stock per storage location | Zero ≠ shortage; may be in transit/IQC |
| 3 | TRACE.WAREHOUSE_TRANSFER | Transfer records between locations | STATUS=PICKING with null DATE_OF_RECEIVE ≠ physical receipt |
| 4 | EKPO/EKET open schedule | PO line items with delivery dates (EINDT) | Does not prove GR received; EINDT ≠ confirmed ETA |
| 5 | EKBE posted GR | Goods receipt postings (BWART=109) | Per-row quantities; null BWART entries need investigation |
| 6 | IQC release | Quality inspection completion | Separate from physical stock and GR |
| 7 | Line receipt/consumption | Actual material at production line | Requires LINECONTROL or station-level data |

## Query & Analysis Rules

- **Explicit approval is required for every live SQL execution.** Before execution, show the exact SQL/template, source objects, bind values, plant/order/material/date scope, deterministic ordering, row/page bounds, timeout, and purpose. This includes metadata/schema probes, connectivity checks, diagnostics, and SQL embedded in fixed-purpose MCP tools. Approval is query- and parameter-specific; changed SQL or binds require renewed approval. If approval is absent, do not execute; continue only with non-live code review, tests, and query preparation. Record approval and results in the durable checkpoint.
- **Zero QTY_ISSUED in MES allocation** ≠ zero demand; means nothing issued yet.
- **Zero MARD stock per storage location** ≠ zero availability (could be in transit, QC, or allocated).
- **PO presence alone** ≠ available supply; must reconcile against EINDT, received quantity, and GR status.
- **Transfer rows with STATUS=PICKING** ≠ proof of physical receipt at destination.
- **Approve substitution only with documented tolerance approval**; different tolerance = not interchangeable absent record.
- **Row limits preserve newest records via deterministic recency + stable keys**; use full scoped population when manageable, stream/chunk large outputs.
- **Never conclude shortage until demand, UOM, and eligible supply reconcile.**

## Known Column Errors (Schema Differences — Do Not Retry)

| Table | Invalid Column | Correct Alternative |
|-------|---------------|-------------------|
| TRACE.SAP_SHOP_ORDERS | MATERIAL_STATE | — not available |
| TRACE.SAP_SHOP_ORDERS | REVISED_QTY_DUE | — use MES custom tools or other columns |
| SAPSR3.EKET@S4 | LOEKZ | — use EKPO.LOEKZ for item deletion |
| SAPSR3.EKET@S4 | EDISF | — not available in this mirror |
| SAPSR3.EKPO@S4 | BMENG | — not available; query MENGE from EKET |
| SAPSR3.EKBE@S4 | MARTL | Filter via EKPO join or use EBELN/EBELP keys |
| SAPSR3.EKBU@S4 | (table) | — table/view does not exist in this DB link mirror |

## Error Handling Protocol

- If a source **fails/timeouts** → report UNKNOWN with exact error, do not claim absent.
- If row count hits LIMIT → note truncation and potential for unreturned data.
- Null/non-standard BWART in EKBE → flag for manual classification.
- Never equate tool completion with supply availability verified.

## Admin Rule — OEE Order-Key Exclusion (2026-10-17)

Never use `RELEASE_NO` or `SEQUENCE_NO` from the OEE database. Do not use these OEE-sourced values for SELECT/projection, filters, joins, grouping, ranking, order identity, cross-source correlation, or Material Readiness decisions; do not fall back to them when approved source keys are missing. Resolve identity only from verified approved MES/SAP sources. If unique linkage cannot be established without OEE keys, label it `UNVERIFIED` and document the gap. This source-specific exclusion overrides generic composite-identity preservation rules for OEE data. Same-named keys from a separately verified, approved non-OEE source are not automatically prohibited; provenance must be explicit.
