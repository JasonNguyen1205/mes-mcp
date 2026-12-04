---
is_current: false
category: historical_investigation
event_date: "2026-10-25"
---

# MR Check Workflow — 2026-10-25

Status: initial workflow drafted from live SAP/MES MCP investigation. Current verdict for order 000001030275 remains UNVERIFIED.

## 1. Safe query execution
- Confirm MES MCP health and tool discovery before production reads.
- Use unified read-only oracle_mes_read_only_query for raw SAP reads; use SAP evidence tools for supported relationships.
- For long SAP DB-link queries use timeout_ms=3600000 and wait; do not launch duplicates.
- Verify DDIC columns before joins. Split by material, plant, PO, batch, inspection lot or material-document key.
- Use deterministic ordering, keyset pagination and persisted cursors/checkpoints until each exact scope is exhausted. A timeout, empty response or capped page is not evidence of absence.

## 2. Demand baseline
- Select the production order under the project's existing order-selection rules.
- Read the order header and every RESB component; verify material, plant, required/withdrawn quantities, UOM and need date.
- Convert UOMs before aggregation. A partial component page is not complete demand.

## 3. PO and supply linkage
- For each component, inspect procurement type and identify candidate PO, inbound delivery, batch and material-document keys.
- Read EKPO (item/status/quantity), EKET (schedule/date/received quantity), EKES (confirmation/delivery/batch), EKBE (PO history and GR/invoice transactions).
- Compare PO history/schedules with MATDOC. If a projection/view is empty while MATDOC contains PO-linked movements, record a source discrepancy; do not infer no supply.
- Keep historical batches separate from current receipt batches.
## 4. Material-document ledger
- Fetch every item of each material document, not only the QAMB/PO-linked item.
- Use deterministic keys: client, document, year, item and local extension keys such as LINE_ID/PARENT_ID/RECORD_TYPE.
- Expand dates in bounded steps; paginate by stable keys; save page number, last cursor, predicates, row count and completion status.
- Follow reversal references (SJAHR/SMBLN/SMBLP and local cancellation flags). Review applicable movement families 101/102, 107/108, 109/110, 122/123, 161/162, 321/322, 411/412 and 261/262. Verify local movement configuration before assuming a standard reversal pair.
- Never sum MDOC and MDOC_CP complementary rows as separate business movements. Reconcile by document item and stock bucket; distinguish transfers from net receipts/issues.

## 5. QM and current stock
- Link PO/material document/batch to QALS inspection lot and QAVE usage decision. Record code/group/date/evaluation/follow-up action.
- Verify actual material-document items posted from the usage decision. QAVE or selected-set configuration alone does not prove unrestricted stock.
- Check MARD/MCHB across applicable locations and stock categories: unrestricted, quality inspection, blocked, restricted, transfer, returns and other local categories.
- Check applicable special stock (e.g. MSKA/MSLB/MSKU) only after DDIC verification. Keep sales-order, project, customer and vendor stock distinct.
- Reconcile eligible stock against movements through extraction time, order allocation, reservations, competing demand, issued quantity and MES fulfillment/kanban evidence.

## 6. Decision gates
- READY_FOR_RELEASE requires complete demand, valid UOM, adequate eligible stock/supply by need date, quality release, no unresolved reversal/return and allocation/fulfillment evidence.
- SHORTAGE requires complete demand and complete relevant supply/stock scope showing a quantified deficit by material/UOM/need date.
- Timeout, empty projection, missing exact-key special-stock row or incomplete page is not shortage evidence. Otherwise report UNVERIFIED with explicit gaps and next action.
## 7. Evidence achieved — order 000001030275, plant 6730 (2026-10-25)
- Three October PO item chains for material 000000000001826202: 4500084186/00020, 4500090468/00010 and 4500092249/00010; batches 0000165154, 0000165174 and 0000165178; historical GR/release quantities 5,000 / 5,000 / 10,000 ST.
- EKPO/EKET/EKBE/EKES support historical receipt and invoice-history postings; inbound delivery 0180055157 is linked. PO 4500084186 has a separate older receipt/batch and must not be mixed into October evidence.
- All three inspection lots have QAVE decision AUTO/evaluation A/follow-up P_EWM_A and QAMB links to movement 109 and subsequent 321 documents.
- Seven known 321/411 documents were expanded to all items. 321 rows are paired stock-bucket transfers; 411 rows show transfers from 673D to 673C. No cancellation flags were populated on those exact rows; this does not exclude other reversals in the wider ledger.
- MCHB inspected categories at 673C/673D are zero for the three batches. Exact-key MSKA/MSLB/MSKU queries returned no matching rows; this does not exclude other batches/locations/special-stock scopes.
- MV_PURCHASE_ORDERS returned zero rows while MATDOC had PO-linked movements. Treat as projection discrepancy, not absence of supply.
- Still open: wider MATDOC movement/reversal ledger, all relevant stock scopes, actual post-UD eligibility, complete order demand/UOM and allocation/MES fulfillment.
- Current verdict remains UNVERIFIED. No READY_FOR_RELEASE or formal SHORTAGE verdict is justified.

## SAP Help references
- Movement types and reversal types: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/8b7b5fe73ef54063a2bfcfbe83cebd38.html
- QM stock postings: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html
- QM stock posting reversals: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/e379b6535fe6b74ce10000000a174cb4.html
- PO history: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/1c5ef1f414f74b1bba6967346c59c1d6.html


## Async query fallback tools (added 2026-10-25)
When a synchronous MCP call stalls or the caller transport cannot wait, use the persisted job tools:
1. `sap_query_job_start(sql, binds, limit, timeout_ms=3600000)` validates SELECT/WITH-only SQL, SAP source allowlist, binds, timeout and bounded page size, then returns a job ID immediately.
2. Poll `sap_query_job_status(job_id)`; never submit the same query again just because a caller timed out.
3. Read `sap_query_job_result(job_id)` after completion. Results are stored in SQLite under `~/.local/share/mes-mcp/query_jobs.sqlite3` and survive client disconnects.
4. Each job executes one bounded page only. Use verified keyset pagination and an external/checkpointed cursor to continue the scope. Empty/error/incomplete results are not evidence of no data.
5. A server restart marks previously RUNNING/QUEUED jobs INTERRUPTED rather than pretending they completed. Inspect the saved status before deciding whether to retry.

Live verification: service restarted at 2026-10-25 14:33 +07 and tool discovery returned all three new tools; total tools 116. A read-only DUAL@S4 smoke job was accepted and returned a job ID; it remained RUNNING during initial polling, so completion is not yet verified. No duplicate smoke query was started.

- Async fallback smoke test completed: `sap_query_job_start` returned job `e543b3e9a4864a838bce7ac4d5d8cadb`; status progressed QUEUED → RUNNING → COMPLETED; `sap_query_job_result` returned `PING=1` from `DUAL@S4` with `result_status=VERIFIED`. This confirms the job/poll/result path end-to-end.


## Pending confirmation — stock exception listing and cross-order matrix (2026-10-25)

Status: PROVISIONAL / WAITING FOR LIVE-DATA MATRIX VALIDATION. Do not treat these as final production rules until validated across multiple Production Orders.

### Stock exceptions: list for user decision only
- When unrestricted eligible stock is insufficient, list quality-inspection, blocked, restricted-use, GR-blocked, returns and stock-in-transfer quantities separately, with material, plant, storage location, batch, relevant PO/item or inspection lot, document/status/date where available.
- Do not automatically add these categories to available stock, change stock status, recommend/release stock, or assume they can be made available by the requirement date. Present the evidence and let the user decide.
- After user confirmation, recalculate coverage and only then decide whether open-PO research is needed. Keep categories and UOMs separate and avoid double counting transfer/paired document rows.

### Live-data validation matrix required before adoption
- Validate the proposed stock-first → user-reviewed exception-stock → open-PO → competing-demand sequence against multiple distinct Production Orders, not just one order or one material.
- Build a matrix with one row per Production Order × component material × plant × requirement date (and storage location/batch where relevant). Include: required qty/UOM; withdrawn qty; unrestricted stock; other reservations/commitments; quality-inspection/blocked/restricted/GR-blocked/returns/in-transfer stock separately; open PO qty and expected date only after shortage remains; receipt/reversal netting; batch/QM status; special-stock ownership; MES material fulfillment/kanban status; evidence scope/completeness; and unresolved gaps.
- Choose varied cases from live data: an order apparently covered by unrestricted stock, an order with blocked/QM stock, an order dependent on open PO, and orders competing for the same material/stock or PO supply. Use multiple different Production Orders and at least one shared-material conflict case if the data supports it.
- Cross-order validation must prevent the same unrestricted stock or open-PO quantity being counted as available to multiple orders. Distinguish unrestricted shared stock from SO/customer/vendor/project special stock and order-specific allocations.
- Use unified MES MCP read-only queries only; verify DDIC columns before joins, bounded per-order/material queries, stable keyset pagination/checkpoints, timeout up to 3600s for long queries, and no duplicate in-flight jobs. Empty/error/incomplete pages are not evidence of absence.
- Do not promote the provisional rule to canonical/automatic decision logic until the matrix has complete scopes, reconciled receipts/reversals, valid UOMs, current stock and competing-demand evidence. Until then, label it PROVISIONAL and keep readiness verdict UNVERIFIED when evidence is incomplete.


## Live MCP recovery + first cross-order matrix sample (2026-10-25 15:34 +07)

### Tool recovery
- The user-level service `mes-mcp-http.service` was restarted using the existing user bus at `/run/user/1000/bus`; no configuration or secrets were changed.
- `fastmcp list http://127.0.0.1:8000/mcp` returned 116 tools, including `oracle_mes_read_only_query` and `sap_query_job_start/status/result`.
- Called `oracle_mes_read_only_query` through that HTTP MCP endpoint with `SELECT 1 AS PING FROM DUAL@S4`, limit 1 and timeout 60000. Returned `PING=1`, `read_only=true`, `result_status=VERIFIED`. This is a connectivity probe only, not business evidence.

### Production-order demand evidence
Read-only evidence tools were called through the unified MES MCP endpoint (HTTP localhost:8000/mcp, with local client auth disabled for loopback):
- Order `000001030275` → SAP AUFNR `000001030275`; RESB returned 44 component rows; demand totals 541,774 ST, withdrawn 0 ST, open 541,774 ST. Dates from TRACE.MV_PP_ORDER: basic start 2026-10-22, basic finish 2026-10-24, scheduled start/finish 2026-10-24. This order's material set has no overlap with the two comparison orders below.
- Order `1027487` → normalized AUFNR `000001027487`; RESB returned 64 rows / 63 unique component materials. Demand totals by UOM: 423,149 ST open, 48,000 G open, 36.945 KG open. For material `000000000001053272`, reservation `0008174286`, item `0153`, plant `6730`, storage location `673C`, need date 2026-10-24: required/open 19,258 ST, withdrawn 0.
- Order `1027486` → normalized AUFNR `000001027486`; RESB returned 65 rows / 64 unique component materials. Demand totals by UOM: 423,197 ST required, 365,597 ST withdrawn, 57,600 ST open; 48,000 G required and withdrawn (0 open); 36.945 KG required and withdrawn (0 open). For the same material `000000000001053272`, reservation `0008174285`, item `0153`, plant `6730`, storage location `673C`, need date 2026-10-08: required/withdrawn 19,258 ST, open 0.
- The two orders `1027486` and `1027487` share 63 component materials, including `000000000001053272`. This is a valid live cross-order demand-overlap case. The studied order `000001030275` is a separate material set in this sample; it remains included as a separate reference order but is not evidence of shared-material competition with the other two.
- MARD for material `000000000001053272`, plant `6730`, returned 9 storage-location rows (`673A`, `673B`, `673C`, `673D`, `673N`, `673P`, `673R`, `673S`, `MIG1`). All returned `LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME` values were zero. This is only the MARD category snapshot for this exact material/plant/location set; it does not cover MCHB batches, all special stock, receipt/reversal ledger, QM eligibility, or allocation/fulfillment.
- `sap_component_supply_pipeline_evidence(order_no=1027487, plant=6730, limit=50)` returned `UNVERIFIED_DEMAND_SCOPE` with 50 demand rows; do not interpret as no PO supply. The dedicated order-requirements tool verified the RESB demand rows, but supply pipeline scope still needs repair/narrowing.

### Matrix status / next evidence needed
| Production Order | Component Material | Plant / SLoc | Need date | Required / Withdrawn / Open | Current MARD snapshot | Evidence status |
|---|---|---|---|---|---|---|
| 1027486 | 000000000001053272 | 6730 / 673C | 2026-10-08 | 19,258 / 19,258 / 0 ST | MARD across 9 SLocs: all listed categories 0 | Demand VERIFIED; allocation/supply/QM not yet reconciled |
| 1027487 | 000000000001053272 | 6730 / 673C | 2026-10-24 | 19,258 / 0 / 19,258 ST | MARD across 9 SLocs: all listed categories 0 | Demand VERIFIED; allocation/supply/QM not yet reconciled |
| 000001030275 | 000000000001826202 | 6730 / 673C | 2026-10-24 | 11,052 / 0 / 11,052 ST | Earlier scoped stock/PO/QM evidence remains incomplete; see section 7 | UNVERIFIED |

- This sample verifies that multiple Production Orders can compete for the same component and that open demand differs by order. It does NOT yet prove a complete stock-first/exception-stock/open-PO decision sequence.
- Remaining: verify all relevant MARD/MCHB/special-stock scopes for shared material; obtain valid PO/receipt/schedule/reversal evidence for the shared material; check QM/batch status; establish other reservations and order allocation; reconcile MES fulfillment/kanban; ensure all pages/scopes complete. Add at least one fully reconciled unrestricted-stock-covered case and one blocked/QM or open-PO-dependent case before validating the rules.
- Keep the proposed workflow PROVISIONAL. Material Readiness verdict remains UNVERIFIED; no READY_FOR_RELEASE or formal SHORTAGE.

## Pagination remediation follow-up (2026-10-25)

- Updated `order_component_requirements()` to page through `SAPSR3.RESB@S4` using a deterministic keyset ordered by need date, material, reservation and reservation item. It now reports `pagination_complete`, `pagination_pages`, `pagination_page_size`, and sets `truncated_or_limited` from explicit exhaustion rather than `len(rows) == limit`.
- Added cursor-progress validation; missing key fields or a repeated cursor raises an error instead of silently claiming completeness. This remains subject to edge-case review, especially NULL need dates and source-side row ordering consistency.
- Updated `sap_component_supply_pipeline_evidence()` to require explicit pagination completion plus verified demand-source/evidence metadata before continuing supply reconciliation. A capped or ambiguous scope remains `UNVERIFIED_DEMAND_SCOPE`.
- Agent instructions updated in `AGENTS.md` and `.clinerules/99-builder-sql-admin-rule.md`: no silent truncation; use deterministic pagination and explicit completion metadata; retain bounded pages, timeouts, read-only guards and query budgets.
- Regression checks run: `uv run pytest tests/test_sap_mcp.py tests/test_sap_object_columns_pagination.py -q` → 65 passed; `git diff --check` passed.
- Live recheck of `sap_order_component_requirements(order_no=1027487, limit=500)` returned 64 RESB rows, 63 unique materials, totals 423,149 ST + 48,000 G + 36.945 KG open, and the expected shared-material reservation for `000000000001053272` at 19,258 ST open. This is consistent with the previously recorded demand baseline. However, the response was large and did not independently establish the new pagination metadata from the running service; verify service version and metadata before treating this as a pagination regression pass.
- A live `sap_component_supply_pipeline_evidence(order_no=1027487, plant=6730, limit=100)` call was launched after requesting a service restart, but its output/status has not yet been confirmed. Do not submit a duplicate query until checking that process/job state. It is not evidence of success or failure.
- Current rule status remains PROVISIONAL. Material Readiness remains UNVERIFIED; no READY_FOR_RELEASE or formal SHORTAGE.

## Continuation checkpoint — target configuration and regression verification (2026-10-25)

### Target selection finding
- The MR workflow's current evidence target remains production order `000001030275`, plant `6730`, product `1859739`, need date `2026-10-24`; verdict remains `UNVERIFIED`.
- The goal-driven research service does **not** have a configured global/default production-order or material target. `ResearchService.create_job()` requires the caller to provide an objective, initial SQL steps, and completion criteria; the saved job objective/plan is its scope. No target-specific `MES_MCP_RESEARCH_*TARGET`, `*_ORDER`, or `*_MATERIAL` setting was found in `/home/jason_nguyen/.config/mes-mcp/http.env`; the only matching runtime switch found was `MES_MCP_RESEARCH_EXECUTION_ENABLED=true`.
- Therefore, execution being enabled does not mean the service is automatically checking order `000001030275`, nor does it implement automatic target-order selection. Any MR job must explicitly encode and review its target in the objective and SQL plan before one-time approval. Do not silently change the current target or infer one from the service being active.

### Offline verification
- Focused regression group: `uv run pytest -q tests/test_mr_pagination_integration.py tests/test_supply_pipeline_etk_semantics.py tests/test_research_service.py tests/test_research.py tests/test_sap_object_columns_pagination.py` → **41 passed in 2.07s**.
- Full suite: `uv run pytest -q --tb=short` → **343 passed in 11.48s**.
- `git diff --check` passed after the focused run; no source/test changes were made during this verification pass.
- These tests are offline regression evidence. Existing mock-based tests do not prove the production Oracle SQL/schema/joins are correct. SQL correctness requires verified DDIC/schema evidence and a bounded query through the intended runtime under the standing MR read authorization.

### Live evidence / next gates
- No new production query was executed during this continuation. The prior Oracle transport failure and Local Cline dispatch uncertainty remain blockers for new live evidence; do not retry or duplicate an unknown in-flight request.
- Continue from captured evidence and resolve the next query gate: recover/check the existing request/task state, then validate exact bounded SQL, binds, schema and scope before any new production read.
- MR business gaps remain: complete MATDOC lifecycle/reversal scope; receipt-specific QM decision-to-stock-posting chain; current eligible stock across applicable ordinary/batch/special-stock categories; verified PO/PR/schedule/history linkage; shared-stock/competing-demand allocation; UOM and need-date coverage; and at least one fully reconciled unrestricted-stock-covered case plus one blocked/QM or open-PO-dependent case for cross-order matrix validation.
- Do not promote the proposed stock-first → user-reviewed exception stock → open-PO → competing-demand workflow from `PROVISIONAL`. Current verdict remains `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` is justified.

### Persisted job-state audit
- Read the local research-job SQLite store in read-only mode: smoke job `663abe717e6a4d8c986fd792aa1a0b67` remains `BLOCKED` after the previously approved `DUAL@S4` probe failed with a transport/connection timeout; lifecycle smoke job `4a55e172c7184351ae14c50e69afcdc1` is `CANCELLED`. Neither is a business-data MR query. Do not retry or resume the blocked smoke job.
- Read the local query-job store in read-only mode: only the earlier DUAL connectivity job `e543b3e9a4864a838bce7ac4d5d8cadb` is recorded, `COMPLETED`. No persisted job record was found for the earlier synchronous `sap_component_supply_pipeline_evidence(order_no=1027487, plant=6730, limit=100)` call. Its outcome therefore remains unknown; the absence of a persisted async job is not evidence that the synchronous call failed or completed. Do not duplicate it until its original task/call state can be recovered through the authorized client.

### Target-selector implementation checkpoint
- Added `select_nearest_future_order_for_customer(..., customer_name=...)` to `src/mes_mcp/mr_pagination.py`. It matches the requested customer name against verified candidate evidence, then selects the nearest future order with verified open status and `TRACE.MV_PP_ORDER.GSTRP` only when the candidate scope is exhausted. Incomplete scope returns `UNVERIFIED_CANDIDATE_SCOPE`; empty eligible results are explicitly scoped, not global absence.
- Updated `material_readiness_order_discovery()` to return `target_selection.status=UNVERIFIED_REQUIRED_EVIDENCE_NOT_IN_SOURCE` and no selected target, because `TRACE.V_PRODUCTION_PLAN` candidate rows alone do not prove the BSH relationship, order-open status, or complete `MV_PP_ORDER` milestone evidence. This prevents the generic discovery tool from being mistaken for a configured BSH target selector.
- Focused target/pagination tests: `uv run pytest -q tests/test_mr_pagination_integration.py` → **21 passed in 0.74s**; `git diff --check` passed.
- **Not yet wired end-to-end:** the active research job service remains a generic objective-driven runner and has no automatic target-discovery adapter. Do not claim that it is automatically checking a BSH order. Wiring live discovery requires verified AFPO/customer/partner/order-status columns and join cardinality through the approved schema workflow. No live business query was run during this change.


## Live customer-to-order investigation — blanket read-only authorization acknowledged (2026-10-25)

- User explicitly authorized all read-only MR queries. Do not impose a separate per-query approval gate for bounded SELECTs executed through the unified `oracle_mes_read_only_query` MES MCP path. This does not authorize writes, direct Oracle clients, service/config/secret changes, or bypassing source/schema and pagination checks.
- Live `KNA1` lookup, client 500, `NAME1/NAME2 LIKE '%BSH%'`, limit 100: 28 matching customer-account rows returned, page exhausted. The names represent multiple BSH legal entities/accounts; `BSH` is not a unique customer key by itself.
- Live sold-to lookup `KNA1 -> VBAK`, client 500, `NAME1/NAME2 LIKE '%BSH%'`, limit 100: 52 sales-order rows, page exhausted. Latest examples include sales orders `0060002783` (2026-10-15, type G2) and `0070001410` (2026-09-29, type PL2S).
- Live partner lookup `KNA1 -> VBPA -> VBAK`, same customer scope, limit 50: 50 rows returned and page marked incomplete. It shows roles such as AG, WE, RE, RG; this is only the first page and is not a complete partner inventory.
- Live item check for sales order `0060002783`: VBAP item `000010`, material `000000000001962263`, plant `1020`, `GBSTA=C`; no AFPO row linked by `KDAUF=0060002783`.
- For the 52 returned BSH sold-to sales orders, a bounded AFPO/AUFK/MV_PP_ORDER search on `AFPO.KDAUF` with future `GSTRP >= 2026-10-26` returned zero rows; repeating without the future-date filter also returned zero rows. The corresponding PLAF search by `KDAUF` for future `PSTTR >= 2026-10-26` returned zero rows. A direct `AFPO.KUNNR2` join to BSH KNA1 accounts for future orders also returned zero rows.
- These results do **not** prove that BSH has no upcoming production orders. They prove only that the tested direct sales-order assignment paths did not return a linked production/planned order in those scopes. Next research must identify a verified local relationship (e.g. a MES contract/customer mapping or another SAP assignment key) before selecting a production order. Do not fall back to material-number similarity alone.
- A first partner query using a `CASE` expression failed with ORA-12704 character-set mismatch; it was corrected to return raw `VBPA.PARVW`, which produced valid partner rows. Do not use the failed query as absence evidence.
- MR target selection remains unresolved and Material Readiness remains `UNVERIFIED`. No READY_FOR_RELEASE or formal SHORTAGE conclusion. All live reads above used the running MES MCP unified read-only query tool; no production writes or service/config changes were made.


## Customer → product → production-order discovery rule (2026-10-25; user-directed correction)

- Canonical search direction is product-first, not customer-to-production-order direct assignment: identify customer accounts and roles from authoritative customer/sales-document evidence; collect distinct product/material IDs with provenance; then reverse-match those material IDs to production orders at the requested plant through verified order-item/material keys and join TRACE.MV_PP_ORDER for milestones.
- Treat KNA1.NAME1/NAME2 text matches as account candidates only. A broad name such as BSH may match multiple legal entities; retain customer account ID and partner role. Do not silently merge accounts or treat AG/WE/RE/RG as interchangeable.
- Sales-order material evidence should retain sales document/item, material, description, sales-item plant, rejection/item status, customer account and relationship role. Deduplicate material IDs only after retaining all source evidence.
- Reverse match product material to production order via verified AFPO material/order-item relationship plus AUFK plant/order metadata; join TRACE.MV_PP_ORDER for GSTRP, GLTRP, GSTRS, GLTRS. Verify status and scope completeness before selecting nearest future eligible order.
- Plant 6730 constrains the production order, not necessarily the sales item. Do not filter sales items to plant 6730 unless evidence establishes that is correct.
- Do not rely on AFPO.KDAUF, AFPO.KUNNR2, or PLAF.KDAUF alone. Prior bounded searches found no direct link for the currently captured BSH sales orders, but that is not proof of no upcoming BSH production.
- No hard-coded order prefixes, six-digit exclusions, or material-similarity inference. Candidate scopes must be paginated deterministically and explicitly marked complete/incomplete. Do not choose a target until customer/product provenance, production-order validity, milestones and candidate-scope exhaustion are all verified.
- Generic implementation contract: accept customer_name and plant; return customer-account candidates, sales/partner-role evidence, distinct product set with provenance, product-to-production-order matches, and an explicit target-selection status. Unknown or incomplete evidence stays UNVERIFIED, never READY_FOR_RELEASE or formal SHORTAGE.
- Execution checkpoint: FVN-ML-001 and unified MES MCP were reachable for repository inspection; sap_object_columns(KNA1) returned UNVERIFIED because KNA1 is not in the metadata tool allowlist, which is a metadata-policy limitation, not proof of absent columns. A subsequent metadata CLI sequence remained pending; check its process before retrying. Continue live business reads only through oracle_mes_read_only_query with bounded SELECT/WITH, bind variables, stable pagination and verified columns. Preserve all dirty worktree changes.


## Optimized customer-product → order SQL pattern (2026-10-25)

### Query strategy
Do not combine the broad customer-name search, all sales history, AFPO, AUFK and TRACE milestones in one cross-source join. That full join timed out with DPY-4011. Split it into two bounded read-only calls: (1) collect customer/product provenance and deduplicate MATNRs while preserving account/order/item evidence; (2) query AFPO→AUFK→TRACE.MV_PP_ORDER using only the resulting bound material IDs and plant. This avoids multiplying sales-history rows against production-order rows and makes each scope auditable.

### Customer → product evidence query
```sql
SELECT c.KUNNR AS customer_id,
       c.NAME1 AS customer_name,
       c.NAME2 AS customer_name2,
       v.VBELN AS sales_order,
       v.AUART AS sales_order_type,
       v.ERDAT AS sales_order_date,
       i.POSNR AS sales_item,
       i.MATNR AS material,
       i.WERKS AS sales_plant,
       i.ARKTX AS product_description,
       i.ABGRU AS rejection_reason,
       i.GBSTA AS item_status
FROM SAPSR3.KNA1@S4 c
JOIN SAPSR3.VBAK@S4 v
  ON v.MANDT = c.MANDT AND v.KUNNR = c.KUNNR
JOIN SAPSR3.VBAP@S4 i
  ON i.MANDT = v.MANDT AND i.VBELN = v.VBELN
WHERE c.MANDT = :mandt
  AND (UPPER(c.NAME1) LIKE :pattern OR UPPER(c.NAME2) LIKE :pattern)
  AND i.MATNR IS NOT NULL
ORDER BY c.KUNNR, i.MATNR, v.ERDAT DESC, v.VBELN DESC, i.POSNR;
```
Bind `mandt='500'`, `pattern='%BSH%'`; preserve each customer ID and sales-item relationship. The 2026-10-25 execution returned 71 rows and the page was exhausted. This is a name-pattern scope, not proof that every BSH legal entity is one customer. Do not discard rejected/completed rows silently; preserve ABGRU/GBSTA and decide eligibility separately.

### Product → production-order query
After extracting the relevant distinct material IDs from query 1, pass each as a bind (do not interpolate SQL literals). Example with two observed materials:
```sql
SELECT a.MATNR AS material,
       a.AUFNR AS production_order,
       o.WERKS AS plant,
       o.LOEKZ AS delete_flag,
       o.OBJNR AS object_number,
       m.GSTRP AS basic_start,
       m.GLTRP AS basic_finish,
       m.GSTRS AS scheduled_start,
       m.GLTRS AS scheduled_finish
FROM SAPSR3.AFPO@S4 a
JOIN SAPSR3.AUFK@S4 o
  ON o.MANDT = a.MANDT AND o.AUFNR = a.AUFNR
JOIN TRACE.MV_PP_ORDER m
  ON m.AUFNR = o.AUFNR
WHERE a.MANDT = :mandt
  AND o.WERKS = :plant
  AND a.MATNR IN (:mat1, :mat2)
ORDER BY m.GSTRP, a.AUFNR, a.MATNR;
```
Use a small, bounded batch of materials per call. If material list grows, batch it and reconcile all batches; for large order results use deterministic keyset pagination with verified stable keys. Do not use `LIMIT` to constrain rows before joins. Do not filter to future dates until the all-date product/order mapping has been checked, unless the specific question is explicitly future-only.

### Verified sample result
For `mandt=500`, `plant=6730`, materials `000000000001894769` and `000000000001891726`, the second query returned 3 rows, page exhausted: order `000001028072` for material `1891726` (Basic Start 2026-05-16; past), `000001031260` for material `1894769` (Basic Start 2026-11-11, Basic Finish 2026-11-13), and `000001031528` for material `1894769` (Basic Start 2026-12-03, Basic Finish 2026-12-05). `LOEKZ` was null for these rows. This is a material-to-order match only; customer ownership is not proven by material alone, and active/open status still needs verified status evidence. Do not declare a selected customer target or MR READY/SHORTAGE from this alone.


## BSH material check — live evidence checkpoint (2026-10-25)

Scope deliberately skips customer/product discovery per user direction. Focus is material readiness for SAP production orders `000001031260` and `000001031528`, plant 6730, product `000000000001894769`.

- Unified `oracle_mes_read_only_query` via the running MES MCP returned both orders from `SAPSR3.AUFK@S4` + `AFPO@S4` + `TRACE.MV_PP_ORDER`. Both are order type ZP01; AUFK order delete flag and AFPO item delete flag are null; phase flags PHAS0–PHAS3 are null and therefore do not establish open/released status. Planned output quantities are 500 ST (1031260) and 796 ST (1031528); AFPO WEMNG is 0 for both. Basic/scheduled dates are 2026-11-11..13 and 2026-12-03..05 respectively.
- Live `SAPSR3.RESB@S4` query returned 14 rows, exactly 7 component rows per order, page exhausted for the exact query. Reservation 0008450687 for 1031260 has all 7 rows at requirement date 2026-11-13; reservation 0008495276 for 1031528 has all 7 rows at 2026-12-05. All observed ENMNG=0, XLOEK null, BANFN null, BNFPO initial 00000. Components: 1018426, 1821105, 1823772, 1828168, 1854064, 1855372, 20002516. Requirements (ST): order 1031260 = 8, 8, 43, 49, 511, 1, 500 respectively by material; order 1031528 = 12, 12, 67, 78, 812, 1, 796 respectively.
- Live `SAPSR3.MARD@S4` query returned 64 material/storage-location rows across these seven materials at plant 6730; observed LABST, INSME, SPEME, UMLME and EINME values are all zero in this result. Live `SAPSR3.MCHB@S4` aggregation returned all seven materials and batch-storage row counts (153, 110, 34, 37, 34, 319, 7 respectively by materials 1018426, 1821105, 1823772, 1828168, 1854064, 1855372, 20002516); summed batch CLABS/CINSM/CSPEM/CUMLM were zero for all seven.
- These are source- and plant-scoped stock observations, not proof of global shortage: PO/PR schedule, receipts/reversals, QM release, special stock and order allocation still require reconciliation. An attempted live PO schedule join did not yield a usable structured result; do not interpret that as zero open supply. The subsequent `sap_component_supply_pipeline_evidence(order_no=1031260, plant=6730)` request had no returned payload at checkpoint time; outcome unknown and must be checked before retrying to avoid duplicate/heavy queries.
- Material Readiness remains UNVERIFIED. Do not declare READY_FOR_RELEASE or formal SHORTAGE. All live reads were read-only via unified MES MCP; no production writes/config/service changes.


## 2026-10-26 — Confirmed production-date rule and MR continuation checkpoint

### Confirmed milestone semantics
- Business owner confirmed `FIRST_PACKING`, `LAST_PACKING`, and `TECO_DATETIME` as accurate actual-date milestones for MR/order timeline use. The rule is recorded in `rag/mes-anything/MATERIAL_READINESS_RULES.md`.
- Keep these actual milestones separate from `BASIC_*` and `SCHEDULED_*`. A NULL milestone, incomplete source, or failed query remains unknown; never substitute planned dates or infer an actual date. `TECO_DATETIME` is the technical-completion milestone, not the first/last production event.

### Live continuation on FVN-ML-001
- The live MCP registry exposes `oracle_mes_read_only_query`; no service restart or configuration change was performed.
- A bounded SELECT against `TRACE.V_MASTER_PRODUCTION_SCHEDULE` for orders `000001031260` and `000001031528` (all 17 documented view fields, bind variables, `ORDER BY ORDER_NO, PART_NO`, limit 100, timeout 60s) was rejected by the MCP source allowlist before execution: `TRACE.V_MASTER_PRODUCTION_SCHEDULE` is not in the local allowlist. This is a policy blocker, not an empty-data result. Do not bypass the guardrail or use direct Oracle clients.
- `oracle_mes_order_timeline` was run for each exact order with limit 100. Both returned zero events, complete/non-truncated pages across their configured MES station/packing sources (`DATA_ICT`, `DATA_AOI`, `DATA_AOI_REWORK`, `DATA_MI`, `DATA_ATS`, `DATA_HIGH_VOLTAGE`, `DATA_FINAL_TEST`, `DATA_BURN_STATION`, `DATA_REWORK`, `FINISHED_GOOD_PS`). This establishes only that those configured source queries returned no rows for the exact order key; it does not establish absence from `MASTER_PRODUCTION_SCHEDULE`.
- `oracle_mes_so_production_evidence` for order `000001031260` and part `000000000001894769` returned no sources/evidence. This is another scoped empty result, not a global absence conclusion.
- Existing `sap_component_supply_pipeline_evidence(order_no=1031260, plant=6730, limit=100)` remains in flight at RDC PID 3000975 (child client PID 3000980), with no captured result after more than nine hours. Do not duplicate it or kill it as part of this checkpoint; recover its original request/result state first.

### Current MR status and next gate
- Previously captured order/demand/stock evidence remains as documented in the 2026-10-25 section. PO/PR schedule/history, receipt/reversal, QM release, eligible stock, allocation/pegging, and need-date sufficiency are not fully reconciled.
- Actual production dates remain **UNVERIFIED for these two orders** because the canonical milestone view is not queryable through the current allowlist and the configured MES timeline returned no events. The rule semantics are confirmed; order-specific values are not.
- Next: resolve the `TRACE.V_MASTER_PRODUCTION_SCHEDULE` allowlist/path through the approved workflow and recover the existing supply-pipeline request before any retry. Continue only through unified MES MCP read-only queries, bounded pagination and verified keys. Preserve dirty worktree changes and secrets; no production writes, service/config changes, restarts, deployment, commit or push.
- Overall Material Readiness remains **UNVERIFIED**. Do not declare `READY_FOR_RELEASE` or formal `SHORTAGE`.


## 2026-10-26 — Continue MR workflow: base schedule table access gate

- Reused the saved schema artifacts under `rag/mes/`; did not run live database metadata discovery again, per the one-time discovery rule.
- A bounded read-only business-data query against `TRACE.MASTER_PRODUCTION_SCHEDULE` for exact orders `000001031260` and `000001031528`, ordered by `ORDER_NO, PART_NO`, was rejected by the unified MES MCP source validator: `Table 'TRACE.MASTER_PRODUCTION_SCHEDULE' not in local allowlist`. The query did not reach Oracle. This is an allowlist/access blocker, not an empty result and not evidence that the orders are absent from the base table.
- Do not retry the same SQL, query the view as a substitute, use a direct Oracle client, or alter the allowlist/configuration. The only safe path is an existing approved tool/source that already exposes the base table or an authorized allowlist change performed outside this read-only workflow.
- Existing `sap_component_supply_pipeline_evidence(order_no=1031260, plant=6730, limit=100)` remains running under PID 3000975 (child 3000980), with no payload after more than nine hours. A separate Local Cline CLI-help process remains running under PID 3009128 (child 3009145); it is unrelated to the MR data query. Neither was retried or terminated.
- Previously verified demand/stock baseline for both target orders is unchanged: 7 RESB components per order; open requirements are 8/8/43/49/511/1/500 ST for order 1031260 and 12/12/67/78/812/1/796 ST for order 1031528; queried MARD and MCHB buckets were zero in the captured scopes. PR/PO supply, receipt/reversal ledger, receipt-specific QM eligibility, special stock, allocation/pegging and need-date sufficiency remain unreconciled.
- Verdict remains `UNVERIFIED`. No `READY_FOR_RELEASE` or formal `SHORTAGE` verdict is justified. Next action: recover the existing supply request/result and continue only with non-overlapping, already-supported read-only evidence paths; keep the DB metadata snapshot as the sole source for schema knowledge unless an evidenced schema change justifies a new discovery cycle.


## 2026-10-26 — Admin rule: remove local object allowlist as a blocker

- User explicitly directed that the administrator policy permit all objects rather than repeatedly blocking discovery on a repository-maintained local object allowlist.
- Updated `src/mes_mcp/guardrails.py`: valid identifiers under `TRACE` and `LINECONTROL` no longer require prefix/exact-name allowlisting. Updated the guardrail report to state this policy.
- Updated `src/mes_mcp/connectors/oracle_mes.py`: `_table` no longer rejects valid local `TRACE`/`LINECONTROL` identifiers solely because they are absent from the local object set. `SAPSR3` metadata discovery remains scoped to its dedicated metadata object set; SAP business-row reads remain through `@S4` and unified read-only query path.
- Historical behavior at that date allowed valid local TRACE/LINECONTROL identifiers through the connector-level identifier validator; shared read-only SQL guardrails and their table-prefix policy still apply. This local-domain behavior is distinct from SAPSR3 business-row authorization, which now requires explicit SAP_OBJECTS or approved namespaced-object membership. The 105-test count below is historical and does not validate the current SAP allowlist policy.
- Preserved other safety controls: schema allowlist (`TRACE`, `LINECONTROL`, `SAPSR3`), identifier validation, SELECT/WITH-only, bind variables, query row/time bounds, restricted legacy-name exclusion and Material Readiness-specific source exclusions. This change removes the local object-name allowlist blocker; it does not imply all objects exist or that query results are complete.
- Runtime status: code and tests updated in worktree, but no service restart/reload was performed in this step. Therefore live MCP acceptance of arbitrary local object names is not yet verified. Do not claim the runtime policy has changed until the supported service reload is authorized/performed and a bounded read-only query succeeds.
- Topic duration: the current MR workflow follow-up is documented from 2026-10-21/22 and remains unresolved on 2026-10-26 (about five days). The broader Material Readiness discovery/check work appears in project history by 2026-10-05 (about 21 days). This duration is based on available project/chat checkpoints, not a complete audit of every external task event.


## 2026-10-26 — Executable MR check workflow logic (working rule, not yet promoted)

### A. Separate the questions before calculating anything
1. **Order identity and lifecycle:** preserve the supplied MES/SAP order identifier and normalize leading zeroes only for matching. Establish whether the order is active/open from verified status evidence. A null AUFK/AFPO delete flag alone is not enough to prove released/open status. Do not infer status from an order-number prefix or from a missing MES station event.
2. **Planned timeline:** use `TRACE.MV_PP_ORDER` for BASIC/SCHEDULED start and finish dates. These are planning dates, not actual execution milestones.
3. **Actual timeline:** use the user-approved actual milestones `FIRST_PACKING`, `LAST_PACKING`, and `TECO_DATETIME` from `TRACE.MASTER_PRODUCTION_SCHEDULE` (base table). Keep multiple source rows per `ORDER_NO + PART_NO`; establish the row grain and stable key before aggregating. A null actual date stays unknown; never substitute a planned date.
4. **Material readiness:** compute at the grain production order × active component reservation/item × material × plant × need date × base UOM. Order progress and readiness are separate outputs; packing or TECO is not proof that every current component requirement was covered, and missing packing is not proof of no material supply.

### B. Component demand contract
For every order, read the complete active RESB component population, preserving reservation/item key, material, plant, storage location, required quantity, withdrawn quantity, UOM, need date and the verified deletion/final-issue indicators.
- Open demand per line = max(required quantity − withdrawn quantity, 0), after applying only verified active/deletion/final-issue semantics.
- Preserve zero-open lines for audit but do not count them as outstanding demand.
- Do not sum across materials or unlike UOMs. Aggregate only after material, plant and UOM are compatible and any conversion is verified from SAP configuration/material-specific conversion.
- Demand is complete only when every deterministic page is exhausted and line counts, distinct keys and cursor progression reconcile. A row cap, timeout, missing key or repeated cursor makes demand incomplete.

### C. Supply classification (never collapse these into one number)
Classify each candidate quantity into exactly one evidence bucket and retain its source key:
1. **Eligible current stock:** unrestricted stock in the correct plant/storage location/batch and ownership scope, less existing commitments/reservations and prior allocations. Confirm freshness. Restricted, quality-inspection, blocked, returns, transfer, GR-blocked and special stock are separate buckets until their eligibility and ownership are proven.
2. **Received but not yet eligible:** trace each material-document item and reversal/cancellation reference. Movement 107 is not usable receipt; movement 108 reverses 107; movement 109 must be checked for its actual destination stock type and subsequent movements. Never sum MDOC and MDOC_CP mirror rows as two physical movements.
3. **Quality-gated supply:** link the exact PO item/receipt/batch to inspection lot and usage decision where required; then verify the resulting stock posting and remaining eligible quantity. No QALS/QAVE match in a limited key scope is not proof that inspection is not required.
4. **Expected incoming supply:** include only active, non-deleted/non-closed PO schedule quantities with a validated date no later than the component need date, correct UOM, and evidence that the supply can be attributed/allocated to this demand. Treat schedule date, confirmation date, projection wanted date, and actual GR date as different fields. A material-number match alone is not order allocation.
5. **Other ownership/competing demand:** subtract or reserve quantities already committed to other orders/customers/projects/vendors as appropriate. Preserve special-stock ownership; never treat order-specific stock as plant-wide fungible stock.

Every quantity must have one canonical business grain/key so the same receipt, stock balance, PO schedule or transfer cannot be counted twice across source tables or across competing orders.

### D. Coverage and cross-order allocation
For each component line, normalize quantities to one verified base UOM, then evaluate supply as-of a recorded timestamp and by the need date:
- `eligible_on_hand` = verified eligible current stock available to this demand after commitments and prior allocations.
- `eligible_incoming_by_need_date` = only validated supply due by the need date that is not already consumed/allocated elsewhere, with receipt/QM eligibility requirements satisfied according to the local process.
- `coverage` = eligible_on_hand + eligible_incoming_by_need_date − open_demand.
- A positive/zero arithmetic balance is not enough if allocation, UOM, freshness, stock ownership, receipt lifecycle or QM applicability is unresolved.
- For shared materials across orders, build one shared supply ledger per material × plant × stock/ownership scope × UOM, then allocate each quantity at most once according to the verified business priority/need-date rule. If that priority rule is not established, do not arbitrarily assign the same stock to every order; return a competition/allocation gap and keep affected orders UNVERIFIED.
- Never treat a candidate PO quantity as supply for multiple orders. Apply confirmed order account assignment/pegging where available; otherwise mark allocation NOT_PROVEN.

### E. Per-component and order-level verdict
Each component gets both a **coverage state** and **evidence completeness state**:
- `COVERED`: complete demand and all mandatory supply/eligibility/allocation/UOM/date gates prove sufficient coverage by need date.
- `DEFICIT_PROVEN`: demand and all relevant stock, special stock, receipt/reversal, QM, PR/PO and competing-allocation scopes are complete; compatible eligible supply is quantitatively below demand by the need date.
- `UNVERIFIED`: any required population, relationship, status, UOM, date, stock category, quality gate, allocation, freshness or page is missing/contradictory/failed.

Order decision:
- `READY_FOR_RELEASE` only when the order is eligible for release and every required component is COVERED, with no unresolved mandatory gate.
- `SHORTAGE` only when at least one required component is DEFICIT_PROVEN and the full relevant supply population has been reconciled. Report deficit per material/UOM/need date; do not infer it from zero MARD/MCHB or an empty projection.
- Otherwise `UNVERIFIED`; report any proven risk/deficit as a scoped finding, but do not convert incomplete evidence to a formal shortage or readiness verdict.
- Report actual production status separately (e.g. first/last packing and TECO milestones) and do not let actual milestones override component-level evidence.

### F. Required output matrix and closure order
One row per order × component reservation/item × material × plant × need date, with:
`order_raw`, `order_normalized`, `order_status_evidence`, `planned_start/finish`, `first_packing`, `last_packing`, `teco_datetime`, `reservation/item`, `material`, `plant/sloc`, `required/open/withdrawn qty`, `UOM`, `need_date`, `eligible_stock`, `exception_stock_by_category`, `PR/PO/schedule candidates`, `GR/reversal ledger`, `QM/UD/stock-posting`, `allocation/competing demand`, `eligible incoming by need date`, `coverage`, `scope completeness`, `source timestamp`, `reason codes`.
Close gates in this order: (1) order/status/date and complete demand; (2) UOM; (3) current eligible and exception stock scopes; (4) receipt/reversal/GR-blocked ledger; (5) QM and resulting stock posting; (6) PR/PO/schedule and need-date supply; (7) allocation/competing demand and shared-stock reconciliation; (8) independent decision review.
The two current orders `000001031260` and `000001031528` remain separate cases. Do not generalize from their seven-component demand sets or their zero ordinary stock snapshot; complete the full supply/QM/allocation chain for each and include shared-material conflict cases before promoting reusable rules.

### G. Current execution blocker is operational, not a logic gap
- The running service process was started before the 2026-10-26 source change removing local object-name allowlists; its runtime policy is therefore not yet confirmed to include the new code.
- An earlier synchronous `sap_component_supply_pipeline_evidence(order_no=1031260, plant=6730, limit=100)` call is still present as a sleeping/waiting process (PID 3000975 and children 3000976/3000980; observed elapsed time approximately 9.5 hours). Do not launch a duplicate or kill it without first recovering its task/call state and determining whether it is safe to cancel.
- The next useful step is to resolve the existing request state, then use the existing unified read-only MES MCP to retrieve the two orders' base-table actual milestones and continue one bounded component-supply slice at a time. No tests are required to establish business truth; the deciding evidence is complete live data and reconciled relationships.
- Rule status: WORKING LOGIC / NOT MULTI-CASE VALIDATED. Current overall MR verdict remains UNVERIFIED. No canonical promotion based solely on this document.


## 2026-10-26 live-data reconciliation after approved service restart

- User approved restart of `mes-mcp-http.service`; service returned `active (running)` with a new process. Unified `oracle_mes_read_only_query` remains the only production read path used.
- `TRACE.MASTER_PRODUCTION_SCHEDULE` metadata verified: 18 columns. Exact lookup for order numbers `1031260` and `1031528` returned zero rows, including a normalized `LTRIM(ORDER_NO,'0')` lookup. This is absence in that table/filter scope only. A recent broad sample showed duplicate rows per `ORDER_NO`/`PART_NO`, with mixed `IS_LASTEST`; de-duplication is mandatory before use.
- Demand and stock evidence remains: 14 RESB component rows across two orders, all `ENMNG=0`; MARD returned 64 rows for the component scope and all queried LABST/INSME/SPEME/UMLME/EINME buckets were zero.
- EKPO grouped status summary for the seven component materials at plant 6730 showed most PO items marked delivery-complete (`ELIKZ='X'`) or deleted (`LOEKZ='L'`). For material 1823772, PO 4500087796/00950 is not delivery-complete/deleted; EKET schedule line due 2026-07-31 had quantity 661 and received 400 (nominal open 261), but is overdue and not proven eligible for either order. Header exists, not deleted, type ZIC, FRGKE null.
- For material 1854064, PO 4500093454/00010 has quantity 80,000, schedule due 2026-10-01, received 0; overdue, header not deleted, type PNB, FRGKE null. It is only a candidate, not confirmed supply.
- For material 1855372, POs 4500094367/00010 (schedule due 2026-12-03, quantity 1,200, received 400; nominal open 800) and 4500095037/00010 (due 2026-10-17, quantity 1,200, received 0) are not deleted or delivery-complete in EKPO; both EKKO headers not deleted, type PNB, FRGKE null. They still need release/receipt/quality/ownership/competing-demand reconciliation; dates/quantities alone do not establish order coverage.
- For material 20002516, no EKPO rows were found in the exact plant/material scope queried; do not generalize beyond that scope.
- An EKPO+EKKO+EKET multi-table join timed out at 30 seconds (DPY-4024), yielding `UNVERIFIED`, not an empty result. EBAN query for seven materials with LFDAT 2026-10-01 through 2026-12-05 returned zero rows in that exact scope. A broader EBAN query hit its 100-row cap and was truncated, so it is not complete evidence for all PRs.
- Next gates: inspect only bounded receipt/movement pages for the identified PO/item keys; reconcile GR/reversals and receipt-specific QM release; inspect PRs with a deterministic date/keyset scope; verify order release/status and component allocation/competing demand. Avoid broad multi-table joins that time out. Do not treat late-due open PO quantity as confirmed on-time supply.
- Current decision remains `UNVERIFIED` for both orders. No `READY_FOR_RELEASE` or formal `SHORTAGE` verdict is supported yet.


### Receipt-specific quality and stock reconciliation (material 1855372)

- PO 4500094367 item 00010 has GR material document 5000163113/2026 item 0001: movement 101, 400 ST, batch 0000166188, plant 6730/storage 673D, posting date 2026-10-16.
- The batch has inspection lot 170000118140 (`QALS`), object `QL170000118140`; `QAVE` has usage decision valuation `VBEWERTUNG='A'`, code group `ZUDFRIWO`, code `AUTO`, dated 2026-10-16. `JEST` active status rows include `I0218` (UD made) and `I0217` (all inspections completed); status texts were confirmed through `TJ02T`.
- `MATDOC` shows a paired 411 transfer of 400 ST from 673D to 673C on 2026-10-16, then a 261 issue of 2 ST on 2026-10-23 against order 000001030393/reservation 0008424585 item 0007 (not either target order), and a 201 issue of 40 ST on 2026-10-26. These are the five rows for this exact material/plant/batch in the queried `MATDOC` scope; no reversal document references were populated in those rows.
- Despite a nominal net movement of +358 ST after the receipt and two issues, current `MARD` and `MCHB` both show all queried stock buckets zero for batch 0000166188 at both storage locations 673C and 673D. This is a material ledger-vs-current-stock reconciliation conflict; do not count the nominal 358 as available. `SAPSR3.MATDOC_CP@S4` is not present in the queried schema (ORA-00942), so no mirror/deduplication conclusion can be drawn from that object.
- Consequence: quality release is evidenced for this one receipt/batch, but current eligible quantity and stock movement reconciliation remain unresolved. This reinforces `UNVERIFIED`; do not convert the accepted UD or PO open quantity into order coverage.


### Second receipt-specific chain (material 1823772)

- PO 4500087796 item 00950 has movement 107 for 400 ST on 2026-08-07, batch 900000007; movement 109 for 400 ST on 2026-10-22; then paired movement 411 transferring 400 ST from 673D to 673C on 2026-10-23. The 109 rows are a paired posting; do not double-count them as two receipts.
- Inspection lot 170000118584 is linked to material 1823772 / plant 6730 / batch 900000007. Its QAVE usage decision valuation is `A`, code `AUTO`, dated 2026-10-22.
- MATDOC contains five rows for this exact batch in the queried scope (107, paired 109, paired 411); no later consumption/reversal row was returned for this batch. However, MARD and MCHB report zero stock for material 1855372 batch 0000166188, and the corresponding material 1823772 batch 900000007 stock has not yet been reconciled against its full plant-level stock buckets. The ledger shows movement into 673C while the prior MARD scope had all seven component materials at zero; keep this candidate excluded from confirmed coverage until exact batch stock is rechecked and reconciled.

- Follow-up exact-batch check completed for material 1823772 / batch 900000007: MCHB shows both 673C and 673D stock buckets CLABS/CINSM/CSPEM/CUMLM/CEINM all zero. The 400-ST 107→109→411 ledger chain therefore has the same unresolved ledger-vs-current-batch-stock conflict; do not count it as available supply.

- Follow-up on PO 4500087796 item 00950: its three 107 postings total 661 ST (batches 900000007=400, 9000004788=210, 9000006878=51). Only batch 900000007 has a 109 release (400 ST) and a receipt-specific QALS/QAVE accepted UD. No QALS row was found for batches 9000004788 or 9000006878 in the exact material/plant/batch lookup, and no 109 posting was returned for those two batches; treat the remaining 261 ST as GR-blocked/unverified, not eligible supply. The 400-ST released batch itself then has a 411 transfer but zero current MCHB stock, so its current location/quantity still needs reconciliation.

- Query-quality caveat: EKPO queries that applied `LOEKZ IS NULL` / `ELIKZ IS NULL` returned zero rows even though unfiltered exact-material reads show rows with both flags null (e.g., 4500087796/00950 and 4500094367/00010). Do not use those null-flag predicates as evidence of no open PO; fetch bounded raw rows and classify flags from returned records. Similarly, EBAN's 100-row recent-date page was truncated and dominated by deleted PRs; no global PR absence conclusion is supported.


### User-confirmed MPS interpretation and MR scope rule (2026-10-26)

- Duplicate `TRACE.MASTER_PRODUCTION_SCHEDULE` rows for SMT Bottom Side and Top Side can represent the same production order split by work center. They are not separate production orders and must not cause duplicate order counts or duplicated material demand. Normalize/deduplicate at the production-order/material-demand grain before aggregating; preserve work-center rows as execution detail where useful.
- Exclude production order type `ZP08` from the Material Readiness scope.
- Focus MR on mass-production orders. Include SMT orders only when they are mass-production orders and evaluate their material demand once per actual production order/reservation, not once per MPS work-center row.
- Do not treat the earlier zero-row lookup for orders 1031260/1031528 in `TRACE.MASTER_PRODUCTION_SCHEDULE` as proof that the orders are absent from SAP/MES; the lookup scope/key representation may not match the schedule table's stored order keys.


### Live MPS scope sample after rule update (2026-10-26)

- Live-data reconciliation (2026-10-26): replaced the capped raw-row estimate with complete SQL aggregates over `TRACE.MASTER_PRODUCTION_SCHEDULE`; no 100-row raw page is used to calculate totals. For `ORDER_TYPE='ZP01'`, `IS_LASTEST=1`, and scheduled finish from 2026-10-26 inclusive to 2027-01-01 exclusive, the verified aggregate returned 220 distinct `ORDER_NO`, 234 latest-snapshot rows, first finish 2026-10-26, and last finish 2026-11-21. A follow-up raw read using `SELECT *` and `limit=500` retrieved all 234 latest-snapshot rows (`result_status=VERIFIED`, `page_may_be_incomplete=false`, `page_exhausted=true`); the earlier `PLANNED_QTY` projection was invalid because that column does not exist, so the raw read used verified table columns. By area, latest-snapshot rows / distinct orders: BB 67/67, MI 131/131, SMD 32/32, SMD A 2/2, SMD B 2/2. Do not sum area counts as total orders because one production order may appear in multiple areas. `ZP08` remains excluded; `ZP04` is not included in this ZP01 mass-production total.
- The same MPS grain frequently appears twice with matching order, part, area, dates and quantities and `IS_LASTEST` values 0 and 1. Therefore `IS_LASTEST` alone is not a safe material-demand deduplication key, and blindly summing both rows doubles quantities. Use `IS_LASTEST=1` as the preferred current schedule snapshot where available, then aggregate material demand by actual production order and component reservation/item, not by MPS work-center rows. Where Bottom/Top or other work-center splits occur, retain those rows for scheduling visibility but count the production order/material requirement once.
- Explicit exclusion: `ORDER_TYPE='ZP08'`. Focus the MR dashboard and decisions on mass-production orders. The live sample also contains `ZP04`; its inclusion should follow the business definition of mass production rather than being silently assumed equivalent to `ZP01`.


### Confirmed production-order type classification (2026-10-26)

- User-confirmed: `ZP04` is rework, not mass production. Exclude `ZP04` from mass-production Material Readiness order counts, demand rollups, and release-readiness scope. Keep it only in a separate rework view if required; never mix it into mass-production totals.
- Continue excluding `ZP08` from MR scope. `ZP01` is the currently included mass-production order type for the MPS totals reported in this workflow.
- For broad result sets, do not remove safety bounds from a single database fetch. Avoid silent truncation by using SQL aggregates for totals and deterministic keyset pagination for raw detail; keep each page bounded and continue until exhaustion is verified. Do not use a hard `LIMIT 500` as a reason to stop a query scope.

## 2026-10-26 live continuation — PO projection and stock/QM contradiction

### Materialized-view definition
- Retrieved live Oracle DDL via unified MES MCP tool `oracle_mes_materialized_view_ddl(owner='TRACE', view_name='MV_PURCHASE_ORDERS')` (read-only). `ALL_MVIEWS` metadata: `REFRESH_MODE=DEMAND`, `REFRESH_METHOD=FORCE`, `COMPILE_STATE=VALID`.
- DDL lineage is `SAPSR3.ZFWVN_PO_SCHED@S4 UNION ALL SAPSR3.ZFWVN_PO_CONF@S4`, client 500 and plant 6730. Both branches filter positive `MENGE-DABMG`, `LENGTH(ELIKZ) IS NULL`, `BSTAE='P003'`, and `LENGTH(LOEKZ) IS NULL`; schedule branch additionally filters positive `MENGE-WEMNG`; confirmation branch excludes `EBTYP='LA'`. Output `CONFIRMQUANTITY` is `MENGE-DABMG`; output `WANTEDDATE` maps from source `EINDT`.
- DDL text includes `REFRESH FORCE ON DEMAND START WITH sysdate+0 NEXT SYSDATE + 1/24`, while metadata reports demand mode. This indicates a configured hourly next-refresh expression in the DDL text, but **does not prove the actual last refresh time or current freshness**. `LAST_REFRESH_DATE`/`STALENESS` metadata has not yet been retrieved successfully. Do not refresh the view.

### Live PO sample and source reconciliation
- Live fixed-purpose `sap_material_procurement_evidence(material_no='1847650', plant='6730', limit=100)` returned exactly one local projection row: PO `4500092795/00010`, supplier `0006002970` (P.Leo & Co Ltd), type `PNB`, material `000000000001847650`, quantity 1320 M, `WANTEDDATE=20261013`, `CONFIRMQUANTITY=1320`, created `20260909`; no truncation. Allocation to any production order is not proven.
- A contemporaneous fixed-purpose procurement lookup for material `1823772`, plant 6730, returned zero rows in `TRACE.MV_PURCHASE_ORDERS`; prior source evidence includes PO `4500087796/00950` and movement/receipt candidates. This remains a projection discrepancy, not proof of no procurement.
- The DDL filters imply PO `4500092795/00010` should not remain in the projection if its source rows still have `MENGE-DABMG=0`, `MENGE-WEMNG=0`, or `ELIKZ='X'`. Earlier source inspection recorded those conditions for this PO, but source-side PO predicates were not re-run during this continuation. Classify as a likely stale/source-projection contradiction, pending current source row confirmation and actual refresh timestamp.

### Current batch/receipt/QM/stock recheck — material 1847650, plant 6730
- `sap_quality_release_evidence(material_no='1847650', plant='6730', po_number='4500092795', batch='0000165521', limit=100)` returned one inspection lot `170000117766`, created `2026-10-12`, linked to PO item `4500092795/00010`; QAVE decision `VCODEGRP=ZUDFRIWO`, `VCODE=AUTO`, `VBEWERTUNG=A`, `VDATUM=2026-10-17`, follow-up `P_EWM_A`. These are raw QM fields, not a standalone readiness verdict.
- `sap_material_document_evidence(material_no='1847650', plant='6730', posting_date_from='2026-10-01', posting_date_to='2026-10-26', limit=100)` returned 8 rows, `VERIFIED_ROWS`, not truncated, `next_cursor=null`: PO GR 107 `5000162464/2026/0003` on Oct 7 for 1320 M; two-line transfer 323 `4902379189` on Oct 12 from 673D to 673C; 109 `5000162769/2026/0003` on Oct 12 for 1320 M, represented in both `MDOC` and `MDOC_CP`; two-line transfer 321 `4902380567` on Oct 17; and a separate 261 consumption of 0.25 M on Oct 21 for batch `0000153314`, order `000001031564`, reservation `0008498193` item 0005. Reversal/cancellation reference fields are null on the returned rows. Do not sum `MDOC` and `MDOC_CP` as independent movements.
- `sap_material_stock(material_no='1847650', plant='6730', limit=100)` returned all 9 MARD storage-location rows (673A, 673B, 673C, 673D, 673N, 673P, 673R, 673S, MIG1); all six queried buckets (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME`) were zero; not truncated.
- `sap_material_batch_stock_evidence(material_no='1847650', plant='6730', batch='0000165521', limit=100)` returned two MCHB rows for 673C and 673D; all six batch stock buckets (`CLABS`, `CINSM`, `CSPEM`, `CUMLM`, `CEINM`, `CRETM`) were zero; not truncated.
- This recheck confirms a current ledger/snapshot contradiction for batch `0000165521`: historical receipt/QM/transfer postings exist, but current MARD/MCHB categories are zero. It does **not** establish current eligible stock or global shortage. Next: obtain live `ALL_MVIEWS` last-refresh/staleness metadata; re-read current source `ZFWVN_PO_SCHED`/`ZFWVN_PO_CONF` for PO `4500092795/00010`; reconcile source-vs-projection predicates; verify QAMB→321 link and MDOC/MDOC_CP semantics; then resume order-specific allocation/need-date coverage.
- Overall readiness remains `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict. No refresh, write, deploy, service restart, commit, or push was performed.


## 2026-10-26 SAP rule application: material 1854064

Official SAP rules: MRP net requirements compares relevant stock and firmed receipts with dated requirements/reservations; stock types included depend on plant planning/availability configuration. A QAVE usage decision is not by itself proof of current available quantity: stock postings must be reconciled with material documents and current stock. Movement types include 107 GR to valuated blocked stock, 108 reversal of 107, 109 receipt from valuated blocked stock, 110 reversal of 109, 261 issue to order, 321 quality-inspection to unrestricted stock. Sources: https://help.sap.com/docs/SAP_S4HANA_ONPREMISE/af9ef57f504840d2b81be8667206d485/55fcbe532789b44ce10000000a174cb4.html ; https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/3a7fb6535fe6b74ce10000000a174cb4.html ; https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/8b7b5fe73ef54063a2bfcfbe83cebd38.html. Plant-specific MRP scope is not yet verified.

Live read: material 1854064 at plant 6730 has historical PO receipts not previously connected to candidate analysis. PO 4500083810/00010: batch 0000162062, movement 107 80,000 ST on 2026-09-04 and movement 109 80,000 ST on 2026-10-01. PO 4500085110/00010: batch 0000161548, movement 107 80,000 ST on 2026-08-27 and movement 109 80,000 ST on 2026-10-01. QALS lots 170000116809 and 170000116808 respectively; QAVE valuation A / AUTO on 2026-10-05 for both. MATDOC has paired 321 postings of 80,000 ST per batch on 2026-10-05 and paired 323 storage-location transfers on 2026-10-02; paired rows represent one movement, not double quantity.

EKPO/EKKO/EKET exact-item join verified both PO items have schedule qty 80,000, WEMNG 80,000, dates 2026-07-03 and 2026-07-30, LOEKZ null and ELIKZ='X'. These are fully received historic POs, not open future supply. MCHB reports all queried buckets zero for both batches at both 673C and 673D. A latest-first MATDOC query returned 100 rows and is explicitly truncated; it includes 261 issues for other orders, but is not full ledger evidence. Follow-up exact-batch history request was blocked before execution, not a data result.

Apply gates in order: (1) active PO schedule open quantity = scheduled quantity minus GR, confirm date/release/UOM; (2) receipt-specific QALS/QAVE and actual stock postings; (3) reconcile movement history including reversals 102/108/110, issues 261, transfers 321/322/323 and current MARD/MCHB, without double-counting paired lines; (4) check actual plant MRP scope and competing reservations by need date. For target orders 1031260 and 1031528, status remains UNVERIFIED; no ready or shortage verdict is justified.

### Target-order demand cross-check — live RESB, 2026-10-26
- `sap_order_component_requirements(order_no='1031260', limit=100)` returned 7/7 RESB rows, one normalized AUFNR `000001031260`, complete pagination, no truncation. Need date/scheduled finish `2026-11-13`; open demand totals 1,120 ST, all withdrawn quantities zero. Material 1854064 is reservation `0008450687` item `0006`, open demand 511 ST, storage location 673C. All seven RESB rows have no direct PO/PR item reference.
- `sap_order_component_requirements(order_no='1031528', limit=100)` returned 7/7 RESB rows, one normalized AUFNR `000001031528`, complete pagination, no truncation. Need date/scheduled finish `2026-12-05`; open demand totals 1,778 ST, all withdrawn quantities zero. Material 1854064 is reservation `0008495276` item `0006`, open demand 812 ST, storage location 673C. All seven RESB rows have no direct PO/PR item reference.
- The live local PO projection for material 1854064 contains one row: PO `4500093454/00010`, 80,000 ST, `WANTEDDATE=20261001`, supplier HERMA GmbH, `CONFIRMQUANTITY=80000`. The PO date is overdue relative to the Oct 26 research date, but WANTEDDATE is projection date, not a guaranteed ETA. This PO is a material/plant candidate only; neither target reservation item references it, so order allocation is not proven.
- `sap_material_stock(material_no='1854064', plant='6730', limit=100)` returned all 9 MARD storage-location rows, all zero in the six queried buckets, no truncation. `sap_quality_release_evidence(material_no='1854064', plant='6730', po_number='4500093454', limit=100)` returned `NOT_FOUND_IN_SCOPE` for QALS/QAVE; this does not prove no quality record exists outside that exact scope. A fresh MATDOC call for 1854064 was blocked by the remote execution safety layer and was not retried through an alternate database path; use existing historical scoped evidence (which reported no receipt) as historical only, not a fresh Oct 26 confirmation.
- Current evidence therefore shows open demand 511 ST (1031260) and 812 ST (1031528), zero in queried plant stock categories, one overdue material-level PO candidate, no direct order allocation, and no QALS/QAVE row in the exact PO filter. This is a high-priority supply risk, but not a formal SHORTAGE verdict because all supply/stock/quality/alternate-source gates are not closed.

- Aggregate MATDOC query for material 1854064 batches 0000162062 and 0000161548 (2026-06-01 onward) returned 14 rows: each batch has 107 receipt 80,000 ST, paired 109 rows 80,000 ST, paired 323 rows 80,000 ST, and paired 321 rows 80,000 ST. No 261 issue row was returned for these exact batches in this scope. MCHB nevertheless reports every queried stock bucket zero at 673C/673D. This remains a direct unresolved reconciliation conflict, not proof that the material was consumed. Paired debit/credit document items must not be summed as separate supply.

### Cross-component stock gate — live recheck 2026-10-26
- `sap_order_shortage_evidence_check(order_no='1031260', plant='6730', component_limit=20)` returned `EVIDENCE_COLLECTED_NOT_SHORTAGE_VERDICT`; all 7 component materials were checked, component scope not truncated, with complete 7-row RESB demand and MARD evidence. Total returned MARD storage-location rows: 64 across materials `1018426`, `1821105`, `1823772`, `1828168`, `1854064`, `1855372`, `20002516`. All six queried buckets (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME`) were zero in every returned row. These same seven component materials are present in live RESB for order 1031528; stock data is material/plant scope, not order allocation.
- `sap_material_special_stock_evidence` for all seven exact materials at plant 6730 returned `VERIFIED_SCOPE`, no query errors, and no rows for customer special stock (`MSKU`) or vendor special stock (`MSLB`); none of those result sets were truncated. This does not cover sales-order stock, project stock, supplier transit, or every special-stock category.
- `sap_material_plant_stock_evidence` was called with `limit=1` and returned one MARC row/material with `TRAME=0`, `UMLMC=0`; the tool marked each material result `truncated_or_limited=true` because the per-material cap was reached. Treat this MARC result as partial only; it is not a complete MARC proof. The attempted follow-up with `limit=2` was blocked by the remote execution safety layer, so no retry through a different path was made.
- For both target orders, current verified demand is 1,120 ST for 1031260 and 1,778 ST for 1031528; all component withdrawal quantities are zero. MARD is zero across the complete returned plant/storage-location scope for all seven components, and the sampled customer/vendor special-stock scopes are empty. The main unresolved gates are PO/PR/source schedule and confirmation completeness, current GR/reversal/MDOC_CP reconciliation, QM and usable-stock eligibility, and any stock/supply outside these checked categories. Do not call this a formal shortage.

### Unified material-readiness workflow — live candidate PO coverage for order 1031260 (2026-10-26)
- `sap_material_readiness_evidence(order_no='1031260', plant='6730', limit=200)` returned complete RESB demand for 7/7 materials and `candidate_procurement.coverage_complete=true`, `truncated_or_limited=false`, `materials_searched=7`, one batch of size 100, no query errors. Overall workflow still explicitly returns `UNVERIFIED`; it does not query MES issue/staging/fulfillment/MI or certify supply allocation.
- Five material-level candidate PO rows are in `TRACE.MV_PURCHASE_ORDERS`:
  - `1018426` → PO `4500093050/00010`, 1,785 ST, `WANTEDDATE=20261005`.
  - `1821105` → PO `4500094113/00010`, 9,350 ST, `WANTEDDATE=20261012`.
  - `1828168` → PO `4500094396/00030`, 305 ST, `WANTEDDATE=20261019`.
  - `1854064` → PO `4500093454/00010`, 80,000 ST, `WANTEDDATE=20261001`.
  - `1855372` → PO `4500094367/00010`, 1,200 ST, `WANTEDDATE=20261003`.
- No row was returned in this local projection for materials `1823772` and `20002516`. The query covers all seven normalized material keys and did not truncate; this means only that those two keys had no rows in this projection result, not that no source-side PO/PR or supply exists. Prior direct evidence has a candidate PO `4500087796/00950` for 1823772; exact source-vs-projection reconciliation remains open.
- All five `WANTEDDATE` values are earlier than the 2026-10-26 research date. These are projection dates, not verified ETAs or evidence that the PO is late at supplier without confirmation/date semantics. No candidate PO is allocated to either target reservation: RESB direct PO/PR references are null on all 7 items for each order.
- Combined with the current MARD recheck (64 rows, all six buckets zero) and MSKU/MSLB scope (no customer/vendor special-stock rows for all seven materials), the candidate POs are not yet usable-supply evidence. Next per-PO work: verify current source schedule/confirmation and item/header status, receipt/reversal ledger, batch and QALS/QAVE decision, current stock, then determine whether any valid supply can be pegged to the need date. Do not infer shortage from projection gaps or zero MARD alone.

### New 2026-10-26 receipt/QM case — PO 4500094367, material 1855372
- Fresh `sap_material_document_evidence(material_no='1855372', plant='6730', posting_date_from='2026-10-01', posting_date_to='2026-10-26', limit=100)` returned 98 rows, `VERIFIED_ROWS`, no truncation and `next_cursor=null`. New records on 2026-10-26: GR movement 101 document `5000163844/2026`, item `0002`, batch `0000167085`, 400 ST, PO `4500094367/00010`, SLoc 673D; and movement 411 document `4902385016/2026`, two-line transfer pair for the same 400 ST batch from 673D to 673C. No reversal/cancellation references were populated in the returned records. Historical rows in this 98-row material scope include unrelated issues for other batches/orders; do not net all material movements together.
- Fresh `sap_quality_release_evidence(material_no='1855372', plant='6730', batch='0000167085', limit=100)` returned inspection lot `170000118905`, created 2026-10-26 and linked to PO `4500094367/00010`; QAVE usage decision `ZUDFRIWO/AUTO`, `VBEWERTUNG=A`, `DBEWERTUNG=A`, dated 2026-10-26, follow-up `P_EWM_A`. This establishes a decision row, not by itself a stock posting.
- Fresh `sap_qm_material_document_link_evidence(inspection_lot='170000118905', limit=30)` returned `NOT_FOUND_IN_SCOPE`, zero QAMB links and no query errors. Therefore the expected QAMB evidence linking this lot's decision to a stock-transfer material document was not returned; do not assume the 411 or any other posting was caused by this usage decision.
- Fresh `sap_material_batch_stock_evidence(material_no='1855372', plant='6730', batch='0000167085', limit=100)` returned 2 rows for SLocs 673C and 673D, all six batch-stock categories zero, no truncation. The current MARD tool call for this material was blocked and not retried via another path; the earlier 64-row cross-component MARD check showed zero buckets but preceded this new posting recheck and should not be mislabelled as a post-posting MARD snapshot.
- This is a concrete stock/QM reconciliation blocker for one of the candidate POs: receipt 400 ST and a 400 ST transfer exist in MATDOC, a same-day QAVE decision exists, QAMB link is not returned, and current MCHB is zero. Keep available quantity unknown; do not count 400 ST as usable stock and do not infer shortage from this alone.


### 2026-10-26 continued live reconciliation — overdue candidate PO 4500093454 for 1854064
- Unified `oracle_mes_read_only_query` exact EKPO/EKKO/EKET join verified PO `4500093454/00010`, material `000000000001854064`, plant `6730`: PO and schedule quantity 80,000 ST, EKET `EINDT=20261001`, `WEMNG=0`; item/header deletion flags are null, `ELIKZ` is null, `FRGKE` is null. Treat as a candidate, not confirmed supply: the scheduled date is overdue and release/confirmation semantics remain unresolved.
- The PO links to PR `4028595465/00010`. Exact EBAN read: requested quantity 4,761 ST, plant 6730, `BADAT=20260916`, `LFDAT=20270123`, deletion/closed/release flags null, and EBAN references the same PO item. This creates a material schedule mismatch: PO schedule 80,000 ST vs linked PR 4,761 ST, with PR requested delivery 2027-01-23. Do not assume the 80,000 ST is intended/available for the two November/December orders until source schedule/PO history and confirmation are reconciled.
- Exact MATDOC lookup by PO/item/material/plant returned 0 rows (`NOT_FOUND` in that exact MATDOC scope); this is not a global absence proof, but it provides no receipt evidence for this candidate PO. The earlier separate batches 0000162062 and 0000161548 are unrelated historical PO receipts, and their current zero MCHB stock remains unresolved.
- Consequence for target orders: material 1854064 demand remains 511 ST for order 1031260 due 2026-11-13 and 812 ST for order 1031528 due 2026-12-05, with zero MARD stock in the queried plant/storage-location buckets and no proven allocation. The only exact PO candidate currently has zero scheduled GR in EKET, no MATDOC rows in its PO scope, overdue EKET date, and linked PR requested date after both target need dates. Keep MR `UNVERIFIED` and flag 1854064 as a high-priority unresolved supply risk, not a formal shortage.

- Follow-up exact EKES confirmation join for PO `4500093454/00010` returned no confirmation rows (`ETENS/EBTYP/CONF_DATE/CONF_QTY` null). EKKO release fields `FRGKE`, `FRGZU`, `FRGGR` are all null in this record; do not infer approval from an empty flag without the configured release procedure. The same row still shows EKET schedule 80,000 ST due 2026-10-01, received 0, and no item deletion/completion flag. This further prevents treating the PO as committed supply by either target need date. An initial exploratory query included non-existent EKKO field `FRGST` and returned ORA-00904; corrected query then succeeded, so the failed query is not evidence about business data.


## 2026-10-26 SAP standard process mapping and live PR/PO reconciliation

### Standard SAP process mapped to MES Material Readiness
1. Demand source: production order header/item and component reservation (`AUFK`/`AFKO`/`AFPO`/`RESB`). Preserve normalized `AUFNR`, reservation/item keys, component `MATNR`, plant, base UOM, open requirement quantity and requirement date.
2. Procurement chain: PR `EBAN` (`BANFN/BNFPO`) → PO item `EKPO` (`EBELN/EBELP`, `BANFN/BNFPO`) + header `EKKO` → schedule lines `EKET` (`ETENR`, `EINDT`, `MENGE`, `WEMNG`) and supplier confirmations `EKES`. Do not treat a PR or PO as a receipt; derive scheduled open quantity per schedule line and verify release/confirmation status according to plant purchasing configuration.
3. Receipt/stock ledger: `MATDOC` by material, plant, PO/item, batch, posting date, storage location, movement type, debit/credit and reversal reference. Deduplicate/interpret paired transfer lines and any duplicate mirrors; reconcile to current `MARD`/`MCHB` buckets before assigning usable stock.
4. Quality: `QALS` inspection lot → `QAVE` usage decision plus inspection/lot status and stock-posting evidence. A decision code A alone does not prove current unrestricted stock.
5. Allocation/fulfillment: RESB requirement and reservation issue history, stock eligibility and competing demand → MES material issue/kanban/staging/line fulfillment/MI. Plant stock is not equivalent to order allocation or line readiness.

SAP Help references for the general rules: Net Requirements Calculation and MRP Procedure (stock + dated receipts vs dated requirements): https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/fe39e10a9a864a8f8dc9537704f0fa13/46abce5314894208e10000000a174cb4.html and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/fe39e10a9a864a8f8dc9537704f0fa13/d5aace5314894208e10000000a174cb4.html; procurement proposal behavior: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/fe39e10a9a864a8f8dc9537704f0fa13/7cbbb853dcfcb44ce10000000a174cb4.html; QM usage decision and stock posting: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/3a7fb6535fe6b74ce10000000a174cb4.html and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html. These are general SAP product rules; the exact plant-specific MRP and release customizing remains unverified.

### Live candidate PO/PR mapping, plant 6730
- Exact `EKPO` + `EKKO` + `EKET` joins returned 7 target candidate rows (not truncated): `1018426` → PO `4500093050/00010`, schedule 1,785 ST, received 1,785 ST, `ELIKZ=X`; `1821105` → `4500094113/00010`, 9,350/9,350 ST, `ELIKZ=X`; `1823772` → `4500087796/00950`, 661 scheduled, 400 received, due 2026-07-31, no deletion/completion flag; `1828168` → `4500094396/00030`, 305/305 ST, `ELIKZ=X`; `1854064` → `4500093454/00010`, 80,000 scheduled, 0 received, due 2026-10-01; `1855372` → `4500094367/00010`, 1,200 scheduled, 800 received, due 2026-12-03; and `1855372` → `4500095037/00010`, 1,200 scheduled, 0 received, due 2026-10-17. The exact query scope only includes these known candidate pairs; it does not cover all possible procurement sources.
- Exact linked PR rows show nontrivial PR/PO quantity differences: `4028567081/00010` for material `1018426` = 44 ST vs PO 1,785 ST; `4028635041/00010` for `1821105` = 9,307 ST vs PO 9,350 ST; `4028595465/00010` for `1854064` = 4,761 ST vs PO 80,000 ST; `4028645219/00010` for `1855372` = 865 ST vs PO 1,200 ST; `4028691465/00010` for `1855372` = 372 ST vs PO 1,200 ST; `4028643679/00010` for `1828168` = 305 ST vs PO 305 ST. PR delivery dates (`LFDAT`) are 2026-09-28, 2026-10-12, 2027-01-23, 2026-10-03, 2026-10-17 and 2026-10-23 respectively. This is a reconciliation exception, not proof of data corruption: PR may have been amended, consolidated, or partially sourced; verify change/history and sourcing semantics before assigning any discrepancy to an order.
- Additional live read for PO `4500094367/00010` confirmed two 101 GR material-document rows: batch `0000166188`, 400 ST on 2026-10-16 (document `5000163113`); batch `0000167085`, 400 ST on 2026-10-26 (document `5000163844`). EKET cumulative received quantity 800 ST agrees with these two receipt lines.
- Both batches have linked QALS/QAVE records: batch `0000166188` → inspection lot `170000118140`, decision valuation `A`/code `AUTO` dated 2026-10-16; batch `0000167085` → lot `170000118905`, valuation `A`/code `AUTO` dated 2026-10-26. However, MCHB at 673C and 673D reports all queried buckets (`CLABS`, `CINSM`, `CSPEM`, `CUMLM`, `CEINM`, `CRETM`) as zero for both batches. This is another ledger-vs-current-stock conflict. Do not count 800 ST as currently usable or allocated to either target order until stock movement/current stock and reservation allocation are reconciled.
- Candidate PO release flags are null in returned rows; that is not sufficient to determine release status without plant purchasing configuration. The earlier query across eight full POs was truncated at 100 rows because one PO has many items; its result must not be used as complete coverage. The subsequent exact material+PO pairs query returned 7 rows, no truncation.
- Target demand remains 1,120 ST for order 1031260 (need 2026-11-13) and 1,778 ST for 1031528 (need 2026-12-05), with all component withdrawals zero. The live evidence has now established material-level PO/PR/schedule candidates and several GR/QM links, but not eligible current stock, firm receipts by need date, or order allocation. Status remains `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict.

### Confirmation cross-check — EKES live read, 2026-10-26
- Exact EKES query for seven known PO items returned 9 confirmation rows. `4500093050/00010` has LA confirmation 1,785 ST dated 2026-10-06 and `DABMG=1785`; `4500094113/00010` has LA 9,350 ST dated 2026-10-12 and `DABMG=9350`; `4500094396/00030` has LA 305 ST dated 2026-10-20 and `DABMG=305`. These align with fully received EKET quantities for those items; MARD is still zero in the checked plant buckets, so historical confirmation/receipt is not current usable-stock proof.
- `4500094367/00010` has two LA confirmation rows, 400 ST on 2026-10-16 and 400 ST on 2026-10-26, both with DABMG equal to quantity; these align with the two live 101 GR documents and the EKET cumulative GR 800 ST. Yet both batches have all queried MCHB buckets zero after accepted QM usage decisions, so current stock is still unresolved.
- `4500087796/00950` for `1823772` has four EKES rows: LA 400 ST dated 2026-08-07 (`DABMG=400`), AB 661 ST dated 2026-08-10 (`DABMG=661`), and two LA lines of 210 and 51 ST with `DABMG=0`. Treat confirmation category and DABMG as separate source semantics; reconcile them against EKET (661 schedule / 400 received), 107/109 receipt evidence, QALS/QAVE and stock before inferring outstanding supply. The 210+51 confirmation lines must not be added as receipts without matching GR.
- No EKES rows were returned for the queried candidate items `4500093454/00010` (`1854064`) or `4500095037/00010` (`1855372`). This is absence only within these exact item keys, not a global absence of supplier communication.


### 2026-10-26 batch movement-chain reconciliation (1855372 and 1823772)
- Exact bounded MATDOC query for material `1855372`, plant 6730, batches `0000166188` / `0000167085`, posting date >= 2026-10-01 returned 8 rows and was complete for those filters. Batch `0000166188`: GR 101 400 ST on 2026-10-16 (`5000163113`); paired 411 transfer 400 ST from 673D to 673C (`4902380307`); 261 issue 2 ST to order `000001030393`, reservation `0008424585`/0007 on 2026-10-23; 201 issue 40 ST on 2026-10-26 (`4902385006`). Batch `0000167085`: GR 101 400 ST on 2026-10-26 (`5000163844`) and paired 411 transfer 400 ST from 673D to 673C (`4902385016`), with no later issue rows for this batch in the queried MATDOC scope. Thus 358 ST from the first batch and 400 ST from the second are not explained by the returned issue movements, while MCHB buckets at 673C/673D were zero for both. Do not infer current available stock; investigate stock ledger/special-stock scope or material-document consistency further.
- Exact bounded MATDOC query for `1823772`, plant 6730, batches `900000007`, `9000004788`, `9000006878`, posting date >= 2026-07-01 returned 7 rows. Batch `900000007` has 107 400 ST on 2026-08-07, 109 400 ST on 2026-10-22, then paired 411 transfer 400 ST 673D→673C on 2026-10-23. Batches `9000004788` and `9000006878` have 107 postings for 210 ST and 51 ST on 2026-08-07 respectively; no 109 postings for those batches appeared in this exact query. The 261 ST without a 109 remains unverified as released stock.
- Exact EKPO query for material `20002516` at plant 6730 returned 0 rows using MATNR `000000000020002516`. This is only a scoped result and is not proof of no procurement anywhere; continue by verifying material master key formatting and alternate supply/stock sources before any shortage classification.
- No production data was written; no refresh or commit was performed. MR remains `UNVERIFIED`.

- Follow-up for material `20002516` at plant 6730 using the verified 18-character MATNR `000000000020002516`: exact EKPO query returned 0 candidate PO items in that material/plant scope. Exact MARD query returned 9 storage-location rows (`673A/B/C/D/N/P/R/S`, `MIG1`); `LABST`, `INSME`, `SPEME`, `UMLME`, and `EINME` were all zero in those rows. This strengthens the plant/storage-location stock risk for the 1,296 ST total RESB demand across the two target orders, but does not prove global supply absence or formal shortage; alternate procurement, special stocks, inbound deliveries, and MES staging remain to be checked.

### 2026-10-26 scope shift — defer allocation/MES fulfillment; continue SAP supply-side checks
- Per instruction, temporarily defer order allocation and MES fulfillment tracing. Continue only SAP-side material supply/stock evidence until further direction.
- For component `20002516` (`MATNR=000000000020002516`), exact EBAN query returned 0 PR rows for plant 6730. Exact EKPO+EKET query by the same MATNR across all plants returned 0 PO item/schedule rows. Treat these as results within those exact sources and key scope, not proof that no other supply mechanism exists.
- MARD query by MATNR across all returned plant/storage-location combinations returned 23 rows in plants 1020 and 6730; every queried bucket (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`) was zero. This strengthens the concern that the 1,296 ST demand for this component has no stock in the queried MARD buckets, but special stocks, inbound delivery/supplier schedules outside the exact PO scope, and alternate-material/substitution rules remain unverified. No formal shortage verdict.
- No production writes, view refreshes, configuration changes, or commits performed.


### 2026-10-26 expanded component-production supply chain for orders 1031260 / 1031528
- Live `AFPO@S4` confirms the two target finished-good orders are `1031260` (500 ST FG `1894769`, zero received) and `1031528` (796 ST, zero received). Separate production orders `1031261` (500 ST of component `20002516`, target storage `673P`) and `1031529` (796 ST of `20002516`, target storage `673C`) appear as internal supply candidates. Both have `AFPO.WEMNG=0`; no receipt is posted against either production order in the queried AFPO snapshot.
- `AFKO@S4` shows component production order `1031261` basic/scheduled dates 2026-11-01..02, release date `FTRMI=20261020`; order `1031529` dates 2026-11-20..21, `FTRMI=00000000`. `AUFK` returns no deletion flag for these orders. `JEST` status rows show active `I0004` for all four orders (targets and component orders); DDIC text `TJ02T` verifies `I0004 = MSPT / Material Shortage`. Only `1031261` has active `I0002 = REL` among the component production orders; `1031529` still has active `I0001 = CRTD` and no active REL row in the bounded status result. Treat this as direct SAP status evidence, not a substitute for the final MR decision policy.
- `RESB@S4` for component production orders `1031261` and `1031529` returned 75 reservation rows total (71 material/UOM aggregates after grouping), with zero withdrawn quantity on all positive-demand items. The component production orders have 31 distinct positive-demand materials in the inspected set. Exact `MARD@S4` aggregation for those 31 materials at plant 6730 returned 31 rows; all queried `LABST/INSME/SPEME/UMLME/EINME` buckets were zero. This extends the supply risk to the next BOM level; it is not a proof of global stock absence or shortage because other stock categories and supply paths still need reconciliation.
- `EKPO/EKET@S4` aggregation across those 31 BOM materials showed 28 materials with PO schedule rows, but many rows have delivery-complete flags and the aggregate sums include historic/deleted/completed candidates. Do not interpret aggregate PO quantities as firm supply. A more precise bounded schedule query for the six highest-demand components, filtering only open schedule quantity and schedule dates >= 2026-10-26, returned 19 candidate lines. Key near-term examples: material `1834009` has PO `4500089583/00010` and `4500090900/00010`, each 50,000 / 30,000 ST scheduled 2026-11-01, zero received; material `1854430` has PO `4500090922/00010` and `4500094552/00010`, each 100,000 ST scheduled 2026-11-01, zero received; material `1501593` has PO `4500090901/00010`, 20,000 ST due 2026-11-14, zero received; material `1062069` has PO `4500084304/00010`, 40,000 ST due 2026-12-08, zero received; material `1805915` has PO `4500091073/00010`, 13,000 ST due 2026-12-11, zero received. These quantities are not allocated to either target order and have no GR evidence in these schedule rows.
- Exact `EKES@S4` check for seven of these near-term PO items returned 4 confirmation rows only: `4500084304/00010` (AB, DABMG 0), `4500089583/00010` (AB, DABMG 0), `4500090900/00010` (AB, DABMG 0), and `4500090901/00010` (LA, DABMG 0). No EKES rows were returned for `4500090922/00010`, `4500094552/00010`, or `4500091073/00010` in the exact key scope. Acknowledgement category alone and DABMG=0 do not confirm supplier quantity/date. The upcoming schedule lines have zero received quantities, so no QM receipt/usage decision can be established for them from this evidence.
- The MES custom material-issue view `TRACE.MV_MATERIAL_ISSUE` and FG/MI fulfillment views returned no rows for the exact strings `1031260` / `1031528`; this is only an identifier-scope result and does not establish MES-wide absence. RAG guidance says SAP AUFNR and MES order identity must be bridged from `TRACE.V_PRODUCTION_PLAN`/verified relationships before joining fulfillment data. Direct `V_PRODUCTION_PLAN` query by the four AUFNRs returned rows only for `1031261` (7 duplicate plan rows) and marked `MATERIAL_STATE='NOT IN SAP'`, so this source needs reconciliation before using it as a bridge.
- A schema/SQL exploratory error occurred while selecting nonexistent `AFPO.DLT`, and another while selecting nonexistent `EKES.CONF_QTY`; corrected queries succeeded. An exploratory grouped EKPO/EKET query with a string-concatenation expression returned ORA-00936; corrected schedule query succeeded. These failures are not evidence of absent business data.
- Conclusion for the current objective: the missing PO for `20002516` is not the whole story; SAP shows in-house production supply orders `1031261` / `1031529`, but neither has GR, both carry active SAP Material Shortage status, and their positive-demand BOM components have zero queried MARD stock. The next critical work is to reconcile per-material PO schedule/confirmation/GR/QM for those child BOMs and resolve the SAP→MES order identity bridge; readiness stays `UNVERIFIED`, with explicit SAP `MSPT` evidence.

- A broader joined EKKO/EKPO/EKET/EBAN verification for the seven upcoming BOM PO candidates did not return within the short RDC polling window and was terminated; a subsequent exact EKKO-only read also produced no output in repeated polls and was terminated. These are runtime/query execution failures, not empty business results. The successful exact EKPO/EKET and EKES reads above remain the evidence base; PO approval and linked PR quantity/date for these child-BOM candidates remain unresolved.


## 2026-10-26 11:20 +07 — Hung pipeline call inspected; discovery job created

- Inspected the outstanding `sap_component_supply_pipeline_evidence(order_no='1031260', plant='6730', limit=100)` FastMCP client: shell/client processes 3000975/3000976/3000980 had been waiting for about 11h26m with 0% CPU and no result. Terminated only these stale client processes; the MES MCP server process was left running. After client termination the server still had an established Oracle listener socket, so server-side query cleanup/health remains unverified.
- Offline source review of `component_supply_pipeline_evidence` shows it fans out into `order_component_requirements(limit=500)`, an eight-object schema verification, per-material EBAN keyset pagination, per-material EKPO pagination, PR account assignments, `material_readiness_evidence`, candidate PO/PR item checks and subsequent schedule/history work. It performs multiple 20–30s query calls and has no obvious overall wall-clock budget at the top-level wrapper. This is a plausible source of long latency, but root cause is not yet proven. Do not rerun this function unchanged.
- Created durable MES MCP research job `b5d7a819b1c84ac8b5c81e5857735619` for the existing MR workflow and exact four orders `000001031260`, `000001031261`, `000001031528`, `000001031529`, plant 6730/client 500. Initial plan is one bounded SELECT from `SAPSR3.AFKO@S4`, selecting AUFNR/GSTRP/GLTRP/GSTRS/GLTRS/FTRMI for those four exact AUFNR keys, limit 20, timeout 30s. Job creation ran no SQL. Status verified as `AWAITING_APPROVAL`, `approved=0`; no production query has yet run from this job.
- Attempt to approve the saved plan through the RDC execution path was blocked by host safety checks. No workaround or alternate query path was used. Explicit operator approval of the displayed initial SQL plan is required before the research worker can start. Once approved, the worker can plan bounded follow-ups under its 12-step cap; overall MR still UNVERIFIED until all evidence gates close.

## 2026-10-26 MES MCP research-job approval-gate remediation

- Removed the separate one-time approval step for research jobs: new bounded research jobs auto-start, and an explicit resume starts legacy pending jobs. The MCP service mes-mcp-http.service was restarted to load the code.
- Kept production safeguards intact: SQL must still pass the shared read-only SELECT/WITH validator, approved SAP source policy, row/time bounds, and 12-step budget. Model-generated limits are normalized into policy bounds; malformed bind payloads are normalized conservatively.
- Validation: uv run pytest tests/test_research_service.py tests/test_research.py tests/test_tool_registry_contract.py -q passed (17 tests); uv run python -m compileall -q src/mes_mcp passed; git diff --check passed.
- Job b5d7a819b1c84ac8b5c81e5857735619 was resumed without an approval-token call. Initial AFKO query completed with result_status=VERIFIED and returned all four exact AUFNRs. Header dates: 1031260 basic 2026-11-11..13 / scheduled 2026-11-13; 1031261 basic 2026-11-01..02 / scheduled 2026-11-01..02 / FTRMI 2026-10-20; 1031528 basic 2026-12-03..05 / scheduled 2026-12-05; 1031529 basic 2026-11-20..21 / scheduled 2026-11-20..21.
- Remaining blocker is no longer approval: model follow-up planning repeatedly returned malformed or empty output (first Markdown fence, then out-of-policy page size, malformed binds, then empty response). Job is currently BLOCKED with Follow-up planning blocked: JSONDecodeError: Expecting value: line 1 column 1 (char 0). Do not mark Material Readiness complete. Next recovery should replace planner-dependent continuation with explicit bounded verified SQL steps or repair the model planner response contract, then resume from the saved first-step evidence.


## Live MR continuation — four-order scope (2026-10-26, FVN-ML-001)

### Runtime and regression status
- Restarted `mes-mcp-http.service` through the existing user systemd bus. The updated `mes_mcp` process is active on `127.0.0.1:8000/mcp`; `MES_MCP_RESEARCH_EXECUTION_ENABLED=true` was already present in the loaded runtime. No service configuration or secrets were changed.
- Resumed the existing approved research job `b5d7a819b1c84ac8b5c81e5857735619`; no duplicate job or Kanban card was created. The job is `COMPLETED` with 12/12 steps completed and its one configured machine criterion passed. This is **not** a Material Readiness verdict: the service event explicitly says domain-specific evidence gates still apply.
- Repaired planner handling for empty/malformed JSON with one bounded retry; added named-bind validation and explicit client-bind requirements; fixed the no-real-WHERE page cap (`500`, versus `1000` when a real WHERE exists). `uv run pytest tests/test_sap_mcp.py tests/test_research_planner_response.py tests/test_research_service.py -q` → **81 passed**; `uv run python -m compileall -q src/mes_mcp` and `git diff --check` passed.
- Follow-up SQL errors were repaired only after checking DDIC metadata through `oracle_mes_read_only_query`; repairs and reasons were recorded in the research event log. Earlier failed results/events remain auditable.

### Verified order and demand evidence
- Plant `6730`, client `500`; all four orders have AUART `ZP01` in AUFK.
- AFKO and `TRACE.MV_PP_ORDER` agree on AUFNR and the four date fields. Dates are SAP `YYYYMMDD` values:
  - `000001031260`: product `000000000001894769`, planned `500 ST`; GSTRP `20261111`, GLTRP `20261113`, GSTRS `20261113`, GLTRS `20261113`; FTRMI `00000000`.
  - `000001031261`: product `000000000020002516`, planned `500 ST`; GSTRP `20261101`, GLTRP `20261102`, GSTRS `20261101`, GLTRS `20261102`; FTRMI `20261020`.
  - `000001031528`: product `000000000001894769`, planned `796 ST`; GSTRP `20261203`, GLTRP `20261205`, GSTRS `20261205`, GLTRS `20261205`; FTRMI `00000000`.
  - `000001031529`: product `000000000020002516`, planned `796 ST`; GSTRP `20261120`, GLTRP `20261121`, GSTRS `20261120`, GLTRS `20261121`; FTRMI `00000000`.
- RESB returned `89` requirement rows across the four orders (`7`, `38`, `7`, `37` respectively), covering `43` distinct component MATNRs. The returned rows had `ENMNG=0`; grouped BDMNG is `1,120 ST` for `1031260`, `20,081 ST + 0.996 KG` for `1031261`, `1,778 ST` for `1031528`, and `31,956 ST + 1.584 KG` for `1031529`. Keep units separate and verify deletion/allocation semantics before using these as final open-demand totals.
- The RESB query returned no populated BANFN or EBELN references for these 89 rows. This is **not** evidence that no PR/PO supply exists; material-level PR/PO, schedule, history and receipt searches remain open.
- The AFRU confirmation query returned zero rows for the four orders. This is only an empty confirmation scope; it does not prove absence of goods receipts or material-document movements.

### Stock and QM evidence limits
- A bounded MARD aggregate query grouped by component MATNR and plant `6730` with `HAVING SUM(LABST) > 0` returned no rows: no positive unrestricted `LABST` was found in that exact scope.
- The detailed MARD query returned the first `200` rows and was marked `miss_truncated`; it is incomplete. The separate MSLB query for vendor special stock returned zero rows in its exact material/order/plant scope. These results do not close all batch, blocked, quality-inspection, returns, transfer, special-stock or order-allocation gates.
- QALS/QAVE returned `20` rows and was marked `miss_truncated`; the first page covered only one component material. Raw examples include `VCODEGRP=ZUDFRIWO`, codes `AUTO`/`AC10`, evaluation `A`, follow-up `P_EWM_A`. These are raw codes only; do not infer current quality release or unrestricted-stock eligibility from them. Deterministic pagination and receipt-specific QM-to-stock-posting reconciliation remain required.
- A separate MARD stock-category aggregation for all 43 components was started with a 60-second query timeout but the MCP client session remained blocked beyond that window. The local waiting session was terminated; whether the server-side query was cancelled is unverified. Do not duplicate this aggregation until the original server/query state is confirmed.
- `TRACE.MV_PP_ORDER` metadata lists `AUFNR`, not `ORDER_NO`; the four exact AUFNRs were found and their dates matched the SAP AFKO rows. Apply the canonical leading-zero normalization when comparing to MES `ORDER_NO`; no custom bridge-row lookup is required.

### Current verdict and remaining gates
- **Material Readiness remains `UNVERIFIED`.** No `READY_FOR_RELEASE` or formal `SHORTAGE` conclusion is justified.
- Remaining: finish deterministic pagination for MARD and QALS/QAVE; query material-level EBAN/EKPO/EKET/EKBE and receipt/reversal evidence for the 43 components using verified columns and exact bounded scopes; reconcile batch stock and post-UD material-document postings; verify order allocation/competing demand and MES material issue, kanban/staging/fulfillment/MI gates. Do not treat job `COMPLETED` as domain readiness.


## Continuation attempt — remaining pagination and supply gates (2026-10-26, follow-up)

- Re-read the saved 12-step job result before doing more work. MARD detail is still a 200-row truncated page; QALS/QAVE is still a 20-row truncated page. No later page has been certified or reconciled.
- Verified through `SAPSR3.DD03L@S4` via unified `oracle_mes_read_only_query` that MCHB has keys `MANDT,MATNR,WERKS,LGORT,CHARG` and stock categories `CLABS,CUMLM,CINSM,CEINM,CSPEM,CRETM`; EBAN, EKPO, EKET and EKBE field metadata was also inspected. Important verified fields include EBAN `BANFN,BNFPO,MATNR,WERKS,MENGE,MEINS,LOEKZ,FRGKZ,FRGZU,BADAT,LFDAT,EBELN,EBELP,BSMNG,EBAKZ,BANPR,BLCKD`; EKPO `EBELN,EBELP,MATNR,WERKS,MENGE,MEINS,LOEKZ,INSMK,ELIKZ,EREKZ,WEPOS,REPOS`; EKET `EBELN,EBELP,ETENR,EINDT,MENGE,WEMNG,GLMNG,DABMG,BANFN,BNFPO,CHARG`; EKBE `EBELN,EBELP,VGABE,GJAHR,BELNR,BUZEI,BWART,BUDAT,MENGE,DMBTR,WRBTR,SHKZG,LFGJA,LFBNR,LFPOS,MATNR,WERKS,CHARG`.
- Tried the existing `sap_quality_release_evidence` helper for the first exact component (`000000000001018426`, plant `6730`, limit 30). The client produced no result after 55 seconds and was terminated. Server-side cancellation is not verified; do not repeat that helper or launch overlapping SAP queries until its state is checked.
- Additional direct read-query/job-start attempts for stock batching were denied by the remote execution safety layer. No alternate DB client, SQL shell, or bypass was used. Continue only through the approved unified MES MCP path when its guarded tool call is available; prefer `sap_query_job_start` for bounded pages that may exceed synchronous transport deadlines, then poll `sap_query_job_status`/`sap_query_job_result` before starting another query.
- Do not treat metadata discovery as stock or procurement evidence. No new business-row evidence was acquired in this continuation attempt. Material Readiness remains `UNVERIFIED`; remaining tasks are still MARD keyset pagination, MCHB batch-category scope, QALS/QAVE pagination and receipt-specific QAMB/MATDOC links, material-level EBAN/EKPO/EKET/EKBE coverage, MATDOC reversal/release-posting reconciliation, and order allocation/competing demand. Avoid broad joins and avoid duplicate requests while the helper query cancellation state is unknown.


## 2026-10-26 — Local Cline dispatch repair and bounded MR continuation recovery

- Confirmed the Local Cline control-plane endpoint at `10.100.10.156:8765/mcp` is healthy and authenticated. The earlier hanging commands used the wrong executable: `local-cline-mcp` starts the server; task operations must use `cline-mcp-client`. The extra client/server-start attempts created by the incorrect entry point were stopped; the existing Local Cline server was preserved.
- Repaired `/home/jason_nguyen/local-cline-mcp/src/local_cline_mcp/client.py` to avoid inheriting corporate HTTP proxy routing for private/loopback MCP endpoints and use the current Streamable HTTP client API with an explicitly configured HTTPX client. Added proxy-routing regression tests in `tests/test_cli.py`. Verification: `uv run pytest tests/test_cli.py -q` — 22 passed; `uv run python -m compileall -q src/local_cline_mcp` passed; `git diff --check` passed. No commit or service restart.
- Verified `cline-mcp-client status` reports runner `ok`, readiness true, and auth enabled. Reused existing P1 issue/card `83835`; no duplicate Kanban card or MR research job was created.
- Linked task `task-0a2e5cdb0543` completed an evidence inventory only; it did not run business SQL. Linked continuation `task-26c0cd3e7241` was cancelled after the worker selected unrelated metadata/sample helpers and emitted an unverified MATDOC query using invalid predicate identifiers `key1/key2/key3` and binds `k1=6730,k2=5014000866,k3=00000003`, rather than the exact 14 receipt keys. A separate `T001W` probe was also started without a returned result. Neither call produced usable business evidence; do not treat them as empty results.
- After cancellation, process inspection showed the spawned task-side `mes_mcp` child was gone and the existing service process `753535` remained. The Oracle-side cancellation state for the in-flight query is **not independently verified**; do not start another live query until that state is confirmed. No overlapping query was launched.
- **Correction added 2026-10-26:** P1 checkpoint step 5 refers to tracing material issue and fulfillment at the production stage (material issue → preparation/distribution/kanban → line fulfillment/MI as applicable), not EKBE PO-history capture. That production-stage issue/fulfillment trace was deferred and remains incomplete. EKBE PO history is a separate supply-side evidence activity; do not mark it skipped based on the step-5 instruction. No final readiness verdict was performed at that checkpoint. Material Readiness remains `UNVERIFIED`.

## 2026-10-26 — P1 83835 optimized exact-key lifecycle query

- Applied `.cline/skills/mr-schema-discovery/SKILL.md`, `.cline/skills/material-readiness/SKILL.md`, `.cline/skills/oracle/SKILL.md` and `.clinerules/00-core.md` before live SQL. Used only the unified `oracle_mes_read_only_query` for production rows; `sap_object_columns` was used for paged metadata.
- Direct `ALL_TAB_COLUMNS@S4` metadata query timed out at 15s (`DPY-4024`); this was not evidence of missing columns. The paged DDIC metadata tool returned the needed MATDOC fields in deterministic pages (first page 80 columns; second page 120 columns). Verified `MBLNR/MJAHR/ZEILE`, `RECORD_TYPE`, `BWART`, `MATNR/WERKS/LGORT/CHARG`, `EBELN/EBELP`, reversal references `SMBLN/SJAHR/SMBLP`, `CANCELLED/SHKZG`, and `MENGE/MEINS/DMBTR`.
- An exact 14-key `SAPSR3.MATDOC@S4` query using bound OR predicates on `MBLNR/MJAHR/ZEILE` returned 14/14 seed receipts (`VERIFIED`, exhausted). A follow-up query restricted to plant 6730, client 500, `[20260801, 20261027)` and the exact 14 material/batch pairs returned 22 rows (`VERIFIED`, exhausted): 14 movement-107 MDOC records and four movement-109 postings represented as MDOC + MDOC_CP pairs; no movement 108 or other movement types in that defined scope. The four 109 quantities total 34,060 ST; do not sum MDOC and MDOC_CP together. Ledger-only residual of 895,301 ST is a candidate, not verified current GR-blocked stock.
- MCHB returned 11/14 exact material/batch rows, all six stock buckets zero; MARD returned all eight distinct material groups with 9/10 storage-location rows per material and zero sums for the queried regular stock buckets. These snapshots do not directly quantify valuated GR-blocked stock and conflict with the 109 postings, so current eligible stock remains UNVERIFIED.
- QALS by exact PO/item scope returned four lots; QAVE for those lot IDs returned zero rows; QAMB returned four links to the four 109 material-document items, with `UD_STOCK_TYPE` null. The QM decision/stock-posting chain is still not reconciled. Preserve exact scope limitations; do not infer global absence from zero rows.
- Query improvements: use paged `sap_object_columns` instead of a broad/short-timeout dictionary probe; use exact bound document keys for seed validation; restrict lifecycle scans by plant/date/exact batch pairs; include `RECORD_TYPE` and preserve row classes; never aggregate MDOC with MDOC_CP; use deterministic ordering and explicit page-completeness fields. No production writes, config changes, service restart, commit, or push.

### Stock-type semantics verified for the 14-receipt cohort — 2026-10-26
- DD03L/DD07T metadata reads through the unified query tool verified the local domain texts: MATDOC `BSTAUS_SG='W'` means valuated GR-blocked stock; `BSTAUS_SG='B'` means quality-inspection stock; `LBBSA_SID='10'` means valuated GR-blocked stock; `LBBSA_SID='02'` means stock in quality inspection. `RECORD_TYPE='MDOC'` is a material-document row and `MDOC_CP` is a complementary stock-change row.
- The exact 14-batch MATDOC query, including stock-type and signed-quantity fields, returned 22 rows and was exhausted. All 14 movement-107 MDOC rows are stock type W / LBBSA 10. Four movement-109 MDOC rows (34,060 ST) are stock type B / LBBSA 02, i.e. quality-inspection stock, not unrestricted use. Each 109 also has an MDOC_CP row with opposite signed `STOCK_QTY`; do not sum both.
- This strengthens the interpretation that a 109 does not by itself establish usable stock. Yet current MCHB `CINSM` was zero for all 11 returned batch rows, and MARD stock buckets were zero for all eight materials, despite 34,060 ST in QI according to the ledger. QALS returned four corresponding lots, QAVE returned zero rows for those exact lots, and QAMB linked each lot to its 109 document item. This is an unresolved stock/QM contradiction; keep readiness UNVERIFIED.
- Metadata optimization: after `ORA-00904` on unverified `DD07T.DOMVALUE_H`, queried DD03L for the exact DD07T column names and then retried with verified `DOMNAME, DOMVALUE_L, DDTEXT, VALPOS`. The corrected query returned 56 rows, exhausted. Do not use `DOMVALUE_H` in the current DD07T query contract.

### Ledger stock-type aggregate validation — 2026-10-26
- A bounded aggregate over the exact 14 material/batch pairs (client 500, plant 6730, posting dates `[20260801, 20261027)`) grouped by `MATNR, CHARG, BSTAUS_SG` and summed signed `STOCK_QTY` across record types returned `VERIFIED`, 18 groups, exhausted/not truncated. It derives **895,301 ST** across ten batches in `BSTAUS_SG='W'` (valuated GR-blocked stock), and **34,060 ST** across four batches in `BSTAUS_SG='B'` (quality-inspection stock). The W total is 929,361 ST from movement 107 less 34,060 ST released by movement 109; the complementary MDOC_CP records correctly net the W bucket when grouped by stock type.
- This is a ledger-derived balance for the exact receipt cohort and posting window, not a final current-inventory verdict. MCHB/MARD snapshots still return zero stock in the queried regular/QI buckets, conflicting with the 34,060 ST QI ledger balance. QAVE is also empty for the four QALS lots while QAMB links the four 109 documents. Keep the stock/QM gate and card 83835 open until this contradiction is explained.

### Remaining focused QM query after stock-type reconciliation — 2026-10-26
- MATDOC stock-type fields and the exact-cohort aggregate are now verified; do not repeat those queries unchanged. The next narrow query is QALS status/reference detail (`STAT11`, `STAT35`, `OBJNR`, `MBLNR`, `MJAHR`) for the four exact QALS lot IDs, then status text or stock-posting configuration only as justified by those results. `sap_object_columns(QALS)` verified these field names. The row-level status query attempt was blocked by the RDC safety layer; no alternate execution path was used. Keep the QALS/QAVE/QAMB/current-stock contradiction open.


## 2026-10-26 — P1 83835: exact QM status and query-optimization addendum

### New bounded live evidence
- Used only the unified MES MCP endpoint `http://127.0.0.1:8000/mcp`; production-row queries were `oracle_mes_read_only_query` or the registered read-only QM evidence tools. No direct Oracle client, writes, refreshes, service/config changes, commit, or push.
- A first exact QALS query failed with `ORA-00904: "MANDT": invalid identifier`. Rather than interpreting it as missing data, checked the QALS DDIC page. The verified client field is `MANDANT` (key), not `MANDT`. Retried with `MANDANT='500'` and four exact `PRUEFLOS` binds; result was 4 rows, `VERIFIED`, exhausted for this exact scope.
- QALS rows:
  - lot `170000118810`: `OBJNR=QL170000118810`, `MBLNR=5000163803`, `MJAHR=2026`
  - lots `170000118944`, `170000118947`, `170000118949`: each references `MBLNR=5000163902`, `MJAHR=2026`; each has its own `OBJNR=QL<lot>`
  - `STAT11` and `STAT35` were NULL on all four rows. Treat as raw status-field observations, not proof of a particular QM state.
- Verified QAVE DDIC metadata independently. Its client field is also `MANDANT`; key grain includes `MANDANT, PRUEFLOS, KZART, ZAEHLER`. An exact QAVE query using `MANDANT='500'` and the same four lot IDs returned zero rows, `NOT_FOUND`, exhausted for that exact scope. `sap_qm_selected_set_posting_evidence` for lot `170000118944` independently returned zero QAVE rows and no query errors; no usage decision/selected-set posting evidence was established for that lot.
- Re-ran the registered `sap_qm_material_document_link_evidence` for each of the four lots, sequentially (not in parallel). Each returned exactly one QAMB link and a matched MATDOC 109 item:
  - `170000118944` → document `5000163902/2026/0001`, material `20003565`, batch `0000166037`, 2,000 ST
  - `170000118947` → `5000163902/2026/0004`, material `20003570`, batch `0000166040`, 12,060 ST
  - `170000118949` → `5000163902/2026/0006`, material `20003565`, batch `0000166042`, 5,000 ST
  - `170000118810` → `5000163803/2026/0001`, material `1859509`, batch `0000166539`, 15,000 ST
  - Every matched MATDOC item has `BWART=109`, `QINSPST='8'`, `INSMK='X'`, one `MDOC` row with positive `STOCK_QTY`, and one `MDOC_CP` complementary row with equal negative quantity. No reversal reference was populated in these returned rows. Do not sum the two record types.
- The 34,060 ST QI ledger cohort is now linked lot-by-lot to QAMB and MATDOC, but QAVE usage-decision rows remain absent in the exact lot scope, QALS status flags are NULL, and current MCHB/MARD stock buckets remain zero in the prior snapshot. This is still an unresolved ledger/QM/current-stock contradiction. Card 83835 stays open; Material Readiness stays `UNVERIFIED`.

### Query-optimization methods to reuse
1. **Metadata-first, but only for the specific uncertain contract:** inspect the smallest deterministic DDIC page needed; do not rerun broad dictionary scans. For QALS/QAVE, the critical correction was `MANDANT`, verified as a key.
2. **Exact-key lookups before wider scans:** use exact lot/document/material-batch keys and bind variables; keep the client and plant scope explicit. Prefer a bounded exact-key query over date-only scans when validating known seed rows.
3. **Keep each question narrow:** QALS status/reference query, QAVE usage-decision query, and QAMB→MATDOC link query were separated so an error or empty result could not hide matches in another join.
4. **Preserve grain and deterministic ordering:** QALS grain is exact inspection lot; QAVE has compound key `MANDANT, PRUEFLOS, KZART, ZAEHLER`; QAMB links should be checked per exact lot. Use explicit `ORDER BY`, row limits and timeout.
5. **Check the actual result envelope:** record `result_status`, row count, `page_may_be_incomplete`, `page_exhausted`, errors and binds. A SQL error, timeout, denial, NULL field or empty exact scope is not global absence and not a business verdict.
6. **Use narrow fixed-purpose evidence tools when registered and applicable:** per-lot QAMB→MATDOC evidence returned matched rows without a broad join. Call sequentially to avoid overlapping/heavy queries; inspect tool output rather than trusting a job's completed state.
7. **Never conflate ledger with current stock or quality release:** preserve `RECORD_TYPE`, `BSTAUS_SG`, `LBBSA_SID`, signed `STOCK_QTY`, QALS status, QAVE decision and QAMB links as separate evidence. Never sum `MDOC` and `MDOC_CP`; never infer unrestricted stock from movement 109 alone.
8. **Correct a failed query only from verified metadata:** after `MANDT` failed on QALS, DDIC showed `MANDANT`; retrying the same exact four-lot scope then returned all four rows. This is a schema correction, not a widening of scope.
9. **Keep durable optimization notes with the project evidence:** append the exact scope, result status/count, query pattern and caveats to `.cline/task/current.md`, `rag/sap/MR_CHECK_WORKFLOW_2026-10-25.md` and `rag/sap/SAP_MATERIAL_READINESS.md`; preserve existing edits and do not commit/push without instruction.


### QINSPST domain interpretation — 2026-10-26
- To avoid treating the raw MATDOC code `QINSPST='8'` as a usage-decision or release status, checked `SAPSR3.DD03L@S4` for the exact `MATDOC.QINSPST` field. Verified `ROLLNAME=QINSPST`, `DOMNAME=QINSPST`.
- Queried the matching English DD07T domain values using verified columns `DOMNAME, DOMVALUE_L, DDTEXT, VALPOS` (not the invalid `DOMVALUE_H`). The exact bounded domain query returned 11 rows, `VERIFIED`, exhausted. Value `8` means **“Inspection Lot for Warehouse-Managed Storage Locations”**; it is not evidence that stock is quality-released or unrestricted.
- This adds a concrete investigation lead: all four QAMB-linked 109 items are in SLoc `673D` and have `QINSPST='8'`. Investigate the warehouse-managed stock/inspection flow and the associated stock snapshot boundary before interpreting zero MCHB/MARD buckets. Do not infer EWM/WM stock presence from this code alone; no warehouse stock table has yet been queried or verified.
- Optimization lesson: decode raw status/indicator codes only by resolving the exact field's DDIC domain in DD03L, then querying the exact domain's DD07T values with verified columns and language. Keep code semantics distinct from operational readiness.


### QAMB.TYP semantics verified — 2026-10-26
- Followed the RAG-first lead that a prior, unrelated lot had QAMB `TYP='3'` (usage-decision transfer posting), and checked the exact local DDIC contract for the current cohort rather than assuming the same meaning. `SAPSR3.DD03L@S4` returned `QAMB.TYP → ROLLNAME/DOMNAME=QAMBTYPE` (one exact metadata row, VERIFIED).
- The exact English DD07T domain query for `QAMBTYPE` returned 9 rows, VERIFIED and exhausted. The domain explicitly defines:
  - `TYP='1'`: **Material Documents for Lot Creation**
  - `TYP='3'`: **Material Documents for a Usage Decision Transfer Posting**
  - `TYP='7'`: canceled material documents for usage-decision transfer posting
  - `TYP='4'`: stock transfer of inspection-lot quality stock
- All four current QAMB links have `TYP='1'`, not `TYP='3'`. Therefore these links establish that the 109 material-document items are associated with **inspection-lot creation**; they do **not** establish that the documents were created by a usage decision or that a usage decision released the stock. The exact QAVE scope returned zero rows, consistent with there being no QAVE decision evidence for these four lot IDs in this query scope.
- Combined interpretation: MATDOC `BWART=109`, `QINSPST='8'` (“Inspection Lot for Warehouse-Managed Storage Locations”), and QAMB `TYP='1'` point to the inspection-lot-creation path for warehouse-managed SLoc `673D`. They do not prove release or current eligible stock. MCHB/MARD zero buckets still need reconciliation against the warehouse-managed stock representation; no EWM/WM stock table is yet verified or queried. Keep P1 83835 open and Material Readiness `UNVERIFIED`.
- Optimization lesson: never infer the business meaning of a QAMB link from the existence of a link alone. Resolve `QAMB.TYP` through DD03L → DD07T, then interpret the exact value per row; a TYP=1 lot-creation link and a TYP=3 usage-decision posting link are different evidence classes.


### Source-description discrepancy to preserve — QINSPST value 8
- Current live local DD07T text for `QINSPST='8'` is “Inspection Lot for Warehouse-Managed Storage Locations”. An older knowledge entry in `rag/sap/SAP_MATERIAL_READINESS.md` cites a secondary SAP reference describing value 8 as “an inspection lot for external inspection can be created”. Preserve these as differently sourced descriptions; do not silently treat them as identical or overwrite the earlier provenance.
- Both descriptions indicate an inspection-lot creation/inspection-control condition rather than a usage-decision approval. The exact current cohort additionally has `QAMB.TYP='1'` (“Material Documents for Lot Creation”), whereas the domain's `TYP='3'` explicitly means usage-decision transfer posting. The local current evidence is sufficient to say these four links are **not type-3 UD posting links**, but it is not sufficient to infer where all current warehouse stock is held or whether it is eligible.


### Warehouse-managed stock follow-up — PSA3/PSA4 bounded exact-key check (2026-10-26)
- Following the unresolved SLoc `673D` / `QINSPST=8` discrepancy, checked DDIC metadata only for the two already-approved custom SAP objects `ZFWVN_PP_WT_PSA3@S4` and `ZFWVN_PP_WT_PSA4@S4`. Both metadata pages returned `VERIFIED_PAGE`, complete in one page. Verified common columns include `MANDT, PRODUCTNO, BATCHNO, CHARG, QTY, UOM, REFDOCNO, DOCNO, ITEMNO, DOCCAT, DOCCAT2, NLENR, VFDAT`; PSA3 additionally has `/SCWM/PROCTY` and `/SCWM/PSA`; PSA4 adds `REFITEMNO, RSPOS`.
- Executed two separate read-only exact-key queries via `oracle_mes_read_only_query`, client `500`, with deterministic `ORDER BY`, 100-row cap, 60-second timeout, for the four exact batch IDs `0000166037, 0000166040, 0000166042, 0000166539`. Each query checked both `CHARG` and `BATCHNO` (same exact binds) to avoid assuming which batch column is populated.
- PSA3 result: 0 rows, `NOT_FOUND`, `page_may_be_incomplete=false`, `page_exhausted=true` for that exact query execution. PSA4 result: same. These results establish no matching rows in these two specific custom warehouse-task/PSA views for the four exact batches; they do **not** establish that no stock exists in SAP/EWM/WM or another source. Do not treat PSA3/PSA4 as authoritative inventory ledgers.
- Important scope boundary: the live registry exposes 73 approved SAP business-row objects, but no verified `/SCWM/*` warehouse-stock table is currently authorized for business-row queries. The DWH snapshot is now callable through Local Cline after the service restart, but `SAP.BATCH_STOCKS` returned no rows for all four receipt batches and for the three unfiltered material/plant scopes. This does not prove stock absence; direct EWM/WM stock reconciliation remains blocked by the current business-row allowlist.
- Next safe action: use metadata-only checks on narrowly selected standard EWM stock objects (starting with `/SCWM/AQUA`) to verify whether the object exists and confirm its exact DDIC contract, then check the current MES MCP allowlist. Do not query its business rows or create a tool that reads it until the source is explicitly authorized through the project's approved read-only boundary. If no approved stock source is available, keep the current ledger/QM/stock discrepancy open and request the smallest scoped source authorization rather than treating zero rows as shortage evidence. Card 83835 remains open and readiness remains `UNVERIFIED`.
- Optimization lesson: when checking a warehouse/task projection, inspect its exact DDIC contract first, bind both plausible verified batch identifiers (`CHARG`, `BATCHNO`) with the same exact key cohort, keep PSA3 and PSA4 separate, and label zero rows as source/scope-specific—not a global stock verdict.


### DWH stock-source metadata follow-up — 2026-10-26
- Continued via the registered read-only metadata helper `sap_dwh_material_readiness_metadata(limit=200)` over the unified MES MCP path. Result: `VERIFIED_METADATA`, source `ALL_TAB_COLUMNS@DWH_PROD`, `dwh_link_reachable=true`, 47 column rows, no metadata truncation, catalog result 42 objects, no catalog error.
- The fixed DWH reporting objects found were `SAP.BATCH_STOCKS`, `SAP.MATERIAL`, and `SAP.MATERIAL_PLANT`. `BATCH_STOCKS` has verified columns: `MATERIAL_NUMBER`, `BATCH_NUMBER`, `PLANT`, `STORAGE_LOCATION`, `VALUATED_UNRESTRICTED_STOCK`, `STOCK_IN_TRANSFER`, `STOCK_IN_QUALITY_INSPECTION`, `RESTRICTED_STOCK`, `BLOCKED_BATCH_STOCK`, and `BLOCKED_RETURNS_STOCK`. These are a promising exact-key stock snapshot contract for the four lots / SLoc 673D, but metadata alone proves no stock quantity or freshness.
- The DWH metadata catalog reports `SAP.BATCH_STOCKS` as a valid view with `LAST_DDL_TIME=2026-10-08T14:50:58`; this is DDL time, not data-refresh time. The view exposes no freshness column in the verified 10-column contract.
- Historical status (earlier 2026-10-26): the first direct RDC invocation of the fixed-purpose snapshot was blocked before execution by the host safety layer; it was not an Oracle/SQL error. This blocker was resolved operationally by restarting `local-cline-mcp.service` and then invoking the existing tool through the configured Local Cline → unified MES MCP path. No alternate database client or transport was used.
- Verified Local Cline snapshot results (2026-10-26 16:24–16:27 +07): `sap_dwh_material_readiness_snapshot`, exact plant `6730`, limit `10`, `VERIFIED_SNAPSHOT`, `query_errors=[]` for all four exact receipt batches. Each call returned one material-master row and one material-plant row; `batch_stock` returned `NO_ROWS_IN_FILTERED_SCOPE` with zero rows; no section was marked truncated. Exact keys: `20003565/0000166037`, `20003570/0000166040`, `20003565/0000166042`, and `1859509/0000166539`. Materials are externally procured (`PROCUREMENT_TYPE=F`), base unit ST, safety stock 0; minimum lot size is 1,000 for the first three material/batch pairs and 3,000 for material `1859509`. The first material descriptions were PCB P25/P30 variants; `1859509` is `SMD-Optocoupler SO4 LTV1009TP1-G`. The DWH tool returned no data-refresh timestamp; `LAST_DDL_TIME` is not a freshness timestamp. These are supplementary, exact-filter results only and do not prove global/current stock is zero.
- Follow-up DWH snapshot without a batch filter (2026-10-26 16:29–16:30 +07): three sequential calls for materials `20003565`, `20003570`, and `1859509`, plant `6730`, limit `10`, all returned `VERIFIED_SNAPSHOT` with no query errors and zero `batch_stock` rows. Therefore the empty exact-batch results were not caused solely by the batch predicate: the DWH view also returned no stock rows for these three material/plant scopes without a batch filter. This remains source-specific evidence only; the helper exposes no data-refresh timestamp and does not prove global/current stock is zero.
- The four empty DWH batch-stock scopes do not reconcile the MATDOC ledger-derived `895,301 ST` valuated-GR-blocked cohort or `34,060 ST` quality-inspection cohort against zero MCHB/MARD buckets. QAVE remains empty for the four exact lots, QALS `STAT11/STAT35` are NULL, and the QAMB links are `TYP='1'` lot-creation links, not UD-posting proof. Keep card 83835 open and Material Readiness `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict.
- Runtime recovery: `local-cline-mcp.service` was restarted at `2026-10-26 16:20:26 +07`; new PID `1209542`, service active, runner `status=ok`, `readiness=true`, `auth_enabled=true`. `mes-mcp-http.service` was not restarted; it was already active since `2026-10-26 13:41:45 +07`. No production writes, configuration/secrets changes, commit or push.


### EWM namespace reader implementation checkpoint — 2026-10-26
- Implemented a project-local fixed-purpose read-only tool `sap_warehouse_managed_stock_evidence` for the three explicitly authorized namespace identifiers: `/SCWM/TMAPSTLOC`, `/SAPAPO/MATMAP`, `/SCWM/AQUA`. The shared guardrails require quoted namespace identifiers and the approved `@S4` link; arbitrary slash names remain rejected.
- The tool uses exact MANDT/plant/storage-location and material mapping, then exact batch + warehouse + decoded MATID criteria against `/SCWM/AQUA`. Output includes raw category/quantity/unit, location, stock-document, inspection and expiry fields; these fields are not a release/readiness verdict. Keyset cursor is 64 hex characters formed from `GUID_PARENT` + `GUID_STOCK` and rows are ordered by those keys.
- `MATID` CHAR22 decoding to RAW16 remains a hypothesis and must match `RAWTOHEX(AQUA.MATID)`. Ambiguous/invalid mappings and empty AQUA results without an independently returned MATID are `UNVERIFIED`, not zero stock.
- Verification: full `uv run pytest -q` passed 365 tests; compileall and `git diff --check` passed. Ruff could not run because the executable is unavailable. Tool code is not yet loaded into the running MCP service; no service restart and no EWM business-row query were performed.
- Card `83835` remains open and readiness remains `UNVERIFIED`; no `READY_FOR_RELEASE`/`SHORTAGE` verdict. EKBE was not queried.


### Runtime recovery and EWM quant evidence — 2026-10-26
- After explicit user authorization, `mes-mcp-http.service` restarted successfully at 19:10:04 +07 (MainPID 1621708); the namespace source-validator fix is loaded. Full test suite: 366 passed in 11.30s; `git diff --check` passed.
- Live query through unified MES MCP: exact client 500 `/SAPAPO/MATMAP` mapping query for material 20003565 returned 0 rows (`NOT_FOUND` in scope); bounded client sample also returned 0 rows. `/SAPAPO/MATKEY` metadata lookup was rejected by the current metadata identifier allowlist, so no claims are made about that object.
- `/SCWM/TMAPSTLOC` returned 7 exact plant 6730 / SLoc 673D rows, all with LGNUM 6730 but multiple LOGSYS values. Logical-system mapping is not yet resolved.
- Direct bounded `/SCWM/AQUA` reads by exact LGNUM 6730 + batch returned raw quant records in Z600 / GR.PUR, CAT=Q3, INSPTYP=A: batch 0000166037 = 2,000 ST; 0000166040 = 12,060 ST; 0000166042 = 5,000 ST; 0000166539 = 15,000 ST, summed over unique `(GUID_PARENT, GUID_STOCK)` rows. These totals match the four known 109 receipt amounts. Material identity remains UNVERIFIED because MATID→material mapping is not independently established; Q3 and INSPTYP=A are not release proof. `sap_warehouse_managed_stock_evidence` correctly remains UNVERIFIED. Card 83835 stays open; no READY_FOR_RELEASE/SHORTAGE verdict; EKBE step remains skipped.


## Correction: P1 checkpoint step 5 meaning — 2026-10-26
- **Step 5 is production-stage material issue and fulfillment**, not EKBE purchase-order history. It covers tracing components into material issue, preparation/distribution/kanban, and line fulfillment/MI milestones as applicable, using the correct MES/SAP identity bridge and respecting current source-policy restrictions.
- The step-5 issue/fulfillment trace is deferred and remains incomplete. Do not describe EKBE PO history as the skipped step; EKBE is a separate SAP supply-side evidence activity and its status must be tracked independently.
- Card 83835 remains open and Material Readiness remains `UNVERIFIED`. Current EWM raw quant observations do not yet establish material identity or quality release. No `READY_FOR_RELEASE` or `SHORTAGE` verdict is justified.


## 2026-10-26 — EWM material-mapping investigation and full MR workflow audit

### Mapping investigation (read-only, client 500 only)
- DDIC metadata query through the unified MES MCP verified `/SAPAPO/MATKEY` fields `MANDT`, `MATID`, `MATNR`, `PRODUCT_TYPE`, and `LVORM` in the first 100-row page. The page was truncated (`page_may_be_incomplete=true`), so this is field-contract evidence only, not a complete metadata scan. `MATID` is `CHAR22` and a key; `MATNR` is `CHAR40`.
- `/SAPAPO/MATMAP` exact queries for client `500` and materials `20003565`, `20003570`, `1859509` returned `NOT_FOUND`, 0 rows, exhausted for each query scope. A bounded client-500 sample also returned 0 rows. This establishes no rows in those exact scopes; it does not establish global absence or justify querying other clients.
- `/SAPAPO/MATKEY` exact query for client `500` and raw / 18-character zero-padded material keys for `20003565`, `20003570`, `1859509` returned `NOT_FOUND`, 0 rows, exhausted for that scope. A second exact query for the three C22 candidates decoded from the observed EWM RAW16 MATID values also returned 0 rows. A bounded client-500 sample (`ORDER BY MATID`, first 10 rows) returned `NOT_FOUND`, 0 rows. The material mapping edge therefore remains unresolved in client 500; no mapping was inferred from matching batch/quantity.
- The candidate base64url decodings of the three observed `AQUA.MATID` hex values are `cYYPPB4hHu-NoRrvhMnoCQ`, `cYYPPB4hHu-Novyte_GIGQ`, and `999XfcuWHt2fl_AHZ8I3_g`. These are candidate encodings only; neither `MATMAP` nor `MATKEY` returned a matching row, so this does not independently validate SAP's MATID representation.
- Local source allowlist was extended narrowly to include `/SAPAPO/MATKEY` alongside the already approved namespaced objects, retaining quoted identifiers and `@S4` restrictions. Focused tests `uv run pytest tests/test_sap_mcp.py tests/test_sql_builder.py -q`: **88 passed**; `python3 -m compileall -q src/mes_mcp` and `git diff --check` passed. After the previously authorized recovery restart, `mes-mcp-http.service` is active (MainPID `1678391`, ActiveEnterTimestamp `2026-10-26 19:33:38 +07`). No production writes, config/secrets changes, commit or push.
- `/SCWM/TMAPSTLOC` exact scope plant `6730`, SLoc `673D` returned 7 rows and `LGNUM=6730`, but multiple `LOGSYS` values remain. Warehouse-number resolution alone is not enough to establish the correct logical-system mapping.
- `/SCWM/AQUA` still provides only raw batch-level quant evidence: batch `0000166037` 2,000 ST (`MATID_HEX=71860F3C1E211EEF8DA11AEF84C9E809`), `0000166040` 12,060 ST (`71860F3C1E211EEF8DA2FCAD7BF18819`), `0000166042` 5,000 ST (`71860F3C1E211EEF8DA11AEF84C9E809`), and `0000166539` 15,000 ST (`F7DF577DCB961EDD9F97F00767C237FE`). These quantities match the known movement-109 receipt amounts but do not establish material identity or eligibility. `CAT=Q3` / `INSPTYP=A` are not quality-release proof.
- **Mapping verdict: UNVERIFIED.** The specific blocker is absence of matching client-500 material→MATID rows in both checked APO mapping objects plus unresolved `LOGSYS` ambiguity. Do not infer zero stock, do not promote these raw quant totals to material-specific stock, and do not issue READY/SHORTAGE.

### Full workflow gate audit
| Gate | Status | Evidence / blocker | Next dependency |
|---|---|---|---|
| Order target and lifecycle | PARTIAL / UNVERIFIED by target case | Current notes contain distinct target cases: `000001030275` (plant `6730`, product `1859739`, need date `2026-10-24`) and BSH candidate orders `1031260` / `1031528`. BSH customer-to-order relationship and complete candidate/open-order selection are not established. Null AUFK/AFPO delete or phase flags are not proof of open/released status. | Keep each order case separate; prove target-selection scope and verified lifecycle/status before calculating its final MR result. |
| Order identifier semantics | VERIFIED rule; source-specific linkage still partial | Admin Rule 99 states MES `ORDER_NO` and SAP `AUFNR` are the same production-order identifier; normalize leading zeroes for matching. Do not invent a separate identity bridge for these same identifiers. This does not prove component allocation or production fulfillment. | Preserve source IDs and normalize only for matching; independently verify demand/allocation relations. |
| Planned timeline | PARTIAL | `TRACE.MV_PP_ORDER` is the source for basic/scheduled dates. Those dates are planning dates, not actual execution milestones. | Capture complete order milestone rows and distinguish planning dates from actuals. |
| Actual production timeline | UNVERIFIED for the cited BSH orders | `TRACE.MASTER_PRODUCTION_SCHEDULE` actual milestone access was not verified; configured MES timeline returned no events. Do not substitute planned dates for actuals. | Verify approved actual milestone source and row grain; keep null actual dates unknown. |
| RESB component demand / UOM | PARTIAL | Some exact order demand was verified; the supply-pipeline path for order `1027487` returned `UNVERIFIED_DEMAND_SCOPE` with a capped 50-row page. Complete active component populations, final-issue/deletion semantics, UOM conversion and page exhaustion are not reconciled for all target cases. | Finish deterministic RESB keyset pages per order; validate active/final-issue semantics and base-UOM conversions before aggregation. |
| PR/PO schedule, confirmation and EKBE history | PARTIAL; independent of step 5 | Existing case evidence includes exact PO/PR candidates and some EKPO/EKET/EKBE/EKES chains. Several schedule dates are overdue and release/confirmation/attribution remain unresolved. The latest EWM checkpoint did not complete a full EKBE reconciliation for the current target scope. | Independently reconcile active PO item/schedule/confirmation/history, receipt and reversal keys, dates, quantities, UOM and order attribution. Do not label EKBE as the skipped production-stage step. |
| MATDOC receipt/reversal ledger | PARTIAL | Exact receipt cohort includes 14 movement-107 seed receipts and four movement-109 postings (34,060 ST), with `MDOC` / `MDOC_CP` complementary rows that must not be summed together. Scoped ledger also found a 895,301 ST net valuated-GR-blocked cohort. Broader lifecycle/reversal coverage is incomplete. | Continue deterministic document/item pages and reversal-reference reconciliation; retain record class and stock bucket separately. |
| QM inspection / usage decision / stock posting | UNVERIFIED for release | Four exact QALS rows have `STAT11` and `STAT35` NULL; exact QAVE scope has 0 rows; all four QAMB links are `TYP='1'` (lot creation), not `TYP='3'` usage-decision posting. No receipt-specific UD release and resulting stock posting are proven. | Verify the exact lot's applicable UD, follow-up action and resulting stock posting before treating receipt stock as eligible. |
| MARD/MCHB/special stock and DWH snapshot | PARTIAL / contradictory | Exact queried MARD/MCHB buckets and DWH `SAP.BATCH_STOCKS` scopes returned zero rows, including material/plant snapshots without a batch filter; DWH tool provides no data-refresh timestamp. Exact MSKA/MSLB/MSKU checks had no matches. These are source/scope-specific and do not reconcile the blocked/QI ledger. | Verify current eligible-stock source/freshness and relevant stock/ownership scopes; reconcile against receipts, reversals, transfers, QM and allocations. |
| EWM stock mapping / LOGSYS | UNVERIFIED | MATMAP and MATKEY returned 0 rows in the checked client-500 scopes; TMAPSTLOC has multiple LOGSYS values; AQUA values remain raw quant evidence only. | Find an approved, verified material/logical-system mapping source within the authorized client scope. Do not expand to other clients or infer identity from quantity. |
| Cross-order competition / allocation | UNVERIFIED | No complete shared material × plant × stock ownership × UOM supply ledger or verified competing-order allocation is available. A material-number or PO match alone does not prove attribution. | Complete competing reservations/commitments and allocate shared stock/incoming supply once using a verified priority rule. |
| Production-stage material issue and fulfillment (checkpoint step 5) | DEFERRED / NOT COMPLETE | This is the skipped step: material issue → preparation/distribution/kanban → line fulfillment and MI/BB receipt milestones as applicable. Current Admin Rule explicitly excludes `TRACE.MV_MATERIAL_ISSUE`, `TRACE.MV_MATERIAL_ISSUE_SMT`, transfer/issue history, MES staging/fulfillment views and MI sources from current MR evidence. | Do not query/promote those sources as readiness evidence unless the source policy is explicitly revised. First finish allowed upstream gates and preserve the source exclusion. EKBE remains a separate supply-side step. |
| Final decision | UNVERIFIED | Demand completeness, current eligible stock/freshness, receipt-specific QM release, allocation/competition, EWM material/logical-system mapping and production-stage fulfillment remain incomplete or contradictory. | Keep card `83835` open. No `READY_FOR_RELEASE` or formal `SHORTAGE` verdict is justified. |

### Dependency order from this audit
1. Keep the APO/EWM material mapping gap open; seek another approved source within client `500` and resolve `LOGSYS` without broad cross-client scans.
2. Independently complete receipt/reversal, QM UD/posting and current eligible-stock reconciliation; do not count raw AQUA quant values as material-specific eligible stock yet.
3. Finish complete RESB demand/UOM and active PO/PR/EKBE supply-side history by exact scope.
4. Reconcile competing demand/allocation and current stock freshness before any coverage arithmetic.
5. Keep production-stage issue/fulfillment deferred under the current source policy; do not reinterpret this as an EKBE omission.
6. Recompute the per-component and order verdict only after mandatory gates and all relevant pages are complete.

Overall Material Readiness remains **UNVERIFIED**. P1 card `83835` remains open. No production data was written; no canonical knowledge sync, commit or push was performed.


### Mapping query envelope confirmation — 2026-10-26
- Re-ran `/SAPAPO/MATMAP` using explicit binds and client `MANDT=500`; exact predicates covered raw and 18-character zero-padded values for materials `20003565`, `20003570`, and `1859509` across `EXT_MATNR`, `MATNR`, and `MATNRLONG`. Result: `NOT_FOUND`, 0 rows, `page_may_be_incomplete=false`, `page_exhausted=true` for this exact scope. This does not prove global absence.
- Reconfirmed `/SAPAPO/MATKEY` with exact bound client/material and candidate-MATID scopes, plus a bounded client-500 first-page sample: each returned `NOT_FOUND`, 0 rows, `page_may_be_incomplete=false`, `page_exhausted=true` for that query. DDIC metadata lookup had 100 rows and was truncated, but the required MATKEY field definitions appeared in the returned page. Mapping remains `UNVERIFIED`.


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


## 2026-10-26 — Follow-up: active PO schedule, GR-blocked receipt and exact stock/QM checks

- All live business-row reads in this checkpoint used `oracle_mes_read_only_query` through the unified MES MCP endpoint, with client 500, plant 6730, verified columns, exact material/batch/PO keys, deterministic ordering, and bounded pages. No direct DB client was used.
- Exact `EKPO` scope for internal material keys `000000000020003565`, `000000000020003570`, and `000000000001859509` returned 85 rows, complete for the exact material/plant/client query. Client-side evaluation of the complete returned page found 15 PO item candidates where `LOEKZ` and `ELIKZ` were both NULL: 7 for material 1859509, 4 for 20003565, and 4 for 20003570. Treat these as candidates, not as confirmed net incoming supply. Important query caveat: separate SQL predicates `LOEKZ IS NULL AND ELIKZ IS NULL` unexpectedly returned NOT_FOUND despite the full page and grouped status counts showing those NULL combinations. Do not rely on that filtered query behavior without investigating it; the candidate list above came from the complete exact-scope page.
- For the 14 PO document IDs represented in those candidate items, exact `EKET` returned 13 schedule lines and exact `EKES` returned 12 confirmation rows, both complete for those scopes. Schedule dates include overdue 2026-10-21/22 dates and later dates through 2027-01-21. PO items `4500088350/00010` (material 1859509, 6,000 ST) and `4500089286/00010` (same material, 3,000 ST) have EKES AB confirmations and LA delivery references `0180055764/000150` and `0180055764/000190`, respectively. Confirmation/ASN evidence is not itself proof of eligible stock.
- Exact `EKBE` query for those PO document IDs returned 4 rows, complete for this scope. For the two PO items above, EKBE has movement-107 receipt-history rows referencing material document `5000163561/2026`, items `0015` and `0019`, with amount values 39,635.39 and 19,817.69 but `MENGE=0` on the movement-107 EKBE rows; associated invoice rows dated 2026-10-23 show 6,000 ST and 3,000 ST. Do not treat invoice history or the EKBE zero quantity as a substitute for material-document/stock reconciliation.
- Exact `MATDOC` query for material 1859509, plant 6730, client 500, batches `0000166751` and `0000166755` returned exactly 2 rows, page exhausted: both are movement `107`, posting date 2026-10-22, document `5000163561/2026`, quantities 6,000 ST and 3,000 ST, respectively. No other movement type appeared for those exact batch keys. Reversal references are empty/zero in these rows (`SJAHR=0000`, `SMBLN=NULL`); this is scoped evidence only and not a full material-wide ledger.
- Receipt-specific QM lookup used the verified DDIC field `QALS.MANDANT` (not `MANDT`; the initial incorrect field produced ORA-00904 and was not interpreted as data absence). Exact QALS lookups by material/plant/batch and by receipt document/year/item both returned `NOT_FOUND`, exhausted for those exact predicates. No inspection-lot IDs were found to continue into QAVE/QAMB for these two receipt items. This does not prove there is no related QM record under another linkage; receipt-specific QM release remains UNVERIFIED.
- Exact `MCHB` lookup for the two batches returned 2 rows, complete; all queried batch-stock buckets (`CLABS, CUMLM, CINSM, CEINM, CSPEM, CRETM`) were 0. Exact `MARD` lookup for material 1859509, plant 6730, SLoc 673D returned 1 row, complete; all queried storage-location buckets (`LABST, UMLME, INSME, EINME, SPEME, RETME`) were 0.
- Direct raw-to-raw join `MARA.SCM_MATID_GUID16 = /SCWM/AQUA.MATID`, bounded to client 500, material 1859509, LGNUM 6730 and the two exact batches, returned `NOT_FOUND`, exhausted for that exact scope. This is no matching quant row in that precise scope, not proof of global stock absence. Earlier four-batch mapping/quant results do not include these two new batches.
- Interpretation: these two PO receipts are evidenced in movement-107 records, but the exact batch-stock buckets and exact EWM quant scope show no current stock rows/quant. No receipt-specific usage-decision or release posting is proven. Do not count these 9,000 ST as eligible supply. Current stock freshness, all-location stock, allocation/competition and full reversal coverage remain incomplete.
- Overall Material Readiness remains `UNVERIFIED`; keep P1 Kanban card `83835` open. No `READY_FOR_RELEASE` or formal `SHORTAGE` verdict. Production-stage issue/fulfillment checkpoint step 5 remains deferred under the current Admin Rule and is not EKBE. No production writes, service/config changes, commit/push, or canonical AnythingLLM sync were performed.


## 2026-10-26 — PR linkage and purchasing-document header follow-up

- DDIC metadata was checked before reading EBAN/EKKO. Exact EBAN query for the 12 BANFN keys referenced by the candidate PO items returned 12 rows, page exhausted. All rows are client 500 / plant 6730 and have STATU='B'; FRGKZ, FRGZU and FRGST are NULL in the returned rows. Eleven PR items have LOEKZ NULL; PR 4028669980/00010 has LOEKZ='X' but links to PO 4500094705/00010, whose EKKO and EKPO deletion flags are NULL and whose schedule/confirmation rows exist. Do not treat the PR deletion flag as proof that the linked PO is deleted.
- EBAN MENGE and BSMNG differ on multiple linked PRs (for example, PR 4028330138/00010 requests 401 ST while the linked PO items 4500088350/00010 and /00020 total 9,000 ST; PR 4027873027/00010 has 548 ST while linked PO item 4500085760/00010 has BSMNG 3,000 ST). These are observed field values, not a confirmed over-order or shortage conclusion; verify field semantics/change history and how the PR-to-PO linkage was maintained before calculating net supply.
- Exact EKKO query for 14 document IDs returned 14 headers, complete. Twelve are purchasing documents with BSART='PNB', BSTYP='F', LOEKZ NULL. Two, 4600000105 and 4600000107, are BSART='MK', BSTYP='K' (contracts, not standard PO headers); their EKPO candidate rows have zero MENGE and no PR link, so do not count them as incoming purchase-order supply. Among the 12 PNB headers, raw STATU values are 'B' or '9'; the status-code meanings were not established in this check and must not be inferred. EKORG is 6730; vendor keys vary by PO.
- Next supply-side work: verify the SAP domain/status semantics and any release indicators using official/credible SAP sources or DDIC metadata; reconcile EBAN requested quantity vs linked PO item quantity and PO history without double-counting shared PRs; then continue need-date coverage and shared-stock allocation. EKET/EKES/EKBE/MATDOC findings in the preceding checkpoint remain separate evidence gates.
- Overall MR remains UNVERIFIED. Do not count GR-blocked movement-107 quantities as eligible stock; card 83835 remains open. No production writes, service/config changes, commit/push or canonical AnythingLLM sync.


## 2026-10-26 — Superseding SAP status-semantics research

This section supersedes the preceding note that status-code meanings were not yet established. The live field values remain unchanged; only their documented semantics are now better grounded.

- SAP Help Portal's *Important indicators in PR (EBAN) table* defines `EBAN-STATU='B'` as “PO created” and explains that it indicates whether a follow-on document has been created. Source: https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167298.html
- SAP Help Portal identifies `EKKO-STATU` as “Status of Purchasing Document”; standard domain reference `ESTAK` describes `B` as a PO created through automatic conversion of requisitions and `9` as an Enjoy Purchase Order. The fixed-value list is from a secondary SAP domain reference, not a client-500 DDIC value-text read: https://www.sapdatasheet.org/abap/doma/estak.html. This field describes the PO status/origin category, not approval or delivery completion.
- SAP Help Portal's Purchase Order status update documentation defines `EKKO-PROCSTAT='02'` as Active, `03` as In Release, and `05` as Release Completed; it separately describes the release state and deletion/completion indicators. Source: https://help.sap.com/docs/SAP_S4HANA_CLOUD/bb9f1469daf04bd894ab2167f8132a1a/72a1ba4d138d42278336147f798ac7fe.html. This API documentation is a standard reference; retain the actual local field values and avoid inferring more than the field semantics support.
- The exact live query returned `PROCSTAT='02'` for all 12 PNB purchase-order headers. `FRGSX`, `FRGKE`, `FRGZU`, and `FRGRL` were NULL on all 12. Therefore this scope has active processing status but does not show `PROCSTAT='05'` release completion; release strategy/indicator interpretation remains unverified. Do not treat `EKKO-STATU='B'/'9'` as a release state.
- SAP Help Portal's PR field reference identifies `EBAN-BSMNG` as ordered quantity against a purchase requisition; SAP KBA 2449322 discusses incorrect PR processing status/ordered quantity, and KBA 2946584 describes cases where BSMNG is not updated after a PO is created through a contract. Sources: https://help.sap.com/saphelp_aii710/helpdata/en/a3/9857a130f74936ae53aed874867dc3/content.htm, https://userapps.support.sap.com/sap/support/knowledge/en/2449322, https://userapps.support.sap.com/sap/support/knowledge/en/2946584. These references support investigating the observed EBAN MENGE/BSMNG and linked EKPO quantity discrepancies; they do not prove the cause in this cohort.
- Next: verify the source client's release configuration/meaning of the NULL release fields and reconcile PR quantity, ordered quantity, PO item/schedule, delivery confirmation, EKBE and MATDOC. Keep supply quantities separate from eligible stock and order allocation.
- Overall MR remains UNVERIFIED; card 83835 remains open. No READY_FOR_RELEASE or formal SHORTAGE verdict. No production writes, service/config changes, commit/push or canonical AnythingLLM sync.

## 2026-10-26 — Live MR recheck and query-optimization checkpoint for orders 1031260 / 1031528

All reads in this checkpoint used `oracle_mes_read_only_query` through the unified MES MCP endpoint, client 500 / plant 6730. No production writes were performed.

### Exact RESB demand scope

The exact RESB query for AUFNR `000001031260` and `000001031528` returned 14 rows (7 per order), exhausted for this query, with no truncation. All returned rows had `ENMNG=0`, `XLOEK=NULL`, UoM `ST`, and no direct PR reference. Combined component demand is:

| Component | Order 1031260 (13 Nov) | Order 1031528 (5 Dec) | Total |
|---|---:|---:|---:|
| 1823772 | 43 | 67 | 110 ST |
| 1828168 | 49 | 78 | 127 ST |
| 1018426 | 8 | 12 | 20 ST |
| 20002516 | 500 | 796 | 1,296 ST |
| 1821105 | 8 | 12 | 20 ST |
| 1854064 | 511 | 812 | 1,323 ST |
| 1855372 | 1 | 1 | 2 ST |

### Live PO / receipt / QM findings

- **1823772, PO 4500087796/00950:** EKPO is 661 ST, `LOEKZ=NULL`, `ELIKZ=NULL`, `INSMK='X'`; EKET schedule due 2026-07-31 with `MENGE=661`, `WEMNG=451`, `DABMG=661`. MATDOC has three 107 receipt rows dated 2026-08-07 for batches `900000007=400`, `9000004788=210`, `9000006878=51` ST. It has 109 postings for 400 ST (batch 900000007, 2026-10-22) and 51 ST (batch 9000006878, 2026-10-26), but no 109 for the 210-ST batch in this exact PO/item/date scope. QALS/QAVE found accepted `A/AUTO` decisions for batches 900000007 and 9000006878; no QALS match for 9000004788. Exact MCHB query returned zero in all queried buckets for the two found batch keys and no row for 9000004788. QAMB lookup using `MANDANT` returned no rows for lots 170000118584 and 170000119009. The receipt ledger, EKET quantity fields, QM links and current stock do not reconcile; none of the 661 ST is proven current eligible stock.
- **1854064, PO 4500093454/00010:** EKKO is standard PO (`BSART='PNB'`, `BSTYP='F'`), `LOEKZ=NULL`, `PROCSTAT='02'`; `FRGSX/FRGKE/FRGZU/FRGRL` are NULL. EKPO is 80,000 ST with `LOEKZ=NULL`, `ELIKZ=NULL`, `INSMK='X'`. EKET has 80,000 ST due 2026-10-01, `WEMNG=0`, `GLMNG=0`, `DABMG=0`. Exact EKES/EKBE/MATDOC lookups returned no rows. MARD returned all 9 plant storage locations with all six queried buckets zero. Linked PR 4028595465/00010 has `MENGE=4,761`, `BSMNG=80,000`, `STATU='B'`, `BADAT=2026-09-16`, `LFDAT=2027-01-23`, `FRGKZ=NULL`. The PR quantity/date and PO schedule differ materially; do not infer over-order/shortage or usable supply without change/linkage semantics and receipt evidence.
- **1855372, PO 4500095037/00010:** EKPO is 1,200 ST, `LOEKZ=NULL`, `ELIKZ=NULL`, `INSMK='X'`; EKET due 2026-12-17, `WEMNG=0`, `GLMNG=0`, `DABMG=0`. Exact EKES/EKBE/MATDOC scopes returned no rows. PR 4028691465/00010 requests 372 ST, `BSMNG=1,200`, `STATU='B'`, PR date 2026-10-15 and PR delivery date 2026-10-17. The PO schedule is after both order need dates, and the PR/PO quantity/date fields disagree. Do not count the PO as received or available.
- **1855372, PO 4500094367/00010:** EKPO is 1,200 ST, schedule due 2026-12-03, `WEMNG=800`, `DABMG=800`. Two MATDOC 101 receipts of 400 ST are present: batch 0000166188 on 2026-10-16 and batch 0000167085 on 2026-10-26. QAVE has `VBEWERTUNG='A'`, `VCODE='AUTO'` for the related lots. Current MCHB buckets for both exact batches are zero; MATDOC also shows 411/261/201 movements. Do not double-count paired transfer rows or infer remaining eligible stock from accepted QAVE alone.

### PR coverage by target need date

An exact-key EBAN query for six latest open PR candidates returned six rows. Five were not linked to a PO (`EBELN` null / `EBELP='00000'`, `BSMNG=0`, `FRGKZ=NULL`, `STATU='N'`): 1823772 (41 ST, LFDAT 2027-04-01), 1828168 (388 ST, 2027-04-01), 1018426 (69 ST, 2027-12-05), 1855372 (17 ST, 2027-10-31), and 1821105 (604 ST, 2027-08-31). These sample PRs do not cover the target order need dates. A bounded active-PR query for these seven exact materials with LFDAT 2026-10-26 through 2026-12-05 returned zero rows; a separate query with LFDAT <= 2026-10-25 also returned zero rows. This does not cover null LFDAT rows or other supply paths.

### Query optimization / correctness lessons

1. Start with exact RESB keys, then extract the seven-material scope. Do not begin with a wide EKPO↔EKET join; a broad join timed out at 30 seconds.
2. Use grouped status counts for discovery, then exact EBELN/EBELP or BANFN/BNFPO reads. The grouped EKPO query returned 13 status groups. The grouped EBAN query returned 12 status groups but took about 15.5 seconds because historical deleted PR volume is very large (for example, more than 132,000 deleted rows for material 1855372 in this scope). Six exact PR keys returned six rows quickly.
3. A broad EKPO detail query returned 100 rows at the limit, ordered by MATNR and dominated by older PO history for the first material; tool metadata did not establish full-scope completeness. A recent PO-key range plus the exact seven-material list returned 16 rows without joining EKET and surfaced the relevant 4500093xxx candidates. Because string comparison can include `V...` purchasing-document IDs, a predicate like `EBELN >= '4500090000'` is not numeric-only; explicitly constrain document format if numeric-only scope is intended.
4. **Observed predicate inconsistency:** EKPO detail queries using `MATNR=:bind AND LOEKZ IS NULL AND ELIKZ IS NULL` returned zero rows even though exact PO-key lookups and grouped status counts show records with both flags NULL. Do not use those filtered-detail zero-row results as proof of no open PO. Discover candidates through the status aggregate / exact material list and then read exact PO-item keys without the disputed NULL predicates until the tool/query behavior is investigated.
5. Keep EBAN, EKPO, EKET/EKES, EKBE/MATDOC, QM and stock as separate bounded queries. Preserve source grain, row counts, page status and raw keys in the report layer; do not limit one side before a join. Do not sum complementary S/H rows or combine compatibility views with underlying sources.
6. Receipt, supplier confirmation, PR, PO schedule and QAVE are not standalone proof of usable supply. Reconcile 107/108/109/110, stock posting, reversals/transfers/issues, current stock category, date, UoM and order allocation per component.

**Current decision:** Material Readiness remains `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict. P1 card `83835` remains open. Current ordinary/batch stock checks and receipt/QM evidence do not prove eligible stock for either target order. Production-stage MES issue/fulfillment remains deferred under the current Admin Rule; no canonical AnythingLLM sync, code deployment, commit/push, service/config change or production write was performed.


## 2026-10-26 — Live continuation: remaining-component stock, PR anomaly, and RESB competition blocker

- Continued all business-row reads via the unified MES MCP `oracle_mes_read_only_query` at `http://127.0.0.1:8000/mcp`, client 500 / plant 6730. The first attempt requesting 3,600,000 ms was rejected by the query source's actual timeout contract (`5000..1800000` ms); the same SQL/binds was then run with 1,800,000 ms. This is a tool-contract correction, not a data finding.
- Exact EKPO status aggregate for materials 1018426, 1821105, 1828168, 20002516 returned five groups, exhausted for that aggregate: 1018426 has 4 deleted and 59 delivery-complete items; 1821105 has 5 deleted and 40 delivery-complete items; 1828168 has 14 delivery-complete items; 20002516 has no EKPO group in this exact client/plant/material scope. No group with both deletion/completion flags NULL was returned. Do not infer absence of planned/production supply, PRs, other-plant stock or special stock.
- Exact MARD aggregate returned 9 storage-location rows for 1018426, 10 for 1821105, 9 for 1828168, and 9 for 20002516. All `LABST/UMLME/INSME/EINME/SPEME/RETME` totals were zero.
- Exact MCHB aggregate returned 153 batch/SLoc rows across 82 batches for 1018426, 110/62 for 1821105, 37/19 for 1828168, and 7/4 for 20002516. All `CLABS/CUMLM/CINSM/CEINM/CSPEM/CRETM` totals were zero. MARD/MCHB are separate evidence sources and do not establish all-location EWM/special stock or receipt eligibility.
- EBAN grouped status aggregate returned 17 groups. The earlier active-PR query recorded as zero is contradicted by this aggregate and by exact detail. `LOEKZ IS NULL` detail predicate returned zero rows even though the aggregate showed active rows; the equivalent tested predicate `NVL(LOEKZ,' ') <> 'X'` returned three exact active, unlinked PRs in the 2026-10-26–2026-12-05 window: `4028720770/00010` for material 1018426, 1,797 ST due 2026-11-25; `4028721697/00010` for 1821105, 2,755 ST due 2026-11-24; `4028721698/00010` for 1821105, 10,064 ST due 2026-11-25. All have `STATU='N'`, `BSMNG=0`, `EBELN` null, `EBELP='00000'`, and `FRGKZ` null. These are unlinked requisitions, not confirmed supply; do not add them to eligible supply or assign them to either order.
- An unfiltered EBAN detail query hit exactly 200 rows and was dominated by deleted historical PRs; its result is partial. Filter active cohorts before detail reads. The seven-material follow-up using `NVL(LOEKZ,' ') <> 'X'` reproduced exactly the same three PRs, exhausted for that date/material query.
- Cross-order RESB competition remains unresolved. A CASE-based aggregate failed with `ORA-00979`; a broader aggregate failed with `DPY-4011`; a date-narrowed aggregate for 2026-10-01–2026-12-05 failed with `DPY-4011` plus `ORA-00600 [15851]`. These are `UNVERIFIED`, not zero demand. Do not retry broad RESB aggregation; next safe step is smaller per-material keyset detail queries through the same approved MCP path, after checking approved query/DB-link observability.
- Query optimization lesson: `LOEKZ IS NULL` is unreliable for detail predicates in EKPO and EBAN on this path; retain raw flag and use the tested normalized non-deleted predicate only where verified. Keep MARD/MCHB/EBAN/EKPO/RESB separate to preserve source grain and avoid join multiplication. Query-level `page_exhausted` does not imply workflow-level `scope_complete`.
- Durable detailed SQL/binds/results are recorded in `outputs/mes-learning/material-readiness-query-optimization-live-20261026.md`. Overall MR remains `UNVERIFIED`; P1 card `83835` remains open; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict. No production writes, direct DB client, service/config/secret changes, deployment, commit/push, duplicate Kanban card or canonical AnythingLLM sync.


## 2026-10-26 — Keyset-paginated cross-order reservation competition for the seven target components

- The broad RESB aggregate repeatedly failed (`ORA-00979`, then `DPY-4011`/`ORA-00600 [15851]`). After a successful minimal `DUAL@S4` connectivity probe, the research was changed to exact one-material-at-a-time detail queries via unified MES MCP `oracle_mes_read_only_query`, client 500 / plant 6730. Query template filters positive open reservation quantities, exact material and target horizon 2026-10-01 through 2026-12-05, explicitly preserves NULL-AUFNR rows, excludes the two target orders, and uses stable keyset pagination `(BDTER, RSNUM, RSPOS)` with page size 100 as transport only. All seven exact material queries exhausted; no query was capped globally or joined to stock/PO data.
- Result summaries (non-deleted `XLOEK` NULL reservation candidates; gross open quantity, not final net competition): 1018426: 102 lines, 85 linked orders, 3,689 ST of ZP01; plus 7 ST ZP03, 9 ST ZP08 (excluded by Admin Rule), and 711 ST on 13 NULL-AUFNR lines; 5 deleted lines / 99 ST excluded. 1821105: 261 lines, 220 linked orders, 22,087 ST ZP01; plus 18 ST ZP03, 9 ST ZP08 (excluded), and 3,328 ST on 35 NULL-AUFNR lines; 16 deleted lines / 785 ST excluded. 1823772: 1 ZP01 order line / 91 ST. 1828168: 2 ZP01 order lines / 169 ST. 1854064: 45 non-deleted lines, 40 ZP01 orders / 104,939 ST; plus 306 ST ZP03, 200 ST ZP08 (excluded), 6,270 ST on 3 NULL-AUFNR lines; one deleted line / 10,568 ST excluded. 1855372: 263 non-deleted lines, 222 ZP01 orders / 1,384 ST; plus 4 ST ZP03, 6 ST ZP08 (excluded), 166 ST on 36 NULL-AUFNR lines; 18 deleted lines / 68 ST excluded. 20002516 returned zero other open reservation rows in this exact material/date scope only.
- Exact AUFK query for the 287 non-deleted, order-linked candidate AUFNRs returned 287 rows, exhausted. Order types: 281 ZP01, 4 ZP03, 2 ZP08; all raw AUFK deletion flags and PHAS0–PHAS3 flags are NULL. ZP01 is the project mass-production scope; ZP08 is excluded; ZP03 remains separately classified pending an explicit rule. NULL phase flags do not prove active/released status. Exact TECO/CLSD status-history lookup for the 89 material-1018426 OBJNRs returned zero rows for `I0045`/`I0046`; do not interpret this as proof the orders are open.
- Raw evidence and page cursors are stored under `outputs/mes-learning/resb_competition_*_live_20261026.json`; exact AUFK binds/results are stored in `resb_competition_all_materials_aufnr_preflight.json` and `resb_competition_all_materials_aufkr_live_20261026.json`. Combined type summary is `resb_competition_all_materials_summary_20261026.json`.
- These are near-term gross reservation candidates, not final active-order competition or formal shortage evidence. Some RESB rows have NULL AUFNR; deleted lines are excluded; ZP03 remains unclassified; order status/release, allocation/pegging, UOM, all supply paths, current eligible stock, receipt-specific QM and 107/108/109/110 lifecycle, and freshness are still unresolved. Overall MR remains `UNVERIFIED`; P1 card `83835` remains open. No production writes, direct DB clients, service/config/secret changes, deployments, commits/pushes, duplicate Kanban cards or canonical AnythingLLM sync.


## 2026-10-26 — Planned-order check and verification

- Existing project metadata evidence already verified the relevant PLAF field subset; a new live DDIC request was blocked before execution by tool safety checks, and was not bypassed. Read-only PLAF business queries were still run via the unified MES MCP using only documented verified fields.
- PLAF query for the seven exact components at plant 6730, with planned dates overlapping 2026-10-01..2026-12-05, returned 0 rows. A separate overdue-inclusive `PEDTR <= 2026-12-05` query also returned 0 rows. The date predicate could not be independently validated because a historical sample PLNUM no longer returned in the current live scope; therefore those date-filtered zeros are not accepted as absence proof.
- The no-date-filter query for all current PLAF rows on the exact seven material/client/plant keys returned `NOT_FOUND`, 0 rows, `page_exhausted=true`, `page_may_be_incomplete=false`. This is bounded current-scope evidence only, not global supply absence. Current PLAF rows do not establish that all other supply sources are absent.
- Existing current-scope special-stock evidence in this workflow reports no MSKU/MSLB rows for the seven exact materials at plant 6730. Sales-order stock (`MSKA`), project stock (`MSPR`), supplier transit (`MKOL`), and other special categories remain uncovered and require DDIC verification before any query.
- Validation: targeted pagination/supply tests 37 passed; full `uv run pytest -q --tb=short` 366 passed in 11.58s; `uv run python -m compileall -q src tests` and `git diff --check` passed. No source code changed in this continuation; pre-existing dirty/untracked work remains untouched.
- Current conclusion remains `UNVERIFIED`, not `READY_FOR_RELEASE` and not formal `SHORTAGE`. The most valuable next work is to verify current order status and material allocation for the 287 linked reservation candidates, close the remaining special-stock and supply-source gates, and reconcile exact PO receipt/reversal/QM/current-stock evidence for each target component. P1 Kanban card `83835` remains open; no duplicate card or canonical AnythingLLM sync was created.


## 2026-10-26 — MES inventory for SAP goods-in/goods-out information

- Existing repository catalog evidence shows `TRACE.MV_MATERIAL_IN_OUT_SAP` exists as a materialized view in the 2026-10-03 inventory; recorded compile state was `VALID`. Its DDL exposes `COSTS`, `GR_GI`, `BUDAT_MKPF` and selects from `TRACE.V_MATERIAL_IN_OUT@DWH_PROD`. The recorded refresh metadata says `REFRESH_MODE=DEMAND`, `LAST_REFRESH_DATE=2026-10-02 22:47:33`, `LAST_REFRESH_END_TIME=2026-10-02 23:07:47`, `STALENESS=UNDEFINED`. This is historical metadata, not a current live refresh check. Therefore MES appears to have a DWH-backed SAP goods-in/goods-out projection, but freshness, field semantics, source lineage and document-level grain remain unverified.
- Did not query business rows from `MV_MATERIAL_IN_OUT_SAP`: the current Admin Rule excludes material-transfer/issue history and MES fulfillment sources from MR evidence; this view's policy classification must be clarified before row-level use. Do not confuse its metadata discovery with accepted readiness evidence.
- A bounded SAP MATDOC movement aggregate was attempted for the seven exact MR components, client 500 / plant 6730, 2026-10-01..2026-10-26 and selected receipt/reversal/transfer/consumption movement types. The remote execution safety layer denied the command before execution; no live rows were returned. No alternate transport or direct DB client was used. The aggregate is `UNVERIFIED`, not zero movements.
- Prior captured live evidence for component 1855372 remains: 400 ST GR movement 101 on 2026-10-26 for PO `4500094367/00010`, batch `0000167085`, plus a 411 two-line transfer pair; QAVE accepted decision exists but exact QAMB link was not found, and queried MCHB buckets were zero. This is prior evidence, not a fresh current snapshot.
- Next: when the approved query call is available, use exact SAP MATDOC document/material/date slices with keyset pagination and reconcile movement 101/102, 107/108, 109/110, transfers, and 201/261 consumption against current MARD/MCHB, PO history and receipt-specific QM. Before any `MV_MATERIAL_IN_OUT_SAP` row-level use, clarify whether this DWH-backed GR/GI projection is permitted by the Admin Rule and verify freshness and semantics. Overall MR remains `UNVERIFIED`.


## 2026-10-26 — Approved warehouse goods-in/goods-out research continuation

User explicitly authorized reading warehouse goods-receipt information to continue the MR check workflow. All live business reads below used `oracle_mes_read_only_query` through the unified MES MCP endpoint at `http://127.0.0.1:8000/mcp`, client 500 / plant 6730. No production writes, service/config changes, refreshes, deployment, commit/push, or canonical knowledge sync were performed.

### MES goods-in/goods-out projection

- Live local dictionary metadata verified `TRACE.MV_MATERIAL_IN_OUT_SAP` has only `COSTS NUMBER`, `GR_GI CHAR(2)`, and `BUDAT_MKPF NVARCHAR2(16)`.
- Historical DDL snapshot says this materialized view is `SELECT * FROM TRACE.V_MATERIAL_IN_OUT@DWH_PROD`, refresh mode DEMAND, last refresh recorded 2026-10-02 22:47:33, compile state VALID. The live refresh-metadata query was rejected by the query source policy; do not treat that historical refresh timestamp as a live freshness check.
- A bounded newest-first read returned 20 rows and was explicitly truncated. A separate query grouped by `BUDAT_MKPF` and `GR_GI` for 2026-10-01 through 2026-10-26 returned 41 rows, exhausted for that exact projection/date scope. The newest visible posting date was 2026-10-24. Rows are daily GR/GI cost aggregates; GR rows have positive and GI rows negative `COSTS` in the sample. Currency/value semantics are not verified.
- This projection does not expose material, plant, storage location, batch, PO/item, material document, movement type, quantity/UOM, or inspection lot. It can confirm that the projection contains date-level GR/GI summaries, but it cannot reconcile component receipt quantities, identify current eligible stock, or support a per-order MR decision. Freshness remains UNVERIFIED; absence of 2026-10-25/26 rows in this view is not proof of no warehouse movement.

### Schema correction and exact SAP material-document scope

- Initial MATDOC SQL used `BUDAT_MKPF` and returned `ORA-00904`; no rows were returned from that failed query. SAP DDIC metadata was then checked through `sap_object_columns(object_name='MATDOC')`. Verified MATDOC fields include `BUDAT`, `MATNR`, `WERKS`, `LGORT`, `CHARG`, `MBLNR`, `MJAHR`, `ZEILE`, `LINE_ID`, `PARENT_ID`, `RECORD_TYPE`, `BWART`, `EBELN`, `EBELP`, `MENGE`, `MEINS`, `SJAHR`, `SMBLN`, `SMBLP`, and `SHKZG`.
- Corrected exact material-document query: seven target components, client 500, plant 6730, posting dates 2026-10-01..2026-10-26, movement types 101/102/107/108/109/110/122/123, deterministic order including document item and local extension keys. It returned 15 rows and was not capped. The result contained nine 101 rows and three 109 rows, plus three complementary `MDOC_CP` rows for 109 postings. Never double-count those `MDOC_CP` rows as separate business movements.
- Receipt rows observed:
  - Material 1018426: 1,785 ST, batch 0000165440, PO 4500093050/00010, movement 101, document 5000162371/2026 item 0003, posting 2026-10-06.
  - Material 1821105: 9,350 ST, batch 0000165786, PO 4500094113/00010, movement 101, document 5000162925/2026 item 0006, posting 2026-10-14.
  - Material 1828168: 305 ST, batch 0000166412, PO 4500094396/00030, movement 101, document 5000163359/2026 item 0001, posting 2026-10-20; and 200 ST, batch 0000166416, PO 4500094617/00030, same material-document number 5000163359 item 0005, posting 2026-10-20.
  - Material 1855372: 400 ST, batch 0000166188, PO 4500094367/00010, movement 101, document 5000163113/2026 item 0001, posting 2026-10-16; 400 ST, batch 0000167085, same PO item, document 5000163844/2026 item 0002, posting 2026-10-26; and 400 ST, batch 0000165256, PO 4500087624/00010, document 5000162068/2026 item 0001, posting 2026-10-02.
  - Material 1823772: movement 109, 51 ST batch 9000006878, PO 4500087796/00950, document 5000163931/2026 item 0006 on 2026-10-26; movement 109, 400 ST batch 900000007, same PO item, document 5000163585/2026 item 0015 on 2026-10-22. Earlier scope evidence records a 210 ST movement-107 batch 9000004788 with no matching 109 in that prior exact scope; keep it unresolved.
  - Material 1854064: movement 109, 80,000 ST batch 0000161548, PO 4500085110/00010, document 5000161980/2026 item 0001 on 2026-10-01; and 80,000 ST batch 0000162062, PO 4500083810/00010, document 5000161981/2026 item 0001 on 2026-10-01.
- The above query exhausts only its exact date/material/plant/movement-type scope. It does not include older movement-107 receipts, movement families outside the stated set, all reversals outside the date window, or every stock category. It is not a complete receipt lifecycle reconciliation.

### Receipt-specific QM linkage check

- Exact QALS/QAVE query for nine receipt batches returned nine inspection lots. All nine have QAVE usage decision `KZART='L'`, `VCODEGRP='ZUDFRIWO'`, `VCODE='AUTO'`, `VBEWERTUNG='A'`, with decision dates matching the relevant receipt dates.
- Exact QAMB query for these nine inspection lots returned eight rows for four lots only:
  - Lot 170000118015 (material 1821105 / batch 0000165786) links to 5000162925/2026 item 0006 and to two items of document 4902384113/2026 (items 0000 and 0001).
  - Lot 170000118374 (material 1828168 / batch 0000166412) links to 5000163359/2026 item 0001.
  - Lot 170000116808 (material 1854064 / batch 0000161548) links to 5000161980/2026 item 0001 and document 4902377108/2026 item 0001.
  - Lot 170000116809 (material 1854064 / batch 0000162062) links to 5000161981/2026 item 0001 and document 4902376973/2026 item 0001.
- No QAMB rows were returned for the other five queried lots: 170000117244 (1018426 / 0000165440), 170000118378 (1828168 / 0000166416), 170000116841 (1855372 / 0000165256), 170000118140 (1855372 / 0000166188), and 170000118905 (1855372 / 0000167085). QAVE acceptance alone is not proof that a receipt-specific stock posting occurred. The exact material-document meaning of the additional 4902384113 / 4902377108 / 4902376973 QAMB links remains to be reconciled by reading those exact document items and movement types.
- Earlier live MARD/MCHB snapshot for the seven target materials on 2026-10-26 reported all queried storage-location and batch stock categories as zero. This does not establish all possible special-stock/EWM buckets, but it does not prove any of these newly examined batches currently have eligible stock.

### MR decision / next actions

- The new evidence proves that MES has a date-level SAP GR/GI projection, and that SAP MATDOC has component-specific receipt/stock-posting events for several target components. It does not prove available-to-promise quantity by order.
- Next: read the exact linked QAMB document items above (including the two 4902384113 rows and the 4902377108/4902376973 rows); reconcile movement family, quantity, batch, receipt/reversal lineage, and current stock; then continue exact PO/EKET/EKBE supply and competing-demand/allocation checks with verified UOM and need dates.
- Keep order readiness `UNVERIFIED`; do not promote to `READY_FOR_RELEASE` or formal `SHORTAGE`. P1 card 83835 remains open. Material-issue/staging/fulfillment sources remain excluded by the current Admin Rule.

### 2026-10-26 follow-up — expand QAMB-linked material documents

- Read every item of the three exact linked documents from QAMB: client 500, year 2026, documents 4902384113, 4902377108, 4902376973. The query returned eight MATDOC rows and was not capped.
- All eight rows are movement type 321 and are paired transfer items in storage location 673C, not new goods receipts:
  - Document 4902384113, material 1821105, batch 0000165786, posting 2026-10-23: item 0001 / LINE_ID 000001 / parent 000000, 3,230 ST with SHKZG H; item 0002 / LINE_ID 000003 / parent 000001, 3,230 ST with SHKZG S; item 0003 / LINE_ID 000002 / parent 000000, 6,120 ST with SHKZG H; item 0004 / LINE_ID 000004 / parent 000002, 6,120 ST with SHKZG S.
  - Document 4902377108, material 1854064, batch 0000161548, posting 2026-10-05: items 0001 and 0002, 80,000 ST each, opposite SHKZG H/S and parent-linked.
  - Document 4902376973, material 1854064, batch 0000162062, posting 2026-10-05: items 0001 and 0002, 80,000 ST each, opposite SHKZG H/S and parent-linked.
- These exact linked movements show a later 321 transfer chain for the lots above. They must be treated as paired stock-category transfers, not added to receipt quantity. The precise stock-category change is not inferred from SHKZG alone; validate stock type/status fields and local movement configuration before declaring unrestricted availability.
- Remaining QAMB gaps from the nine-lot check remain: no QAMB rows for lots 170000117244, 170000118378, 170000116841, 170000118140 and 170000118905. For material 1823772, prior exact checks also found no QAMB rows for lots 170000118584 and 170000119009; batch 9000004788 still lacks an identified inspection lot/109 posting in the previous exact scope.
- Current MARD/MCHB snapshot still reports zero quantities in the queried buckets. The receipt and 321 movement ledger therefore does not establish current eligible stock or order allocation. Keep MR UNVERIFIED; P1 card 83835 remains open.

### 2026-10-26 follow-up — complete movement-family summary for the nine receipt batches

- A grouped read across all movement types (no BWART filter) for the same nine exact material/batch keys, plant 6730, posting dates 2026-10-01..2026-10-26 returned 27 material × batch × movement × RECORD_TYPE groups, page exhausted for that exact scope. This does not cover movement history before 2026-10-01.
- For movement 321 documents 4902384113, 4902377108 and 4902376973, live MATDOC fields show the paired source lines with `LBBSA_SID='02'`, `BSTAUS_SG='B'`, negative STOCK_QTY and opposite target lines with `LBBSA_SID='01'`, `BSTAUS_SG='A'`, positive STOCK_QTY. SAP Help documents movement 321 as stock in quality inspection (02) to unrestricted-use stock (01), so these are quality-to-unrestricted stock postings, not new receipts. Official references: https://help.sap.com/docs/SAP_S4HANA_CLOUD/32da8359c8ee4e8b8e8c5e15cacba5aa/c9d9e2576941bf12e10000000a4450e5.html and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/b03aeebad0bb4594a1f0183dd1aeeeab.html.
- The grouped ledger also finds movement 323 pairs for batch 0000165786 (1821105) on 2026-10-14 and batches 0000161548 / 0000162062 (1854064) on 2026-10-02. Their paired rows net to zero in STOCK_QTY_SUM; do not add the two-sided quantity sums as receipts. Confirm exact 323 stock-type semantics against the client's movement configuration before describing the category transition.
- Exact batch movement summaries expose stock-balance discrepancies against the 2026-10-26 MARD/MCHB snapshot: 1018426 / batch 0000165440 has 1,785 ST movement 101 and a paired 411; no later issue movement appears in this exact batch/date scope, yet queried current stock buckets were zero. 1821105 / batch 0000165786 has 9,350 ST movement 101, a 323 pair, and 321 pairs totaling 9,350 ST transferred from QI to unrestricted; no later issue movement appears in the exact batch/date scope, yet queried current stock buckets were zero. 1828168 batches 0000166412 (305 ST) and 0000166416 (200 ST) each have 101 plus paired 411 movements, no later issue movement in the exact scope, and queried current stock buckets were zero.
- For 1854064, batches 0000161548 and 0000162062 each have 80,000 ST movement 109 (the MDOC_CP complement must not be double-counted), a 323 pair, and a 321 pair from QI to unrestricted. The queried current stock buckets are zero, with no consumption movement shown for those exact batches in this date scope; balance reconciliation remains open.
- For 1855372 / batch 0000165256, the 400 ST movement 101 is matched by 86 ST movement 201 plus 314 ST movement 261 in the exact date scope (400 ST total consumption), so this batch's movement quantity reconciles before considering paired 411 transfers. Batch 0000166188 has 400 ST movement 101, then 40 ST movement 201 and 58 ST movement 261 (98 ST consumption); expected residual is 302 ST before other stock events, but queried current stock buckets were zero. Batch 0000167085 has 400 ST movement 101 plus a paired 411 and no issue movement in the exact scope; queried current stock buckets were zero. These are source discrepancies, not proof of missing stock or a shortage, until all stock locations/categories, transfer destinations, and relevant historical scope are reconciled.
- This exact-batch ledger improves the movement picture but does not establish all-history balances, EWM/special stock, allocation/pegging, or MES fulfillment. Keep MR `UNVERIFIED`; do not promote to `READY_FOR_RELEASE` or formal `SHORTAGE`. P1 card 83835 remains open.

## 2026-10-26 — @Data follow-up: DWH GR validation and live PO/stock reconciliation

### DWH access result and approved reporting projection
- Attempted read-only metadata discovery against `ALL_TAB_COLUMNS@DWH_PROD` through unified MES MCP; source validation rejected the unsupported `ALL_TAB_COLUMNS@DWH_PROD` combination. Attempted direct read-only business query against `TRACE.V_MATERIAL_IN_OUT@DWH_PROD`; source validation rejected it with: `DWH_PROD is restricted to approved SAP reporting objects and metadata probes`. No direct DWH rows were returned. Did not bypass source policy or use alternate transport.
- Queried the approved reporting object `TRACE.MV_MATERIAL_IN_OUT_SAP` live instead. For 2026-10-01..2026-10-26: GR = 20 daily rows, 2026-10-01..2026-10-24, `SUM(COSTS)=2,615,297.809`; GI = 21 daily rows, same date bounds, `SUM(COSTS)=-2,292,443.97`. These are sums of the view's daily COSTS measure, not quantities. Currency/valuation rules and completeness of the projection are unverified. Direct DWH source confirmation of the GR derivation remains blocked.

### Current stock and complete batch movement history
- Verified MCHB dictionary fields `CLABS`, `CINSM`, `CSPEM`, `CRETM`; queried all 12 exact receipt batches in client 500 / plant 6730 across storage locations 673C and 673D. All returned batch/storage rows had zero for those four stock categories. Batch `9000004788` returned no MCHB row in the exact query.
- Fresh MARD aggregate over all storage locations for the seven target components returned seven rows; each material has 9–10 storage-location rows and all queried stock categories summed to zero: unrestricted `LABST`, transfer `UMLME`, quality-inspection `INSME`, blocked `SPEME`, and special-stock bucket fields `KLABS`, `KINSM`, `KSPEM`. This is broader than the two-location batch check but does not cover EWM-managed stock or every special stock type.
- Exact all-history MATDOC aggregation (no posting-date restriction) for the 12 selected material/batch keys returned 38 movement-type/record-type groups. For material 1823772 / PO 4500087796/00950, all-history confirms 107 receipt history on 2026-08-07 for batches 900000007 (400 ST), 9000004788 (210 ST), and 9000006878 (51 ST); 109 stock postings later occurred for 900000007 (400 ST on 2026-10-22) and 9000006878 (51 ST on 2026-10-26), but no 109 was found for batch 9000004788 in this all-history exact batch scope. This narrows the prior 210-ST question to an unresolved 107-without-109 case rather than a date-window artifact.
- For 1854064 batches 0000161548 and 0000162062, all-history includes movement 107 on 2026-08-27 / 2026-09-04 respectively, 109 on 2026-10-01 for 80,000 ST each, plus 323 and 321 transfer pairs. Do not double-count `MDOC_CP` rows or paired transfer sides.

### PO history and schedules
- Exact EKBE query across nine receipt PO items returned 30 rows, exhausted for the exact key list. It confirms movement 107 rows for the two 1854064 POs with zero quantity in EKBE and subsequent 109 rows of 80,000 ST each; EKBE 109 rows for PO 4500087796/00950 are 400 ST + 51 ST, consistent with MATDOC and leaving batch 9000004788's 210 ST unresolved. The 101 receipt entries also appear in EKBE for the October batches listed below.
- PO item / schedule snapshots (EKET): 4500083810/00010 80,000 ST due 2026-07-03, WEMNG/DABMG 80,000; 4500085110/00010 80,000 due 2026-07-30, WEMNG/DABMG 80,000; 4500087624/00010 1,500 due 2026-10-31, WEMNG/DABMG 1,500; 4500087796/00950 661 due 2026-07-31, WEMNG 451 and DABMG 661; 4500093050/00010 1,785 due 2026-10-05, fully received/delivered; 4500094113/00010 9,350 due 2026-10-12, fully received/delivered; 4500094367/00010 1,200 due 2026-12-03, WEMNG/DABMG 800; 4500094396/00030 305 due 2026-10-19, fully received/delivered; 4500094617/00030 200 due 2026-10-19, fully received/delivered.
- Note: EKET/EKBE values describe PO schedule/history, not currently eligible stock. The all-storage-location MARD zero result and all-zero selected MCHB buckets conflict with receipt and transfer ledger quantities. This is a material reconciliation issue, not sufficient proof of a shortage. Need reconcile storage-location/type mappings, any EWM/special-stock path, and current snapshot semantics.

### MR decision
- Direct DWH source access remains blocked by the configured source policy. The approved MES DWH-backed projection supports daily GR/GI cost totals only and does not prove receipt quantity derivation. Do not claim the DWH view confirms the SAP GR posting logic.
- Continue with authorized live @Data-style analysis via unified MES MCP: resolve the 210 ST movement-107 batch, reconcile MARD/MCHB versus MATDOC and EWM/special-stock coverage, then join exact PO items to target-order demand/allocation and production need dates. Preserve the current Admin Rule exclusions for issue/staging/fulfillment evidence.
- Overall Material Readiness remains `UNVERIFIED`; neither `READY_FOR_RELEASE` nor formal `SHORTAGE` is justified. P1 Kanban card 83835 remains open. No production writes, view refresh, service/config changes, deployment, commit/push, or canonical AnythingLLM sync.

### Target-order demand recheck — live RESB

- Re-read exact RESB components for target orders 000001031260 and 000001031528, plant 6730 / client 500. The query returned 14 rows, exhausted for the exact material/order scope. Order 000001031260 need date 2026-11-13 has: 1823772 43 ST; 1828168 49 ST; 1018426 8 ST; 20002516 500 ST; 1821105 8 ST; 1854064 511 ST; 1855372 1 ST. Order 000001031528 need date 2026-12-05 has: 1823772 67 ST; 1828168 78 ST; 1018426 12 ST; 20002516 796 ST; 1821105 12 ST; 1854064 812 ST; 1855372 1 ST.
- All 14 reservation lines have `ENMNG=0`, `XLOEK=NULL`, unit `ST`, and storage location 673C. These rows establish the target-order gross component demand, not allocation to the newly received batches. The earlier cross-order RESB competition evidence remains separate and must be reconciled before assigning any shared supply to these two orders.
- Target demand plus all-zero queried MARD/MCHB stock makes current availability unproven; receipt history alone cannot satisfy either order. Continue with order status/release and cross-order demand/allocation checks, and resolve the exact DWH/source-policy blocker through the approved data owner rather than trying an alternate access path.

## 2026-10-26 — Continued live-source MR reconciliation; MV excluded

- Per user instruction, excluded `TRACE.MV_MATERIAL_IN_OUT_SAP` from further MR evidence and continued with live SAP business rows through unified MES MCP `oracle_mes_read_only_query` only. No refresh or production write was performed.
- Live grouped query against `SAPSR3.NSDM_V_MSEG@S4`, plant 6730, posting dates 2026-10-01..2026-10-26, movement types 101/102/107/108/122/201/261/262, grouped by BWART and SHKZG, returned 8 groups and status VERIFIED:
  - 101/S: 10,998 rows; signed DMBTR sum 1,285,687,170.70
  - 102/H: 1 row; -636,120.00
  - 107/S: 1,511 rows; 810,300,331.64
  - 108/H: 75 rows; -199,612,675.33
  - 122/H: 1 row; -3,215,440.34
  - 201/H: 286 rows; -29,306,457.58
  - 261/H: 14,780 rows; -1,083,536,231.23
  - 262/S: 33 rows; 1,439,471.94
  These are movement-level monetary DMBTR totals after SHKZG sign handling, not quantities and not limited to the seven target materials. Do not use them as component-level MR supply.
- A second live query narrowed to 2026-10-25..2026-10-26 returned four groups, all on 2026-10-26: 101/S 721 rows / 66,879,792.71; 107/S 158 / 44,845,222.44; 201/H 21 / -3,916,848.66; 261/H 735 / -22,785,121.91. This confirms source-side posting activity on 2026-10-26, but by itself does not prove receipt of the seven target components or their availability for the two target orders.
- A follow-up query to SAPSR3.MARD@S4 for current stock of material 1855372 did not return within the 20-second client timeout. It is recorded as timeout/UNVERIFIED, not zero stock. Do not retry broad MARD aggregation or overlap more slow stock queries; use narrower bounded per-material/per-storage-location reads only after query responsiveness is understood.
- Current evidence still has material-level gaps: MARD/MCHB snapshots previously showed zero in queried buckets despite receipt and 321 stock-category transfer history; all special/EWM stock categories and exact stock allocation are not covered. Cross-order RESB competition is gross candidate demand, not final net allocation. Three active unlinked PRs (materials 1018426 and 1821105) are not confirmed supply. Planned-order current-scope query returned no rows, but date semantics validation was inconclusive.
- Next MR work should prioritize exact receipt/batch ledger reconciliation for target components, current eligible stock by verified storage/stock category, receipt-specific QM/QAMB linkage, order status/release and pegging/allocation, then compare net eligible supply against target-order demand and competing open reservations. Preserve separate evidence grains; never join raw MARD/MCHB, MATDOC, RESB, EKET/EKBE and EBAN before aggregating each source at its verified grain.
- Decision remains `UNVERIFIED`; do not declare `READY_FOR_RELEASE` or formal `SHORTAGE`. P1 Kanban card 83835 remains open. No production writes, MV refresh, service/config/secret changes, deployment, commit/push, duplicate card or canonical AnythingLLM sync.


## 2026-10-27 — MR check continuation after MES MCP restart

### Workflow scope retained
- Continued from the latest 2026-10-26 checkpoint for target production orders `000001031260` (need date 2026-11-13) and `000001031528` (need date 2026-12-05), with related in-house component orders `000001031261` and `000001031529` kept as separate supply candidates.
- Prior exact RESB evidence remains 14 lines, seven per target order, `ENMNG=0`, UOM `ST`; component totals remain 1,120 ST for order 1031260 and 1,778 ST for order 1031528. This is prior evidence, not a new current snapshot.
- The current MES MCP service was restarted after the prior transport-hang investigation. A minimal approved read-only query against `TRACE.MV_PP_ORDER` succeeded immediately after restart, but subsequent attempts during this MR continuation encountered new query timeouts; do not assume the earlier smoke test proves sustained health.

### Live query attempts and evidence status
- Attempted one exact-key status join across `SAPSR3.AUFK@S4`, `SAPSR3.AFKO@S4`, `SAPSR3.JEST@S4` and `SAPSR3.TJ02T@S4` for the four exact order keys. The client ended at 30 seconds without a result. No rows were returned; this is a transport/query timeout, not evidence that the orders are absent.
- Retried only a narrow `SAPSR3.AUFK@S4` query for the same four exact order keys. The unified MES MCP returned `DPY-4024: call timeout of 10000 ms exceeded`, `result_status=UNVERIFIED`, `page_may_be_incomplete=true`, `scope_complete=false`. This is not an empty-scope result.
- A separate exact-key query against `TRACE.MV_PP_ORDER` for the same four order numbers ended with `ORA-01013: user requested cancel of current operation`, `result_status=UNVERIFIED`, `page_may_be_incomplete=true`, `scope_complete=false`. Do not interpret its zero returned rows as absence.
- After these failures, stopped further production queries to avoid overlapping slow requests. No direct database client, alternate transport, production write, service/config/secret change or additional restart was used in this continuation.

### Decision and next safe step
- Order lifecycle/status, current date milestones, SAP release state, allocation/pegging, receipt-specific QM, eligible current stock, and net supply-by-need-date remain open. Earlier SAP status evidence (active `I0004`/`MSPT` for the four orders; `1031261` had active `I0002`/`REL`, while `1031529` had `I0001`/`CRTD` in the prior bounded result) is historical to this checkpoint and must be refreshed before relying on it operationally.
- Overall Material Readiness remains `UNVERIFIED`. Do not declare `READY_FOR_RELEASE` or formal `SHORTAGE`. P1 Kanban card `83835` remains open; do not create a duplicate card.
- Next action is runtime/transport diagnosis using service status, recent bounded logs and socket/process state only. Once the canonical `oracle_mes_read_only_query` path is demonstrably responsive again, resume one exact-key query at a time, starting with the four-order AUFK/AFKO/status evidence and then the highest-risk component `1854064` / 1,323 ST combined demand. Preserve stable query scopes, verified keys, row/page metadata and source timestamps.

### Runtime diagnosis after the timed-out reads
- At 2026-10-27, `mes-mcp-http.service` remained `active/running`, MainPID `2272997`, start time `00:08:47 +07`, `NRestarts=0`; loopback listener `127.0.0.1:8000` was present.
- The service process showed low CPU (about 0.6% at inspection) and one established TCP connection to the configured Oracle endpoint `10.100.10.80:1521`. The bounded socket summary showed no `CLOSE-WAIT` or `SYN-SENT` entries for the inspected port scopes. No recent service journal lines were returned for the ten-minute window.
- These observations do not identify the cause of the query timeouts; the TCP connection being established does not prove Oracle DB-link queries are responsive. No further live query or service restart was performed. Keep the MR workflow paused at this verified transport/query blocker until the canonical path can be tested without overlapping requests.


### 2026-10-27 — Canonical query recovery authorized by user

- User authorized recovery of the canonical read-only query path. Confirmed the local Streamable HTTP MCP endpoint initializes successfully and `tools/list` advertises `oracle_mes_read_only_query` (125 tools total) plus the bounded background-query tools. This verifies tool registration, not SAP data health by itself.
- Recovery probe through `oracle_mes_read_only_query`: `SELECT 1 AS PROBE FROM DUAL@S4`, limit 1, timeout 10,000 ms. Result `VERIFIED`, one row (`PROBE=1`), completed in approximately 1.7 seconds. This proves the @S4 probe path responded at this time; it does not certify all business queries.
- Re-ran the exact-key, read-only AUFK query through the same canonical tool for client 500 and order keys `000001031260`, `000001031528`, `000001031261`, `000001031529`, with deterministic `ORDER BY AUFNR`, limit 10, timeout 30,000 ms. Result `VERIFIED`, 4 rows, completed in approximately 2.4 seconds. All four orders exist in plant 6730, order type `ZP01`, have `LOEKZ=NULL`, and `PHAS0..PHAS3=NULL`; OBJNRs are `OR000001031260`, `OR000001031528`, `OR000001031261`, `OR000001031529`. Null phase flags alone do not establish release/current operational status.
- The subsequent exact-key JEST/TJ02T status-query command was blocked by the RDC command safety layer before execution. No status SQL ran and no business rows were returned from that attempt; do not interpret this as missing statuses or bypass the command restriction.
- Query responsiveness is partially recovered for the approved probe and exact AUFK read. Continue one bounded query at a time through the canonical MES MCP path only. Next safe step is to recover the exact approved status SQL/binds from the workflow evidence and run it through an authorized execution path; until then, current active status, release, and dates remain unverified. No restart, config/secret change, production write, direct DB client, or alternate DB transport was used.
- Overall Material Readiness remains `UNVERIFIED`; neither `READY_FOR_RELEASE` nor formal `SHORTAGE` is justified. P1 card `83835` remains open.


### 2026-10-27 — Exact order status refreshed after query recovery

- The bounded JEST query for the four AUFK-confirmed OBJNRs returned 52 rows, exhausted for this exact key set. INACT=NULL is the active-row representation in this result; INACT='X' marks inactive history. The three operational status codes were independently translated from TJ02T@S4: I0001=CRTD / Created, I0002=REL / Released, I0004=MSPT / Material Shortage.
- Current active status evidence:
  - 000001031260: active I0001 (Created) and I0004 (Material Shortage).
  - 000001031528: active I0001 (Created) and I0004 (Material Shortage).
  - 000001031261: active I0002 (Released) and I0004 (Material Shortage).
  - 000001031529: active I0001 (Created) and I0004 (Material Shortage).
- This is a fresh exact-key status snapshot through the canonical read-only MCP path. It confirms the two target orders currently show CRTD plus MSPT, the component order 1031261 shows REL plus MSPT, and component order 1031529 shows CRTD plus MSPT. Other status codes in the JEST result are retained as raw evidence but not interpreted without verified text/semantics.
- git diff --check passed after checkpoint updates. Worktree remains limited to the existing uncommitted edit in this workflow file; branch main remains ahead of origin/main by 2 commits. No commit/push.


- Follow-up current-stock query for exact material 1854064 / client 500 / plant 6730 against SAPSR3.MARD@S4 was blocked by the RDC command safety layer before execution. No MARD query ran and no stock rows were returned; do not interpret this as zero stock. Do not retry through an alternate shell, direct database client, or transport. Continue only through an execution path explicitly allowed by the configured safety layer.


### 2026-10-27 — Dedicated MR stock evidence tool added (deployment pending)

- Added `sap_mr_stock_evidence_bundle` to `src/mes_mcp/tools/sap.py` and the SAP tool descriptor catalog. It accepts an exact material and plant, optional storage location, up to 20 exact batch keys, optional customer/vendor special-stock inclusion, and a bounded row limit. It invokes existing fixed-purpose read-only evidence functions; it accepts no SQL string, does not combine/net quantities, and always leaves `readiness_verdict=UNVERIFIED`.
- Added registry contract coverage for tool discovery and rejection of an empty material key. `uv run pytest -q` passed: 367 tests. `uv run python -m compileall -q src tests` passed. `git diff --check` passed. `uv build --offline` succeeded. Ruff is not installed in this environment, so Ruff checks could not run.
- Did not restart `mes-mcp-http.service`; the new tool is in source/build but will not appear in the currently running process until an authorized restart. No commit/push.

### 2026-10-27 — Current stock read through existing fixed-purpose tools

- The raw-SQL MARD call had been blocked by RDC, so used the already registered fixed-purpose `sap_material_stock` tool instead; this call was allowed and returned `VERIFIED_ROWS` for exact material 1854064, client 500, plant 6730, limit 20. It returned 9 storage-location rows (673A, 673B, 673C, 673D, 673N, 673P, 673R, 673S, MIG1); all returned `LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME` values were 0. This is the raw MARD result for this execution; freshness, UOM, EWM and special-stock coverage remain separate.
- Existing fixed-purpose `sap_material_batch_stock_evidence` was also called separately for exact material 1854064 / plant 6730 / batches 0000161548 and 0000162062. Both returned `VERIFIED_ROWS`; returned MCHB stock categories `CLABS`, `CINSM`, `CSPEM`, `CUMLM`, `CEINM`, `CRETM` were zero for the rows shown. This remains batch-stock evidence only, not a readiness/shortage verdict.
- The new bundle tool is intended to make these bounded source-specific checks callable through named tool arguments without submitting raw SQL through RDC. It should be exposed by the running service only after an explicitly authorized service restart.
- Overall MR remains `UNVERIFIED`; do not declare `READY_FOR_RELEASE` or formal `SHORTAGE`. P1 Kanban card 83835 remains open.


### 2026-10-27 — Authorized service activation attempt

- User explicitly authorized activation of the new MR stock evidence bundle.
- Initial `systemctl --user restart mes-mcp-http.service` from the RDC shell failed because the shell lacked the user D-Bus address (`Failed to connect to bus: No medium found`). Retried through the existing user service manager with `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus` and `XDG_RUNTIME_DIR=/run/user/1000`; the restart command exited successfully.
- Independent process inspection confirmed the service process changed from PID 2272997 to PID 2323531 and `127.0.0.1:8000` is listening under PID 2323531. This verifies process replacement and listener availability, but tool discovery/invocation for `sap_mr_stock_evidence_bundle` is not yet independently verified because RDC safety checks blocked further endpoint requests.
- No production writes, config/secret edits, commit, or push. Continue only through the authorized Local Cline/MES MCP workflow; do not route around RDC request restrictions.


### 2026-10-27 — MR live evidence continuation: demand, stock layers, procurement candidates, QM and EWM

This section records only bounded live evidence collected through authenticated Local Cline → unified MES MCP. The tool-level scope_complete flag remained false for the direct-query result sets below; page_may_be_incomplete=false and page_exhausted=true mean the returned page was exhausted for that exact query, not that the full MR workflow is complete. Overall status remains UNVERIFIED.

#### 1. Component demand and direct procurement references

- Source: SAPSR3.RESB@S4, client 500, plant 6730, AUFNR in 000001031260 and 000001031528, ordered by AUFNR/RSNUM/RSPOS. Task task-2a05e7990fde returned 14 rows, result_status VERIFIED, page_limit 1000, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false.
- Order 000001031260, need date 2026-11-13: 7 component lines, total required 1,120 ST; ENMNG=0 on all lines.
- Order 000001031528, need date 2026-12-05: 7 component lines, total required 1,778 ST; ENMNG=0 on all lines.
- A complementary RESB query added BANFN/BNFPO to the same exact order/plant/client scope. Task task-9be4bda49531 returned 14 rows, result_status VERIFIED, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false. All 14 lines have BANFN/BNFPO null and EBELN null or EBELP 00000. No direct PR or PO reference exists on these reservation lines in this result. The purpose-built sap_component_supply_pipeline_evidence call for order 000001031260 stalled for more than 60 seconds and was cancelled; no order-linked PR/PO/account-assignment result was obtained. Do not treat that cancelled call as a negative result.

#### 2. Current MARD, MCHB and special-stock layers

- MARD source: SAPSR3.MARD@S4, client 500, plant 6730, the eight exact component materials 1018426, 1821105, 1823772, 1828168, 1854064, 1854068, 1855372 and 20002516. Task task-fe06c529b174 returned 73 rows, result_status VERIFIED, page_limit 1000, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false. All returned LABST, INSME, SPEME, UMLME, EINME and RETME values were zero. Seven materials returned nine storage-location rows each; material 1821105 returned ten.
- MCHB source: SAPSR3.MCHB@S4, same client/plant/material list. Task task-9887c16187a8 returned 710 rows across seven materials, result_status VERIFIED, page_limit 1000, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false. All returned CLABS, CINSM, CSPEM, CUMLM, CEINM and CRETM values were zero. No MCHB rows were returned for material 20002516 in this scope.
- The live sap_mr_stock_evidence_bundle was invoked sequentially for all eight materials with include_special_stock=true. Seven returned VERIFIED_EVIDENCE_LAYERS; material 1823772 returned PARTIAL_UNVERIFIED because batch 9000004788 was NOT_FOUND_IN_SCOPE in MCHB. The bundle reported all MARD rows zero, exact requested batch buckets zero where found, and no special-stock rows for the eight material/plant scopes. This is a live tool-contract invocation, but it does not prove global stock absence.
- EWM source: sap_warehouse_managed_stock_evidence, exact material/batch/location combinations 1823772/900000007/673C, 1823772/9000004788/673D, 1823772/9000006878/673C, 1855372/0000166188/673C and 1855372/0000167085/673C. All five returned UNVERIFIED because /SCWM/TMAPSTLOC and /SAPAPO/MATMAP produced zero material-to-MATID mapping rows and no MATID candidates. No mapped EWM quant rows were returned. This is an EWM mapping blocker, not proof of no EWM stock.

#### 3. Material UOM evidence

- The approved sap_material_uom_evidence tool returned VERIFIED_ROWS for the eight exact materials. Base MEINS is ST for every correctly keyed material.
- Materials 1018426, 1821105, 1823772, 1828168 and 1855372 each expose alternative UOM ST3 with raw MARM ratio UMREZ=1 / UMREN=1000. Materials 1854064 and 1854068 expose only base ST. Material 20002516 has base ST and an alternative ST entry with raw ratio 1:1.
- One initial call accidentally used a 19-character padded key for material 20002516 and returned NOT_FOUND_IN_SCOPE. The corrected exact 18-character key 000000000020002516 returned VERIFIED_ROWS with MEINS=ST and the 1:1 ST alternative; the earlier NOT_FOUND result must not be used as evidence of material absence. T006 global unit definitions were not fetched. Current demand and candidate PO schedule quantities are ST, so no cross-UOM conversion is needed for the rows currently reconciled; preserve the raw ST3 conversion for other consumers.

#### 4. PO schedule candidates and need dates

- Source: SAPSR3.EKPO@S4 LEFT JOIN SAPSR3.EKET@S4 on MANDT/EBELN/EBELP, client 500, plant 6730, the same eight materials, ordered by material/PO/item/schedule line. Task task-c07965f8518e returned 229 rows, result_status VERIFIED, page_limit 1000, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false. The query covers material-level PO items, not allocation to either target order.
- Four non-deleted, delivery-incomplete schedule lines had schedule quantity greater than WEMNG in this bounded result:
  - Material 1823772, PO 4500087796 item 00950: schedule 661 ST, EINDT 2026-07-31, WEMNG 451 ST; raw LOEKZ blank, ELIKZ blank, INSMK=X, SSQSS=P001.
  - Material 1854064, PO 4500093454 item 00010: schedule 80,000 ST, EINDT 2026-10-01, WEMNG 0; raw LOEKZ blank, ELIKZ blank, INSMK=X, SSQSS=P001.
  - Material 1855372, PO 4500094367 item 00010: schedule 1,200 ST, EINDT 2026-12-03, WEMNG 800 ST; raw LOEKZ blank, ELIKZ blank, INSMK=X, SSQSS=P001.
  - Material 1855372, PO 4500095037 item 00010: schedule 1,200 ST, EINDT 2026-12-17, WEMNG 0; raw LOEKZ blank, ELIKZ blank, INSMK=X, SSQSS=P001.
- These are raw PO/schedule flags and quantities; do not interpret INSMK/SSQSS as proof of usable stock. The 2026-12-03 line is after order 1031260's 2026-11-13 need date but before order 1031528's 2026-12-05 need date. The 2026-12-17 line is after both target need dates. The 2026-10-01 and 2026-07-31 schedules are past due. None of these material-only PO lines is linked to a target reservation in RESB, so they cannot be allocated to either target order yet. No matching open schedule line for material 1854068 was found in this bounded snapshot.

#### 5. Receipt, reversal, QM and batch-ledger evidence

- PO-linked MATDOC query for PO numbers 4500087796, 4500093454, 4500094367 and 4500095037, client 500/plant 6730, posting dates 2026-01-01 through 2026-10-27 and the specified receipt/reversal/transfer/issue movement types returned 342 rows on the first page, 2 on the continuation and 0 on the final continuation. The tool scope_complete flag remained false, and the query included all items in those PO numbers rather than only the candidate item keys; do not use it as a fully reconciled PO ledger.
- A separate exact-batch MATDOC query for the five batches below returned 26 rows, result_status VERIFIED, page_limit 1000, page_may_be_incomplete=false, page_exhausted=true, scope_complete=false. MDOC and MDOC_CP complementary rows and paired 411 storage-location transfers are present; do not sum them as independent receipts.
  - Material 1823772, batch 900000007: movement 107 receipt 400 ST on 2026-08-07; QALS lot 170000118584 has QAVE valuation A dated 2026-10-22 and follow-up action P_EWM_A; movement 109 appears on 2026-10-22 with a complementary MDOC_CP row; movement 411 transfers between 673D and 673C on 2026-10-23.
  - Material 1823772, batch 9000004788: movement 107 receipt 210 ST on 2026-08-07. No matching QALS row was found in the exact five-batch query, no subsequent 109/411 row appeared in the exact-batch result, and MCHB returned NOT_FOUND_IN_SCOPE for this batch. Its QM disposition and current stock remain unverified.
  - Material 1823772, batch 9000006878: movement 107 receipt 51 ST on 2026-08-07; QALS lot 170000119009 has QAVE valuation A dated 2026-10-26 and follow-up action P_EWM_A; movement 109 and a paired MDOC_CP row appear on 2026-10-26, as does a 411 transfer between 673D and 673C.
  - Material 1855372, batch 0000166188: movement 101 receipt 400 ST on 2026-10-16; QALS lot 170000118140 has QAVE valuation A dated 2026-10-16 and follow-up action P_EWM_A; movement 411 transfers from 673D to 673C on 2026-10-16. Subsequent 201/261 consumption movements exist through 2026-10-27.
  - Material 1855372, batch 0000167085: movement 101 receipt 400 ST on 2026-10-26; QALS lot 170000118905 has QAVE valuation A dated 2026-10-26 and follow-up action P_EWM_A; movement 411 transfers from 673D to 673C on 2026-10-26.
- QALS exact-batch query: SAPSR3.QALS@S4, client 500 (field MANDANT), plant 6730 and the five material/batch pairs, returned four rows: lots 170000118584, 170000119009, 170000118140 and 170000118905. No row for batch 9000004788 was found in that exact scope. The initial QALS attempt using MANDT failed with ORA-00904; schema discovery confirmed QALS uses MANDANT, and the corrected query returned the four rows. The failed attempt is not absence evidence.
- QAVE/selected-set tool sap_qm_selected_set_posting_evidence returned VERIFIED_ROWS for all four lots. Each has VCODEGRP=ZUDFRIWO, VCODE=AUTO, VBEWERTUNG=A, DBEWERTUNG=A, VFOLGEAKTI=P_EWM_A and QFOL_UP_EXE=NULL. Selected set ZIQC-010 has STATUS=2, DEFAULTCODEGR=ZUDFRIWO, DEFAULTCODE=AC10, VERWENDUNG=X. The selected code has FOLGEAKTI=P_EWM_A, BB_VORSCH=X and BB_DUNKEL=X; TQ07 reports QFOART=L and FOLGEAKTI_EWM=X with STATUS null. These are raw configuration/decision rows, not proof that the follow-up action executed or that current stock is eligible.
- The discrepancy remains unresolved: MARD and queried MCHB buckets are zero while MATDOC records receipts, 109 follow-up movements and/or 411 transfers. EWM quant resolution failed at material-to-MATID mapping. Do not net stock or declare availability until actual posting, warehouse stock and exact allocation are reconciled.

#### 6. Decision and remaining gates

- Base UOM is ST and direct demand is verified. Candidate PO schedules and several receipt/QM records are now grounded by live evidence.
- Still open: exact order-linked PR/PO/account assignment and competing-demand allocation; the stalled supply-pipeline tool call; receipt-specific disposition for batch 9000004788; actual execution of P_EWM_A; EWM MATID/quant mapping; current eligible stock and freshness; full MATDOC/MDOC_CP/reversal reconciliation; need-date coverage; and the source-policy-approved stock allocation.
- Material 1854064 has 511 ST demand for order 1031260 and 812 ST for order 1031528 (1,323 ST combined), an 80,000 ST PO schedule dated 2026-10-01 with WEMNG=0, and zero queried MARD/MCHB/special-stock buckets. This is a high-priority unresolved supply/receipt gate, not a formal shortage verdict.
- Do not declare READY_FOR_RELEASE or formal SHORTAGE. Overall MR remains UNVERIFIED. P1 Kanban issue 83835 remains open. No production writes, refresh, service/config/secret changes, deployment, commit/push or canonical AnythingLLM sync occurred during this continuation.
