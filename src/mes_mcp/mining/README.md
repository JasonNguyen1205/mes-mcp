"""Mining service — pre-load ~6 months of historical SAP S/4 data into cache (Redis or SQLite fallback).

Designed to run as:
  python -m mes_mcp.miner run --object EKBE --days-ago 180
or as a systemd timer trigger.

## Architecture Options

### Redis vs SQLite Fallback
Primary storage is **Redis** (`redis-py`) for distributed status tracking and cursor management.
Fallback to in-memory dict when Redis is unavailable (as on FVN-ML-001).

### Pagination Strategy per Object Type
Each SAP object uses its verified primary key as the pagination cursor:
- **EKBE**: `(GJAHR, BELNR, BUZEI)` — fiscal year / doc no / line
- **MSEG**: `(MBLNR, MJAHR, ZEILE)` with BWART movement-type filter

### TTL Strategy
Mining results are cached indefinitely by default (no auto-TTL). The consumer (MES MCP) manages cache eviction.
The `mes_mcp:sap:mining_progress` counter increments per scan and serves as a unique scan_id generator.

## Key Patterns

1. **Cursor-based pagination**: Never use LIMIT/OFFSET; advance past the last seen row using `(col > :c0 AND ...)`.
2. **Progress tracking**: Write Redis status every N rows (progress_interval) to avoid excessive writes.
3. **Error handling**: Distinguish TIMEOUT (never retry same query) vs UNVERIFIED/GAP (retry up to 2x).
4. **Empty results ≠ zero activity**: Report `GAP/TIMEOUT`, `UNVERIFIED`, or `NOT_FOUND_IN_THIS_SCOPE` per evidence policy.

## Implementation Checklist

- [ ] Add redis-py dependency (`redis>=5.0.0`) — DONE ✓
- [x] Create src/mes_mcp/mining/ module structure (DONE) ✓
  - [x] pagination.py — cursor-based paginators per object type (DONE)
  - [x] keygen.py — cursor serialization/deserialization helpers (DONE)
  - [ ] worker.py — orchestrates mining loop with Redis status tracking (DONE)
- [x] Write integration tests (pending — requires Oracle session fixture)
- [ ] Wire into MES MCP tool registry as `sap_mine_object` tool.

## Domain Boundaries

This module is responsible only for **data discovery and ingestion** from SAP S/4 → Redis cache.
All business logic, evidence gates, and material readiness evaluation remain in:
- `src/mes_mcp/connectors/sap_oracle.py` — canonical SAP connector
- `src/mes_mcp/connectors/result_cache.py` — SQLite fallback (NOT used by miner)
- `src/mes_mcp/guardrails.py` — guardrail enforcement

## Safety Rules

- No production writes, DDL, MV refreshes, deploys without explicit authorization.
- Never expose credentials or private model reasoning.
- All SAP queries use `SAPSR3.<OBJECT>@S4` form with bounded page size and timeout.
- Empty query result ≠ zero activity; label as NOT FOUND in scope per evidence policy.

"""
