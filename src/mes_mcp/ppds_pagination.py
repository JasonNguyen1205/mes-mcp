"""Schema-gated, bounded keyset paging for SAP PPDS history.

This module builds queries only; production reads still flow through
UnifiedMcpPageFetcher -> authenticated Local Cline MCP ->
oracle_mes_read_only_query. It never opens a database connection.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from .mining.worker import MinerWorker
from .mr_pagination import (
    DurablePaginationStore,
    UnifiedMcpPageFetcher,
    make_scope_id,
)

SOURCE = "SAPSR3.ZTB_PPDS_HISTORY@S4"
CURSOR_COLUMNS = ("CREATE_DATE", "CREATE_TIME", "ITEM")
DEFAULT_PAGE_SIZE = 25
DEFAULT_TIMEOUT_MS = 120_000
_IDENTIFIER = re.compile(r"^[A-Z][A-Z0-9_$#]{0,127}$")


def normalize_order_number(order_number: str) -> str:
    """Normalize a numeric SAP order number to its CHAR(12) representation."""
    value = str(order_number).strip()
    if not value or not value.isdigit() or len(value) > 12:
        raise ValueError("order_number must contain 1..12 decimal digits")
    return value.zfill(12)


def _normalize_columns(columns: Sequence[str]) -> tuple[str, ...]:
    if isinstance(columns, (str, bytes)) or not columns:
        raise ValueError("selected_columns must be a non-empty sequence of identifiers")
    normalized = tuple(str(column).strip().upper() for column in columns)
    if any(not _IDENTIFIER.fullmatch(column) for column in normalized):
        raise ValueError("selected_columns contains an invalid SQL identifier")
    if len(set(normalized)) != len(normalized):
        raise ValueError("selected_columns must not contain duplicates")
    required = {"MANDT", "ORDNO", *CURSOR_COLUMNS}
    missing = sorted(required - set(normalized))
    if missing:
        raise ValueError(f"selected_columns must include scope/cursor columns: {', '.join(missing)}")
    if "ORDERID" in normalized:
        raise ValueError("ORDERID is absent from the live metadata observation; use ORDID only if verified")
    return normalized


def build_ppds_history_page_query(
    *,
    selected_columns: Sequence[str],
    mandt: str,
    order_number: str,
    after_values: tuple[Any, ...] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build one SELECT page using strict lexicographic keyset continuation.

    ``selected_columns`` must come from the current live DDIC scan, not a
    workbook-only catalogue. ``after_values`` is (CREATE_DATE, CREATE_TIME, ITEM).
    The caller supplies the bounded row limit separately to the unified MCP tool.
    """
    columns = _normalize_columns(selected_columns)
    client = str(mandt).strip()
    if not re.fullmatch(r"\d{3}", client):
        raise ValueError("mandt must be a three-digit SAP client")
    order_no = normalize_order_number(order_number)
    binds: dict[str, Any] = {"mandt": client, "ordno": order_no}
    sql = (
        f"SELECT {', '.join(columns)} FROM {SOURCE} "
        "WHERE MANDT = :mandt AND ORDNO = :ordno"
    )
    if after_values is not None:
        if not isinstance(after_values, tuple) or len(after_values) != len(CURSOR_COLUMNS):
            raise ValueError("after_values must be a 3-value (CREATE_DATE, CREATE_TIME, ITEM) tuple")
        if any(value is None for value in after_values):
            raise ValueError("keyset cursor values must be non-null")
        date_value, time_value, item_value = after_values
        binds.update(
            after_create_date=date_value,
            after_create_time=time_value,
            after_item=item_value,
        )
        sql += (
            " AND (CREATE_DATE > :after_create_date"
            " OR (CREATE_DATE = :after_create_date AND CREATE_TIME > :after_create_time)"
            " OR (CREATE_DATE = :after_create_date AND CREATE_TIME = :after_create_time"
            " AND ITEM > :after_item))"
        )
    sql += " ORDER BY CREATE_DATE ASC, CREATE_TIME ASC, ITEM ASC"
    return sql, binds


def create_ppds_history_fetcher(
    *,
    tool_call: Any,
    mandt: str,
    order_number: str,
    selected_columns: Sequence[str],
    verified_columns: Sequence[str],
    schema_evidence_id: str,
    cursor_key_evidence_id: str,
    page_size: int = DEFAULT_PAGE_SIZE,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
) -> tuple[UnifiedMcpPageFetcher, str]:
    """Create the existing unified-MCP fetcher for one evidence-scoped order.

    The composite cursor is treated as an empirically validated scoped key, not
    asserted to be the table's global DDIC primary key. Callers must supply both
    the current live schema evidence ID and the exact-scope uniqueness evidence.
    """
    if not isinstance(schema_evidence_id, str) or not schema_evidence_id.strip():
        raise ValueError("schema_evidence_id must identify the current live DDIC evidence")
    if not isinstance(cursor_key_evidence_id, str) or not cursor_key_evidence_id.strip():
        raise ValueError("cursor_key_evidence_id must identify scoped cursor uniqueness evidence")
    columns = _normalize_columns(selected_columns)
    verified = {str(column).strip().upper() for column in verified_columns}
    missing = sorted(set(columns) - verified)
    if missing:
        raise ValueError(f"selected columns are not in verified live DDIC: {', '.join(missing)}")
    if not set(CURSOR_COLUMNS).issubset(verified):
        raise ValueError("all PPDS cursor columns must exist in verified live DDIC")
    client = str(mandt).strip()
    if not re.fullmatch(r"\d{3}", client):
        raise ValueError("mandt must be a three-digit SAP client")
    order_no = normalize_order_number(order_number)

    query_template = (
        f"SELECT {', '.join(columns)} FROM {SOURCE} "
        "WHERE MANDT=:mandt AND ORDNO=:ordno AND <strict-keyset-predicate> "
        "ORDER BY CREATE_DATE ASC, CREATE_TIME ASC, ITEM ASC"
    )
    base_binds = {"mandt": client, "ordno": order_no}
    scope_id = make_scope_id(
        source=SOURCE,
        query_template=query_template,
        base_binds=base_binds,
        cursor_columns=CURSOR_COLUMNS,
        schema_evidence_id=f"{schema_evidence_id}|{cursor_key_evidence_id}",
        cursor_directions=("ASC", "ASC", "ASC"),
    )

    def builder(after: tuple[Any, ...] | None, _size: int) -> tuple[str, Mapping[str, Any]]:
        return build_ppds_history_page_query(
            selected_columns=columns,
            mandt=client,
            order_number=order_no,
            after_values=after,
        )

    fetcher = UnifiedMcpPageFetcher(
        tool_call,
        builder,
        page_size=page_size,
        cursor_columns=CURSOR_COLUMNS,
        verified_columns=verified,
        schema_evidence_id=f"{schema_evidence_id}|{cursor_key_evidence_id}",
        cursor_directions=("ASC", "ASC", "ASC"),
        timeout_ms=timeout_ms,
    )
    return fetcher, scope_id


def run_ppds_history_scope(
    *,
    tool_call: Any,
    mandt: str,
    order_number: str,
    selected_columns: Sequence[str],
    verified_columns: Sequence[str],
    schema_evidence_id: str,
    cursor_key_evidence_id: str,
    checkpoint_path: str,
    scan_id: int,
    page_size: int = DEFAULT_PAGE_SIZE,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    es_client: Any | None = None,
) -> dict[str, Any]:
    """Run and durably checkpoint one PPDS order scope through MinerWorker."""
    fetcher, scope_id = create_ppds_history_fetcher(
        tool_call=tool_call,
        mandt=mandt,
        order_number=order_number,
        selected_columns=selected_columns,
        verified_columns=verified_columns,
        schema_evidence_id=schema_evidence_id,
        cursor_key_evidence_id=cursor_key_evidence_id,
        page_size=page_size,
        timeout_ms=timeout_ms,
    )
    store = DurablePaginationStore(checkpoint_path)
    return MinerWorker().run_scope(
        object_name="ZTB_PPDS_HISTORY",
        scan_id=scan_id,
        page_fetcher=fetcher,
        store=store,
        scope_id=scope_id,
        cursor_columns=CURSOR_COLUMNS,
        cursor_directions=("ASC", "ASC", "ASC"),
        page_size=page_size,
        es_client=es_client,
        index_scope_id=scope_id,
        progress_context={
            "source": SOURCE,
            "mandt": str(mandt).strip(),
            "ordno": normalize_order_number(order_number),
            "cursor_key_evidence_id": cursor_key_evidence_id,
        },
    )
