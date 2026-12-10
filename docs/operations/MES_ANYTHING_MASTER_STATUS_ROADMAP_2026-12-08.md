# MES Anything — Master Status and Roadmap

**Snapshot date:** 2026-12-08
**Primary control host (2026-12-08 snapshot):** FVN-NB-151
**Workspace/runtime host (2026-12-08 snapshot):** FVN-ML-001; workspace access from NB-151 used SSH alias mes-workspace-exec. Current routing is defined by the hostname-only overlay below.
**Scope:** mes-mcp, local-cline-mcp, mes-anything
**Status:** Working roadmap; independent acceptance remains open.

## Current hostname-only identity overlay — verified 2026-12-10

- Primary control device: FVN-NB-151 (`FVN-NB-151`).
- Canonical workspace/runtime host: FVN-ML-001 (`FVN-ML-001`).
- This hostname-only overlay supersedes earlier routing-token references; all other snapshot branch/dirty-count data remains dated historical evidence.

## Latest execution overlay — 2026-12-10

- Direct SSH-backed `mes-rdc` CLI is installed and verified on `FVN-NB-151`; see `docs/operations/DIRECT_RDC_CLI_2026-12-10.md`.
- Kanban worker is now offline-only and publishes candidate cards from fresh, provenance-hashed evidence bundles. Its repository service template no longer calls MES MCP directly. The installed user service unit is still the old inactive template with a direct MCP environment entry and legacy arguments; its timer is disabled. Do not start it or reload/install a replacement without explicit config approval. See `docs/operations/KANBAN_OFFLINE_EVIDENCE_BUNDLE_WORKFLOW_2026-12-10.md`.
- MES MCP supports opt-in snapshot-history IDs through `MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY`; default is false and no live service setting was changed. Retention/backup/rollback design is required before activation. See `mes-mcp/docs/operations/ELASTICSEARCH_SNAPSHOT_HISTORY_DESIGN_2026-12-10.md`.
- LiteLLM liveness/readiness and pricing-source TLS probe pass. Environment credential login hardening and administrator account verification remain pending approval.
- Full latest regression: MES MCP 1,466 passed, 2 skipped; MES Anything 359 passed; Local Cline 721 passed with 6 subtests in the preceding verification. See `docs/operations/ROADMAP_EXECUTION_ADDENDUM_2026-12-10.md`.

## 1. Executive status

The three repositories form one MES/MOM intelligence and execution system. The implementation work is substantial, but implementation claims and independent acceptance must remain separate. This roadmap is the cross-repository coordination reference; it does not certify runtime readiness or production release.

| Repository | Snapshot branch / HEAD | Dirty entries | Responsibility |
|---|---|---:|---|
| mes-mcp | main / 24aa7212 | 46 | MES/SAP domain semantics, evidence, genealogy, routing, reports and read-only source tools |
| mes-anything | master / 7aeb7ca | about 1,445–1,446 | AnythingLLM/chatbot consumer, workspace/RAG, knowledge sync and worker integration; count includes Elasticsearch runtime files |
| local-cline-mcp | master / 4e5b47b | 8 | Engineering task orchestration, lifecycle, tool policy/profiles and learning workers |

These are the captured workspace values for this snapshot, not a claim that remote refs were freshly fetched. Preserve every existing dirty and untracked file. Do not clean, reset, stash, checkout, stage, commit or push as part of roadmap work.

### Status vocabulary

- VERIFIED — SNAPSHOT: directly checked during the stated snapshot, within the stated scope.
- HISTORICAL VERIFIED: supported by an earlier dated check; not rechecked in this run.
- IMPLEMENTED REPORTED: task or implementation reports completion, but acceptance evidence is incomplete.
- UNVERIFIED: no current independent evidence establishes the behavior.
- PARTIAL: some components are present while one or more required behaviors or evidence paths remain open.
- BLOCKED: a prerequisite or safety gate prevents the next action.
- NO-GO: release or activation is not acceptable while critical gates remain open.

## 2. System architecture and boundaries

### Source-tool routing

All production-source reads must use the approved authenticated tool path:

runner → LiteLLM authenticated MCP gateway → Local Cline bridge tool local_cline-mes_read_only_query → Unified MES MCP oracle_mes_read_only_query

The MES source query remains read-only and must use verified columns, bounded predicates and deterministic pagination. Do not bypass this path with direct Oracle clients, SQL*Plus, SAP clients, direct Elasticsearch queries, raw MCP endpoints or unapproved AnythingLLM plugin URLs.

### Model-inference routing

Model inference is a separate path:

Local Cline MCP → LiteLLM → configured model provider

Do not conflate the model gateway with the source-tool gateway. A successful model request does not prove that an MES source tool was called, and a registered MCP tool does not prove that an agent workflow completed successfully.

### Repository ownership

| Component | Owns | Does not own |
|---|---|---|
| mes-mcp | MES/SAP semantics; source evidence; genealogy and routing; report contracts; evidence validation; domain knowledge | Chat UI lifecycle or general engineering task orchestration |
| local-cline-mcp | Task creation and lifecycle; continuation/retry; scoped tool profiles; worker orchestration; progress and evidence capture | Authority to bypass MES source policies or directly mutate production data |
| mes-anything | AnythingLLM/chatbot UI; consumer workspace and RAG; knowledge publication/sync; worker-facing integration | Authoritative production truth or replacement for MES domain semantics |
| LiteLLM | Model-provider routing and authenticated MCP gateway | MES business semantics or proof of downstream task acceptance |
| RDC | Authorized remote control/execution path to the workspace host | Permission to bypass LiteLLM for MCP calls |

## 3. Current implementation and acceptance position

### Event-driven runner migration

Engineering plan plan-44c22adaf2634403 is recorded as completed with 5/5 steps. However, child-task verification_status and verification_exit_code values are null, and changed_evidence arrays are empty. Correct status:

**IMPLEMENTATION REPORTED COMPLETE — INDEPENDENT ACCEPTANCE UNVERIFIED.**

Do not promote this to accepted or production-ready until the implementation is independently inspected and the acceptance criteria in this roadmap are met.

### Other historical observations

The Local Cline tool inventory of 36 tools and runner readiness result of true were observed in an earlier check; they were not revalidated for this snapshot. Treat them as HISTORICAL VERIFIED, not current health evidence.

The AnythingLLM runtime policy records direct MCP endpoint URLs that would bypass LiteLLM. Whether those plugin connections are currently loaded or actively used is UNVERIFIED. Do not edit live plugin configuration without separate authorization.

The Material Readiness timer was disabled at the last recorded check. A dedicated scoped key, 11 pre-activation gates and storage maintenance were still unresolved. Keep activation BLOCKED until each gate is independently evidenced and a separate activation approval is obtained.

## 4. Risks requiring fresh verification

| Risk | Repository | Required verification | Impact if unresolved |
|---|---|---|---|
| Possible syntax defect in pagination helper | mes-mcp | Inspect current source, compile the module and run focused pagination tests | Import/runtime failure or incomplete page traversal |
| Kanban worker may call a direct MCP URL | mes-anything | Inspect current worker source and confirm all source-tool calls use the approved LiteLLM bridge | Gateway and policy bypass |
| Event insertion/idempotency semantics, including INSERT OR REPLACE | Event engine | Inspect conflict behavior and test duplicate delivery and restart replay | Overwritten state or duplicate/lost work |
| Durable leases and claims | Event engine | Verify atomic claim, lease expiry, renewal and competing-worker behavior | Concurrent execution or stuck work |
| Checkpoint durability | Mining runners | Crash/restart tests at page boundaries and during partial page processing | Lost or duplicated records |
| Cancellation and recovery | Local Cline / runners | Verify cancellation propagation, terminal state, restart resume and orphan recovery | Work continues after cancellation or cannot resume |
| AnythingLLM plugin routing | mes-anything | Inspect effective loaded plugin configuration through an approved read-only method | Direct endpoint bypass despite documented policy |
| Material Readiness pre-activation gates | mes-mcp / mes-anything | Evidence each of the 11 gates, scoped credential isolation and storage readiness | Unsafe or unreliable activation |

These are verification targets, not assertions that the defects are currently present.

## 5. Unified roadmap

| Phase | Scope and owner | Dependencies | Exit criteria |
|---|---|---|---|
| G0 — Preserve baseline | Coordinator across all repositories | Correct host identity and workspace access | Branch/HEAD/dirty inventory recorded; all dirty files preserved; no destructive Git operations |
| G1 — Task execution foundation | Local Cline MCP owner | LiteLLM authenticated dispatch and scoped profiles | Create → execute → progress → terminal result works through one approved workflow; cancellation, retry, lineage and evidence are independently tested |
| G2 — MES domain and evidence foundation | MES MCP owner | Verified source schemas and read-only query path | Domain contracts, provenance, genealogy, routing and pagination are tested; absence from one source is not misreported as proof that an event never occurred |
| G3 — Event-driven mining durability | Local Cline + MES MCP owners | G1 task lifecycle and G2 source contracts | Idempotent event handling, durable claim/lease/ack, checkpoints, bounded concurrency, retry/backoff, cancellation and crash recovery pass restart and duplicate-delivery tests |
| G4 — Knowledge lifecycle | MES MCP + MES Anything owners | Stable domain documents and publisher contracts | Source/version/hash provenance is retained; sync is idempotent; indexing and retrieval are verified per configured consumer |
| G5 — Chat and consumer integration | MES Anything owner | G2 semantic contracts, G4 knowledge and approved LiteLLM routing | Chatbot/AnythingLLM consumes MES semantics through the approved gateway; responses distinguish sourced evidence, derived conclusions and unknowns |
| G6 — Cross-repository acceptance | Independent reviewer with all owners | G1–G5 implementation evidence | Regression, security, routing, failure/recovery and consumer tests pass; all critical findings have explicit disposition; release review is recorded |
| G7 — Controlled Material Readiness activation | Material Readiness owner + coordinator | G1, G2, G3 and all 11 pre-activation gates | Every gate has independent evidence; scoped key and storage readiness are confirmed; separate explicit activation approval; monitored post-activation acceptance |

### Cross-phase release rule

Overall release remains NO-GO while a critical acceptance gate is open, a production-source path bypasses the approved gateway, or event-driven execution lacks durable recovery evidence. A completed engineering plan is not a release gate substitute.

## 6. Priority execution queue

1. Coordinator: preserve the three worktrees and refresh the read-only baseline before any implementation work; do not fetch or mutate Git unless separately authorized.
2. MES MCP owner: inspect the pagination helper and run focused compile/regression verification under an approved test task.
3. MES Anything owner: inspect the Kanban worker and effective plugin routing; document whether direct MCP endpoints are merely configured or actively loaded.
4. Local Cline owner: independently audit event idempotency, leases, checkpoints, cancellation and restart recovery; add bounded failure-injection tests only under an explicitly scoped development/test task.
5. MES MCP + Local Cline owners: execute a complete event-driven workflow through LiteLLM and record per-step evidence, including restart and duplicate-delivery cases.
6. Knowledge owner: verify each consumer's exact source retrieval and index identity; do not infer Qdrant or AnythingLLM readiness from publisher success alone.
7. Material Readiness owner: keep the timer disabled; close all 11 gates, scoped-key isolation and storage maintenance before requesting separate activation approval.
8. Independent reviewer: reconcile evidence against acceptance criteria and publish a release decision with open risks and residual limitations.

## 7. Ownership and evidence requirements

- Coordinator: host identity, workspace baseline, cross-repository sequencing and protection of dirty worktrees.
- MES MCP owner: source semantics, schema verification, evidence provenance, pagination and report acceptance.
- Local Cline owner: task lifecycle, profiles, authenticated dispatch, worker durability and recovery.
- MES Anything owner: consumer integration, plugin routing, knowledge sync and retrieval acceptance.
- Independent reviewer: verify claims from source and test evidence; do not rely solely on task status or summary text.
- Material Readiness owner: gate evidence, scoped credential ownership, storage readiness and monitored activation proposal.

Every acceptance record must identify the repository and revision, exact test or read-only evidence source, execution date, result, failure details and remaining work. Distinguish direct source evidence from derived/genealogy evidence and from historical snapshots. A zero-row result means only that the record was not found in that queried source and scope.

## 8. Operational constraints

- Preserve all existing modified and untracked files in all three workspaces.
- `FVN-NB-151` is the primary RDC control host. `FVN-ML-001` remains the canonical workspace/runtime host and is accessed from NB-151 through the configured SSH aliases. Do not use ML-001 as a direct RDC target under the hostname-only project policy.
- All MCP calls must pass through LiteLLM. The source-tool path and model-inference path remain distinct.
- Production data access is read-only. No direct database clients, raw MCP endpoints or direct Elasticsearch access.
- No service restart, runtime/plugin configuration change, credential change, deployment, timer activation or production write without separate explicit approval.
- Do not stage, commit, push, reset, clean, stash or checkout as part of this roadmap.

## 9. Reference documents

- docs/operations/PROJECT_POLICY_RUNTIME_SYNC_2026-12-08.md — current recorded runtime-policy and routing constraints; plugin load state still requires verification.
- docs/operations/RDC_HOST_IDENTITY_AND_REMOTE_WORKSPACE_2026-12-07.md — recorded RDC identity and remote workspace access arrangement.
- This document supersedes the incomplete draft generated earlier on 2026-12-08.

**Decision:** Continue controlled engineering and independent acceptance. Do not declare system-wide acceptance or enable Material Readiness until the corresponding exit criteria and separate approvals are satisfied.
