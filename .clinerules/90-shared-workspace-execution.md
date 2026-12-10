# 90 — Shared Workspace Execution Policy

**Status:** Active shared execution policy  
**Scope:** MES MCP repository agents and tasks.  
**Domain authority:** `00-core.md` remains the canonical MES/SAP/MOM Admin Rules. This file adds cross-workspace execution rules only.

## 1. Authority and task startup

Follow platform/developer requirements and current user direction first, then MES Anything canonical project policy, this repository's `AGENTS.md` and `.clinerules/00-core.md`, relevant topic policy, shared workflow, skills and task checkpoint.

Before non-trivial work:
- verify the primary RDC control host by live OS hostname `FVN-NB-151`; reach canonical ML-001 workspaces through the configured SSH aliases and verify `hostname`, user, repository root, branch and Git status. If the hosted RDC schema requires an internal routing key, resolve it by exact hostname and use it only ephemerally;
- read root `AGENTS.md`, `.clinerules/00-core.md`, `.cline/task/current.md`, active topic checkpoint, applicable roadmap/team charter and relevant domain policy;
- load `.cline/skills/mes-mcp/SKILL.md` and all task-relevant skills required by core Admin Rules;
- for MES/MOM processes load the unified agent brief, validated learning, admin-confirmed process rules and any report/route/traceability contract relevant to the requested scope;
- record exact policy and skill paths actually read before domain execution.

A missing mandatory skill is a `SKILL_LOAD_BLOCKED` condition when it could affect correctness or safety. Do not substitute a catalogue listing for reading the skill file.

## 2. Shared execution route

Keep the control/tool plane and model-inference plane distinct.

- **RDC control:** ChatGPT → RDC on the primary control host identified by OS hostname `FVN-NB-151` → SSH aliases to canonical workspaces on `FVN-ML-001`. The hosted RDC schema may require an ephemeral internal routing key; resolve it by exact hostname and never persist it.
- **MCP tool orchestration:** ChatGPT/RDC → approved LiteLLM MCP tool proxy → registered Local Cline MCP / Unified MES MCP tools. Never route MCP calls around LiteLLM.
- **Engineering execution:** Local Cline MCP owns task planning, role dispatch, repository operations and bounded tests.
- **Model inference:** Local Cline MCP → LiteLLM Proxy → configured model provider. The request arrow is Local Cline to LiteLLM.
- **MES domain tools:** Local Cline invokes registered Unified MES MCP fixed-purpose tools; live source reads remain bounded and read-only.
- Never bypass Local Cline authentication, LiteLLM model routing, tool allowlists or approved publisher workflows.
- Do not call direct MES MCP HTTP/JSON-RPC, Oracle/SAP clients, SQL*Plus, database shells, direct Elasticsearch or alternate production transports.
- Inspect task and plan inventory before creating new work; reconcile existing tasks, failures and drafts to avoid duplicates.

## 3. Tool profile and allowlist authority

The current profile inventory and role compatibility matrix are maintained in `../local-cline-mcp/docs/TASK_TOOL_PROFILES.md`. This repository's task-creation guidance is subordinate to that current contract.

- Every new task uses explicit named `profile:<name>` aliases; never unscoped `allowed_tools=None`.
- `profile:development_task` composes compatible code editing and bounded test/process tools. `profile:code_change` alone does not permit local process/test execution.
- Use the narrowest profile and matching role. Do not manually add tools already included by the profile or compose duplicate aliases.
- `profile:discovery` is zero-write and excludes workspace fingerprinting. The persisted workspace fingerprint requires `profile:workspace_fingerprint` and a compatible role.
- PreToolUse remains exact-match and fail-closed. No wildcards, hook disabling or permission broadening in response to a denial.
- A denied tool is a capability/policy blocker. Stop that action, record the exact denial and revise only through an approved task boundary.

## 4. SAP/MES authorization remains in core policy

The current SAP state is live S/4 read-only and DDIC/catalog access re-enabled 2026-12-05 for task-relevant current facts. This does not require SAP calls for unrelated tasks. Material Readiness worker activation is authorized on 2026-12-06 subject to the current worker policy's pre-activation gates; check the actual service/timer state before describing it as active.

All production operations remain read-only, bounded, allowlisted and authenticated through Local Cline → Unified MES MCP. No DML/DDL, production writes, MV refresh, config/secret/access-control changes, deployment, service restart, or worker/miner activation without separate authorization. Consult `00-core.md` for exact object/query and domain gates.

## 5. Evidence and pagination

- Keep current live SAP, live MES, indexed snapshots, curated RAG, project documentation, historical captures and inference distinct.
- Verify schema, keys, grain, joins and source semantics before business conclusions.
- Use stable keyset pagination with a verified unique cursor tuple, strict advancement, fixed scope/filter and terminal exhaustion evidence for large result sets.
- Record page size, returned row count, cursor, exhausted state, overall scope completeness, errors, timeouts, freshness and limitations separately.
- Empty, denied, partial, stale, truncated or timed-out evidence is not global absence or zero activity.
- Tests must not imply Oracle/SAP query correctness unless schema and query proof requirements in core policy have been met.

## 6. Worktree, runtime and data safety

- Inspect git status/diff and preserve dirty worktrees and user changes.
- No reset/clean/stash/checkout-overwrite, deletion, commit or push unless explicitly authorized.
- No service restart/reload, configuration or credential change, deploy, runtime activation, production write, or data mutation without separate authorization.
- Do not start background workers/miners as part of discovery or test verification.

## 7. Knowledge governance

Keep candidate, evidence-validated, approved and promoted knowledge separate. Canonical policy/RAG promotion requires human approval and the approved sync workflow. Verify exact-source retrieval independently for each applicable consumer; upload success, file existence, HTTP health and vector counts alone are insufficient.

## 8. Required closeout

Report exact files/policies/skills read, tools used, requested scope, files changed, tests and evidence, diff/worktree review, limitations and blockers. Distinguish queued/running/completed/failed, source verification, runtime activation, deployment and consumer sync states. Never infer completion from a successful process exit alone.


## Mandatory English-only project authoring

Follow `PROJECT_LANGUAGE_STANDARD.md`: English is the only authoring language for project instructions, prompts, comments, reports, logs, tests and reusable knowledge. Preserve non-English source evidence only when exact fidelity is required, with an English explanation.
