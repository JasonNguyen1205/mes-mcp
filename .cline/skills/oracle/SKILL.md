---
name: oracle
description: Oracle Database skill router for MES MCP engineering, Oracle SQL design, SAP S/4 data model research, and safe database troubleshooting. Always obey MES MCP Admin Rules for live production data.
version: 1
---

## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy: read rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md before SAP research.
Current SAP facts MUST use live S/4 through authenticated Local Cline MCP → unified MES MCP. Discover unclear object/column/type/key/join semantics from live DDIC before business rows. Never use SAP ES mining as fallback; use only for explicitly requested snapshot/history analysis. Keep SELECT/WITH-only, approved allowlists, binds, narrow predicates, bounded pagination, timeouts and production-read-only controls. If live evidence is blocked, report BLOCKED/UNVERIFIED; do not switch source or transport.


# Oracle Skill for MES MCP

## Mandatory authority boundary

For all live MES or SAP production data, this skill is subordinate to `.clinerules/00-core.md`, `.clinerules/50-security.md`, and the applicable Admin Rules. The only approved live query path is `mes-mcp__oracle_mes_read_only_query` using read-only `SELECT`/`WITH` statements, verified columns, bounded predicates and page sizes, explicit timeouts, and evidence-backed result verification.

Do not use direct Oracle clients, SQL*Plus, SAP clients, `tnsping`, DB shells, `sap_query`, or the generic user-level `oracledb` scripts to query production. Do not write production data, refresh materialized views, change service configuration, restart services, rotate secrets, or deploy during research. Generic Oracle references do not grant permissions.

## Skill routing
- For SAP-specific domain topics, use `.cline/skills/sap/SKILL.md` and `.cline/skills/sap/SAP_SKILL_CATALOG.md`; all live SAP/MES production reads remain restricted to `mes-mcp__oracle_mes_read_only_query`.

1. Read `.cline/skills/mes-mcp/SKILL.md` for evidence gates and query safety.
2. Read `.cline/skills/oracle/ORACLE_SKILL_CATALOG.md` to locate the specific Oracle reference. The complete Oracle library is retained under `.agents/skills/db/` (including its root `SKILL.md` and all topic documents).
3. Read only the smallest relevant source files; do not dump the entire skill library into context.
4. For SAP data-model and BOM questions, consult the project's SAP RAG references, then verify every field, join and result through the approved query tool. Do not treat skill examples as verified schema.
5. For coding changes, use the repository's existing architecture, preserve uncommitted work, add focused tests, run relevant tests and `git diff --check`, and review the final diff.

## SAP order identifier rule

Normalize `AUFNR` by trimming leading zeroes for comparison and display, e.g. `LTRIM(AUFNR, '0')`. Preserve the original SAP value when required for joins or downstream SAP operations. Do not assume candidate order numbers exist without live evidence.

## Relevant Oracle topics

- Schema discovery and Oracle error handling: `.agents/skills/db/agent/schema-discovery.md`, `.agents/skills/db/agent/ora-error-catalog.md`.
- SQL correctness, patterns and injection avoidance: `.agents/skills/db/sql-dev/`.
- Database links: `.agents/skills/db/features/database-links.md`.
- Python driver/pooling guidance (reference only for code): `.agents/skills/db/appdev/python-oracledb.md`, `.agents/skills/db/appdev/connection-pooling.md`.
- Query performance and plan analysis: `.agents/skills/db/performance/`.
- Security and least privilege: `.agents/skills/db/security/` and `.agents/skills/db/agent/destructive-op-guards.md`.
- MCP/database tooling reference: `.agents/skills/db/sqlcl/sqlcl-mcp-server.md`; this does not authorize use of SQLcl against production.

## Required evidence and completion

Never claim a query, tool call, test, rebuild or deployment succeeded based only on agent prose. Verify structured tool events and actual output. Distinguish verified results from proposed SQL and reference-only schema. On timeout, schema errors, missing tool-call evidence or incomplete pagination, report `UNVERIFIED`/`GAP` and stop rather than using an alternate access path.


## Canonical MES/SAP production-level and routing model

For any SAP Work Center, production-level, SAP operation/routing, MES Routing or station execution question, read `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`. Do not follow older V_PRODUCTION_PLAN-first routing or V_PPRODUCTION_PLAN-first identity guidance in historical snapshots. Keep SAP Work Center classification, SAP operation context, MES station route and actual execution separate. Schema metadata does not authorize business-row access; obey the approved object allowlist and never use a fallback transport after a rejection.


## SAP business-object access policy

SAP business-row queries require explicit membership in the approved SAP_OBJECTS allowlist or the approved namespaced-object set. Syntactic validity and metadata visibility do not grant business-row access. Metadata-only candidates remain separate. Unknown objects are rejected; do not widen allowlists to complete a task. The automated Material Readiness discovery worker remains paused unless separately authorized. This worker boundary does not restrict coordinator-led live SAP S/4 read-only queries, which are mandatory for current SAP facts; use only authenticated Local Cline MCP -> unified MES MCP oracle_mes_read_only_query with verified metadata, approved allowlists, SELECT/WITH, binds, bounded pagination and timeouts. Keep live S/4 evidence distinct from indexed ES snapshots.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.
