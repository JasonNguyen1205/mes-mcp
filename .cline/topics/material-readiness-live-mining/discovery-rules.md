# Discovery-Mode Query Rules for MR Issue 83835 (Live Mining Bounded Read-Only Queries)

## Scope

These rules govern bounded read-only queries against SAP S/4 via the Oracle DB link `S4` and MES tables in `TRACE` / `LINECONTROL`. They apply to any agent, worker task, SQL builder invocation, or research job operating on Material Readiness evidence.

## Mandatory Rules

### 1. Standing Authorization and Bounded SELECT/WITH Only

- In-scope, bounded, read-only Material Readiness discovery queries are covered by the user's standing authorization; do not request separate approval for each qualifying query.
- Queries outside the established MR scope, or any write, deployment, service/configuration change, or credential change, require separate explicit authorization.

- One statement per call — no chained queries, no subquery expansion into separate calls from the same scope.
- No DDL (CREATE/ALTER/DROP), no DML (INSERT/UPDATE/DELETE/TRUNCATE), no MV refresh.
- The query must pass through the unified `oracle_mes_read_only_query` tool; locate its current registration by tool name because source line numbers can change.

### 2. Mandatory @S4 Suffix for SAP Objects

- Every reference to an SAP table/view **must** use the `@S4` suffix, e.g., `SAPSR3.RESB@S4`, `SAPSR3.EKPO@S4`.
- Any query omitting `@S4` is a syntax and policy violation; reject before dispatch.

### 3. Narrow-Scope Predicates (Client / Plant / Order / Material / Date)

Always include at least one narrow filter:

| Filter | Example | Rationale |
|--------|---------|-----------|
| `MANDT = :c` | Client key | Prevents full-table scan on client-unaware tables |
| `WERKS = :p` | Plant code | Narrows stock/BOM to a single plant |
| `AUFNR IN (:orders)` | Production-order list | Limits row scope to known orders |
| `MATNR IN (:materials)` | Material list | Restricts BOM/stock/MATDOC to exact materials |
| `BUDAT BETWEEN :d1 AND :d2` | Posting-date range | Required for MATDOC, MKPF, etc. |

### 4. Deterministic Ordering + Stable-Key Pagination

When scanning a scope (not returning a single-row result):

- **Always** use `ORDER BY` with a fully deterministic composite key (unique on the result grain).
- Use stable-keyset pagination: query for `WHERE composite_key > (:last_cursor)` and sort ascending. For descending scans, invert both order direction and comparison operator so keys always advance forward.
- Persist cursor/checkpoint values between pages; do not reuse stale cursors after source errors or retries.

### 5. Progress / Exhaustion Metadata

Every result must carry:

```json
{
  "page_limit": <int>,              // page size used by the caller
  "page_may_be_incomplete": true,   // true if we may have more rows
  "keyset_pagination": {
    "order_by": "...",
    "cursor_field": "...",
    "next_cursor": null             // null = exhausted (or carry forward for next page)
  }
}
```

Never claim completeness from a full page, a `LIMIT`, or an empty/error result.

### 6. Resource Budgets

- **Default timeout**: 30 s (`DEFAULT_QUERY_TIMEOUT_MS`). Extended SAP reads may use up to 1800 s when latency justifies it; MES queries cap at 3600 s.
- Keep each response/page bounded (e.g., ≤ 500 rows). Iterate pages for wider scopes.
- Use bind variables (`binds`) wherever the tool accepts them — never interpolate untrusted strings into SQL text.

### 7. MERGE INTO / Upsert Only When Authorized

MERGE INTO, INSERT, or any write operation is **outside** discovery-mode scope. It requires separate explicit user authorization and must not be issued through `oracle_mes_read_only_query`. If a task needs upsert behavior, use the approved MCP write tools with proper approval gates.

## Evidence-Handling Rules

1. Empty rows / timeout / denied access → label as **GAP** or **UNVERIFIED**; never infer ZERO activity or SHORTAGE.
2. SAP metadata lookup failure (DDIC, catalog) → `UNVERIFIED`, not object absence. Do not retry the same failed metadata path without a different strategy.
3. IFS-named tables/views are fully excluded from all evidence and query plans (`99-ifs-exclusion.md`).
4. Material Readiness conclusions require validated denominator + all mandatory gates (demand, supply/GR+reversals, eligible stock, QM release, UOM, need-date). Missing gate = UNVERIFIED.

## Verification Checklist Before Execution

| Check | Status |
|-------|--------|
| SQL is SELECT/WITH only | □ |
| @S4 suffix on every SAP reference | □ |
| At least one narrow filter present | □ |
| Deterministic ORDER BY + keyset pagination (if scanning scope) | □ |
| Bind variables used for all variable values | □ |
| timeout_ms set and within policy limits | □ |
| limit set and bounded | □ |
| IFS-named objects excluded from query plan | □ |

## References

- Tool registration: `src/mes_mcp/tools/sap.py` (`oracle_mes_read_only_query_tool`; locate by symbol name)
- Guardrails: `src/mes_mcp/guardrails.py` (FORBIDDEN_TOOL_NAMES, ALLOWED_SCHEMAS, SQL validation)
- SAP metadata helpers: `sap_object_columns`, `mes_research_sap_metadata` — best-effort; failure ≠ absence
- Evidence policy: `rag/sap/SAP_MATERIALIZATION_EVIDENCE_POLICY.md`, `rag/mes/TRACEABILITY_EVIDENCE_POLICY.md`


## 2026-11-13 current user-specific execution override

- Use only the authenticated Local Cline workflow and exact registered local-cline__mes_read_only_query alias to reach the unified oracle_mes_read_only_query tool for live reads. Do not use direct Oracle clients, SQL*Plus, SAP clients, DB shells, legacy sap_query wrappers, or alternate transports.
- Do not bypass schema/object allowlists. If the exact approved path rejects an object, record the exact rejection and leave its schema/semantics UNVERIFIED. Do not broaden object searches or infer permission from another allowlist/catalog.
- SAP business objects require @S4, bind variables, narrow scope, SELECT/WITH only, deterministic order and bounded pages. Verify active DDIC fields/keys before business joins. Empty/error/truncated pages are not evidence of absence.
- DDIC3VI is the intended reference object; a prior rejection remains a blocker. The unrelated DDL3VI lookup is not evidence about DDIC3VI.
- MAST LOSVN and LOSBS are live-verified active QUAN(13,3) fields on 2026-11-13. Their field meanings are lower/upper lot-size bounds. The special meaning of a live 0.000/0.000 pair is not verified; do not reinterpret it as unlimited or bypass the BOM gate.
- MES staging/preparation/kanban/line fulfillment/MI discovery must follow the separately reviewed MES source-policy proposal. Do not use excluded material-issue views, COMPONENT_USED, or inferred part-number joins; do not mix MES execution signals into SAP plant readiness without an explicitly verified bridge contract.
- Preserve exact snapshot, durable checkpoints, current two-worker coordinator policy, dirty worktree, and all no-restart/no-write/no-deploy restrictions.
