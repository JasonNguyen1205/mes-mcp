# RDC-first execution policy

**Scope:** ChatGPT coordinator and all work performed against MES Anything repositories. Project identity is OS hostname only: `FVN-NB-151` is the primary RDC control host and `FVN-ML-001` hosts the canonical workspaces/runtime. Access ML-001 repositories from NB-151 through `mes-rdc` (`mes-workspace-exec`) for non-interactive commands or the configured TTY SSH aliases for interactive shells; verify the live hostname, user and repository root. If the hosted RDC schema requires a routing key, resolve it by exact hostname and use it only ephemerally; do not persist it. The hosted schema is external and cannot be changed from this repository. This policy supplements, and does not weaken, the production safety and evidence rules in .clinerules/00-core.md.

## Default execution mode

1. **RDC identity and default execution.** Resolve the primary control host by live OS hostname `FVN-NB-151`. Canonical repositories/runtime remain on `FVN-ML-001`; from NB-151, use `mes-rdc` for non-interactive commands or the configured TTY aliases for interactive shells, then verify hostname/user/repository root. Do not select or record hosts by device ID. When the hosted RDC tool requires an internal routing key, resolve it from the live device list by exact hostname and pass it only ephemerally. The hosted tool schema is external to this repository and cannot be changed here. Local Cline MCP remains available for explicitly delegated work; when the user requests direct RDC, execute directly through RDC/SSH and do not dispatch a Cline task. Preserve all existing changes and independently verify the diff/tests. Direct file editing does not authorize direct database access or bypass LiteLLM for MCP calls.
2. **Workspace identity verification.** After connecting through an SSH alias, confirm `hostname`, `id -un`, repository root, branch and Git status before reading or editing. Never assume the alias target or identify the project host by an internal routing key.
3. **Cline is an optional execution resource.** Delegate only when there is a concrete reason: a long-running autonomous task, independent parallel work, a Cline-specific tool/skill/runtime requirement, or a task whose scope cannot be executed reliably through the available RDC actions. State the reason and bounded deliverables before dispatch.
4. **No duplicate workers.** Before dispatching, inspect current Cline processes, sessions, tasks and worktrees. Reuse an active task only if it is demonstrably the same approved scope; otherwise wait or coordinate. Never launch overlapping workers against the same files.
5. **Independent verification is mandatory.** Treat worker summaries as claims, not proof. Re-read changed files, inspect the exact diff, run focused tests and relevant checks through RDC, and report actual outputs. A worker's exit code alone is not sufficient.
6. **Recover by direct execution.** If Cline encounters an unavailable tool, runner error, or blocked operation, ChatGPT should use an equivalent authorized RDC capability when possible. Do not retry the same failed delegation indefinitely. If the device is offline, record the blocker and resume direct work after it reconnects.
7. **Preserve repository state.** Inspect `git status` before edits. Never reset, clean, stash, checkout, discard, or overwrite unrelated dirty/untracked/deleted work. Make minimal, targeted changes; do not commit or push unless separately authorized.
8. **Tool and data boundaries remain unchanged.** RDC is for authorized host/repository operations, not a bypass for production data access. MES/SAP production reads must use the approved unified MES MCP read-only path and applicable exact-query approval. No direct database clients, writes, DDL/DML, service restarts, configuration/secrets changes, deployment, or allowlist widening unless separately authorized.
9. **Respect active holds.** Do not resume or alter Material Readiness mining, operator holds, or other paused workflows without explicit authorization.
10. **Truthful status.** Distinguish VERIFIED-LIVE, VERIFIED-CODE/TEST, HISTORICAL-NOTE, INFERENCE, GAP, BLOCKED and NOT_ATTEMPTED. Do not claim a process, test, sync, deployment or file change without captured evidence.

## Relationship to Cline-only tool rules

The Cline-specific restrictions in .clinerules/00-core.md govern what a Cline agent may call from its own execution context. They do not prohibit the ChatGPT coordinator from using authorized RDC tools directly. The primary control surface is RDC on NB-151; ML-001-local workspaces are reached through the configured SSH aliases and verified by live hostname. Local Cline MCP remains the default for delegated repository operations; direct-RDC requests are executed directly and must not be delegated. MES MCP handles governed domain tools via authenticated Local Cline. Neither route may bypass production-data controls.

## Required work ledger

For each non-trivial task, record:
- chosen mode: DIRECT_RDC or DELEGATED_CLINE;
- why delegation was necessary, if applicable;
- device connectivity and worker/session identity when relevant;
- files changed and pre-existing dirty state preserved;
- exact test/check commands and captured results;
- remaining blockers and unverified claims.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.
