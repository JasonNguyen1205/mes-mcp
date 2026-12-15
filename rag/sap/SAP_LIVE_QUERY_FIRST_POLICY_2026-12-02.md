---
is_current: true
category: live_sap_access_policy
event_date: "2026-12-05"
---

# SAP Live Read-Only Access and Schema Discovery Policy — 2026-12-05

**ACTIVE AUTHORIZATION.** This policy authorizes live SAP S/4 read-only and DDIC/catalog metadata access through authenticated Local Cline MCP → unified MES MCP. When current SAP facts are required, use live SAP. Keep all existing safeguards: allowlists, SELECT/WITH only, verified metadata, binds, narrow predicates, bounded deterministic pagination, explicit timeouts. The Material Readiness background worker/miner remains paused unless explicitly re-enabled.

## 1. Source selection

- For current SAP state, when current SAP facts are required, use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP.
- Use the exact registered fixed-purpose SAP evidence tool where it fully covers the question; otherwise use oracle_mes_read_only_query with a verified, approved SELECT/WITH query.
- sap_query_mined_data is not a fallback for missing, stale, unavailable, or unclear live evidence. Use it only when the user explicitly requests indexed snapshot/history analysis or a separate comparison between live and historical snapshots. Always label snapshot ID/time, scan ID, source object and freshness.

## 2. Schema-first discovery

If any source structure is unclear, the agent MUST stop before business joins and verify live SAP DDIC/catalog metadata through the approved MCP path:
1. Confirm object existence, owner/schema and object type.
2. Retrieve exact column names, datatypes, lengths, nullability and key metadata.
3. Verify client/tenant handling and complete candidate key.
4. Verify relationship candidates on both sides, grain, cardinality, nulls, duplicates and fan-out.
5. Verify source semantics and required filters from live metadata, code or authoritative SAP/local configuration.
6. Only then query narrowly scoped business rows and validate the join with positive and negative examples.

Never derive table/column/key/join structure from Elasticsearch mappings, mined documents, workbook-only catalogues, naming similarity, old reports or generic SAP knowledge. Those may be discovery hints only.

## 3. Failure behavior

If live DDIC or business-row access is unavailable, denied, times out, returns incomplete pages, or is blocked by the object allowlist:
- Preserve the exact source, tool, object, filter, timestamp and sanitized error.
- Return BLOCKED, UNVERIFIED, TIMEOUT or NOT_FOUND_IN_THIS_SCOPE as supported by the evidence.
- Do not switch to ES mining, direct Elasticsearch, direct Oracle, SQL*Plus, SAP/HANA clients, raw HTTP or another transport to fill the gap.
- Do not invent a schema, join, zero quantity, shortage, readiness verdict or business disposition.

## 4. Read-only and operational controls

- SELECT/WITH only; approved SAP object allowlist; live metadata verification; bind variables; narrow exact predicates; bounded deterministic pagination; explicit timeouts; raw identifiers, grain, UOM and provenance preserved.
- No DML/DDL, production writes, MV refreshes, allowlist bypass, secret/config/access-control changes, service restart/reload, deployment, or worker/miner activation without separate explicit authorization.
- The background Material Readiness worker/miner remains paused. This does not restrict coordinator-led live read-only S/4 queries required for current SAP facts.

## 5. MES field clarification

The user confirmed on 2026-12-02 that MES_INTERNAL_UID.CURRENT_LOCATION has not been updated upstream. Treat it as stale/non-maintained metadata. It must never be used as current station, WIP location or disposition evidence. Use timestamped unit/station execution records instead. Preserve CREATED_DATE as raw row metadata; do not assume it is a current location or station-event timestamp without separate evidence. UQ-005 is closed as a knowledge question.

## 6. Agent loading requirements

All MES/SAP agents, skills, report planners and learning workers must read this policy before SAP research. Obsolete source-selection notes must not override this active policy.
