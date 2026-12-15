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


## 2026-12-15 snapshot and BOM validation review addendum

- A completed SQLite checkpoint is not proof that its corresponding Elasticsearch documents exist. For every completed-cache path, compare cached row count to checkpoint `rows_seen` and reindex cached rows in bounded batches before marking ES snapshot evidence restored.
- Apply the completed-cache reindex contract to every collector, including specialized date-window collectors such as `collect_matdoc_windows()`. The generic indexed-scope helper alone is insufficient. In snapshot-history mode, use snapshot-specific document IDs and do not prune another snapshot's documents.
- For AEOI, live DD03L verified 2026-12-15 confirms primary key MANDT+AENNR+AETYP+OBJKT; after fixed MANDT/AENNR, AETYP+OBJKT is a safe unique cursor. USOBJ is non-key. Its AEUSOBJ/AEOBJEKT CHAR(90) semantics do not expose a verified material/plant parser, so substring matching in USOBJ is still not exact plant validation.
- Do not treat substring matching inside a packed object-key field such as AEOI.USOBJ as exact plant validation. Discover the field's live DDIC/domain semantics and parse/compare the exact components; otherwise report the assignment as UNVERIFIED.
- Distinguish extraction completeness from business-validation completeness. A report may have every source scope complete and still remain PARTIAL/UNVERIFIED because a production-process semantic gate is unresolved.
- The 2026-12-15 two-order run is an acceptance snapshot, not canonical readiness knowledge. AEOI primary key/object key is verified, but production BOM-selection semantics remain unresolved; keep SAP RAG and consumer sync unchanged until that business gate is closed.


## 2026-12-15 immutable-index reconciliation results

- MATDOC completed-cache replay is now implemented and verified: preflight checks every SQLite window checkpoint and row count against report totals; replay runs with snapshot history enabled, bounded batches, and a deny-live-read guard. Acceptance evidence: 35 windows / 7,205 rows for order 1031364 and 125 windows / 2,553 rows for order 1031102; per-snapshot ES counts match.
- For Elasticsearch _count requests with a query body, use POST rather than GET. A GET request may ignore the body and produce misleading unfiltered counts; verify apparent cross-snapshot duplicates with POST _count and _search before recording or deleting anything.
- AEOI live DD03L primary key is MANDT+AENNR+AETYP+OBJKT; the exact query cursor after fixed MANDT/AENNR is AETYP+OBJKT. The code validates BOM-object assignment only; USOBJ remains opaque non-key metadata and must not be used to infer material/plant identity.

## 2026-12-15 — Production BOM status/effectivity discovery rules

1. Never infer production BOM exclusion from AENST text, T419T labels, T419S.AEFLG, or T419S.DTFLG alone. These are change-master status/maintenance metadata, not sufficient production-selection evidence.
2. For an order-scoped selection check, read the exact AFKO header and reconcile `PLNBEZ`, `GSTRP`, `STLNR`, `STLAL`, and `STLAN` to the order material/date and the AFPO → VERID → MKAL → MAST path.
3. Use the alternative-specific STAS node set to determine which STPO item nodes are selected. A raw STPO query count is not the selected item count; exclude superseded/unselected rows using the effective STAS selection and effective-date rules.
4. For each effective STPO material item (`IDNRK` present), require an exact RESB match on `AUFNR`, `WERKS`, `STLNR`, `STLAL`, `STLKN`, `STPOZ`, `AENNR`, `POSNR`, and normalized `MATNR`.
5. A RESB row with `XLOEK=X` is historical/deleted, not proof that the component was never selected. Retain it as historical production-order explosion evidence; report active vs historical state separately.
6. STPO document items with `POSTP=D` and no `IDNRK` do not require a material RESB reservation. Do not mark them as unmatched material components.
7. Clear `CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED` only when AFKO and RESB scopes are complete, the AFKO BOM assignment matches, and all effective material-bearing STPO items reconcile to RESB. Otherwise fail closed.
8. AEOI key remains `MANDT+AENNR+AETYP+OBJKT`; `USOBJ` is non-key internal-use metadata and must not be parsed as material/plant identity.
9. Evidence observed for client 500 / plant 6730 / orders 1031364 and 1031102 is order/BOM scoped. Do not generalize it to every custom AENST status or other plants without equivalent production-order evidence.


## 2026-12-15 — Safe CLI and isolated acceptance-run rules

- A mining runner CLI must parse/validate arguments before calling any side-effecting `main()` routine. `--help` must exit successfully without source queries, cache writes or Elasticsearch index operations; unknown arguments must fail with exit code 2 before entering the mining cycle. Keep explicit regression tests for both cases.
- For a foreground acceptance snapshot, use a new order-scoped SQLite cache and report directory separate from the long-lived worker checkpoint store. Never reuse or mutate an active/legacy checkpoint database simply because it exists. Record snapshot ID, order, client, plant, cache path, report path and process identity in the durable checkpoint.
- Snapshot-history ES writes must use the explicitly named immutable acceptance prefix and snapshot-aware IDs. Verify index identity and bulk result per page; do not prune/delete prior snapshot documents. A successful page bulk write is not proof of scope completion.
- Report completion requires a terminal runner result, exhausted source scopes, persisted JSON/Markdown outputs, zero unhandled source errors, validated business gates, and reconciliation of report counts with SQLite checkpoints and ES counts. A growing page counter or complete SQLite page checkpoint alone is only progress evidence.
- Keep the scheduled worker/timer disabled during a bounded foreground acceptance capture unless a separate policy review establishes all 11 pre-activation gates. Foreground acceptance execution is not worker activation and does not authorize canonical RAG promotion.
