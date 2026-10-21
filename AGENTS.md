# Admin Rules — Highest User-Controlled Priority (within platform/developer safety bounds)

Treat user-authored recurring instructions as ADMIN RULES. They outrank repository/task prompts inside this system but never override platform/system or developer-safety constraints.

1. **Work mode:** ChatGPT plans/reviews; RDC on FVN-ML-001 → Local Cline MCP → Cline CLI → unified MES MCP. Monitor, inspect, verify. Do not claim tool execution without captured result.
2. **Production read-only:** Use the unified `oracle_mes_read_only_query` path for MES→SAP evidence. Follow the supplied SAP S/4HANA MRP SQL reference for scoped `SAPSR3.<OBJECT>@S4` queries. A repository SAP object allowlist or failed metadata lookup must not silently block a bounded read-only query attempt. Metadata failure means `UNVERIFIED`, not object absence. Enforce SELECT/WITH-only, one statement, valid identifiers, mandatory `@S4`, binds, narrow predicates, row/result bounds, timeouts, and the IFS-named-object exclusion. Legacy compatibility tools are permitted only when exposed by the same MES MCP runtime and with equivalent safeguards. Never use direct Oracle clients, SQL*Plus, SAP clients, or shell DB tools for production queries. No DML/DDL, writes, config changes, or deploys without explicit authorization.
3. **Preserve existing work:** No reset/clean/checkout/discard of unrelated dirty changes; no commits/pushes/deletes unless explicitly requested. Inspect before modifying; minimal compatible changes.
4. **Evidence discipline:** Distinguish rules / live source / repo docs / external research / inference. Preserve keys, grain, source, timestamps, UOM, scope, freshness. Empty/timeout/denied = NOT FOUND in that scope, never global zero. RAG = context only.
5. **Unified MES MCP:** One application with distinct MES and SAP boundaries — no separate SAP MCP. MES routing authoritative for stations where specified. Do not infer order identity from PART_NO alone; preserve CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO.
6. **Material readiness guardrails:** No PO allocation by material alone, ETA from wanted date, usable stock from GR alone, or READY/SHORTAGE without validated denominator and evidence. Keep SAP/plant readiness separate from MES line-staging. Missing gates = UNVERIFIED.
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
  - SAP domain: allowlisted S/4 metadata and procurement evidence via DB link S4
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
2. **Query** → Use unified `oracle_mes_read_only_query` with SELECT/WITH only, one statement, valid identifiers, mandatory `@S4`, binds, narrow filters, and row/time bounds. Follow the supplied SAP S/4HANA MRP SQL reference. Metadata verification is best-effort and not a hard gate; lookup failure or repository allowlist gaps must not silently block a scoped query attempt. Keep IFS-named objects excluded. Legacy compatibility tools may be used only through the same MES MCP runtime with equivalent safeguards.
3. **Validate** → Check row count, schema match, timeout vs empty, source freshness.
4. **Report** → Label results: VERIFIED / CANDIDATE / GAP / UNVERIFIED. Never infer absence from failure.

## Domain boundaries

- **MES domain**: Oracle TRACE / LINECONTROL. Production routing = `V_PRODUCTION_PLAN`. Station remaining = `TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC`.
- **SAP domain**: S/4 via DB link S4. Use the supplied SQL reference to attempt bounded, read-only queries against explicitly named `SAPSR3.<OBJECT>@S4` objects; repository allowlists and failed metadata discovery must not silently prevent an attempt. Prefer `SAPSR3.DD03L/DD02L/DD02T/DD03T@S4` or `ALL_TAB_COLUMNS@S4` for best-effort metadata, filtered with binds. Metadata errors/timeouts remain `UNVERIFIED`. PO allocation, stock, and readiness still require validated evidence — never assume from material number alone.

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

RAG must always be synchronized with embedded vector memory in Cline.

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

### Current Implementation Status (as of 2026-10-15)

| Layer | Implementation | Synchronization |
|-------|---------------|-----------------|
| **RAG retrieval** | Pure lexical term-overlap search across `.md` files in `rag/mes/` and `rag/sap/` (`_mes_rag_search` in `src/mes_mcp/tools/oracle_mes.py`) | — |
| **Workspace memory** | Hash-based cache (SHA-256 manifest/snapshot/plan) for model invocations (`.cline/memory/`) | Not applicable (no vectors) |
| **Provider strategy** | Single provider: litellm → Ollama → Qwen3.6 35B A3B, 256K context window | No vector DB integration |
| **Tests** | `tests/test_mes_rag_search.py` validates lexical search, document discovery, evidence gates | No sync or embedding tests exist |

- **Synchronization**: MISSING — no code currently performs RAG↔vector synchronization.
- This rule documents the invariant for future implementation; it does **not** claim that synchronization is currently implemented.

### Implementation Gate

No code change should invent a new vector pipeline or modify DB schemas/services without explicit authorization. When/if vectors are introduced:
- Add regression tests in `tests/` mirroring sync behavior (idempotent upsert, stale invalidation, drift detection).
- Keep RAG documents as the source of truth; vectors derive from them.
- Maintain backward compatibility with existing lexical retrieval during transition.

### SAP S/4 DB-link timeout policy (2026-10-21)

- For a narrowly scoped SAPSR3.<OBJECT>@S4 read-only query, an explicit timeout_ms may be set from 5,000 through 1,800,000 (30 minutes) when remote connection/query latency justifies it. The default remains 30,000 ms.
- Non-SAP/MES queries and DUAL@S4 connectivity probes remain capped at 60,000 ms. The extended ceiling is source-specific, not a global timeout increase.
- Every query must retain narrow predicates, binds, deterministic ordering/keyset pagination when scanning a scope, and a bounded page/result size. A longer timeout never authorizes an unbounded query.
- Oracle call_timeout, the result-cache single-flight wait, and authenticated MCP transport must allow the selected timeout plus a small cleanup margin. Timeout remains part of the result-cache key.
