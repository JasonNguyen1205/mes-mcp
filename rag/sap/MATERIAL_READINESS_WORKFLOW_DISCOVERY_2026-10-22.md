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

Existing captured live data supports only the exact bounded scopes and timestamps in the linked artifacts. This cycle did not execute a new production business query because the P1 ledger did not provide a recoverable statement-specific approval record with exact SQL, binds and approved parameters for the outstanding receipt lifecycle/current-balance/QM queries. Do not reconstruct the malformed EKBE statement. Next live reads must use only authenticated mes-mcp__oracle_mes_read_only_query with SELECT/WITH, verified columns, approved exact scope, deterministic pagination and complete result accounting.

## Knowledge propagation and acceptance criteria

- Cline: retain this note in .cline/memory/material-readiness.md and add a dated checkpoint to .cline/task/current.md.
- MES MCP: link this note from rag/sap/RAG_INDEX.md; keep BOM table/API statements explicitly research-candidate until verified.
- AnythingLLM: publish through the existing scripts/knowledge-sync/sync.py workflow; verify target mes-anything workspace attachment and vector rows. File existence or upload response alone is not retrieval acceptance. A semantic retrieval check must find the new note and preserve its UNVERIFIED caveat.
- Multi-case learning: do not promote a general BOM selection or stock/QM rule from one order/receipt cohort. Compare at least two independent orders/receipt chains (target three), include a counterexample, and preserve source/key/page completeness before promotion.

## Open gates and next actions

1. Recover exact approved SQL/binds for the 14-key P1 receipt scope or request explicit approval for each precise replacement query.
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
- Overall MR remains BLOCKED / UNVERIFIED. Exact statement-specific approval/binds for the P1 14-receipt lifecycle/current valuated GR-blocked balance/QM scope remain unrecovered. Do not reconstruct or execute SQL.
- Next safe step is a small authorized Local Cline continuation on existing issue 83835 only: correct the same-EBELN cursor direction and add an assertion that fails on the wrong operator; run the offline pagination test and git diff --check. Retry dispatch only through the authorized Local Cline MCP path after the safety-layer block is resolved. Then return to the exact-query approval blocker; no live data reads until approval is recovered.
- No production writes, service restart, config/secret change, deployment, commit, push, reset, stash, or deletion occurred.
