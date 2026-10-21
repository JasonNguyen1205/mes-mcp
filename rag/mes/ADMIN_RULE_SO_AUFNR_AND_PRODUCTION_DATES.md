# Admin Rule: SO/AUFNR Identity and Confirmed Production Dates

**Effective date:** 2026-10-18
**Authority:** User-confirmed Admin Rule for MES Anything → MES MCP knowledge sync.

## Canonical identity

MES SO / `ORDER_NO` and SAP `AUFNR` identify the **same production order**; formatting can differ because SAP `AUFNR` is commonly zero-padded (for example `1027474` and `000001027474`). Normalize leading zeros for comparison, format values appropriately for the target query, and preserve the original identifiers and source provenance.

`TRACE.SAP_SHOP_ORDERS` or another separate bridge is **not required** to establish order identity. A missing bridge row is not an identity blocker and must not alone cause identity to be marked `UNVERIFIED`. Handle null and all-zero identifiers explicitly; do not allow empty values to match accidentally.

## Confirmed production-order date source

Use `TRACE.MV_PP_ORDER` as the confirmed project source for these milestones:

| Field | Meaning |
|---|---|
| `GSTRP` | Basic Start Date |
| `GLTRP` | Basic Finish Date |
| `GSTRS` | Scheduled Start Date |
| `GLTRS` | Scheduled Finish Date |

Do not substitute values from `TRACE.SAP_SHOP_ORDERS` or another unverified projection. If the relevant `MV_PP_ORDER` row or field cannot be verified, report that specific evidence gap; do not invent a value.

## Readiness evidence remains independent

Identity resolution does not prove Material Readiness. Verify component demand completeness, plant and order/component allocation, eligible stock, goods receipts and reversals, quality inspection/usage decision, UOM compatibility/conversion, and supply coverage by need date independently. Do not infer `READY` or `SHORTAGE` from incomplete, stale, contradictory, or truncated evidence. Existing source exclusions and readiness gates in the MES MCP Admin Rules remain in force.

## Data access and safety

All live MES/SAP production reads must use the authenticated unified MES MCP `oracle_mes_read_only_query` path with read-only `SELECT`/`WITH` and verified columns. The database identity is read-only; do not impose an arbitrary row limit that truncates the requested research scope. Do not bypass via direct Oracle clients, SQL*Plus, SAP clients, database shells, or `sap_query` wrappers. Do not write production data, refresh materialized views, or change production configuration during research. Preserve all existing worktree changes.

## Precedence and historical material

This rule supersedes older knowledge that treats SO / `ORDER_NO` and `AUFNR` as separate identities, requires a bridge for identity resolution, or treats the lack of bridge data as proof of missing identity. Retain old observations for audit when useful, but label conflicting conclusions as superseded. Other source-specific columns named `ORDER_NO` may have a different data grain and must be interpreted according to verified source semantics.
## Unified MES MCP Query Tool and Exhaustive Material Readiness Pagination

**Date:** 2026-10-20

### 1. Live-query authority
All live MES and SAP reads MUST use the authenticated `oracle_mes_read_only_query` tool through the unified MES MCP path. No direct database client, transport, or auth bypass is permitted.

### 2. Implementation reuse
The tool reuses existing shared `read_only_query` execution, SQL validation, bind handling, timeout, and result-cache behavior. It must not create direct connections, spawn separate executors, or duplicate any of these concerns.

### 3. SAP source-object rules
SAP `@S4` source objects must be schema-qualified and present in `SAP_OBJECTS`. Allow only `DUAL@S4` for connectivity probes, and allow DDIC columns (`DD03L`, `DD02L`, `DD02T`, `DD03T@S4`) exclusively for metadata queries when bound to a specific `TABNAME`. Reject any other object/link/schema access.

### 4. Pagination without premature limits
Do not impose an arbitrary query-level, tool-level, page-level, or global/total row ceiling on a defined readiness research scope. A read-only database identity is not a reason to truncate results. Retrieve the complete scope; for large outputs, use streaming or deterministic keyset pagination/checkpoints as a transport and resumability mechanism, not as a cap on total evidence. Use stable ordering and continue until the scope is exhausted. Never add a premature `LIMIT` before joins or otherwise restrict an input relation in a way that can omit matching records. Group results consistently and explicitly disclose any unresolved partial result, timeout, or failure; never treat it as complete.

### 5. Pre-query inspection
Inspect schema and columns first; verify join keys and grain. Use bind variables. Attribute source provenance. Distinguish "no rows returned" from errors, timeouts, or partial pages.

### 6. Pre-deployment gate
No live production query is permitted until the tool registration is complete, allowlist/guardrail tests pass, tool contract tests pass, `python -m py_compile` (or equivalent compileall) succeeds, and a diff review confirms changes are scoped as expected.

### 7. Production-read only
Production reads only. No writes, cache/view refreshes, configuration or secret changes, restarts/deployments, commits, pushes. Preserve the dirty worktree.
