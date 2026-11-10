# Material Readiness Mining + ES Discovery Workspace Contract

Updated: 2026-10-28
Status: architecture contract updated; continuous SAP-to-ES ingestion is NOT yet verified active.

## Separate responsibilities

1. **Mining service**: continuously ingest bounded source slices into Elasticsearch; persist scan ID, source/object, query fingerprint, scope/binds, cursor, page count, source timestamp, indexed count, last-success time, and structured failure status. Resume from the last verified cursor. Use idempotent document IDs and bounded retries/backoff. Never treat timeout, an empty page after error, or a missing ES document as proof of business absence.
2. **Discovery task**: read indexed data from ES through the ES-backed MES MCP search tool. It performs research, cross-case comparison, and produces timestamped evidence artifacts. Routine discovery must not bypass ES by re-querying SAP. If the index is missing/stale/incomplete, it records the ingestion gap instead.
3. **Supervisor**: validates evidence and owns canonical RAG/AnythingLLM promotion. Discovery workers must not directly edit canonical knowledge.

## Source and safety boundary

- All live SAP/MES source reads must use the authorized Local Cline workflow and unified MES MCP oracle_mes_read_only_query, SELECT/WITH only, verified columns, approved client/scope, deterministic keyset pagination, and explicit page/time bounds.
- No direct Oracle/SQL*Plus/SAP clients, DB shells, or alternate query wrappers.
- Production access remains read-only. No production writes, MV refreshes, live-view changes, secrets/config changes, deployments, commits, resets, or discarding work.
- The existing MinerWorker must not be activated against SAP until source-client provenance, client filter, date filter, cursor predicates, page-size enforcement, error-vs-empty classification, result persistence, and ES indexing have focused passing tests and independent review.
- Current worktree changes are pre-existing and must be preserved.

## Material Readiness discovery order

1. Production order and complete component demand scope.
2. Material/plant/storage-location/batch stock and eligibility.
3. QM/IQC inspection lot and usage decision.
4. Component → PR → PO item → schedule/confirmation → inbound delivery → GR/reversal.
5. Need-date coverage, with correct UOM, allocation and source timestamps.
6. MES staging/kanban/line fulfillment only after a verified order identity bridge and only from approved sources.

## Evidence labels

Use ES_UNAVAILABLE, NOT_FOUND_IN_INDEX_SCOPE, STALE, INCOMPLETE, QUERY_ERROR, or TIMEOUT for data-pipeline limitations. These labels are not business verdicts. Keep READY_FOR_RELEASE, SHORTAGE, and UNVERIFIED separate. General rules require at least two independent verified cases; target three plus a holdout where feasible.

## Activation acceptance gate

Do not report continuous mining as active until all are independently verified:
- service/process is running and self-recovers after worker failure;
- ES health is healthy and expected indices exist;
- one bounded ingestion run completes through unified MES MCP, stores source-provenance metadata and rows, and can be retrieved from ES;
- cursor/pagination resumes without duplicates or skipped rows;
- query errors/timeouts are not collapsed into empty-success;
- repeated cycles do not overlap and expose last-success/failure/checkpoint status;
- focused tests, compile check, git diff --check, and final worktree review pass.

## Current observations from the 2026-10-28 workspace check

- Elasticsearch HTTP endpoint at 127.0.0.1:9200 returned HTTP 200.
- MES_MCP_ES_ENABLED resolved to true in the project environment.
- The /_cat/indices/mining* response contained the header only; no mining* indices were listed.
- The current MCP process was visible, but no separate SAP-to-ES miner process was visible in the bounded process listing.
- The existing mes-anything-kanban-mining-loop.sh runs a Kanban worker and is not evidence of SAP-to-ES mining.
- After setting the correct user-bus environment, systemd reported mes-mcp-http.service=active, mes-anything-kanban-mining.service=active, and mes-anything-kanban-mining.timer=inactive. The active Kanban loop process was visible. This is not evidence that a SAP-to-ES miner is running.
- Existing mining code contains unsafe/unverified query and pagination paths; it must not be activated for live SAP ingestion until the acceptance gate passes.

Next: repair the ingestion path through the approved task workflow, add focused regression tests, verify one bounded ES ingestion-and-retrieval cycle, then enable a supervised continuous service. Until then, the pipeline is configured in principle but not proven operational.


## 2026-10-28 — Tool contract synchronization checkpoint

- Tool registry and live FastMCP registration are expected to expose 128 tools, including `sap_mr_stock_evidence_bundle`. The bundle collects bounded MARD stock, caller-selected MCHB batch rows, and optional MSKU/MSLB special-stock evidence sequentially; it always returns `readiness_verdict=UNVERIFIED` and explicit missing gates.
- `sap_mine_object` remains a fail-closed placeholder and its public description now states that it does not start a scan. Do not confuse it with a working ingestion worker.
- `sap_query_mined_data` is the ES-backed discovery path and preserves `ES_UNAVAILABLE`, `NOT_FOUND_IN_INDEX_SCOPE`, query errors, cursor and completeness metadata. Current ES health responds HTTP 200, but `/_cat/indices/mining*` returned no mining indices. Therefore discovery data is not yet available from the expected mining index scope.
- The legacy `MinerWorker` is not approved for activation: it contains direct Oracle cursor use, hard-coded client `800`, generic pagination fallback, and can collapse fetch errors into empty-page termination. It must be replaced/adapted to the unified MES MCP read-only query path and verified cursor contract before continuous SAP→ES mining can be enabled.
- Focused contract/mining test checkpoint after the bundle registration: 66 passed, 1 skipped. This does not prove live MCP reload or a production SAP→ES ingestion cycle. No service restart, configuration change, or production write was performed.

## 2026-10-28 — existing ES mining snapshot audit and inventory tool

- Added the read-only MCP tool `sap_mining_inventory`. It lists existing `mining_*` / `mes-sap-mining-*` indices, counts, health, creation time, latest `indexed_at`, client/source-object coverage, and priority MR streams not found in the index. It does not query SAP, create indices, or start ingestion.
- Live Elasticsearch inventory returned three indices / 4,981 documents: AFPO 1,500, AFKO 700, AUFK 2,781; all are client 500 and were indexed on 2026-10-27 UTC. Index health is yellow.
- A read-only join audit found AFPO∩AFKO=690 order IDs, AFPO∩AUFK=450, AFKO∩AUFK=0, and three-way intersection=0. The stored slices do not form a consistent three-table order chain; do not use AUFK status fields as a join for the AFPO↔AFKO slice until scan scope/key coverage is reconciled.
- For AFPO↔AFKO matched orders at plant 6730, the stored snapshot contains 685 joined orders, zero with GSTRP or GLTRP on/after 2026-10-28, and 527 with positive calculated PSMNG−WEMNG and blank ELIKZ. These are historical residual candidates only; not current open demand and not a shortage verdict.
- Priority source streams absent from the ES index scope: RESB; MARA/MARC/MARD/MCHB/MSKU/MSLB; EBAN/EKKO/EKPO/EKET/EKES/EKBE; MATDOC; QALS/QAVE/QAMB; MAST/STKO/STPO/STAS. `NOT_FOUND_IN_INDEX_SCOPE` means missing from this index inventory, not missing in SAP.
- Model runner review: the high-CPU generation runner from the previous sync is no longer present; the embedding runner remains and showed low CPU. No model/Ollama restart was performed.
- Historical finding from this 2026-10-28 audit: the old generic `MinerWorker` path was unsafe (client 800, unbounded fetch, invalid cursor predicates, and errors collapsed into empty pages). That legacy path remains fail-closed; the separate bounded runner was later repaired and registered through `oracle_mes_read_only_query`, as recorded below.

## 2026-10-28 — Worker repair checkpoint

- Replaced the legacy worker direct DB-API scan path with a fail-closed coordinator that accepts only the verified unified-MCP page fetcher from mr_pagination.py, which calls oracle_mes_read_only_query.
- Removed direct Oracle cursor pagination, generic ROWID fallback, unbounded fetchall(), hard-coded client 800, and exception-to-empty-page behavior from the worker implementation. The legacy mine_object compatibility entry point now returns BLOCKED without opening a source connection.
- Added run_scope using bounded keyset pages, DurablePaginationStore, verified completeness metadata, and fail-on-error behavior. When ES indexing is supplied, a page is indexed before its checkpoint advances; deterministic ES IDs make a retry after index-success/checkpoint-failure idempotent.
- Offline tests now cover the retired path being blocked, unified tool routing, complete two-page traversal, query errors, invalid callbacks, and duplicate/non-advancing cursors.
- Historical status at this 2026-10-28 checkpoint: no approved object-specific query builder had yet been registered, so live mining remained blocked. This was superseded by the bounded order-scoped runner and verified live snapshots documented in the 2026-10-29 sections below. The generic `sap_mine_object` tool remains fail-closed; successful scoped runs do not prove every source stream or continuous self-recovery.

## 2026-10-29 — Branch supply mining by SAP procurement type

- The runner classifies each open component from `MARC.BESKZ`, with field/domain metadata verified via `DD03L`/`DD07T`: `E` = In-House Production, `F` = External Procurement, `X` = Both Procurement Types, and blank = No Procurement. Unrecognized nonblank codes remain unclassified rather than guessed. MRP type descriptions are fetched from `T438T` through the unified read-only MCP query and indexed with stable `(MANDT, SPRAS, DISMM)` identity instead of hardcoding client-specific labels.
- For `E` and `X`, the runner uses the unified `oracle_mes_read_only_query` path to query AFKO separately by `PLNBEZ` and a bounded overlapping 360-day basic-date window, paginated by `AUFNR`, and PLAF by material, planning/production plant, and `PSTTR`/`PEDTR` overlap, paginated by `PLNUM`. A live AFPO↔AFKO DB-link join timed out, so the workflow avoids that join and follows each header returned by a complete AFKO scope to AFPO by exact `AUFNR` + `MATNR` + plant. Only AFPO items with `PSMNG > WEMNG` and no final-delivery flag are labelled in-house output candidates; PLAF rows remain planned-order candidates until conversion and allocation are verified. Field names were checked against `SAPSR3.DD03L@S4` on 2026-10-29. Results are indexed idempotently; a query, pagination, or indexing error remains explicitly incomplete.
- For `F` and `X`, the existing EBAN/EKPO → EKKO/EKET/EKES/EKBE branch continues to collect purchase-side candidates. Procurement candidates are not treated as order allocation.
- Live validation snapshot `20261028T194021Z` (client 500, plant 6730, SO 1029568): both open components are `BESKZ=E` (`20007335`, MTART `ZDUA`, DISMM `X0` = `W/O MRP, with BOM Explosion`; `1851960`, MTART `ZNIM`, DISMM `ND` = `No planning`), 2,500 ST open each. The MRP-type texts were read from `SAPSR3.T438T@S4` (client 500, language E), not inferred from code values. These settings plausibly explain why no planned orders were found, but do not prove causality; confirm the intended planning setup with the production-planning owner before changing SAP configuration. The AFKO header and PLAF planned-order scopes both returned `COMPLETED_EMPTY` for each material over 2026-05-02 through 2027-04-27; AFPO output follow-up was therefore not entered. Purchase PR/PO candidates were also 0 in their scoped queries. This is an actionable supply-evidence gap, not proof that the materials have no orders or are globally absent.
- AFPO/AFKO matches are not considered usable supply until production-order system status, timing, receipt/GR, reversals, QM release, and allocation to the component requirement are verified. An empty AFPO/AFKO scope is only scoped evidence and does not establish a global absence or shortage.

## 2026-10-29 — Explicit completed-scope metadata in Elasticsearch

- The runner now writes verified completion metadata to the separate `mining_scope_status` index, queried via `sap_query_mined_data(object_type="SCOPE_STATUS")`. This index records source object, stable scope fingerprint, snapshot ID, scan ID, client/plant/order scope, schema evidence ID, page count, row count, and ingestion timestamp.
- `COMPLETED_EMPTY` is written only after the unified MCP keyset fetcher reports a complete scope and the normalized `MinerWorker` result confirms zero rows. `COMPLETED_WITH_ROWS` records a completed non-empty scope. Errors and incomplete scans do not become empty-success metadata.
- Scope-status documents are pipeline control metadata, not SAP business rows; the inventory endpoint excludes `mining_scope_status` from business-object index counts and source coverage.
- Regression coverage verifies the worker result contract (`total_rows`/`pages_fetched`), empty-vs-non-empty classification, rejection of incomplete scopes, and explicit indexing errors.

## 2026-10-29 — Hourly order-scoped Material Readiness miner

- Added `scripts/material-readiness-mining/runner.py` as a read-only, bounded runner for client 500 and plant 6730. The initial implementation used production order 1029568 and capped PO follow-ups; the 2026-10-29 correction below supersedes those initial defaults. The runner uses the repaired `MinerWorker`/`UnifiedMcpPageFetcher` for RESB, MARA, MARC, MARD, MCHB, QALS, EBAN and open EKPO candidates, plus the existing public MES MCP evidence tools for order plan/BOM, procurement projection, paginated MATDOC, and QM lot links/decision configuration.
- Each cycle uses a unique durable checkpoint snapshot and a stable per-source index identity. Elasticsearch documents are updated in place by stable business key and tagged with `_snapshot_id`; old rows not returned in a new snapshot remain in the index but must be excluded by filtering `_snapshot_id.keyword` to the latest snapshot.
- The runner writes a permission-restricted latest JSON/Markdown evidence report, prunes completed local checkpoint scopes older than seven days, and can add an advisory-only local Ollama synthesis using `qwen3.6:27b` when no other Ollama model is active. The deterministic readiness gate remains `UNVERIFIED`; model output cannot emit READY_FOR_RELEASE or formal SHORTAGE. It never writes to SAP/MES production data.
- Added user units `mes-mcp-material-readiness-mining.service` and `.timer`: hourly, persistent, single-run, bounded to ten minutes, low CPU/I/O priority, 1 GiB memory ceiling, with the ES enable flag explicitly scoped to this worker service.
- Initial live snapshot for order 1029568: RESB 38 rows; 2 open reservation items / 2 materials, total open quantity 5,000 ST. No direct PR/PO reference in RESB; no rows in the scoped procurement projection, 180-day MATDOC search or QALS search for those two materials. MARD returned nine storage-location rows for material 20007335 with LABST/INSME/SPEME all zero, and no MARD rows for material 1851960; MCHB returned no rows. These are scoped evidence gaps and a high-priority follow-up signal, not a shortage verdict.


## 2026-10-29 — bounded MATDOC windows, addressable empty scopes, and phantom-BOM follow-up

- MATDOC lookback ingestion is divided into contiguous, inclusive 90-day windows over the 365-day horizon. Each window uses the verified material/plant/date scope, stable keyset cursor `(BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE)`, and durable page checkpoints. The current runner follows keyset pages until verified exhaustion; a stalled/missing cursor on a limited page, query error, index error, or scope-status error remains incomplete. Movement quantities are not netted during ingestion.
- MATDOC deterministic ES identity now includes `LINE_ID`, `PARENT_ID`, and `RECORD_TYPE` so complementary MDOC/MDOC_CP records for one document item cannot overwrite one another. The runner ensures a mapped source index before querying, including for verified empty scopes. `mining_scope_status` now exposes `scope_id`, `material_no`, date window, storage location, and batch; inventory reports the control index separately from business-source indices.
- When an inspection lot is present, the runner now indexes bounded QAVE usage-decision rows and QAMB inspection-lot-to-material-document links as separate source streams. Their exact lot scope is recorded; no QAVE/QAMB absence is inferred when QALS returns no lot.
- Live MATDOC diagnostics used the authorized Local Cline/MES MCP evidence path and split the 365-day lookback into bounded slices. For materials `20007335` and `1851960` at plant `6730`, the checked windows 2025-10-29–2025-12-31, 2026-01-01–2026-03-31, 2026-04-01–2026-06-30, 2026-07-01–2026-09-30, and 2026-10-01–2026-10-29 all returned verified empty results without truncation or query errors. This establishes no MATDOC rows in those checked scopes, not zero current stock or a formal shortage.
- Verified `MARC.SOBSL=50` at plant 6730 through `T460A` and the plant-specific `T460T` text: **Phantom assembly** for both materials. The indexed BOM for `20007335` (`00008629`, alternative `01`) contains active child items `1837943` and `20007312`, each `1 ST`. The indexed BOM for `1851960` (`00007849`, alternative `01`) contains only a text item and no active material component row. Its parent BOM item is `POSTP=N` (non-stock), while the order still has a residual RESB row of 2,500 ST for `1851960`. Treat this as a BOM/order-component lineage and classification anomaly to investigate; do not infer shortage or change SAP configuration.
- Order staging evidence for `1029568` reports missing-warning/transfer flags for `1851960` in both final-assembly and MI fulfillment projections. This is a MES-side readiness signal but does not by itself reconcile quantity, source classification, or phantom/non-stock semantics; Material Readiness remains `UNVERIFIED`.
- Regression tests cover empty-index creation, material-addressable scope metadata, MATDOC window boundaries, stable MATDOC keys, and QAVE/QAMB keyset builders. Final verification after these changes: full suite **472 passed, 1 skipped**; `py_compile` and `git diff --check` passed. Ruff is not installed in the workspace environment; no package installation was attempted.


## 2026-10-29 — random single-order scope and exhaustive follow-ups

- The scheduled runner no longer defaults to production order `1029568`; the user service unit does not set `MR_MINING_ORDER_NO`. A non-empty `MR_MINING_ORDER_NO` is an explicit manual/test override only.
- Without that override, order selection pages `sap_material_readiness_order_discovery` over the approved `ORDER_NO LIKE '102%'` scope, narrows to plant `6730`, verifies client `500` order type through `SAPSR3.AUFK@S4`, excludes `AUART='ZP04'`, and chooses one candidate with `random.SystemRandom`. Candidate identity is exactly `CONTRACT/ORDER_NO/PART_NO/WERKS`; `RELEASE_NO` and `SEQUENCE_NO` are not identity keys. Empty, malformed, errored, unverified, or capped discovery fails closed with `ORDER_SELECTION_UNVERIFIED` before order-scoped mining queries start.
- Candidate discovery is bounded to 10,000 candidates per cycle. Reaching that ceiling without a final short page is an explicit selection failure, not a complete candidate set. AUFK verification is batched and requires a complete verified response for every candidate order.
- MATDOC keyset paging continues until verified exhaustion or a pagination/query/indexing error. A stalled cursor or missing next cursor on a limited page is incomplete. The 90-day date windows and 365-day lookback remain bounded; a query error is never recorded as empty success.
- The order's material-evidence scope is built from every verified RESB row, including fully issued, deleted, and final-issue rows. Stock, material master/plant data, QM lots, PR/PO candidates, MATDOC, UOM and procurement follow-ups therefore still run when no open RESB demand remains. `open_components` and readiness calculations continue to use only active, not-fully-issued demand; these two scopes are deliberately separate.
- QALS-derived QM lot follow-ups, AFKO-derived in-house AFPO follow-ups, and candidate PO item follow-ups iterate all rows from their completed parent scopes without the prior 10,000-row, 10-header, or 3-PO-item slicing. Parent scope incompleteness, child query errors, and indexing failures remain explicit; this does not prove order allocation, current eligible stock, or quality release. Readiness verdict remains `UNVERIFIED`.
- Offline regression tests cover selection fail-closed behavior, ZP04 exclusion, manual/test override validation, preservation of order identity fields, more than five MATDOC pages, and more than five QM lots / ten in-house headers. No service restart or live production query is part of source-level validation.
