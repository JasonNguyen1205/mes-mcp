"""Key generation helpers for SAP S/4 mining — cursor keys, date filters, and object-specific config."""

from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)


# Cursor columns per object: (primary_key_cols, filter_date_col)
_OBJECT_CONFIG: Dict[str, Any] = {
    "EKBE": {"cursor": ("GJAHR", "BELNR", "BUZEI"), "date_col": "BUDAT"},
    "MSEG": {"cursor": ("MBLNR", "MJAHR", "ZEILE"), "date_col": "BDAT1"},
    # Master data — no date filter (use cursor-based pagination only).
    "MARA": {"cursor": ("MATNR",), "date_col": None},  # Material master.
    "MAKT": {"cursor": ("MATNR", "SPRAS"), "date_col": None},  # Material descriptions.
    "EKKO": {"cursor": ("EBELN",), "date_col": "BEDAT"},  # Purchasing document header.
    "EKPO": {"cursor": ("EBELN", "EBELP"), "date_col": "BEDAT"},  # Purchasing document item.
}


def get_cursor_cols(object_name: str) -> Sequence[str]:
    """Return the cursor columns for a given SAP object."""
    cfg = _OBJECT_CONFIG.get(object_name, {})
    return tuple(cfg["cursor"]) if cfg else ("ROWID",)  # fallback to ROWID-based pagination


def get_date_filter(date_col: Optional[str], date_from: dt.date, date_to: Optional[dt.date]) -> str:
    """Build a parameterized date filter string for SAP @S4 queries."""
    if not date_col:
        return "1=1"  # no date constraint

    parts = []
    params: Dict[str, Any] = {"df": date_from}
    if date_to:
        parts.append(f"{date_col} >= :df AND {date_col} < :dt")
        params["dt"] = date_to + dt.timedelta(days=1)
    else:
        parts.append(f"{date_col} >= :df")

    return " AND ".join(parts), params


def build_object_scan_key(scan_id: int, object_name: str) -> str:
    """Redis key for a specific scan of an object."""
    return f"mes_mcp:sap:mining:scan:{scan_id}"


def serialize_cursor(cursor: Sequence[Any]) -> str:
    """Serialize cursor tuple to JSON string for Redis storage."""
    return json.dumps([str(v) if v is not None else "NULL" for v in cursor])


def deserialize_cursor(json_str: Optional[str]) -> Optional[tuple]:
    """Deserialize cursor from Redis into a Python tuple."""
    if not json_str or json_str == "null":
        return None

    parts = json.loads(json_str)
    cleaned: list[Any] = []
    for p in parts:
        if isinstance(p, str) and p.upper() == "NULL":
            cleaned.append(None)
        else:
            cleaned.append(p)
    return tuple(cleaned)


def get_object_config(object_name: str) -> Any | None:
    """Return configuration dict for an object or None."""
    return _OBJECT_CONFIG.get(object_name, None)


# Expose config for worker tests to use directly.
_get_object_config = lambda name: _OBJECT_CONFIG.get(name)  # noqa: E731 — internal helper
