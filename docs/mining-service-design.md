# SAP S/4HANA Data Mining Service — Design

**Status:** Draft  

> **Activation status (2026-10-29):** The two legacy QM evidence calls now alias the already-paginated QAMB/QAVE scopes, eliminating specialized source-tool dispatch from the runner. All source reads use the authenticated `oracle_mes_read_only_query` adapter with bounded keyset scopes. `RUNNER_UNIFIED_QUERY_ONLY` is enabled in code, but the hourly timer remains disabled until the real Local Cline dispatch and one bounded ingestion cycle are independently verified. No live ingestion cycle has been verified; Material Readiness remains UNVERIFIED.

> **Activation warning (2026-10-28):** This document began as a legacy design sketch. Its old sample SQL, direct `oracle_client` pseudocode, client-800 example, unbounded `fetchall()` patterns, and live-query fallback language are not an executable contract and must not be used to run production mining. The controlling contract is `docs/MATERIAL_READINESS_MINING_ES_WORKSPACE_CONTRACT.md`: live source reads must use the authorized `oracle_mes_read_only_query` path, with verified columns, client 500 / approved plant scope, bounded pages, stable lexicographic keyset cursors, explicit timeout/error/completeness state, and no fallback that turns a missing/stale index into an implicit live SAP query. `MinerWorker` is currently unsafe and must remain blocked until repaired and independently reviewed.

**Created:** 2026-10-??  
**Owner:** MES MCP team  
**Scope:** Mine ~6 months of historical SAP data into Redis for downstream Material Readiness and intelligence queries.

---

## 1. Problem Statement

Direct Oracle `@S4` reads against large SAP tables (EKBE, MSEG, MKPF, VBAK, etc.) hang indefinitely without exceptions or timeout — normal SAP HANA behavior for queries > 1 hour. The existing `result_cache.py` handles local SQLite caching of bounded query results but does not solve the **pre-loading** problem: large historical datasets must be fetched incrementally and stored somewhere durable before downstream consumers can use them efficiently.

## 2. Solution Overview

A **mining service** (`mes_mcp/tools/miner.py`) that runs as a periodic background worker, paginating SAP S/4 tables via the existing `oracle_mes_read_only_query` path and persisting results into Redis (or a fallback local store). Downstream consumers query Redis directly for pre-mined data; if keys are stale or missing they fall back to live queries.

### Design options evaluated

| Option | Pros | Cons |
|--------|------|------|
| **A: Redis-backed miner** (recommended) | Fast reads, TTL eviction, shared across workers, standard pattern | Requires Redis running on FVN-ML-001 |
| B: SQLite-only miner | No external dependency, simple | Slower concurrent access, no native TTL |
| C: Celery + Redis | Mature distributed task queue | Adds heavy infra; overkill for bounded reads |

**Decision:** Option A — Redis-backed miner. If Redis is unavailable on the target machine, the miner falls back to SQLite (same path as `result_cache.py`). This matches the existing fail-open pattern in `result_cache.py`.

## 3. Architecture

```
┌─────────────┐      ┌──────────────────┐     ┌──────────┐
│ MES MCP CLI │─────▶│ Miner Worker     │────▶│ Redis    │
│ (scheduled) │  or  │ (periodic cron   │     │ (cache)  │
└─────────────┘      │  systemd timer)  │     └──────────┘
                       │                  │          │
                       │  oracle_mes_     │          │
                       │  read_only_query │         │
                       ▼                  │          ▼
               ┌──────────────┐    ┌─────────────┐  ┌──────────┐
               │ Oracle DB    │    │ SQLite      │  │ Downstream│
               │ link @S4     │    │ fallback    │  │ consumers│
               └──────────────┘    └─────────────┘  └──────────┘
```

### Mining targets (priority order)

1. **EKBE** — Purchase-order history (GR/IR movements, confirmations). ~6 months = millions of rows.
2. **MSEG/MKPF** — Material documents + headers for stock/GR tracking.
3. **EKKO/EKPO/EBAN** — PO header/po item open requirements.
4. **VBAK/VBAP/VBEP** — Sales orders (if needed for downstream).
5. **ACDOCA** — Financial postings (largest table; scope carefully by date/plant).

## 4. Redis Key Design

### Topology

```
mes_mcp:sap:EKBE:{object_type}:{date_from}-{date_to}:page:{n}
mes_mcp:sap:MSEG:latest:scan_id:{id}
mes_mcp:sap:mining_status:{object_name}   → status JSON
mes_mcp:sap:mining_progress                → scan_id counter (INCR)
```

### Key schema (`RedisKey` Pydantic model)

| Field | Type | Description |
|-------|------|-------------|
| `prefix` | str | `"mes_mcp:sap"` |
| `object_name` | str | Upper-case SAP table name (e.g. `EKBE`) |
| `segment_id` | str | Logical partition key — material/plant/date range or `latest` |
| `page_seq` | int | Page number within segment (0-based) |
| `scan_id` | int | Atomic counter for scan-level tracking |

### TTL strategy

| Object type | TTL | Rationale |
|-------------|-----|-----------|
| EKBE, MSEG, MKPF (high-churn history) | 24h | Refreshed daily; stale data worse than no data |
| EKKO, EKPO, EBAN (open documents) | 1h | High frequency queries, low staleness tolerance |
| VBAK, VBAP (sales orders) | 6h | Moderate churn |
| ACDOCA (financials) | 7d | Low query frequency; expensive to re-fetch |

### Serialization format per page row

```json
{
  "object": "EKBE",
  "scan_id": 42,
  "page_seq": 3,
  "date_from": "2026-01-01",
  "date_to": "2026-07-01",
  "rows": [
    {"BELNR": "...", "GJAHR": "...", ...},
    ...
  ],
  "row_count": 500,
  "fetched_at_ms": 1730000000000,
  "next_cursor_belnr": null
}
```

## 5. Worker Design

### Entry point: `mes_mcp/miner.py`

A CLI entry point (`python -m mes_mcp.miner run --object EKBE --days-ago 180`) or systemd timer trigger.

### Mining loop (per object)

```python
def mine_object(object_name, days_ago=180):
    """Paginate a large SAP table over the given date range."""
    scan_id = redis.incr("mes_mcp:sap:mining_progress")
    start_date = datetime.date.today() - timedelta(days=days_ago)
    
    # Phase 1: discover approximate row count via bounded COUNT query
    total_estimated = estimate_row_count(object_name, date_filter(start_date))
    
    if object_name in ("EKBE",):
        _mine_eike(oracle_client, redis_client, scan_id, start_date, target=total_estimated)
    elif object_name == "MSEG":
        _mine_mseg(oracle_client, redis_client, scan_id, start_date)
    # ... etc.
    
    return {"scan_id": scan_id, "pages_stored": n_pages, "rows_fetched": total_rows}
```

### Keyset pagination strategy (per object type)

#### EKBE — Purchase Order History

**Challenge:** No natural monotonic sort key that avoids duplicates in SAP HANA.

**Strategy:** Sort by `(BELNR ASC, GJAHR ASC, BUZEI ASC)` — these are the primary key of EKBE. Use deterministic cursor: `WHERE (GJAHR > :last_gjahr) OR (GJAHR = :last_gjahr AND BELNR > :last_belnr) ...`

```sql
SELECT * FROM SAPSR3.EKBE@S4
WHERE BUDAT >= DATE_SUB(CURRENT_DATE, INTERVAL 180 DAY)
ORDER BY GJAHR ASC, BELNR ASC, BUZEI ASC
FETCH FIRST 500 ROWS ONLY
```

#### MSEG — Material Document Segments

**Strategy:** Sort by `(MBLNR ASC, MJAHR ASC, ZEILE ASC)` — primary key. Use same cursor pattern as EKBE.

```sql
SELECT * FROM SAPSR3.MSEG@S4
WHERE BWART IN ('101', '102', '105')  -- inbound/outbound/movement types
AND BUDAT >= DATE_SUB(CURRENT_DATE, INTERVAL 180 DAY)
ORDER BY MJAHR ASC, MBLNR ASC, ZEILE ASC
FETCH FIRST 500 ROWS ONLY
```

#### ACDOCA — Financial Document Items (largest table)

**Strategy:** Partition by `GJAH` (fiscal year) + `MONITOR` (month), then paginate within each partition. Each partition is a bounded scope with known row count.

### Page size and timeout configuration

| Object | page_size | timeout_ms | Rationale |
|--------|-----------|------------|-----------|
| EKBE, MSEG | 500 | 60_000 | Moderate complexity joins; ~10s typical |
| ACDOCA (partitioned) | 200 | 300_000 | Large rows, potential index scans |
| EKKO/EKPO | 500 | 30_000 | Small tables, fast queries |

### Progress tracking per scan

Redis key `mes_mcp:sap:mining_status:{object_name}:{scan_id}` stores:

```json
{
  "status": "in_progress",  // pending | in_progress | completed | failed
  "started_at_ms": ...,
  "pages_stored": 0,
  "rows_fetched": 0,
  "last_error": null,
  "object": "EKBE",
  "date_from": "2026-04-15",
  "date_to": "2026-10-15"
}
```

## 6. Error Handling and Resilience

### SAP @S4 hang behavior (Admin Rule)

Oracle `@S4` queries **never** raise an exception — they hang indefinitely. The existing result cache already handles this via timeout_ms, but the miner must also:

1. **Observe active query state**: If timeout_ms expires with no rows returned → record `TIMEOUT`, do NOT retry (same query will hang again).
2. **Retry policy for empty pages**: Retry up to 2 times on `UNVERIFIED` or `GAP`; never retry on confirmed `TIMEOUT`.
3. **Distinguish MCP init stall from Oracle execution timeout**: The result_cache already does this; the miner inherits that logic.

### Per-scan failure modes

| Failure | Action | Redis status update |
|---------|--------|---------------------|
| Query timeout (no rows) | Mark scan `FAILED`, log exact SQL, do NOT retry same query | Update `mining_status` with error details |
| Empty page (no rows returned but no error) | Incremental retry up to 2x; if still empty → stop pagination | Mark partial completion |
| Unsupported bind type detected by result_cache | Bypass cache for that query, log warning | Continue next page without caching |
| Redis connection loss | Fall back to SQLite store (same as result_cache bypass) | Update `mining_status` with fallback note |

### Idempotency

Each scan writes a unique `scan_id`. Re-running the same object/date range generates a new `scan_id` — old data is NOT deleted automatically (TTL handles expiration). This allows:
- Safe re-mining without data loss.
- Downstream consumers to pick up fresh scans via TTL or explicit key lookup.

## 7. Configuration (AppSettings additions)

```python
@dataclass(slots=True, frozen=True)
class AppSettings(AppSettings):
    # ...existing fields...
    
    # Mining service configuration
    miner_enabled: bool = False
    miner_default_days_ago: int = 180
    miner_page_size_limit: int = 500
    miner_object_timeout_ms_map: dict[str, int] | None = None  # per-object overrides
    miner_redis_url: str | None = None  # e.g. "redis://localhost:6379/2"
    miner_fallback_sqlite_path: str = ""  # empty → use default ~/.cache/mes-mcp/miner.db
```

Environment variables (prefix `MES_MCP_MINER_*`):

| Variable | Default | Description |
|----------|---------|-------------|
| `MES_MCP_MINER_ENABLED` | `false` | Enable miner service |
| `MES_MCP_MINER_DEFAULT_DAYS_AGO` | `180` | Default date range for mining |
| `MES_MCP_MINER_PAGE_SIZE_LIMIT` | `500` | Max rows per page |
| `MES_MCP_MINER_REDIS_URL` | (none) | Redis connection string; if unset, falls back to SQLite |
| `MES_MCP_MINER_FALLBACK_SQLITE_PATH` | `~/.cache/mes-mcp/miner.db` | Fallback store path |

## 8. File Structure

```
src/mes_mcp/
├── tools/
│   └── miner.py          # Miner tool + CLI entry point
├── mining/
│   ├── __init__.py       # Public API: mine_object(), list_scans()
│   ├── worker.py         # Core pagination logic per object type
│   ├── keygen.py         # RedisKey model, TTL policy, key generation
│   ├── pagination.py     # Keyset pagination helpers (cursor gen/parse)
│   └── status.py         # Scan status management (Redis → JSON mapping)
├── config.py             # AppSettings additions (miner_*)
├── connectors/
│   └── result_cache.py   # Existing — miner uses this for @S4 reads
```

## 9. Downstream Consumer API

### Query pre-mined data (primary path)

```python
# Check Redis first
key = f"mes_mcp:sap:{object_name}:latest:scan_id:{current_scan_id}"
rows = redis_client.get(key)
if rows is not None:
    return deserialize(rows)  # served from cache

# Fallback: live query via result_cache
result = read_only_query(sql=f"... SELECT ... FROM SAPSR3.{object_name}@S4 ...", ...)
```

### List active scans

```python
for key in redis_client.scan_iter("mes_mcp:sap:mining_status:*"):
    status = json.loads(redis_client.get(key))
    yield status
```

## 10. Deployment Notes

### Prerequisites (FVN-ML-001)

Redis must be installed and running:

```bash
# Install Redis on FVN-ML-001
sudo apt install redis-server
redis-cli ping  # should return PONG

# Configure as systemd service (if not already)
sudo systemctl enable --now redis-server
```

### Alternative: use AnythingLLM Redis instance

If standalone Redis is undesirable, the miner can connect to the existing AnythingLLM Redis via its internal network address (requires verifying the host/port from the docker-compose config).

## 11. Testing Strategy

### Unit tests (`tests/test_mining/`)

| Test | What it verifies |
|------|------------------|
| `test_keygen_ttls` | TTL policy per object type returns correct expiry |
| `test_pagination_cursor_equality` | Cursor generated from page n == cursor parsed for page n+1 |
| `test_scan_status_serialization` | Round-trip status JSON serialization/deserialization |
| `test_redis_fallback_sqlite` | Miner falls back to SQLite when Redis is unavailable |

### Integration tests (mocked)

| Test | What it verifies |
|------|------------------|
| `test_mine_eike_full_range` | Simulated 6-month EKBE scan completes with correct page count |
| `test_keyset_pagination_no_duplicates` | Verified keyset pagination produces unique rows across pages |
| `test_scan_failure_recovery` | Failed scan can be resumed from checkpoint |

### Regression tests (existing pattern)

Follow the existing approach in `tests/test_mes_rag_search.py`: verify that skill loading, scope tracking, and evidence gates work correctly for mining operations.

## 12. Known Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Redis unavailable on FVN-ML-001 (confirmed) | Mining fails silently | Miner falls back to SQLite; log warning at startup |
| EKBE pagination produces duplicates/holes | Data integrity violation | Use verified primary key `(GJAHR, BELNR, BUZEI)` with strict cursor operators |
| ACDOCA partition scan exceeds 3,600s per page | Long-running queries block worker | Enforce hard timeout per page; split into smaller partitions if needed |
| Redis memory exhaustion from unbounded keys | Service degradation | TTL on all data keys; periodic cleanup of old scan_id entries >7d |

## 13. Future Extensions (out of scope for v1)

- **Incremental mining**: Track `max(BUDAT)` per scan, only mine rows newer than last checkpoint.
- **Distributed workers**: Celery or similar if multiple FVN-ML-001 instances need coordinated mining.
- **Material Readiness integration**: Pre-computed readiness indicators from mined EKBE/MSEG data (separate service).
- **SAP query scheduling UI**: Web interface to trigger/monitor scans (out of scope for MES MCP tool library).


## 10. Expanded Material Readiness stream roadmap (2026-10-28)

The initial AFPO/AFKO/AUFK index set is insufficient for Material Readiness. Add independent, bounded streams in this order after the unified read-only adapter and per-object cursor contracts are verified:

| Priority | Stream group | Objects | Evidence gained | Required grain / key considerations |
|---|---|---|---|---|
| P0 | Production component demand | RESB | Material requirement, need date, withdrawn qty, reservation and PR/PO refs | MANDT + RSNUM + RSPOS + RSART; scope by client, plant, order and need-date range |
| P0 | Material/plant/stock | MARA, MARC, MARD, MCHB, MSKU, MSLB | Base UoM, procurement settings, SLoc/batch/special-stock quantities | Material/plant/SLoc/batch/special-stock grain; do not sum unlike UoM or stock categories |
| P0 | Procurement | EBAN, EKKO, EKPO, EKET, EKES | PR → PO item → schedule/confirmation and expected dates | PR item, PO item, schedule line and confirmation identity stay separate |
| P0 | Material document lifecycle | MATDOC (or verified supported equivalent), EKBE | GR, reversal, consumption, invoice/history lifecycle | Exact composite document key; bounded date/plant partitions; include reversals and movement semantics |
| P1 | Quality | QALS, QAVE, QAMB | Inspection lots, usage decisions, receipt/document linkage | Link receipt/batch/material/plant to lot and UD; raw category/status codes do not prove release |
| P1 | BOM/effectivity | MAST, STKO, STPO, STAS | BOM alternatives, components, validity/change-number selection | Do not publish effective component demand until application-equivalent BOM selection is validated |
| P2 | MES line-side | approved staging/kanban/MI/line fulfillment sources | Preparation, transfer and actual line receipt | Only after the order identity bridge is verified and source is permitted by current Admin Rules |

Every stream must have a checked-in source contract: verified columns, source client and scope, partition filter, deterministic lexicographic composite cursor, page size cap, query timeout, source query fingerprint, cursor/page/exhaustion metadata, idempotent document ID, indexed count, latest successful source timestamp, and structured failure status. Empty/error/truncated results must never be treated as source absence. Keep the index inventory tool available for monitoring, but do not treat inventory as an ingestion mechanism.

**Current state:** only AFPO (1,500 rows), AFKO (700), and AUFK (2,781) are indexed in `mes-sap-mining-*`; one scan ID per object, client 500, last indexed 2026-10-27 UTC. Cross-index join coverage is inconsistent (AFKO∩AUFK=0). The SAP ingestion worker remains blocked until its unsafe pagination/client/error handling is repaired and routed through `oracle_mes_read_only_query`.
