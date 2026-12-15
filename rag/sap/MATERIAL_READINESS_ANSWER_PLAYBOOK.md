---
is_current: true
category: operational_answer_policy
reviewed_at: "2026-12-14"
---

# Material Readiness — AnythingLLM Answer Playbook

**Purpose:** Enable AnythingLLM to answer questions about production-order material readiness using the MES Intelligence MCP live evidence tools plus this document for semantics. This document is guidance, not live stock or production evidence.

## 1. User intents to recognize

Treat questions about any of the following as Material Readiness questions:
- production-order component allocation, reservation, procurement assignment, and order-to-PO linkage;
- eligible stock by material, plant, storage location, batch, and stock category;
- goods receipts, reversals, GR-blocked stock, transfers, and material-document history;
- inspection lots, usage decisions, blocked/quality stock, and release eligibility;
- unit-of-measure conversion and reconciliation;
- quantity and date coverage of component demand by eligible stock and dated supply.

Recognize equivalent questions such as “Is SO/order X ready?”, “What materials are missing?”, “Which batches can be used?”, “Will supply arrive before the need date?”, and “Why is this component not ready?”

## 2. Tool-first execution policy

For a request about a specific order or current state, do not answer from RAG alone. Use the AnythingLLM-enabled read-only MES Intelligence MCP tools when available. Use RAG for interpretation and source limitations, not as proof of current state.

Tool roles in the current allowlist:
- `sap_order_component_requirements`: production-order component demand, requirement quantities, dates, and order/material context.
- `sap_material_readiness_evidence`: material/plant readiness evidence and its source coverage.
- `sap_material_procurement_evidence`: procurement candidates and procurement evidence; a candidate PR/PO or supplier confirmation is not proof of allocation or receipt.
- `sap_material_readiness_order_discovery`: order discovery when the exact order/material bridge is not yet established.
- `sap_order_material_staging_readiness` and `oracle_mes_so_material_transfer`: MES-side staging/transfer evidence. Transfers are historical events unless current destination receipt/status is proved.
- `sap_quality_release_evidence`: quality/inspection evidence where enabled in the active tool catalog.
- `sap_object_columns`, `sap_allowed_objects`, and `sap_object_inventory`: only for authorized schema/metadata verification; do not substitute generic SQL.

Before invoking a tool, inspect its actual input schema and use only supported arguments. If a required tool is absent, times out, errors, truncates results, or returns an ambiguous scope, report that gate as UNKNOWN/UNVERIFIED. Do not bypass the unified MES MCP read-only path.

## 3. Required evidence gates

Evaluate and report each gate separately. Do not collapse them into a single “available” flag.

1. **Demand and order identity**
   - Confirm the production order and plant, all relevant component requirements, required quantity, base/requirement UOM, need date, reservation/deletion/final-issue semantics, and completeness of the component scope.
   - Preserve the verified MES↔SAP order mapping. Do not assume similarly formatted SO/production-order identifiers are interchangeable.

2. **Allocation and procurement assignment**
   - Distinguish a reservation/component allocation, PO account assignment, and an unassigned procurement candidate.
   - A PR, PO, supplier acknowledgement, planned order, or candidate production order alone does not prove supply is allocated to the target order.
   - Preserve exact keys (for example, order, material, plant, PR/PO number and item) and explain the relationship type.

3. **Eligible stock**
   - Reconcile stock by material, plant, storage location, batch, and stock category.
   - Separate unrestricted-use stock from quality-inspection, blocked, GR-blocked, transfer, customer/project/vendor special stock, and other non-eligible categories.
   - Zero rows prove only that no rows were returned in the exact source/filter scope; they do not prove global absence.
   - Historical batch or goods-movement evidence does not prove current usable stock.

4. **Goods receipts, reversals, and transfers**
   - Trace the PO item through schedule lines, material documents and reversals, quantity/UOM, posting date, storage location, and subsequent movements.
   - Never net ambiguous material-document or EWM/local projection rows without validated movement semantics.
   - An expected receipt, supplier confirmation, movement 107, or historical 109 is not by itself proof that quantity remains available now.

5. **Inspection and quality release**
   - Link material/PO/batch to the inspection lot and usage decision where available.
   - Report inspection status, decision, valuation, stock posting/follow-up, and whether the resulting quantity is actually eligible.
   - A favorable usage decision alone does not prove current unrestricted stock after subsequent consumption or transfers.

6. **UOM and quantity reconciliation**
   - Compare demand and supply only after converting to a common, verified unit.
   - Keep source quantity and UOM visible; never compare ST, M, G, KG, or other units as if interchangeable.
   - State the conversion source and factor. If conversion is missing or ambiguous, leave quantity coverage UNVERIFIED.

7. **Date and coverage**
   - For every component, compare required quantity and need date against current eligible stock plus only validated, order-eligible supply with a credible date.
   - Do not count a planned/confirmed receipt as available before its supported receipt date.
   - Report per-component coverage, gap quantity, expected date, and evidence freshness. The order-level verdict is limited by its weakest required component.

## 4. Verdict semantics

- **READY:** Every required component has sufficient, eligible, correctly allocated/usable quantity in a verified common UOM by the need date; stock, quality, order mapping, scope completeness, and dates are supported by live evidence.
- **SHORTAGE:** A complete and sufficiently fresh scope proves a quantitative/date shortfall for at least one required component. State the component, verified demand, eligible supply, UOM, gap, and need date.
- **UNVERIFIED:** Any critical gate is missing, stale, partial, contradictory, truncated, timed out, or cannot be reconciled. Use this instead of guessing.
- **PARTIAL:** Use only to describe partial evidence coverage, not as a substitute for the final readiness verdict.

Never infer READY from zero open quantity, a PR/PO candidate, a supplier acknowledgement, a historical GR, an inspection decision alone, an MES transfer event, or a zero-row query. Never infer SHORTAGE from an empty/failed/partial query.

## 5. Response format for AnythingLLM

For order-specific questions, return:

1. **Verdict:** READY / SHORTAGE / UNVERIFIED, with as-of timestamp and plant.
2. **Order identity:** requested order, verified SAP production order, and mapping evidence or explicit unresolved mapping.
3. **Summary table:** material, demand quantity/UOM, need date, eligible stock, allocated/dated supply, coverage/gap, quality status, and per-component verdict.
4. **Procurement/GR trail:** PR/PO and item, schedule/confirmation, material-document history, reversal/transfer status, and allocation evidence.
5. **Batch/storage-location detail:** batch, storage location, stock category, quantity/UOM, inspection lot and usage decision where applicable.
6. **Evidence and confidence:** exact tool/source, retrieval time, scope/filter/pagination, row completeness, direct vs inferred relationship, and limitations.
7. **Unresolved gates / next evidence:** list what prevents a defensible verdict. Do not invent values for missing evidence.

Keep facts, inferences, and unknowns visibly separate. A current answer should cite the tool/source names and scope in plain language so the user can audit it.

<!-- rag-status: historical -->

## 6. Known case checkpoint — SO 1029950 / product 20007574 / plant 6730

As of 2026-10-20, the overall Material Readiness verdict remains **UNVERIFIED**. Do not promote it to READY or SHORTAGE based on the evidence below.

Verified exact-key EBAN diagnostic through the unified MES MCP:
- PR 4028558838 item 00010, material 1847650, plant 6730, delivery date 2026-10-31.
- PR 4028645107 item 00010, material 1825591, plant 6730, delivery date 2026-11-07.
- Both exact rows passed normalized SAP MATNR, plant, date-floor and active-item predicates; two matched, zero filtered, zero missing. LOEKZ was NULL and correctly treated as active.
- Evidence file on FVN-ML-001: `/home/jason_nguyen/mes-mcp-validation/query-b-eban-exact-key-fixed-20261020.json`.

This confirms the PR rows are in the requested EBAN scope only. It does **not** prove production-order allocation, open PO quantity, receipt by need date, current eligible stock, quality release, or UOM coverage. The known component need date is 2026-10-24; these two PR delivery dates are later than that date, but a shortage verdict still requires complete component demand and all other eligible supply sources to be reconciled. Existing evidence also includes zero rows in specific stock scopes and historical GR/QM activity; those scopes are not proof of global absence or current availability.

<!-- rag-status: current -->

## 7. Governance and query completeness

- Production queries are read-only and must use the unified MES MCP tools. Do not use direct Oracle clients, SQL*Plus, SAP clients, generic SQL wrappers, or database shells.
- Execute bounded live reads under the standing Material Readiness authorization when they fall within its defined scope. Record query/template, source objects, binds, scope, ordering, page/row limits, timeout, purpose, and evidence in the checkpoint.
- Use verified schema and deterministic pagination. A row limit must not be placed before joins in a way that removes matches. Exhaust the defined scope using stable pagination/checkpoints; if the process fails, the result is UNKNOWN, not empty.
- Preserve existing work and secrets. No production writes, view refreshes, configuration changes, service restarts, deployments, commits, or pushes are authorized by this knowledge document.
- RAG documents are explanatory knowledge. Current order, procurement, inventory, material-document and quality facts must be fetched live through the approved MCP tools and attributed to their exact source scope.


<!-- rag-status: historical -->

## Workflow correction — P1 step 5 (2026-10-26)
P1 checkpoint step 5 is production-stage material issue and fulfillment (material issue → preparation/distribution/kanban → line fulfillment/MI or BB receipt as applicable), not EKBE PO history. This issue/fulfillment trace is deferred/incomplete. EKBE PO history is a separate SAP supply-side activity and must be tracked independently. Card 83835 remains open and Material Readiness remains `UNVERIFIED` until the remaining material identity, eligibility, quality-release, allocation and fulfillment gates are supported by approved evidence.


## 2026-10-26 — SAP-source research: product identity, EWM extension and stock eligibility

### SAP documentation evidence
- SAP Help Portal, *Products and Materials* (support content): identifies `/SAPAPO/MATKEY` as the global product master table with `MANDT`, `MATID` (primary/unique product identifier) and `MATNR`; identifies `/SAPAPO/MATMAP` as the mapping between ERP material number (`EXT_MATNR`) and SCM/APO product (`MATID`), including `LOGSYS`. It also identifies `/SAPAPO/MATLWH` as warehouse-level product data keyed by `MANDT + MATID + SCUGUID + ENTITLED_ID`. Source: https://help.sap.com/docs/SUPPORT_CONTENT/sapo/3354623184.html
- SAP Help Portal, *Creating Products* (S/4HANA 2025 FPS01): product master creation and extension are separate steps; data is extended to EWM using `/SCWM/MAT1` (or to APO using `/SAPAPO/MAT1`). This supports treating product-master existence, warehouse-product extension and stock presence as separate gates. Source: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/bc6b9325fedd4344a84412b2195064fa/dd9c2ca2f8c74ad187047e4a3468068b.html
- SAP Help Portal, *Quant* (S/4HANA EWM 2025 FPS01): an EWM quant is stock for a product with defined stock characteristics at a storage location/bin/HU; the stock key includes product number, batch, entitled party/owner, stock type and other references. It tracks physical and available quantities separately and can include inspection references. Therefore a batch quantity alone, or `CAT`/`INSPTYP` without its mapped product and stock semantics, cannot establish eligible material supply. Source: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/4bc49585921f4c88e10000000a42189e.html
- SAP Help Portal, *Usage Decisions* and *Quality Management for Embedded EWM*: a usage decision records acceptance/rejection and follow-up action; logistics follow-up can post inspected stock to a different stock category, and external QM integration may drive EWM stock updates. The MR gate must therefore tie the receipt/inspection lot to the actual UD and subsequent stock posting, not infer release from an inspection lot or raw quant alone. Sources: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/c7b7f650fe946766e10000000a445394.html and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/9fde6766a626412e9bdad4c2b0bec70d.html

### Applying SAP guidance to this live case
- DDIC metadata through unified MES MCP confirms `/SAPAPO/MATKEY` has `MANDT` key, `MATID CHAR22` key, and `MATNR CHAR40`; `/SAPAPO/MATMAP` includes `EXT_MATNR`, `MATID`, `MATNR`, `LOGSYS`, and `MATNRLONG`. Metadata also confirms `/SCWM/AQUA.MATID` is `RAW16` and `/SAPAPO/MATLWH` is keyed by `MANDT`, `MATID`, `SCUGUID`, `ENTITLED_ID`.
- Exact client-500 lookups for materials `20003565`, `20003570`, `1859509` in `MARA` (raw and zero-padded MATNR), `/SAPAPO/MATKEY` (raw and 40-character zero-padded MATNR), and `/SAPAPO/MATMAP` (raw and 40-character zero-padded material in `EXT_MATNR`, `MATNR`, `MATNRLONG`) all returned `NOT_FOUND`, 0 rows, exhausted for the exact predicates. Earlier `/SAPAPO/MATKEY` checks of 18-character padding and exact candidate MATID C22 encodings also returned 0 rows. These are only exact-key/client-500 scope results; they do not establish global absence. The no-row `MARA` result is inconsistent with the existing material-document/receipt evidence and must be investigated as a key-format, data-source, or client/scope discrepancy; do not conclude the materials do not exist.
- `/SAPAPO/MATLOC` and `/SAPAPO/MATLWH` metadata are visible in DDIC, but business-row reads are rejected by the current explicit namespace allowlist. No new allowlist entry was added for those tables. They may be candidate follow-up objects only after source-policy review and a minimal, justified approval; do not broaden access simply to force a mapping result.
- The candidate base64url encodings of EWM `RAW16` identifiers were not independently matched to any `MATKEY` row. Treat them as hypotheses only. `/SCWM/TMAPSTLOC` still has multiple `LOGSYS` values for the target plant/SLoc. Mapping and eligible stock remain `UNVERIFIED`.
- Next safe action: investigate the contradiction between the existing exact material-document receipt evidence and zero-row `MARA`/APO lookups by confirming the actual material-key representation and exact SAP source/client contract through approved metadata or known-good exact material-document rows. Do not use an unbounded suffix/LIKE scan, do not query other clients, and do not infer identity by quantity coincidence. Only then consider `/SAPAPO/MATLWH` after policy review. Keep step 5 production issue/fulfillment deferred and separate from EKBE.


## 2026-10-26 — Superseding mapping resolution from SAP material GUID fields

This section supersedes the preceding same-day notes that left material identity unresolved. Those notes accurately described the earlier MATKEY/MATMAP lookup failures, but an additional SAP-standard mapping path has now been verified.

### Verified material identity edge
- SAP DDIC confirms `MARA-SCM_MATID_GUID16` is `RAW16` and `MARA-SCM_MATID_GUID22` is `CHAR22`. SAP KBA 3579985 explicitly describes these fields as the S/4 material GUID representations; SAP support content also documents conversion between GUID16 and GUID22. Sources: https://userapps.support.sap.com/sap/support/knowledge/en/3579985 and https://userapps.support.sap.com/sap/support/knowledge/en/1691536
- Exact client-500 `MARA` query for the 18-character SAP internal material keys returned `VERIFIED`, 3 rows, page exhausted: `000000000020003565` (base UoM ST, `LVORM` NULL), `000000000020003570` (ST, `LVORM` NULL), and `000000000001859509` (ST, `LVORM` NULL). The same query retrieved `RAWTOHEX(SCM_MATID_GUID16)` and `SCM_MATID_GUID22`.
- A direct read-only join `MARA.SCM_MATID_GUID16 = /SCWM/AQUA.MATID`, with both `MANDT=500`, `LGNUM=6730`, exact three SAP material keys and exact four batch IDs, returned `VERIFIED`, 11 rows, `page_may_be_incomplete=false`, `page_exhausted=true` for that exact scope. Exact identity mappings are:
  - Material `20003565` → MATID hex `71860F3C1E211EEF8DA11AEF84C9E809`; batches `0000166037` = 2,000 ST and `0000166042` = 5,000 ST.
  - Material `20003570` → MATID hex `71860F3C1E211EEF8DA2FCAD7BF18819`; batch `0000166040` = 12,060 ST across three quant rows (4,500 + 4,500 + 3,060 ST).
  - Material `1859509` → MATID hex `F7DF577DCB961EDD9F97F00767C237FE`; batch `0000166539` = 15,000 ST across five quant rows of 3,000 ST each.
- These results resolve the SAP material ↔ EWM RAW16 MATID identity for the exact materials/batches queried. The earlier base64url candidate encodings were not the right proof path; use the SAP-maintained `MARA.SCM_MATID_GUID16` field and compare/join on the RAW16 columns. `MATKEY`/`MATMAP` zero-row results remain scoped observations and are not evidence of material absence.

### Logical-system resolution for this source client
- `T000` exact read for `MANDT=500` returned `LOGSYS=FEPCLNT500`, `CCCATEGORY=P` (`VERIFIED`, one row).
- `/SCWM/TMAPSTLOC` exact scope plant `6730` / SLoc `673D` returned seven mappings, all `LGNUM=6730`, `AVLGRP=001`, with `LOGSYS` values `FEDCLNT100`, `FEDCLNT200`, `FEPCLNT500`, `FEQCLNT501`, `FEQCLNT502`, `FEQCLNT503`, `FEQCLNT504`. `TBDLS` confirms all seven are registered. The current source client is explicitly `FEPCLNT500` in `T000`; therefore use the `FEPCLNT500` mapping row for this client, rather than treating all seven logical systems as equally applicable.
- **Mapping status for the exact scope: RESOLVED.** This does not resolve stock eligibility. The 11 joined quant rows are all in `LGNUM=6730`, bin `GR.PUR`, `CAT=Q3`, `INSPTYP=A`; those attributes alone are not usage-decision or release evidence. Quant rows were scoped to four known batches, not a complete material-wide stock census.

### Updated next gates
1. Continue the receipt-specific QM usage-decision/follow-up-action and stock-posting chain; preserve `QAVE` zero-row results as scoped only. Do not count the observed 34,060 ST as eligible supply until release/stock type is independently proven.
2. Complete MATDOC lifecycle/reversal reconciliation and current stock/freshness checks, including competition/allocation.
3. Complete RESB demand/UOM and independent PR/PO/EKBE supply-side gates.
4. Keep production-stage issue/fulfillment checkpoint step 5 deferred under the existing source policy; it is not the EKBE step.
5. Overall Material Readiness remains `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict.


## 2026-10-26 — Post-mapping QM and material-document recheck

- **SAP material key format correction:** `MARA-MATNR` is DDIC `CHAR40`, but this system's actual stored internal values for the three known materials are 18-character zero-padded values, confirmed directly from a known receipt material document. A prior probe using raw and 40-character padded values returned zero rows; it was a key-format mismatch, not evidence of missing materials. Exact 18-character lookup returns all three MARA rows. Keep this distinction explicit in future research.
- **Receipt-to-product identity now directly verified:** join `MARA.SCM_MATID_GUID16` (`RAW16`) to `/SCWM/AQUA.MATID` (`RAW16`) for `MANDT=500`, `LGNUM=6730`, exact materials and four exact batches returned `VERIFIED`, 11 rows, complete for that query scope. Material/batch quant amounts: `20003565`/`0000166037` 2,000 ST; `20003565`/`0000166042` 5,000 ST; `20003570`/`0000166040` 12,060 ST; `1859509`/`0000166539` 15,000 ST. The 11 rows are five quant records for batch 6539, one for 6037, two for 6042, and three for 6040. This is a four-batch scope, not a full stock census.
- **Logical system:** exact `T000` query for client 500 returned `FEPCLNT500`; the exact `/SCWM/TMAPSTLOC` query returns seven registered `LOGSYS` mappings for plant `6730`/SLoc `673D`, including `FEPCLNT500`. `TBDLS` confirms all seven candidates are registered. Use `FEPCLNT500` for this source client. Material identity and current-client logical-system mapping are resolved for this scope.
- **Current QM recheck:** exact QALS query for lots `170000118810`, `170000118944`, `170000118947`, `170000118949` returned 4 rows with material/batch/plant and receipt document keys; `STAT11` and `STAT35` remain NULL in all four. Exact QAVE query for those four `PRUEFLOS` returned `NOT_FOUND`, 0 rows, exhausted for the exact scope. Exact QAMB query returned 4 rows, each `TYP='1'` and matching the original receipt document/year; this does not evidence usage-decision posting. SAP Help states usage decision and logistical follow-up/stock posting are separate evidence steps. Receipt-specific release remains **UNVERIFIED**.
- **Current material-document recheck:** exact MATDOC query for client 500, plant 6730, year 2026, the three material IDs and four batches returned 12 rows, complete for the exact scope: four movement-107 seed postings plus four movement-109 postings each represented by complementary `SHKZG=S` and `SHKZG=H` rows. The 109 docs are `5000163803/2026` (batch `0000166539`, 15,000 ST) and `5000163902/2026` (batches `0000166037` 2,000 ST, `0000166040` 12,060 ST, `0000166042` 5,000 ST). No other movement types appeared in this exact client/plant/year/material/batch scope. Do not sum the complementary S/H records together; this query does not replace broader ledger/reversal reconciliation.
- EWM quant rows remain `CAT=Q3`, `INSPTYP=A`, storage bin `GR.PUR`. Do not treat those codes as proof of released stock. The four quant batch totals are matched to the right materials, but eligible stock remains unverified until the receipt-specific UD/follow-up stock posting and stock-category semantics are established.
- **Current gate result:** product identity mapping RESOLVED for these three materials/four batches; current logical system resolved to `FEPCLNT500`; QM release and eligible stock still UNVERIFIED. Keep other MR gates (full RESB demand/UOM, PO/EKBE, complete stock/freshness, competition/allocation, and production-stage step 5) open as previously recorded. Overall MR remains `UNVERIFIED`.


## 2026-10-26 — PO/receipt follow-up checkpoint

For three exact materials at client 500 / plant 6730, the complete EKPO page contained 85 rows; client-side status review identified 15 items with both LOEKZ and ELIKZ NULL (candidates only). EKET returned 13 schedule lines, EKES 12 confirmation rows, and EKBE 4 history rows for the exact candidate PO document scope. Two PO lines for material 1859509 (POs 4500088350/00010 = 6,000 ST and 4500089286/00010 = 3,000 ST) have movement-107 receipt document 5000163561/2026, items 0015 and 0019, with batches 0000166751 and 0000166755. MATDOC confirms 6,000 ST and 3,000 ST respectively, both movement 107 only for the exact batch scope; EKBE movement-107 quantities are 0 while associated invoice rows show 6,000/3,000 ST, so keep the source-field discrepancy explicit and do not infer availability from invoices.

For those two batches, exact QALS checks by batch/material/plant and by receipt document keys returned no rows for those exact predicates; no lot IDs were available to query QAVE/QAMB. Exact MCHB has both batches with all queried buckets zero; MARD for material 1859509 / plant 6730 / SLoc 673D has all queried buckets zero. The direct MARA.SCM_MATID_GUID16-to-/SCWM/AQUA.MATID join returned no quant rows for these two exact batches in LGNUM 6730. These scoped results do not prove global stock absence, but the 9,000 ST must not be counted as eligible supply. Receipt-specific QM release and current eligible stock remain UNVERIFIED. One SQL-filter anomaly was observed: WHERE LOEKZ IS NULL AND ELIKZ IS NULL returned NOT_FOUND despite the complete EKPO page and grouped status counts showing matching NULL combinations; candidate extraction was therefore done client-side from the complete page.

Overall MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE or formal SHORTAGE verdict. Step 5 remains deferred production-stage issue/fulfillment and is separate from EKBE. No production writes, config/service changes, commit/push, or canonical AnythingLLM sync.


## 2026-10-26 — PR/PO linkage status

The exact 12-row EBAN scope for PRs referenced by the candidate PO items is complete. All 12 rows have STATU='B'; FRGKZ/FRGZU/FRGST are NULL. Eleven PRs have LOEKZ NULL; PR 4028669980/00010 is marked deleted but links to PO 4500094705/00010, whose EKKO/EKPO deletion flags are NULL and whose schedule/confirmation rows exist. EBAN MENGE and BSMNG differ on multiple linked PRs (e.g., PR 4028330138/00010 requests 401 ST while its linked PO items total 9,000 ST); preserve this as a reconciliation issue until field semantics/change history are verified. Exact EKKO scope returned 14 headers: 12 standard PNB purchase orders (BSTYP F) with LOEKZ NULL, plus two MK contracts (BSTYP K) with zero-quantity candidate items and no PR link; do not count the two contracts as incoming PO supply. Raw EKKO STATU values B/9 are not interpreted without domain evidence. Continue with official SAP/DDIC status semantics, PR-to-PO quantity reconciliation, need-date coverage and allocation. MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## 2026-10-26 — SAP PO/PR status semantics (supersedes earlier uncertainty)

SAP Help defines EBAN-STATU='B' as “PO created” (https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167298.html). SAP Help defines EKKO-PROCSTAT='02' as Active, '03' as In Release, and '05' as Release Completed (https://help.sap.com/docs/SAP_S4HANA_CLOUD/bb9f1469daf04bd894ab2167f8132a1a/72a1ba4d138d42278336147f798ac7fe.html). Live query shows PROCSTAT='02' on all 12 PNB headers; FRGSX/FRGKE/FRGZU/FRGRL are NULL for all 12, so release completion is not demonstrated. EKKO-STATU B/9 describes PO origin/status category, not release state; the standard ESTAK fixed values were referenced from https://www.sapdatasheet.org/abap/doma/estak.html.

SAP Help identifies EBAN-BSMNG as ordered quantity against a PR; SAP KBAs 2449322 and 2946584 describe known incorrect/stale PR status or ordered-quantity cases (https://userapps.support.sap.com/sap/support/knowledge/en/2449322, https://userapps.support.sap.com/sap/support/knowledge/en/2946584). This supports reconciling the observed PR MENGE/BSMNG and linked EKPO quantities rather than treating them as a final over-order/shortage verdict. Overall MR remains UNVERIFIED; card 83835 stays open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## Cross-tool case update — 2026-10-28 (evidence snapshot; not a release decision)

Canonical detailed evidence: rag/mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-28.md.

- Client 500 / plant 6730: T460A/T460T identifies SOBSL=50 as “Phantom assembly” (DUMPS=X). Material 20002517 has candidate BOM 00007195, alternative 01, usage 3, base 1 ST, valid from 2023-12-21, with 23 non-deleted STPO rows including 20002518 at 1 ST. This is not a validated effective BOM explosion; reconcile STAS selection/change/effectivity and parent-order BOM versus RESB because parent RESB may contain both the phantom and child material.
- MARC identifies 20002518 as externally procured at plant 6730 (BESKZ=E). Batch 0000132074 has an EWM quant of 121 ST at warehouse 6730/bin 11MS094/CAT F2. Exact MATDOC reconciles +243 movement 101 minus 122 movement 261 to 121; paired movement-411 rows (-122/+122) are quantity-neutral. This is quantity reconciliation only, not eligible stock.
- Exact QALS/QAVE lookup returned NOT_FOUND_IN_SCOPE; not global absence. QM release/usage decision, resulting stock posting/category, restrictions, currentness, ownership and order allocation remain unresolved. Do not count 121 ST as eligible supply.
- EWM identity uses MARA.SCM_MATID_GUID16 RAW16 directly against /SCWM/AQUA.MATID RAW16, after resolving T000.LOGSYS for TMAPSTLOC. AQUA has no LGORT: storage location selects a warehouse mapping and does not directly filter quant rows. For plant 6730: 673C→warehouse 6730/AVLGRP 002, 673D→6730/001, 673S→6730/003.
- Tool contracts: sap_warehouse_managed_stock_evidence accepts optional exact batch filtering and declares warehouse-level grain; sap_material_document_evidence accepts an optional bound CHARG filter with bounded posting dates and keyset pagination. T460A/T460T semantics were live-verified; T156T movement text has not yet been live-verified.
- Latest focused validation: 117 tests passed across SAP tools, registry, guardrails and mining repair/safe-path. The worktree remains dirty; preserve all existing changes.
- SAP-to-ES mining was not verified active at the latest checkpoint: ES HTTP 200 but no mining* indices, and no separate miner process was visible. Discovery should read ES; missing/stale index data is a pipeline gap, not a business conclusion. Do not claim continuous mining is active or restart/enable services as part of knowledge sync.
- Current Material Readiness remains UNVERIFIED. No READY_FOR_RELEASE or formal SHORTAGE verdict is justified until effective BOM, recursive material classification, UOM, eligible stock, GR/reversal/QM, allocation and need-date coverage are verified.

<!-- rag-status: current -->

## 8. PPDS planning-history supplement — 2026-12-08

`SAPSR3.ZTB_PPDS_HISTORY@S4` is an additional, direct-S/4 planning-history source for order-level context. Use the capture only with its exact client/order/date scope and timestamp. It supplements, but never replaces, the complete effectivity-aware BOM/STPO and live RESB component-demand denominator.

### How to include PPDS in an MR response

- Link by client `MANDT` and order `ORDNO`; keep `ORDID` as a separate APO identifier. Preserve material `MATNR`, plant `WERKS`, item `ITEM`, `CATEGORY`, `CATEGORY_TYPE`, `STATUS`, `DELKZ`, date/time and raw quantity fields.
- Select the latest available `(CREATE_DATE, CREATE_TIME)` snapshot per order. Report its timestamp. Mark older snapshots stale and no-history results explicitly; no-history means no row in that exact captured scope, not no BOM/component demand.
- Use order/material presence as a candidate cross-check against live BOM/STPO and complete RESB scopes. Preserve item grain and UOM. A mismatch is `PPDS_RESB_RECONCILIATION_GAP`, not a basis to choose the larger/smaller quantity.
- Treat PPDS rows as dated planning snapshots, not transaction deltas. Never sum quantity fields across snapshots. Raw signs/zeroes and values for `QUANTITY`, `REAL_QUANTITY`, `ORIGINAL_QUANTITY`, `CONF_QUANTITY`, `DEVQUANTITY`, `PEG_QUANTITY`, `NO_PEG_QTY`, `REMAIN_QUANTITY`, and `FREI_MNG` are not an MR stock, shortage, consumption or production-output calculation.
- Keep `CATEGORY`, `CATEGORY_TYPE`, `TYPE`, `ORDTYPE`, `STATUS`, and `DELKZ` as unmapped source codes until approved domain-value semantics are established. `DD07T` domain-value text was not retrievable through the current SAP business-query allowlist; do not widen that allowlist or invent code meanings.
- `IS_ISSUED`, `RELEASED`, `STARTED`, `PART_CONFIRMED`, and `FINAL_CONFIRMED` are PPDS planning/order flags, not proof of MES physical issue, warehouse pick, line receipt, MI/BB fulfillment or QM usage decision. Actual material-issued quantities continue to require approved `TRACE.MV_MATERIAL_ISSUE` / `TRACE.MV_MATERIAL_ISSUE_SMT` evidence as applicable.
- Null `PEG_ORDNO`, `PEG_TEXT10`, or `SPERRGRUND` values do not prove there is no allocation or block reason elsewhere. PPDS alone does not establish order-to-PR/PO allocation, eligible stock, GR/reversal, QM release, UOM compatibility or need-date coverage.

<!-- rag-status: historical -->

### 2026-12-08 capture evidence (descriptive, not a readiness verdict)

- Source `SAPSR3.ZTB_PPDS_HISTORY@S4`, MANDT 500; cohort from `TRACE.MV_PP_ORDER.GSTRP` inclusive `20261209`–`20261215`, all AUART values; live DDIC 135 columns and 36-column explicit projection.
- Capture completed 148/148 order scopes, 119,684 rows, 682 pages of up to 200 rows, with no failed scopes. It covers 142 orders with PPDS history and 6 orders without history in this exact capture. All returned rows have WERKS 6730; this does not establish plant coverage for empty scopes.
- Snapshot date range is `2026-09-25` through `2026-12-06`. Seven orders have a latest snapshot earlier than `2026-12-06`; those rows are historical context, not current-state proof.
- Raw `CATEGORY` row counts across all snapshots: AU 87,294; AV 26,741; AC 4,581; AD 1,068. These are source-code counts, not interpreted demand/supply categories.
- `PEG_ORDNO`, `PEG_TEXT10`, and `SPERRGRUND` were null across this capture. `REMAIN_QUANTITY` and `FREI_MNG` were zero throughout; neither observation is a readiness conclusion.
- The per-order cursor `(CREATE_DATE, CREATE_TIME, ITEM)` passed an empirical uniqueness/non-null check for each of the 148 captured order scopes. This is not a globally declared DDIC primary key and must be revalidated for each future scope.

Detailed report: `outputs/mes-mom-reports/2026-12-08/ppds/material_readiness_ppds_supplement_20261208.md`; structured per-order evidence: `outputs/mes-mom-reports/2026-12-08/ppds/material_readiness_ppds_supplement_20261208.json`.

The PPDS supplement does not change the overall Material Readiness verdict. Keep `UNVERIFIED` until the independent demand, allocation, eligible-stock, receipt/reversal, QM, UOM, need-date and MES staging/fulfillment gates are supported.
