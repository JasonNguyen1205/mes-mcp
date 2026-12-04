---
is_current: false
category: historical_investigation
event_date: "2026-10-22"
---

# Material Readiness Workflow Discovery — 2026-10-22

**Status:** ACTIVE / UNVERIFIED. This is a research checkpoint, not a release decision.
**Scope:** Cline memory/task continuity, unified MES MCP evidence, SAP BOM/source-selection logic, and AnythingLLM knowledge propagation.

## Confirmed project state

- Existing P1 card 83835 and recovery identifier 63b38 remain the existing work items; do not create duplicate cards.
- The 2026-10-22 P1 checkpoint records 14 exact receipt document/year/item keys, each previously observed as movement 107, total historical movement quantity 929,361 ST. The earlier bounded scope found no 108/109 rows only within its stated dates. It reported 11 MCHB batch rows with zero queried buckets and three absent MCHB rows; this does not reconcile valuated GR-blocked stock.
- A prior EKBE attempt failed with ORA-00904: ZEILE invalid identifier after applying material-document-looking keys to EKBE and ordering by an unverified field. Its zero-row payload is invalid evidence (UNVERIFIED, incomplete page, scope incomplete); never retry unchanged or treat as no history.
- For order 000001030275, the separate bounded 2026-10-22 report records 44 RESB lines/materials, 541,774 ST aggregate open quantity across unlike materials, zero queried ordinary MARD/MCHB buckets, 13 due-date PO schedule lines across nine materials, and seven movement-107 receipt matches totaling 285,562 ST historical movement quantity. Current eligible stock, complete movement lifecycle, receipt-specific QM usage decision, PR coverage, and order-specific allocation were not established.
- Report: /home/jason_nguyen/mes-mcp-validation/material-readiness-order-000001030275-20261022.md
- P1 checkpoint: /home/jason_nguyen/mes-mcp-validation/material-readiness-p1-recovery-checkpoint-20261022.md

## Workflow logic to enforce

1. Resolve MES SO / ORDER_NO to SAP AUFNR using the current Admin Rule; preserve original keys and normalize leading zeros only for comparison.
2. Establish order dates and production version.
3. Establish effective BOM/production-version selection for plant, date, usage, alternative, change state, and lot-size range.
4. Reconcile order-specific RESB demand at material + reservation/item + plant + need-date + UOM grain. Never sum unlike materials into a single-material quantity.
5. Classify each component supply path as in-house or externally procured before judging whether a PR/PO is expected. Missing PO for an in-house component is not a shortage by itself.
6. Trace eligible stock and procurement at exact material/plant/storage-location/batch and PO-item/schedule-line grains. A material-number match alone does not prove order allocation.
7. Reconcile receipts, reversals and follow-on movements, including 107/108 and 109/110 where applicable, without double-counting mirror representations such as MDOC and MDOC_CP.
8. Resolve QM applicability, inspection lot, usage decision and resulting stock posting; a GR or usage-decision text alone does not prove current eligible stock.
9. Prove UOM conversion and supply coverage by each component's need date.
10. Assess MES preparation/kanban/line fulfillment as a separate downstream execution gate, not a substitute for SAP-side supply evidence.
11. Validate query status, exact keys, page/cursor progression, row counts, page_exhausted, page_may_be_incomplete and scope_complete. A timeout, malformed query, empty page or bounded no-match is not proof of absence.
12. Keep READY_FOR_RELEASE, SHORTAGE and UNVERIFIED distinct. With any required gate missing or contradictory, retain UNVERIFIED.

## BOM extraction research from the supplied architecture document

The user-provided document describes the following candidate table/entity model. These are source-derived research claims, not verified against the current installation in this checkpoint:

- MAST: material/plant to BOM assignment, including usage and alternative.
- STKO: BOM header, validity, base quantity/UOM, status and change-number context.
- STAS: alternative-specific item selection; the document warns that joining STKO directly to STPO only by STLNR can mix alternatives.
- STPO: item-level component, quantity/UOM and category; STPU represents sub-items; STZU contains permanent/admin BOM data.
- MKAL production version is a separate selection input linking material/plant/version to BOM usage/alternative, validity and lot-size conditions.
- The document recommends SAP application logic (for example, BOM explosion) or supported CDS/OData interfaces where available because raw persistence-table SQL may not reproduce change-number effectivity, alternative selection, phantom handling, scrap and UOM rounding.
- The document names CS_BOM_EXPL_MAT_V2, CSAP_MAT_BOM_READ, BAPI_MATERIAL_BOM_READ, CDS entities and API_BILL_OF_MATERIAL_SRV. Availability, release/version applicability, parameter semantics and authorization in this local S/4 installation have not been established here. Do not assume a function module/API is callable from the current MCP path.
- The supplied recursive CDS example is illustrative; do not copy it as production code or treat it as a validated BOM explosion.

## Live-data confirmation boundary

Existing captured live data supports only the exact bounded scopes and timestamps in the linked artifacts. This cycle did not execute a new production business query because the P1 ledger did not preserve the exact SQL/binds and verified schema/key evidence for the outstanding receipt lifecycle/current-balance/QM queries. This is a query-evidence gap. Do not repeat the malformed EKBE statement. Next live reads must use authenticated `mes-mcp__oracle_mes_read_only_query` with SELECT/WITH, verified columns and join keys, a bounded justified scope, deterministic pagination, and complete result accounting under the standing MR read authorization.

## Knowledge propagation and acceptance criteria

- Cline: retain this note in .cline/memory/material-readiness.md and add a dated checkpoint to .cline/task/current.md.
- MES MCP: link this note from rag/sap/RAG_INDEX.md; keep BOM table/API statements explicitly research-candidate until verified.
- AnythingLLM: publish through the existing scripts/knowledge-sync/sync.py workflow; verify target mes-anything workspace attachment and vector rows. File existence or upload response alone is not retrieval acceptance. A semantic retrieval check must find the new note and preserve its UNVERIFIED caveat.
- Multi-case learning: do not promote a general BOM selection or stock/QM rule from one order/receipt cohort. Compare at least two independent orders/receipt chains (target three), include a counterexample, and preserve source/key/page completeness before promotion.

## Open gates and next actions

1. Recover or reconstruct the query from verified schema/keys and validate exact SQL/binds for the 14-key P1 receipt scope before bounded execution under the standing MR read authorization.
2. Complete movement lifecycle and current valuated GR-blocked/special-stock reconciliation.
3. Resolve receipt-specific QM applicability, QALS/QAVE/QAMB linkage and resulting stock posting.
4. Establish PR/PO coverage and exact order/component allocation/pegging, with UOM and need-date sufficiency.
5. Verify effective BOM selection using live AFPO/MKAL + MAST/STKO/STAS/STPO evidence and the actual order explosion date/change state; validate across a second order before generalizing.
6. Verify AnythingLLM retrieval, not only document attachment/vector count.
7. Keep P1 unaccepted and overall MR UNVERIFIED until an independent reviewer closes the required gates.


## 2026-10-22 — AnythingLLM propagation and semantic retrieval verification

- Updated the existing knowledge-sync workflow in /home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py to append this checkpoint verbatim to SAP and MES-SAP consolidated documents, include its SHA-256 in provenance, and keep the append idempotent. Added a policy regression test.
- Verification: knowledge-sync policy tests passed (12 passed, 3 subtests); py_compile passed; --dry-run found 7 changed sources; supported sync-only run exited 0 with status completed. Manifest timestamp: 2026-10-22T15:50:47.997618+00:00 (22:50:47 +07). SAP and MES-SAP records are synced; MES record was unchanged.
- AnythingLLM workspace mes-anything / workspace id 2: SAP_INTELLIGENCE updated document attached with 48 vector rows; MES_SAP_INTEGRATION updated document attached with 99 vector rows. Generated documents include the workflow-discovery source record and retain UNVERIFIED wording.
- Semantic query to the AnythingLLM workspace returned HTTP 200 and six sources. Retrieved chunks from both updated consolidated documents contain the new BOM research section and explicitly say the candidate table/API claims are not verified in this installation. The answer named the UNVERIFIED state and remaining stock/QM gates. This is a successful retrieval check for the new content, not a live SAP query or readiness validation.
- Caveat: the raw AnythingLLM chat response included a <think> reasoning block before the answer. Do not expose that block to users; output sanitization remains a separate unresolved issue. No workspace prompt/provider/secret setting was changed.
- Backups preserved before sync: /home/jason_nguyen/mes-mcp-validation/anythingllm-sync-state-before-mr-workflow-20261022-225047.json, SAP_INTELLIGENCE-before-mr-workflow-20261022-225047.md, MES_SAP_INTEGRATION-before-mr-workflow-20261022-225047.md. Knowledge-sync script backup: /home/jason_nguyen/mes-mcp-validation/sync.py.before-mr-workflow-discovery-20261022.
- Overall MR remains BLOCKED / UNVERIFIED. No production business SQL was executed in this knowledge cycle.


## 2026-10-22 22:55 +07 — Runner/card audit and offline EKPO pagination finding

### Task/card safety state
- Local Cline runner status is ok, readiness=true, Streamable HTTP, authentication enabled. A read-only connection diagnostic initially failed when the shell inherited proxy routing; using the documented client with NO_PROXY=10.100.10.156 succeeded. No credentials were printed or changed.
- task_list running and task_list queued both returned empty. For existing issue/card 83835, 24 historical task records were returned; latest task task-50a0d130bd97 is completed (exit 0, finished 2026-10-22T12:55:36Z) and is not active. Existing MR tasks linked to issue d8e4a are terminal; no task is linked to recovery ID 63b38. The /home/jason_nguyen/.cline/worktrees/63b38/mes-mcp worktree is clean; /home/jason_nguyen/.cline/worktrees/83835/mes-mcp was not present.
- Kanban task list for /home/jason_nguyen/mes-mcp has two tasks in review/awaiting review, not running; one is a separate MCP runtime diagnostic. Existing MR plan plan-5f0017685b31469c remains draft, approval_required=true, no root task, all five steps pending. No worker or duplicate card was created.
- A small Local Cline continuation was attempted through the official CLI after confirming no running/queued task for issue 83835; the remote execution safety layer blocked the dispatch call. No task was created and no alternate invocation path was attempted.

### Independently verified code-level pagination defect (not live SAP evidence)
- Source: src/mes_mcp/connectors/sap_oracle.py::_keyset_paginate_ebpo_rows.
- Declared sort order is EBELN DESC, EBELP ASC, but the same-EBELN cursor condition is currently EBELP < :cursor_ebelp. For an ascending item key, the next-page comparison must be EBELP > :cursor_ebelp when EBELN is equal.
- The existing offline test fixture returns item 00020 on the next page after cursor item 00010 under the same EBELN, but only asserts that the predicate is before ORDER BY; it does not assert the comparison direction. That fixture row contradicts the current less-than predicate, so the current passing test is a false positive for mixed-direction keyset correctness.
- Independent command uv run pytest tests/test_ekpo_keyset_pagination.py -q passed 6 tests; git diff --check passed. These are offline tests with _sap_rows mocked. The pass does not clear the identified logic defect. No production query was run.
- Do not rely on this helper's page-completeness claim for mixed EBELN DESC / EBELP ASC results until the cursor operator and regression assertion are corrected and independently retested. No source/test file was edited in this cycle.

### Material Readiness decision and next gate
- Overall MR remains BLOCKED / UNVERIFIED. Exact statement/binds and schema evidence for the P1 14-receipt lifecycle/current valuated GR-blocked balance/QM scope remain unrecovered. This is an evidence/query-construction gap, not an approval blocker. Do not reconstruct or execute SQL until the schema, keys, scope, and bounded query plan are validated.
- Next safe step is a small authorized Local Cline continuation on existing issue 83835 only: correct the same-EBELN cursor direction and add an assertion that fails on the wrong operator; run the offline pagination test and git diff --check. Retry dispatch only through the authorized Local Cline MCP path after the safety-layer block is resolved. Resume bounded live reads when the query and tool path are validated; no separate per-query approval gate applies within the standing MR authorization.
- No production writes, service restart, config/secret change, deployment, commit, push, reset, stash, or deletion occurred.


## 2026-10-23 — Current MR evidence continuation (case-scoped; not a release verdict)

**Target:** SAP order `000001030275`, plant `6730`, product `1859739`, planned quantity `11,052 ST`, need date `2026-10-24`. `TRACE.MV_PP_ORDER` verified `GSTRP=2026-10-22`, `GLTRP=2026-10-24`, `GSTRS=2026-10-24`, `GLTRS=2026-10-24`.

### Demand and UOM
- `RESB` returned 44 component lines / 44 material keys; aggregate `BDMNG=541,774 ST`, `ENMNG=0 ST`. Treat the aggregate as cross-material demand, not one component quantity. `MARC.BESKZ=F` for all 44 keys in the captured plant/material scope.
- UOM gate verified for the exact scope: 44 `MARA.MEINS` rows all `ST`; 44 `MARM` rows all `MEINH=ST`, `UMREZ=1`, `UMREN=1`; all captured RESB rows and all 1,970 EKPO rows use `ST`. No conversion mismatch was found in these rows.

### Current stock and procurement
- 411 MARD rows across the captured plant/storage locations for the 44 materials had zero values in the queried standard stock buckets. No nonzero MCHB batch-stock rows were returned in the captured scope. Exact queries for MSKA, MSPR, MSLB, MSKU and MKOL returned no rows for these 44 materials at plant 6730/client 500 (MSPR had one incomplete attempt followed by an exhausted empty retry). These findings narrow the checked stock scope but do not prove global absence outside the predicates or cover every external supply path.
- Four EKPO pages (500 + 500 + 500 + 470) contain 1,970 unique sorted, strictly increasing, non-overlapping PO/item keys for the exact 44-material scope. Post-filtering identifies 199 apparent open PO items across 41 materials; all 199 have `INSMK=X`, `SSQSS=P001`. Deduplicated EKET schedule lines total 19,326,780 ST, including 1,948,582 ST dated on/before 2026-10-24; schedule-line `WEMNG` sums to zero. Schedule quantities are not received/eligible supply.
- Exact target-order PO scope: 13 items; 7 have movement-107 receipt evidence totaling 285,562 ST, and 6 have no EKBE receipt-history row in that exact query (scheduled quantity 1,663,020 ST). EKES has 20 confirmation rows (13 AB, 7 LA). For the six without receipt history, 353,000 ST has AB dates on/before need date and 1,310,020 ST has AB dates after need date. Confirmations are not accepted receipts.
- Separate broader MATDOC scan over the 199 apparent-open PO items returned 9 movement-107 rows totaling 315,760 ST; no 101/102/103/104/105/106/108/109/110 rows were returned in that exact PO-item scan. Do not add this 315,760 ST to the separate historical 14-receipt ledger (929,361 ST) or the target-order PO-item subtotal.
- QALS searches for the nine broader-scope receipt material/batch pairs and nine PO/item keys returned zero rows. This does not establish QM inapplicability; these 107 receipts are not counted as eligible supply.

### Priority components
Materials `1808896`, `1817630`, and `1826202` each have 11,052 ST RESB requirement, no current open PO candidate or active PR row in the captured exact scopes, and zero captured MARD/MCHB stock. Historical procurement exists for all three; it must not be mistaken for current supply. `1826202` has a historical 15,000 ST receipt → 109 → QALS/QAVE/QAMB chain and later 321/411 movements, but current stock is zero and allocation to this order is unverified.

### Source exclusions and decision
The current Admin Rule excludes `TRACE.MV_MATERIAL_ISSUE`, `TRACE.MV_MATERIAL_ISSUE_SMT`, material-transfer/issue history, MES staging/fulfillment views, MI sources and `TRACE.COMPONENT_USED` from current MR evidence. Any previously captured material-issue output is audit-only and must not be used in readiness calculations or decisions.

**Decision remains `BLOCKED / UNVERIFIED`.** Neither `READY_FOR_RELEASE` nor a formal `SHORTAGE` verdict is supported. Remaining gates: receipt-specific QM/release for the nine 107 receipts; complete supply/need-date sufficiency; order-specific allocation/pegging; and any relevant stock/supply categories outside the verified exact scope. The case evidence is at `/home/jason_nguyen/mes-mcp-validation/material-readiness-live-evidence-20261023.json`, with the checkpoint and component matrix in the same validation directory.

### Current query governance
Execute bounded live reads under the standing Material Readiness authorization when they fall within its defined scope. Use Local Cline → unified MES MCP `oracle_mes_read_only_query`, SELECT/WITH only, verified columns, bounded deterministic pagination, raw evidence retention, and no direct DB/SAP-client/sap_query bypass. Production writes and configuration changes remain outside this read-only research scope.


## SAP query latency and decomposition — 2026-10-25

Official SAP guidance reviewed:
- SAP HANA Cockpit 2.0 SP 18, “Monitor and Analyze Statements with SQL Plan Cache” (accessed 2026-10-25): https://help.sap.com/docs/SAP_HANA_COCKPIT/afa922439b204e9caf22c78b6b69e4f2/68538ddcbd33440c9fe4bceea1f170f4.html. Plan cache provides execution counts, runtime and lock/wait statistics for identifying slow or frequently executed statements.
- SAP HANA Troubleshooting and Performance Analysis Guide, “Analysis of Critical SQL Statements” (accessed 2026-10-25): https://help.sap.com/docs/SAP_HANA_PLATFORM/bed8c14f9f024763b0777aa72b5436f6/d40b7097811a4b82ac46d491e9044bac.html. Inspect execution-plan operators and data volume; ask whether unnecessary tables/rows are read and whether the optimizer starts from a larger result set than needed.
- ABAP CDS, “CDS Performance” (accessed 2026-10-25): https://help.sap.com/docs/abap-cloud/abap-data-models/performance. CDS is a useful modeling approach but can still have performance pitfalls; general guidance is not proof that a suitable CDS view exists in this S/4 system.
- SAP HANA Cloud, “View Execution Plans for SQL Statements…” (accessed 2026-10-25): https://help.sap.com/docs/hana-cloud/sap-hana-database-explorer/view-execution-plans-for-sql-statements-procedures-and-anonymous-blocks-sap-hana-cloud-database. Explain Plan is a way to inspect a compiled plan when supported access is available.

Project-specific boundary: HANA plan-cache/execution-plan tools and CDS interfaces are not yet verified as accessible through this project’s SAP S/4 Oracle DB-link. Do not run privileged changes or clear caches. First verify available read-only monitoring and the actual slow layer. Decompose approved reads by material/plant/date/order/document, then fetch related rows by verified keys; use stable keyset pagination until explicit exhaustion. Keep reversal/cancellation and QM links intact. The recent live attempt failed during MCP client initialization after 330 seconds with no rows returned; this is not evidence of an Oracle query timeout or missing material documents. Material Readiness remains UNVERIFIED.


## MCP transport root-cause investigation — 2026-10-25

### Confirmed local evidence
- The long-running server is PID 1820181, started 2026-10-23, with `mcp==1.29.0`, `fastmcp==2.14.1`, `uvicorn==0.52.0`, `starlette==1.3.1`, and `anyio==4.14.2` in its environment before the dependency update.
- At 2026-10-25 12:50:10, the server logged `anyio.ClosedResourceError` at `mcp/server/streamable_http.py:_handle_post_request`, line 545, while `await writer.send(session_message)` ran after the writer had closed. The exception handler then attempted to send an HTTP 500 response after the HTTP response had already completed; Uvicorn raised `RuntimeError: Unexpected ASGI message 'http.response.start' sent, after response already completed.`
- After later traffic stopped around 12:55, the same process continued listening on 127.0.0.1:8000 but new GET/POST initialization probes received no response. Numerous stale `CLOSE-WAIT` sockets were observed. The Oracle TCP socket remained ESTABLISHED, which proves only that the socket existed, not that an Oracle statement was executing.
- This is a transport/session-lifecycle failure, not evidence of an Oracle SQL timeout. Official SDK issue reports describe the same `ClosedResourceError` followed by an invalid second ASGI response; another report describes streamable HTTP initialization hangs and identifies SDK-version/state-dependent behavior. References: https://github.com/modelcontextprotocol/python-sdk/issues/3651 and https://github.com/modelcontextprotocol/python-sdk/issues/3494 (reviewed 2026-10-25).

### Remediation applied to source environment (not yet active in the running process)
- Raised the project's minimum MCP SDK dependency from `mcp>=1.24.0,<2.0.0` to `mcp>=1.30.0,<2.0.0` and updated `uv.lock` to `mcp==1.30.0`.
- Synchronized the development environment to MCP 1.30.0 and ran the targeted tests. The test runner showed the test progress reaching 100% but the RDC execution wrapper did not return a final summary in the captured output; therefore the final pass/fail summary remains unverified pending a clean bounded rerun.
- The existing live server PID 1820181 was deliberately not restarted, in line with the no-restart production-safety rule. Its in-memory runtime still uses the old imported SDK until a separately authorized controlled restart. Do not claim the live endpoint is repaired yet.

### Next verification gates
1. Get a clean bounded test summary and `git diff --check` after dependency update.
2. Verify MCP 1.30.0 against a fresh isolated test server: initialize, list tools, send a valid read-only small query, close session during/after a notification, and confirm no double-response ASGI exception or persistent endpoint hang.
3. After explicit authorization for service restart, restart only the existing MES MCP service using its verified service manager and run a small non-production initialization/list-tools smoke test before any live SAP query. No production data query until MCP health is stable.
4. Only then resume MATDOC slices through unified `oracle_mes_read_only_query`, with deterministic keyset cursors and checkpoints; reconcile receipt/reversal/QM evidence to exhaustion. Material Readiness stays UNVERIFIED until complete.
