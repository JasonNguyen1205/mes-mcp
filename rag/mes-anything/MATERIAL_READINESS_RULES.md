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

- **Standing authorization for live MR reads.** The standing Material Readiness authorization covers bounded read-only discovery within its defined scope, including metadata/schema probes, diagnostics, current stock, receipt/GR lifecycle, QM evidence, procurement, demand, allocation and need-date checks. Execute qualifying reads under this standing authorization and record their scope and evidence. Record the SQL/template, source objects, binds, plant/order/material/date scope, ordering, page bounds, timeout and purpose in the durable checkpoint. Work outside this read scope and any writes, configuration changes, restarts or deployment remain outside the authorization. Keep production access read-only and use the unified MES MCP query path.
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

## Confirmed actual production milestones (2026-10-26)

- For Material Readiness and order lifecycle reporting, the business owner confirms `FIRST_PACKING`, `LAST_PACKING`, and `TECO_DATETIME` as accurate actual-date milestones. Use these fields as the accepted actual production-progress/completion dates when present.
- Interpret `FIRST_PACKING` as the first recorded packing milestone, `LAST_PACKING` as the last recorded packing milestone, and `TECO_DATETIME` as the technical-completion timestamp.
- Keep `BASIC_*` and `SCHEDULED_*` fields separate as planned/scheduled dates; never substitute them for a missing actual milestone. If an actual milestone is `NULL` or its source query fails/is incomplete, leave that milestone unknown rather than inferring a date.
- Prefer the verified `TRACE.V_MASTER_PRODUCTION_SCHEDULE` fields for these milestones when producing the MR timeline, while retaining the underlying source/provenance. Do not infer that `TECO_DATETIME` is the first/last production event; it is the TECO milestone.


## Production order type scope — confirmed 2026-10-26

- `ZP04` means rework and is excluded from mass-production Material Readiness counts, component-demand aggregation, and release-readiness decisions. If operationally useful, report rework separately.
- `ZP08` is also excluded from MR scope.
- Use `ZP01` for the current mass-production MPS scope unless the user changes this rule.
- Never infer complete totals from a capped raw page. Use SQL aggregates for counts and stable keyset pagination for detail; maintain bounded individual fetches and verify exhaustion. A 500-row page cap must not silently truncate the overall research scope.


## P1 workflow correction — 2026-10-26
P1 checkpoint step 5 is the production-stage material issue and fulfillment trace: material issue → preparation/distribution/kanban → line fulfillment and MI/BB receipt milestones as applicable. It is not EKBE PO history. The step-5 trace remains deferred/incomplete; EKBE is a separate SAP supply-side activity. Follow source-policy restrictions and verify the SAP-order-to-MES-order bridge before joining evidence. Card 83835 stays open; overall Material Readiness is `UNVERIFIED`.


## 2026-10-26 — Verified SAP material GUID mapping rule
- For SAP S/4HANA to EWM product identity, prefer SAP-maintained `MARA.SCM_MATID_GUID16` (`RAW16`) and compare/join directly to `/SCWM/AQUA.MATID` (`RAW16`) in the same client; `MARA.SCM_MATID_GUID22` is the compressed `CHAR22` representation. Do not use an ad-hoc Base64 URL encoding as proof of mapping.
- In the exact client-500 cohort, the direct join verified: material `20003565` → `71860F3C1E211EEF8DA11AEF84C9E809`; `20003570` → `71860F3C1E211EEF8DA2FCAD7BF18819`; `1859509` → `F7DF577DCB961EDD9F97F00767C237FE`. These match four exact batch quant scopes in EWM.
- Resolve `LOGSYS` against `T000.LOGSYS` for the current client before choosing among `/SCWM/TMAPSTLOC` mappings. Client 500 reports `FEPCLNT500`, which is the applicable mapping for plant `6730`/SLoc `673D` in this source context.
- Identity mapping does not establish stock eligibility. `CAT=Q3`/`INSPTYP=A` and raw quant quantities are not substitutes for receipt-specific QM usage decision, follow-up action, stock posting, freshness and allocation evidence. Keep MR `UNVERIFIED` until all required gates pass.


## 2026-10-26 — SAP internal material-key formatting and QM checkpoint
- SAP's `MARA-MATNR` DDIC length is CHAR40, but this system's exact material keys are stored in 18-character zero-padded form, confirmed from the exact receipt MATDOC row. Probe exact `MARA` using the observed internal key; do not infer material absence from raw/40-character-only filters.
- Join `MARA.SCM_MATID_GUID16` to `/SCWM/AQUA.MATID` directly as RAW16 within client 500. This resolved three material IDs against the four exact receipt batches. The source client's logical system is `T000.LOGSYS=FEPCLNT500`; select that row from the multi-LOGSYS TMAPSTLOC mappings.
- For the four exact QM lots, QALS status fields remain NULL, QAVE has no rows in the exact scope, and QAMB links are TYP=1 only. QM usage decision/follow-up posting is not proven. Movement-109 records are represented by complementary S/H rows in MATDOC; never sum both as independent quantity.
- Product mapping resolution is not release eligibility. Preserve MR `UNVERIFIED` until QM UD/stock posting, complete stock freshness/allocation, demand/supply gates and production-stage step 5 are complete.


## 2026-10-26 — PO/receipt follow-up checkpoint

For three exact materials at client 500 / plant 6730, the complete EKPO page contained 85 rows; client-side status review identified 15 items with both LOEKZ and ELIKZ NULL (candidates only). EKET returned 13 schedule lines, EKES 12 confirmation rows, and EKBE 4 history rows for the exact candidate PO document scope. Two PO lines for material 1859509 (POs 4500088350/00010 = 6,000 ST and 4500089286/00010 = 3,000 ST) have movement-107 receipt document 5000163561/2026, items 0015 and 0019, with batches 0000166751 and 0000166755. MATDOC confirms 6,000 ST and 3,000 ST respectively, both movement 107 only for the exact batch scope; EKBE movement-107 quantities are 0 while associated invoice rows show 6,000/3,000 ST, so keep the source-field discrepancy explicit and do not infer availability from invoices.

For those two batches, exact QALS checks by batch/material/plant and by receipt document keys returned no rows for those exact predicates; no lot IDs were available to query QAVE/QAMB. Exact MCHB has both batches with all queried buckets zero; MARD for material 1859509 / plant 6730 / SLoc 673D has all queried buckets zero. The direct MARA.SCM_MATID_GUID16-to-/SCWM/AQUA.MATID join returned no quant rows for these two exact batches in LGNUM 6730. These scoped results do not prove global stock absence, but the 9,000 ST must not be counted as eligible supply. Receipt-specific QM release and current eligible stock remain UNVERIFIED. One SQL-filter anomaly was observed: WHERE LOEKZ IS NULL AND ELIKZ IS NULL returned NOT_FOUND despite the complete EKPO page and grouped status counts showing matching NULL combinations; candidate extraction was therefore done client-side from the complete page.

Overall MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE or formal SHORTAGE verdict. Step 5 remains deferred production-stage issue/fulfillment and is separate from EKBE. No production writes, config/service changes, commit/push, or canonical AnythingLLM sync.


## 2026-10-26 — PR/PO linkage status

The exact 12-row EBAN scope for PRs referenced by the candidate PO items is complete. All 12 rows have STATU='B'; FRGKZ/FRGZU/FRGST are NULL. Eleven PRs have LOEKZ NULL; PR 4028669980/00010 is marked deleted but links to PO 4500094705/00010, whose EKKO/EKPO deletion flags are NULL and whose schedule/confirmation rows exist. EBAN MENGE and BSMNG differ on multiple linked PRs (e.g., PR 4028330138/00010 requests 401 ST while its linked PO items total 9,000 ST); preserve this as a reconciliation issue until field semantics/change history are verified. Exact EKKO scope returned 14 headers: 12 standard PNB purchase orders (BSTYP F) with LOEKZ NULL, plus two MK contracts (BSTYP K) with zero-quantity candidate items and no PR link; do not count the two contracts as incoming PO supply. Raw EKKO STATU values B/9 are not interpreted without domain evidence. Continue with official SAP/DDIC status semantics, PR-to-PO quantity reconciliation, need-date coverage and allocation. MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## 2026-10-26 — SAP PO/PR status semantics (supersedes earlier uncertainty)

SAP Help defines EBAN-STATU='B' as “PO created” (https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167298.html). SAP Help defines EKKO-PROCSTAT='02' as Active, '03' as In Release, and '05' as Release Completed (https://help.sap.com/docs/SAP_S4HANA_CLOUD/bb9f1469daf04bd894ab2167f8132a1a/72a1ba4d138d42278336147f798ac7fe.html). Live query shows PROCSTAT='02' on all 12 PNB headers; FRGSX/FRGKE/FRGZU/FRGRL are NULL for all 12, so release completion is not demonstrated. EKKO-STATU B/9 describes PO origin/status category, not release state; the standard ESTAK fixed values were referenced from https://www.sapdatasheet.org/abap/doma/estak.html.

SAP Help identifies EBAN-BSMNG as ordered quantity against a PR; SAP KBAs 2449322 and 2946584 describe known incorrect/stale PR status or ordered-quantity cases (https://userapps.support.sap.com/sap/support/knowledge/en/2449322, https://userapps.support.sap.com/sap/support/knowledge/en/2946584). This supports reconciling the observed PR MENGE/BSMNG and linked EKPO quantities rather than treating them as a final over-order/shortage verdict. Overall MR remains UNVERIFIED; card 83835 stays open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## Cross-tool verified update — 2026-10-28

For the latest plant-specific phantom-BOM, external-procurement, EWM/MATDOC reconciliation and mining/discovery boundaries, see [MR_CROSS_TOOL_LEARNINGS_2026-10-28.md](MR_CROSS_TOOL_LEARNINGS_2026-10-28.md). This dated update is not a release decision; current Material Readiness remains UNVERIFIED.


## Material Readiness project knowledge — 2026-10-29

Use `rag/mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-29.md` as the latest dated evidence checkpoint. It is not a release decision.

- Plant/client scoped classification for order 1029568: materials 20007335 and 1851960 have `BESKZ=E`, `SOBSL=50` (“Phantom assembly”); `DISMM=X0` means “W/O MRP, with BOM Explosion” and `DISMM=ND` means “No planning”. Do not route these components to PR/PO simply because AFPO/PLAF candidates are empty. Confirm intended planning configuration with the planning owner; never change SAP customizing during discovery.
- Empty AFKO/PLAF/PR/PO/MATDOC/MARD/MCHB/QM scopes are only empty within the exact documented key/date bounds. The residual 2,500 ST RESB demand for material 1851960 conflicts with a BOM whose only item is text and whose parent item is non-stock (`POSTP=N`); preserve the discrepancy for investigation.
- Mining ingests approved bounded MES MCP reads into ES; discovery reads ES only. MATDOC windows are contiguous 90-day ranges with durable composite keyset checkpoints. Page cap or any query/index/status failure means incomplete.
- The post-deployment ES scope-status check remains unverified because the exact snapshot filter yielded zero hits despite the runner reporting indexing success. Diagnose field/index persistence with authorized ES-only mining tools; no direct ES client/HTTP and no fallback SAP query.
- Never turn partial evidence into READY_FOR_RELEASE or formal SHORTAGE; keep the verdict UNVERIFIED until demand, sourcing, receipt/reversal, eligible stock, QM, allocation and line fulfillment gates reconcile.
