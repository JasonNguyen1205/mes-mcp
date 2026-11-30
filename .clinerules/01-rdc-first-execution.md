# RDC-first execution policy

**Scope:** ChatGPT coordinator and all work performed against the MES Anything repositories on FVN-ML-001. This policy supplements, and does not weaken, the production safety and evidence rules in `.clinerules/00-core.md`.

## Default execution mode

1. **Direct RDC first.** When FVN-ML-001 is online and the authorized RDC tools support the operation, ChatGPT should inspect and execute repository work directly through RDC: read/search files, inspect git state, edit narrowly, run tests/linters/compilation, inspect logs and review diffs.
2. **Do not delegate by default.** Do not create or dispatch a Local Cline task merely to perform work that ChatGPT can safely and reliably perform through RDC.
3. **Cline is an optional execution resource.** Delegate only when there is a concrete reason: a long-running autonomous task, independent parallel work, a Cline-specific tool/skill/runtime requirement, or a task whose scope cannot be executed reliably through the available RDC actions. State the reason and bounded deliverables before dispatch.
4. **No duplicate workers.** Before dispatching, inspect current Cline processes, sessions, tasks and worktrees. Reuse an active task only if it is demonstrably the same approved scope; otherwise wait or coordinate. Never launch overlapping workers against the same files.
5. **Independent verification is mandatory.** Treat worker summaries as claims, not proof. Re-read changed files, inspect the exact diff, run focused tests and relevant checks through RDC, and report actual outputs. A worker's exit code alone is not sufficient.
6. **Recover by direct execution.** If Cline encounters an unavailable tool, runner error, or blocked operation, ChatGPT should use an equivalent authorized RDC capability when possible. Do not retry the same failed delegation indefinitely. If the device is offline, record the blocker and resume direct work after it reconnects.
7. **Preserve repository state.** Inspect `git status` before edits. Never reset, clean, stash, checkout, discard, or overwrite unrelated dirty/untracked/deleted work. Make minimal, targeted changes; do not commit or push unless separately authorized.
8. **Tool and data boundaries remain unchanged.** RDC is for authorized host/repository operations, not a bypass for production data access. MES/SAP production reads must use the approved unified MES MCP read-only path and applicable exact-query approval. No direct database clients, writes, DDL/DML, service restarts, configuration/secrets changes, deployment, or allowlist widening unless separately authorized.
9. **Respect active holds.** Do not resume or alter Material Readiness mining, operator holds, or other paused workflows without explicit authorization.
10. **Truthful status.** Distinguish VERIFIED-LIVE, VERIFIED-CODE/TEST, HISTORICAL-NOTE, INFERENCE, GAP, BLOCKED and NOT_ATTEMPTED. Do not claim a process, test, sync, deployment or file change without captured evidence.

## Relationship to Cline-only tool rules

The Cline-specific restrictions in `.clinerules/00-core.md` govern what a Cline agent may call from its own execution context. They do not prohibit the ChatGPT coordinator from using the separately authorized RDC tools directly. The existing explicit direct-work override and remote-work mode remain in force. Neither route may bypass production-data controls.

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
