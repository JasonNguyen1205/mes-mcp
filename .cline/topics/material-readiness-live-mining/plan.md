# Material Readiness Live Mining — Plan (MR 83835)

## Step 1: Audit current allowlist coverage
**Action**: Read `src/mes_mcp/guardrails.py` and `src/mes_mcp/connectors/sap_oracle.py`; list every table/view in `ALLOWED_TABLE_PREFIXES` and `SAP_OBJECTS`.  
**Evidence needed**: A table of ~40 candidate tables showing which are already covered (metadata layer, business-row layer, or missing).

## Step 2: Draft discovery-mode query rules
**Action**: Write a concise rules document at `.cline/topics/material-readiness-live-mining/discovery-rules.md` covering bounded SELECT/WITH syntax, mandatory `@S4`, narrow scope predicates, deterministic ordering + stable-key pagination, progress/exhaustion metadata, and resource budgets.

## Step 3: Promote verified MES MCP tools
**Action**: Verify `mes-mcp__oracle_mes_read_only_query` is live (check connection status). If available, run a narrowly scoped check against SAPSR3.RESB@S4 for order 1031260 and promote the tool to the topic.

## Step 4: Add missing allowlist entries
**Action**: For each uncovered candidate table from step 1, add to `ALLOWED_TABLE_PREFIXES` or `SAP_OBJECTS` with a provenance comment (source, scope, evidence gate). Include regression tests in `tests/`.

## Step 5: Consolidate agent-project rules
**Action**: Merge any material-readiness-specific guidance that should live in `.cline/topics/material-readiness-live-mining/` from scattered AGENTS.md / `.clinerules/00-core.md` passages. Keep a cross-reference table so nothing is orphaned.

## Step 6: Final verification
**Action**: Run `compileall`, `git diff --check` on modified files; verify topic files are self-consistent.

## Updated execution order (2026-10-28)
1. Use `sap_mining_inventory` and `sap_query_mined_data` to inspect only existing indexed snapshots and record source/client/freshness/completeness.
2. Repair `MinerWorker` only after extracting a shared, authorized `oracle_mes_read_only_query` executor seam; no direct Oracle session/client fallback.
3. Replace client-800 hard-coding, unbounded `fetchall`, non-lexicographic cursor logic, and exception-to-empty-page behavior. Enforce client 500 and approved plant/date/order scope, page cap, query deadline, deterministic composite cursor, resume/checkpoint, idempotent ES IDs, and explicit partial/error status.
4. Add stream-specific source contracts in this order: RESB; MARA/MARC/MARD/MCHB/MSKU/MSLB; EBAN/EKKO/EKPO/EKET/EKES; EKBE/MATDOC; QALS/QAVE/QAMB; MAST/STKO/STPO/STAS; approved MES staging/kanban after order identity is verified.
5. Add deterministic mock tests for each cursor/timeout/error/indexing case, then independent review and compile/diff checks. Do not enable production SAP ingestion or claim continuous mining until the activation acceptance gate in `docs/MATERIAL_READINESS_MINING_ES_WORKSPACE_CONTRACT.md` passes.


## 2026-10-29 — ES snapshot 20261028T200031Z: current ingestion backlog

Observed from the exact snapshot and its scope-status metadata; these are pipeline gaps, not business-absence conclusions. Evidence artifact: `/home/jason_nguyen/mes-mcp/outputs/mes-learning/20261029T030858+0700-material-readiness-es-discovery.md`.

- **P0 — Scope-status identity and freshness:** 21 `SCOPE_STATUS` records were complete for this snapshot (8 `COMPLETED_WITH_ROWS`, 13 `COMPLETED_EMPTY`), but all 21 lack a material key; 20 lack `order_no`, five lack `plant`, and `_index_scope_id` is an opaque hash. Add `MATNR/material_number`, explicit source/client/plant/order/date filters, query fingerprint, source-update timestamp, `last_success_at`, page size, cursor columns/last cursor, pages completed, rows seen, and explicit completion/error status. Do not infer which material an empty MARD/MCHB/QALS/PR/PO scope belongs to from the current hash alone.
- **P0 — Supply lifecycle row streams:** no row-level ES index in this snapshot for `MATDOC`, `EKBE`, `EKKO`, `EKPO`, `EKET`, `EKES`, or `EBAN`; the bounded miner recorded empty EBAN/EKPO scopes, but they are not material-addressable in `SCOPE_STATUS`. Add component → PR → PO item → schedule/confirmation → delivery/GR/reversal using stable item/document keys; never join PO to SO by material number alone.
- **P0 — Stock/QM streams:** no row-level index for `MCHB`, `QALS`, `QAVE`, `QAMB`, `MSKU`, or `MSLB`. MARD contains nine rows for component `20007335` with `LABST/INSME/SPEME=0` but only those three buckets were indexed; no MARD row for `1851960` is present in this snapshot. Add batch stock, other eligible stock categories, receipt-specific inspection/usage decisions and explicit material-addressable empty scopes.
- **P1 — In-house supply scope:** no current row-level `AFKO` or `PLAF` index; two bounded empty scopes each were recorded for the two open components over the configured overlapping 360-day window. Preserve those exact limits and do not generalize to global absence.
- **P1 — BOM effectivity/cardinality:** current BOM has 68 STPO rows and 97 STAS rows. Joining on `(MANDT, STLNR, STLKN)` without effectivity filters multiplies to 97 rows; 29 STPO rows match two STAS records. Use the selected production version plus `DATUV/AENNR/LKENZ` rules and verify the actual order BOM explosion before interpreting the two `1851960` nodes.
- **P1 — Completeness reporting:** the runner returns one verified `ORDER_DATES` row with `page_exhausted=true` but `scope_complete=false`, while top-level `incomplete_streams` is empty. Propagate this scope-level incompleteness into the report/status and add a regression test.
- **P1 — Local Cline finalization:** task `task-9a0304aee15f` returned all ten exact-snapshot ES query results, then failed because `mes-mcp__update_thinking_session` was not allowlisted (`reason=not_allowlisted`). Results were recovered through authenticated task-event retrieval without repeating queries. Include this auxiliary tool in future task allowlists when the agent may call it, and require discovery tasks to write evidence artifacts explicitly.
- **P1 — Source-path compliance:** the hourly runner uses `LocalUnifiedMcpToolCaller` against the loopback MES MCP endpoint rather than dispatching each source read through authenticated Local Cline. This remains unverified against the strict Local Cline workflow requirement; resolve through the authorized workflow without direct Oracle clients or config bypass.
- **P1 — Cross-case validation:** this snapshot covers only order `1029568`; one case is insufficient to promote a reusable readiness rule. Require at least two independent orders, target three plus a holdout.

The current hourly timer is enabled and its latest run exited successfully with `COMPLETE_WITH_GAPS`; the activation acceptance gate is not fully closed. Keep Material Readiness **UNVERIFIED** and do not promote canonical RAG/AnythingLLM content.


## 2026-10-29 05:00 +07 — supervisor safety hold and scope reconciliation

- **Safety hold:** runner PID 470863 was active from 04:55:03 and was stopped at 05:00:19 with SIGTERM after confirming the live-source path was not compliant. The systemd timer was stopped but remains **enabled**; no unit files, secrets, or source code were changed. Do not resume until the activation gate below passes.
- **Source-path blocker:** `scripts/material-readiness-mining/runner.py::_discover_verified_order_candidates` opens `fastmcp.Client(MCP_ENDPOINT)`, calls `sap_material_readiness_order_discovery`, and paginates with `page_offset` (page size 500, maximum 20 pages). It then queries AUFK through the same direct local MCP session. Later source reads use `LocalUnifiedMcpToolCaller` directly against the loopback MES MCP endpoint. This is not the required authenticated Local Cline dispatch path; candidate discovery is offset-based rather than a verified stable keyset. Keep SAP ingestion paused until this is corrected through the authorized Local Cline workflow.
- **Runner status propagation defect:** latest completed artifact `snapshot_id=20261028T214856Z`, order `1029808`, status `COMPLETE_WITH_GAPS`. Its `ORDER_DATES` stream has `scope_complete=false`, but top-level `incomplete_streams=[]`. Add a regression test and propagate this incompleteness to the snapshot and supervisor report.
- **Index/search reconciliation:** current `_cat/indices` showed `mining_mchb=724` documents and `mining_qals=315`, while discovery artifact `20261029T044904+0700-material-readiness-es-discovery.md` reports MCHB/QALS empty across indexed snapshots. `mining_scope_status` has 280 documents, while that artifact's all-snapshot query reports 172 hits. The artifact's all-snapshot RESB query reports 46 hits while its three snapshot-bound populations sum to 63 (38 + 8 + 17). These may reflect concurrent indexing, snapshot/filter mismatch, or stale evidence; do not interpret as source absence. Reconcile through the ES-backed MES MCP search tool using exact filters and complete pagination.
- **Still-missing supply/QM ingestion scope:** MSKU, MSLB, EKBE, EKKO, EKPO, EKET, EKES, QAVE, QAMB. Current row-level indices for MATDOC, EBAN, EKPO, AFKO and PLAF are empty; do not generalize beyond their indexed scope. MCHB/QALS require scope reconciliation, not a new “missing index” conclusion.
- **Activation acceptance gate:** verify client 500, approved plant/date/order filters, stable composite keyset cursor, strict page-size enforcement, error-vs-empty distinction, durable page/checkpoint transaction, idempotent ES IDs, resume behavior, and complete scope-status persistence with focused offline tests. Existing generic worker tests passing is not sufficient while the runner bypasses authenticated Local Cline.


## 2026-10-29 05:01 +07 — queued activation race

- After the 05:00:19 stop, runner PID 487969 started at 05:00:49 while the timer was active again. Journal evidence shows an ES `mining_scope_status` document write (HTTP 201) at 05:01:37 and loopback MCP requests. It is unknown whether any SAP row reads completed.
- Stopped the service and timer again at 05:01:50. Service exited via SIGTERM; timer is inactive with no next elapse, but remains enabled. The initiating actor/queued-trigger mechanism is unverified. Inspect the timer activation path before assuming a stop will hold; do not resume until Local Cline dispatch and runner activation gates pass.


## 2026-10-29 05:02 +07 — final runtime and Local Cline status

- Final check: no runner process; mining service failed after deliberate SIGTERM at 05:01:50; timer inactive/dead with no next elapse but remains enabled. No further restart was attempted.
- Authenticated Local Cline task `task-6f5e120b0a81` remained running on the ES-backed `mes-mcp__sap_query_mined_data` tool (last progress event 05:02:14, no estimated completion); task `task-39010605e444` remained running on `desktop-commander__list_directory`. Do not dispatch duplicate discovery until these tasks are resolved and their results independently inspected.


## 2026-11-13 — Six-step execution checkpoint

| Step | Status | Evidence / disposition |
|---|---|---|
| 1. Audit current allowlist coverage | COMPLETE | Added allowlist-audit-2026-11-13.md; audited 38 SAP evidence candidates and distinguished SAP_OBJECTS from ALLOWED_TABLE_PREFIXES. |
| 2. Draft discovery-mode query rules | COMPLETE | Updated discovery-rules.md with current no-bypass policy, Local Cline path, DDIC3VI correction, MAST zero/zero unknown, and MES/SAP boundary. |
| 3. Verify/promote unified MES read-only tool | COMPLETE | Prior task-673416188bc5 recorded the RESB live check; this run independently exercised local-cline__mes_read_only_query for MAST and eight-table DDIC metadata. |
| 4. Add missing allowlist entries | COMPLETE WITH SCOPE LIMIT | Added EKET/EKES/EKKN/MAST/MKAL/STAS/STKO/STPO to ALLOWED_TABLE_PREFIXES after active DD03L verification. SAP_OBJECTS was not expanded. EINE/RESBD/T000 remain excluded. |
| 5. Consolidate agent-project rules | COMPLETE | Added rules-map-2026-11-13.md, appended the current execution override, corrected SO/AUFNR identity wording, and aligned AGENTS.md/.clinerules/00-core.md. |
| 6. Final verification | IN PROGRESS | 341 focused tests passed, 1 skipped. compileall, final diff check, worktree review and checkpoint append remain. |

### BOM gate
MAST DD03L verifies STLAN/STLAL/LOSVN/LOSBS. LOSVN and LOSBS are QUAN(13,3), data element/domain MENG13. DD03T English label lookup returned zero rows. SAP Help confirms order quantity is evaluated against lot-size ranges and production-version selection uses the valid version's BOM usage/alternative, but the special meaning of the observed MAST 0.000/0.000 pair in this system remains UNVERIFIED. Do not infer unlimited/no restriction or change the fail-closed BOM gate.


## 2026-11-13 live SAP verification — production-version BOM gate

Read-only live source checks through the registered Local Cline local-cline__mes_read_only_query alias (unified oracle_mes_read_only_query): all four exact query scopes returned VERIFIED, cache miss, page_exhausted=true; each scope_complete=false applies only to the broader reconciliation, not to the exact two-row query.

| Order | Plant | Material | Qty/UOM | AFPO version | MES basic dates |
|---|---:|---|---:|---|---|
| 1031102 | 6730 | 1848810 | 2,987 ST | 1X01 | 2026-10-24 to 2026-10-29 |
| 1031364 | 6730 | 1899656 | 2,365 ST | 1X01 | 2027-01-01 to 2027-01-04 |

Live MKAL rows: both materials have version 1X01, usage 3, alternative 01, valid 2022-12-01 through 9999-12-31, lot-size range 0–99,999. Live MAST rows: material 1848810 -> BOM 00002233 and material 1899656 -> BOM 00004141, both usage 3 / alternative 01, with LOSVN=0, LOSBS=0. Live MARA confirms base UOM ST for both.

Interpretation: these orders carry an explicit production version on AFPO; the selected MKAL version independently covers both order quantities and dates. Therefore MAST.LOSVN/LOSBS are retained as raw assignment evidence and are not used as a second lot-size gate. No meaning is inferred for the literal MAST 0/0 values. The unique MAST assignment still supplies the BOM number/alternative. The focused collector regression now tests MAST 0/0 with a valid MKAL range.

This verifies production-version selection and the material-to-BOM assignment only. It does not yet verify STKO header effectivity, STAS selection nodes, STPO component items, procurement, stock, GR/reversals, QM release, UOM conversion, or line fulfillment. Do not promote either order to complete until those evidence layers are verified.


## 2026-11-13 ES/MES fallback checkpoint
- [x] Query AFPO/AUFK/RESB from the existing ES snapshot for all 10 ZP01 orders.
- [x] Query MAST/MKAL/STKO/STAS/STPO and retrieve material descriptions through MES MV_MATERIAL_GROUP.
- [x] Query complete MARD/MCHB plant/material stock scopes for all 103 active RESB material/plant pairs.
- [x] Query EBAN/EKPO candidates, PO schedule/history/confirmation, MATDOC movement evidence, QALS/QAVE/QAMB, and EKKN allocation evidence.
- [x] Re-run MES order research with normalized 8-digit PART_NO and inspect MES order identity, ICT, packing, route and status history.
- [x] Publish detailed ES/MES reconciliation report at outputs/mes-learning/MATERIAL_READINESS_ES_MES_REPORT_2026-11-13.md.
- [ ] Continue resolving BOM alternative-item / phantom / UoM differences from already indexed evidence; do not promote unresolved component mismatches.
- [ ] Continue narrowing incomplete EBAN/PO scopes and validate candidate supply without assuming allocation.
- [ ] After SAP Basis restores S4 authentication, revalidate one bounded read-only S4 query through the same Local Cline -> MES MCP route before any readiness promotion.

- [x] Date-scoped EBAN follow-up across all 103 active material/plant pairs: 361 exact-date queries for 6730/BADAT 20261112 and 1020/BADAT 20261008, 20261105, 20261109, 20261110; 87 unconverted PR candidates, all with blank release fields. Older PR dates remain outside this bounded scope.
