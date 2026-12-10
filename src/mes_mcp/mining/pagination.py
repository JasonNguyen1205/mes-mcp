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
