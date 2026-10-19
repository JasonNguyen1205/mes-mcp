---
name: oracle
description: Oracle Database skill router for MES MCP engineering, Oracle SQL design, SAP S/4 data model research, and safe database troubleshooting. Always obey MES MCP Admin Rules for live production data.
version: 1
---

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
