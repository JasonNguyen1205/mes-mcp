# RDC-first execution policy

**Scope:** ChatGPT coordinator and all work performed against MES Anything repositories. Primary RDC control target: FVN-NB-151 (device ID 4195078a-b9ca-4e15-a84c-0596d16928b0). Canonical workspaces/runtime currently remain on FVN-ML-001 and are accessed through SSH workspace aliases from NB-151. This policy supplements, and does not weaken, the production safety and evidence rules in .clinerules/00-core.md.

## Default execution mode

1. **Primary RDC identity and default execution.** Resolve the RDC computer by exact device ID 4195078a-b9ca-4e15-a84c-0596d16928b0, then read its dynamic OS hostname. The current RDC device is FVN-NB-151; do not target historical ML-001 RDC registrations. Canonical repositories and runtime remain on FVN-ML-001 and are accessed from NB-151 through the SSH aliases. Local Cline MCP remains the default engineering agent for ordinary delegated work; MES MCP handles governed domain tools through authenticated Local Cline. **Explicit direct-RDC override:** when the user requests direct RDC execution, use RDC on NB-151 and SSH only to access the remote repository; verify the remote hostname, exact repository root, branch and worktree before editing. Preserve all existing changes and independently verify the diff/tests. Do not dispatch a Cline task for an explicit direct-RDC request. Direct file editing does not authorize direct database access or bypass LiteLLM for MCP calls.
3. **Cline is an optional execution resource.** Delegate only when there is a concrete reason: a long-running autonomous task, independent parallel work, a Cline-specific tool/skill/runtime requirement, or a task whose scope cannot be executed reliably through the available RDC actions. State the reason and bounded deliverables before dispatch.
4. **No duplicate workers.** Before dispatching, inspect current Cline processes, sessions, tasks and worktrees. Reuse an active task only if it is demonstrably the same approved scope; otherwise wait or coordinate. Never launch overlapping workers against the same files.
5. **Independent verification is mandatory.** Treat worker summaries as claims, not proof. Re-read changed files, inspect the exact diff, run focused tests and relevant checks through RDC, and report actual outputs. A worker's exit code alone is not sufficient.
6. **Recover by direct execution.** If Cline encounters an unavailable tool, runner error, or blocked operation, ChatGPT should use an equivalent authorized RDC capability when possible. Do not retry the same failed delegation indefinitely. If the device is offline, record the blocker and resume direct work after it reconnects.
7. **Preserve repository state.** Inspect `git status` before edits. Never reset, clean, stash, checkout, discard, or overwrite unrelated dirty/untracked/deleted work. Make minimal, targeted changes; do not commit or push unless separately authorized.
8. **Tool and data boundaries remain unchanged.** RDC is for authorized host/repository operations, not a bypass for production data access. MES/SAP production reads must use the approved unified MES MCP read-only path and applicable exact-query approval. No direct database clients, writes, DDL/DML, service restarts, configuration/secrets changes, deployment, or allowlist widening unless separately authorized.
9. **Respect active holds.** Do not resume or alter Material Readiness mining, operator holds, or other paused workflows without explicit authorization.
10. **Truthful status.** Distinguish VERIFIED-LIVE, VERIFIED-CODE/TEST, HISTORICAL-NOTE, INFERENCE, GAP, BLOCKED and NOT_ATTEMPTED. Do not claim a process, test, sync, deployment or file change without captured evidence.

## Relationship to Cline-only tool rules

The Cline-specific restrictions in .clinerules/00-core.md govern what a Cline agent may call from its own execution context. They do not prohibit the ChatGPT coordinator from using the separately authorized RDC tools directly. The explicit direct-work override means RDC on NB-151 is the control surface and SSH aliases provide access to the ML-001 remote workspaces. Local Cline MCP remains the default for delegated repository operations; direct-RDC requests are executed directly and must not be delegated. MES MCP handles governed domain tools via authenticated Local Cline. Neither route may bypass production-data controls.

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
