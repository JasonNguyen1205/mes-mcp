# Material Readiness — Consolidated Learning Note
**Knowledge date:** 2026-10-09 (ICT)
**Purpose:** Explain how to determine which materials a Sales/Production Order is missing, whether procurement exists, and when supply may arrive.
**Scope note:** The live sample below is SO/Production Order `1029957`, plant `6730`. This is a dated evidence snapshot, not current state for future queries.

## Evidence classification
- **[PROJECT SOURCE]** Preserve existing project terminology and source boundaries. RAG documents are context, not live operational truth.
- **[LIVE MES MCP/RDC]** Observations were retrieved through RDC on `FVN-ML-001` → MES MCP → read-only query path. No Oracle client, DB shell, SAP client, `tnsping`, or `sap_query` wrapper was used. No code or production data was changed.
- **[EXTERNAL SAP DOCS]** Official SAP documentation URLs are listed below; checked 2026-10-09.
- **[INFERENCE / OPEN]** Hypotheses are not promoted as confirmed facts.

## 1. Business question and decision boundary
The target is not simply “does this material have a PO?” The operational question is: **for this exact order, which required components are not yet available at the required MES destination by need date, what supply documents exist, what receipt/quality gates remain, and what is the evidence-backed expected date?**

Do not collapse these independent states:
1. Production-order component requirement (SAP standard / MES plan allocation).
2. Procurement request (PR) and PO item.
3. PO schedule lines and supplier confirmations.
4. Inbound delivery.
5. Goods receipt and material-document history.
6. Plant/storage-location/batch stock, split by stock type.
7. Quality inspection lot and usage decision/release.
8. Warehouse picking, transfer, staging, BB receipt and MI.
9. Actual consumption/withdrawal.

A PO, confirmation, inbound delivery, or staging row alone does not prove the material is available at line. “No row in this source” means not found within that source/query scope, not global absence.

## 2. Recommended evidence graph
`Production Order (AUFNR / ORDER_NO)`
→ component requirement (`SAPSR3.RESB`, compare with MES `previous-ERP material allocation object`)
→ procurement bridge where present (`RESB.BANFN/BNFPO` or other verified key)
→ PR (`SAPSR3.EBAN`, `BANFN/BNFPO`)
→ PO item (`SAPSR3.EKPO`, `EBELN/EBELP`, `BANFN/BNFPO`)
→ PO schedule (`SAPSR3.EKET`, scheduled qty/date and `WEMNG`)
+ confirmations (`SAPSR3.EKES`)
→ inbound delivery (`LIKP/LIPS`)
→ PO history/material documents (`EKBE` and referenced material documents)
→ stock by plant/storage location (`MARD`) and batch (`MCHB`), respecting stock type
→ QM inspection lot / usage decision (`QALS/QAVE`, only after exact schema/keys are verified)
→ MES warehouse picking/transfer/staging/BB receipt and MI evidence.

This is a research map, not a guarantee that every system uses every edge for every process. Verify keys, columns and grain through approved MES MCP metadata/live queries before joining. Avoid wide joins; start with the latest eligible order and exact component/document identifiers.

## 3. Rules for quantities, dates and joins
- Preserve component grain and identifiers: order + `AUFNR` + reservation/item where available + material + plant + storage location + batch + UOM. Keep FA/MI/PCBA/SMT order identities distinct; genealogy may be N:N.
- Do not add quantities across G, KG, MM, M and ST. Validate material/UOM conversion before comparison.
- Do not equate SAP RESB withdrawn quantity (`ENMNG`) with MES MES-loaded material data `QTY_ISSUED`, `TRACE.MV_MATERIAL_ISSUE`, warehouse transfer or BB receipt.
- `EKET-EINDT`, `EKET-ELDAT`, `EKET-SLFDT`, `EKES-EINDT`, PR requested date and custom `WANTEDDATE` are distinct fields. Do not label `WANTEDDATE` ETA/ETD without process-specific proof.
- `EKET.WEMNG` is a receipt-related schedule quantity; inspect PO history and actual movement/material documents as well.
- A 107/109 two-step valuated GR-blocked-stock flow requires both steps to be understood. A movement-107 row with zero quantity is not proof of positive receipt.
- Keep unrestricted, quality-inspection, blocked, restricted, transfer, returns and relevant special stocks separate. Zero MARD fields alone do not prove all stock populations are empty.
- Validate material number padding. MES/custom projections may use short identifiers while SAP material keys are padded (for example `01847650` vs `000000000001847650`); normalize deliberately and preserve the original key.
- Do not infer “no PR/PO” from a bounded prefix/date search, stale materialized view, or projection with filters. Record the search scope and freshness.
- Never refresh a materialized view or write production data as part of research unless separately authorized.

## 4. Dated live case: SO 1029957, plant 6730
### Order and MES staging
- Live query on `TRACE.SAP_SHOP_ORDERS` with `ORDER_NO LIKE '102%'`, `LENGTH(ORDER_NO) <> 6`, excluding `02*`, sorted by `ERDAT DESC, ORDER_NO DESC`, returned `1029957` first; `AUFNR=000001029957`, part `20007574`, `ERDAT=2026-06-30`, need date `2026-10-21`, state `Started`.
- `ERDAT` is order creation date, not last-update time. This was first by the exact filter/order, not proven to be the globally latest-updated order.
- `previous-ERP material allocation object` returned six components, all `QTY_ISSUED=0`: `01825591` 15,200 G; `01847650` 76 MM; `01855711` 8.36 MM; `20004576`, `20004579`, `20007573` each 1,520 ST.
- Native MES MCP staging check returned `NOT_READY`, explicitly scoped to MES line staging at `MARKET → BB receipt`: 0/6 destination receipts; three components `IN_PROGRESS`, three with no staging evidence in that query scope. This is not a plant-wide shortage or ATP conclusion.
- SAP `RESB` previously returned nine rows, six distinct materials, `SUM(BDMNG)=19,844.36`, `SUM(ENMNG)=19,844.36`. MES-loaded material data and SAP totals matched in that sample, but MES-loaded material data `QTY_ISSUED=0` conflicted with SAP withdrawal. `TRACE.MV_MATERIAL_ISSUE` showed 15,284.36; difference from RESB withdrawn total is 4,560 (three PCB components × 1,520 ST). The cause remains unresolved. Totals across mixed UOMs are reconciliation aids only.
- `TRACE.MATERIAL_TRANSFER` and `TRACE.DATA_MI` returned no rows for the earlier bounded order sample. This is scoped absence only.

### Procurement chain for component 01847650
- Candidate PO projection: PO `4500092795`, item `00010`, material `01847650`, plant `6730`, quantity 1,320 M, custom `WANTEDDATE=2026-10-13`. This is a material/plant candidate, not verified allocation to SO `1029957`.
- Live PO item has PR reference `4028558838/00010` via `EKPO.BANFN/BNFPO`; PO creation date `2026-09-09`; PO quantity 1,320 M. PR details from EBAN remained unverified in the latest follow-up.
- Inbound delivery `0180055331`, item `000030`, batch `0000165521`; schedule fields included `EINDT=2026-10-06`, `ELDAT=2026-10-14`, `WEMNG=0`. Delivery header status was `A`; `WADAT_IST=00000000`.
- Exact PO item `EKBE` query returned one row: movement `107`, quantity `0`, posting date `2026-10-07`, material document `5000162464`, fiscal year `2026`, item `0003`, batch `0000165521`. It does not establish positive receipt or usable stock. Subsequent 109/reversal/material-document records remain to be verified.
- Current `MARD` query for padded material `000000000001847650`, plant `6730`, returned nine storage locations; `LABST`, `INSME`, `SPEME`, `UMLME` were zero in all returned rows. Batch stock, special stock and IQC/usage-decision evidence remain unverified for the complete decision.
- The correct conclusion for this component at that timestamp is **UNVERIFIED for overall readiness**: staging receipt is zero and queried MARD fields are zero; a PR/PO/inbound chain exists, but positive GR, IQC release, allocation to this order and line receipt are not established.

### Projection/data-quality observations
- `TRACE.MV_PURCHASE_ORDERS` was demand-refreshed and its last known complete refresh was `2026-10-06 08:15:16`, with `STALENESS=UNDEFINED`.
- Its source `ZFWVN_PO_SCHED` / `ZFWVN_PO_CONF` branches use client/plant/status/category filters and positive `MENGE-DABMG`; schedule branch also requires `MENGE-WEMNG>0`, confirmation branch excludes `EBTYP=LA`. For PO `4500092795`, live source rows had `WEMNG=0`, AB quantity/reduced quantity 1320/1320, and LA quantity/reduced quantity 1320/0. This creates a projection logic/freshness risk, but a root cause or fix is not approved.
- Earlier “zero PO” lookups used unpadded material numbers while projection `MATERIALNO` stores padded SAP values. A zero result was not evidence of no PO.
- `TRACE.V_PRODUCTION_PLAN.MATERIAL_STATE='NOT IN SAP'` appeared for orders where live SAP RESB still returned rows. Do not interpret this flag as proof that SAP order/components do not exist.
- Some SAP RESB component variants (e.g. `20004575` vs MES-loaded material data `20004576`, `20007572` vs `20007573`) have distinct SAP material descriptions. Do not merge them; investigate BOM/allocation grain and operation-level mapping.

## 5. Official external SAP references
Checked 2026-10-09. Use as external context, not proof of this installation's customizing:
- Production Order Component / `I_ProductionOrderComponent`: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/fdbbfc2cda1e4c12bff09946e22ed8cb.html
- PO Schedule Line API: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/8308e6d301d54584a33cd04a9861bc52/6e52f71dfb5a481b810ce0697708baf2.html
- Stock categories: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/91b21005dded4984bcccf4a69ae1300c/fc62bd534f22b44ce10000000a174cb4.html
- QM usage decision: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/3a7fb6535fe6b74ce10000000a174cb4.html
- Goods movement types / 107 and 109: https://learning.sap.com/courses/inventory-management-and-physical-inventory-in-sap-s-4hana/posting-a-goods-receipt-with-reference
- PR processing/release/deletion status: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/91af7f8d3acd47da90d33aaacfcd0d59/c1b727dcaeae4c9db9fd567d14ae526c.html

## 6. Gaps and next research
1. Recheck pending RDC/MES MCP metadata session for `QALS` before issuing another SAP metadata request; avoid stacking slow calls.
2. Query `EBAN` for PR `4028558838/00010` through MES MCP, read-only.
3. Verify batch `0000165521` in `MCHB` and inspect actual material-document follow-on movements for document `5000162464`.
4. Verify QM lot/usage decision with confirmed object columns and exact material/batch/delivery keys.
5. Compare SAP RESB component population with MES-loaded material data for `1029957` at reservation/item grain.
6. Trace each component from plant stock → GR/QM → warehouse pick → transfer → BB receipt → MI; keep UOM and event grain intact.
7. Inspect `TRACE.MV_PURCHASE_ORDERS` DDL/source data and SAP custom package dependencies before proposing any logic change. Do not refresh the view without approval.
8. Test majority patterns across a representative fresh sample of eligible `102*` or `101*` orders; exclude six-character order numbers and `02*`. Select data from the live source at query time, deduplicate at order grain, and report sample filters.
9. Treat DWH_PROD as a supplementary research source only, with its own freshness and query limitations; it does not replace live SAP evidence through MES MCP.

## Research log
- **Explored:** order component requirements; SAP RESB vs MES-loaded material data differences; PR→PO reference; PO schedule/confirmation; inbound delivery; EKBE movement 107; MARD stock; MES BB receipt/staging; custom PO projection freshness/filtering.
- **Evidence:** dated live research logs under `/home/jason_nguyen/mes-mcp/outputs/mes-learning/`, notably `20261009T-material-readiness-sap-resb-pr-po-stock-live.md` and `20261009T-material-readiness-projection-iqc-staging-followup.md`; official SAP links above.
- **New learning to index:** readiness is a chain of separately evidenced gates; material-level PO candidates do not establish SO allocation; stock, GR, IQC, staging and MI must remain distinct; custom projection zero rows and stale fields are not global truth.
- **Open gaps:** EBAN detail, 109/reversal follow-on, complete batch/special stock, QALS/QAVE, allocation, projection root cause, broader sample validation.
- **Next:** resume the exact pending metadata session; then query the above keys in narrow, read-only MES MCP calls and update this note only with newly verified evidence.
