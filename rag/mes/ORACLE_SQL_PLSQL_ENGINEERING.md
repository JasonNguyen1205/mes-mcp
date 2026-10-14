# Oracle SQL, PL/SQL and Schema Engineering Knowledge

Status: curated engineering guidance; live object existence, relationships and current performance must be verified through the unified MES MCP.

## Source-of-truth and safety

- Use the unified MES MCP read-only Oracle tools for database evidence. Do not connect directly to Oracle/SAP from the chatbot or bypass MCP policy.
- Local MES owners of interest include `TRACE` and `LINECONTROL`. SAP objects are reached through the approved `S4` database link, commonly using the `SAPSR3` owner.
- Schema names and physical object names are clues, not proof of business semantics. Validate metadata, DDL, source code, sample overlap and multiple live cases.
- Read-only discovery is the default. Never run DML, DDL, PL/SQL blocks, refreshes, optimizer-statistics changes, or mutating procedures on production through a learning workflow.
- Bind sensitive values; never place credentials, tokens, or unrestricted production rows in RAG or evaluation logs.

## Schema discovery workflow

1. Discover owner/object/type from dictionary metadata.
2. Inspect columns, data types, nullability, comments, constraints, indexes, partitions and grants.
3. Inspect view/materialized-view definitions, refresh/validity metadata, dependencies and program source when available.
4. Determine row grain and business key before joining.
5. Test candidate relationships with bounded, pseudonymized samples and overlap checks; a matching column name is not a verified foreign key.
6. Record the evidence source, observation time, environment, scope, limitations and confidence.
7. Keep unresolved relationships as candidates; promote to canonical knowledge only after review and cross-case validation.

Catalog coverage should include tables, views, materialized views, columns, constraints, indexes, synonyms, sequences, database links, triggers, procedures, functions, packages, dependencies, comments, privileges, object status and schema drift.

## Correct Oracle SQL patterns

- Prefer explicit column lists over `SELECT *` for stable production-facing queries.
- Use bind variables for values; allow-list identifiers because object names cannot be bound as ordinary values.
- Bound exploratory results with a deterministic `ORDER BY` and a row limit. A sample is not a complete count.
- Define the grain of every subquery before joining. Aggregate each one-to-many side before joining when necessary to prevent fan-out.
- Use explicit join conditions and preserve unmatched rows when required. Validate whether an inner join silently drops demand, orders or history.
- Use deterministic latest-row patterns, e.g. `ROW_NUMBER() OVER (PARTITION BY key ORDER BY event_time DESC, stable_tiebreaker DESC)`; a timestamp alone may not break ties.
- Treat `NULL` as unknown, not zero. `COUNT(column)` excludes nulls while `COUNT(*)` counts rows. Missing query results do not prove no business activity.
- Use half-open time windows where appropriate: `event_time >= :start_time AND event_time < :end_time`. Confirm the column datatype and timezone semantics.
- Avoid implicit conversions. Align join-key datatypes and use typed bind variables.
- Use `EXISTS` for existence checks when row multiplication is not intended; choose joins versus subqueries based on semantics and measured plans, not folklore.
- Keep status history, current-state projections, reversals, cancellations and rework as separate concepts unless verified business rules define their relationship.

## PL/SQL comprehension

Review declarations, records, `%TYPE`/`%ROWTYPE`, cursors, exceptions, procedures, functions, packages, triggers, collections, `BULK COLLECT`, `FORALL`, dynamic SQL and transaction boundaries.

For a program investigation:
1. Find the source and object status using approved metadata/program inventory tools.
2. Trace callers, dependencies, triggers and referenced tables/views.
3. Identify input validation, bind usage, commit/rollback behavior and exception propagation.
4. Distinguish compile-time validity, runtime success and business correctness.
5. Verify effects in a non-production environment. Do not execute a mutating program in production to learn its behavior.

Dynamic SQL must use bind variables for data values and strict allow-lists for identifiers. Never concatenate untrusted values into executable SQL.

## Query optimization workflow

1. Capture exact SQL, binds (redacted), scope, row count and expected semantics.
2. Obtain an execution plan using an approved non-mutating method; actual cursor statistics are stronger evidence than estimates alone.
3. Inspect access paths, join order/method, estimated cardinality, predicate selectivity, partition pruning, sorts, spills and expensive operations.
4. Compare estimates to actual row counts when available; investigate stale statistics, skew, histograms and bind-sensitive behavior.
5. Review index usefulness in the context of selectivity, column order, workload and write cost. Never prescribe an index from query text alone.
6. Look for non-sargable predicates, unnecessary functions/casts on filtered columns, repeated correlated work, oversized projections and avoidable sorting.
7. Compare before/after elapsed time, CPU, logical/physical reads, plan, result equivalence and workload conditions.
8. Record uncertainty and rollback considerations. Do not claim success based only on `EXPLAIN PLAN`.

## PL/SQL and query knowledge evaluation

A proposed answer/query should be checked for:
- Correct schema/object/source routing and evidence provenance.
- Explicit row grain, join keys, null handling, date boundaries and deterministic ordering.
- Read-only compliance and use of binds.
- Correct handling of empty results, duplicates, reversals, history and incomplete source coverage.
- Execution-plan evidence and before/after metrics for optimization claims.
- Clear separation of verified facts, inference and unresolved hypotheses.

## Self-learning policy

Operational evaluation and user feedback create review candidates, not trusted rules. Each candidate must have provenance and be independently validated. Do not automatically promote a single answer, user rating, query failure or one production case into curated RAG. Require multiple representative cases or authoritative metadata, regression tests, human approval and retrieval verification. Store only minimized, sanitized diagnostics; never store raw credentials or unrestricted production rows.
