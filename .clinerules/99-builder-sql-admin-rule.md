# Legacy Builder-SQL Admin Rule — Retired

**Status:** RETIRED / compatibility pointer
**Retired:** 2026-10-27
**Reason:** User-directed removal of the Local Cline MCP SQL Builder module and consolidation of MES Anything project rules.

This file is retained because existing Cline policy loaders and documentation may still reference its path. It does not grant permission to use or recreate a SQL Builder and is no longer an independent source of truth.

## Canonical policy

- Project-wide policy: `mes-anything/AGENTS.md`
- Rule inventory and conflict tracking: `mes-anything/docs/PROJECT_RULE_INVENTORY.md`
- MES MCP repository safety layer: `.clinerules/00-core.md` and `.clinerules/50-security.md`
- IFS-specific exclusion: `.clinerules/99-ifs-exclusion.md`
- MR evidence gates and source boundaries: `.cline/skills/material-readiness/SKILL.md`
- Unified MES MCP query workflow: `.cline/skills/mes-mcp/SKILL.md`

## Enforced current rules

1. All live MES/SAP production reads must use the authenticated Unified MES MCP `oracle_mes_read_only_query` tool.
2. Use only bounded, schema-verified, read-only `SELECT`/`WITH` statements, verified keys, binds where supported, deterministic ordering, explicit timeouts and complete pagination.
3. No direct Oracle/SAP clients, SQL*Plus, DB shells, raw HTTP, `sap_query` wrappers, or alternate access path may bypass the Unified MES MCP boundary.
4. No DML/DDL, production writes, materialized-view refresh, secret/configuration changes, service restart or deployment during research without separate explicit authorization.
5. A metadata error, timeout, empty page, incomplete pagination or missing join is `UNVERIFIED/GAP`, not proof of object absence or zero activity.
6. Preserve the MR exclusions: IFS-named objects and `TRACE.COMPONENT_USED`; current pre-release MR also excludes material-issue projections, transfer/issue history, MES staging/fulfillment and MI sources as defined in the canonical project policy.
7. Preserve bounded read-only MR authorization and all production safeguards. The former worker-mining operator hold is superseded by the 2026-12-06 explicit activation authorization; follow .cline/topics/material-readiness-worker-policy-20261206/current.md for pre-activation gates. This does not authorize production writes, secrets/config changes, service changes, or deployment.
8. Keep global Cline/agent policies for general coding and development unchanged; project-specific MES/SAP/MR rules belong in the project policy and domain skills.

## Historical content

Earlier versions allowed SQL Builder drafting and described MES MCP as preferred rather than exclusive. Those statements are superseded and must not be followed. Historical source notes may remain in Git history but should not be copied into active instructions.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.
