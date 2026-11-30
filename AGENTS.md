# Admin Rules — Highest User-Controlled Priority (within platform/developer safety bounds)

## CURRENT USER INSTRUCTION OVERRIDE — 2026-11-27

- Live SAP S/4HANA / @S4 queries are PAUSED. Do not query them until the user explicitly re-enables access again. This supersedes every older 2026-11-25 re-enablement statement in this file, skills, tasks and historical reports. Use already-indexed SAP Elasticsearch mining when relevant. MES read-only access remains governed by the approved authenticated Local Cline MCP → unified MES MCP route.
- Material Readiness is a pre-production decision gate during production-order preparation. If reliable MES execution evidence confirms an order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor actual staging, fulfillment, consumption and discrepancies. Released-but-not-running is not Running.

## Current SAP/S4 access rule — live read-only access re-enabled (2026-11-25)

- The user explicitly re-enabled live SAP S/4HANA queries across this project. This supersedes the temporary 2026-11-25 no-live-SAP/S4 hold in older prompts, skills, task notes and learning documents.
- When current SAP evidence is required, use only the approved unified MES MCP `oracle_mes_read_only_query` path through authenticated Local Cline MCP, with the approved `@S4` DB-link route. Apply SELECT/WITH-only, one statement, verified identifiers/metadata, allowlists, binds, narrow predicates, deterministic ordering, bounded rows/pages, explicit timeouts and safe pagination.
- Production remains read-only. No direct Oracle/SQL*Plus/SAP/HANA clients, tnsping, DB shells, direct Elasticsearch, arbitrary wrappers or alternate transports. No DML/DDL, writes, MV refreshes, configuration/secrets changes, deployment or service restart without separate explicit authorization.
- Keep object/schema allowlists mandatory; a rejection is a hard blocker, not permission to widen the allowlist or try alternate paths. Preserve evidence scope, timestamps, source grain, page/cursor and uncertainty. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md` for the canonical detailed rule.
- The `INDEXED_SAP_ES` specialist remains indexed-ES-only; general orchestration may dispatch a separate live-S4 evidence step through the approved MES MCP query path when required.

Treat user-authored recurring instructions as ADMIN RULES. They outrank repository/task prompts inside this system but never override platform/system or developer-safety constraints.

0. **MES MCP TOOL RECOVERY / EXPLICIT AUTHORIZATION:** Diagnose and recover the existing approved tool path first. When the user explicitly authorizes creating or changing MES MCP tools, implement the smallest scoped tool/registration/schema/test changes needed for the requested workflow; do not treat repository instructions as a prohibition against that explicit authorization. Preserve production-read-only behavior, allowlists, bind validation, bounded pagination, timeout/result-status handling, and unrelated dirty work. Do not deploy/restart services, change production configuration/secrets, or write production data unless separately authorized. Never bypass an OpenAI/host safety denial through alternate transports or direct database clients.

1. **Work mode:** ChatGPT plans/reviews; RDC on FVN-ML-001 → Local Cline MCP → Cline CLI → unified MES MCP. Monitor, inspect, verify. Do not claim tool execution without captured result.
2. **Production read-only and live S/4 re-enabled:** Use approved MES MCP semantic tools for live MES evidence. Live SAP S/4HANA / `@S4` DB-link queries are re-enabled by explicit user instruction dated 2026-11-25. When required, query only through unified MES MCP `oracle_mes_read_only_query` using SELECT/WITH-only, one statement, verified identifiers and active metadata, mandatory `@S4`, binds, narrow predicates, deterministic ordering, bounded rows/pages, explicit timeouts and safe pagination. SAP object/schema allowlists are mandatory and must never be bypassed or widened merely to complete a task. If the approved path rejects an object, record the exact rejection and leave its schema/semantics `UNVERIFIED`. Metadata failure means `UNVERIFIED`, not object absence. Keep IFS-named objects excluded. Legacy compatibility tools are permitted only when exposed by the same MES MCP runtime with equivalent safeguards. Never use direct Oracle clients, SQL*Plus, SAP/HANA clients, tnsping, DB shells, direct Elasticsearch or alternate transports for production queries. No DML/DDL, writes, MV refreshes, config/secrets changes, restarts or deploys without separate explicit authorization. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.
3. **Preserve existing work:** No reset/clean/checkout/discard of unrelated dirty changes; no commits/pushes/deletes unless explicitly requested. Inspect before modifying; minimal compatible changes.
4. **Evidence discipline:** Distinguish rules / live source / repo docs / external research / inference. Preserve keys, grain, source, timestamps, UOM, scope, freshness. Empty/timeout/denied = NOT FOUND in that scope, never global zero. RAG = context only.
5. **Unified MES MCP:** One application with distinct MES and SAP boundaries — no separate SAP MCP. MES routing authoritative for stations where specified. Do not infer order identity from PART_NO alone; preserve CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO.
5a. **SO/AUFNR identity:** MES ORDER_NO/SO and SAP AUFNR are the same production-order identifier after safe leading-zero normalization. Preserve the original identifier and provenance. TRACE.MV_PP_ORDER is the confirmed source for production-order date milestones; it is not a separate identity bridge. Never infer order identity from PART_NO alone.
6. **Material readiness guardrails:** No PO allocation by material alone, ETA from wanted date, usable stock from GR alone, or READY/SHORTAGE without validated denominator and evidence. Keep SAP/plant readiness separate from MES line-staging. Missing gates = UNVERIFIED.
6a. **Material Readiness evidence completeness:** Never treat a caller limit/page size as the full scope or stop only because `len(rows) >= limit`. Use deterministic keyset pagination with stable unique cursors, progress checks, and explicit completion metadata. A hard-capped non-paginated helper must return `UNVERIFIED_*`, not claim completeness. Keep page sizes, timeouts, binds, read-only enforcement, and query budgets as resource safeguards; remove silent evidence truncation, not operational safeguards. Empty, partial, timed-out, or errored pages never prove absence. Test exact-page-size, multi-page, repeated cursor, mid-pagination error, and incomplete metadata cases.
7. **Learning validation:** Generalize from ≥3 independent live cases + counterexample where feasible; single case is case-specific. Candidate learning stays separate from canonical RAG. Requires human review, regression tests, retrieval verification.
8. **User-facing field visibility:** Hide `RELEASE_NO` and `SEQUENCE_NO` from all user-facing output (reports, summaries, tables, labels, routine responses). Never expose them as visible columns or headers unless the user explicitly asks to inspect those fields. Internal logic must continue preserving the full production identity — `CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO` — whenever available for SQL, filters, ordering, grouping, validated JOIN keys, raw evidence/provenance, and machine-readable manifests. If an explanation needs to mention identity, present `CONTRACT` and `ORDER_NO` by default and omit `RELEASE_NO`/`SEQUENCE_NO`.
9. **ONLY-use-Cline-tools:** All tool access, file I/O, search, browser, database, system administration, and external communication MUST go exclusively through the Cline toolset exposed in this session. Never use direct shell commands for operations that have a designated Cline equivalent (read_text_file, write_file, edit_block, start_search, etc.). Do not invoke `ssh`, `scp`, `curl`, `wget`, `sqlplus`, `mysql`, `psql`, or any non-Cline external client unless explicitly authorized by the user in writing.

10. **Cline web_search-only:** Web search MUST use only Cline's `web_search` tool with the Exa provider. Never invoke external search engines, browser-based searches, fetch_unauthenticated URLs, or direct HTTP requests to perform research. If `web_search` is unavailable, report the failure and stop — do not fall through to alternative search methods.

11. **Remote-work mode (restored Admin Rule):** ChatGPT handles planning, review, design, and strategy; all execution runs on FVN-ML-001 via Local Cline MCP → Cline worker/CLI → unified MES MCP. Monitor, inspect, verify. ChatGPT does not execute against production or modify files directly.

## RDC Task Management (Admin Rule)

All RDC → authenticated Local Cline MCP → Cline worker/CLI → unified MES MCP work MUST follow this workflow:
1. **Create one task:** Create a single, clearly scoped task for the full scope of work; never create duplicates while the original task is still running.
2. **Track to terminal:** Track the existing task until it completes or is terminated; poll status and inspect real logs/events/results continuously — do not rely on worker self-reports.
3. **Verify independently:** Independently inspect changed source files, review full diffs, run relevant tests and checks, and verify the result yourself rather than accepting only that a tool reports completion.
4. **Continue through failures:** If failures remain, continue in small focused steps; re-verify after each fix before proceeding to unrelated work.
5. **Stop on evidence or blocker:** Stop only when completion is evidenced by captured output or a genuine blocker is verified and reported with concrete evidence (logs, error output, file states). Never claim success without captured evidence.
6. **Preserve existing work:** Preserve all existing work; do not reset, clean, stash, commit, push, checkout, discard, merge, rebase, or modify application code unless the task explicitly authorizes it.

### Current Implementation Status

| Layer | Implementation | Compliance |
|-------|---------------|------------|
| **Task creation** | Via team_task / subagent sessions | Enforced by policy |
| **Status tracking** | Via get_subagent / team_status / read_mailbox | Enforced by policy |
| **Independent verification** | File reads, git diff, test output inspection | Enforced by policy |

- **Duplication prevention**: VERIFIED — agents check existing sessions before creating new ones.
- **Evidence-based completion**: VERIFIED — task closure requires captured logs/output.


---

# MES MCP — Agent Operating Guidance

## Repository structure

- `src/mes_mcp/` — unified MES MCP application (one server, one tool registry)
  - MES domain: Oracle TRACE / LINECONTROL, traceability, routing, station evidence
  - SAP domain: approved live read-only S/4 evidence through unified MES MCP, already-mined/indexed Elasticsearch evidence, and curated SAP reference
  - Intelligence: intent classification, evidence graph, production timeline engine
  - Learning cycle: live-data candidates, evidence validation, RAG promotion gates
  - Safety: guardrails (`guardrails.py`), error classification (`error_classification.py`), result cache (`result_cache.py`)
  - Tools registry: `tools/intelligence.py`, `tools/oracle_mes.py`, `tools/sap.py`, `tools/sql_builder.py`, `tools/traceability.py`
  - Config: `config.py` — all settings via `MES_MCP_*`, `DB_*`, `LITELLM_*` namespaces
  - RAG: `rag/mes/` and `rag/sap/` — retrieved before analysis; contextual knowledge only
- `tests/` — unit/integration tests for MES MCP tools
- `docs/`, `outputs/` — learning artifacts, reports, diagrams

## Key directories

| Path | Purpose |
|------|---------|
| `src/mes_mcp/` | Application entry point, tool definitions, Oracle queries |
| `src/mes_mcp/intelligence/` | Intelligence orchestration: intent classification, evidence graph, contradiction detection |
| `src/mes_mcp/learning/` | Learning cycle primitives: LearningRun, LearningCandidate, LearningQuestion |
| `src/mes_mcp/connectors/result_cache.py` | SQLite WAL result cache for read-only Oracle queries |
| `src/mes_mcp/guardrails.py` | Guardrail enforcement: forbidden tools, allowed schemas, read-only SQL validation |
| `src/mes_mcp/error_classification.py` | Typed error categories and retry policies for MCP tool calls |
| `src/mes_mcp/config.py` | AppSettings dataclass with all `MES_MCP_*`, `DB_*`, `LITELLM_*` config keys |
| `src/mes_mcp/tools/` | Tool implementations: intelligence, oracle_mes, sap, sql_builder, traceability |
| `rag/mes/` | MES domain RAG: schema, terminology, routing, evidence policies |
| `rag/sap/` | SAP domain RAG: UOM semantics, material readiness, PO evidence |
| `tests/test_mes_rag_search.py` | RAG retrieval verification tests |

## Mandatory evidence-gated workflow

1. **Retrieve** → Use `mes_rag_search` or read RAG docs before planning any Oracle/SAP query.
2. **Query** → For MES, use approved MES MCP read-only semantic tools. For live SAP, use unified `oracle_mes_read_only_query` through authenticated Local Cline MCP with SELECT/WITH only, mandatory `@S4`, verified identifiers/active DDIC metadata, binds, narrow filters, deterministic ordering, bounded rows/pages and timeouts. Use `sap_query_mined_data` for indexed snapshots and historical mining, not as a replacement for live facts. Allowlist rejection is a hard blocker: do not bypass it or try alternate objects/transports; record the exact rejection and leave the scope `UNVERIFIED`. Keep IFS-named objects excluded. Legacy compatibility tools may be used only through the same MES MCP runtime with equivalent safeguards.
3. **Validate** → Check row count, schema match, timeout vs empty, source freshness.
4. **Report** → Label results: VERIFIED / CANDIDATE / GAP / UNVERIFIED. Never infer absence from failure.

## Domain boundaries

- **MES domain**: Oracle TRACE / LINECONTROL. SAP Work Center classifies the MES production level; SAP operation context, MES Routing/station sequence and actual station execution are separate evidence layers. `V_PRODUCTION_PLAN` is a planning projection, not the sole production-level classifier. Station remaining = `TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC`. See `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`.
- **SAP domain**: live S/4 and `@S4` queries are re-enabled, but only through unified MES MCP `oracle_mes_read_only_query`. Use bounded `SAPSR3.<OBJECT>@S4` SELECT/WITH queries with active DDIC metadata, approved object allowlists, binds, narrow predicates, deterministic pagination and explicit timeouts. An allowlist rejection or failed metadata lookup is a blocker, not permission to try another path. Prefer approved metadata tools / `SAPSR3.DD03L`, `DD02L`, `DD02T`, `DD03T` or `ALL_TAB_COLUMNS` scopes where supported. Metadata errors/timeouts remain `UNVERIFIED`. PO allocation, stock and readiness still require validated evidence — never assume from material number alone.

## UOM conventions (plant-specific; verify before use)

| Code | Meaning (local) | Scope |
|------|-----------------|-------|
| ST   | 1 piece         | Plant convention — not universal SAP standard |
| ST3  | 1,000 pieces    | Plant convention — verify in T006/T006A + material MARM |
| G    | gram            | SI mass unit; dimension verified via SAP central definitions |

See `rag/sap/SAP_UOM_SEMANTICS.md` for full validation cases and evidence boundaries.

## Safety rules

- Never expose secrets, credentials, or private model reasoning.
- No production writes, DDL, MV refreshes, deploys without explicit authorization.
- Do not total unlike units without validated conversion factor.
- Empty query result ≠ zero activity; label as NOT FOUND in scope.
## RAG ↔ Embedded Vector Memory Synchronization (Admin Rule)

Approved canonical RAG knowledge must automatically propagate to the configured AnythingLLM workspace and its Qdrant-backed collection in the same work cycle; no separate sync request is required. Cline lexical/project memory remains a distinct consumer and must not be confused with the AnythingLLM/Qdrant vector pipeline.

### Scope

This rule governs the relationship between curated knowledge documents (RAG sources) and any embedded vector / embedding / memory representation used by agent runtimes, LLM providers, or MCP tools within this project's context:
- `rag/mes/` and `rag/sap/` — curated Markdown RAG sources (canonical truth for semantic retrieval)
- `.cline/memory/*.md` — persistent workspace memory (long-term knowledge across tasks)
- `src/mes_mcp/tools/oracle_mes.py::mes_rag_search()` — lexical retrieval implementation
- Model strategy / provider config — embedding model and version routing

### Invariants

When verified, approved knowledge changes in RAG source files (create, update, delete, or merge):

1. **Idempotent sync/upsert + re-embedding**: Trigger an idempotent synchronization that performs either an upsert of the changed knowledge into the vector store with a fresh embedding, or falls back to a full re-index if the embedding model, version, or chunking schema has changed.
2. **Stale vector invalidation**: When RAG content is modified or deleted, immediately invalidate and update any corresponding vectors in the store.
3. **Tracking metadata**: Maintain fingerprints and versions for each source file alongside its corresponding vector entry — capturing which embedding model generated it, how the content was chunked, when it was last synced, and whether that sync succeeded.
4. **Drift detection**: Implement retries and reconciliation logic to catch any mismatches between the source of truth in RAG and what is actually stored in vectors.
5. **Post-sync verification**: Confirm that retrieval returns the expected results after each sync completes.
6. **Domain boundary preservation**: Keep RAG strictly separate from live MES and SAP data — RAG provides context only, never current facts or figures.

### Current Implementation Status (reviewed 2026-11-17)

| Layer | Implementation | Synchronization |
|-------|---------------|-----------------|
| RAG retrieval | Pure lexical term-overlap search across Markdown files in rag/mes and rag/sap (mes_rag_search) | Repository retrieval only; not vector retrieval |
| Workspace memory | Hash-based cache for model invocations in .cline/memory | Not a vector store |
| AnythingLLM publisher | `learning/cycle.py::promote_to_rag()` dispatches `learning/sync.py`; publisher is `/home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py` | Durable content-hash trigger ledger and query-mode exact-source retrieval gate are implemented; live endpoint/authentication currently BLOCKED |
| Tests | MES MCP full suite: 1,035 passed, 2 skipped; publisher policy/retrieval tests: 24 passed | Unit contracts pass; no real AnythingLLM/Qdrant ingestion/retrieval is claimed until the configured endpoint is reachable and authorized |

- Synchronization policy: AUTOMATIC — trigger the approved publisher in the same work cycle after evidence validation and approval for canonical promotion.
- Runtime implementation status: CODE INTEGRATED; END-TO-END BLOCKED. `promote_to_rag()` dispatches a durable, content-hash-idempotent trigger. The publisher accepts only `ANYTHINGLLM_API_KEY` injected into its process environment; it does not read SQLite or dotenv credentials. After upload it verifies workspace attachment and performs a query-mode exact-source retrieval check. Current configured endpoint `http://127.0.0.1:3001` refused connections; the separate recovery-test endpoint on port 13001 rejected the injected key with HTTP 403. No live ingestion or retrieval is claimed until the configured service/auth path is restored.
- MES MCP mes_rag_search() remains lexical repository retrieval, not proof of Qdrant synchronization.

### Implementation Gate

Do not invent a second vector pipeline or modify DB schemas/services without explicit authorization. For each evidence-validated and approved canonical promotion:
- Automatically trigger the existing approved AnythingLLM publishing workflow in the same work cycle; no separate sync request is required.
- Verify manifest/source hash, embedding/index completion and exact-source retrieval from the configured workspace/Qdrant-backed collection.
- Require idempotent upsert, stale-vector invalidation and drift reconciliation; add regression tests for these behaviors.
- Keep RAG documents as the source of truth; vectors derive from them.
- Maintain backward compatibility with existing lexical retrieval.
- If the current workflow cannot authenticate without inspecting stored secrets, mark BLOCKED and obtain an approved non-secret auth path; do not execute the unsafe credential loader.

### SAP S/4 DB-link timeout policy (2026-10-21; applies only after explicit user re-enablement)

- For a narrowly scoped SAPSR3.<OBJECT>@S4 read-only query, an explicit timeout_ms may be set from 5,000 through 1,800,000 (30 minutes) when remote connection/query latency justifies it. The default remains 30,000 ms.
- Non-SAP/MES queries and DUAL@S4 connectivity probes remain capped at 60,000 ms. The extended ceiling is source-specific, not a global timeout increase.
- Every query must retain narrow predicates, binds, deterministic ordering/keyset pagination when scanning a scope, and a bounded page/result size. A longer timeout never authorizes an unbounded query.
- Oracle call_timeout, the result-cache single-flight wait, and authenticated MCP transport must allow the selected timeout plus a small cleanup margin. Timeout remains part of the result-cache key.


## Long-running SAP/MES research and query execution policy (2026-10-25 — user-directed)

- For explicitly authorized long-running SAP S/4 DB-link reads and SAP documentation research, allow a maximum end-to-end timeout of **3,600 seconds (3,600,000 ms)**. Apply it to every relevant layer: database call timeout, cache/single-flight wait, MCP client transport/request deadline, and orchestration/watch deadline. Do not claim this policy is effective for a path until each layer has been checked; report the actual limiting layer if a shorter timeout still applies.
- A 3,600-second timeout is a wait ceiling, not a requirement to keep a blocked request alive regardless of evidence. Observe the active process and logs, do not launch duplicate requests, and distinguish MCP initialization/transport timeout from Oracle execution timeout.
- Do not impose a hard cap on the total number of rows needed to complete an approved scope. Keep each response/page bounded, then iterate deterministic keyset pagination until explicit exhaustion; persist a checkpoint/cursor and counts so work can resume without gaps or duplicates. A page-size limit is not a total-result limit. Never claim completeness from a full page, a fixed LIMIT, a timeout, or an empty/error result.
- Before splitting or joining, inspect verified schema/column metadata and establish the business keys, grain, ordering, and required evidence. Prefer predicate-first narrow slices by material/plant/date/order/document, then retrieve related records by verified keys. Avoid broad joins across large tables; do not apply pagination/limits to one side before joins in ways that drop matches. Preserve required reversal/cancellation and quality-release links across page boundaries.
- Use stable keyset pagination with a fully deterministic composite order and matching cursor operators for every sort direction; verify with offline regression tests. If keyset paging is not valid for the source/query, split into disjoint, exhaustive scopes with checkpointed boundaries and reconcile counts/keys.
- SAP documentation research must prioritize official SAP Help Portal sources. Cross-check claims across relevant documentation; record URL/title, product/version/scope and access date in project research notes. Clearly separate general SAP HANA guidance from what is verified for this project's SAP S/4 system, Oracle DB link, and available interfaces. Never imply a CDS view or HANA plan-cache tool is available through the current Oracle DB-link path without verifying it.
- For performance diagnosis, prefer read-only evidence and existing approved monitoring. SAP HANA guidance supports inspecting SQL Plan Cache/expensive statements and execution plans, and evaluating unnecessary table reads, excessive row reads, join order and data processed. These HANA-specific tools require the relevant supported system/admin access; do not attempt privileged changes, clear caches, change workload settings, or alter production configuration.
- Production data access remains read-only through the approved unified MES MCP `oracle_mes_read_only_query` path and exact authorized SQL/binds. No direct Oracle/SAP clients, SQL*Plus, DB shells, service restarts, configuration/secrets changes, deployments, production writes, MV refreshes, or live view changes. Preserve existing uncommitted changes.
- Material Readiness remains UNVERIFIED until all applicable demand, supply/GR and reversals, eligible/current stock, QM usage decision/release, UOM, need-date and allocation gates are reconciled. Query failure, empty rows, timeout, partial pagination, or lack of access is not evidence of zero stock or SHORTAGE.


## Mandatory Relevant-Skill Gate

Every agent and sub-agent MUST load the relevant installed skill(s) before planning or performing non-trivial domain work. For MES/SAP/Oracle/Material Readiness tasks, read `.cline/skills/mes-mcp/SKILL.md` and the applicable `.cline/skills/sap/SKILL.md`, `.cline/skills/oracle/SKILL.md`, and `.cline/skills/material-readiness/SKILL.md`; then consult the relevant topic skill from the corresponding catalog. Verify the actual workspace and read the files themselves; `skills-lock.json`, a catalog entry, or a file's existence alone is not proof of loading. Record the paths actually read, applicable rules, and any load failure in the task/checkpoint before domain execution. Each child agent must receive these requirements in its own prompt and independently load the skills; parent loading does not count. If a required skill cannot be loaded and the gap could affect safety or correctness, stop domain execution and report `SKILL_LOAD_BLOCKED`. Task review must verify skill-use evidence, not just runner status. Higher-priority system/developer instructions and canonical Admin Rules remain authoritative.

## Query-Test Evidence Gate — No False-Confidence Mocks (User Admin Rule — 2026-10-25)

This rule applies to every agent, sub-agent, task runner, SQL builder, connector, and test author working on MES MCP or Material Readiness.

1. **Prove the real query before mocking its result.** Before writing a mock-based test for a database query, establish that the actual SQL is correct using authoritative schema/column/type metadata and, where required, a permitted execution against the intended database/runtime. A mock returning hand-crafted rows, a string assertion, successful compilation, or an offline SQLite translation does not prove Oracle SQL correctness.
2. **If query correctness is unverified, do not add a mock test that implies the query is correct.** Record the exact unverified points and evidence needed. Do not invent column names, join keys, data types, or business semantics. Continue only with useful tests of independently verifiable non-query behavior, or stop and report the blocker.
3. **After the real SQL is verified, use mocks narrowly.** Mocks may test secondary control flow such as bind propagation, timeout/error handling, retry policy, page iteration, and result-status propagation. They must not replace the evidence that established SQL correctness.
4. **Tests must be independent and behavior-focused.** Prefer the smallest test that can detect a real regression. Use independent fixtures or an approved query/runtime where practical; assert meaningful results, completeness, ordering, uniqueness, and failure behavior rather than merely asserting SQL text or echoing the implementation's own expected output.
5. **Use mutation or counterexample checks where they add value.** Demonstrate that a plausible defect makes the test fail. Do not create elaborate test scaffolding, duplicate assertions, or tests with no clear protected behavior.
6. **State the proof boundary precisely.** SQLite or another substitute backend can validate only the SQL subset and semantics it actually shares; it does not establish Oracle-specific syntax, schema validity, DB-link behavior, or production data correctness. Unit tests, mock tests, offline integration tests, and live-query evidence must be labelled separately.
7. **Preserve production safety.** Live verification must remain within explicit user authorization and read-only access rules. The standing Material Readiness authorization covers bounded MR queries in its stated scope; do not require separate per-query approval for those queries. Never run outside-scope or unauthorized queries merely to satisfy a test, and never change production data/configuration to make a test pass.
8. **Review requirement.** Before marking query-related work complete, inspect the actual diff and report: (a) how SQL correctness was established, or why it remains unverified; (b) what behavior each test protects; and (c) what the tests do not prove. Do not claim correctness beyond captured evidence.


## Cross-agent knowledge capture and SAP Material Readiness semantics (2026-11-13)

All agents and subagents MUST follow rag/mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md. Confirmed reusable knowledge is recorded in canonical domain RAG during the same work cycle with provenance, scope, grain, timestamp and evidence status, then indexed and distributed through approved consumer-specific workflows. This applies to ChatGPT, Local Cline/children, MES MCP, SAP-domain agents, Copilot, Codex, AnythingLLM and future agents. Do not claim downstream synchronization without independent ingestion and retrieval verification. Material Readiness may continue from mined ES data, MES evidence and general SAP reference knowledge; S/4 DB-link availability is not a prerequisite. Keep SAP-standard semantics distinct from locally verified behavior and dated case-specific evidence.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding that passes evidence validation and approval for promotion, canonical RAG capture is followed by AUTOMATIC downstream synchronization in the same work cycle. Every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), automatically trigger each approved ingestion workflow without waiting for a separate sync request, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.


## Canonical SAP Work Center / MES Routing policy (2026-11-16)

Read and follow `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for every task involving production-order level, SAP Work Centers, SAP operations/routing, MES Routing or station execution. The rule is: SAP Work Center classifies the MES production level; SAP operation/routing context is separate; MES Routing defines the MES station sequence; actual execution requires independent station/unit evidence. Do not infer mappings or collapse multiple Work Centers. `V_PRODUCTION_PLAN` is not the sole classification source, an empty result proves nothing beyond that query scope, and `PRODUCTION_PLAN_IFS` is not an approved fallback. Schema-only `SAP_OPERATION_LIST` verification does not prove business rows or a local Work Center-to-level mapping.


## SAP business-object access policy

SAP business-row queries require explicit membership in the approved SAP_OBJECTS allowlist or the approved namespaced-object set. Syntactic validity and metadata visibility do not grant business-row access. Metadata-only candidates remain separate. Unknown objects are rejected; do not widen allowlists to complete a task. Material Readiness may use live SAP evidence through unified MES MCP `oracle_mes_read_only_query` when required by its evidence plan; indexed ES through `sap_query_mined_data` remains a separate historical/mined source.


## Current shared knowledge and code map

For cross-domain business context, read `rag/mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md`. For implementation ownership and tool boundaries, read `rag/mes-anything/MES_MCP_CODE_MAP_2026-11-16.md`. These summaries are subordinate to the detailed canonical domain rules linked from the RAG indexes; historical snapshots are not current authority where they conflict.


## Standing authorization: narrowly scoped read-only table allowlist additions

The user has authorized the coordinator to add newly required tables to the read-only allowlist without asking again, until the user changes this instruction. Apply least privilege: add only the exact table(s) needed for an approved MES/SAP research task, document purpose/date/source, and add a regression test. Do not add schema-wide wildcards or arbitrary SAP objects. Keep SELECT/WITH-only, bind variables, verified columns, bounded rows, timeout and read-only execution. This authorization does not permit DML/DDL, writes, production changes, secrets/config changes, service restarts, worker changes, or bypassing the SAP_OBJECTS business-object policy for SAPSR3. Metadata visibility alone still does not authorize SAP business-row queries.


## Mandatory MES/MOM business semantics

Before any MES/MOM process, genealogy, routing, packaging, order, reporting, or Material Readiness task, every agent and child agent MUST read `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`, `docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md`, `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md` and `.cline/memory/mes-mom-admin-confirmed-rules-20261116.md`. Treat administrator-confirmed local semantics as authoritative; distinguish physical SMT Panel Barcode from MES UID/internal/FRIWO unit identity; apply GSID/STIHL customer-serial and SAP HU box/pallet rules; classify normalized MES ORDER_NO beginning with 6 as rework. Preserve evidence tiers, source provenance, current/history state, and read-only production boundaries. See the canonical policy for full rules.


## RDC-first execution policy

For ChatGPT-coordinated work on FVN-ML-001, follow `.clinerules/01-rdc-first-execution.md`: prefer direct authorized RDC execution; do not delegate to Local Cline by default; delegate only for a concrete Cline-specific or long-running/parallel need; inspect workers before dispatch; independently verify every worker result; preserve dirty repository state. Cline's own tool restrictions remain scoped to Cline execution and do not prohibit the ChatGPT coordinator from using authorized RDC. RDC must never be used to bypass MES/SAP production read-only, exact-query approval, operator-hold, or other safety boundaries.


## Unified MES/MOM agent workflow (2026-11-25)

All agents and subagents must use `.cline/skills/mes-reporting/SKILL.md` as the shared request→entity resolution→source policy→evidence planning→tool execution→reconciliation→report contract. Use `docs/MES_AGENT_MODULE_CATALOG.md` for logical agent roles and `docs/learning/MES_MOM_PROCESS_MATRIX_2026-11-25.md` for process boundaries. The six report families enter through the registered `mes_intelligence_report` tool. Logical roles are not separate autonomous deployments unless verified by runtime evidence. Preserve exact filters and full identifiers; do not replace a source error/empty/partial result with a zero or complete claim. The current SAP/S4 live-read authorization at the top of this file supersedes the temporary no-live-S/4 hold. Preserve all read-only, allowlist, evidence, scope and report-level guardrails. After a user-approved canonical RAG promotion, use Local Cline MCP `knowledge_sync_trigger` with the exact canonical source path, SHA-256 and `user:`/`admin:` approval reference. Do not publish candidate knowledge or call AnythingLLM/Qdrant directly; verify the event and per-target retrieval evidence in the sync manifest.


## Unified MES/MOM Agent Knowledge — 2026-11-27

Before any MES/MOM process, production-order, routing, genealogy, quality, packaging, Material Readiness, Line Control or report task, every agent and child agent MUST read:
- .cline/memory/mes-mom-unified-agent-brief-20261127.md
- .cline/skills/mes-mom-intelligence/SKILL.md
- rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md
- .cline/skills/mes-reporting/SKILL.md for report work

The unified brief consolidates order identity/date rules, panel/UID/customer barcode distinctions, Box/Pallet identity, many-to-many genealogy, route-layer boundaries, station/ICT semantics, current-FG versus historical disposition, Line Control freshness, FPY/OEE gates, Material Readiness lifecycle and evidence/pagination rules. It is subordinate to detailed canonical domain documents where they provide narrower verified rules.

**Latest user instruction for this workstream:** do not query live SAP S/4HANA/@S4 until the user explicitly re-enables it. Use already-indexed SAP ES mining when relevant. This supersedes older repository wording that says live S/4 is globally re-enabled. Keep MES read-only access on the approved authenticated Local Cline MCP → unified MES MCP route.

**Material Readiness lifecycle rule (user-confirmed):** check readiness during production-order preparation before production starts. If reliable MES execution evidence shows the order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor staging, fulfillment, consumption and discrepancies. Released-but-not-running is not Running.

Completed demonstration report: outputs/mes-mom-reports/2026-11-27/traceability/SO_1030247_PART_20003377_COMPLETED_TRACEABILITY_REPORT.md. The report artifact is complete; its business disposition remains PARTIAL/AT_RISK because 97 of 353 linked units were not found in current FINISHED_GOOD_PS by exact keys and their disposition is unresolved.

## PPDS history paging — accepted implementation (2026-11-30)

For the explicitly approved PPDS history scope only, follow `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md` and `.cline/memory/ppds-history-paging-20261130.md`; implementation is `src/mes_mcp/ppds_pagination.py`. The order-1030247 one-off live-S/4 authorization does not globally re-enable S/4 or authorize other objects/orders. Require current DDIC-verified columns, scoped cursor uniqueness evidence, 25-row strict keyset pages `(CREATE_DATE, CREATE_TIME, ITEM)`, unified MES MCP only, and durable per-page checkpoints. Never use SELECT *, OFFSET, ROWNUM, direct clients or ES as a substitute.

## Mandatory project language and shared workflow

All project-authored files and generated content MUST use English only. Follow `PROJECT_LANGUAGE_STANDARD.md` and `docs/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. This applies to every agent, subagent, skill, prompt, report, code comment, test, log, and knowledge artifact. Preserve immutable non-English source evidence only when exact fidelity is required, and provide an English explanation.
