"""Bounded research orchestration for MES MCP.

This module delegates execution to existing MES MCP connector functions. It
does not create database connections, invoke shell clients, or permit arbitrary
SQL. Metadata discovery is separate from business-row research.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable


class ResearchInputError(ValueError):
    """Raised when a research request falls outside the supported contract."""


def research_sap_metadata(
    object_name: str,
    *,
    after_column_id: int = 0,
    page_size: int = 250,
    timeout_ms: int = 60000,
    fetch_page: Callable[..., list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Read one bounded SAP DDIC metadata page via the unified MES MCP path."""
    if not isinstance(object_name, str) or not object_name.strip():
        raise ResearchInputError("object_name is required")
    if isinstance(after_column_id, bool) or not isinstance(after_column_id, int) or after_column_id < 0:
        raise ResearchInputError("after_column_id must be a non-negative integer")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= 300:
        raise ResearchInputError("page_size must be between 1 and 300")
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or not 5000 <= timeout_ms <= 60000:
        raise ResearchInputError("timeout_ms must be between 5000 and 60000")

    name = object_name.strip().upper()
    if fetch_page is None:
        from .connectors.sap_oracle import object_columns
        fetch_page = object_columns

    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        rows = fetch_page(
            object_name=name,
            timeout_ms=timeout_ms,
            after_column_id=after_column_id,
            page_size=page_size,
            metadata_source="ddic",
        )
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise TypeError("metadata connector returned an invalid page")
        ordered_ids = [row.get("COLUMN_ID", row.get("POSITION")) for row in rows]
        if any(isinstance(value, bool) or not isinstance(value, int) for value in ordered_ids):
            raise ValueError("metadata page lacks numeric COLUMN_ID/POSITION cursor values")
        if any(value <= after_column_id for value in ordered_ids):
            raise ValueError("metadata page did not advance beyond after_column_id")
        if ordered_ids != sorted(set(ordered_ids)):
            raise ValueError("metadata page cursor values are not strictly ascending")
    except Exception as exc:  # return scoped failure as evidence, not false absence
        return {
            "research_type": "sap_ddic_metadata",
            "object_name": name,
            "status": "UNVERIFIED",
            "checked_at": checked_at,
            "after_column_id": after_column_id,
            "page_size": page_size,
            "timeout_ms": timeout_ms,
            "columns": [],
            "returned": 0,
            "has_more": None,
            "next_after_column_id": None,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:500],
            "scope_complete": False,
            "note": "Metadata lookup failed; this does not prove the object or columns are absent.",
        }

    next_cursor = ordered_ids[-1] if ordered_ids else after_column_id
    has_more = len(rows) == page_size
    return {
        "research_type": "sap_ddic_metadata",
        "object_name": name,
        "status": "VERIFIED_PAGE" if rows else "INCONCLUSIVE_EMPTY_PAGE",
        "checked_at": checked_at,
        "execution_path": "MES MCP unified read-only query connector",
        "metadata_source": "SAP DDIC (DD03L/DD02L/DD02T/DD03T) via @S4",
        "after_column_id": after_column_id,
        "page_size": page_size,
        "timeout_ms": timeout_ms,
        "columns": rows,
        "returned": len(rows),
        "has_more": has_more,
        "next_after_column_id": next_cursor if has_more else None,
        "scope_complete": not has_more and bool(rows),
        "pagination": "Call again with next_after_column_id while has_more=true; each page is bounded.",
        "authorization_boundary": "Metadata approval does not authorize business-row queries; obtain separate statement-and-bind approval.",
        "note": "An empty metadata page is inconclusive and must not be treated as object absence.",
    }
