# Material Readiness SAP Semantics and Cross-Agent Knowledge Rule

**Decision date:** 2026-11-13
**Owner / authority:** User-directed project rule
**Status:** Canonical shared learning policy; SAP semantics below are reference knowledge with evidence labels
**Applies to:** ChatGPT lead/reviewer, Local Cline and subagents, MES MCP agents/tools, SAP-domain agents/RAG, GitHub Copilot custom agents, Codex agents, AnythingLLM and any future MES Anything agent.

## 1. User decision

Do not make the S/4 DB-link connection/authentication a prerequisite for Material Readiness analysis or knowledge development. Continue with already-mined Elasticsearch data through the registered MES MCP sap_query_mined_data tool, MES MCP read-only evidence, supplied SAP metadata dictionaries, official/general SAP documentation, and verified project knowledge. A failed or unavailable S/4 connection is a source limitation to disclose only when relevant; it is not a reason to stop analysis that can be completed from these other sources.

This decision does not authorize bypassing access controls, direct database/Elasticsearch clients, production writes, service/configuration changes, or unsupported claims about live state.

### User update — live SAP S/4 read-only access re-enabled (2026-11-25)

The user explicitly re-enabled live SAP S/4HANA / `@S4` queries across MES Anything. When current SAP evidence is required, use only the unified MES MCP `oracle_mes_read_only_query` path through authenticated Local Cline MCP. Apply SELECT/WITH-only, verified active DDIC metadata, approved SAP object/schema allowlists, bind variables, narrow predicates, deterministic bounded pagination and explicit timeouts. Keep SAP live observations separate from indexed Elasticsearch snapshots; `sap_query_mined_data` remains the indexed-snapshot path. The INDEXED_SAP_ES specialist remains indexed-only, while the MES/MOM orchestrator may dispatch a separate live-S4 evidence step when required.

This re-enablement supersedes any interpretation of the 2026-11-13 decision that would make indexed ES the exclusive SAP source. It does not authorize direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, alternate transports, DML/DDL, production writes, MV refreshes, secret/config changes, service restarts or deployments. SAP object allowlist rejection and failed metadata verification remain hard blockers. The separate pause on starting/resuming Material Readiness worker-mining cycles remains in force unless explicitly changed. Canonical detailed rule: `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.

## 2. Immediate knowledge-capture rule for every agent

Whenever a finding becomes sufficiently confirmed, the discovering agent must record it in the same work cycle rather than leaving it only in chat, scratch notes, task logs, or private agent memory.

Required sequence:

1. Capture the claim in precise, reusable language.
2. Attach provenance: source/tool/document, snapshot or as-of timestamp, query/filter/scope, relevant keys and grain, and bounded evidence reference.
3. Classify it as one of:
   - SAP_STANDARD_REFERENCE — general SAP semantics, not proof of local configuration.
   - WORKBOOK_METADATA — declared by the supplied metadata workbook.
   - ES_EVIDENCE_VALIDATED — observed in a complete, bounded Elasticsearch mining scope.
   - MES_EVIDENCE_VALIDATED — observed through approved MES MCP read-only evidence.
   - CROSS_SOURCE_CONFIRMED — independently reconciled across appropriate sources.
   - CASE_SPECIFIC — true only for the named order/material/plant/snapshot.
   - HYPOTHESIS / UNVERIFIED — not yet eligible for trusted knowledge.
4. Check for conflicts with current Admin Rules and canonical RAG. Record superseded guidance instead of silently rewriting history.
5. Write confirmed reusable knowledge to the canonical domain document under rag/mes-anything/, rag/sap/, or rag/mes/; update the relevant RAG index and the Learning Cycle/checkpoint in the same change set.
6. Publish concise agent-consumption pointers to AGENTS.md, .clinerules/, .github/copilot-instructions.md, and relevant custom agent definitions when the rule changes cross-agent behavior.
7. Update .cline/memory/ only as an operational pointer/checkpoint; it is not a replacement for canonical RAG.
8. Automatically trigger downstream synchronization in the SAME work cycle after the finding is evidence-validated, approved for promotion, and written to canonical RAG. Do not wait for a separate user request to sync. The configured AnythingLLM ingestion workflow is the default publishing path to its configured Qdrant-backed collection; do not add a parallel direct Qdrant upsert unless a separately approved integration requires it.
9. Verify each configured target independently: source/version/hash accepted, ingestion manifest completed, embedding/index completed, and representative retrieval returns the exact updated source/version. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger. Automatic trigger is mandatory; successful retrieval is still required before claiming SYNC_VERIFIED.
10. Retries must be idempotent and must not create duplicate documents/vectors. If the workflow is unavailable, automatically retry only within its documented safe retry policy, then create a durable blocker/handoff and keep the task SYNC_PARTIAL or SYNC_BLOCKED. Never bypass authentication, inspect/reuse stored secrets, or claim success from upload/HTTP health/vector count alone.
11. Do not automatically publish raw drafts, hypotheses, unvalidated claims, volatile production snapshots, restricted data, or content that has not passed the existing validation/approval gate. Automatic synchronization distributes approved knowledge; it does not approve content.
12. Run focused tests, retrieval checks, and git diff --check; preserve all dirty/untracked work and do not commit/push unless requested.

No agent may independently promote an unverified hypothesis into canonical knowledge. The Learning Cycle remains draft → evidence_validated → approved → promoted, with rejected for disproven claims. A user-confirmed Admin Rule may be recorded as approved authority, but factual claims within it still retain their own evidence scope.

## 3. SAP table interpretation reference for Material Readiness

The following are general SAP business-object semantics. They guide discovery and interpretation; actual deployed fields, keys, local customizing, joins and business behavior must be validated against the supplied table-field dictionary, mined records and project evidence.

| Object/table family | Standard business role | Material Readiness use |
|---|---|---|
| AUFK, AFKO, AFPO | Order master, PP order header and order item | Resolve order type, plant, output material, planned quantity, production version and order context |
| RESB | Reservation/dependent requirements | Component demand, requirement date, required quantity, withdrawn quantity, deletion/final-issue indicators |
| MAST, STKO, STAS, STPO | Material-to-BOM assignment, BOM header, alternative/item selection and BOM item | Determine candidate component structure, alternative, base quantity, effectivity and component quantity |
| MARA, MAKT, MARC, MARM | Material master, language-dependent descriptions, plant data, UoM conversion | Material identity/name, plant planning/procurement controls, batch management and unit conversion |
| MARD | Storage-location stock | Stock quantities by material/plant/storage location and stock category |
| MCHB | Batch stock by material/plant/storage location/batch | Batch-level stock reconciliation; do not add to MARD as if an independent stock pool |
| EBAN, EBKN | Purchase requisition and account assignment | Requested procurement, PR processing state, quantity and account assignment |
| EKKO, EKPO, EKKN | PO header, PO item and account assignment | Supplier, ordered material/plant/quantity, item state and assignment evidence |
| EKET, EKES | PO schedule lines and supplier confirmations | Delivery schedule quantities/dates and supplier-confirmed delivery evidence |
| EKBE, MATDOC | PO history and material document items | GR, reversals, transfers, consumption and movement lifecycle; reconcile by verified document/item/batch keys |
| QALS, QAVE, QAMB | Inspection lots, usage decisions and inspection/material-document links | Receipt-specific inspection, decision and posting chain; a decision code alone does not prove all stock is released |
| JEST, JCDS, AFRU | Object status history and order confirmations | Order status and production confirmation context; interpret status/profile and confirmation semantics carefully |

### Required interpretation rules

- Keep metadata, business relationships and business conclusions as separate evidence layers.
- RESB is demand evidence, not proof of line-side staging or consumption. Reconcile required, withdrawn and open quantities at each material/UoM/order grain.
- A BOM is not automatically the effective production-order BOM. Validate assignment, usage, alternative, production version, validity date, engineering change, item selection (STAS), deletion/status, phantom/subassembly behavior, scrap and UoM.
- A material-number match between a PO and a reservation is not order-specific allocation. Require verified account assignment, reservation reference, stock segment or another evidenced allocation mechanism.
- A PR is not a confirmed receipt. A PO schedule is not supplier confirmation. Supplier confirmation is not GR. GR history is not current eligible stock.
- Distinguish movement 107 (receipt into valuated GR-blocked stock) from 109 (release from valuated GR-blocked stock to the selected stock category). Reconcile reversals and subsequent movements; never infer unrestricted stock from 107 alone.
- MARD, MCHB, special stock, EWM quants and QM stock are different views/grains. Do not sum overlapping representations or treat a missing row in one view as global absence.
- QALS/QAVE/QAMB must be linked to the exact receipt/material/batch/document scope. No match in a bounded index is NOT_FOUND_IN_SCOPE, not proof QM was unnecessary or no inspection exists.
- Respect UoM dimensions and material-specific MARM conversion. Never aggregate unlike units or assume local ST/ST3 conventions are universal SAP definitions.
- Evaluate supply by need date, plant, storage location/warehouse, batch, stock category, quality status, quantity, and allocation.
- Keep SAP pre-release readiness separate from MES preparation, Kanban, staging, line fulfillment, MI and consumption.
- A full page, truncated query, stale snapshot, timeout, failed join, or incomplete source scope cannot establish absence or completeness.

## 4. Material Readiness calculation and verdict

At a compatible material/plant/UoM/time-bucket grain:

Net Requirement = Gross Requirement - Eligible Available Stock - Eligible Confirmed Receipts

Only count supply that is evidenced as eligible for the relevant date, plant/location, stock category, quality state, UoM and allocation. Report PR, unconfirmed PO, future schedule, GR-blocked stock, QM stock and unallocated stock separately rather than counting them automatically as available.

Use:
- READY / READY_FOR_RELEASE only when every mandatory gate is supported.
- AT_RISK when a credible supply path exists but date, quality, allocation or quantity risk remains.
- SHORTAGE only after relevant supply paths and stock categories have been reconciled and a quantified deficit is established.
- UNVERIFIED when evidence is missing, incomplete, stale, contradictory or not joinable.

Every order report must identify materials by both material number and material description and provide component-level demand, withdrawn/open quantity, stock buckets, PR/PO/schedule/receipt/QM evidence, allocation, UoM, need date, evidence scope and verdict.

## 5. Current mining evidence boundary

For the 2026-11-13 ES/MES analysis, use snapshot 20261112T085920Z and the detailed report outputs/mes-learning/MATERIAL_READINESS_ES_MES_REPORT_2026-11-13.md as dated evidence, not as current live status. It covers ten selected ZP01 orders, 125 active RESB lines across nine orders, 103 material/plant pairs, zero queried MARD/MCHB buckets, 19 active XFEHL indicators, 87 date-scoped unconverted PR candidates, 57 open-flag PO candidates, 15 QALS lots, and MES execution evidence primarily for order 1031102. The detailed report preserves the individual scope and caveats.

Important case conclusions remain UNVERIFIED: BOM/RESB discrepancies, incomplete historical PR/PO coverage, unallocated PO supply, blocked-stock reconciliation, incomplete QM links, and partial MES execution evidence. These are not global shortage claims.

## 6. Agent responsibility and distribution

| Agent/runtime | Required behavior |
|---|---|
| ChatGPT lead/reviewer | Enforce evidence labels, update canonical knowledge and review conflicts; never claim downstream sync without verification |
| Local Cline and child agents | Read this policy and relevant domain skill before work; capture confirmed findings in canonical files during the same cycle; report exact files and evidence |
| MES MCP agents/tools | Preserve MES source provenance and live-evidence boundary; expose reusable semantic knowledge without treating RAG as live facts |
| SAP-domain agents/RAG | Apply table semantics, metadata governance, join/grain validation and ES snapshot scope |
| Copilot custom agents | Follow root AGENTS.md and .github/copilot-instructions.md; consume canonical domain docs |
| Codex agents | Follow root AGENTS.md; use the same evidence and promotion gates |
| AnythingLLM | Consume only reviewed canonical knowledge after approved ingestion; verify each new document by retrieval |
| Future agents | Must be added to this distribution table and onboarded to the same canonical source before handling production reasoning |

## 7. Source documents

- outputs/mes-learning/MATERIAL_READINESS_ES_MES_REPORT_2026-11-13.md — dated ES/MES evidence.
- inputs/SAP_METADATA_CATALOGUE_GOVERNANCE_2026-10-30.md — metadata layers, key/grain and relationship evidence contract.
- rag/sap/SAP_METADATA_CATALOGUE.md and rag/sap/SAP_METADATA_RELATIONSHIP_CATALOGUE.md — shared SAP metadata and relationship references.
- rag/sap/SAP_MATERIAL_READINESS.md and rag/sap/MATERIAL_READINESS_ANSWER_PLAYBOOK.md — readiness gates and report conventions.
- rag/mes-anything/ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md — authoritative production-order identity/date rule.
- docs/MES_ANYTHING_STORAGE_BOUNDARIES.md — authoritative separation of curated knowledge, agent memory, task state and live evidence.

## 8. Synchronization status and automatic trigger

Repository/canonical RAG capture is the source-of-truth update. Once a finding passes evidence validation and approval for promotion, the responsible workflow MUST automatically trigger the configured AnythingLLM ingestion in the same work cycle. The configured AnythingLLM workspace and its Qdrant-backed collection are treated as one publishing pipeline, but ingestion, embedding/index completion, and exact-source retrieval must each be recorded as separate evidence.

Do not wait for a second user instruction to initiate an already-approved sync. Do not sync unapproved drafts, hypotheses, restricted content, or volatile production facts as durable knowledge. A repository edit alone is not sync proof. If AnythingLLM/Qdrant is unavailable or authentication is not already available through an approved non-secret path, mark the target BLOCKED, record the exact dependency and handoff, and keep the overall status SYNC_PARTIAL/SYNC_BLOCKED. Never inspect or reuse database-stored API secrets, bypass authentication, or claim retrieval without an exact-source query.


## 9. Mandatory downstream synchronization gate — user-confirmed Admin Rule (2026-11-13)

This section upgrades downstream knowledge synchronization from a recommended/separate follow-up into a REQUIRED completion gate for every confirmed reusable finding and every agent type/runtime covered by this policy.

### 9.1 Required automatic same-cycle sequence

After a finding is confirmed, approved for promotion, and recorded in canonical domain RAG, the responsible agent MUST automatically trigger the approved downstream synchronization workflow in the same work cycle. A separate user request to sync is not required:

1. Update the relevant canonical RAG document, domain index, learning/checkpoint record and applicable agent-consumption instructions.
2. Enumerate every configured downstream knowledge consumer that is applicable to that finding and agent type. At minimum assess AnythingLLM workspace(s), Qdrant collection(s), Cline shared/project memory, Local Cline/subagent retrieval, MES MCP/SAP agent retrieval, Copilot custom-agent context, Codex/project instructions, and any additional registered agent runtime or vector store.
3. Automatically run each target's approved ingestion/synchronization workflow. For AnythingLLM/Qdrant, use the configured AnythingLLM publishing workflow and verify the configured Qdrant-backed collection; do not silently omit a target because another target succeeded.
4. Verify independently per target:
   - the intended document/version and content hash or equivalent manifest identity were accepted;
   - ingestion completed without partial/error status;
   - embedding/index state is complete where the target uses embeddings;
   - a targeted retrieval/search using representative concepts returns the new or updated knowledge with the expected provenance/version;
   - the retrieved content is not merely an older duplicate or unrelated semantically similar document.
5. Record a per-target ledger in the same learning checkpoint: target/runtime, workspace/collection/agent identity, source document/version, ingestion result/manifest, embedding/index result, retrieval query and returned source identity, timestamp, and PASS/FAILED/BLOCKED/NOT_APPLICABLE with reason.
6. If any applicable target fails or cannot be verified, keep that target PENDING_SYNC or SYNC_BLOCKED, retain the exact error and next recovery action, and continue safe diagnosis/retry through its approved workflow. The automatic trigger remains mandatory even when the target is blocked; do not report the overall knowledge-promotion/synchronization task as complete while an applicable target remains unresolved.
7. If no approved connector/workflow or already-authorized non-secret authentication path is available, do not invent a route, inspect/expose stored secrets, bypass access controls, or claim success. Mark the target BLOCKED, state the exact capability/access dependency, create a durable handoff, and keep the completion gate open.
8. Re-run retrieval after corrections. A successful upload, HTTP health check, vector count, file presence, or embedding job alone is not retrieval verification.
9. Never write the same source repeatedly without checking manifests/version/hash first; make retries idempotent and avoid duplicate vectors/documents.
10. Do not promote unverified hypotheses. Synchronization distributes approved knowledge; it does not convert a hypothesis into a fact or turn RAG into live production evidence.

### 9.2 Completion semantics

- KNOWLEDGE_CAPTURED: canonical repository knowledge and local indexes/checkpoints updated.
- SYNC_PARTIAL: at least one applicable target verified, but one or more targets remain pending/blocked/failed.
- SYNC_VERIFIED: every applicable configured target independently passed ingestion and retrieval verification.
- SYNC_BLOCKED: no compliant path exists for at least one required target; retain blocker and recovery action.
- The overall task may be called complete only when canonical capture is complete and every applicable target is SYNC_VERIFIED or explicitly NOT_APPLICABLE with a documented reason approved by the project owner. A blocked target is not silently waived.

This automatic gate applies to ChatGPT-led work, Local Cline and all child/subagents, MES MCP and SAP-domain agents, AnythingLLM agents, GitHub Copilot/custom agents, Codex agents, and future agent types. No separate sync prompt is required after approval for promotion. Each agent must either execute its approved sync responsibility or explicitly hand off the target with a durable owner/action/checkpoint; handoff does not count as verified completion.


## 10. Cross-domain production-level and routing source added — 2026-11-16

For SAP Work Center production-level classification and the separation of SAP operation context, MES Routing and actual execution, use `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`. This is a separate domain rule from Material Readiness arithmetic, but applies to every agent listed in this policy. The 2026-11-16 `TRACE.SAP_OPERATION_LIST` evidence is schema-only; do not claim row-level Work Center mappings or production-level codes are verified. The canonical document also records the general query allowlist boundary and the no-fallback rule after a source rejection.


## Cross-project English-only authoring standard — 2026-11-30

All project-authored files and generated content across `mes-mcp`, `mes-anything`, and `local-cline-mcp` MUST use English only. This applies to source code, identifiers, comments, docstrings, configuration, schemas, test names/messages, logs, prompts, agent instructions, skills, handoffs, reports, diagrams, commit messages, and generated knowledge. Follow each repository's `PROJECT_LANGUAGE_STANDARD.md`.

Preserve immutable non-English source evidence, customer-provided labels, third-party text, external payloads, and source-system values only when exact fidelity is required. Do not rewrite source evidence; add an English explanation. Product localization is allowed only as an explicit product requirement and must use maintained translation resources with English as the project default/reference language. Do not mass-translate raw captures, customer data, binary assets, or immutable audit records.

## Mandatory shared agent execution and learning workflow — 2026-11-30

All coordinators, agents, subagents, workers, skills, and project runtimes MUST follow `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md` in the relevant repository. The canonical MES MCP RAG copy is `rag/mes-anything/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`; the English-only standard is `rag/mes-anything/PROJECT_LANGUAGE_STANDARD.md`.

The shared workflow requires: (1) resolve intent, entity, report family and exact scope; (2) load current project authority and relevant domain skills; (3) build a claim-to-source evidence plan; (4) inspect registered tools, authorization and exact schemas; (5) query only through approved authenticated read-only MCP paths with bounded deterministic pagination; (6) validate grain, identifiers, completeness, cursor progression, freshness and contradictions; (7) separate facts, user-confirmed rules, schema facts, execution facts, candidates and unknowns; (8) deliver reproducible reports with provenance and limitations; (9) capture reusable learning in English with source/version, scope, grain, evidence state and counterexamples; (10) distribute approved canonical changes to every applicable consumer and verify exact-source retrieval independently; and (11) report `KNOWLEDGE_CAPTURED`, `SYNC_PARTIAL`, `SYNC_VERIFIED`, or `SYNC_BLOCKED` truthfully. File presence, upload success, HTTP health, and vector counts alone do not prove retrieval.

Coordinator owns canonical knowledge changes and promotion. Read-only workers return evidence and candidate hypotheses only. Human/business approval remains required for promotion. Production reads remain bounded and read-only; no DML/DDL, production writes, MV refresh, secret/config changes, deployment, service restart, or worker/miner activation without separate explicit authorization. Use authenticated Local Cline MCP to the unified MES MCP; never bypass allowlists or use direct database/search transports.

## PPDS cohort learning example — 2026-11-30

The bounded cohort selected 180 distinct production orders for SAP client `500`, using basic start date `AFKO.GSTRP` from `2026-12-07` through `2026-12-13` inclusive across all plants. The direct PPDS history source was `SAPSR3.ZTB_PPDS_HISTORY@S4`, queried only through authenticated Local Cline MCP to unified MES MCP read-only query. Final capture completed 180/180 scopes, with 148,899 rows across 176 orders, 840 pages, zero failed orders, no missing/unexpected cohort orders, and no per-order count mismatches. Four scopes completed empty: `000001026708`, `000001031018`, `000006001223`, and `000006001309`.

All 148,899 captured rows reported plant `6730`; 1,909 distinct material numbers were present. Non-empty order scopes had a median of 472.5 history rows (minimum 14; maximum 9,362). Raw CATEGORY counts were `AU=115,972`, `AV=26,209`, `AC=5,695`, and `AD=1,023`. These codes are not semantically mapped by this capture. Quantity fields exhibit different sign/zero patterns, but their business semantics are not validated. Do not sum dated snapshots, interpret them as transaction deltas, or infer produced quantity, consumption, release, shortage, or material readiness. The captured history date range was `2026-09-25` through `2026-11-29`; it does not prove later state. See the exact-scope final report and manifest under `mes-mcp/outputs/mes-mom-reports/2026-11-30/ppds/next_week_gstrp_2026-12-07_to_2026-12-13/ppds_history_capture/`.
