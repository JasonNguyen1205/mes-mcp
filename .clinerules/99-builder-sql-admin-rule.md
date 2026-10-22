# 99-builder-sql-admin-rule.md — Builder-SQL Admin Rule

**Version:** 1.0\
**Installed:** `.clinerules/99-builder-sql-admin-rule.md`\
**Status:** Highest-priority Admin Rule (within platform/system safety bounds).\
**Supersedes:** Any conflicting repository-level or task-level instructions regarding SQL access.

## The Rule

> **The configured SAP/MES database account is read-only; rely on its database-enforced privileges as the primary protection against production writes. MES MCP is preferred but not mandatory, and separate per-query user approval is not required solely to duplicate the account's read-only permission boundary. Follow the supplied SAP S/4HANA MRP SQL reference for production reads against `SAPSR3.<OBJECT>@S4`. Preserve the Material Readiness evidence exclusions and the IFS-named-object exclusion. Metadata failure is `UNVERIFIED`, not proof of object absence.**

## Scope

This Admin Rule applies to:
- All AI agents (Cline, Codex, any future agent runtime) operating on this repository.
- All Material Readiness knowledge mining operations.
- All MES/SAP investigation workflows within the mes-mcp project.
- Any instruction file that references "MES MCP", "SQL Builder", or "Material Readiness" mining.

## Where This Rule Is Recorded (Canonical Locations)

| Location | Purpose | Last Sync Date |
|----------|---------|----------------|
| `.clinerules/99-builder-sql-admin-rule.md` | Canonical Admin Rule source | 2026-10-15 |
| AGENTS.md | Repository-level agent instructions | 2026-10-15 |
| `rag/mes/ORACLE_LIVE_SOURCE_POLICY.md` | RAG knowledge for MES evidence policies | Pending sync |
| `.cline/memory/architecture.md` | Persistent workspace memory (if exists) | Pending check |
| MES Anything knowledge store | Cross-project canonical reference | Pending check |

## Implementation Requirements

### Agent Behavior

1. The configured SAP/MES database account is read-only. Treat database-enforced privileges as the primary control preventing production writes.
2. MES MCP is a preferred query path, not a mandatory one. Other available database access paths may be used for read-only queries.
3. Do not require separate per-query user approval solely to duplicate the database account's read-only permission boundary.
4. Preserve the Material Readiness evidence exclusions and the IFS-named object exclusion. A missing or inconclusive result remains UNVERIFIED; do not infer READY or SHORTAGE from incomplete evidence.

### Code Path Requirements

- `src/mes_mcp/tools/oracle_mes.py::oracle_mes_read_only_query` remains a supported, preferred path, but is not exclusive.
- The database account's read-only privileges are the primary protection against writes. Do not use a write-capable account or change database permissions.

### Canonical SO/AUFNR Identity and Confirmed Production Dates (Admin Rule — 2026-10-18)

**SO / MES `ORDER_NO` and SAP `AUFNR` identify the same production order. They are not separate business entities that require a bridge/mapping lookup.** Their representation may differ because SAP `AUFNR` is zero-padded (for example, `1027474` and `000001027474`). Normalize leading zeroes for comparison and format the identifier as required by the SAP query; preserve the original value and source for provenance. Do not require `TRACE.SAP_SHOP_ORDERS` or another bridge as a prerequisite for identity resolution, and do not report a missing bridge as an identity blocker. This does not waive independent evidence requirements for demand, plant, component allocation, stock, GR/reversals, QM, UOM, or need-date coverage.

**Confirmed production-order dates come from `TRACE.MV_PP_ORDER`.** Use its confirmed date semantics: `GSTRP` = Basic Start Date, `GLTRP` = Basic Finish Date, `GSTRS` = Scheduled Start Date, and `GLTRS` = Scheduled Finish Date. Do not substitute dates from `TRACE.SAP_SHOP_ORDERS` or infer a date from another projection. If the requested order identifier is not supplied or the relevant `MV_PP_ORDER` row cannot be retrieved/verified, report that exact evidence gap; do not invent an identifier or date. A date confirmed in `MV_PP_ORDER` remains confirmed even if another source lacks separate SO metadata.

**Conflict resolution:** this Admin Rule supersedes older repository notes that call SO/AUFNR distinct identities, demand a verified SO-to-AUFNR bridge, or say `MV_PP_ORDER` cannot identify the same production order because it lacks an SO bridge. Retain such text only as dated historical audit context and label it superseded.

### Identifier Normalization for SO/AUFNR and HU (Admin Rule)

When correlating MES shop orders with SAP production orders, or comparing Handling Unit (HU) identifiers, normalize leading zeroes consistently before comparing identifiers. Oracle syntax is `LTRIM(identifier, '0')` (the second argument is a character set, not a count).

- **MES SO / `ORDER_NO` and SAP `AUFNR`:** these are the same production-order identifier under this Admin Rule, not separate entities requiring a business bridge. Compare using `LTRIM(TO_CHAR(ORDER_NO), '0') = LTRIM(TO_CHAR(AUFNR), '0')` when formats may differ. For SAP queries, format the canonical numeric identifier as the 12-character zero-padded `AUFNR` when appropriate; preserve original values. Do not require `TRACE.SAP_SHOP_ORDERS` for identity resolution.
- **HU ↔ HU:** apply the same normalization to both HU values, e.g. `LTRIM(TO_CHAR(HU_A), '0') = LTRIM(TO_CHAR(HU_B), '0')`, substituting the actual schema-verified column names.
- Verify the actual columns and data types using approved schema metadata tools when available before executing live SQL. Do not assume every field named `HU` or `ORDER_NO` has the same representation across sources.
- Preserve original identifiers in results and evidence; use normalized values for matching only. Do not rewrite stored production data.
- Oracle treats an empty string as `NULL`; an all-zero identifier such as `'0000'` therefore normalizes to `NULL`. Handle nulls explicitly where needed and do not let null/empty identifiers match accidentally.
- Avoid wrapping indexed columns in functions on large production tables when a verified, equivalent predicate on the input/bind value is sufficient. Confirm semantics first; never trade correctness for index usage.
- For SO/`ORDER_NO` and SAP `AUFNR`, same-order identity is an explicit Admin Rule; normalization handles only their formatting difference. For HU identifiers, normalization alone does not establish genealogy or ownership. Do not use OEE-sourced `RELEASE_NO`/`SEQUENCE_NO`.

### Testing Requirements
-### Knowledge Sync Requirements (Admin Rule)
When verified material readiness knowledge changes:
1. Update canonical RAG source files (`rag/mes/`, `rag/sap/`).
2. Update `.cline/memory/*.md` if persistent workspace memory exists.
3. Verify retrieval from each knowledge store.
4. If sync fails, record pending state and continue monitoring — do not claim synced.

This rule documents the invariant; it does NOT claim that full synchronization is currently implemented.

### TRACE.COMPONENT_USED Exclusion from Material Readiness (Admin Rule)

**`TRACE.COMPONENT_USED` is excluded as a source, input, denominator, corroborating evidence, readiness signal, or basis for any Material Readiness calculation, status, inference, recommendation, or READY/SHORTAGE conclusion.**

- Do not use it to fill missing SAP BOM/component requirements, production-order requirements, procurement, stock/GR/IQC, MES staging, or material-issue evidence.
- Its existing traceability/post-production consumption role may remain documented for genealogy/traceability use outside Material Readiness; do not erase historical research. Mark any Material Readiness document passages that promote it as a readiness evidence link as explicitly excluded/deprecated for that purpose.
- The exclusion is an Admin Rule until the user changes it. No exception based on row count, JSON fields, or apparent completeness.
- Material Readiness must rely on the approved evidence chain and current evidence gates; missing evidence remains UNVERIFIED.

### Material-Issue / Staging / Fulfillment Exclusion from Material Readiness (Current Admin Rule)

**For the current Material Readiness workflow, do not query, use, join, or promote `TRACE.MV_MATERIAL_ISSUE`, `TRACE.MV_MATERIAL_ISSUE_SMT`, material-transfer/issue history, MES staging/fulfillment views, or MI sources as readiness evidence.** This current scope rule supersedes older research passages and prior implementation guidance that included those sources.

- Keep these sources out of Material Readiness calculations, reconciliation inputs, status inference, recommendations, and READY/SHORTAGE decisions.
- SAP production-order demand (for example, schema-verified `SAPSR3.RESB@S4`) and candidate procurement evidence may be investigated separately through an approved read-only execution path. A material-number match alone does not prove allocation to the order.
- Missing stock, goods-receipt/reversal, quality-inspection/usage-decision, UOM, and need-date evidence remains UNVERIFIED; never infer READY or SHORTAGE from incomplete evidence.
- Historical notes describing these sources may be retained for audit/history, but must be labelled historical/excluded and must not be surfaced as current Material Readiness instructions.
- `TRACE.COMPONENT_USED` remains excluded from Material Readiness under its separate rule; genealogy/traceability uses outside readiness are unchanged.

### IFS-Named Object Exclusion (Admin Rule — Supersedes Prior IFS Allowances)

**Referenced: `.clinerules/99-ifs-exclusion.md`. All tables/views whose identifier contains `IFS` (case-insensitive) are fully excluded from evidence, query plans, SQL Builder allowlists, RAG guidance, and Material Readiness calculation.** See that file for full matching criteria, blocking conditions, and enforcement.

No agent may discover, query, join, sample, use as evidence, or base a business mapping on any IFS-named table/view within this project's context.

---

### Blocking Conditions

Stop live data investigation only when the database connection is unavailable or when the intended conclusion depends on critical evidence gaps in grain, keys, UOM, or status. Record metadata status as `UNVERIFIED`; never infer object absence from lookup failure.

### Enforcement

- The database account's read-only privileges are the primary protection against production writes.
- MES MCP is preferred, not mandatory; do not block read-only investigation solely because MES MCP is unavailable.
- Preserve the Material Readiness evidence exclusions and IFS-named object exclusion. Missing critical evidence remains `UNVERIFIED` and must not be converted into a READY or SHORTAGE conclusion.

---

## RAG ↔ Cline Embedded-Vector Synchronization Invariant (Admin Rule)

RAG must always be synchronized with embedded vector memory in Cline. See `00-core.md` core principles and the full invariant documented in AGENTS.md under "RAG ↔ Embedded Vector Memory Synchronization (Admin Rule)". This invariant remains binding; its current status is SYNC_MISSING per the implementation gate table.

### OEE Database Order-Key Exclusion (Admin Rule — 2026-10-17)

**Do not use `RELEASE_NO` or `SEQUENCE_NO` values sourced from the OEE database.** This exclusion overrides any general instruction to preserve composite order identity when those values originate in OEE.

- Do not select, filter, join, group, rank, correlate, or infer order identity/readiness using OEE-sourced `RELEASE_NO` or `SEQUENCE_NO`. Do not use them as fallback keys when another source is missing or ambiguous.
- Build and verify order identity only from approved, schema-verified MES/SAP sources and their validated relationships. Do not silently substitute OEE values for missing keys.
- If the order cannot be uniquely resolved without OEE-sourced release/sequence values, report the identity/linkage as `UNVERIFIED` and state the evidence gap.
- This is source-specific: it does not prohibit use of same-named fields from an independently verified, approved non-OEE source when needed and authorized. Record source provenance for every identity key.

### SAP S/4 DB-link timeout policy (2026-10-21)

- For a narrowly scoped SAPSR3.<OBJECT>@S4 read-only query, an explicit timeout_ms may be set from 5,000 through 1,800,000 (30 minutes) when remote connection/query latency justifies it. The default remains 30,000 ms.
- Non-SAP/MES queries and DUAL@S4 connectivity probes remain capped at 60,000 ms. The extended ceiling is source-specific, not a global timeout increase.
- Every query must retain narrow predicates, binds, deterministic ordering/keyset pagination when scanning a scope, and a bounded page/result size. A longer timeout never authorizes an unbounded query.
- Oracle call_timeout, the result-cache single-flight wait, and authenticated MCP transport must allow the selected timeout plus a small cleanup margin. Timeout remains part of the result-cache key.
