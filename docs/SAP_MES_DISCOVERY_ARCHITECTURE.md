# SAP + MES Discovery Architecture

## Objective
Reconstruct SAP and MES architecture from live, read-only metadata and existing MES discovery evidence. SAP MCP is an independent metadata-discovery boundary; MES MCP remains the owner of MES data discovery and traceability. Local Cline MCP orchestrates work; Remote Desktop Commander operates the host.

## Boundaries
- SAP MCP: SAPSR3 metadata through Oracle database link S4. No business-row extraction, DML, DDL, or arbitrary SQL.
- MES MCP: TRACE/LINECONTROL schema metadata, MES-specific semantic discovery, candidate relationship validation, and approved traceability queries.
- Local Cline MCP: task orchestration, tool routing, evidence aggregation, and durable discovery artifacts. It is not a database connector.
- Remote Desktop Commander: host inspection, file/process operations, test execution, and deployment verification.

## Discovery stages
1. Connectivity: verify Oracle locally and SELECT 1 FROM DUMMY@S4; report link reachability separately from catalog visibility.
2. Object inventory: query only allowlisted SAP objects in small batches. A timeout is an unknown result, never evidence of absence.
3. Metadata: collect columns, data types, nullability, indexes, constraints, and object type where visible.
4. Relationship mining: distinguish declared physical constraints from logical candidates inferred from matching fields, SAP semantics, and MES evidence.
5. Domain mapping: classify objects by PP, MM, QM, purchasing, inbound delivery, goods movement, and approved custom Z domains.
6. Evidence graph: persist nodes, edges, source query, timestamp, confidence, and validation status.
7. MES correlation: correlate SAP production-order/material/procurement evidence with MES only through explicitly validated keys; do not assume similarly named fields are joins.
8. Knowledge publication: generate versioned Markdown/JSON/Graphviz artifacts under docs or rag; preserve prior outputs and source evidence.

## Operational safety
- Use least-privilege Oracle credentials and rotate any credential exposed in logs or chat.
- Never log passwords, connection strings, raw sensitive identifiers, or unrestricted row data.
- Bound calls, batch sizes, result counts, and per-call timeouts.
- Retry only transient failures; do not retry ORA-00600 automatically.
- Record ORA-00600 and stop the affected discovery batch for DBA investigation.
- Every relationship must carry evidence class: declared, validated, candidate, or rejected.
- A missing remote dictionary result is inconclusive unless access and query completion are established.

## Acceptance criteria
- SAP connection check succeeds independently of catalog discovery.
- Discovery tools return per-object status and continue safely after an individual object failure.
- No arbitrary SQL or business-row tool is exposed by SAP MCP.
- MES tools remain backward compatible.
- Tests cover allowlist enforcement, identifier injection, bounded batch size, timeout/error isolation, and evidence classification.
- Cline configuration is changed only after its actual active config is located and backed up.