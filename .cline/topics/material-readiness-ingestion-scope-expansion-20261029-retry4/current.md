# Material Readiness ingestion-scope expansion — retry 4

Status: IN PROGRESS — OFFLINE CODE AND TESTS ONLY.

## Objective (unchanged)
Inspect the existing MES MCP mining implementation and add the minimum safe source-scope contracts/tests for production-order material readiness and supply traceability.

## Completed This Cycle

- Verified no Local Cline task overlaps under this topic_id.
- Read corrected discovery report (filesystem 14:28+0700) and raw structured output.
- Inspected existing workspace files one at a time:
  - `docs/MATERIAL_READINESS_MINING_ES_WORKSPACE_CONTRACT.md` — architecture contract, activation gate
  - `src/mes_mcp/mining/worker.py` — MinerWorker with run_scope + MiningScheduler (passive)
  - `src/mes_mcp/mining/es.py` — ES client with _INDEX_ROW_KEY_FIELDS for RESB/MARD/MCHB/QALS/QAVE/QAMB/AFKO/AFPO/EBAN/EKPO/EKET/EKBE
  - `scripts/material-readiness-mining/runner.py` — auth gating, authenticated Local Cline facade
  - Existing tests (test_mining_safe_path.py, test_mining_worker_safe.py)
- Discovered that contracts.py and the new focused test file did not exist; wrote them.

## New Files Written

### src/mes_mcp/mining/contracts.py
17 bounded source-scope contracts for production-order material readiness:
| Scope | Object Type |
|-------|------------|
| RESB_SCOPE | SAPSR3.RESB@S4 — component demand |
| EBAN_SCOPE | SAPSR3.EBAN@S4 — purchase requisition |
| EKKO/EKPO_SCOPE | SAPSR3.EKKO/SAPSR3.EKPO@S4 — PO header/item |
| EKET_SCOPE | SAPSR3.EKET@S4 — schedule lines |
| EKES_SCOPE | SAPSR3.EKES@S4 — delivery schedule |
| EKBE_SCOPE | SAPSR3.EKBE@S4 — GR/reversal history |
| MARD/MCHB_SCOPE | SAPSR3.MARD/SAPSR3.MCHB@S4 — plant/batch stock |
| QALS/QAVE/QAMB_SCOPE | SAPSR3.QALS/SAPSR3.QAVE/SAPSR3.QAMB@S4 — inspection lots/decisions |
| MSKU/MSLB_SCOPE | SAPSR3.MSKU/SAPSR3.MSLB@S4 — customer/vendor special stock |
| AFKO/AFPO_SCOPE | SAPSR3.AFKO/SAPSR3.AFPO@S4 — order lifecycle/items |
| MATDOC_SCOPE | SAPSR3.MATDOC@S4 — material documents |

Each contract defines: verified_columns, cursor_columns (deterministic keyset), query_template with named binds + FETCH FIRST, idempotent ES document ID fields, safety notes.

PROHIBITED_JOIN_RULES documented for EKPO/EBAN/EKET/EKES/EKBE — never join by MATNR alone.

ALL_SCOPES registry ordered by Material Readiness discovery order (1 → demand/lifecycle, 2 → stock/eligibility, 3 → QM, 4 → procurement chain).

### tests/test_material_readiness_mining_contracts.py
15 focused offline tests:
- Frozen dataclass immutability, required attributes
- All 17 requested object types present in registry
- verified_columns ⊆ cursor columns; non-empty cursors
- Named bind placeholders (:bind) in every template
- Deterministic ORDER BY matching cursor columns
- FETCH FIRST page-bound clause in every template
- Client 500 support (MANDT/MANDANT)
- Idempotent document IDs across snapshots (+/- snapshot_in_hash)
- source_updated_at vs indexed_at separation
- Per-source completeness tracking via pagination
- PROHIBITED_JOIN_RULES for EKPO/EBAN/EKET/EKES/EKBE
- Named-bind parseability, module compilation

## Test Results
**15 passed, 0 failed** (python3 -m pytest tests/test_material_readiness_mining_contracts.py -q)
git diff --check: clean — no trailing whitespace or mixed indentation.

## Discovery Evidence Summary (from corrected report, snapshot 20261028T220051Z)
- RESB AUFNR 1029568=38 rows, 1029949=0 (contradicts prior 17-row claim), 1029950=6, 1029808=0
- MARD: 9 rows each for MATNR 000000000020004579/7573/4576 — LABST/INSME/SPEME all zero; MCHB=0 while SCOPE_STATUS rows_seen=75/74/23
- QALS: 0 for MATNR 20004579; EBAN/EKPO/MATDOC: 0 for MATNR 20004579
- AFKO/AFPO: 0 for AUFNR 1029950
- BDTER for 1029950: 2026-11-10 (need-date present, not supply coverage)
- RESB per-UOM residuals for 1029950: ST=3,000, G=0, M=0
- ES cluster yellow; 23 primary shards active, 4 unassigned replicas
- Index counts: mining_resb=69, mining_mard=201, mining_mchb=1421, mining_qals=556, mining_matdoc=3900, mining_eban=0, mining_ekpo=0, mining_afko=19, mining_afpo=0
- Legacy indices: mes-sap-mining-afko=700, mes-sap-mining-aufk=2781
- These are global document counts; do not conflate index prefixes.

## Raw Recovery Limitations
Corrected report is filesystem-timestamped 14:28+0700. Of recovered outputs:
- 18 query outputs recovered, hit arrays match hit counts.
- Exact query_text and sort_by fields are **omitted** from event-history recovery.
- Original summary sidecar is summary-only and future-dated (inconsistent with actual file time).
Raw preservation is PARTIAL, not complete. The corrected report is the audited artifact.

## Service Evidence
- ~14:06+0700: no dedicated mining runner process observed
- systemctl --user is-active material-readiness-mining.service/timer failed ("No medium found")
- runner.lock mtime 2026-10-29 00:29:38+0700, size 0 bytes — preserved

## Sync Status
NOT_PERFORMED. No RAG, AnythingLLM, or vector synchronization was run.

## Remaining Gaps and Blockers
1. **BLOCKED** — Authenticated Local Cline → unified MES MCP oracle_mes_read_only_query safety is not proved for the new contracts' query templates (column names are dictionary-verified candidates; live verification requires a separate authorized pass).
2. No broad RESB snapshot query was executed in this cycle; candidate order discovery remains incomplete.
3. MCHB zero-hit responses conflict with positive SCOPE_STATUS rows_seen for three materials.
4. No EKET/EKES/EKBE/MSKU/MSLB/QAVE/QAMB queries were run against indexed data.
5. Source-update freshness unknown.

## Readiness Verdict
MATERIAL READINESS UNVERIFIED. Neither READY_FOR_RELEASE nor formal SHORTAGE is justified.

## Next Action
Await authorization to: (1) run the missing broad RESB snapshot query with cursor pagination, (2) reconcile MCHB for three materials using verified scope IDs, (3) follow EBELN/EBELP and BANFN/BNFPO keys into EKPO/EBAN/EKET/EKES/EKBE/MATDOC with exact document-item filters (prohibit MATNR-only joins), (4) query QALS/QAVE/QAMB for receipt-specific quality release, (5) verify authenticated Local Cline → oracle_mes_read_only_query safety for the new contracts.
