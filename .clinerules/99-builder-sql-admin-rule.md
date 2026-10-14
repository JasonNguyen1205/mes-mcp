# 99-builder-sql-admin-rule.md — Builder-SQL Admin Rule

**Version:** 1.0  
**Installed:** `.clinerules/99-builder-sql-admin-rule.md`  
**Status:** Highest-priority Admin Rule (within platform/system safety bounds).  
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
