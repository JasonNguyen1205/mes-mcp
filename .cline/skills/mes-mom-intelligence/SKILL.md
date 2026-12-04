---
name: mes-mom-intelligence
description: Shared MES/MOM manufacturing process, evidence, lifecycle, traceability and report semantics for all agents.
version: 1
---

## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.

This directive supersedes every older instruction that pauses live S/4, defaults SAP research to Elasticsearch mining, or treats the 2026-11-30 PPDS exception as the only permitted live scope.

- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.


# MES/MOM Intelligence — Mandatory Shared Skill

Before any MES/MOM process, order, routing, genealogy, quality, packaging, Material Readiness, Line Control or report task:

1. Read .cline/memory/mes-mom-unified-agent-brief-20261127.md.
2. Read rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md and the relevant canonical domain file.
3. Use .cline/skills/mes-reporting/SKILL.md for report orchestration and .cline/skills/material-readiness/SKILL.md for readiness.
4. Classify source, entity grain, lifecycle state, exact keys, observation time and report family before querying.
5. Use only approved authenticated Local Cline MCP → unified MES MCP read-only evidence paths. Never bypass allowlists or use direct production database clients.
6. For current SAP facts, mandatory live S/4 read-only queries through authenticated Local Cline MCP → unified MES MCP. Discover unclear schema/columns/keys/joins from live DDIC first. Never use ES mining as fallback; use only for explicitly requested snapshot/history analysis.
7. Reconcile independent sources, preserve full identifiers/raw evidence, paginate to proven scope completion, and label uncertainty.
8. COMPLETE means evidence completeness, not operational health or readiness.
9. Material Readiness is a pre-production gate during order preparation. If reliable MES evidence says the order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor staging, fulfillment, consumption and exceptions. Released-but-not-running is not Running.
10. Do not promote candidate learning or claim AnythingLLM/Qdrant/agent retrieval sync without human approval and per-target retrieval verification.

Required evidence states: USER_CONFIRMED_RULE, SCHEMA_VERIFIED, LIVE_ROWS_VERIFIED_FOR_SCOPE, EXECUTION_VERIFIED_FOR_SCOPE, MAPPING_VERIFIED, MES_ROUTE_VERIFIED, CANDIDATE, UNVERIFIED, NOT_FOUND_IN_THIS_SCOPE, TIMEOUT, BLOCKED.

Never convert empty, partial, denied, failed, stale or timed-out evidence into a global absence/zero/completion claim.

Report families: Traceability; Production Order; Production Health; Efficiency/OEE; Technical/Process; Continuous Improvement. Every report preserves exact filters, source tool/object, timestamp, row count/grain, pagination, evidence matrix, confidence, contradictions and gaps.

See the unified brief for detailed identity, route layers, ICT interpretation, packaging, Material Readiness gates, Learning Cycle and source map.


## Project language standard

All project-authored content, task instructions, reports, comments and reusable knowledge MUST be written in English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required, with an English explanation.
