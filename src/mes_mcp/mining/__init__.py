"""Mining tool entry points.

The legacy entry point is intentionally fail-closed. Source ingestion must be
orchestrated by the unified MES MCP query tool and a verified page-fetcher
contract; this module must never open a SAP/Oracle connection itself.
"""
from __future__ import annotations

import logging
from typing import Any

from ..config import AppSettings  # noqa: F401
from .worker import MinerWorker

logger = logging.getLogger(__name__)


def _get_redis_client(settings: AppSettings) -> Any | None:
    """Create an optional Redis client for non-production status integrations."""
    try:
        import redis
    except ImportError:
        logger.warning("redis-py not installed; Redis status integration unavailable")
        return None

    host = getattr(settings, "MES_MCP_REDIS_HOST", "127.0.0.1")
    port = int(getattr(settings, "MES_MCP_REDIS_PORT", 6379))
    db = int(getattr(settings, "MES_MCP_REDIS_DB", 0))
    try:
        client = redis.Redis(host=host, port=port, db=db, decode_responses=True)
        client.ping()
        return client
    except Exception as exc:
        logger.warning("Mining Redis status integration unavailable: %s", exc)
        return None


def mine_object(
    object_name: str = "EKBE",
    days_ago: int = 180,
    date_to: str | None = None,
) -> dict[str, Any]:
    """Retired compatibility entry point; never opens a source connection."""
    logger.error(
        "Blocked legacy mining request for %s; no verified unified-MCP query plan is registered",
        object_name,
    )
    return {
        "status": "BLOCKED",
        "object_name": str(object_name).strip().upper(),
        "error": (
            "Legacy mining entry point cannot open Oracle/SAP sessions. "
            "A verified object-specific UnifiedMcpPageFetcher and schema evidence are required."
        ),
    }
