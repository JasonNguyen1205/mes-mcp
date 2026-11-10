"""Mining service MCP tools: scan status queries and ES-based mined-data search.

All live SAP production reads MUST route through the unified MES read-only path
  The public tool
contract is intentionally narrow: bounded object discovery, page-limited scans,
and explicit progress/termination metadata.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants — bounded by policy (not configurable at runtime)
# ---------------------------------------------------------------------------
_MAX_ROWS: int = 10_000          # hard row budget per scan
_PAGE_SIZE: int = 5_000          # page size for pagination
_DEFAULT_DAYS_AGO: int = 180     # default date range (days ago)

# SAP objects that are safe for discovery-only queries (metadata layer only).
_METADATA_TABLES: frozenset[str] = frozenset((
    "DD02L", "DD02T", "DD03L", "DD03T", "DD08L", "DD09M",
))

# Objects that must NEVER be scanned (Admin Rule 99-ifs-exclusion + system protection).
_BLOCKED_TABLES: frozenset[str] = frozenset((
    "DUAL",
    "SYS.DUAL",
    "ALL_TABLES",
    "ALL_OBJECTS",
    "TRACE.COMPONENT_USED",
))

# IFS-named objects excluded by Admin Rule 99-ifs-exclusion.
_IFS_PREFIXES: tuple[str, ...] = (
    "IFS_SHOP_MATERIAL_ALLOC",
    "IFS_ORDER_RELEASE",
    "IFS_MES_PARTY",
)

# ---------------------------------------------------------------------------
# Internal helpers (NOT exposed to MCP)
# ---------------------------------------------------------------------------


def _es_client_or_none() -> Any:
    """Lazy-import and return a MiningElasticsearchClient (or None)."""
    try:
        from dotenv import load_dotenv  # type: ignore[import-untyped]
        load_dotenv()

        from ..mining.es import MiningElasticsearchClient, ESSettings  # type: ignore[import-untyped]
        settings = ESSettings()
        if not settings.enabled:
            return None
        client = MiningElasticsearchClient(es_client=None)
        _run_await(client.connect())
        return client
    except Exception as exc:
        logger.warning("Mining ES unavailable: %s", exc)
        return None


def _run_await(coro):
    """Run an async coroutine in a synchronous context."""
    import asyncio
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(coro)
        loop.close()
        return result
    else:
        import contextvars
        ctx = contextvars.copy_context()
        future = ctx.run(asyncio.ensure_future, coro)
        return ctx.run(loop.run_until_complete, future)


def _validate_object_name(object_name: str) -> str:
    """Validate and normalise object_name.

    Returns the upper-cased object name after validation, or raises ValueError
    if the name is empty, too long, or refers to a prohibited/IFS-named table.
    """
    obj = object_name.strip().upper()
    if not obj:
        raise ValueError("object_name must be non-empty")
    if len(obj) > 30:
        raise ValueError(f"object_name exceeds 30 characters: {obj!r}")
    if obj in _BLOCKED_TABLES or any(
        obj.startswith(prohibited + ".") for prohibited in _BLOCKED_TABLES
    ):
        raise ValueError(f"Cannot scan prohibited table: {obj}")
    # IFS-named objects excluded by Admin Rule 99-ifs-exclusion.
    if "IFS" in obj:
        raise ValueError(f"IFS-named object excluded: {obj}")
    return obj


def _is_metadata_table(object_name: str) -> bool:
    """Return True when *object_name* is a metadata-layer table (discovery-only)."""
    return object_name.upper() in _METADATA_TABLES


# ---------------------------------------------------------------------------
# Public tool implementations — invoked via MCP
# ---------------------------------------------------------------------------



def _sap_mine_object(
    object_name: str,
    days_ago: int = 180,
    date_to: Optional[str] = None,
) -> dict:
    """Trigger a new bounded mining scan for the given SAP object.

    All valid objects (metadata tables AND unknown/business objects) are fail-closed in this tool until a verified scope-specific query builder/cursor keys is wired to the unified read-only query path.
    """
    # Validate inputs BEFORE any DB work.
    try:
        obj = _validate_object_name(object_name)
    except ValueError as exc:
        return {
            "object_name": object_name,
            "status": "REJECTED",
            "error": str(exc),
            "rows_fetched": 0,
            "pages_fetched": 0,
        }

    # Only metadata-layer tables are safe for discovery queries.
    if not _is_metadata_table(obj):
        return {
            "object_name": obj,
            "code": "UNIFIED_READ_ONLY_QUERY_SCOPE_UNAVAILABLE",
            "status": "BLOCKED",
            "error": (
                f"Object '{obj}' is not a metadata-layer table; no verified scope/metadata seam exists in this tool. "
                "Use the unified SAP query path instead."
            ),
            "rows_fetched": 0,
            "pages_fetched": 0,
        }


    # Metadata-layer tables: no verified scope/seam in this tool — blocked.
    return {
        "object_name": obj,
        "code": "UNIFIED_READ_ONLY_QUERY_SCOPE_UNAVAILABLE",
        "status": "BLOCKED",
        "error": (
            f"Object {obj!r} is a metadata table but the unified read-only query adapter and "
            f"verified object-specific scope/key metadata are not available. Use the unified SAP query path instead."
        ),
        "rows_fetched": 0,
        "pages_fetched": 0,
    }





def _sap_query_mined_data(
    query_text: Optional[str] = None,
    filters_json: str | None = None,
    object_type: Optional[str] = None,
    sort_by: Optional[str] = None,
    size: int = 100,
) -> dict:
    """Search mined SAP data in Elasticsearch.

    Parameters:
        query_text: full-text search across indexed fields.
        filters_json: JSON string of exact-match filters (e.g. '{"_scan_id": 42}').
        object_type: filter to a single SAP object type (optional).
        sort_by: field name for sorting (default ASC).
        size: max hits (max 10,000).

    Returns list of hit documents with _source and metadata.
    """
    client = _es_client_or_none()
    if not client or not client.settings.enabled:
        return {
            "status": "ES_DISABLED",
            "note": "Elasticsearch mining search is disabled (MES_MCP_ES_ENABLED=1 to enable).",
            "query_text": query_text,
        }

    filters = {}
    if filters_json:
        try:
            filters = json.loads(filters_json)
        except Exception as exc:
            return {"status": "INVALID_FILTERS", "error": str(exc)}

    hits = _run_await(client.search(
        object_type=object_type,
        query_text=query_text,
        filters=filters,
        sort_by=sort_by,
        size=size,
    ))

    return {
        "status": "OK",
        "query_text": query_text,
        "filters": filters,
        "hits_count": len(hits),
        "hits": hits[:min(size, 10_000)],
    }


# ---------------------------------------------------------------------------
# ToolBundle registration
# ---------------------------------------------------------------------------

def build_mining_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(name="sap_mine_object", namespace="mining",
                       description="Trigger a new paginated mining scan for the given SAP S/4 object. ES auto-indexes on completion when enabled.",
                       tags=["sap", "mining", "scan"]),
        ToolDescriptor(name="sap_query_mined_data", namespace="mining",
                       description="Search mined SAP data in Elasticsearch (text search + exact-match filters). Disabled by default; set MES_MCP_ES_ENABLED=1 to activate.",
                       tags=["sap", "mining", "search", "elasticsearch"]),
    )

    def register(server, settings: AppSettings, library) -> None:
        @server.tool(name="sap_mine_object", description="Trigger a new mining scan for the given SAP S/4 object. Returns scan_id; ES auto-indexes on completion when enabled.")
        def _tool_sap_mine_object(object_name: str, days_ago: int = 180, date_to: Optional[str] = None) -> dict:
            return _sap_mine_object(
                object_name=object_name,
                days_ago=days_ago,
                date_to=date_to,
            )

        @server.tool(name="sap_query_mined_data", description="Search mined SAP data in Elasticsearch with full-text or exact-match filters. Disabled by default; set MES_MCP_ES_ENABLED=1 to activate.")
        def _tool_sap_query_mined_data(
            query_text: Optional[str] = None,
            filters_json: str | None = None,
            object_type: Optional[str] = None,
            sort_by: Optional[str] = None,
            size: int = 100,
        ) -> dict:
            return _sap_query_mined_data(
                query_text=query_text,
                filters_json=filters_json,
                object_type=object_type,
                sort_by=sort_by,
                size=size,
            )

    return ToolBundle(name="mining", description="Mining service — scan status and ES-based mined-data search.", tools=tools, register=register)
