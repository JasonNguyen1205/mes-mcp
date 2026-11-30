# MES Anything → MES MCP knowledge import

This directory holds curated, human-readable knowledge artifacts imported from `/home/jason_nguyen/mes-anything`. The source workspace is not a Git repository. Source files were copied without overwriting existing MES MCP files.

## Contents
- ../mes/MES_SAP_ORDER_IDENTITY_ROUTING_GENEALOGY_RULES_2026-10-19.md — user-confirmed order identity, routing separation, genealogy priority and material-transfer contracts; implementation and live-verification state are labeled explicitly.

- `ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md` — current user-confirmed Admin Rule; authoritative for order identity and production-order date milestones.
- `MES_INTELLIGENCE.md` — promoted MES consolidated knowledge generated 2026-10-15.
- `MES_SAP_INTEGRATION.md` — promoted MES/SAP integration knowledge generated 2026-10-15.
- `SAP_INTELLIGENCE.md` — promoted SAP consolidated knowledge generated 2026-10-15.
- `MATERIAL_READINESS_RULES.md` — Material Readiness learning rules from mes-anything.
- `MR_CROSS_TOOL_LEARNINGS_2026-10-29.md` — dated SO 1029568 mining, phantom-BOM/RESB discrepancy, bounded MATDOC evidence, and ES verification gap; operational verdict remains UNVERIFIED.
- `MES_RESULT_DATA_BLOB_LEARNING_20261009.md` — historical engineering sample of station `RESULT_DATA` payloads. Its sample frequencies are not site-wide defect rates or current production status.
- `SD_PP_MM_RAG_AGENTS_AND_TOOLS.md` — supplementary, source-labeled SAP SD–PP–MM RAG/agent/tool architecture extracted from the user-provided four-page PDF on 2026-10-18; proposed tools and example data are not claimed as live or deployed.

## Precedence and safe use

1. Current MES MCP Admin Rules and the Admin Rule above take precedence over older imported conclusions. In particular, older bridge-required SO/AUFNR guidance is superseded.
2. Imported consolidated documents are preserved as source knowledge with provenance; they are not proof of current live system state. Revalidate live claims through the approved authenticated unified MES MCP `oracle_mes_read_only_query` path.
3. Keep verified facts, hypotheses, historical samples, and unresolved questions distinct. Never promote a candidate mapping or a single learning sample into a canonical rule without validation.
4. Keep existing readiness exclusions and evidence gates in force. Identity does not establish component demand, plant/allocation, stock, GR/reversals, QM usage decision, UOM, or need-date coverage.
5. **AnythingLLM vector status (2026-10-18):** the current Admin Rule is attached to workspace `mes-anything` and indexed in Qdrant collection `mes-anything` as 3 points with 1024-dimensional vectors. Direct Ollama-embedding + Qdrant retrieval returned the Admin Rule for both identity/bridge and production-date queries. The Admin Rule was indexed in the verified run. The supplementary PDF-derived document and other consolidated/learning documents are being tracked as a separate ingestion scope and must not be considered indexed until individual workspace/vector verification succeeds.
6. The AnythingLLM workspace chat endpoint was not verified end-to-end: the workspace is configured with `chatProvider=litellm`, while the runtime environment selects `generic-openai` and has no `LITELLM_BASE_PATH`; API chat mode returned HTTP 500. This does not invalidate the independently verified Qdrant vector retrieval, but the LLM answer path remains unresolved.

- MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md — canonical cross-agent knowledge capture/promotion policy, SAP standard table semantics, ES/MES-based Material Readiness interpretation, evidence labels and agent distribution. Repository presence does not imply external RAG/vector synchronization.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding, canonical RAG capture is only the first step. In the same work cycle, every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), run each approved ingestion workflow, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.


## Canonical production-level and routing model

All agents must use `../mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` as the single policy for SAP Work Center production-level classification, SAP operation context, MES Routing and actual execution. The former `ORDER_LEVEL_ROUTING.md` interpretation is superseded.


## Current authoritative summaries — 2026-11-16
- [MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md](MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md) — consolidated current knowledge and correction ledger for all agents.
- [MES_MCP_CODE_MAP_2026-11-16.md](MES_MCP_CODE_MAP_2026-11-16.md) — code ownership, tool contracts and current implementation gaps.
- Detailed production-level/routing authority: [../mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md](../mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md).


## MES/MOM process catalogue and report contracts — 2026-11-16
- [../../docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md](../../docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md) — CANDIDATE process taxonomy and evidence flow; not promoted to canonical RAG.
- [../../docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md](../../docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md) — DRAFT/CODE-MAPPED report contracts; not live-verified.

## Canonical MES/MOM process rules — 2026-11-16
- [../mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md](../mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md) is mandatory for all agents and downstream reports. It consolidates administrator-confirmed panel/unit/customer/HU/rework semantics and the MES/MOM evidence framework. Agent working memory: [../../.cline/memory/mes-mom-admin-confirmed-rules-20261116.md](../../.cline/memory/mes-mom-admin-confirmed-rules-20261116.md).


## Cross-project language and agent workflow standard — 2026-11-30

- [PROJECT_LANGUAGE_STANDARD.md](PROJECT_LANGUAGE_STANDARD.md) — mandatory English-only authoring standard for all project-authored files and generated content across MES MCP, MES Anything, and Local Cline MCP. Immutable non-English source evidence remains unchanged and requires an English explanation.
- [SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md](SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md) — shared coordinator/worker roles, evidence planning, governed read-only execution, validation, learning states, report requirements, downstream sync verification, and the bounded PPDS cohort case study.
