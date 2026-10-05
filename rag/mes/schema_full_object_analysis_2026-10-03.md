# Full TRACE + LINECONTROL object/dependency analysis — 2026-10-03

## Scope

- 1,421 visible non-APEX `ALL_OBJECTS` rows (1,290 distinct owner/name identities; 131 additional type rows) across TRACE (1346) and LINECONTROL (75).
- 2,740 direct dependency edges; 1,135 cross-owner edges.
- Logical data objects (TABLE, VIEW, MATERIALIZED VIEW): 312 distinct owner/name identities represented by 332 dictionary rows; 20 MVs also appear as TABLE rows. The 231-object profile covers distinct tables/materialized views; 81 distinct views are documented separately.
- APEX/WWV/FLOWS objects excluded. The single CREDENTIAL object name is redacted in the inventory.

## Object type counts

| Owner | Object type | Count |
|---|---|---:|
| LINECONTROL | FUNCTION | 1 |
| LINECONTROL | INDEX | 12 |
| LINECONTROL | MATERIALIZED VIEW | 1 |
| LINECONTROL | PACKAGE | 5 |
| LINECONTROL | PACKAGE BODY | 5 |
| LINECONTROL | PROCEDURE | 3 |
| LINECONTROL | SEQUENCE | 10 |
| LINECONTROL | TABLE | 13 |
| LINECONTROL | TRIGGER | 9 |
| LINECONTROL | VIEW | 16 |
| TRACE | CREDENTIAL | 1 |
| TRACE | FUNCTION | 31 |
| TRACE | INDEX | 311 |
| TRACE | JOB | 24 |
| TRACE | LOB | 52 |
| TRACE | MATERIALIZED VIEW | 19 |
| TRACE | PACKAGE | 104 |
| TRACE | PACKAGE BODY | 104 |
| TRACE | PROCEDURE | 129 |
| TRACE | SCHEDULE | 12 |
| TRACE | SEQUENCE | 142 |
| TRACE | TABLE | 218 |
| TRACE | TRIGGER | 128 |
| TRACE | TYPE | 6 |
| TRACE | VIEW | 65 |

## Interpretation

- `ALL_DEPENDENCIES` captures compile-time object dependencies for views, packages, procedures, functions, triggers and related objects. It does not establish row-level join keys or foreign keys.
- Cross-owner edges include system/public dependencies and external schemas; they are not all business relationships.
- The complete machine-readable graph is `schema_full_object_dependency_inventory_2026-10-03.json`; a type-aware Graphviz source is `schema_full_dependency_graph_2026-10-03.dot`.
- The readable logical-data-object graph (312 distinct names; 332 dictionary rows) is `schema_dependency_graph_2026-10-03.svg`.
- The inventory is limited to objects visible through `ALL_OBJECTS` for these schema owners and current account privileges.
