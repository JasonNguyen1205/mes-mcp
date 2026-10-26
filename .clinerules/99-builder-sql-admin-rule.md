# 99-builder-sql-admin-rule.md — Builder-SQL Admin Rule

**Version:** 1.0\
**Installed:** `.clinerules/99-builder-sql-admin-rule.md`\
**Status:** Highest-priority Admin Rule (within platform/system safety bounds).\
**Supersedes:** Any conflicting repository-level or task-level instructions regarding SQL access.

## The Rule

> **The configured SAP/MES database account is read-only; rely on its database-enforced privileges as the primary protection against production writes. MES MCP is the required path for live MES/SAP reads unless the user explicitly authorizes a different path. Separate per-query approval is not required when covered by the user's standing Material Readiness read-only authorization. Follow the supplied SAP S/4HANA MRP SQL reference for scoped `SAPSR3.<OBJECT>@S4` reads. Preserve Material Readiness evidence exclusions and the IFS-named-object exclusion. Metadata failure is `UNVERIFIED`, not proof of object absence.**

### Existing Tool Recovery and Explicitly Authorized Tool Work

- Diagnose and recover the existing approved tool path first using bounded diagnostics, logs, schemas, execution results, and implementation inspection.
- If the user explicitly authorizes creating or changing MES MCP tools, that authorization permits the smallest scoped tool/registration/schema/test changes needed for the requested workflow. Do not treat this repository rule as a prohibition against such explicitly authorized work.
- Preserve production-read-only behavior, source allowlists, bind validation, bounded/paginated queries, timeout and result-status handling, and all unrelated dirty worktree changes.
- Do not deploy or restart a service, change production configuration/secrets, or write production data unless separately authorized. An OpenAI/host safety denial is distinct from a project rule and must not be bypassed through alternate transports or direct database clients.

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

### Material Readiness Evidence Completeness — No Silent Truncation (2026-10-25)

- Do not treat a caller-supplied `limit`, page size, first page, timeout, or row cap as the complete evidence scope. Never stop merely because `len(rows) >= limit`; that is a possible truncation signal, not a business conclusion.
- Read the full defined scope through deterministic keyset pagination, with stable ordering, unique cursor keys, progress checks, and explicit completion metadata. Continue until the source reports an exhausted page or a documented scope boundary is reached.
- If a legacy source helper has a hard maximum and no pagination, do not claim the scope is complete. Add/reuse pagination or return `UNVERIFIED_*` with the exact cap, cursor, and remaining work. Do not silently raise a cap and call it exhaustive.
- Keep bounded page sizes, query timeouts, bind variables, read-only enforcement, and query budgets as resource protections. Remove arbitrary evidence truncation, not operational safeguards. Avoid unbounded full-table reads; scope by verified business keys/date range and stream or checkpoint results.
- Apply this rule to every agent, task runner, code path, report, and knowledge document used for Material Readiness. Validate source status, pagination completeness, and truncation flags before using rows in cross-order demand/supply rules.
- Tests must cover exact-page-size results, multiple pages, duplicate/non-advancing cursors, source errors between pages, and incomplete metadata. A timeout, empty partial result, or query error is not proof of no demand/supply.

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


### Long-running SAP/MES query and SAP research policy (2026-10-25)

- Explicitly authorized long SAP/S/4 reads may use up to 3,600 seconds end-to-end. Align Oracle call, cache/single-flight, MCP transport, orchestration and watcher deadlines; verify each layer. A 3,600-second tool argument does not prove every layer supports it.
- Distinguish MCP initialization/transport stalls from Oracle execution timeouts. Observe the existing request; do not launch duplicates or infer results from silence.
- No hard total-row cap for an approved scope. Use bounded pages, deterministic keyset pagination, checkpoints and explicit exhaustion. Page size is not total scope. Cursor operators must match each ORDER BY direction.
- Verify schema, keys, grain and join relationships before splitting. Prefer disjoint material/plant/date/order/document slices. Do not limit a joined input before the join if that can omit matches; preserve reversal/cancellation and QM links across pages.
- SAP research prioritizes official SAP Help Portal sources, with URL, title, version/scope and research date recorded. Distinguish general SAP HANA/CDS guidance from features verified in the S/4 + Oracle DB-link deployment.
- Read-only monitoring only. Do not clear plan caches, change workload settings, restart services, alter production configuration/secrets, deploy, or write production data. Production reads use the approved unified MES MCP oracle_mes_read_only_query path and exact authorized SQL/binds.
- Empty/error/timeout/partial output is not proof of no supply or SHORTAGE. Material Readiness remains UNVERIFIED until all evidence gates reconcile.

## Query-Test Evidence Gate — No False-Confidence Mocks (User Admin Rule — 2026-10-25)

This rule applies to every agent, sub-agent, task runner, SQL builder, connector, and test author working on MES MCP or Material Readiness.

1. **Prove the real query before mocking its result.** Before writing a mock-based test for a database query, establish that the actual SQL is correct using authoritative schema/column/type metadata and, where required, a permitted execution against the intended database/runtime. A mock returning hand-crafted rows, a string assertion, successful compilation, or an offline SQLite translation does not prove Oracle SQL correctness.
2. **If query correctness is unverified, do not add a mock test that implies the query is correct.** Record the exact unverified points and evidence needed. Do not invent column names, join keys, data types, or business semantics. Continue only with useful tests of independently verifiable non-query behavior, or stop and report the blocker.
3. **After the real SQL is verified, use mocks narrowly.** Mocks may test secondary control flow such as bind propagation, timeout/error handling, retry policy, page iteration, and result-status propagation. They must not replace the evidence that established SQL correctness.
4. **Tests must be independent and behavior-focused.** Prefer the smallest test that can detect a real regression. Use independent fixtures or an approved query/runtime where practical; assert meaningful results, completeness, ordering, uniqueness, and failure behavior rather than merely asserting SQL text or echoing the implementation's own expected output.
5. **Use mutation or counterexample checks where they add value.** Demonstrate that a plausible defect makes the test fail. Do not create elaborate test scaffolding, duplicate assertions, or tests with no clear protected behavior.
6. **State the proof boundary precisely.** SQLite or another substitute backend can validate only the SQL subset and semantics it actually shares; it does not establish Oracle-specific syntax, schema validity, DB-link behavior, or production data correctness. Unit tests, mock tests, offline integration tests, and live-query evidence must be labelled separately.
7. **Preserve production safety.** Live verification must remain within explicit user authorization and read-only access rules. The standing Material Readiness authorization covers bounded MR queries in its stated scope; do not require separate per-query approval for those queries. Never run outside-scope or unauthorized queries merely to satisfy a test, and never change production data/configuration to make a test pass.
8. **Review requirement.** Before marking query-related work complete, inspect the actual diff and report: (a) how SQL correctness was established, or why it remains unverified; (b) what behavior each test protects; and (c) what the tests do not prove. Do not claim correctness beyond captured evidence.
