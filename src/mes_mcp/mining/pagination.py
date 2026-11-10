"""Pagination workers for SAP S/4 objects accessible via @S4 DB link."""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .status import MiningProgress

logger = logging.getLogger(__name__)


def _build_cursor_clause(cursor: Optional[Tuple[str, ...]]) -> str:
    """Build the WHERE clause for cursor-based pagination.

    Accepts a tuple of *values* (not column names).  Callers pair these with
    ``cursor_cols`` at call site to produce the full predicate set.
    """
    if not cursor:
        return ""
    clauses = []
    for idx, val in enumerate(cursor):
        op = ">" if idx == 0 else ">="
        clauses.append(f":c{idx} {op} :val{idx}")
    return " AND ".join(clauses)


def _estimate_row_count(object_name: str, date_filter: str, oracle_client: Any) -> int:
    """Lightweight COUNT(*) estimate for progress tracking."""
    sql = f"SELECT /*+ FIRST_ROWS(1000) */ COUNT(*) FROM SAPSR3.{object_name}@S4 WHERE {date_filter}"
    cursor = oracle_client.cursor()
    try:
        cursor.execute(sql, {"df": dt.date.today()})
        return int(cursor.fetchone()[0])
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.warning("Row count estimate failed for %s: %s", object_name, exc)
        return 0


def _mine_object(
    oracle_client: Any,
    redis_client: Any,
    status_key: str,
    object_name: str,
    date_filter: str,
    cursor_cols: Sequence[str],
    page_size: int = 1_000,
    progress_interval: int = 50,
) -> List[Dict[str, str]]:
    """Generic paginated scan of a SAPSR3 object.

    Returns the list of rows fetched during this call (not cumulative).
    """
    base_sql = f"SELECT {', '.join(cursor_cols)} FROM SAPSR3.{object_name}@S4 WHERE " + date_filter

    # Fetch one page at a time; cursor advances past the last seen row.
    all_rows: List[Dict[str, str]] = []
    rows_since_last_status: int = 0

    while True:
        sql = f"{base_sql} ORDER BY {', '.join(cursor_cols)}"
        params: Dict[str, Any] = {}
        cursor_key = redis_client.hget(status_key, "next_cursor")
        if cursor_key:
            # Decode JSON cursor and apply as bind vars.
            import json
            parts = json.loads(cursor_key)
            for idx, col in enumerate(cursor_cols):
                val = parts[idx]
                if val is not None:
                    params[f"c{idx}"] = val
                    sql += f" AND ({col} > :c{idx})"

        cursor = oracle_client.cursor()
        try:
            cursor.execute(sql, params)
            rows = [dict(zip(cursor_cols, row)) for row in cursor.fetchall()]
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.error("Page fetch failed for %s: %s", object_name, exc)
            break

        if not rows:
            redis_client.hdel(status_key, "next_cursor")
            break  # exhausted

        all_rows.extend(rows)

        # Update progress every N rows (avoids excessive Redis writes).
        rows_since_last_status += len(rows)
        if rows_since_last_status >= progress_interval:
            _update_progress(redis_client, status_key, object_name, len(all_rows))
            rows_since_last_status = 0

        redis_client.hset(status_key, "next_cursor", json.dumps([r[c] for c in cursor_cols]))

        # If page filled up, continue; otherwise done.
        if len(rows) < page_size:
            break  # no more data — partial last page means done

    _update_progress(redis_client, status_key, object_name, len(all_rows))
    return all_rows


def _mine_ekbe(
    oracle_client: Any,
    redis_client: Any,
    scan_id: int,
    date_from: dt.date,
) -> List[Dict[str, str]]:
    """Mine EKBE (accounting document items) over the given date window.

    Uses GJAHR/BELNR/BUZEI as cursor columns (fiscal year / doc no / line).
    """
    date_filter = "GJAHR >= :df AND BELNR IN (:belnr_range)"  # placeholder — see below
    status_key = f"mes_mcp:sap:mining:scan:{scan_id}"

    return _mine_object(
        oracle_client, redis_client, status_key,
        object_name="EKBE",
        date_filter=date_filter,
        cursor_cols=("GJAHR", "BELNR", "BUZEI"),
        page_size=2_000,  # EKBE rows are wide; larger pages to amortize overhead
    )


def _mine_mseg(
    oracle_client: Any,
    redis_client: Any,
    scan_id: int,
    date_from: dt.date,
) -> List[Dict[str, str]]:
    """Mine MSEG (material document items) over the given date window.

    Filters on BWART (movement type) for MR-relevant movements only.
    Uses MBLNR/MJAHR/ZEILE as cursor columns.
    """
    # Typical MR-relevant BWART values — verify against SAP T156T or material flow docs.
    bwart_in = ", ".join(f":bw{idx}" for idx in range(20))  # up to 20 movement types
    date_filter = f"MJAHR >= :df AND MBLNR IN (:belnr_range) AND BWART IN ({bwart_in})"

    return _mine_object(
        oracle_client, redis_client, status_key,
        object_name="MSEG",
        date_filter=date_filter,
        cursor_cols=("MBLNR", "MJAHR", "ZEILE"),
        page_size=5_000,  # MSEG rows are narrower; larger pages work well
    )


def _update_progress(redis_client: Any, status_key: str, object_name: str, total_rows: int) -> None:
    """Write progress snapshot."""
    redis_client.hset(status_key, "rows_fetched", str(total_rows))
