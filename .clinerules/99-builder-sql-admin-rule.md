# 99-builder-sql-admin-rule.md — Builder-SQL Admin Rule

**Version:** 1.0\
**Installed:** `.clinerules/99-builder-sql-admin-rule.md`\
**Status:** Highest-priority Admin Rule (within platform/system safety bounds).\
**Supersedes:** Any conflicting repository-level or task-level instructions regarding SQL access.

## The Rule

> **Builder-generated SQL is permitted through authenticated Local Cline MCP for investigation, but live execution is exclusively through unified MES MCP `oracle_mes_read_only_query` using verified read-only SELECT/WITH queries. No bypass of authorization or production read-only boundaries.**

## Scope

This Admin Rule applies to:
- All AI agents (Cline, Codex, any future agent runtime) operating on this repository.
- All Material Readiness knowledge mining operations.
- All MES/SAP investigation workflows within the mes-mcp project.
- Any instruction file that references "MES MCP", "SQL Builder", or "Material Readiness" mining.

## Where This Rule Is Recorded (Canonical Locations)

| Location | Purpose | Last Sync Date |
|----------|---------|----------------|
| `.clinerules/99-builder-sql-admin-rule.md` | Canonical Admin Rule source | 2026-10-15 |
| AGENTS.md | Repository-level agent instructions | 2026-10-15 |
| `rag/mes/ORACLE_LIVE_SOURCE_POLICY.md` | RAG knowledge for MES evidence policies | Pending sync |
| `.cline/memory/architecture.md` | Persistent workspace memory (if exists) | Pending check |
| MES Anything knowledge store | Cross-project canonical reference | Pending check |

## Implementation Requirements

### Agent Behavior
1. SQL Builder tools are authorized for syntax validation and query design only.
2. Constructed queries MUST be validated against schema via `oracle_mes_schema` or equivalent before live execution.
3. Live execution of ANY constructed query goes exclusively through `mes-mcp__oracle_mes_read_only_query`.
4. No agent may use direct database clients, Oracle SQL*Plus, SAP SE16/ADT, tnsping, or any non-MCP execution path for production data.

### Code Path Requirements
- All read-only Oracle MES queries route through: `src/mes_mcp/tools/oracle_mes.py::oracle_mes_read_only_query`
- All SAP evidence via DB link S4 routes through the same tool with verified object names in allowlisted set.
- The `sap_object_columns` and `sap_allowed_objects` tools define which SAP objects are accessible.

### Identifier Normalization for SO/AUFNR and HU (Admin Rule)

When correlating MES shop orders with SAP production orders, or comparing Handling Unit (HU) identifiers, normalize leading zeroes consistently before comparing identifiers. Oracle syntax is `LTRIM(identifier, '0')` (the second argument is a character set, not a count).

- **MES SO / `ORDER_NO` ↔ SAP `AUFNR`:** use `LTRIM(TO_CHAR(ORDER_NO), '0') = LTRIM(TO_CHAR(AUFNR), '0')` when the stored formats may differ. If the MES value is already verified to be unpadded, comparing it to `LTRIM(TO_CHAR(AUFNR), '0')` is equivalent.
- **HU ↔ HU:** apply the same normalization to both HU values, e.g. `LTRIM(TO_CHAR(HU_A), '0') = LTRIM(TO_CHAR(HU_B), '0')`, substituting the actual schema-verified column names.
- Verify the actual columns and data types through MES MCP schema tools before executing live SQL. Do not assume every field named `HU` or `ORDER_NO` has the same representation across sources.
- Preserve original identifiers in results and evidence; use normalized values for matching only. Do not rewrite stored production data.
- Oracle treats an empty string as `NULL`; an all-zero identifier such as `'0000'` therefore normalizes to `NULL`. Handle nulls explicitly where needed and do not let null/empty identifiers match accidentally.
- Avoid wrapping indexed columns in functions on large production tables when a verified, equivalent predicate on the input/bind value is sufficient. Confirm semantics first; never trade correctness for index usage.
- This normalization is only a formatting rule. It does not establish order genealogy, HU ownership, contract/release/sequence identity, or a relationship between orders by itself.

### Testing Requirements
- Tests in `tests/test_read_only_query.py` validate bounded SELECT/WITH, bind variables, timeout, pagination.
- New evidence paths or query scopes require new regression tests before knowledge promotion.

### Knowledge Sync Requirements (Admin Rule)
When verified material readiness knowledge changes:
1. Update canonical RAG source files (`rag/mes/`, `rag/sap/`).
2. Update `.cline/memory/*.md` if persistent workspace memory exists.
3. Verify retrieval from each knowledge store.
4. If sync fails, record pending state and continue monitoring — do not claim synced.

This rule documents the invariant; it does NOT claim that full synchronization is currently implemented.

### TRACE.COMPONENT_USED Exclusion from Material Readiness (Admin Rule)

**`TRACE.COMPONENT_USED` is excluded as a source, input, denominator, corroborating evidence, readiness signal, or basis for any Material Readiness calculation, status, inference, recommendation, or READY/SHORTAGE conclusion.**

- Do not use it to fill missing SAP BOM/component requirements, production-order requirements, procurement, stock/GR/IQC, MES staging, or material-issue evidence.
- Its existing traceability/post-production consumption role may remain documented for genealogy/traceability use outside Material Readiness; do not erase historical research. Mark any Material Readiness document passages that promote it as a readiness evidence link as explicitly excluded/deprecated for that purpose.
- The exclusion is an Admin Rule until the user changes it. No exception based on row count, JSON fields, or apparent completeness.
- Material Readiness must rely on the approved evidence chain and current evidence gates; missing evidence remains UNVERIFIED.

### MV_MATERIAL_ISSUED Sourcing Mandate (Admin Rule)

**All Material Readiness calculations that require actual-issue quantities MUST source those values from `TRACE.MV_MATERIAL_ISSUED` (and `TRACE.MV_MATERIAL_ISSUE_SMT` for SMT scope only).** This is mandatory and non-negotiable.

- **Scope:** Material-issued / actual-issue quantity per order + component.
- **Does NOT prove:** BOM requirements, production-order requirements, procurement allocation, plant stock/GR/IQC eligibility, staging completion, or readiness status. Missing independent gates remain UNVERIFIED.
- **Genealogy/traceability:** Uses of `TRACE.COMPONENT_USED` outside Material Readiness are unchanged; the sourcing mandate applies to Material Readiness only.

### IFS-Named Object Exclusion (Admin Rule — Supersedes Prior IFS Allowances)

**Referenced: `.clinerules/99-ifs-exclusion.md`. All tables/views whose identifier contains `IFS` (case-insensitive) are fully excluded from evidence, query plans, SQL Builder allowlists, RAG guidance, and Material Readiness calculation.** See that file for full matching criteria, blocking conditions, and enforcement.

No agent may discover, query, join, sample, use as evidence, or base a business mapping on any IFS-named table/view within this project's context.

---

### Blocking Conditions

No agent may proceed with live SQL execution against production when:
- The MCP connection is down or unverified.
- Schema lookup fails for target table/view.
- The allowlisted SAP object list is exhausted or unknown.
- Required evidence chain has critical gaps (cannot verify grain, keys, or UOM).

### Enforcement

- **This rule is mandatory and non-negotiable.**
- **Violations MUST be reported** as they indicate production access boundaries were breached.
- **If MCP execution tools are unavailable**, document the failure in blockers and stop — do not fall through to alternative database clients.
- **No task completion claim may proceed without verifying this rule was followed.**

---

## RAG ↔ Cline Embedded-Vector Synchronization Invariant (Admin Rule)

RAG must always be synchronized with embedded vector memory in Cline. See `00-core.md` core principles and the full invariant documented in AGENTS.md under "RAG ↔ Embedded Vector Memory Synchronization (Admin Rule)". This invariant remains binding; its current status is SYNC_MISSING per the implementation gate table.
