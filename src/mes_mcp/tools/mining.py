"""Mining service MCP tools: scan status queries and ES-based mined-data search.

All live SAP production reads MUST route through the unified MES read-only path
  The public tool
contract is intentionally narrow: bounded object discovery, page-limited scans,
and explicit progress/termination metadata.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, Optional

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


def _es_settings_or_none() -> Any | None:
    """Load Elasticsearch settings without creating an async client."""
    try:
        from dotenv import load_dotenv  # type: ignore[import-untyped]
        for env_path in ("/home/jason_nguyen/mes-mcp/.env",):
            if Path(env_path).is_file():
                load_dotenv(env_path, override=False)
                break
        from ..mining.es import ESSettings  # type: ignore[import-untyped]
        settings = ESSettings()
        # Use the explicit environment parser already defined by ESSettings;
        # Pydantic Settings may otherwise leave this bool false for string env values.
        settings.enabled = ESSettings.is_enabled()
        return settings if settings.enabled else None
    except Exception as exc:
        logger.warning("Mining ES unavailable: %s", exc)
        return None


async def _inventory_mined_data_async(*, settings: Any) -> Dict[str, Any]:
    """Inspect existing Elasticsearch mining indices without source-system reads."""
    from ..mining.es import MiningElasticsearchClient  # type: ignore[import-untyped]

    client = MiningElasticsearchClient(es_client=None)
    client._settings = settings
    try:
        await client.connect()
        return await client.inventory()
    finally:
        if client._client is not None:
            await client.close()


def _sap_mining_inventory() -> Dict[str, Any]:
    """Report indexed source-stream coverage and freshness; never starts mining."""
    settings = _es_settings_or_none()
    if settings is None:
        return {
            "status": "ES_DISABLED",
            "note": "Elasticsearch mining is disabled or unavailable (MES_MCP_ES_ENABLED=1 to enable).",
            "indices": [],
            "index_count": 0,
        }
    try:
        result = _run_async_safely(_inventory_mined_data_async(settings=settings))
    except Exception as exc:
        logger.exception("Mining inventory failed")
        return {"status": "ES_ERROR", "error": f"{type(exc).__name__}: {exc}", "indices": [], "index_count": 0}
    if not isinstance(result, dict):
        return {"status": "ES_ERROR", "error": "Unexpected inventory result envelope", "indices": [], "index_count": 0}
    return result


async def _search_mined_data_async(
    *,
    settings: Any,
    query_text: Optional[str],
    filters: Dict[str, Any],
    object_type: Optional[str],
    sort_by: Optional[str],
    size: int,
    sort_order: str = "asc",
    cursor_json: str | None = None,
) -> Dict[str, Any]:
    """Connect, search one bounded page, and close the transport in one event loop."""
    from ..mining.es import MiningElasticsearchClient  # type: ignore[import-untyped]

    client = MiningElasticsearchClient(es_client=None)
    client._settings = settings
    try:
        await client.connect()
        return await client.search_page(
            object_type=object_type,
            query_text=query_text,
            filters=filters,
            sort_by=sort_by,
            sort_order=sort_order,
            size=size,
            cursor_json=cursor_json,
        )
    finally:
        if client._client is not None:
            await client.close()


def _validate_search_size(size: int) -> int:
    """Clamp search size to the supported bounded range."""
    if isinstance(size, bool) or not isinstance(size, int):
        raise ValueError("size must be an integer")
    return max(0, min(size, _MAX_ROWS))


def _run_async_safely(coro):
    """Run an async operation from a synchronous MCP handler.

    Keep the async client's connect/search/close lifecycle on one event loop.
    If the caller already owns a running loop, isolate the coroutine in a
    worker thread with its own loop rather than trying to nest run_until_complete.
    """
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    from concurrent.futures import ThreadPoolExecutor

    def run_in_thread():
        return asyncio.run(coro)

    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="mes-es-search") as pool:
        return pool.submit(run_in_thread).result()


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
            f"Object {obj!r} is a metadata table but this generic mining tool has no verified "
            f"object-specific scope/query builder/cursor-key contract wired to the public "
            f"oracle_mes_read_only_query path. Use the unified SAP query path instead."
        ),
        "rows_fetched": 0,
        "pages_fetched": 0,
    }





def _sap_query_mined_data(
    query_text: Optional[str] = None,
    filters_json: str | dict[str, Any] | None = None,
    object_type: Optional[str] = None,
    sort_by: Optional[str] = None,
    size: int = 100,
    sort_order: str = "asc",
    cursor_json: str | None = None,
) -> dict:
    """Search mined SAP data in Elasticsearch with bounded cursor pagination.

    Parameters:
        query_text: full-text search across indexed fields.
        filters_json: exact-match filters as a JSON string or object (e.g. '{"_scan_id": 42}').
        object_type: filter to a single SAP object type (optional).
        sort_by: optional indexed field to sort by.
        size: bounded page size (max 10,000 without a cursor; 1,000 with a cursor).
        sort_order: asc or desc.
        cursor_json: continuation token returned by the previous page; repeat all query parameters.

    Returns a structured page envelope with hits, total, freshness, completeness,
    and an optional continuation cursor.
    """
    # Parse filters early so we can enforce scope before touching ES settings.
    parsed_filters: Dict[str, Any] = {}
    if filters_json:
        if isinstance(filters_json, str):
            try:
                parsed_filters = json.loads(filters_json)
            except (TypeError, ValueError) as exc:
                return {"status": "INVALID_FILTERS", "error": str(exc)}
        elif isinstance(filters_json, dict):
            parsed_filters = filters_json
        else:
            return {
                "status": "INVALID_FILTERS",
                "error": "filters_json must be a JSON string or object",
            }
        if not isinstance(parsed_filters, dict):
            return {"status": "INVALID_FILTERS", "error": "filters_json must encode a JSON object"}

    # Enforce bounded scope: unscoped searches are rejected.
    if not query_text and not object_type and parsed_filters == {}:
        return {
            "status": "MISSING_SCOPE",
            "error": "Both 'query_text' and 'object_type' are empty and no filters were provided; unscoped searches are rejected.",
        }

    settings = _es_settings_or_none()
    if settings is None:
        return {
            "status": "ES_DISABLED",
            "note": "Elasticsearch mining search is disabled or unavailable (MES_MCP_ES_ENABLED=1 to enable).",
            "query_text": query_text,
        }

    try:
        bounded_size = _validate_search_size(size)
    except ValueError as exc:
        return {"status": "INVALID_SIZE", "error": str(exc)}

    try:
        hits = _run_async_safely(_search_mined_data_async(
            settings=settings,
            query_text=query_text,
            filters=parsed_filters,
            object_type=object_type,
            sort_by=sort_by,
            size=bounded_size,
            sort_order=sort_order,
            cursor_json=cursor_json,
        ))
    except Exception as exc:
        logger.exception("Mining ES search failed")
        return {"status": "ES_ERROR", "error": str(exc), "query_text": query_text}

    # Keep ES status/error/completeness metadata intact; an empty successful page
    # is distinct from an unavailable or missing index.
    if not isinstance(hits, dict):
        return {"status": "ES_ERROR", "error": "Unexpected ES search result envelope", "query_text": query_text}
    hits.setdefault("query_text", query_text)
    hits.setdefault("filters", parsed_filters)
    return hits


_PPDS_SNAPSHOT_ID_RE = re.compile(r"^\d{8}T\d{6}Z$")
_PPDS_MAX_PAGE_SIZE = 1000


def _ppds_history_analytics(
    *,
    snapshot_id: str,
    order_no: str | None = None,
    material_no: str | None = None,
    category: str | None = None,
    size: int = 100,
    sort_order: str = "asc",
    cursor_json: str | None = None,
) -> dict[str, Any]:
    """Read one bounded page from the immutable indexed PPDS history snapshot."""
    from datetime import datetime

    if not isinstance(snapshot_id, str) or not _PPDS_SNAPSHOT_ID_RE.fullmatch(snapshot_id):
        return {
            "status": "INVALID_SNAPSHOT_ID",
            "error": "snapshot_id must use the exact YYYYMMDDTHHMMSSZ format",
        }
    try:
        datetime.strptime(snapshot_id, "%Y%m%dT%H%M%SZ")
    except ValueError:
        return {
            "status": "INVALID_SNAPSHOT_ID",
            "error": "snapshot_id is not a valid UTC timestamp",
        }

    if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= _PPDS_MAX_PAGE_SIZE:
        return {
            "status": "INVALID_SIZE",
            "error": f"size must be an integer between 1 and {_PPDS_MAX_PAGE_SIZE}",
        }
    if sort_order not in {"asc", "desc"}:
        return {"status": "INVALID_SORT", "error": "sort_order must be asc or desc"}
    if cursor_json is not None and (
        not isinstance(cursor_json, str) or not cursor_json.strip()
    ):
        return {"status": "INVALID_CURSOR", "error": "cursor_json must be a non-empty JSON string"}

    filters: dict[str, Any] = {
        "MANDT": "500",
        "_source_client": "500",
        "_source_object": "ZTB_PPDS_HISTORY",
        "_snapshot_id": snapshot_id,
    }

    if order_no is not None:
        normalized_order = str(order_no).strip()
        if not re.fullmatch(r"[0-9]{1,12}", normalized_order):
            return {
                "status": "INVALID_ORDER_NO",
                "error": "order_no must contain 1 to 12 numeric characters",
            }
        filters["ORDNO"] = normalized_order.zfill(12)

    if material_no is not None:
        material = str(material_no).strip()
        if not material:
            return {
                "status": "INVALID_MATERIAL_NO",
                "error": "material_no must be non-empty when supplied",
            }
        filters["MATNR"] = material

    if category is not None:
        raw_category = str(category).strip()
        if not raw_category:
            return {
                "status": "INVALID_CATEGORY",
                "error": "category must be non-empty when supplied",
            }
        filters["CATEGORY"] = raw_category

    if not any(field in filters for field in ("ORDNO", "MATNR", "CATEGORY")):
        return {
            "status": "MISSING_SCOPE",
            "error": "Provide at least one exact filter: order_no, material_no, or category.",
        }

    settings = _es_settings_or_none()
    if settings is None:
        return {
            "status": "ES_DISABLED",
            "source": {
                "profile": "INDEXED_SAP_ES",
                "object": "SAPSR3.ZTB_PPDS_HISTORY@S4",
                "client": "500",
                "index": "mining_ztb_ppds_history",
                "snapshot_id": snapshot_id,
            },
            "scope": {
                "filters": filters,
                "sort_by": "CREATE_DATE",
                "sort_order": sort_order,
            },
            "hits": [],
            "hits_count": 0,
            "has_more": False,
            "pagination": {
                "page_size": size,
                "total_hits": None,
                "total_relation": None,
                "has_more": False,
                "page_exhausted": False,
                "next_cursor": None,
            },
        }

    try:
        result = _run_async_safely(
            _search_mined_data_async(
                settings=settings,
                query_text=None,
                filters=filters,
                object_type="ZTB_PPDS_HISTORY",
                sort_by="CREATE_DATE",
                size=size,
                sort_order=sort_order,
                cursor_json=cursor_json,
            )
        )
    except Exception as exc:
        logger.exception("PPDS history analytics search failed")
        return {
            "status": "ES_ERROR",
            "error": f"{type(exc).__name__}: {exc}",
            "hits": [],
            "hits_count": 0,
            "has_more": False,
            "pagination": {
                "page_size": size,
                "total_hits": None,
                "total_relation": None,
                "has_more": False,
                "page_exhausted": False,
                "next_cursor": None,
            },
        }

    if not isinstance(result, dict):
        return {
            "status": "ES_ERROR",
            "error": "Unexpected PPDS history search result envelope",
            "hits": [],
            "hits_count": 0,
            "has_more": False,
            "pagination": {
                "page_size": size,
                "total_hits": None,
                "total_relation": None,
                "has_more": False,
                "page_exhausted": False,
                "next_cursor": None,
            },
        }

    has_more = bool(result.get("has_more"))
    response = dict(result)
    response.update(
        {
            "source": {
                "profile": "INDEXED_SAP_ES",
                "object": "SAPSR3.ZTB_PPDS_HISTORY@S4",
                "client": "500",
                "index": result.get("index_name") or "mining_ztb_ppds_history",
                "snapshot_id": snapshot_id,
                "snapshot_id_semantics": "immutable capture identifier; distinct from row CREATE_DATE/CREATE_TIME",
            },
            "scope": {
                "filters": filters,
                "sort_by": "CREATE_DATE",
                "sort_order": sort_order,
            },
            "pagination": {
                "page_size": size,
                "total_hits": result.get("total_hits"),
                "total_relation": result.get("total_relation"),
                "has_more": has_more,
                "page_exhausted": not has_more if result.get("status") == "OK" else False,
                "next_cursor": result.get("next_cursor"),
            },
            "interpretation": {
                "category": "raw source code; no semantic mapping applied",
                "quantity": "snapshot values; do not sum across history rows or snapshots",
                "freshness": "indexed snapshot; not current live SAP state",
            },
        }
    )
    return response


# ---------------------------------------------------------------------------
# ToolBundle registration
# ---------------------------------------------------------------------------

def build_mining_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(name="sap_mine_object", namespace="mining",
                       description="Fail-closed placeholder: returns BLOCKED until a verified object-specific query builder, source scope, and stable cursor contract are wired to oracle_mes_read_only_query. Does not start a scan or index SAP data.",
                       tags=["sap", "mining", "scan"]),
        ToolDescriptor(name="sap_mining_inventory", namespace="mining",
                       description="Read-only inventory of existing Elasticsearch mining indices, indexed timestamps, client/object coverage, and priority Material Readiness streams missing from the index. Does not query SAP or start a scan; missing index is not proof of missing source data.",
                       tags=["sap", "mining", "inventory", "coverage"]),
        ToolDescriptor(name="sap_query_mined_data", namespace="mining",
                       description="Search mined SAP data in Elasticsearch with exact filters (JSON string or object), explicit index/error status, sort direction, and bounded PIT/search_after pagination. Repeat the same query parameters with cursor_json from next_cursor to continue. Unscoped searches (both 'query_text' and 'object_type' empty with no filters) are rejected.",
                       tags=["sap", "mining", "search", "elasticsearch"]),
        ToolDescriptor(name="ppds_history_analytics", namespace="mining",
                       description="Read-only, snapshot-scoped PPDS history analytics from the dedicated indexed ZTB_PPDS_HISTORY source. Requires snapshot_id; fixes SAP client 500 and source object; supports exact order_no, material_no and raw category filters with bounded PIT/search_after pagination. Does not query live SAP or aggregate snapshot quantities.",
                       tags=["sap", "ppds", "history", "analytics", "elasticsearch"]),
    )

    def register(server, settings: AppSettings, library) -> None:
        @server.tool(name="sap_mine_object", description="Fail-closed placeholder. Returns BLOCKED until verified query scope, keyset pagination and unified read-only adapter are implemented; does not start a scan.")
        def _tool_sap_mine_object(object_name: str, days_ago: int = 180, date_to: Optional[str] = None) -> dict:
            return _sap_mine_object(
                object_name=object_name,
                days_ago=days_ago,
                date_to=date_to,
            )

        @server.tool(name="sap_mining_inventory", description="Read-only inventory of existing Elasticsearch mining indices, indexed timestamps, client/object coverage, and priority Material Readiness streams missing from the index. Does not query SAP or start a scan; missing index is not proof of missing source data.")
        def _tool_sap_mining_inventory() -> dict:
            return _sap_mining_inventory()

        @server.tool(name="sap_query_mined_data", description="Search indexed SAP data in Elasticsearch. filters_json accepts a JSON string or object. Returns explicit ES/index status, hit totals, freshness and completeness metadata. Supports sort_order asc/desc and bounded PIT/search_after pagination; repeat query parameters with cursor_json from next_cursor to continue. Unscoped searches (both 'query_text' and 'object_type' empty with no filters) are rejected.")
        def _tool_sap_query_mined_data(
            query_text: Optional[str] = None,
            filters_json: str | dict[str, Any] | None = None,
            object_type: Optional[str] = None,
            sort_by: Optional[str] = None,
            size: int = 100,
            sort_order: str = "asc",
            cursor_json: str | None = None,
        ) -> dict:
            return _sap_query_mined_data(
                query_text=query_text,
                filters_json=filters_json,
                object_type=object_type,
                sort_by=sort_by,
                size=size,
                sort_order=sort_order,
                cursor_json=cursor_json,
            )

        @server.tool(name="ppds_history_analytics", description="Read-only snapshot-scoped PPDS history analytics from the dedicated indexed ZTB_PPDS_HISTORY source. Requires snapshot_id; fixes SAP client 500 and source object; supports exact order_no, material_no and raw category filters with bounded PIT/search_after pagination. Does not query live SAP or aggregate snapshot quantities.")
        def _tool_ppds_history_analytics(
            snapshot_id: str,
            order_no: str | None = None,
            material_no: str | None = None,
            category: str | None = None,
            size: int = 100,
            sort_order: str = "asc",
            cursor_json: str | None = None,
        ) -> dict:
            return _ppds_history_analytics(
                snapshot_id=snapshot_id,
                order_no=order_no,
                material_no=material_no,
                category=category,
                size=size,
                sort_order=sort_order,
                cursor_json=cursor_json,
            )

    return ToolBundle(name="mining", description="Mining service — read-only index inventory, coverage, ES-based mined-data search, and snapshot-scoped PPDS history analytics.", tools=tools, register=register)
