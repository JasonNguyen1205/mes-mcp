# 99-ifs-exclusion.md — IFS-Named Object Exclusion Admin Rule

**Version:** 1.0  
**Installed:** `.clinerules/99-ifs-exclusion.md`  
**Effective Date:** 2026-10-15  
**Status:** Active Admin Rule (Highest Priority among repository-level admin rules; subject to newer explicit user directives and platform/developer safety constraints). Supersedes any prior instruction that allowed `IFS_*` table/view access.

## The Rule

> **IGNORE ALL TABLES WHOSE TABLE/VIEW IDENTIFIER CONTAINS THE SUBSTRING `IFS` (case-insensitive).** Do not discover, query, join, sample, use as evidence, or base a business mapping on any such table/view. Exclude them from future MES/SAP/Material Readiness live research, SQL Builder allowlists, query plans, examples of approved live sources, and semantic relationship inference. This is an object-name rule: apply to the full table/view identifier and any schema-qualified identifier; if the identifier contains `IFS` anywhere, reject it. Do not confuse this with columns or arbitrary text.

If a requested workflow previously depended on an IFS-named table, mark that path **UNVERIFIED/BLOCKED** and find a compliant alternative from non-IFS-named sources. Never infer absence or fabricate a replacement mapping.

## Scope

This Admin Rule applies to:
- All AI agents (Cline, Codex, any future agent runtime) operating on this repository.
- All Material Readiness knowledge mining operations.
- All MES/SAP investigation workflows within the mes-mcp project.
- SQL Builder allowlists, query-construction guidance, and RAG evidence policies.
- Semantic relationship inference, column overlap analysis, and object-discovery queries.

## Matching Criteria (Object-Name Only)

| Match | Action |
|-------|--------|
| Table/view name contains `ifs` (case-insensitive), e.g., `IFS_SHOP_MATERIAL_ALLOC`, `IFS_ORDER_RELEASE`, `IFS_MES_PARTY` | **REJECT** — exclude from all evidence, query plans, and allowlists |
| Schema-qualified name contains `IFS`, e.g., `TRACE.IFS_SOMETHING` | **REJECT** |
| Column name contains `ifs` but is not a table/view identifier | **NOT MATCHED** — evaluate on business meaning |
| Text/content inside a JSON blob or description column that happens to contain "ifs" | **NOT MATCHED** — evaluated on the object identifier itself |

## Where This Rule Is Recorded (Canonical Locations)

| Location | Purpose | Last Sync Date |
|----------|---------|----------------|
| `.clinerules/99-ifs-exclusion.md` | Canonical Admin Rule source | 2026-10-15 |
| `AGENTS.md` | Repository-level agent instructions | Pending sync (this task) |
| `.clinerules/99-builder-sql-admin-rule.md` | Cross-reference from SQL Builder guidance | Pending sync (this task) |
| `rag/mes/` and `rag/sap/` RAG documents | MES/SAP knowledge exclusion notice | Pending sync (this task) |
| `.cline/memory/material-readiness.md` | Workspace memory — mark IFS sources as excluded | Pending sync (this task) |
| MES Anything knowledge store | Cross-project canonical reference | Pending check |

## Blocking Conditions

No agent may proceed with a live query or analysis that references an IFS-named table/view when:
- The workflow under investigation requires evidence from that object.
- The SQL Builder allowlist or query plan includes it.
- RAG/knowledge documents still promote it as an approved source without the exclusion notice.

Remedy: Mark the path UNVERIFIED/BLOCKED, document the blocker explicitly, and find an alternative non-IFS source for the same evidence need.

## Enforcement

- **This rule is mandatory and non-negotiable.**
- **Violations MUST be reported** as they indicate business-source boundaries were breached.
- If MCP execution tools are unavailable, document the failure in blockers and stop — do not fall through to alternative database clients.
- No task completion claim may proceed without verifying this rule was followed.

## Interaction with Other Admin Rules

This rule supersedes any earlier user instruction or task prompt that explicitly allowed `IFS_*` tables, including:
- The SQL Builder on Local Cline MCP investigation scope that referenced IFS_SHOP_MATERIAL_ALLOC as a source lead.
- Any Material Readiness knowledge discovery that relied on IFS-named tables for BOM/procurement/evidence gates.

It does NOT supersede:
- `99-builder-sql-admin-rule.md` generally (only the IFS-specific allowances are overridden).
- The material-issue source mandate in `99-builder-sql-admin-rule.md`: use `TRACE.MV_MATERIAL_ISSUE` generally and `TRACE.MV_MATERIAL_ISSUE_SMT` for SMT scope only.
- The TRACE.COMPONENT_USED exclusion from Material Readiness (unchanged).
- Production read-only, secrets protection, or any other safety boundary.

## Knowledge Sync Requirements (Admin Rule)

When verified knowledge changes that affect IFS-named objects:
1. Update this canonical rule file (`.clinerules/99-ifs-exclusion.md`).
2. Update cross-references in `.clinerules/99-builder-sql-admin-rule.md` and `AGENTS.md`.
3. Update RAG source files (`rag/mes/`, `rag/sap/`) to mark IFS sources as excluded.
4. Update `.cline/memory/material-readiness.md` (or equivalent workspace memory) to mark IFS sources as blocked/unverified.
5. Verify retrieval from each knowledge store returns the exclusion notice where applicable.
6. If sync fails, record pending state and continue monitoring — do not claim synced.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.
