# Shared Agent Execution and Learning Workflow

**Status:** Mandatory cross-project operating contract
**Effective date:** 2026-11-30
**Projects:** `mes-mcp`, `mes-anything`, `local-cline-mcp`
**Language:** English only for all project-authored content; see `PROJECT_LANGUAGE_STANDARD.md`.

## 1. Roles and ownership

- **Coordinator:** Owns scope, evidence plan, conflict resolution, canonical knowledge changes, approval gates, and final verification.
- **Read-only discovery agents:** Inspect approved sources, schemas, bounded data, code, and documentation. They return evidence and candidate hypotheses; they do not edit trusted knowledge or production code unless explicitly assigned.
- **Domain agents:** Execute only within their registered source and domain boundaries. They must use shared skills and governed tools rather than inventing parallel business logic.
- **Publisher / ingestion workers:** Move approved canonical sources through configured ingestion paths and record per-consumer verification. They do not approve knowledge or alter source meaning.

## 2. Mandatory execution sequence

1. **Resolve intent:** Identify the business question, project, entity, report family, lifecycle state, exact scope, and requested deliverable.
2. **Load current authority:** Read project `AGENTS.md`, the current handoff/dynamic memory, relevant domain rules, shared skills, report contracts, and code ownership map. Resolve dated conflicts by current user instruction and canonical precedence; never silently merge contradictions.
3. **Build an evidence plan:** List each claim, required source, exact keys/grain, filters, timestamp, pagination strategy, evidence state, and fallback boundary. Distinguish live MES, live SAP, indexed snapshots, curated RAG, reference knowledge, and inference.
4. **Check authorization and tools:** Inspect the registered MCP tool inventory and exact schemas. Use only approved authenticated paths. A denied or unavailable tool is a hard blocker for that evidence path; do not bypass it.
5. **Discover and query:** Inspect metadata before business rows; use bounded, deterministic, read-only queries. Preserve full identifiers and raw source values. Use durable keyset pagination for large scopes and prove terminal exhaustion.
6. **Validate:** Reconcile row counts, grain, keys, cursor uniqueness/advancement, duplicate/missing scopes, freshness, contradictions, and independent evidence. Treat empty, partial, timed-out, denied, stale, or truncated results as scope-limited evidence, never global absence.
7. **Analyze:** Separate verified facts, user-confirmed rules, schema facts, execution facts, candidate hypotheses, and unknowns. Do not infer status mappings, joins, quantities, completion, readiness, shortage, or causality without validated semantics.
8. **Deliver:** Produce a reproducible report and machine-readable artifacts when appropriate. Include scope, source/tool, exact filters, timestamp, row count/grain, pagination, evidence matrix, confidence, contradictions, and limitations. `COMPLETE` means evidence-scope completeness, not operational health or readiness.
9. **Capture learning:** Record reusable findings in English with provenance, scope, grain, evidence status, source version/hash, validation cases, counterexamples, and expiry/revalidation conditions. Keep draft, evidence-validated, approved, promoted, and rejected states distinct.
10. **Distribute and verify:** For approved canonical changes, enumerate all applicable consumers (Cline skills/memory, MES MCP RAG, AnythingLLM workspaces, Qdrant collections, Copilot, Codex, and other registered runtimes). Use only approved idempotent sync workflows. Verify exact source/version retrieval independently per target and record PASS, FAILED, BLOCKED, or NOT_APPLICABLE with evidence.
11. **Close accurately:** Report `KNOWLEDGE_CAPTURED`, `SYNC_PARTIAL`, `SYNC_VERIFIED`, or `SYNC_BLOCKED` as supported. File presence, upload success, health checks, and vector counts alone are not retrieval proof. Preserve unrelated work and do not claim completion while applicable sync targets remain unresolved.

## 3. Evidence states

Use the established domain evidence labels, including `USER_CONFIRMED_RULE`, `SCHEMA_VERIFIED`, `LIVE_ROWS_VERIFIED_FOR_SCOPE`, `EXECUTION_VERIFIED_FOR_SCOPE`, `MAPPING_VERIFIED`, `MES_ROUTE_VERIFIED`, `CANDIDATE`, `UNVERIFIED`, `NOT_FOUND_IN_THIS_SCOPE`, `TIMEOUT`, and `BLOCKED`. Do not upgrade evidence state merely because a workflow or agent completed.

## 4. Production and security boundaries

- Production access is read-only. No DML, DDL, production writes, materialized-view refresh, secret/access-control changes, deployment, service restart, or worker/miner activation without separate explicit authorization.
- Use authenticated Local Cline MCP to the unified MES MCP fixed-purpose tools. Never use direct Oracle/SAP clients, raw database connections, direct Elasticsearch, or alternate transports.
- Respect exact SAP object allowlists and current live-S/4 scope instructions. A narrow exception does not grant broader access.
- Never expose credentials, tokens, private identifiers, or secret-bearing environment values in reports, logs, or handoffs.

## 5. Reusable report and mining workflow

For each large data capture, persist: cohort definition, source metadata evidence, selected projection and provenance, exact scope filters, cursor contract, per-scope checkpoint, per-page result status, raw rows, normalized exports, final manifest, checksums, QA results, and a concise interpretation report. Record zero-row scopes separately from failed or incomplete scopes. Keep snapshot semantics separate from transaction semantics.

## 6. PPDS history case study — 2026-11-30

The production-order cohort used client `500`, basic start date `AFKO.GSTRP` from `2026-12-07` through `2026-12-13` inclusive, all plants, and 180 distinct orders. The direct PPDS source was `SAPSR3.ZTB_PPDS_HISTORY@S4`, captured only through authenticated Local Cline MCP → unified MES MCP read-only query. The exact per-order capture completed 180/180 scopes: 148,899 rows across 176 orders, 840 pages, and four verified empty scopes. The final manifest reports zero failed orders, no missing/unexpected cohort orders, and no per-order count mismatches.

Descriptive observations from the captured rows: all 148,899 rows reported plant `6730`; 1,909 distinct material numbers were present; the non-empty per-order row-count median was 472.5, minimum 14, maximum 9,362. Raw `CATEGORY` counts were `AU=115,972`, `AV=26,209`, `AC=5,695`, and `AD=1,023`. These are source-code distributions only; business meanings are not assigned. The four empty scopes are `000001026708`, `000001031018`, `000006001223`, and `000006001309`.

Quantity fields show mixed sign/zero patterns by category, but their business semantics are not validated by this capture. Do not sum dated snapshots, treat them as transaction deltas, or infer produced quantity, consumption, shortage, release, or readiness. The history capture date range is `2026-09-25` through `2026-11-29`; it does not prove later state. The exact final report and manifest are stored under `mes-mcp/outputs/mes-mom-reports/2026-11-30/ppds/next_week_gstrp_2026-12-07_to_2026-12-13/ppds_history_capture/`.

## 7. PPDS workflow reuse boundary

The reusable implementation is `src/mes_mcp/ppds_pagination.py` with `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md`. For every new PPDS run, obtain explicit authorization for the exact source/client/order scope, re-read current live DDIC metadata, verify every projected field, independently validate the scoped cursor tuple, use explicit projection and exact binds, page with strict keyset `(CREATE_DATE, CREATE_TIME, ITEM)`, and checkpoint only complete pages. The 2026-11-30 cohort approval does not authorize another live-S/4 scope. The earlier 122-column single-order capture was workbook-derived, not proof of a fully live-DDIC-verified projection.
