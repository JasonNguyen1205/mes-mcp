# Blockers and Authorization Gates

## CURRENT USER OVERRIDE — 2026-12-01 (highest authority)
- User instruction: query when evidence is needed; do not impose obsolete blanket restrictions.
- Live SAP S/4HANA / @S4 read-only queries are permitted on demand through authenticated Local Cline MCP → Unified MES MCP. No separate per-query approval prompt.
- Material Readiness mining/worker is not blanket-paused; use the approved workflow when needed.
- Production remains read-only. No direct Oracle/SQL*Plus/SAP/HANA clients, raw Elasticsearch, alternate transports, production writes/DDL, secrets/config changes, service restarts, deployments, knowledge promotion or Git cleanup/commit/push without separate authorization.
- This override supersedes every older pause/authorization note below, which remains historical context only.

- Live SAP S/4HANA / @S4 read-only queries are permitted on demand through authenticated Local Cline MCP → Unified MES MCP.
- Material Readiness mining/worker is not blanket-paused; use the approved workflow when needed.
- No production writes, DDL, MV refresh, service restart/reload, deployment, secret/config changes, publisher/PPDS retry, Git destructive operations, commit or push.
- Missing/denied/partial/timed-out evidence must be reported as BLOCKED or UNVERIFIED; do not bypass approved tools.
- No additional blocker is verified at topic initialization. Append exact evidence as issues are encountered.

## User authorization update — 2026-12-01
- User explicitly instructed: `cho phép xử lý blockers` (authorize processing the blockers).
- Scoped authorization used: create/verify a local Elasticsearch filesystem snapshot, run a full restore test in an isolated temporary cluster, configure the source cluster snapshot path and perform one controlled ES container recreation; recover the MES Anything chatbot proxy, add a user systemd launcher/unit, and run bounded test chat/session API requests.
- These actions are limited to the MES Anything infrastructure and test records. They do not authorize MES/SAP production writes, DDL, MV refresh, arbitrary ES index/data edits, secret disclosure, raw Qdrant access, publisher ingestion uploads, deployments outside the stated blockers or Git destructive operations.
- Local ES snapshot repository is same-host only; off-host DR remains open. P4 publisher upload and Qdrant collection identity remain unverified and were not written/modified.
- P3 live SAP reads remain permitted only through authenticated Local Cline MCP → Unified MES MCP `oracle_mes_read_only_query`; no direct Oracle/SQL*Plus/SAP/HANA client or indexed fallback for live stock/GR/QM evidence.
