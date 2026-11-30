# MES Real-Data Learning Loop

The learning loop is deliberately separate from the live Oracle connector and from curated RAG.

## Flow

```text
schedule
  -> bounded live MES query
  -> evidence normalization
  -> compare with MES RAG/known rules
  -> detect gap or contradiction
       |                         |
       v                         v
MES logic question        learning candidate
       |                         |
user clarification        curated knowledge update
```

## Evidence policy

1. Live Oracle data proves current facts; RAG provides semantics and prior knowledge.
2. A `PART_NO`-only match is never sufficient to prove SO genealogy.
3. For report completeness, retain the four report-evidence layers already established in the MES knowledge base: order master, planning, actual production, and finished/packing. This report evidence chain is distinct from the five SAP/MES routing dimensions in rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md.
4. A planned order is not automatically a production-active order.
5. Undocumented plant logic must become an explicit question rather than an inferred rule.
6. Learning artifacts are local runtime outputs and must not be committed as raw production data.

## Operational evaluation and supervised learning

- The guarded MES Anything chat evaluates each completed answer with deterministic checks for non-empty output, public-output safety, source coverage, and live-evidence status.
- Database-domain questions additionally require a recognizable Oracle SQL/PLSQL/schema knowledge source; a miss creates a review candidate for retrieval coverage.
- Evaluation records are appended under `/home/jason_nguyen/mes-anything/outputs/mes-learning/` as `evaluations.jsonl`, `feedback.jsonl`, and `review-queue.jsonl`.
- Logs store hashes and bounded metadata instead of raw questions/answers by default. Explicit feedback comments are bounded and sanitized.
- Low scores and negative feedback enter `pending_review`; they are not automatically promoted to RAG or treated as verified knowledge.
- A candidate must be checked against live read-only metadata/data, cross-case evidence, regression tests, human approval and retrieval tests before promotion.
- Evaluation scores are process signals, not proof of factual correctness. Failed telemetry writes must not fail an otherwise valid chat answer.

## Database engineering coverage

- `rag/mes/ORACLE_SQL_PLSQL_ENGINEERING.md` is the canonical guide for schema/table metadata, Oracle SQL semantics, PL/SQL program comprehension, execution plans and query optimization.
- `mes_rag_search` includes this guide and the existing schema/view/materialized-view dependency analyses.
- Use only unified MES MCP read-only Oracle tools for live evidence; production mutation, MV refresh and optimizer-statistics changes are excluded from self-learning.

## MES/MOM process learning and reporting enablement (2026-11-16)

- Candidate process catalogue: `MES_MOM_PROCESS_CATALOGUE_2026-11-16.md` (not promoted).
- Draft six report contracts: `MES_MOM_REPORT_CONTRACTS_2026-11-16.md` (code-mapped; live-unverified).
- Administrator-confirmed semantics: `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`.
- Regression coverage: `tests/test_mom_process_learning_enablement.py` (registered tool descriptors, traceability stub, report evidence gate, station-versus-packing evidence, SO report aggregation, timeline event preservation, SAP key normalization and RAG retrieval).
- Status: partial live validation now covers three recent SOs plus one historical holdout; full report populations, denominators, route revision effectiveness and OEE components remain uncertified.
- Learning-cycle summary: `MES_MOM_PROCESS_LEARNING_2026-11-16.md`.
- Consumer synchronization ledger: `MES_MOM_CONSUMER_SYNC_2026-11-16.md` (SYNC_PARTIAL; AnythingLLM/Qdrant blocked/not attempted).

## Live validation follow-up (2026-11-17)

- `MES_MOM_LIVE_VALIDATION_2026-11-17.md` records read-only evidence for three recent orders plus one historical holdout, including direct FA→PCBA genealogy, packing, bounded station evidence, routing/WIP gaps and the correction to use MV_PP_ORDER as the production-order population source.
- The artifact is `EVIDENCE_VALIDATED_FOR_SCOPE` only; it is not approved/promoted and is not indexed into canonical RAG or downstream consumers.
- Full test suite after production-order population, production-evidence, SO report and SO timeline corrections: 883 passed, 2 skipped. `mes-mcp-http.service` was restarted with user authorization and the updated order finder, SO report and timeline were verified live.

## Initial learning topics

- SO <-> PART/Model resolution
- MES routing and station sequence
- MI vs BB order genealogy
- station/test semantics
- WIP and remaining quantity
- FPY/rework semantics
- finished-good and packing lifecycle

## Artifact locations

Runtime artifacts are written under `outputs/mes-learning/` (ignored by Git). Curated, reviewed rules belong in `rag/mes/`, not in raw runtime output.

## Cross-agent immediate knowledge capture (2026-11-13)

rag/mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md is the shared rule for ChatGPT, Cline/subagents, MES MCP, SAP-domain agents, Copilot, Codex, AnythingLLM and future agents. When a finding is confirmed, record it in canonical domain RAG during the same work cycle with provenance, evidence scope, grain, timestamp and validation status; update indexes and agent pointers; automatically trigger the approved AnythingLLM/Qdrant publishing workflow in the same work cycle after evidence validation and promotion approval, then verify ingestion, embedding/index completion and exact-source retrieval independently. Do not wait for a separate sync request. Never sync unapproved drafts or claim all-agent synchronization from a repository edit alone.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding that passes evidence validation and approval for promotion, canonical RAG capture is followed by AUTOMATIC downstream synchronization in the same work cycle. Every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), automatically trigger each approved ingestion workflow without waiting for a separate sync request, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.


## Unified MES Anything execution plan (2026-11-25)

- Active workstream plan: `MES_ANYTHING_EXECUTION_PLAN_2026-11-25.md`.
- Current evidence and blocker register: `MES_ANYTHING_EXECUTION_GAP_REGISTER_2026-11-25.md`.
- Consolidated MES/MOM process matrix: `MES_MOM_PROCESS_MATRIX_2026-11-25.md` (candidate; administrator-confirmed rules remain authoritative).
- Unified cross-domain knowledge baseline: `MES_MOM_UNIFIED_KNOWLEDGE_BASELINE_2026-11-25.md` (290-line source-backed synthesis; candidate only, not promoted to canonical RAG).
- Execution policy: live SAP S/4 queries are re-enabled by user instruction dated 2026-11-25 and must use the approved unified MES MCP `oracle_mes_read_only_query` path with read-only SQL, verified metadata, allowlists, binds, bounded pagination and timeouts. `sap_query_mined_data` remains the indexed-snapshot path. See `../../inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`. Do not infer runtime ingestion/retrieval from repository files or local tests.


- Material Readiness refresh (2026-11-25): `../../outputs/mes-learning/MATERIAL_READINESS_ES_REFRESH_2026-11-25.md` with raw query artifact `../../outputs/mes-learning/20261125T-material-readiness-zp01-es-refresh.json`. Uses the approved ten-order ZP01 queue and already-mined ES only; status remains UNVERIFIED.
- AnythingLLM ingestion is blocked pending a valid API key; see the 2026-11-25 execution plan and gap register. No upload/retrieval is claimed.


## MES/MOM validation ledger (2026-11-25)

- `MES_MOM_VALIDATION_LEDGER_2026-11-25.md` records process-by-process semantic, code, test and live-evidence status, including stale-source conflicts and closure gates. It remains a candidate validation artifact; no candidate rules are promoted by its creation.


- Live MES genealogy evidence (2026-11-25): outputs/mes-learning/MES_MOM_GENEALOGY_VALIDATION_1030247_1030248_2026-11-25.md contains all returned panel, UID, housing and finished-good barcode rows; the companion JSON preserves source result envelopes. The bounded panel→PCB→FRIWO/Internal UID→customer EXTERNAL_UID chain is verified for 21 products; Housing→finished-good exact pair matches are 17/21. The other four are not found in current FINISHED_GOOD_PS by either exact key; their historical disposition is unresolved. Full SO population completeness remains unverified.


- **Unit-level traceability adapter:** `oracle_mes_so_unit_traceability` is implemented in `src/mes_mcp/connectors/oracle_mes.py` and registered in `src/mes_mcp/tools/oracle_mes.py`. It returns bounded exact-key unit rows across MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING and current FINISHED_GOOD_PS. The single-barcode adapter also now includes exact panel links. Regression tests are in `tests/test_so_unit_traceability.py`.
- **Activation boundary:** code and tests are updated, but the active MES MCP service was not restarted/reloaded. Do not claim the new tool is available until the live server advertises its descriptor; no restart or deployment was performed.\n
- **Final code validation (2026-11-25):** 48 focused traceability/report tests passed; full repository suite 1081 passed, 2 skipped; git diff --check and Python compileall passed. No deployment or service reload was performed.

- **Runtime activation (2026-11-25):** user-authorized mes-mcp-http.service restart completed; health check and new unit-traceability/report tool calls passed through Local Cline MCP. The bounded 250-row result remains scope-incomplete; report correctly returns PARTIAL / medium confidence. Complete smoke-test evidence and 250-row CSV are under outputs/mes-learning/MES_MCP_RESTART_SMOKE_1030247_*_2026-11-25.*.

- **Unit traceability pagination (2026-11-25):** oracle_mes_so_unit_traceability now supports keyset continuation using after_internal_uid. Continue only when continuation.safe_to_continue=true; source overflow/error blocks cursor advancement. scope_complete remains false on continuation pages until all pages are reconciled. See the validation ledger §8.12 and unified baseline §11.1.

- **Live keyset traversal (2026-11-25):** FA SO 1030247 / Part 20003377, PCBA 1030248 / Part 20007381 reconciled across 2 pages (250 + 103 = 353 unique units). Identity links 353/353; current FG exact pairs 256; 97 current-FG misses unresolved; 18 Box IDs and 1 Pallet ID. Full aggregate JSON/CSV/Markdown and raw pages are in outputs/mes-learning/MES_MCP_KEYSET_*_1030247_2026-11-25.*.
\n- **Per-unit station counterexample (2026-11-25):** one current-FG-unmatched UID has exact PCBA ICT failure→pass, FA High Voltage STATUS=1 and Final Test STATUS=1 events, while a packed comparison unit has the same pattern plus a current FG row. This confirms current-FG absence alone does not establish unprocessed/failed disposition. See outputs/mes-learning/MES_MCP_UNIT_STATION_COMPARISON_1030247_2026-11-25.md.\n

- **353-UID current packing reconciliation (2026-11-25):** `outputs/mes-learning/MES_MCP_CURRENT_PACKING_RECONCILIATION_1030247_2026-11-25.md` and `MES_MCP_EXTERNAL_UID_FG_BARCODE_JOIN_1030247_2026-11-25.csv/.json` preserve all 256 exact current FG rows and full customer/internal barcode, Box and Pallet IDs. Both exact UID and external barcode joins leave the same 97 exceptions unmatched. Packing aggregates: 256 PCS, 18 Boxes, 1 Pallet (`00000020000000098254`). Box 817's exact source ID is `10000002120617` (14 digits; preserve verbatim). The 97 remain disposition-unresolved; no history scan was run.

- **Disposition-source access-path audit (2026-11-25):** The next candidate is `TRACE.FINAL_RESULT_OF_FG` (`BARCODE`, `STATUS`, `BLOCKED_TYPE`, `CURRENT_STATION`, `FINAL_RESULT_THROUGH_STATIONS`); live schema columns are verified, but its historical unique `BARCODE` index needs current verification and the table is not in the generic MES read-only query allowlist. `TRACE.SCRAP` has an undecoded function-based index. No query or broad scan was run; see the latest section in `MES_MOM_VALIDATION_LEDGER_2026-11-25.md`.

- **SO 1030247 event-time activity and WIP correlation (2026-11-25):** `outputs/mes-learning/MES_MCP_SO_ACTIVITY_TIMELINE_1030247_2026-11-25.md` shows PCBA ICT on Oct 21, FA High Voltage/Final Test on Oct 22, 256 later packing rows, and live route WIP 75 ATE + 9 Final Test + 13 Box Build = 97. Historical production is strongly evidenced; current machine activity is not verified because exact LINE_LAST_STATE returned no row and LINE_EVENTS tool query failed on ORDER_ID.

- **Routing baseline correction and Line Control current status (2026-11-25):** `outputs/mes-learning/MES_MCP_ROUTING_BASELINE_AND_LINECONTROL_2026-11-25.md`. Negative PRE-POTTING deltas are treated per user clarification as route-change evidence; same-part SOs 1030247/1029883/1029568/1029567 are excluded as clean routing baselines. SO 1031151 / part 01858230 is a clean different-product comparison (all nonnegative station deltas). Line Control records 1030247 only historically; latest Assembly 5 Productive snapshot is SO 1031151.


## ICT test data structure and 353-UID validation (2026-11-25)

- Live schema/payload discovery: `../outputs/mes-learning/MES_MCP_ICT_DATA_SCHEMA_DISCOVERY_1031151_1030248_2026-11-25.md`.
- The report documents the verified 18-column `TRACE.DATA_ICT` schema, 11-key `RESULT_DATA` JSON, `ictResultDetail` / `openFail` child structures, board/version variants, STATUS/FIRST_TIME evidence, parser limitations and a proposed normalized data model.
- SO 1031151 / Part 01858230: 2,782 ICT rows, 2,300 barcodes, two board/program versions; `IDX` is unique within this exact SO/Part scope.
- FA SO 1030247 / Part 20003377 maps to ICT through linked PCBA SO 1030248 / Part 20007381. Exact 353-UID join: 353/353 with ICT, 480 event rows, and all 353 latest ICT attempts have STATUS=1.
- All 97 current-FG-unmatched UIDs also have latest ICT STATUS=1. This rules out a latest ICT failure as the explanation for their current-FG absence, but does not determine downstream disposition.
- Derived full event/latest-attempt/current-FG reconciliation CSV/JSON artifacts are in `outputs/mes-learning/MES_MCP_ICT_*`. Candidate learning only; not promoted to canonical RAG and no consumer sync is claimed.


### ICT BLOB sampler implementation addendum (2026-11-25)

- The exact single-record `oracle_mes_result_data_blob_sample` source implementation now requires exact order/part/barcode filters and returns a bounded Base64/UTF-8 prefix plus row/program metadata and truncation evidence. It reads in 1,800-byte RAWTOHEX chunks, maximum 16 KB.
- Live SQL validated the first and second chunk offsets against a 119,170-byte ICT BLOB. Unit tests: 11 focused pass; full suite: 1,102 passed, 2 skipped; `git diff --check` passed.
- The random multi-SO `oracle_mes_result_data_blob_samples` tool remains explicitly marked NOT IMPLEMENTED. Source changes are not active in the running service because no restart/redeploy was performed.


### ICT Test Parser, Failure Analyzer and unit-level traceability (2026-11-25)
- Parser module: `src/mes_mcp/ict/parser.py`; preserves raw payload values, ordered test-step positions, unknown fields and openFail raw text. Program catalogs are scoped by `boardName::ver` and remain sample-only.
- Exact tool: `oracle_mes_ict_unit_test_evidence`; accepts SO, Part No and full barcode, resolves exact FA↔PCBA UID mapping via `TRACE.MES_INTERNAL_UID`, then returns ordered attempts and parsed `RESULT_DATA`. No global STATUS interpretation, unit conversion or marker semantics are applied.
- Traceability and Technical/Process report plans now include this evidence step when a barcode filter is supplied. Runtime activation completed after user authorization on 2026-11-25; live smoke tests passed for all three observed board/version families. See `outputs/mes-learning/ict-parser-samples/ICT_MCP_RUNTIME_SMOKE_TEST_2026-11-25.json`.
- Unit report: `outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json/.csv` — 353 full UIDs, 480 ICT events, latest attempt per unit, and current-FG/packing/Final Test cross-reference.
- The 353-unit FA report remains event-metadata-only for 352 UIDs; one UID has full payload parsing. Per-barcode full-payload retrieval is now active through the runtime-verified ICT evidence tool, but this does not retroactively parse all 353 payloads.


### Real ICT payload validation corpus (2026-11-25)
- Eight decoded RESULT_DATA payloads were retrieved through authenticated Local Cline MCP and MES MCP read-only queries for two exact barcode histories.
- Validated sample program families: 15.0310-01-01/v4.0.0 (5 runs × 1,213 steps), 20.0310-01-01/v1.0.0 (1 × 1,213), and 15.5743-02-01/v1.0.0 (2 × 477).
- The 15.5743 sample reveals five raw step-label variant positions while component/limit signatures remain consistent in the two samples. The catalog now keeps raw label variants separate from structural variants.
- All eight sampled openFail bodies have exact raw Step + Part No token matches to one ictResultDetail row, but links remain UNVERIFIED_CANDIDATE. One openFailBody value differs from the matched detail measV raw value; keep both structures separate.
- See `outputs/mes-learning/ict-parser-samples/ICT_PARSER_REAL_DATA_VALIDATION_2026-11-25.md` and the manifest/fixtures in the same directory.


### Unit-level parsed ICT attempt reports
- SO 1031151 / Part 01858230 / barcode 01858230-0000567-1031151-101: 6 attempts parsed; raw STATUS sequence 0,0,0,0,0,1 across two board/version programs.
- SO 1030248 / Part 20007381 / barcode 20007381-0000001-1030248-101: 2 attempts parsed; exact event-export cross-check 2/2.
- The 353-unit FA SO 1030247 report is enriched for this one UID with both full payload attempts. The other 352 units remain event-metadata-only.

### ICT parser runtime activation and agent-report validation (2026-11-25 16:38 +07)
- User-authorized restart of `mes-mcp-http.service` completed; MCP runtime advertises 136 tools including `oracle_mes_ict_unit_test_evidence`.
- Live smoke tests passed for all 3 program families and 8 attempts (all parsed; all payload barcode checks matched).
- Traceability report orchestration was smoke-tested; its ICT evidence payload embeds full per-attempt test-step arrays in `metadata.evidence_payloads`.
- Overall traceability report status was AT_RISK because of other source gates; the nested ICT source result itself was VERIFIED.
- See `outputs/mes-learning/ict-parser-samples/ICT_MCP_RUNTIME_SMOKE_TEST_2026-11-25.json` and `ICT_REPORT_ORCHESTRATION_SMOKE_TEST_2026-11-25.json`.


### Complete ICT RESULT_DATA cohort — SO 1030247 / Part 20003377 (2026-11-25)
- Full exact-barcode payload collection completed for 353/353 UIDs and 480/480 ICT attempts through MES MCP read-only calls.
- All 480 payload barcode identities matched; all per-unit event attempt counts and ordering were reconciled; zero parse errors.
- Full data: 228,960 test-step rows and 280 openFail records, preserved in 353 per-UID JSON files and the consolidated unit traceability JSON.
- Raw STATUS/FIRST_TIME and measurement markers remain uninterpreted; no global PASS/FAIL mapping or final disposition inference.
- See outputs/mes-learning/ict-parser-samples/cohort-1030247/ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.md and the full report JSON/CSV.
- This supersedes earlier statements that 352 UID payloads were not collected.

- **Current MES Anything agent handoff (2026-11-26):** `/home/jason_nguyen/mes-anything/knowledge/agent-briefings/MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-26.md` — W0–W7 status, ICT cohort completion, ZP01 live MR evidence, report-family status and next gates.
