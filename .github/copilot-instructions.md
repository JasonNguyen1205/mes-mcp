## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.

This directive supersedes every older instruction that pauses live S/4, defaults SAP research to Elasticsearch mining, or treats the 2026-11-30 PPDS exception as the only permitted live scope.

- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.

# GitHub Copilot instructions for MES MCP and Material Readiness

## Current SAP/S4 access rule — live read-only access re-enabled (2026-11-25)

- User instruction re-enables live SAP S/4HANA and `@S4` queries across MES Anything. Use only unified MES MCP `oracle_mes_read_only_query` via authenticated Local Cline MCP; SELECT/WITH only, verified DDIC metadata, approved object allowlists, binds, narrow filters, deterministic bounded pagination and explicit timeouts.
- Keep production read-only. No direct Oracle/SQL*Plus/SAP/HANA clients, tnsping, DB shells, direct Elasticsearch or alternate transports. No DML/DDL, writes, MV refreshes, service/configuration/secret changes, restart or deployment without separate authorization.
- `sap_query_mined_data` remains for indexed snapshots; distinguish indexed evidence from live observations. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.



## Source-of-truth and execution boundaries
- Treat unified MES MCP as the approved read-only route for live MES and SAP evidence. Live S/4 / `@S4` is re-enabled project-wide; use `oracle_mes_read_only_query` with verified metadata, allowlists, SELECT/WITH-only, binds, narrow scope, bounded pagination and timeouts. Use `sap_query_mined_data` for indexed SAP snapshots.
- Never use direct Oracle clients, SQL*Plus, SAP GUI/client, DB shells, or alternate SAP query wrappers. Do not write production data, refresh materialized views, change credentials/configuration, deploy, or restart services unless separately authorized.
- Preserve all existing dirty/untracked work. Never reset, clean, stash-overwrite, or discard changes as a shortcut. Review git status before edits; use surgical changes and inspect the final diff.
- Keep live evidence, historical knowledge, hypotheses, query failures, scoped no-match results, and business verdicts distinct. TIMEOUT or NOT_FOUND_IN_SCOPE does not prove global absence.
- RAG and AnythingLLM are knowledge sources, not live production truth. Do not claim live verification unless the authorized tool actually returned usable evidence.

## MES/MOM process learning and report contracts
- Before MES/MOM process, genealogy, routing, packaging or reporting work, read `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`, `docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md` and `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md`. Treat report contracts as DRAFT/CODE-MAPPED until scoped live evidence is independently verified.
- Use registered MCP tool descriptors as the authority for available tools; the legacy `preview_traceability` is a stub, and station throughput currently returns UNVERIFIED pending its approved source/bridge. Do not calculate OEE without verified availability, performance and quality denominators.
- For ChatGPT-coordinated repository work on FVN-ML-001, use direct authorized RDC by default; Local Cline delegation requires a concrete reason. See `.clinerules/01-rdc-first-execution.md`.

- Overall readiness must remain UNVERIFIED whenever any mandatory demand, effective BOM, UOM, eligible stock, GR/reversal, receipt-specific QM/usage decision, allocation, or need-date gate is unresolved. Do not issue READY_FOR_RELEASE or formal SHORTAGE from partial evidence.
- Normalize leading zeroes when comparing MES SO/ORDER_NO with SAP AUFNR, while preserving original keys. TRACE.MV_PP_ORDER is the confirmed source for GSTRP/GLTRP/GSTRS/GLTRS date milestones.
- Never infer procurement source from a material description alone. Verify plant MARC BESKZ and SOBSL plus production-order evidence. A phantom assembly is not a normal standalone output order and should not be sent to PR/PO checks merely because AFPO has no output row.
- For plant 6730, client 500, material 20002517 has SOBSL=50 / DUMPS=X / text “Phantom assembly”. BOM 00007195 is only a single-level candidate until STAS selection, change/effectivity, validity and parent-order BOM versus RESB are reconciled. Avoid double-counting because RESB may contain both the phantom and its child material.
- Material 20002518 is MARC BESKZ=E at plant 6730. Its batch 0000132074 has an EWM quant of 121 ST that reconciles to MATDOC +243 (101) -122 (261); paired 411 -122/+122 rows are quantity-neutral. This does not prove QM release, unrestricted stock, freshness, ownership or allocation.
- EWM identity: use MARA.SCM_MATID_GUID16 RAW16 directly against /SCWM/AQUA.MATID RAW16 and resolve client T000.LOGSYS before TMAPSTLOC. AQUA has warehouse-level grain and no LGORT column; a storage-location argument selects a warehouse mapping, not an exact quant-level LGORT filter.
- Verify every child material independently. Recurse into in-house production orders and their RESB components; route only confirmed externally procured branches to PR/PO evidence. Preserve UOM and never aggregate unlike units.
- Read rag/mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-28.md and rag/sap/SAP_MATERIAL_READINESS.md before continuing this case. Current verdict remains UNVERIFIED.

## Mining and knowledge promotion
- Mining service ingests bounded approved MES MCP source slices into Elasticsearch with source/scope, fingerprint, cursor, timestamps, counts and structured failures.
- Discovery tasks read ES-indexed data; they must not silently bypass ES with live SAP queries when the index is missing or stale. Report ES_UNAVAILABLE, NOT_FOUND_IN_INDEX_SCOPE, STALE, INCOMPLETE, QUERY_ERROR or TIMEOUT as pipeline states, not business verdicts.
- A successful HTTP health check does not prove ingestion. The latest recorded checkpoint showed ES HTTP 200 but no mining* indices and no separate SAP-to-ES miner process; continuous mining is NOT VERIFIED active. Do not claim otherwise or start/restart the service as part of knowledge work.
- Workers propose candidate rules; independently validate with multiple live cases, disconfirming examples and coverage before canonical RAG/AnythingLLM promotion. A single case remains case-specific.
- After evidence validation and approval for canonical RAG promotion, automatically trigger the approved AnythingLLM publishing workflow in the same work cycle; no separate sync request is required. Verify manifest/source version, embedding/index completion and exact-source retrieval from the configured Qdrant-backed collection. Do not publish unapproved drafts, hypotheses, restricted content or volatile production facts.


## Cross-agent confirmed-knowledge capture
- Before MES/SAP/Material Readiness work, read rag/mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md.
- Record confirmed reusable findings in canonical domain RAG during the same work cycle, with source, timestamp/snapshot, query scope, grain, keys, evidence class and limitations; update the relevant index and checkpoint.
- Distinguish SAP-standard reference semantics from local verified behavior and case-specific evidence.
- ES-mined data and MES evidence can support continued analysis without waiting for S/4 DB-link availability. Do not bypass approved tools or infer live facts from generic SAP knowledge.
- Do not claim AnythingLLM/Qdrant/other-agent synchronization until ingestion and retrieval are independently verified.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding that passes evidence validation and approval for promotion, canonical RAG capture is followed by AUTOMATIC downstream synchronization in the same work cycle. Every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), automatically trigger each approved ingestion workflow without waiting for a separate sync request, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.


## Canonical SAP Work Center / MES Routing policy (2026-11-16)

Read and follow `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for every task involving production-order level, SAP Work Centers, SAP operations/routing, MES Routing or station execution. The rule is: SAP Work Center classifies the MES production level; SAP operation/routing context is separate; MES Routing defines the MES station sequence; actual execution requires independent station/unit evidence. Do not infer mappings or collapse multiple Work Centers. `V_PRODUCTION_PLAN` is not the sole classification source, an empty result proves nothing beyond that query scope, and `PRODUCTION_PLAN_IFS` is not an approved fallback. Schema-only `SAP_OPERATION_LIST` verification does not prove business rows or a local Work Center-to-level mapping.


## SAP business-object access policy

SAP business-row queries require explicit membership in the approved SAP_OBJECTS allowlist or the approved namespaced-object set. Syntactic validity and metadata visibility do not grant business-row access. Metadata-only candidates remain separate. Unknown objects are rejected; do not widen allowlists to complete a task. The automated Material Readiness discovery worker remains paused unless separately authorized. This worker boundary does not restrict coordinator-led live SAP S/4 read-only queries, which are mandatory for current SAP facts; use only authenticated Local Cline MCP -> unified MES MCP oracle_mes_read_only_query with verified metadata, approved allowlists, SELECT/WITH, binds, bounded pagination and timeouts. Keep live S/4 evidence distinct from indexed ES snapshots.


## Current shared knowledge and code map

For cross-domain business context, read `rag/mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md`. For implementation ownership and tool boundaries, read `rag/mes-anything/MES_MCP_CODE_MAP_2026-11-16.md`. These summaries are subordinate to the detailed canonical domain rules linked from the RAG indexes; historical snapshots are not current authority where they conflict.


## Shared MES/MOM agent execution workflow
- Follow `.cline/skills/mes-reporting/SKILL.md` as the common workflow contract and `docs/MES_AGENT_MODULE_CATALOG.md` for logical role boundaries.
- Use `mes_intelligence_report` for the six governed report families; do not create parallel report logic in agent prompts.
- Use `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md` and `docs/learning/MES_MOM_PROCESS_MATRIX_2026-11-25.md` for process semantics. Preserve candidate vs verified status and all unresolved evidence gaps.
- Live SAP S/4 / @S4 read-only access is mandatory project-wide for current SAP facts under the top-level policy. The automated Material Readiness discovery worker remains paused; coordinator-led live-S4 evidence is required whenever current SAP facts are needed. Discover unclear schema from live DDIC first; do not use ES mining as fallback. Live MES reads remain approved read-only MCP only.

## PPDS history paging — accepted implementation (2026-11-30)

For an explicitly authorized `SAPSR3.ZTB_PPDS_HISTORY@S4` scope, follow `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md` and use `src/mes_mcp/ppds_pagination.py`. The 2026-12-02 project-wide live-query instruction supersedes the former one-off authorization boundary; the PPDS-specific cursor and projection constraints remain in force. Use current live-DDIC-verified projection, explicit `MANDT`/`ORDNO` binds, page size 25 and strict keyset `(CREATE_DATE, CREATE_TIME, ITEM)` through authenticated Local Cline MCP → unified MES MCP. No `SELECT *`, OFFSET, ROWNUM, direct DB clients or ES substitution. Persist with the existing durable worker/checkpoint path; failed/incomplete pages never advance.
