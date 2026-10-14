# SAP + MES Discovery Architecture

## Objective

Reconstruct SAP and MES relationships using live, read-only metadata and evidence. SAP and MES are separate domain boundaries within one unified MES MCP application. Local Cline MCP orchestrates work; Remote Desktop Commander operates the host.

## Boundaries

- **MES domain tools (MES MCP):** TRACE/LINECONTROL metadata, MES semantic discovery, genealogy, routing, station evidence, and approved traceability queries.
- **SAP domain tools (MES MCP):** allowlisted SAPSR3 metadata and approved procurement/material evidence through Oracle database link `S4`; they are registered in the same MCP server and tool registry as MES tools.
- **Local Cline MCP:** task orchestration, tool routing, evidence aggregation, and durable discovery artifacts. It is not a database connector.
- **Remote Desktop Commander:** host inspection, file/process operations, test execution, and deployment verification.

## Discovery stages

1. Connectivity: verify Oracle locally and `SELECT 1 FROM DUMMY@S4`; report link reachability separately from catalog visibility.
2. Object inventory: query only allowlisted SAP objects in small batches. A timeout is an unknown result, never evidence of absence.
3. Metadata: collect columns, data types, nullability, indexes, constraints, and object type where visible.
4. Relationship mining: distinguish declared physical constraints from logical candidates inferred from matching fields, SAP semantics, and MES evidence.
5. Domain mapping: classify objects by PP, MM, QM, purchasing, inbound delivery, goods movement, and approved custom Z domains.
6. Evidence graph: persist nodes, edges, source query, timestamp, confidence, and validation status.
7. MES correlation: correlate SAP production-order/material/procurement evidence with MES only through explicitly validated keys; do not assume similarly named fields are joins.
8. Knowledge publication: generate versioned Markdown/JSON/Graphviz artifacts under docs or rag; preserve prior outputs and source evidence.

## Operational safety

- Use least-privilege Oracle credentials and never log passwords, connection strings, raw sensitive identifiers, or unrestricted row data.
- Bound calls, batch sizes, result counts, and per-call timeouts.
- Retry only transient failures; do not retry ORA-00600 automatically.
- Record ORA-00600 and stop the affected discovery batch for DBA investigation.
- Every relationship must carry evidence class: declared, validated, candidate, or rejected.
- A missing remote dictionary result is inconclusive unless access and query completion are established.
- Keep all SAP reads inside the unified MES MCP's allowlisted, read-only access path. Do not deploy or configure a separate SAP MCP server.

## Acceptance criteria

- SAP connectivity is independently testable from catalog discovery using SAP-domain tools registered in MES MCP.
- Discovery tools return per-object status and continue safely after an individual object failure.
- No separate SAP MCP server entry point is advertised.
- MES tools remain backward compatible.
- Tests cover allowlist enforcement, identifier injection, bounded batch size, timeout/error isolation, and evidence classification.
- Cline configuration is changed only after its actual active config is located and backed up.
