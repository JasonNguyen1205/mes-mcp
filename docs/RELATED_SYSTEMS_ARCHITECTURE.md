# Related Systems Architecture: Unified MES MCP and Local Cline MCP

**Reviewed:** 2026-10-25

**Scope:** Architecture and operational boundaries for MES/SAP evidence workflows.

## Context

```text
ChatGPT / approved MCP client
            |
            v
Local Cline MCP (FVN-ML-001)
  - task orchestration, queue, SQLite task/event history
  - Cline CLI process lifecycle, model gateway routing
            |
            | Cline invokes approved project tools
            v
Unified MES MCP (one server / one tool registry)
  +-- MES domain: TRACE / LINECONTROL, traceability, station evidence
  +-- SAP domain: allowlisted read-only SAP S/4 evidence via Oracle link S4
  +-- Intelligence: intent resolution, evidence planning, provenance, uncertainty
  +-- Knowledge: curated RAG and workspace memory (context only)
```

## Domain boundaries

- **Local Cline MCP** manages task execution and evidence of tool/process completion. It is not an Oracle client and must not bypass the unified MES MCP for production data access.
- **MES domain** owns MES-specific traceability, genealogy, routing, and station evidence.
- **SAP domain** is registered in the same MES MCP application and tool registry, with bounded read-only access through the approved `S4` database link. Do not introduce a separate SAP MCP service.
- **Intelligence and RAG** help plan queries and explain evidence; they do not replace live source data or establish readiness by themselves.
- **Remote Desktop Commander** handles host-level inspection and deployment verification; it is not a substitute for the approved production query tool.

## Evidence flow

1. Retrieve relevant curated MES/SAP knowledge before planning a query.
2. Inspect available metadata and verified column names.
3. Use the unified read-only query tool with one bounded SELECT/WITH statement, bind variables, narrow scope, deterministic ordering, and pagination for large result sets.
4. Preserve the distinction between no rows, timeout, permission failure, metadata failure, and confirmed absence.
5. Correlate SAP and MES only through validated business keys and documented relationships.
6. Publish versioned findings with source, query scope, timestamp, evidence class, confidence, and validation status.

## Production safeguards

- No DML/DDL, materialized-view refresh, service configuration changes, or production deployment without explicit authorization.
- Do not infer `READY` or `SHORTAGE` from missing evidence, a failed join, a timeout, or a single material-level match.
- Preserve full production identity internally; user-facing reports follow the project's visibility policy.
- Do not stage or commit unrelated dirty changes in this repository as part of a Local Cline MCP release.

## Related references

- `docs/SAP_MES_DISCOVERY_ARCHITECTURE.md`
- `docs/MES_ANYTHING_STORAGE_BOUNDARIES.md`
- `AGENTS.md`
- `/home/jason_nguyen/local-cline-mcp/docs/RELATED_PROJECTS_ARCHITECTURE.md` on FVN-ML-001 (same-host reference).
