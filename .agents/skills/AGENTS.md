# MES MCP Generic Skill Safety Boundary

**Scope:** Every generic skill, nested reference and example under this .agents/skills/ tree, including Oracle, SQLcl, database administration, migration, backup/recovery, SAP CLI, HANA, BTP and development topics.

## Authority

These skills are reusable technical reference material. They do not grant permission to run commands, connect to production systems, change data, administer accounts, alter schemas, or modify services. The controlling authorities are repository AGENTS.md, .clinerules/00-core.md, .clinerules/50-security.md, the canonical MES Anything AGENTS.md, and task-specific explicit authorization.

## MES/SAP production boundary

- Current SAP S/4 read-only and DDIC/catalog access is active for task-relevant evidence through ChatGPT → authorized RDC → LiteLLM MCP Proxy → authenticated Local Cline MCP → Unified MES MCP.
- Never use direct Oracle clients, SQL*Plus/SQLcl, SAP/HANA CLI or clients, database shells, direct MES MCP HTTP/JSON-RPC, direct Elasticsearch, or alternate transports for MES/SAP production evidence.
- Production reads must use the approved Unified MES MCP tools, exact allowlists, verified metadata, SELECT/WITH-only queries, binds where supported, narrow predicates, deterministic bounded pagination and explicit timeouts.
- Production remains read-only. Never execute DML/DDL, account/user/role/privilege changes, credential operations, schema changes, MV refreshes, data masking, migrations, backup/restore, or other production mutations under a generic skill.
- No service restart/reload, configuration or secret changes, access-control changes, deployment, or worker/miner activation without separate explicit authorization.
- Material Readiness worker activation was authorized 2026-12-06 subject to 11 gates. A 2026-12-08 systemd observation showed timer enabled/active and service activating; this is not proof of gate completion. Verify current systemd state and gate evidence; do not operate the timer/service without separate authorization.

## How to interpret generic examples

- SQL*Plus/SQLcl, direct Oracle/HANA connections, tnsping, user-management commands, DDL/DML, migration, backup/recovery, and administrative examples are for isolated local development, test databases, or explicitly authorized non-production environments only.
- Do not copy example credentials, connection strings, hostnames, SQL or command sequences into production workflows.
- If a generic skill conflicts with the MES/SAP production boundary, follow this file and the canonical Admin Rules; record the conflict and stop the unsafe path.
- Preserve source skill content when it is useful as reference. Do not treat the presence of a skill or command example as authorization.
