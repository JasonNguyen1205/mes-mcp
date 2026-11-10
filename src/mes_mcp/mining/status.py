"""Mining service: pre-load ~6 months of historical SAP S/4 data into cache (Redis or SQLite fallback)."""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, List, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MiningProgress:
    """Immutable progress snapshot for one scan_id."""
    object_name: str
    scan_id: int
    date_from: str  # ISO-8601 YYYY-MM-DD
    date_to: Optional[str] = None
    page_seq: int = 0
    rows_fetched: int = 0
    total_estimated: Optional[int] = None
    completed: bool = False


@dataclass(frozen=True)
class MiningStatus:
    """Full status returned by the mining client."""
    scan_id: int
    object_name: str
    progress: List[MiningProgress]  # current page + prior pages in order
    started_at_ms: int
    finished_at_ms: Optional[int] = None


@dataclass(frozen=True)
class MiningScanID:
    """Opaque handle returned when a scan is created."""
    id: int
