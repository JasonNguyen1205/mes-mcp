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

All live MES/SAP production reads must use the authenticated unified MES MCP `oracle_mes_read_only_query` path with read-only `SELECT`/`WITH`, verified columns, bounded queries, and deterministic pagination when needed. Do not bypass via direct Oracle clients, SQL*Plus, SAP clients, database shells, or `sap_query` wrappers. Do not write production data, refresh materialized views, or change production configuration during research. Preserve all existing worktree changes.

## Precedence and historical material

This rule supersedes older knowledge that treats SO / `ORDER_NO` and `AUFNR` as separate identities, requires a bridge for identity resolution, or treats the lack of bridge data as proof of missing identity. Retain old observations for audit when useful, but label conflicting conclusions as superseded. Other source-specific columns named `ORDER_NO` may have a different data grain and must be interpreted according to verified source semantics.
