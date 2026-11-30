# SAP S/4HANA Live Read-Only Access Re-Enabled

**Effective date:** 2026-11-25  
**Authority:** Explicit user instruction in the MES Anything project conversation  
**Status:** ACTIVE USER-CONFIRMED ADMIN RULE

## 1. Authorization

Live SAP S/4HANA evidence queries are re-enabled across the MES Anything project. This supersedes the 2026-11-25 user-directed no-live-SAP/S4 hold and any repository wording that says live S/4 is prohibited pending another user confirmation.

Agents may query live SAP/S4 when the task requires current SAP evidence. This authorization is not a requirement to query SAP for every task; select sources according to the question and evidence plan.

## 2. Mandatory execution boundary

- Use only the approved unified MES MCP read-only query path: `oracle_mes_read_only_query` (the Local Cline MCP-exposed MES MCP tool).
- SAP access must use the approved `@S4` DB-link route through that tool. Use `SELECT` or `WITH` only, one statement, verified identifiers, bind variables, narrow predicates, deterministic ordering, bounded rows/pages, explicit timeouts, and stable keyset pagination where available.
- Verify active SAP DDIC metadata, exact columns, keys, client scope, grain and join relationships before business-row joins. Metadata failures/timeouts leave the relevant fields/relationships UNVERIFIED.
- Enforce the existing SAP object/schema allowlists and namespaced-object policy. An allowlist rejection is a hard blocker; do not widen the allowlist or try alternate objects/transports merely to complete a task. Keep IFS-named objects excluded.
- Preserve original SAP identifiers (including AUFNR/material leading zeros) and provenance; normalize only as a separate comparison/display value under the applicable business rule.
- Record source/tool, object, exact predicates and binds (without secrets), client/plant/order scope, observation timestamp, row count, page/cursor, completeness, timeout and errors.
- A timeout, denied object, metadata failure, empty page or incomplete traversal is scoped uncertainty, never proof of global absence or zero.

## 3. Prohibited access paths and mutations

- Do not use direct Oracle clients, SQL*Plus, SAP GUI/clients, HANA CLI, tnsping, DB shells, direct Elasticsearch clients, arbitrary wrappers, shell DB tools or alternate transports to access production SAP/MES data.
- No DML/DDL, production writes, materialized-view refresh, SAP configuration changes, service/configuration changes, secret rotation, deployment or service restart under this query authorization. Those actions require separate explicit authorization.
- Never bypass a platform/host safety denial or access-control rejection.

## 4. Source selection and specialist roles

- The general MES/MOM orchestrator and relevant domain agents may use live SAP S/4 evidence when needed, alongside approved live MES evidence and indexed SAP snapshots.
- The `INDEXED_SAP_ES` specialist/profile remains deliberately limited to indexed Elasticsearch evidence and general SAP references; it must not be silently converted into a live-S4 monitor. A separate orchestrated live-S4 evidence step may be dispatched through the approved MES MCP query path when the task requires it.
- Material Readiness may use live SAP evidence for current business-data verification when explicitly included in its evidence plan. Existing indexed ES snapshots remain useful for historical/mined coverage and comparison, not a substitute for live facts.
- SAP metadata discovery and business-row access remain separate authorization layers; metadata visibility alone does not authorize business-row queries.

## 5. Evidence and promotion

- Keep PROJECT_SOURCE, USER_CONFIRMED_RULE, LIVE_OBSERVATION, INDEXED_SNAPSHOT, EXTERNAL_REFERENCE and INFERENCE distinct.
- Live results prove only their exact source, predicates, time, client/plant/order scope and completed pages.
- Reconcile live SAP evidence with MES evidence without collapsing SAP planning/procurement state into MES execution, staging, consumption, quality or packaging.
- Candidate knowledge remains non-canonical until cross-case validation, tests, human approval and the project's normal promotion/synchronization gates pass.

## 6. Supersession

This rule supersedes the temporary 2026-11-25 live-SAP hold in project instructions, skills, learning baselines and execution plans. It does not relax production-read-only controls, object allowlists, evidence gates, or the prohibition on alternate production access paths.
