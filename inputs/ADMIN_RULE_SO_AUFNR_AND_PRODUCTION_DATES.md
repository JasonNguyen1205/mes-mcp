# Admin Rule: SO/AUFNR Identity and Confirmed Production Dates

**Effective date:** 2026-10-18\
**Scope:** MES MCP, SAP production-order queries, and Material Readiness
workflows\
**Authority:** User-confirmed project Admin Rule

## 1. Canonical production-order identity

MES Sales Order / `ORDER_NO` and SAP `AUFNR` identify the **same
production order**. They are not separate business entities that require
a mapping or bridge lookup.

The representations may differ because SAP `AUFNR` is commonly
zero-padded. For example:

-   MES SO / `ORDER_NO`: `1027474`
-   SAP `AUFNR`: `000001027474`

Apply these rules:

-   Normalize leading zeros when comparing identifiers.
-   Format the identifier appropriately for the target SAP query.
-   Preserve the original identifier and its source in returned
    evidence.
-   Do not require `TRACE.SAP_SHOP_ORDERS` or another bridge as a
    prerequisite for identity resolution.
-   A missing bridge row is not an identity blocker and must not, by
    itself, cause identity to be reported as `UNVERIFIED`.

For Oracle comparisons where the source columns and data types have been
verified, leading-zero normalization may use:

``` sql
LTRIM(TO_CHAR(ORDER_NO), '0') = LTRIM(TO_CHAR(AUFNR), '0')
```

Handle null and all-zero identifiers explicitly; do not allow null/empty
identifiers to match accidentally. Avoid applying functions to indexed
production columns when a verified equivalent predicate on a bind value
is available.

## 2. Confirmed production-order date source

`TRACE.MV_PP_ORDER` is the confirmed project source for production-order
date milestones.

  Field     Confirmed meaning
  --------- -----------------------
  `GSTRP`   Basic Start Date
  `GLTRP`   Basic Finish Date
  `GSTRS`   Scheduled Start Date
  `GLTRS`   Scheduled Finish Date

Rules:

-   Use these fields from `TRACE.MV_PP_ORDER` for the corresponding
    confirmed production-order milestones.
-   Do not substitute dates from `TRACE.SAP_SHOP_ORDERS` or another
    unverified projection.
-   If the requested identifier is not supplied, or the relevant
    `MV_PP_ORDER` row cannot be retrieved or verified, report that exact
    evidence gap.
-   Do not invent an identifier, date, or missing row.
-   A date confirmed in `MV_PP_ORDER` remains confirmed even if another
    source lacks separate SO metadata.

## 3. Identity and readiness are separate evidence gates

The identity rule does **not** establish that Material Readiness is
complete. Independently verify the applicable evidence, including:

-   Production-order component demand and query completeness.
-   Plant and order/component allocation.
-   Eligible stock and relevant stock categories.
-   Goods receipts and reversals.
-   Quality inspection and usage decision/release.
-   Unit-of-measure compatibility and any required verified conversion.
-   Supply coverage by the required need date.

A missing bridge is not an identity blocker. Missing, contradictory,
stale, or truncated evidence in the separate readiness gates must still
be reported explicitly; do not infer `READY` or `SHORTAGE` from
incomplete evidence.

## 4. Data-access and change-safety requirements

-   All live MES/SAP production reads must use the authenticated unified
    MES MCP `oracle_mes_read_only_query` path.
-   Use read-only `SELECT`/`WITH` queries, verified columns, bound
    parameters, bounded result sets, enforced timeouts, and
    deterministic pagination when needed.
-   Do not bypass the unified path with direct Oracle clients,
    SQL\*Plus, SAP clients, database shells, or `sap_query` wrappers.
-   Do not write production data, refresh materialized views, or change
    production configuration as part of read-only research.
-   Preserve existing worktree changes and source identifiers.

## 5. Conflict resolution and historical notes

This Admin Rule supersedes older instructions that:

-   Treat MES SO / `ORDER_NO` and SAP `AUFNR` as separate identities.
-   Require a verified SO-to-AUFNR bridge before querying by
    production-order identity.
-   Describe `TRACE.MV_PP_ORDER` as insufficient to identify the same
    production order solely because a separate SO bridge is absent.

Historical reports may be retained for audit purposes, but any
conflicting identity conclusion must be clearly labeled as superseded.
This rule does not erase source-specific semantics of other columns
named `ORDER_NO`; those columns must still be interpreted according to
their verified source and data grain.

## 6. Implementation and synchronization checklist

When applying this rule to code and knowledge stores:

1.  Remove bridge-required identity gates from current guidance and
    workflow definitions.
2.  Normalize SO / `ORDER_NO` and `AUFNR` formatting without changing
    stored production values.
3.  Keep the four `MV_PP_ORDER` date-field meanings explicit in tool
    descriptions, reports, and RAG content.
4.  Keep demand-query completeness and other readiness evidence gates
    independent of identity resolution.
5.  Search for and label contradictory historical instructions as
    superseded.
6.  Run focused tests and `git diff --check` after code/document edits.
7.  Verify separately whether project RAG, workspace memory, and
    external vector/AnythingLLM stores have actually synchronized. Do
    not claim synchronization without evidence.
