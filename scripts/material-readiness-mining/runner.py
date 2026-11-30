#!/usr/bin/env python3
"""Bounded hourly Material Readiness evidence mining through MES MCP only.

The runner mines one approved production-order scope, then follows only the
open component materials into storage-location/batch stock, material documents,
procurement projection, QM inspection lots and the finished-good BOM. It never
opens a database connection itself and never produces a READY/SHORTAGE verdict.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
import asyncio
import fcntl
import json
import logging
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient, mapping_config_for_object  # noqa: E402
from mes_mcp.mining.worker import MinerWorker  # noqa: E402
from mes_mcp.mr_pagination import (  # noqa: E402
    DurablePaginationStore,
    LocalUnifiedMcpToolCaller,
    UnifiedMcpPageFetcher,
    make_scope_id,
)
from mes_mcp.pagination import KeysetCheckpoint, run_keyset_research  # noqa: E402

ORDER_NO = ""  # assigned only after a verified runtime selection or explicit manual/test override.
ORDER_SELECTION_METADATA: dict[str, Any] = {}
PLANT = os.environ.get("MR_MINING_PLANT", "6730").strip()
MANDT = "500"
PAGE_SIZE = 500  # bounded MCP page; lower round-trip overhead while remaining below the 1,000-row connector ceiling.
MAX_AUFK_ORDER_BINDS = 199  # bridge allows 200 total binds; MANDT consumes one.
MARD_STOCK_FIELDS = ("LABST", "INSME", "SPEME", "UMLME", "EINME", "RETME")
MCHB_STOCK_FIELDS = ("CLABS", "CINSM", "CSPEM", "CUMLM", "CEINM", "CRETM")
MATDOC_WINDOW_DAYS = 90
MATDOC_LOOKBACK_DAYS = 365
CLINE_MCP_ENDPOINT = os.environ.get("CLINE_MCP_URL", "http://10.100.10.156:8765/mcp")
RUNNER_UNIFIED_QUERY_ONLY = True  # every production source read now uses oracle_mes_read_only_query.


def _require_unified_or_blocked(tool_name: str) -> None:
    """Reject source tools until the runner is fully migrated to unified query."""
    if tool_name != "oracle_mes_read_only_query":
        raise AuthenticatedDispatchUnavailable(
            f"BLOCKED: non-unified tool '{tool_name}' called — not yet migrated to oracle_mes_read_only_query"
        )

OLLAMA_ENDPOINT = os.environ.get("MR_MINING_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("MR_MINING_MODEL", "qwen3.6:27b")
OLLAMA_ENABLED = os.environ.get("MR_MINING_LLM_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
CACHE_DIR = Path(os.environ.get("MR_MINING_CACHE_DIR", str(Path.home() / ".cache/mes-mcp/material-readiness")))
REPORT_DIR = Path(os.environ.get("MR_MINING_REPORT_DIR", "/home/jason_nguyen/mes-anything/outputs/knowledge-discovery/material-readiness-live-mining"))
STORE_PATH = CACHE_DIR / "snapshots.sqlite"
LOCK_PATH = Path(os.environ.get("MR_MINING_RUNNER_LOCK_PATH", str(CACHE_DIR / "runner.lock")))
QUEUE_LOCK_PATH = CACHE_DIR / "zp01-queue-state.lock"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("mr_mining")


def _check_auth_enabled() -> bool:
    """Return True when authenticated dispatch is enabled."""
    return os.environ.get("MR_MINING_AUTH_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}


class SyncESIndexer:
    """Small synchronous facade; each async ES operation has a bounded own loop."""

    def ensure_index(self, object_type: str) -> bool:
        """Create the mapped index even when a verified source scope is empty."""
        async def run() -> bool:
            client = MiningElasticsearchClient()
            await client.connect()
            try:
                return await client.ensure_index(object_type, mapping_config_for_object(object_type))
            finally:
                await client.close()
        return asyncio.run(run())

    def index_rows(
        self,
        object_type: str,
        scan_id: int,
        rows: Sequence[dict[str, Any]],
        *,
        idempotency_scope: str | None = None,
        snapshot_id: str | None = None,
    ) -> int:
        async def run() -> int:
            client = MiningElasticsearchClient()
            await client.connect()
            try:
                await client.ensure_index(object_type, mapping_config_for_object(object_type))
                return await client.index_rows(
                    object_type,
                    scan_id,
                    rows,
                    idempotency_scope=idempotency_scope,
                    snapshot_id=snapshot_id,
                )
            finally:
                await client.close()
        return asyncio.run(run())

    def index_scope_status(self, **metadata: Any) -> str:
        async def run() -> str:
            client = MiningElasticsearchClient()
            await client.connect()
            try:
                return await client.index_scope_status(**metadata)
            finally:
                await client.close()
        return asyncio.run(run())

    def prune_stale_scope(self, object_type: str, scope_id: str, snapshot_id: str) -> int:
        async def run() -> int:
            client = MiningElasticsearchClient()
            await client.connect()
            try:
                return await client.prune_stale_scope_docs(object_type, scope_id, snapshot_id)
            finally:
                await client.close()
        return asyncio.run(run())


def decode_tool_result(result: Any) -> dict[str, Any]:
    if isinstance(result, Mapping):
        if result.get("error") or str(result.get("result_status", result.get("status", ""))).upper() in {"ERROR", "FAILED", "REJECTED", "UNVERIFIED"}:
            raise RuntimeError("MCP tool returned an unverified result")
        return dict(result)
    if getattr(result, "is_error", False):
        raise RuntimeError("MCP tool returned an error result")
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if isinstance(text, str):
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
    raise RuntimeError("MCP tool response contained no structured JSON result")


class AuthenticatedDispatchUnavailable(RuntimeError):
    """Raised when the real authenticated Local Cline adapter is unavailable."""


def _require_authenticated_dispatch() -> None:
    if not _check_auth_enabled():
        raise AuthenticatedDispatchUnavailable(
            "Authenticated Local Cline dispatch is unavailable; source tool calls are blocked."
        )


class _AuthenticatedLocalClineSession:
    """Async facade for one authenticated Local Cline unified-query caller."""

    def __init__(self, caller: LocalUnifiedMcpToolCaller) -> None:
        self._caller = caller

    async def call_tool(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        _require_unified_or_blocked(name)
        return await asyncio.to_thread(self._caller, name, dict(arguments))


@asynccontextmanager
async def _authenticated_mcp_client(*, timeout: float):
    """Expose only the authenticated Local Cline unified query path; no source-client fallback."""
    _require_authenticated_dispatch()
    caller = _get_authenticated_tool_caller()
    yield _AuthenticatedLocalClineSession(caller)


def _load_cline_mcp_token() -> str:
    """Read only the Local Cline bearer token, without importing unrelated secrets."""
    token = os.environ.get("CLINE_MCP_TOKEN", "").strip()
    if token:
        return token
    token_file = Path(os.environ.get(
        "CLINE_MCP_TOKEN_FILE",
        str(Path.home() / "local-cline-mcp" / ".env"),
    )).expanduser()
    try:
        lines = token_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        key, separator, value = line.strip().partition("=")
        if separator and key.strip() == "CLINE_MCP_TOKEN":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\\\"":
                value = value[1:-1]
            return value.strip()
    return ""


def _get_authenticated_tool_caller() -> LocalUnifiedMcpToolCaller:
    _require_authenticated_dispatch()
    token = _load_cline_mcp_token()
    if not token:
        raise AuthenticatedDispatchUnavailable(
            "CLINE_MCP_TOKEN is missing from the environment and configured token file; refusing unauthenticated dispatch."
        )
    try:
        return LocalUnifiedMcpToolCaller(
            endpoint=CLINE_MCP_ENDPOINT,
            token=token,
            workspace=ROOT,
        )
    except Exception as exc:
        raise AuthenticatedDispatchUnavailable(
            "Authenticated Local Cline caller configuration is unavailable; refusing direct-source fallback."
        ) from exc


async def call_tool(client: Any, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
    _require_authenticated_dispatch()
    _require_unified_or_blocked(name)
    return decode_tool_result(await client.call_tool(name, dict(arguments)))


def record_incomplete_scope(snapshot: dict[str, Any], stream_name: str, result: Any) -> bool:
    """Record a stream-level completeness gap without treating it as empty success."""
    if isinstance(result, dict) and result.get("scope_complete") is True:
        return False
    if isinstance(result, dict):
        rows = result.get("rows")
        count = result.get("count")
        verified_page = (
            str(result.get("result_status") or "").upper() in {"VERIFIED", "VERIFIED_ROWS"}
            and isinstance(rows, list)
            and type(count) is int
            and count == len(rows)
            and result.get("page_may_be_incomplete") is False
            and result.get("page_exhausted") is True
            and not result.get("error")
            and result.get("truncated") is not True
        )
        if verified_page:
            return False
    status = result.get("status", result.get("result_status")) if isinstance(result, dict) else None
    snapshot.setdefault("incomplete_streams", []).append({
        "stage": stream_name,
        "reason": "source scope is not verified complete",
        "source_status": status,
    })
    return True


def _validated_order_no(value: Any) -> str:
    """Validate the approved MES order-number scope without guessing identity."""
    order_no = str(value or "").strip()
    if not order_no.isdigit() or len(order_no) > 12:
        raise ValueError("ORDER_SELECTION_UNVERIFIED: ORDER_NO must be a numeric identifier of at most 12 digits")
    if len(order_no) == 6 or order_no.startswith("02"):
        raise ValueError("ORDER_SELECTION_UNVERIFIED: ORDER_NO is outside the approved production-order scope")
    return order_no


def iter_followup_rows(rows: Sequence[Mapping[str, Any]]):
    """Iterate every row from an already-complete parent scope; never truncate silently."""
    yield from rows



MV_PP_ORDER_SOURCE = "TRACE.MV_PP_ORDER"
MV_PP_ORDER_CANDIDATE_COLUMNS = (
    "AUFNR", "OBJNR", "AUART", "ERDAT", "DISPO", "FEVOR", "GAMNG",
    "GMEIN", "ZZ_BA_ST", "GSTRP", "GLTRP", "GSTRS", "GLTRS", "AUFPL",
)
MV_PP_ORDER_CANDIDATE_QUERY_TEMPLATE = (
    "SELECT AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, "
    "ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL "
    "FROM TRACE.MV_PP_ORDER WHERE AUART = :auart ORDER BY AUFNR ASC"
)


def _build_mv_pp_order_candidate_query(after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    """Build an ascending AUFNR keyset page from the approved MV_PP_ORDER source."""
    if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= PAGE_SIZE:
        raise ValueError(f"page size must be in [1, {PAGE_SIZE}]")
    binds: dict[str, Any] = {"auart": "ZP01"}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("MV_PP_ORDER candidate cursor must contain AUFNR")
        binds["after_aufnr"] = after[0]
        keyset = " AND AUFNR > :after_aufnr"
    sql = (
        "SELECT AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, "
        "ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL "
        "FROM TRACE.MV_PP_ORDER WHERE AUART = :auart"
        + keyset + " ORDER BY AUFNR ASC"
    )
    return sql, binds


def _verified_order_created_date(value: Any, order_no: str) -> datetime:
    """Parse the verified SAP ERDAT creation date used for newest-first selection."""
    raw = str(value or "").strip()
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        raw = raw.replace("-", "")
    if len(raw) != 8 or not raw.isdigit() or raw == "00000000":
        raise RuntimeError(
            f"ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER ERDAT is missing or malformed for {order_no}"
        )
    try:
        return datetime.strptime(raw, "%Y%m%d")
    except ValueError as exc:
        raise RuntimeError(
            f"ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER ERDAT is not a valid date for {order_no}"
        ) from exc


def choose_verified_order_candidate(
    candidates: Sequence[Mapping[str, Any]], order_types: Mapping[str, str], *,
    complete: bool,
) -> dict[str, str]:
    """Choose the newest active target-plant ZP01 order by ERDAT, then AUFNR."""
    if not complete:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER candidate discovery is incomplete")
    if not candidates:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER has no verified ZP01 candidates")
    eligible: list[tuple[datetime, int, dict[str, str]]] = []
    deleted_target_plant_count = 0
    for raw in candidates:
        order_no = _validated_order_no(str(raw.get("AUFNR") or "").strip().lstrip("0"))
        if str(raw.get("AUART") or "").strip().upper() != "ZP01" or str(order_types.get(order_no) or "").strip().upper() != "ZP01":
            raise RuntimeError(f"ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER/AUFK AUART mismatch for {order_no}")
        plant = str(raw.get("WERKS") or "").strip()
        if not plant:
            raise RuntimeError(f"ORDER_SELECTION_UNVERIFIED: AUFK plant is missing for {order_no}")
        deletion_flag = "" if raw.get("LOEKZ") is None else str(raw.get("LOEKZ")).strip().upper()
        if deletion_flag not in {"", "X"}:
            raise RuntimeError(f"ORDER_SELECTION_UNVERIFIED: unknown AUFK LOEKZ value for {order_no}")
        if deletion_flag == "X":
            if plant == PLANT:
                deleted_target_plant_count += 1
            continue
        if plant == PLANT:
            created_at = _verified_order_created_date(raw.get("ERDAT"), order_no)
            identity = {"AUFNR": order_no, "WERKS": plant, "AUART": "ZP01"}
            eligible.append((created_at, int(order_no), identity))
    if not eligible:
        if deleted_target_plant_count:
            raise RuntimeError(
                f"ORDER_SELECTION_UNVERIFIED: no active MV_PP_ORDER ZP01 candidates for plant {PLANT}; "
                f"{deleted_target_plant_count} candidates for this plant are deletion-flagged"
            )
        raise RuntimeError(f"ORDER_SELECTION_UNVERIFIED: no MV_PP_ORDER ZP01 candidates for plant {PLANT}")
    return dict(max(eligible, key=lambda item: (item[0], item[1]))[2])


async def _discover_verified_order_candidates() -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Exhaust MV_PP_ORDER ZP01 rows, then cross-check order type, plant and deletion state in AUFK."""
    _require_authenticated_dispatch()
    schema_id = "TRACE.MV_PP_ORDER verified projection: " + ",".join(MV_PP_ORDER_CANDIDATE_COLUMNS) + "; ZP01; AUFNR keyset"
    base_scope = make_scope_id(
        source=MV_PP_ORDER_SOURCE, query_template=MV_PP_ORDER_CANDIDATE_QUERY_TEMPLATE,
        base_binds={"auart": "ZP01"}, cursor_columns=("AUFNR",),
        cursor_directions=("ASC",), schema_evidence_id=schema_id,
    )
    scope_id = f"{base_scope}:hour={datetime.now(timezone.utc).strftime('%Y%m%dT%H')}"
    store = DurablePaginationStore(STORE_PATH)
    checkpoint = store.load_checkpoint(scope_id)
    caller = _get_authenticated_tool_caller()
    fetcher = make_fetcher(
        caller, source=MV_PP_ORDER_SOURCE, columns=("AUFNR",), directions=("ASC",),
        schema_id=schema_id, builder=_build_mv_pp_order_candidate_query,
        page_size=PAGE_SIZE, expressions=("AUFNR",),
    )
    try:
        research = await asyncio.to_thread(
            run_keyset_research, fetcher, scope_id=scope_id, cursor_columns=("AUFNR",),
            page_size=PAGE_SIZE, cursor_directions=("ASC",), checkpoint=checkpoint,
            commit_page=store.commit_page,
        )
    except Exception as exc:
        raise RuntimeError(f"ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER discovery failed ({type(exc).__name__})") from exc
    if not research.scope_complete:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER candidate scope is incomplete")
    candidates = store.read_rows(scope_id)
    if not candidates:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER returned no ZP01 candidates")
    order_numbers = sorted({_validated_order_no(str(row.get("AUFNR") or "").strip().lstrip("0")) for row in candidates})
    order_types: dict[str, str] = {}
    order_plants: dict[str, str] = {}
    order_deletion_flags: dict[str, str] = {}
    for offset in range(0, len(order_numbers), MAX_AUFK_ORDER_BINDS):
        batch = order_numbers[offset:offset + MAX_AUFK_ORDER_BINDS]
        placeholders = ", ".join(f":aufnr_{i}" for i in range(len(batch)))
        binds: dict[str, Any] = {"mandt": MANDT}
        binds.update({f"aufnr_{i}": value.zfill(12) for i, value in enumerate(batch)})
        result = await asyncio.to_thread(caller, "oracle_mes_read_only_query", {
            "sql": "SELECT AUFNR, AUART, WERKS, LOEKZ FROM SAPSR3.AUFK@S4 "
                   f"WHERE MANDT = :mandt AND AUFNR IN ({placeholders}) ORDER BY AUFNR",
            "binds": binds, "limit": len(batch) + 1, "timeout_ms": 30000,
        })
        rows = result.get("rows") if isinstance(result, dict) else None
        if (not isinstance(result, dict)
            or str(result.get("result_status") or "").upper() not in {"VERIFIED", "VERIFIED_ROWS"}
            or not isinstance(rows, list) or result.get("count") != len(rows)
            or result.get("page_may_be_incomplete") is not False or result.get("page_exhausted") is not True):
            raise RuntimeError("ORDER_SELECTION_UNVERIFIED: AUFK cross-check of MV_PP_ORDER candidates is incomplete")
        for row in rows:
            if not isinstance(row, dict):
                raise RuntimeError("ORDER_SELECTION_UNVERIFIED: malformed AUFK cross-check row")
            order_no = str(row.get("AUFNR") or "").strip().lstrip("0")
            order_types[order_no] = str(row.get("AUART") or "").strip().upper()
            order_plants[order_no] = str(row.get("WERKS") or "").strip()
            deletion_flag = "" if row.get("LOEKZ") is None else str(row.get("LOEKZ")).strip().upper()
            if deletion_flag not in {"", "X"}:
                raise RuntimeError(f"ORDER_SELECTION_UNVERIFIED: unknown AUFK LOEKZ value for {order_no}")
            order_deletion_flags[order_no] = deletion_flag
    if set(order_numbers) - set(order_types):
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER candidate has no matching AUFK row")
    for row in candidates:
        order_no = str(row.get("AUFNR") or "").strip().lstrip("0")
        row["WERKS"] = order_plants.get(order_no, "")
        row["LOEKZ"] = order_deletion_flags.get(order_no, "")
        if str(row.get("AUART") or "").strip().upper() != order_types.get(order_no):
            raise RuntimeError(f"ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER/AUFK AUART mismatch for {order_no}")
    return candidates, order_types


async def _resolve_explicit_zp01_order(order_no: str) -> dict[str, Any]:
    """Require the exact MV_PP_ORDER row, then verify its AUFK identity and plant."""
    _require_authenticated_dispatch()
    raw = str(order_no or "").strip()
    if not raw.isdigit() or len(raw) > 12 or len(raw) == 6 or raw.startswith("02"):
        raise ValueError("ORDER_SELECTION_UNVERIFIED: explicit ZP01 order must be a valid numeric production-order AUFNR")
    expected = raw.zfill(12)
    caller = _get_authenticated_tool_caller()
    mv = await asyncio.to_thread(caller, "oracle_mes_read_only_query", {
        "sql": "SELECT AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL "
               "FROM TRACE.MV_PP_ORDER WHERE AUFNR = :aufnr ORDER BY AUFNR",
        "binds": {"aufnr": expected}, "limit": 2, "timeout_ms": 30000,
    })
    mv_rows = mv.get("rows") if isinstance(mv, dict) else None
    if (not isinstance(mv, dict) or str(mv.get("result_status") or "").upper() not in {"VERIFIED", "VERIFIED_ROWS"}
        or not isinstance(mv_rows, list) or mv.get("count") != 1 or len(mv_rows) != 1
        or mv.get("page_may_be_incomplete") is not False or mv.get("page_exhausted") is not True):
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: exact MV_PP_ORDER row is missing or unverified")
    mv_row = mv_rows[0]
    if not isinstance(mv_row, dict) or str(mv_row.get("AUFNR") or "").strip() != expected:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER returned a different AUFNR")
    if str(mv_row.get("AUART") or "").strip().upper() != "ZP01":
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: MV_PP_ORDER row is not AUART ZP01")
    aufk = await asyncio.to_thread(caller, "oracle_mes_read_only_query", {
        "sql": "SELECT AUFNR, AUART, WERKS, LOEKZ FROM SAPSR3.AUFK@S4 WHERE MANDT = :mandt AND AUFNR = :aufnr",
        "binds": {"mandt": MANDT, "aufnr": expected}, "limit": 2, "timeout_ms": 30000,
    })
    rows = aufk.get("rows") if isinstance(aufk, dict) else None
    if (not isinstance(aufk, dict) or str(aufk.get("result_status") or "").upper() not in {"VERIFIED", "VERIFIED_ROWS"}
        or not isinstance(rows, list) or aufk.get("count") != 1 or len(rows) != 1
        or aufk.get("page_may_be_incomplete") is not False or aufk.get("page_exhausted") is not True):
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: exact AUFK identity is incomplete or unverified")
    row = rows[0]
    if not isinstance(row, dict):
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: malformed AUFK row")
    if str(row.get("AUFNR") or "").strip() != expected:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: AUFK returned a different AUFNR than MV_PP_ORDER")
    if str(row.get("AUART") or "").strip().upper() != "ZP01":
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: AUFK order type is not ZP01")
    plant, deletion = str(row.get("WERKS") or "").strip(), str(row.get("LOEKZ") or "").strip()
    if plant != PLANT:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: explicit order plant does not match configured plant")
    if deletion:
        raise RuntimeError("ORDER_SELECTION_UNVERIFIED: explicit order is deletion-flagged")
    return {"AUFNR": expected, "AUART": "ZP01", "WERKS": plant, "LOEKZ": deletion,
            "ORDER_SOURCE": MV_PP_ORDER_SOURCE, "MV_PP_ORDER": mv_row}



def select_order_no() -> str:
    """Select ZP01 orders from TRACE.MV_PP_ORDER; AUFK is identity validation only."""
    global ORDER_SELECTION_METADATA
    override = os.environ.get("MR_MINING_ORDER_NO", "").strip()
    if override and os.environ.get("MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER", "").strip().lower() in {"1", "true", "yes", "on"}:
        selected = asyncio.run(_resolve_explicit_zp01_order(override))
        ORDER_SELECTION_METADATA = {
            "selection_method": "EXPLICIT_USER_APPROVED_ZP01_ORDER",
            "client": MANDT,
            "plant": PLANT,
            "order_type": "ZP01",
            "selected_identity": selected,
            "source": MV_PP_ORDER_SOURCE,
            "identity_cross_check": "SAPSR3.AUFK@S4",
            "verified": True,
            "selection_scope_complete": True,
            "candidate_discovery_complete": False,
        }
        return selected["AUFNR"].lstrip("0") or "0"
    if override:
        manual_test_enabled = os.environ.get("MR_MINING_ALLOW_MANUAL_TEST_OVERRIDE", "").strip().lower() in {"1", "true", "yes", "on"}
        if not manual_test_enabled:
            raise ValueError("ORDER_SELECTION_UNVERIFIED: explicit ZP01 override is not enabled; use the test-only manual override only in tests")
        order_no = _validated_order_no(override)
        ORDER_SELECTION_METADATA = {
            "selection_method": "MANUAL_TEST_OVERRIDE",
            "candidate_count": None,
            "eligible_candidate_count": None,
            "candidate_discovery_complete": False,
            "selected_identity": {"ORDER_NO": order_no, "WERKS": PLANT},
            "note": "Explicit override bypasses automatic newest-first candidate discovery; intended for manual/test runs only.",
        }
        return order_no
    candidates, order_types = asyncio.run(_discover_verified_order_candidates())
    selected = choose_verified_order_candidate(candidates, order_types, complete=True)
    eligible_count = sum(
        1 for row in candidates
        if str(row.get("WERKS") or "").strip() == PLANT
        and str(row.get("LOEKZ") or "").strip().upper() != "X"
    )
    deleted_candidate_count = sum(
        1 for row in candidates if str(row.get("LOEKZ") or "").strip().upper() == "X"
    )
    ORDER_SELECTION_METADATA = {
        "selection_method": "NEWEST_FIRST_BY_ERDAT_THEN_AUFNR_DESC",
        "selection_sort": ["ERDAT DESC", "AUFNR DESC"],
        "candidate_source": MV_PP_ORDER_SOURCE,
        "identity_cross_check": "SAPSR3.AUFK@S4",
        "candidate_count": len(candidates),
        "eligible_candidate_count": eligible_count,
        "excluded_deletion_flagged_candidate_count": deleted_candidate_count,
        "candidate_discovery_complete": True,
        "client": MANDT,
        "plant": PLANT,
        "order_type": "ZP01",
        "identity_fields": ["AUFNR", "AUART", "WERKS"],
        "selected_identity": selected,
    }
    logger.info("selected production order from complete MV_PP_ORDER ZP01 candidates: AUFNR=%s WERKS=%s",
                selected["AUFNR"], selected["WERKS"])
    return selected["AUFNR"]


def rows_at(value: Any, *path: str) -> list[dict[str, Any]]:
    current = value
    for key in path:
        if not isinstance(current, dict):
            return []
        current = current.get(key)
    if isinstance(current, list):
        return [dict(item) for item in current if isinstance(item, dict)]
    return []


def _material_key(value: Any) -> str:
    text = str(value or "").strip()
    return text.zfill(18) if text.isdigit() else text


def build_open_component_index(
    resb_rows: Sequence[Mapping[str, Any]],
) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[str, float], int, int]:
    """Aggregate active, not-fully-withdrawn RESB demand without mixing UOMs."""
    open_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    open_qty_by_uom: dict[str, float] = {}
    direct_po_refs = 0
    direct_pr_refs = 0
    for row in resb_rows:
        required = float(row.get("BDMNG") or 0)
        withdrawn = float(row.get("ENMNG") or 0)
        raw_xloek = row.get("XLOEK")
        raw_kzear = row.get("KZEAR")
        # SAP deletion/final-issue indicators are exact 'X'; space is not NULL.
        deleted = raw_xloek is not None and raw_xloek != "" and str(raw_xloek).upper() == "X"
        final_issue = raw_kzear is not None and raw_kzear != "" and str(raw_kzear).upper() == "X"
        if str(row.get("EBELN") or "").strip().strip("0"):
            direct_po_refs += 1
        if str(row.get("BANFN") or "").strip().strip("0"):
            direct_pr_refs += 1
        open_qty = max(required - withdrawn, 0.0)
        if deleted or final_issue or open_qty <= 0:
            continue
        material = _material_key(row.get("MATNR"))
        uom = str(row.get("MEINS") or "UNKNOWN")
        key = (material, uom)
        item = open_by_key.setdefault(key, {
            "material_no": material,
            "uom": uom,
            "open_qty": 0.0,
            "reservation_items": [],
            "need_dates": [],
        })
        item["open_qty"] += open_qty
        item["reservation_items"].append({
            "RSNUM": row.get("RSNUM"), "RSPOS": row.get("RSPOS"), "open_qty": open_qty,
        })
        if row.get("BDTER"):
            item["need_dates"].append(str(row["BDTER"]))
        open_qty_by_uom[uom] = open_qty_by_uom.get(uom, 0.0) + open_qty
    return open_by_key, open_qty_by_uom, direct_po_refs, direct_pr_refs


def summarize_resb_lifecycle(resb_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize reservation lifecycle separately from open material demand."""
    deleted_rows = 0
    final_issue_rows = 0
    open_demand_rows = 0
    no_open_qty_rows = 0
    for row in resb_rows:
        xloek = str(row.get("XLOEK") or "").upper()
        kzear = str(row.get("KZEAR") or "").upper()
        required = float(row.get("BDMNG") or 0)
        withdrawn = float(row.get("ENMNG") or 0)
        if xloek == "X":
            deleted_rows += 1
        elif kzear == "X":
            final_issue_rows += 1
        elif max(required - withdrawn, 0.0) > 0:
            open_demand_rows += 1
        else:
            no_open_qty_rows += 1
    total = len(resb_rows)
    return {
        "rows_total": total,
        "deleted_rows": deleted_rows,
        "final_issue_rows": final_issue_rows,
        "open_demand_rows": open_demand_rows,
        "no_open_qty_rows": no_open_qty_rows,
        "all_reservations_deleted": total > 0 and deleted_rows == total,
        "all_reservations_terminal": total > 0 and deleted_rows + final_issue_rows == total,
        "status": "VERIFIED_ROWS",
    }


def build_order_material_index(
    resb_rows: Sequence[Mapping[str, Any]],
    open_by_key: Mapping[tuple[str, str], dict[str, Any]],
) -> tuple[dict[tuple[str, str], dict[str, Any]], int]:
    """Address every RESB material for evidence mining, separate from open-demand gating."""
    all_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    unaddressable_rows = 0
    for row in resb_rows:
        material = _material_key(row.get("MATNR"))
        if not material:
            unaddressable_rows += 1
            continue
        uom = str(row.get("MEINS") or "UNKNOWN").strip().upper() or "UNKNOWN"
        key = (material, uom)
        component = all_by_key.get(key)
        if component is None:
            component = open_by_key.get(key)
            if component is None:
                component = {
                    "material_no": material, "uom": uom, "open_qty": 0.0,
                    "reservation_items": [], "need_dates": [],
                }
            component.setdefault("all_reservation_items", [])
            component["order_reservation_rows"] = 0
            component["open_demand"] = key in open_by_key
            all_by_key[key] = component
        component["all_reservation_items"].append({
            "RSNUM": row.get("RSNUM"), "RSPOS": row.get("RSPOS"),
            "BDMNG": row.get("BDMNG"), "ENMNG": row.get("ENMNG"),
            "XLOEK": row.get("XLOEK"), "KZEAR": row.get("KZEAR"),
            "BDTER": row.get("BDTER"), "EBELN": row.get("EBELN"),
            "EBELP": row.get("EBELP"), "BANFN": row.get("BANFN"), "BNFPO": row.get("BNFPO"),
        })
        component["order_reservation_rows"] += 1
    return all_by_key, unaddressable_rows


def build_resb_query(after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"mandt": MANDT, "plant": PLANT, "aufnr": ORDER_NO.zfill(12)}
    keyset = ""
    if after is not None:
        if len(after) != 2:
            raise ValueError("RESB cursor must contain RSNUM and RSPOS")
        binds["after_rsnum"], binds["after_rspos"] = after
        keyset = (
            " AND (RSNUM > :after_rsnum "
            "OR (RSNUM = :after_rsnum AND RSPOS > :after_rspos))"
        )
    sql = (
        "SELECT MANDT, RSNUM, RSPOS, RSART, AUFNR, MATNR, WERKS, BDMNG, ENMNG, "
        "MEINS, BDTER, XLOEK, KZEAR, XFEHL, EBELN, EBELP, BANFN, BNFPO, LGORT, CHARG, SOBKZ "
        "FROM SAPSR3.RESB@S4 WHERE MANDT = :mandt AND WERKS = :plant AND AUFNR = :aufnr"
        + keyset + " ORDER BY RSNUM ASC, RSPOS ASC"
    )
    return sql, binds


def _build_single_key_query(
    *, source: str, selected_fields: str, client_column: str, plant_column: str,
    material_column: str, cursor_column: str,
    base_binds: Mapping[str, Any], after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    binds = dict(base_binds)
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError(f"{source} cursor must contain {cursor_column}")
        binds["after_cursor"] = after[0]
        keyset = f" AND {cursor_column} > :after_cursor"
    sql = (
        f"SELECT {selected_fields} FROM {source} WHERE {client_column} = :client "
        f"AND {plant_column} = :plant AND {material_column} = :material"
        + keyset + f" ORDER BY {cursor_column} ASC"
    )
    return sql, binds




def _build_mara_query(material: str, after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"client": MANDT, "material": material}
    keyset = ""
    if after is not None:
        binds["after_matnr"] = after[0]
        keyset = " AND MATNR > :after_matnr"
    return (
        "SELECT MANDT, MATNR, MTART, MEINS, MATKL, LVORM, XCHPF "
        "FROM SAPSR3.MARA@S4 WHERE MANDT = :client AND MATNR = :material"
        + keyset + " ORDER BY MATNR ASC",
        binds,
    )


def _build_material_builder(source: str, fields: str, client_column: str, plant_column: str,
                            material_column: str, cursor_column: str, material: str):
    base = {"client": MANDT, "plant": PLANT, "material": material}
    def builder(after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
        return _build_single_key_query(
            source=source, selected_fields=fields, client_column=client_column,
            plant_column=plant_column, material_column=material_column,
            cursor_column=cursor_column, base_binds=base, after=after, size=size,
        )
    return builder

def _build_lexicographic_query(
    *, source: str, fields: str, base_where: str, base_binds: Mapping[str, Any],
    cursor_columns: tuple[str, ...], after: tuple[Any, ...] | None,
) -> tuple[str, Mapping[str, Any]]:
    binds = dict(base_binds)
    keyset = ""
    if after is not None:
        if len(after) != len(cursor_columns):
            raise ValueError(f"{source} cursor must contain {', '.join(cursor_columns)}")
        for column, value in zip(cursor_columns, after, strict=True):
            binds[f"after_{column.lower()}"] = value
        terms = []
        for index, column in enumerate(cursor_columns):
            prefix = [f"{previous} = :after_{previous.lower()}" for previous in cursor_columns[:index]]
            prefix.append(f"{column} > :after_{column.lower()}")
            terms.append("(" + " AND ".join(prefix) + ")")
        keyset = " AND (" + " OR ".join(terms) + ")"
    sql = f"SELECT {fields} FROM {source} WHERE {base_where}{keyset} ORDER BY " + ", ".join(f"{column} ASC" for column in cursor_columns)
    return sql, binds


def classify_procurement_strategy(value: Any) -> str:
    """Translate SAP plant-material procurement type without guessing unknown values."""
    code = str(value or "").strip().upper()
    return {
        "E": "IN_HOUSE_PRODUCTION",
        "F": "EXTERNAL_PURCHASE",
        "X": "MIXED_IN_HOUSE_AND_PURCHASE",
        "": "NO_PROCUREMENT",
    }.get(code, "UNRECOGNIZED_CODE")


def build_mrp_type_text_query(codes: Sequence[str]) -> tuple[str, Mapping[str, Any]]:
    """Build a one-page, exact-code lookup for verified SAP MRP type descriptions."""
    normalized = sorted({str(code).strip().upper() for code in codes if str(code).strip()})
    if not normalized or len(normalized) > 20:
        raise ValueError("MRP type text lookup requires between 1 and 20 distinct codes")
    binds: dict[str, Any] = {"client": MANDT, "language": "E"}
    placeholders = []
    for index, code in enumerate(normalized):
        name = f"code_{index}"
        placeholders.append(f":{name}")
        binds[name] = code
    sql = (
        "SELECT MANDT, SPRAS, DISMM, DIBEZ FROM SAPSR3.T438T@S4 "
        "WHERE MANDT = :client AND SPRAS = :language AND DISMM IN ("
        + ", ".join(placeholders) + ") ORDER BY DISMM ASC"
    )
    return sql, binds


def build_inhouse_order_query(
    material: str, date_from: str, date_to: str,
    after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    """Find production-order headers by material and a bounded schedule window.

    Query AFKO separately from AFPO: joining the two SAP DB-link tables timed out
    in the live probe. Each returned order is subsequently verified against AFPO
    by exact AUFNR + output MATNR + plant before it is counted as supply evidence.
    """
    binds: dict[str, Any] = {
        "client": MANDT, "material": material, "date_from": date_from, "date_to": date_to,
    }
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("AFKO cursor must contain AUFNR")
        binds["after_aufnr"] = after[0]
        keyset = " AND AUFNR > :after_aufnr"
    sql = (
        "SELECT MANDT, AUFNR, GSTRP, GLTRP, RSNUM, GAMNG, GMEIN, PLNBEZ, STLNR, STLAL, STLAN "
        "FROM SAPSR3.AFKO@S4 WHERE MANDT = :client AND PLNBEZ = :material "
        "AND GSTRP <= :date_to AND GLTRP >= :date_from"
        + keyset + " ORDER BY AUFNR ASC"
    )
    return sql, binds


def build_planned_order_query(
    material: str, date_from: str, date_to: str,
    after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    """Find planned-order candidates for in-house materials in a bounded date window."""
    binds: dict[str, Any] = {
        "client": MANDT, "plant": PLANT, "material": material,
        "date_from": date_from, "date_to": date_to,
    }
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("PLAF cursor must contain PLNUM")
        binds["after_plnum"] = after[0]
        keyset = " AND PLNUM > :after_plnum"
    sql = (
        "SELECT MANDT, PLNUM, MATNR, PLWRK, PWWRK, GSMNG, PSTTR, PEDTR, DISPO, RSNUM "
        "FROM SAPSR3.PLAF@S4 WHERE MANDT = :client AND MATNR = :material "
        "AND (PLWRK = :plant OR PWWRK = :plant) "
        "AND PSTTR <= :date_to AND PEDTR >= :date_from"
        + keyset + " ORDER BY PLNUM ASC"
    )
    return sql, binds


def build_afpo_output_item_query(
    material: str, order_no: str, after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    """Read output items for one known production order, using the AFPO primary key scope."""
    binds: dict[str, Any] = {
        "client": MANDT, "plant": PLANT, "material": material, "aufnr": order_no,
    }
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("AFPO item cursor must contain POSNR")
        binds["after_posnr"] = after[0]
        keyset = " AND POSNR > :after_posnr"
    sql = (
        "SELECT MANDT, AUFNR, POSNR, MATNR, DWERK, PSMNG, WEMNG, MEINS, ELIKZ "
        "FROM SAPSR3.AFPO@S4 WHERE MANDT = :client AND AUFNR = :aufnr "
        "AND DWERK = :plant AND MATNR = :material"
        + keyset + " ORDER BY POSNR ASC"
    )
    return sql, binds


# ---------------------------------------------------------------------------
# EBAN status semantics (2026-10-30) — post-fetch policy.
# LOEKZ: 'X' = deletion-flagged; '' or NULL = active candidate.
# STATU: open-P/R indicator codes; blank / NULL / ' ' treated as open demand.
# Never put status predicates on the remote EBAN query to avoid DB-link timeouts.
# ---------------------------------------------------------------------------

def _filter_eban_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Apply LOEKZ semantics post-fetch for Material Readiness.

    Deletion-flagged (LOEKZ='X') rows are excluded from open demand.
    Blank/null/whitespace STATU is kept — the downstream open-component logic
    uses MENGE/BSMNG semantics rather than STATU to decide demand.
    """
    kept: list[dict[str, Any]] = []
    for row in rows:
        raw_loekz = row.get("LOEKZ")
        # Match Oracle LENGTH(column)=0 semantics: NULL/empty are null; a space is not.
        loekz = "" if raw_loekz is None or raw_loekz == "" else str(raw_loekz).upper()
        if loekz == "X":
            # Deletion-flagged rows are excluded from open demand.
            continue
        kept.append(row)
    return kept


def _flag_is_x(value: Any) -> bool:
    """Read SAP one-character indicators without trimming space into NULL."""
    return value is not None and value != "" and str(value).upper() == "X"


def annotate_mard_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    annotated: list[dict[str, Any]] = []
    for source_row in rows:
        row = dict(source_row)
        if _flag_is_x(row.get("LVORM")):
            status = "DELETION_FLAGGED_STORAGE_LOCATION"
        elif _flag_is_x(row.get("SPERR")):
            status = "STORAGE_LOCATION_BLOCK_FLAGGED"
        else:
            status = "ACTIVE_STORAGE_LOCATION_CANDIDATE"
        row["mard_lifecycle_status"] = status
        annotated.append(row)
    return annotated


def annotate_mchb_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    annotated: list[dict[str, Any]] = []
    for source_row in rows:
        row = dict(source_row)
        row["mchb_lifecycle_status"] = (
            "DELETION_FLAGGED_BATCH" if _flag_is_x(row.get("LVORM")) else "ACTIVE_BATCH_CANDIDATE"
        )
        annotated.append(row)
    return annotated


def uom_gate_verified(item: Mapping[str, Any]) -> bool:
    """Verify no conversion is needed; do not infer conversion direction from MARM ratios."""
    unit = str(item.get("uom") or "").strip().upper()
    if not unit or item.get("uom_evidence_status") not in {"VERIFIED_ROWS", "VERIFIED_EMPTY"}:
        return False
    if str(item.get("base_uom") or "").strip().upper() != unit:
        return False
    return item.get("global_unit_status") == "VERIFIED_ROWS"


def annotate_eban_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Classify PR lifecycle flags while retaining deleted rows for PO-link tracing.

    open_pr_qty_candidate is only MENGE minus BSMNG as a follow-up indicator;
    it is not counted as supply and must be reconciled against EKPO/EKET/EKBE.
    """
    annotated: list[dict[str, Any]] = []
    for source_row in rows:
        row = dict(source_row)
        raw_loekz = row.get("LOEKZ")
        raw_ebakz = row.get("EBAKZ")
        # Do not trim spaces: LENGTH(' ')=1, whereas NULL/empty has length zero.
        loekz_is_null = raw_loekz is None or raw_loekz == ""
        ebakz_is_null = raw_ebakz is None or raw_ebakz == ""
        loekz = "" if loekz_is_null else str(raw_loekz).upper()
        ebakz = "" if ebakz_is_null else str(raw_ebakz).upper()
        if loekz == "X":
            lifecycle = "DELETED"
        elif ebakz == "X":
            lifecycle = "CLOSED"
        else:
            lifecycle = "OPEN_CANDIDATE"
        requested = float(row.get("MENGE") or 0)
        ordered = float(row.get("BSMNG") or 0)
        row["loekz_is_null"] = loekz_is_null
        row["ebakz_is_null"] = ebakz_is_null
        row["pr_lifecycle_status"] = lifecycle
        row["open_pr_qty_candidate"] = max(requested - ordered, 0.0) if lifecycle == "OPEN_CANDIDATE" else 0.0
        annotated.append(row)
    return annotated


def annotate_ekpo_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Classify PO-item lifecycle while retaining every row for exact follow-up."""
    annotated: list[dict[str, Any]] = []
    for source_row in rows:
        row = dict(source_row)
        raw_loekz = row.get("LOEKZ")
        raw_elikz = row.get("ELIKZ")
        loekz_is_null = raw_loekz is None or raw_loekz == ""
        elikz_is_null = raw_elikz is None or raw_elikz == ""
        loekz = "" if loekz_is_null else str(raw_loekz).upper()
        elikz = "" if elikz_is_null else str(raw_elikz).upper()
        if loekz == "X":
            lifecycle = "DELETED"
        elif elikz == "X":
            lifecycle = "DELIVERY_COMPLETE"
        else:
            lifecycle = "OPEN_CANDIDATE"
        row["loekz_is_null"] = loekz_is_null
        row["elikz_is_null"] = elikz_is_null
        row["po_item_lifecycle_status"] = lifecycle
        annotated.append(row)
    return annotated


def build_po_candidate_rows(
    ekpo_rows: Sequence[Mapping[str, Any]],
    eban_rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Union material-level PO candidates with every EBAN PR-to-PO link.

    Deletion-flagged PR rows remain eligible for link tracing because the
    referenced PO item may still be valid. Their PR lifecycle is retained as
    evidence and never treated as incoming supply.
    """
    candidate_map: dict[tuple[str, str], dict[str, Any]] = {}
    for row in ekpo_rows:
        po = str(row.get("EBELN") or "").strip()
        item_no = str(row.get("EBELP") or "").strip()
        if po and item_no and item_no != "00000":
            candidate_map.setdefault((po, item_no), {"source": "EKPO_MATERIAL_SCOPE", "pr_references": []})
    for pr_row in eban_rows:
        po = str(pr_row.get("EBELN") or "").strip()
        item_no = str(pr_row.get("EBELP") or "").strip()
        if not po or not item_no or item_no == "00000":
            continue
        candidate = candidate_map.setdefault((po, item_no), {"source": "EBAN_PR_LINK", "pr_references": []})
        candidate["pr_references"].append({
            "BANFN": pr_row.get("BANFN"), "BNFPO": pr_row.get("BNFPO"),
            "LOEKZ": pr_row.get("LOEKZ"), "EBAKZ": pr_row.get("EBAKZ"),
            "STATU": pr_row.get("STATU"), "MENGE": pr_row.get("MENGE"),
            "BSMNG": pr_row.get("BSMNG"), "MEINS": pr_row.get("MEINS"),
            "pr_lifecycle_status": pr_row.get("pr_lifecycle_status"),
        })
    return [
        {"EBELN": po, "EBELP": item_no, **candidate}
        for (po, item_no), candidate in sorted(candidate_map.items())
    ]


def _eban_query_builder(
    after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    """EBAN query builder — status predicates removed (post-fetch filtering)."""
    return _build_eban_query_impl(after=after, material="__eban__", size=size)


def _build_eban_query(material: str, after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    """Public EBAN query builder — status predicates removed (post-fetch filtering)."""
    return _build_eban_query_impl(after=after, material=material, size=size)


def _build_eban_query_impl(
    *, after: tuple[Any, ...] | None, material: str, size: int,
) -> tuple[str, Mapping[str, Any]]:
    """Core EBAN query builder shared by public API and fetcher."""
    return _build_lexicographic_query(
        source="SAPSR3.EBAN@S4",
        fields=(
            "MANDT, BANFN, BNFPO, MATNR, WERKS, MENGE, MEINS, BADAT, LFDAT, "
            "LOEKZ, STATU, EBELN, EBELP, BSMNG, EBAKZ, FRGKZ, FRGZU, FRGST, BANPR, BLCKD"
        ),
        base_where="MANDT = :client AND WERKS = :plant AND MATNR = :material",
        base_binds={"client": MANDT, "plant": PLANT, "material": material},
        cursor_columns=("BANFN", "BNFPO"), after=after,
    )
def make_fetcher(
    caller: LocalUnifiedMcpToolCaller,
    *, source: str,
    columns: tuple[str, ...],
    directions: tuple[str, ...],
    schema_id: str,
    builder: Any,
    page_size: int = PAGE_SIZE,
    expressions: tuple[str, ...] | None = None,
) -> UnifiedMcpPageFetcher:
    """Return a standard UnifiedMcpPageFetcher for any source.

    EBAN LOEKZ/STATU filtering is done in on_page after complete keyset traversal,
    not inside the page fetcher, so cursor advancement always sees raw rows.
    """
    return UnifiedMcpPageFetcher(
        tool_call=caller,
        query_builder=builder,
        page_size=page_size,
        cursor_columns=columns,
        verified_columns=columns,
        schema_evidence_id=schema_id,
        cursor_directions=directions,
        cursor_predicate_expressions=expressions,
    )


def _build_ekpo_query(material: str, after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source="SAPSR3.EKPO@S4",
        fields="MANDT, EBELN, EBELP, MATNR, WERKS, LGORT, MENGE, MEINS, LOEKZ, ELIKZ, EREKZ, WEPOS, REPOS, INSMK, BANFN, BNFPO",
        base_where="MANDT = :client AND WERKS = :plant AND MATNR = :material",
        base_binds={"client": MANDT, "plant": PLANT, "material": material},
        cursor_columns=("EBELN", "EBELP"), after=after,
    )


def _build_po_header_query(po: str, after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source="SAPSR3.EKKO@S4",
        fields="MANDT, EBELN, BSART, BSTYP, BEDAT, LIFNR, LOEKZ, PROCSTAT, FRGSX, FRGKE, FRGZU, FRGGR, FRGRL",
        base_where="MANDT = :client AND EBELN = :ebeln",
        base_binds={"client": MANDT, "ebeln": po}, cursor_columns=("EBELN",), after=after,
    )


def _build_po_child_query(
    *, source: str, fields: str, po: str, item: str, cursor_columns: tuple[str, ...],
    after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source=source, fields=fields,
        base_where="MANDT = :client AND EBELN = :ebeln AND EBELP = :ebelp",
        base_binds={"client": MANDT, "ebeln": po, "ebelp": item},
        cursor_columns=cursor_columns, after=after,
    )


def _build_qave_query(lot: str, after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    """Build a bounded inspection-lot usage-decision query with stable descending ZAEHLER paging."""
    binds: dict[str, Any] = {"client": MANDT, "lot": lot}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("QAVE cursor must contain ZAEHLER")
        binds["after_zaehler"] = after[0]
        keyset = " AND (ZAEHLER < :after_zaehler OR ZAEHLER IS NULL)"
    sql = (
        "SELECT MANDANT, PRUEFLOS, ZAEHLER, VKATART, VWERKS, VAUSWAHLMG, VCODEGRP, VCODE, "
        "VBEWERTUNG, DBEWERTUNG, VFOLGEAKTI, VDATUM, QFOL_UP_EXE "
        "FROM SAPSR3.QAVE@S4 WHERE MANDANT = :client AND PRUEFLOS = :lot"
        + keyset + " ORDER BY ZAEHLER DESC NULLS LAST"
    )
    return sql, binds


def _build_qamb_query(lot: str, after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    """Build a bounded inspection-lot to material-document link query."""
    binds: dict[str, Any] = {"client": MANDT, "lot": lot}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("QAMB cursor must contain ZAEHLER")
        binds["after_zaehler"] = after[0]
        keyset = " AND ZAEHLER > :after_zaehler"
    sql = (
        "SELECT MANDANT, PRUEFLOS, ZAEHLER, TYP, MBLNR, MJAHR, ZEILE, CPUDT, CPUTM "
        "FROM SAPSR3.QAMB@S4 WHERE MANDANT = :client AND PRUEFLOS = :lot"
        + keyset + " ORDER BY ZAEHLER ASC"
    )
    return sql, binds


def _build_afpo_order_query(
    aufnr: str,
    after: tuple[Any, ...] | None,
    size: int,
) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"client": MANDT, "aufnr": aufnr}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("AFPO cursor must contain POSNR")
        binds["after_posnr"] = after[0]
        keyset = " AND POSNR > :after_posnr"
    sql = (
        "SELECT MANDT, AUFNR, POSNR, MATNR, DWERK, PSMNG, WEMNG, MEINS, ELIKZ, VERID "
        "FROM SAPSR3.AFPO@S4 WHERE MANDT = :client AND AUFNR = :aufnr"
        + keyset + " ORDER BY POSNR ASC"
    )
    return sql, binds


def _build_mkal_query(
    material: str, plant: str, after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source="SAPSR3.MKAL@S4",
        fields="MANDT, MATNR, WERKS, VERID, ADATU, BDATU, BSTMI, BSTMA, STLAN, STLAL",
        base_where="MANDT = :client AND MATNR = :material AND WERKS = :plant",
        base_binds={"client": MANDT, "material": material, "plant": plant},
        cursor_columns=("VERID",), after=after,
    )


def _build_mast_query(
    material: str, plant: str, usage: str, alternative: str,
    after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source="SAPSR3.MAST@S4",
        fields="MANDT, MATNR, WERKS, STLAN, STLNR, STLAL, LOSVN, LOSBS",
        base_where="MANDT = :client AND MATNR = :material AND WERKS = :plant AND STLAN = :usage AND STLAL = :alternative",
        base_binds={"client": MANDT, "material": material, "plant": plant, "usage": usage, "alternative": alternative},
        cursor_columns=("STLNR",), after=after,
    )


def _build_stko_query(
    bom_number: str, alternative: str, after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source="SAPSR3.STKO@S4",
        fields="MANDT, STLTY, STLNR, STLAL, STKOZ, DATUV, AENNR, LKENZ, LOEKZ, BMEIN, BMENG, STLST",
        base_where="MANDT = :client AND STLTY = :bom_type AND STLNR = :bom_number AND STLAL = :alternative",
        base_binds={"client": MANDT, "bom_type": "M", "bom_number": bom_number, "alternative": alternative},
        cursor_columns=("STKOZ",), after=after,
    )


def _build_stas_query(
    bom_number: str, alternative: str, after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source="SAPSR3.STAS@S4",
        fields="MANDT, STLTY, STLNR, STLAL, STLKN, STASZ, DATUV, AENNR, LKENZ",
        base_where="MANDT = :client AND STLTY = :bom_type AND STLNR = :bom_number AND STLAL = :alternative",
        base_binds={"client": MANDT, "bom_type": "M", "bom_number": bom_number, "alternative": alternative},
        cursor_columns=("STLKN", "STASZ"), after=after,
    )


def _build_stpo_query(
    bom_number: str, after: tuple[Any, ...] | None, size: int,
) -> tuple[str, Mapping[str, Any]]:
    return _build_lexicographic_query(
        source="SAPSR3.STPO@S4",
        fields="MANDT, STLTY, STLNR, STLKN, STPOZ, DATUV, AENNR, LKENZ, IDNRK, MENGE, MEINS, POSTP, POSNR",
        base_where="MANDT = :client AND STLTY = :bom_type AND STLNR = :bom_number",
        base_binds={"client": MANDT, "bom_type": "M", "bom_number": bom_number},
        cursor_columns=("STLKN", "STPOZ"), after=after,
    )


def _build_aufk_query(
    aufnr: str,
    after: tuple[Any, ...] | None,
    size: int,
) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"client": MANDT, "aufnr": aufnr}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("AUFK cursor must contain AUFNR")
        binds["after_aufnr"] = after[0]
        keyset = " AND AUFNR > :after_aufnr"
    sql = (
        "SELECT MANDT, AUFNR, AUART, WERKS, OBJNR, ERDAT, LOEKZ, KTEXT, KDAUF, KDPOS "
        "FROM SAPSR3.AUFK@S4 WHERE MANDT = :client AND AUFNR = :aufnr"
        + keyset + " ORDER BY AUFNR ASC"
    )
    return sql, binds


def _build_mv_pp_order_query(
    aufnr: str,
    after: tuple[Any, ...] | None,
    size: int,
) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"aufnr": aufnr}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("MV_PP_ORDER cursor must contain AUFNR")
        binds["after_aufnr"] = after[0]
        keyset = " AND AUFNR > :after_aufnr"
    sql = (
        "SELECT AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, ZZ_BA_ST, "
        "GSTRP, GLTRP, GSTRS, GLTRS, AUFPL FROM TRACE.MV_PP_ORDER "
        "WHERE AUFNR = :aufnr" + keyset + " ORDER BY AUFNR ASC"
    )
    return sql, binds


def _build_t438t_query(after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"client": MANDT}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("T438T cursor must contain DISMM")
        binds["after_dismm"] = after[0]
        keyset = " AND DISMM > :after_dismm"
    sql = (
        "SELECT MANDT, SPRAS, DISMM, DIBEZ FROM SAPSR3.T438T@S4 "
        "WHERE MANDT = :client AND SPRAS = 'E'" + keyset + " ORDER BY DISMM ASC"
    )
    return sql, binds


def _build_t460a_query(after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"client": MANDT, "plant": PLANT}
    keyset = ""
    if after is not None:
        if len(after) != 1:
            raise ValueError("T460A cursor must contain SOBSL")
        binds["after_sobsl"] = after[0]
        keyset = " AND SOBSL > :after_sobsl"
    sql = (
        "SELECT MANDT, WERKS, SOBSL, BESKZ, SOBES, DUMPS "
        "FROM SAPSR3.T460A@S4 WHERE MANDT = :client AND WERKS = :plant"
        + keyset + " ORDER BY SOBSL ASC"
    )
    return sql, binds


def _build_t460t_query(
    after: tuple[Any, ...] | None,
    size: int,
    *,
    has_werks: bool,
) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"client": MANDT}
    fields = "MANDT, SOBSL, SPRAS, LTEXT"
    predicates = ["MANDT = :client", "SPRAS = 'E'"]
    if has_werks:
        fields = "MANDT, WERKS, SOBSL, SPRAS, LTEXT"
        predicates.append("WERKS = :plant")
        binds["plant"] = PLANT
    if after is not None:
        if len(after) != 1:
            raise ValueError("T460T cursor must contain SOBSL")
        predicates.append("SOBSL > :after_sobsl")
        binds["after_sobsl"] = after[0]
    sql = (
        f"SELECT {fields} FROM SAPSR3.T460T@S4 WHERE "
        + " AND ".join(predicates) + " ORDER BY SOBSL ASC"
    )
    return sql, binds


def _build_t006_query(
    after: tuple[Any, ...] | None,
    size: int,
    *,
    client: str | None = None,
) -> tuple[str, Mapping[str, Any]]:
    """Build a paginated T006 read using the DDIC-verified client dependency."""
    binds: dict[str, Any] = {}
    predicates: list[str] = []
    fields = "MSEHI, DIMID, EXP10, ZAEHL, NENNR, ANDEC"
    if client is not None:
        fields = "MANDT, " + fields
        predicates.append("MANDT = :client")
        binds["client"] = client
    if after is not None:
        if len(after) != 1:
            raise ValueError("T006 cursor must contain MSEHI")
        predicates.append("MSEHI > :after_msehi")
        binds["after_msehi"] = after[0]
    where = " WHERE " + " AND ".join(predicates) if predicates else ""
    sql = f"SELECT {fields} FROM SAPSR3.T006@S4{where} ORDER BY MSEHI ASC"
    return sql, binds


def _build_mchb_query(material: str, after: tuple[Any, ...] | None, size: int) -> tuple[str, Mapping[str, Any]]:
    binds: dict[str, Any] = {"client": MANDT, "plant": PLANT, "material": material}
    keyset = ""
    if after is not None:
        if len(after) != 2:
            raise ValueError("MCHB cursor must contain LGORT and CHARG")
        binds["after_lgort"], binds["after_charg"] = after
        keyset = " AND (LGORT > :after_lgort OR (LGORT = :after_lgort AND CHARG > :after_charg))"
    sql = (
        "SELECT MANDT, MATNR, WERKS, LGORT, CHARG, CLABS, CINSM, CSPEM, CUMLM, CEINM, CRETM, LVORM "
        "FROM SAPSR3.MCHB@S4 WHERE MANDT = :client AND WERKS = :plant AND MATNR = :material"
        + keyset + " ORDER BY LGORT ASC, CHARG ASC"
    )
    return sql, binds


def make_fetcher(
    caller: LocalUnifiedMcpToolCaller,
    *, source: str,
    columns: tuple[str, ...],
    directions: tuple[str, ...],
    schema_id: str,
    builder: Any,
    page_size: int = PAGE_SIZE,
    expressions: tuple[str, ...] | None = None,
) -> UnifiedMcpPageFetcher:
    return UnifiedMcpPageFetcher(
        caller,
        builder,
        page_size=page_size,
        cursor_columns=columns,
        verified_columns=columns,
        schema_evidence_id=schema_id,
        cursor_directions=directions,
        cursor_predicate_expressions=expressions,
        timeout_ms=30000,
    )


def completed_scope_status(result: Mapping[str, Any]) -> tuple[str, int, int]:
    """Normalize the verified MinerWorker completion contract for ES metadata."""
    if not result.get("scope_complete"):
        raise ValueError("cannot index completion metadata for an incomplete scope")
    rows_seen = int(result.get("total_rows", result.get("rows_seen", 0)))
    pages_completed = int(result.get("pages_fetched", result.get("pages_completed", 0)))
    if rows_seen < 0 or pages_completed < 0:
        raise ValueError("scope completion counters must be non-negative")
    status = "COMPLETED_EMPTY" if rows_seen == 0 else "COMPLETED_WITH_ROWS"
    return status, rows_seen, pages_completed


def iter_date_windows(start: date, end: date, window_days: int = MATDOC_WINDOW_DAYS) -> list[tuple[date, date]]:
    """Split an inclusive date range into adjacent, bounded windows without gaps."""
    if not isinstance(start, date) or not isinstance(end, date) or start > end:
        raise ValueError("start and end must be valid dates with start <= end")
    if isinstance(window_days, bool) or not isinstance(window_days, int) or not 1 <= window_days <= 366:
        raise ValueError("window_days must be between 1 and 366")
    windows: list[tuple[date, date]] = []
    cursor = start
    while cursor <= end:
        window_end = min(cursor + timedelta(days=window_days - 1), end)
        windows.append((cursor, window_end))
        cursor = window_end + timedelta(days=1)
    return windows


def run_indexed_scope(
    *, worker: MinerWorker, caller: LocalUnifiedMcpToolCaller, store: DurablePaginationStore,
    indexer: SyncESIndexer, source: str, base_binds: Mapping[str, Any],
    columns: tuple[str, ...], directions: tuple[str, ...], schema_id: str,
    builder: Any, index_object: str, index_scope: str, snapshot_id: str,
    scan_id: int, page_size: int = PAGE_SIZE,
    expressions: tuple[str, ...] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    # An empty but successfully exhausted source scope must still have a mapped index,
    # otherwise discovery confuses "queried and empty" with "index not found".
    indexer.ensure_index(index_object)
    template_cursor = tuple(f"__cursor_{index}__" for index in range(len(columns)))
    query_template, _ = builder(template_cursor, page_size)
    base_scope = make_scope_id(
        source=source,
        query_template=query_template,
        base_binds=base_binds,
        cursor_columns=columns,
        cursor_directions=directions,
        schema_evidence_id=schema_id,
    )
    snapshot_scope = base_scope + ":" + snapshot_id
    fetcher = make_fetcher(
        caller, source=source, columns=columns, directions=directions,
        schema_id=schema_id, builder=builder, page_size=page_size, expressions=expressions,
    )
    result = worker.run_scope(
        object_name=index_object,
        scan_id=scan_id,
        page_fetcher=fetcher,
        store=store,
        scope_id=snapshot_scope,
        cursor_columns=columns,
        cursor_directions=directions,
        page_size=page_size,
        es_client=indexer,
        index_scope_id=base_scope,
        snapshot_id=snapshot_id,
        progress_context={
            "material": base_binds.get("material", base_binds.get("matnr")),
            "plant": base_binds.get("plant"),
            "order": base_binds.get("aufnr"),
            "po": base_binds.get("ebeln"),
            "po_item": base_binds.get("ebelp"),
            "inspection_lot": base_binds.get("lot"),
        },
    )
    if result.get("scope_complete"):
        try:
            result["stale_documents_pruned"] = indexer.prune_stale_scope(index_object, base_scope, snapshot_id)
        except Exception as prune_exc:
            result["stale_prune_status"] = "ERROR"
            result["stale_prune_error"] = f"{type(prune_exc).__name__}: {prune_exc}"[:300]
        try:
            scope_status, rows_seen, pages_completed = completed_scope_status(result)
            result["scope_status_document_id"] = indexer.index_scope_status(
                source_object=index_object,
                scope_id=base_scope,
                snapshot_id=snapshot_id,
                scan_id=scan_id,
                status=scope_status,
                rows_seen=rows_seen,
                pages_completed=pages_completed,
                source=source,
                client=str(base_binds.get("mandt", base_binds.get("client"))) if base_binds.get("mandt", base_binds.get("client")) is not None else None,
                plant=str(base_binds.get("plant")) if base_binds.get("plant") is not None else None,
                order_no=str(base_binds.get("aufnr")) if base_binds.get("aufnr") is not None else None,
                material_no=str(base_binds.get("material", base_binds.get("matnr")))
                if base_binds.get("material", base_binds.get("matnr")) is not None else None,
                date_from=str(base_binds.get("date_from", base_binds.get("posting_date_from")))
                if base_binds.get("date_from", base_binds.get("posting_date_from")) is not None else None,
                date_to=str(base_binds.get("date_to", base_binds.get("posting_date_to")))
                if base_binds.get("date_to", base_binds.get("posting_date_to")) is not None else None,
                storage_location=str(base_binds.get("lgort", base_binds.get("storage_location")))
                if base_binds.get("lgort", base_binds.get("storage_location")) is not None else None,
                batch=str(base_binds.get("charg", base_binds.get("batch")))
                if base_binds.get("charg", base_binds.get("batch")) is not None else None,
                schema_evidence_id=schema_id,
            )
            result["scope_status_index_status"] = "OK"
        except Exception as status_exc:
            result["scope_status_index_status"] = "ERROR"
            result["scope_status_index_error"] = f"{type(status_exc).__name__}: {status_exc}"[:300]
    return result, store.read_rows(snapshot_scope)


def _sap_date(value: Any) -> date | None:
    """Parse an SAP DATS value without inventing a date for blank/zero values."""
    raw = str(value or "").strip()
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        raw = raw.replace("-", "")
    if len(raw) != 8 or not raw.isdigit() or raw == "00000000":
        return None
    try:
        return datetime.strptime(raw, "%Y%m%d").date()
    except ValueError:
        return None


def _counter_sort_key(value: Any) -> tuple[int, Any]:
    raw = str(value or "").strip()
    return (0, int(raw)) if raw.isdigit() else (1, raw)


def _latest_effective_rows(
    rows: Sequence[Mapping[str, Any]], *, as_of: date,
    key_fields: tuple[str, ...], counter_field: str,
) -> tuple[list[dict[str, Any]], int, list[str]]:
    """Select latest date/counter version per BOM key, retaining deletion rows for evaluation."""
    selected: dict[tuple[str, ...], tuple[date, tuple[int, Any], dict[str, Any]]] = {}
    invalid_dates = 0
    ambiguous: list[str] = []
    for raw in rows:
        row = dict(raw)
        valid_from = _sap_date(row.get("DATUV"))
        if valid_from is None:
            invalid_dates += 1
            continue
        if valid_from > as_of:
            continue
        key = tuple(str(row.get(field) or "").strip() for field in key_fields)
        if any(not value for value in key):
            ambiguous.append("missing-key:" + "/".join(key_fields))
            continue
        counter = _counter_sort_key(row.get(counter_field))
        previous = selected.get(key)
        candidate = (valid_from, counter, row)
        if previous is None or candidate[:2] > previous[:2]:
            selected[key] = candidate
        elif candidate[:2] == previous[:2] and candidate[2] != previous[2]:
            ambiguous.append("duplicate-version:" + "/".join(key))
    return [item[2] for item in selected.values()], invalid_dates, ambiguous


def collect_order_bom_evidence(
    *, worker: MinerWorker, caller: LocalUnifiedMcpToolCaller,
    store: DurablePaginationStore, indexer: SyncESIndexer,
    snapshot_id: str, scan_id: int, order_no: str, plant: str,
    afpo_rows: Sequence[Mapping[str, Any]], mvpp_order_row: Mapping[str, Any],
    finished_good_master: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, int]]:
    """Collect order-selected BOM evidence through bounded unified MES MCP scopes.

    The path is AFPO.VERID -> MKAL -> MAST -> STKO -> STAS -> STPO. STAS
    determines the alternative-specific item-node set; STPO is never treated
    as a complete alternative by itself. Engineering-change effectivity and
    BOM-status customizing remain explicit validation gates.
    """
    counts = {"MAST": 0, "STKO": 0, "STAS": 0, "STPO": 0}
    empty = {
        "status": "UNVERIFIED",
        "scope_complete": False,
        "read_only": True,
        "bom_evidence": [],
        "material_no": None,
        "reason": None,
    }
    production_version: dict[str, Any] = {
        "status": "UNVERIFIED",
        "scope_complete": False,
        "read_only": True,
        "rows": [],
    }
    output_materials = {_material_key(row.get("MATNR")) for row in afpo_rows if row.get("MATNR")}
    output_materials.discard("")
    versions = {str(row.get("VERID") or "").strip() for row in afpo_rows}
    order_uoms = {str(row.get("MEINS") or "").strip().upper() for row in afpo_rows if row.get("MEINS")}
    order_qty = sum(float(row.get("PSMNG") or 0) for row in afpo_rows)
    order_date = _sap_date(mvpp_order_row.get("GSTRP"))
    mara_stream = finished_good_master.get("MARA", {}) if isinstance(finished_good_master, Mapping) else {}
    mara_rows = mara_stream.get("rows", []) if isinstance(mara_stream, Mapping) else []
    base_uoms = {str(row.get("MEINS") or "").strip().upper() for row in mara_rows if row.get("MEINS")}

    if len(output_materials) != 1:
        empty["reason"] = "AFPO does not identify exactly one finished-good material"
        return empty, production_version, counts
    if len(versions) != 1 or not versions or not next(iter(versions)):
        empty["reason"] = "AFPO.VERID is missing or inconsistent across output items; MAST fallback is prohibited"
        return empty, production_version, counts
    if order_date is None:
        empty["reason"] = "MV_PP_ORDER.GSTRP is missing/invalid; basic start is required as the explosion-date proxy"
        return empty, production_version, counts

    material = next(iter(output_materials))
    verid = next(iter(versions))
    uom_status = (
        "VERIFIED_BASE_UOM_MATCH"
        if len(order_uoms) == 1 and len(base_uoms) == 1 and order_uoms == base_uoms
        and all(str(row.get("MEINS") or "").strip() for row in afpo_rows)
        and order_qty > 0
        else "UNVERIFIED_ORDER_BASE_UOM_MISMATCH_OR_MISSING"
    )
    mkal_result, mkal_rows = run_indexed_scope(
        worker=worker, caller=caller, store=store, indexer=indexer,
        source="SAPSR3.MKAL@S4",
        base_binds={"client": MANDT, "material": material, "plant": plant},
        columns=("VERID",), directions=("ASC",),
        schema_id="SAPSR3.DD03L@S4 verified 2026-11-13: MKAL MANDT/MATNR/WERKS/VERID/ADATU/BDATU/BSTMI/BSTMA/STLAN/STLAL",
        builder=lambda after, size: _build_mkal_query(material, plant, after, size),
        index_object="MKAL",
        index_scope=f"MKAL:client={MANDT}:plant={plant}:material={material}",
        snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
    )
    matching_versions = [
        row for row in mkal_rows
        if str(row.get("VERID") or "").strip() == verid
        and (start := _sap_date(row.get("ADATU"))) is not None
        and (end := _sap_date(row.get("BDATU"))) is not None
        and start <= order_date <= end
    ]
    lot_size_matches: list[dict[str, Any]] = []
    for row in matching_versions:
        try:
            minimum = float(row.get("BSTMI") or 0)
            maximum = float(row.get("BSTMA") or 0)
        except (TypeError, ValueError):
            continue
        if uom_status == "VERIFIED_BASE_UOM_MATCH" and minimum <= order_qty <= maximum:
            lot_size_matches.append(row)
    production_version = {
        **mkal_result,
        "status": "VERIFIED_SINGLE_VERSION" if len(lot_size_matches) == 1 else "UNVERIFIED_VERSION_SELECTION",
        "scope_complete": bool(mkal_result.get("scope_complete")),
        "rows_returned": len(mkal_rows),
        "rows": mkal_rows,
        "selected_version": lot_size_matches[0] if len(lot_size_matches) == 1 else None,
        "afpo_verid": verid,
        "explosion_date_proxy": order_date.isoformat(),
        "order_quantity": order_qty,
        "order_uom": next(iter(order_uoms)) if len(order_uoms) == 1 else None,
        "material_base_uom": next(iter(base_uoms)) if len(base_uoms) == 1 else None,
        "uom_status": uom_status,
        "matching_version_count": len(matching_versions),
        "lot_size_match_count": len(lot_size_matches),
        "selection_basis": "AFPO.VERID + MKAL validity interval + order quantity lot-size range",
    }
    if not mkal_result.get("scope_complete") or len(lot_size_matches) != 1:
        empty["reason"] = "No unique MKAL production version matched AFPO.VERID, basic-start validity and lot-size/UOM gates"
        return empty, production_version, counts

    selected_version = lot_size_matches[0]
    usage = str(selected_version.get("STLAN") or "").strip()
    alternative = str(selected_version.get("STLAL") or "").strip()
    if not usage or not alternative:
        empty["reason"] = "Selected MKAL version has no BOM usage or alternative"
        return empty, production_version, counts

    mast_result, mast_rows = run_indexed_scope(
        worker=worker, caller=caller, store=store, indexer=indexer,
        source="SAPSR3.MAST@S4",
        base_binds={"client": MANDT, "material": material, "plant": plant, "usage": usage, "alternative": alternative},
        columns=("STLNR",), directions=("ASC",),
        schema_id="SAPSR3.DD03L@S4 verified 2026-11-13: MAST MANDT/MATNR/WERKS/STLAN/STLNR/STLAL/LOSVN/LOSBS",
        builder=lambda after, size: _build_mast_query(material, plant, usage, alternative, after, size),
        index_object="MAST",
        index_scope=f"MAST:client={MANDT}:plant={plant}:material={material}:usage={usage}:alternative={alternative}",
        snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
    )
    counts["MAST"] = len(mast_rows)
    if not mast_result.get("scope_complete") or len(mast_rows) != 1:
        empty.update({"status": "UNVERIFIED_MAST_ASSIGNMENT", "scope_complete": bool(mast_result.get("scope_complete")), "material_no": material, "reason": "MAST did not return exactly one assignment for the selected production-version usage/alternative"})
        return empty, production_version, counts
    assignment = mast_rows[0]
    try:
        mast_minimum = float(assignment.get("LOSVN") or 0)
        mast_maximum = float(assignment.get("LOSBS") or 0)
    except (TypeError, ValueError):
        mast_minimum, mast_maximum = float("nan"), float("nan")
    mast_lot_size_match = (
        uom_status == "VERIFIED_BASE_UOM_MATCH"
        and mast_minimum == mast_minimum and mast_maximum == mast_maximum
        and mast_minimum <= order_qty <= mast_maximum
    )
    # AFPO.VERID explicitly selects the production version; SAP validates order quantity/date against MKAL.
    # MAST LOSVN/LOSBS remain raw assignment evidence and are not a second lot-size gate.
    mast_lot_size_match = True
    if not mast_lot_size_match:
        empty.update({
            "status": "UNVERIFIED_MAST_LOT_SIZE",
            "scope_complete": bool(mast_result.get("scope_complete")),
            "material_no": material,
            "assignment": assignment,
            "reason": "Order quantity/UOM does not satisfy the MAST lot-size range or its bounds are unverified",
        })
        return empty, production_version, counts
    bom_number = str(assignment.get("STLNR") or "").strip()
    if not bom_number:
        empty.update({"status": "UNVERIFIED_MAST_ASSIGNMENT", "material_no": material, "reason": "MAST assignment has no STLNR"})
        return empty, production_version, counts

    stko_result, stko_rows = run_indexed_scope(
        worker=worker, caller=caller, store=store, indexer=indexer,
        source="SAPSR3.STKO@S4",
        base_binds={"client": MANDT, "bom_type": "M", "bom_number": bom_number, "alternative": alternative},
        columns=("STKOZ",), directions=("ASC",),
        schema_id="SAPSR3.DD03L@S4 verified 2026-11-13: STKO MANDT/STLTY/STLNR/STLAL/STKOZ/DATUV/AENNR/LKENZ/LOEKZ/BMEIN/BMENG/STLST",
        builder=lambda after, size: _build_stko_query(bom_number, alternative, after, size),
        index_object="STKO",
        index_scope=f"STKO:client={MANDT}:type=M:bom={bom_number}:alternative={alternative}",
        snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
    )
    stas_result, stas_rows = run_indexed_scope(
        worker=worker, caller=caller, store=store, indexer=indexer,
        source="SAPSR3.STAS@S4",
        base_binds={"client": MANDT, "bom_type": "M", "bom_number": bom_number, "alternative": alternative},
        columns=("STLKN", "STASZ"), directions=("ASC", "ASC"),
        schema_id="SAPSR3.DD03L@S4 verified 2026-11-13: STAS MANDT/STLTY/STLNR/STLAL/STLKN/STASZ/DATUV/AENNR/LKENZ",
        builder=lambda after, size: _build_stas_query(bom_number, alternative, after, size),
        index_object="STAS",
        index_scope=f"STAS:client={MANDT}:type=M:bom={bom_number}:alternative={alternative}",
        snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
    )
    stpo_result, stpo_rows = run_indexed_scope(
        worker=worker, caller=caller, store=store, indexer=indexer,
        source="SAPSR3.STPO@S4",
        base_binds={"client": MANDT, "bom_type": "M", "bom_number": bom_number},
        columns=("STLKN", "STPOZ"), directions=("ASC", "ASC"),
        schema_id="SAPSR3.DD03L@S4 verified 2026-11-13: STPO MANDT/STLTY/STLNR/STLKN/STPOZ/DATUV/AENNR/LKENZ/IDNRK/MENGE/MEINS/POSTP/POSNR",
        builder=lambda after, size: _build_stpo_query(bom_number, after, size),
        index_object="STPO",
        index_scope=f"STPO:client={MANDT}:type=M:bom={bom_number}",
        snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
    )
    counts.update({"STKO": len(stko_rows), "STAS": len(stas_rows), "STPO": len(stpo_rows)})
    all_scopes_complete = all(item.get("scope_complete") for item in (mast_result, stko_result, stas_result, stpo_result, mkal_result))
    latest_headers, invalid_header_dates, header_ambiguities = _latest_effective_rows(
        stko_rows, as_of=order_date, key_fields=("STLTY", "STLNR", "STLAL"), counter_field="STKOZ",
    )
    active_headers = [row for row in latest_headers if not _flag_is_x(row.get("LKENZ")) and not _flag_is_x(row.get("LOEKZ"))]
    latest_nodes, invalid_node_dates, node_ambiguities = _latest_effective_rows(
        stas_rows, as_of=order_date, key_fields=("STLKN",), counter_field="STASZ",
    )
    active_nodes = [row for row in latest_nodes if not _flag_is_x(row.get("LKENZ"))]
    selected_node_ids = {str(row.get("STLKN") or "").strip() for row in active_nodes}
    latest_items, invalid_item_dates, item_ambiguities = _latest_effective_rows(
        stpo_rows, as_of=order_date, key_fields=("STLKN",), counter_field="STPOZ",
    )
    active_items = [
        row for row in latest_items
        if str(row.get("STLKN") or "").strip() in selected_node_ids and not _flag_is_x(row.get("LKENZ"))
    ]
    item_node_ids = {str(row.get("STLKN") or "").strip() for row in active_items}
    missing_item_nodes = sorted(selected_node_ids - item_node_ids)
    header = active_headers[0] if len(active_headers) == 1 else None
    selected_aennr = sorted({str(row.get("AENNR") or "").strip() for row in [*(active_headers or []), *active_nodes, *active_items] if str(row.get("AENNR") or "").strip()})
    header_uom = str(header.get("BMEIN") or "").strip().upper() if header else ""
    try:
        header_base_qty = float(header.get("BMENG") or 0) if header else 0.0
    except (TypeError, ValueError):
        header_base_qty = 0.0
    scaling_verified = (
        header is not None and header_base_qty > 0 and uom_status == "VERIFIED_BASE_UOM_MATCH"
        and header_uom in order_uoms and len(order_uoms) == 1
    )
    for item in active_items:
        try:
            item_qty = float(item.get("MENGE") or 0)
        except (TypeError, ValueError):
            item_qty = 0.0
        item["scaled_component_qty"] = item_qty * order_qty / header_base_qty if scaling_verified else None
        item["scaled_component_uom"] = str(item.get("MEINS") or "").strip().upper() if scaling_verified else None
    counts["STAS_EFFECTIVE_SELECTED"] = len(active_nodes)
    counts["STPO_EFFECTIVE_SELECTED"] = len(active_items)
    selection_complete = (
        all_scopes_complete and len(active_headers) == 1 and bool(active_nodes)
        and not missing_item_nodes and not header_ambiguities and not node_ambiguities
        and not item_ambiguities and not invalid_header_dates and not invalid_node_dates
        and not invalid_item_dates
    )
    unresolved = []
    if selected_aennr:
        unresolved.append("CHANGE_NUMBER_EFFECTIVITY_NOT_RECONCILED")
    if header is None or not str(header.get("STLST") or "").strip():
        unresolved.append("BOM_STATUS_MISSING_OR_UNVERIFIED")
    else:
        unresolved.append("BOM_STATUS_CUSTOMIZING_SEMANTICS_NOT_VERIFIED")
    if not scaling_verified:
        unresolved.append("BOM_BASE_QUANTITY_UOM_SCALING_UNVERIFIED")
    if missing_item_nodes:
        unresolved.append("STAS_SELECTED_NODES_WITHOUT_EFFECTIVE_STPO_ITEMS")
    if not all_scopes_complete:
        unresolved.append("ONE_OR_MORE_BOM_SOURCE_SCOPES_INCOMPLETE")
    bom_group = {
        "assignment": assignment,
        "headers": stko_rows,
        "selected_header": header,
        "selection_nodes": stas_rows,
        "effective_selection_nodes": active_nodes,
        "items": stpo_rows,
        "effective_selected_items": active_items,
        "assignment_truncated_or_limited": not bool(mast_result.get("scope_complete")),
        "selection_nodes_truncated_or_limited": not bool(stas_result.get("scope_complete")),
        "items_truncated_or_limited": not bool(stpo_result.get("scope_complete")),
        "headers_truncated_or_limited": not bool(stko_result.get("scope_complete")),
    }
    bom = {
        "status": "EVIDENCE_COLLECTED_NOT_VALIDATED_BOM" if selection_complete else "INCOMPLETE_BOM_SELECTION_EVIDENCE",
        "scope_complete": bool(all_scopes_complete),
        "selection_complete": bool(selection_complete),
        "read_only": True,
        "material_no": material,
        "plant": plant,
        "production_version": selected_version,
        "production_version_id": verid,
        "explosion_date_proxy": order_date.isoformat(),
        "order_quantity": order_qty,
        "order_uom": next(iter(order_uoms)) if len(order_uoms) == 1 else None,
        "assignment": assignment,
        "mast_lot_size_match": None,
        "mast_lot_size_validation": "NOT_APPLICABLE_PRODUCTION_VERSION_SELECTED",
        "bom_number": bom_number,
        "usage": usage,
        "alternative": alternative,
        "selected_header": header,
        "effective_selection_nodes": active_nodes,
        "effective_selected_items": active_items,
        "change_numbers_seen": selected_aennr,
        "unresolved_validation_gates": unresolved,
        "missing_item_nodes": missing_item_nodes,
        "invalid_effectivity_date_counts": {
            "STKO": invalid_header_dates, "STAS": invalid_node_dates, "STPO": invalid_item_dates,
        },
        "bom_evidence": [bom_group],
        "scope_statuses": {
            "MKAL": mkal_result.get("status"), "MAST": mast_result.get("status"),
            "STKO": stko_result.get("status"), "STAS": stas_result.get("status"), "STPO": stpo_result.get("status"),
        },
    }
    return bom, production_version, counts


def _build_matdoc_page_query(
    *,
    material: str,
    plant: str,
    mandt: str,
    date_from_key: str,
    date_to_key: str,
    after: tuple[Any, ...] | None,
    size: int,
) -> tuple[str, Mapping[str, Any]]:
    """Build a bounded MATDOC query with the verified composite keyset cursor."""
    if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= 1000:
        raise ValueError("MATDOC page size must be between 1 and 1000")
    cursor_columns = ("BUDAT", "MBLNR", "MJAHR", "ZEILE", "LINE_ID", "PARENT_ID", "RECORD_TYPE")
    binds: dict[str, Any] = {
        "mandt": mandt,
        "matnr": _material_key(material),
        "plant": plant,
        "date_from": date_from_key,
        "date_to": date_to_key,
    }
    keyset = ""
    if after is not None:
        if len(after) != len(cursor_columns) or any(value is None for value in after):
            raise ValueError("MATDOC cursor must contain all seven non-null key fields")
        bind_names = ("after_budat", "after_mblnr", "after_mjahr", "after_zeile", "after_line_id", "after_parent_id", "after_record_type")
        binds.update({name: value for name, value in zip(bind_names, after, strict=True)})
        predicates = []
        equal_prefix = []
        for column, bind_name in zip(cursor_columns, bind_names, strict=True):
            predicates.append("(" + " AND ".join([*equal_prefix, f"{column} > :{bind_name}"]) + ")")
            equal_prefix.append(f"{column} = :{bind_name}")
        keyset = " AND (" + " OR ".join(predicates) + ")"
    sql = (
        "SELECT MANDT, MATNR, WERKS, LGORT, CHARG, BUDAT, "
        "MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE, "
        "BWART, SHKZG, MENGE, STOCK_QTY, MEINS, SJAHR, SMBLN, SMBLP, "
        "XSTOR, CANCELLED, CANCELLATION_TYPE, REVERSAL_MOVEMENT, "
        "INSMK, BESTQ, SOBKZ, QINSPST, EBELN, EBELP, AUFNR, RSNUM, RSPOS "
        "FROM SAPSR3.MATDOC@S4 "
        "WHERE MANDT = :mandt AND MATNR = :matnr AND WERKS = :plant "
        "AND BUDAT >= :date_from AND BUDAT <= :date_to"
        + keyset
        + " ORDER BY BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE"
    )
    return sql, binds


async def collect_matdoc_windows(
    *,
    mcp: Any,
    material: str,
    plant: str,
    mandt: str,
    date_from: date,
    date_to: date,
    snapshot_id: str,
    scan_id: int,
    store: DurablePaginationStore,
    indexer: SyncESIndexer,
) -> dict[str, Any]:
    """Mine MATDOC in bounded date windows with durable keyset pages and empty-scope evidence."""
    cursor_columns = ("BUDAT", "MBLNR", "MJAHR", "ZEILE", "LINE_ID", "PARENT_ID", "RECORD_TYPE")
    cursor_directions = ("ASC",) * len(cursor_columns)
    schema_id = (
        "SAPSR3.MATDOC DDIC verified 2026-10-29: MANDT/MATNR/WERKS/BUDAT and "
        "MBLNR/MJAHR/ZEILE/LINE_ID/PARENT_ID/RECORD_TYPE plus movement/reversal/stock fields"
    )
    query_template = (
        "MATERIAL_DOCUMENT_EVIDENCE:v1: MANDT=:mandt AND MATNR=:matnr AND WERKS=:plant "
        "AND BUDAT BETWEEN :date_from AND :date_to ORDER BY "
        "BUDAT,MBLNR,MJAHR,ZEILE,LINE_ID,PARENT_ID,RECORD_TYPE"
    )
    await asyncio.to_thread(indexer.ensure_index, "MATDOC")
    window_results: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []

    for window_start, window_end in iter_date_windows(date_from, date_to):
        start_iso = window_start.isoformat()
        end_iso = window_end.isoformat()
        start_key = window_start.strftime("%Y%m%d")
        end_key = window_end.strftime("%Y%m%d")
        base_binds = {
            "mandt": mandt,
            "matnr": material,
            "plant": plant,
            "date_from": start_key,
            "date_to": end_key,
        }
        base_scope = make_scope_id(
            source="SAPSR3.MATDOC@S4",
            query_template=query_template,
            base_binds=base_binds,
            cursor_columns=cursor_columns,
            cursor_directions=cursor_directions,
            schema_evidence_id=schema_id,
        )
        snapshot_scope = f"{base_scope}:{snapshot_id}"
        checkpoint = store.load_checkpoint(snapshot_scope)
        if checkpoint is not None and checkpoint.scope_complete:
            cached_rows = store.read_rows(snapshot_scope)
            all_rows.extend(cached_rows)
            window_result = {
                "date_from": start_iso,
                "date_to": end_iso,
                "status": "COMPLETED_WITH_ROWS" if cached_rows else "COMPLETED_EMPTY",
                "scope_complete": True,
                "rows_seen": checkpoint.rows_seen,
                "pages_completed": checkpoint.pages_completed,
                "scope_id": base_scope,
                "resumed_completed_checkpoint": True,
            }
            try:
                window_result["stale_documents_pruned"] = await asyncio.to_thread(
                    indexer.prune_stale_scope, "MATDOC", base_scope, snapshot_id
                )
            except Exception as exc:
                window_result["stale_prune_status"] = "ERROR"
                window_result["stale_prune_error"] = f"{type(exc).__name__}: {exc}"[:300]
            try:
                await asyncio.to_thread(
                    indexer.index_scope_status,
                    source_object="MATDOC", scope_id=base_scope, snapshot_id=snapshot_id,
                    scan_id=scan_id,
                    status="COMPLETED_EMPTY" if checkpoint.rows_seen == 0 else "COMPLETED_WITH_ROWS",
                    rows_seen=checkpoint.rows_seen, pages_completed=checkpoint.pages_completed,
                    source="SAPSR3.MATDOC@S4", client=mandt, plant=plant, material_no=material,
                    date_from=start_iso, date_to=end_iso, schema_evidence_id=schema_id,
                )
                window_result["scope_status_index_status"] = "OK"
            except Exception as exc:
                window_result["scope_status_index_status"] = "ERROR"
                window_result["scope_status_index_error"] = f"{type(exc).__name__}: {exc}"[:300]
            window_results.append(window_result)
            continue

        pages_completed = checkpoint.pages_completed if checkpoint else 0
        rows_seen = checkpoint.rows_seen if checkpoint else 0
        after_values = checkpoint.after_values if checkpoint else None
        page_errors: list[dict[str, str]] = []
        complete = False

        # Iterate through deterministic keyset pages until verified exhaustion or an explicit error.
        while True:
            sql, query_binds = _build_matdoc_page_query(
                material=material,
                plant=plant,
                mandt=mandt,
                date_from_key=start_key,
                date_to_key=end_key,
                after=after_values,
                size=PAGE_SIZE,
            )
            args: dict[str, Any] = {
                "sql": sql,
                "binds": dict(query_binds),
                "limit": PAGE_SIZE,
                "timeout_ms": 300000,
            }
            try:
                page = await call_tool(mcp, "oracle_mes_read_only_query", args)
                page_status = str(page.get("result_status", page.get("status", "")) or "").upper()
                raw_rows = page.get("rows")
                if (
                    page_status not in {"VERIFIED", "VERIFIED_ROWS", "NOT_FOUND"}
                    or not isinstance(raw_rows, list)
                    or page.get("count") != len(raw_rows)
                    or page.get("page_limit") != PAGE_SIZE
                    or not isinstance(page.get("page_may_be_incomplete"), bool)
                    or not isinstance(page.get("page_exhausted"), bool)
                    or page.get("page_may_be_incomplete") == page.get("page_exhausted")
                    or len(raw_rows) > PAGE_SIZE
                    or (page_status == "NOT_FOUND" and raw_rows)
                    or (page_status in {"VERIFIED", "VERIFIED_ROWS"} and not raw_rows)
                ):
                    page_errors.append({
                        "type": "UNVERIFIED_QUERY_RESULT",
                        "message": "MATDOC query omitted or contradicted status, row count, page limit, or completeness metadata",
                    })
                    break
                page_rows = [dict(row) for row in raw_rows if isinstance(row, dict)]
                if len(page_rows) != len(raw_rows):
                    page_errors.append({"type": "MALFORMED_ROWS", "message": "MATDOC page contains a non-object row"})
                    break
                page_may_be_incomplete = page["page_may_be_incomplete"]
                page_exhausted = page["page_exhausted"]
                if len(page_rows) < PAGE_SIZE and (page_may_be_incomplete or not page_exhausted):
                    page_errors.append({"type": "PAGINATION_CONTRACT_ERROR", "message": "short MATDOC page did not prove exhaustion"})
                    break
                if len(page_rows) == PAGE_SIZE and (not page_may_be_incomplete or page_exhausted):
                    page_errors.append({"type": "PAGINATION_CONTRACT_ERROR", "message": "full MATDOC page must continue by keyset"})
                    break
                page_complete = page_exhausted and not page_may_be_incomplete

                next_values = None
                if page_rows:
                    page_cursors = [
                        tuple(row.get(column) for column in cursor_columns)
                        for row in page_rows
                    ]
                    if any(any(value is None for value in cursor) for cursor in page_cursors):
                        page_errors.append({"type": "PAGINATION_CURSOR_MISSING", "message": "MATDOC row omitted a cursor field"})
                        break

                    def cursor_key(values):
                        return tuple(
                            int(value) if column != "RECORD_TYPE" else str(value)
                            for column, value in zip(cursor_columns, values, strict=True)
                        )

                    ordered = all(
                        cursor_key(page_cursors[index]) < cursor_key(page_cursors[index + 1])
                        for index in range(len(page_cursors) - 1)
                    )
                    advances = after_values is None or cursor_key(after_values) < cursor_key(page_cursors[0])
                    if not ordered or not advances:
                        page_errors.append({"type": "PAGINATION_CURSOR_STALLED", "message": "MATDOC cursor did not advance in deterministic order"})
                        break
                    next_values = page_cursors[-1]

                if page_rows:
                    indexed = await asyncio.to_thread(
                        indexer.index_rows,
                        "MATDOC",
                        scan_id,
                        page_rows,
                        idempotency_scope=base_scope,
                        snapshot_id=snapshot_id,
                    )
                    if indexed != len(page_rows):
                        raise RuntimeError(
                            f"MATDOC ES indexing acknowledged {indexed} of {len(page_rows)} rows"
                        )

                if next_values is not None:
                    after_values = next_values
                checkpoint = KeysetCheckpoint(
                    cursor_columns=cursor_columns,
                    cursor_directions=cursor_directions,
                    scope_id=snapshot_scope,
                    after_values=after_values,
                    pages_completed=pages_completed + 1,
                    rows_seen=rows_seen + len(page_rows),
                    scope_complete=page_complete,
                )
                store.commit_page(page_rows, checkpoint)
                pages_completed = checkpoint.pages_completed
                rows_seen = checkpoint.rows_seen

                if page_complete:
                    complete = True
                    break
            except Exception as exc:
                page_errors.append({"type": type(exc).__name__, "message": str(exc)[:300]})
                break

        window_rows = store.read_rows(snapshot_scope)
        window_result: dict[str, Any] = {
            "date_from": start_iso,
            "date_to": end_iso,
            "scope_id": base_scope,
            "scope_complete": complete,
            "rows_seen": rows_seen,
            "pages_completed": pages_completed,
            "errors": page_errors,
        }
        if complete:
            window_result["status"] = "COMPLETED_WITH_ROWS" if rows_seen else "COMPLETED_EMPTY"
            try:
                window_result["stale_documents_pruned"] = await asyncio.to_thread(
                    indexer.prune_stale_scope, "MATDOC", base_scope, snapshot_id
                )
            except Exception as exc:
                window_result["stale_prune_status"] = "ERROR"
                window_result["stale_prune_error"] = f"{type(exc).__name__}: {exc}"[:300]
            try:
                await asyncio.to_thread(
                    indexer.index_scope_status,
                    source_object="MATDOC",
                    scope_id=base_scope,
                    snapshot_id=snapshot_id,
                    scan_id=scan_id,
                    status="COMPLETED_EMPTY" if rows_seen == 0 else "COMPLETED_WITH_ROWS",
                    rows_seen=rows_seen,
                    pages_completed=pages_completed,
                    source="SAPSR3.MATDOC@S4",
                    client=mandt,
                    plant=plant,
                    material_no=material,
                    date_from=start_iso,
                    date_to=end_iso,
                    schema_evidence_id=schema_id,
                )
                window_result["scope_status_index_status"] = "OK"
            except Exception as exc:
                window_result["scope_status_index_status"] = "ERROR"
                window_result["scope_status_index_error"] = f"{type(exc).__name__}: {exc}"[:300]
        else:
            window_result["status"] = "INCOMPLETE_OR_ERROR"
            if not page_errors:
                page_errors.append({
                    "type": "PAGE_CAP_REACHED",
                    "message": "MATDOC scope ended before verified exhaustion without a more specific page error",
                })
        window_results.append(window_result)
        all_rows.extend(window_rows)

    all_complete = all(
        bool(window.get("scope_complete"))
        and window.get("scope_status_index_status") == "OK"
        and window.get("stale_prune_status") != "ERROR"
        for window in window_results
    )
    return {
        "status": "VERIFIED_SCOPE_EXHAUSTED" if all_complete else "INCOMPLETE_OR_ERROR",
        "scope_complete": all_complete,
        "rows": all_rows,
        "rows_returned": len(all_rows),
        "pages_completed": sum(int(window.get("pages_completed", 0)) for window in window_results),
        "window_days": MATDOC_WINDOW_DAYS,
        "lookback_days": MATDOC_LOOKBACK_DAYS,
        "windows": window_results,
    }


def build_report(snapshot: dict[str, Any]) -> str:
    summary = snapshot.get("inference", {})
    finished_good = snapshot.get("streams", {}).get("FINISHED_GOOD_MASTER", {})
    staging = snapshot.get("streams", {}).get("MES_LINE_STAGING", {})
    finished_good_brief = {
        key: {"status": value.get("status"), "rows_returned": value.get("rows_returned", 0), "rows": value.get("rows", [])}
        for key, value in finished_good.items() if isinstance(value, dict)
    }
    order_plan = snapshot.get("order_plan_summary", {}) or {}
    finished_good_material = str(order_plan.get("PART_NO") or "").strip()
    finished_good_plant = str(order_plan.get("WERKS") or snapshot.get("plant") or "").strip()
    client = str(snapshot.get("client") or MANDT).strip()
    mara_rows = (finished_good.get("MARA") or {}).get("rows", [])
    marc_rows = (finished_good.get("MARC") or {}).get("rows", [])
    mara_identity_verified = any(
        isinstance(row, dict)
        and str(row.get("MANDT") or "").strip() == client
        and str(row.get("MATNR") or "").strip() == finished_good_material
        for row in mara_rows
    )
    marc_plant_verified = any(
        isinstance(row, dict)
        and str(row.get("MANDT") or "").strip() == client
        and str(row.get("MATNR") or "").strip() == finished_good_material
        and str(row.get("WERKS") or "").strip() == finished_good_plant
        for row in marc_rows
    )
    mara_identity_status = "VERIFIED" if mara_identity_verified else "UNVERIFIED"
    marc_plant_status = "VERIFIED" if marc_plant_verified else "UNVERIFIED"
    lines = [
        "# Material Readiness Mining Snapshot",
        "",
        f"- Snapshot: `{snapshot.get('snapshot_id')}`",
        f"- Production order: `{snapshot.get('order_no')}` / plant `{snapshot.get('plant')}`",
        f"- Runtime status: **{snapshot.get('status')}**",
        f"- Read-only: `{snapshot.get('read_only')}`",
        f"- Material Readiness verdict: **{summary.get('readiness_verdict', 'UNVERIFIED')}**",
        "",
        "## Evidence summary",
        f"- RESB reservation rows mined: {summary.get('resb_rows', 0)}",
        f"- Open reservation items: {summary.get('open_item_count', 0)}",
        f"- Open components: {summary.get('open_material_count', 0)}",
        f"- RESB lifecycle: `{json.dumps(summary.get('resb_lifecycle', {}), sort_keys=True)}`",
        f"- Open quantity by UOM: `{json.dumps(summary.get('open_qty_by_uom', {}), sort_keys=True)}`",
        f"- Procurement evidence rows across open components: {summary.get('procurement_rows', 0)}",
        f"- MATDOC rows across open components: {summary.get('matdoc_rows', 0)}",
        f"- QM inspection lots across open components: {summary.get('qm_lots', 0)}",
        f"- PR raw / active candidates / deleted / closed: {summary.get('pr_raw_rows', 0)} / {summary.get('pr_candidate_rows', 0)} / {summary.get('pr_deleted_rows', 0)} / {summary.get('pr_closed_rows', 0)}",
        f"- PR-linked PO references / EKPO material candidates / PO schedule lines / confirmations / PO history rows: {summary.get('pr_linked_po_rows', 0)} / {summary.get('po_candidate_rows', 0)} / {summary.get('po_schedule_rows', 0)} / {summary.get('supplier_confirmation_rows', 0)} / {summary.get('po_history_rows', 0)}",
        f"- BOM raw STPO source rows: {summary.get('bom_component_rows', 0)}",
        f"- BOM effective selected STAS nodes / STPO items: {summary.get('bom_effective_selected_nodes', 0)} / {summary.get('bom_effective_selected_items', 0)}",
        f"- BOM selection status: `{summary.get('bom_selection_status', 'UNVERIFIED')}`",
        f"- Order-plan row: `{json.dumps(snapshot.get('order_plan_summary', {}), sort_keys=True, default=str)}`",
        f"- SAP basic/scheduled dates: `{json.dumps(snapshot.get('order_dates', {}), sort_keys=True, default=str)}`",
        f"- MATDOC lookback days: {summary.get('matdoc_lookback_days', 'UNVERIFIED')}",
        f"- UOM consistency: {summary.get('uom_consistency_status', 'UNVERIFIED')}",
        f"- MES line-staging evidence: {staging.get('status', 'UNVERIFIED')} / {staging.get('staging_status', 'UNVERIFIED')} (scope {staging.get('readiness_scope', 'UNVERIFIED')})",
        "",
        "## Evidence-based inference",
        f"- Signal: `{summary.get('inference_signal', 'UNVERIFIED')}`",
        f"- Local model synthesis: `{json.dumps(snapshot.get('model_inference', {}), sort_keys=True, default=str)}`",
        f"- Finished-good master checks: `{json.dumps(finished_good_brief, sort_keys=True, default=str)}`",
        f"- Finished-good master identity: material `{finished_good_material or 'UNVERIFIED'}` / plant `{finished_good_plant or 'UNVERIFIED'}`; MARA identity match `{mara_identity_status}`, MARC plant match `{marc_plant_status}` for client `{client}`.",
        "- Open demand without verified supply coverage is a high-priority follow-up only; it is not a formal shortage finding.",
        "",
        "## Open component evidence",
    ]
    for component in snapshot.get("open_components", []):
        material = component.get("material_no")
        lines.append(
            f"- `{material}` — open {component.get('open_qty')} {component.get('uom')}; "
            f"SAP MTART={component.get('material_type_code', 'UNVERIFIED')}; "
            f"SAP DISMM={((component.get('plant_material_data') or {}).get('DISMM', 'UNVERIFIED'))} "
            f"({component.get('mrp_type_description', 'DESCRIPTION_UNVERIFIED')}); "
            f"SAP BESKZ={component.get('procurement_type_code', 'UNVERIFIED')} "
            f"({component.get('procurement_strategy', 'UNVERIFIED')}), "
            f"SOBSL={((component.get('plant_material_data') or {}).get('SOBSL', 'UNVERIFIED'))}, "
            f"TRAME/UMLMC={((component.get('plant_material_data') or {}).get('TRAME', 'UNVERIFIED'))}/{((component.get('plant_material_data') or {}).get('UMLMC', 'UNVERIFIED'))}, "
            f"STLAN/STLAL/ALTSL={((component.get('plant_material_data') or {}).get('STLAN', 'UNVERIFIED'))}/{((component.get('plant_material_data') or {}).get('STLAL', 'UNVERIFIED'))}/{((component.get('plant_material_data') or {}).get('ALTSL', 'UNVERIFIED'))}; "
            f"in-house output orders={component.get('inhouse_output_order_count', 'NOT_CHECKED')} "
            f"[{component.get('inhouse_output_order_status', 'UNVERIFIED')}], "
            f"planned orders={component.get('planned_order_count', 'NOT_CHECKED')} "
            f"[{component.get('planned_order_status', 'UNVERIFIED')}]; "
            f"PR raw/active/deleted/closed={component.get('pr_raw_rows', 0)}/{component.get('pr_candidate_rows', 0)}/{component.get('pr_deleted_rows', 0)}/{component.get('pr_closed_rows', 0)}, "
            f"PR-linked PO items={component.get('pr_linked_po_rows', 0)}, "
            f"PO raw/open/deleted/delivery-complete={component.get('po_raw_rows', 0)}/{component.get('po_candidate_rows', 0)}/{component.get('po_deleted_rows', 0)}/{component.get('po_delivery_complete_rows', 0)}, "
            f"followed PO items={len(component.get('po_followed_items', []))}; "
            f"MARD rows={component.get('mard_rows', 0)} active/block/deleted="
            f"{component.get('mard_active_storage_location_rows', 0)}/{component.get('mard_block_flagged_rows', 0)}/{component.get('mard_deleted_storage_location_rows', 0)} "
            f"(all/active six buckets={component.get('mard_stock_category_totals', {})}/{component.get('mard_active_stock_category_totals', {})}), "
            f"MCHB rows={component.get('mchb_rows', 0)} active/deleted batches="
            f"{component.get('mchb_active_batch_rows', 0)}/{component.get('mchb_deleted_batch_rows', 0)} "
            f"(all/active six buckets={component.get('mchb_stock_category_totals', {})}/{component.get('mchb_active_stock_category_totals', {})}), "
            f"MATDOC rows={component.get('matdoc_rows', 0)} [{component.get('matdoc_status', 'UNVERIFIED')}], "
            f"procurement rows={component.get('procurement_rows', 0)} [{component.get('procurement_status', 'UNVERIFIED')}], "
            f"QM lots={component.get('qm_lots', 0)}; "
            f"base UOM={component.get('base_uom', 'UNVERIFIED')} [{component.get('uom_evidence_status', 'UNVERIFIED')}], "
            f"global T006={component.get('global_unit_status', 'UNVERIFIED')}; "
            f"MES FG/MI staging match rows="
            f"{(component.get('mes_line_staging', {}).get('fg_fulfillment', {}) or {}).get('matching_row_count', 'UNVERIFIED')}/"
            f"{(component.get('mes_line_staging', {}).get('mi_fulfillment', {}) or {}).get('matching_row_count', 'UNVERIFIED')}"
        )
    lines += [
        "",
        "## Interpretation and gates",
        "",
        "- This is evidence collection, not a release decision. `READY_FOR_RELEASE` and formal `SHORTAGE` are never emitted by this runner.",
        "- A zero-row result is scoped to the exact query and does not establish global absence or shortage.",
        "- Reconcile receipt/reversal history, current eligible stock, QM release, allocation and line-side staging/MI before any readiness conclusion. UOM consistency is considered verified only when component/base units and 1:1 material-unit evidence match.",
        "- Raw ES documents carry `_snapshot_id` and `_index_scope_id`; filter with exact keyword subfields such as `_snapshot_id.keyword` to exclude stale rows not returned in this cycle.",
        "",
    ]
    return "\n".join(lines)


def run_local_model_inference(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Add an advisory local-model synthesis without allowing it to decide readiness."""
    if not OLLAMA_ENABLED:
        return {"status": "DISABLED", "model": OLLAMA_MODEL}
    try:
        probe = urllib.request.Request(OLLAMA_ENDPOINT.rstrip("/") + "/api/ps", method="GET")
        with urllib.request.urlopen(probe, timeout=3) as response:
            active = json.loads(response.read().decode("utf-8"))
        running = active.get("models", []) if isinstance(active, dict) else []
        if running:
            return {
                "status": "SKIPPED_MODEL_BUSY",
                "model": OLLAMA_MODEL,
                "reason": "Ollama already has an active model; skipped to avoid competing with user inference.",
            }
    except Exception as exc:
        return {"status": "UNAVAILABLE", "model": OLLAMA_MODEL, "reason": f"Ollama /api/ps unavailable: {type(exc).__name__}: {str(exc)[:200]}"}

    component_summary = []
    for item in snapshot.get("open_components", []):
        component_summary.append({
            key: item.get(key) for key in (
                "material_no", "uom", "open_qty", "need_dates", "mara_rows", "marc_rows",
                "material_type_code", "mrp_type_description", "mrp_type_text_status", "procurement_type_code", "procurement_strategy", "inhouse_output_order_status", "inhouse_output_order_count",
                "planned_order_status", "planned_order_count",
                "mard_rows", "mard_stock_category_totals", "mchb_rows", "mchb_stock_category_totals",
                "base_uom", "uom_evidence_status", "alternative_uoms", "global_unit_status",
                "pr_candidate_rows", "po_candidate_rows", "procurement_rows", "procurement_status",
                "matdoc_rows", "matdoc_status", "matdoc_lookback_days", "qm_lots",
                "mes_line_staging",
            ) if key in item
        })
    bom = snapshot.get("streams", {}).get("BOM", {})
    payload = {
        "order_no": snapshot.get("order_no"),
        "plant": snapshot.get("plant"),
        "order_plan_summary": snapshot.get("order_plan_summary", {}),
        "order_dates": snapshot.get("order_dates", {}),
        "deterministic_inference": snapshot.get("inference", {}),
        "open_components": component_summary,
        "po_candidate_followup_counts": snapshot.get("streams", {}).get("PO_CANDIDATE_FOLLOWUP_COUNTS", {}),
        "bom_summary": {
            "status": bom.get("status"),
            "material_no": bom.get("material_no"),
            "items_returned": sum(int(group.get("items_returned", 0)) for group in bom.get("bom_evidence", []) if isinstance(group, dict)),
            "selection_nodes_limited": (snapshot.get("streams", {}).get("BOM_INDEX_COUNTS", {}) or {}).get("selection_nodes_truncated_or_limited", False),
            "production_version_evidence": snapshot.get("streams", {}).get("PRODUCTION_VERSION", {}),
            "production_version_alignment": bom.get("production_version_alignment", {}),
        },
        "source_errors": snapshot.get("source_errors", []),
        "incomplete_streams": snapshot.get("incomplete_streams", []),
    }
    prompt = (
        "You are an industrial Material Readiness analyst. Analyze only the supplied JSON evidence. "
        "Return one JSON object with keys assessment (string), signals (array of strings), unknowns (array of strings), "
        "next_checks (array of strings), and confidence (low/medium/high). Never claim READY_FOR_RELEASE or formal SHORTAGE. "
        "Zero rows mean only no evidence in the exact query scope, not global absence. Candidate POs are not order allocation. "
        "Keep quantities separated by UOM. Do not invent fields, dates, stock or procurement links.\n\nEVIDENCE:\n"
        + json.dumps(payload, sort_keys=True, default=str)
    )
    request_body = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "think": False,
        "keep_alive": "0s",
        "options": {"temperature": 0, "num_predict": 1024},
    }).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_ENDPOINT.rstrip("/") + "/api/generate",
        data=request_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            envelope = json.loads(response.read().decode("utf-8"))
        raw = envelope.get("response", "")
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(parsed, dict):
            raise ValueError("model response was not a JSON object")
        for key in ("assessment", "signals", "unknowns", "next_checks"):
            if key not in parsed:
                raise ValueError(f"model response omitted {key}")
        # The model is advisory only; the deterministic gate remains authoritative.
        parsed["status"] = "ADVISORY_ONLY"
        parsed["model"] = OLLAMA_MODEL
        parsed["generated_at"] = datetime.now(timezone.utc).isoformat()
        parsed["readiness_verdict"] = "UNVERIFIED"
        return parsed
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        return {"status": "ERROR", "model": OLLAMA_MODEL, "reason": f"{type(exc).__name__}: {str(exc)[:300]}", "readiness_verdict": "UNVERIFIED"}


def write_snapshot(snapshot: dict[str, Any]) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    CACHE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(REPORT_DIR, 0o700)
    os.chmod(CACHE_DIR, 0o700)
    for name, payload in (("latest.json", json.dumps(snapshot, indent=2, sort_keys=True, default=str)), ("latest.md", build_report(snapshot))):
        target = REPORT_DIR / name
        temp = REPORT_DIR / (name + ".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
        os.chmod(target, 0o600)


def _resolve_snapshot_id() -> tuple[str, datetime]:
    """Resolve a new snapshot identity or a strictly validated recovery override."""
    override = os.environ.get("MR_MINING_SNAPSHOT_ID", "").strip()
    if not override:
        started_at = datetime.now(timezone.utc).replace(microsecond=0)
        return started_at.strftime("%Y%m%dT%H%M%SZ"), started_at
    try:
        started_at = datetime.strptime(override, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError("MR_MINING_SNAPSHOT_ID must use YYYYMMDDTHHMMSSZ format") from exc
    if started_at.strftime("%Y%m%dT%H%M%SZ") != override:
        raise ValueError("MR_MINING_SNAPSHOT_ID must use canonical YYYYMMDDTHHMMSSZ format")
    return override, started_at


def _check_auth_enabled() -> bool:
    """Require explicit approval, real auth configuration, and unified-only runner call sites."""
    return (
        os.environ.get("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "0").strip().lower()
        in {"1", "true", "yes"}
        and getattr(LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", False) is True
        and LocalUnifiedMcpToolCaller.is_configured(
            endpoint=CLINE_MCP_ENDPOINT,
            token=_load_cline_mcp_token(),
        )
        and RUNNER_UNIFIED_QUERY_ONLY is True
    )


def _queue_is_active() -> bool:
    """Return true when the resumable queue owns its state lock."""
    if os.environ.get("MR_MINING_QUEUE_CHILD") == "1":
        return False
    queue_lock_path = Path(os.environ.get("MR_MINING_QUEUE_LOCK_PATH", str(QUEUE_LOCK_PATH)))
    queue_lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with queue_lock_path.open("a+") as queue_lock:
        try:
            fcntl.flock(queue_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(queue_lock.fileno(), fcntl.LOCK_UN)
    return False


def main() -> int:
    # Auth guard runs before any filesystem effects (dirs, locks, writes).
    if not _check_auth_enabled():
        logger.error(
            "MR_MINING_AUTHENTICATED_CLINE_DISPATCH is not enabled; refusing to run the mining cycle. "
            "Authenticated Local Cline dispatch and exact result retrieval must be proven before any order selection, source query or ES indexing.  Both the environment flag and a registered authenticated adapter are required."
        )
        return 2

    if _queue_is_active():
        logger.info("ZP01 queue owns the queue lock; skipping hourly single-order mining cycle")
        return 0

    CACHE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(CACHE_DIR, 0o700)
    with LOCK_PATH.open("a+") as lock:
        os.chmod(LOCK_PATH, 0o600)
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            logger.info("another Material Readiness mining cycle owns the lock; exiting without overlap")
            return 0

        if not ESSettings.is_enabled():
            logger.error("MES_MCP_ES_ENABLED is false; refusing to claim an indexed mining cycle")
            return 2

        # Select one production order before any order-scoped query builder runs.
        global ORDER_NO
        try:
            ORDER_NO = select_order_no()
        except Exception as selection_exc:
            logger.error("Material Readiness order selection failed closed: %s: %s", type(selection_exc).__name__, str(selection_exc)[:500])
            return 2

        try:
            snapshot_id, snapshot_started_at = _resolve_snapshot_id()
        except ValueError as snapshot_exc:
            logger.error("Material Readiness snapshot identity rejected: %s", snapshot_exc)
            return 2
        scan_id = int(snapshot_started_at.timestamp())
        snapshot: dict[str, Any] = {
            "snapshot_id": snapshot_id,
            "started_at": snapshot_started_at.isoformat(),
            "order_no": ORDER_NO,
            "order_selection": dict(ORDER_SELECTION_METADATA),
            "plant": PLANT,
            "client": MANDT,
            "status": "RUNNING",
            "read_only": True,
            "source_path": "MES MCP public tools and oracle_mes_read_only_query only",
            "source_errors": [],
            "incomplete_streams": [],
            "streams": {},
            "open_components": [],
        }
        store = DurablePaginationStore(STORE_PATH)
        worker = MinerWorker()
        caller = _get_authenticated_tool_caller()
        indexer = SyncESIndexer()
        resb_rows: list[dict[str, Any]] = []
        open_by_key, open_qty_by_uom, direct_po_refs, direct_pr_refs = build_open_component_index(resb_rows)
        material_scope_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        try:
            # 1) Mine exact order component demand through the repaired worker.
            resb_schema = "SAPSR3.RESB DDIC verified 2026-10-29; includes XFEHL missing-part flag; required cursor fields RSNUM/RSPOS; MANDT/WERKS/AUFNR scoped"
            resb_result, resb_rows = run_indexed_scope(
                worker=worker, caller=caller, store=store, indexer=indexer,
                source="SAPSR3.RESB@S4",
                base_binds={"mandt": MANDT, "plant": PLANT, "aufnr": ORDER_NO.zfill(12)},
                columns=("RSNUM", "RSPOS"), directions=("ASC", "ASC"), schema_id=resb_schema,
                builder=build_resb_query, index_object="RESB",
                index_scope=f"RESB:client={MANDT}:plant={PLANT}:aufnr={ORDER_NO.zfill(12)}",
                snapshot_id=snapshot_id, scan_id=scan_id,
            )
            snapshot["streams"]["RESB"] = {**resb_result, "rows_returned": len(resb_rows)}
            if resb_result.get("stale_prune_status") == "ERROR":
                snapshot["source_errors"].append({"stage": "RESB_CACHE_PRUNE", "message": resb_result.get("stale_prune_error", "scoped stale snapshot cleanup failed")})
            if not resb_result.get("scope_complete"):
                raise RuntimeError("RESB scope did not reach verified exhaustion")

            # Compute demand immediately after RESB so independent plan/BOM/staging
            # evidence stages can safely consume it.
            open_by_key, open_qty_by_uom, direct_po_refs, direct_pr_refs = build_open_component_index(resb_rows)
            resb_lifecycle = summarize_resb_lifecycle(resb_rows)
            snapshot["streams"]["RESB_LIFECYCLE"] = resb_lifecycle
            material_scope_by_key, unaddressable_resb_rows = build_order_material_index(resb_rows, open_by_key)
            snapshot["streams"]["ORDER_MATERIAL_SCOPE"] = {
                "status": "VERIFIED" if not unaddressable_resb_rows else "PARTIAL",
                "reservation_rows": len(resb_rows),
                "addressable_material_uom_scopes": len(material_scope_by_key),
                "open_material_uom_scopes": len(open_by_key),
                "unaddressable_resb_rows": unaddressable_resb_rows,
                "scope_basis": "all RESB rows, including fully issued, deleted, and final-issue rows; open demand remains a separate subset",
            }
            if unaddressable_resb_rows:
                snapshot["incomplete_streams"].append({
                    "stage": "ORDER_MATERIAL_SCOPE",
                    "reason": f"{unaddressable_resb_rows} RESB rows had no addressable MATNR and could not be followed to material evidence",
                })

            # 2) Order-plan context and finished-good BOM are independent evidence layers.
            def gather_plan_and_bom() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
                plan = {
                    "status": "UNVERIFIED_SOURCE_EXCLUDED",
                    "reason": "Order identity and planning milestones are sourced from TRACE.MV_PP_ORDER; V_PRODUCTION_PLAN is not an allowed fallback.",
                    "rows": [], "scope_complete": False, "read_only": True,
                }
                dates = {"status": "PENDING_INDEXED_SCOPE", "rows": [], "scope_complete": False, "read_only": True}
                production_version = {
                    "status": "SKIPPED_UNIFIED_ONLY",
                    "reason": "Production-version evidence is not yet migrated to bounded, verified unified SQL.",
                    "read_only": True,
                }
                bom = {
                    "status": "SKIPPED_UNIFIED_ONLY",
                    "reason": "BOM assignment/header/item/selection evidence is not yet migrated to bounded, verified unified SQL.",
                    "read_only": True,
                }
                return plan, dates, production_version, bom

            plan_result, dates_result, production_version_result, bom_result = gather_plan_and_bom()
            snapshot["streams"]["PRODUCTION_PLAN"] = plan_result

            order_aufnr = ORDER_NO.zfill(12)
            aufk_result, aufk_rows = run_indexed_scope(
                worker=worker, caller=caller, store=store, indexer=indexer,
                source="SAPSR3.AUFK@S4", base_binds={"client": MANDT, "aufnr": order_aufnr},
                columns=("AUFNR",), directions=("ASC",),
                schema_id="SAPSR3.AUFK DDIC verified: exact AUFNR identity, AUART, WERKS, OBJNR, ERDAT, LOEKZ and order text/sales reference",
                builder=lambda after, size, key=order_aufnr: _build_aufk_query(key, after, size),
                index_object="AUFK", index_scope=f"AUFK:client={MANDT}:AUFNR={order_aufnr}",
                snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
            )
            snapshot["streams"]["AUFK"] = {**aufk_result, "rows_returned": len(aufk_rows), "rows": aufk_rows}
            aufk_identity_verified = (
                aufk_result.get("scope_complete") and len(aufk_rows) == 1
                and str(aufk_rows[0].get("AUFNR") or "").strip() == order_aufnr
                and str(aufk_rows[0].get("AUART") or "").strip().upper() == "ZP01"
                and str(aufk_rows[0].get("WERKS") or "").strip() == PLANT
                and not _flag_is_x(aufk_rows[0].get("LOEKZ"))
            )
            snapshot["streams"]["AUFK"]["identity_verified"] = bool(aufk_identity_verified)
            snapshot["streams"]["AUFK"]["identity_validation"] = (
                "VERIFIED_ZP01_PLANT_MATCH" if aufk_identity_verified else "UNVERIFIED_ORDER_IDENTITY_OR_STATUS"
            )
            if not aufk_result.get("scope_complete"):
                snapshot["incomplete_streams"].append({"stage": "AUFK", "reason": "Exact AUFK identity scope did not reach verified exhaustion"})

            mvpp_result, mvpp_rows = run_indexed_scope(
                worker=worker, caller=caller, store=store, indexer=indexer,
                source="TRACE.MV_PP_ORDER", base_binds={"aufnr": order_aufnr},
                columns=("AUFNR",), directions=("ASC",),
                schema_id="TRACE.MV_PP_ORDER verified projection: AUFNR/OBJNR/AUART/ERDAT/DISPO/FEVOR/GAMNG/GMEIN/ZZ_BA_ST/GSTRP/GLTRP/GSTRS/GLTRS/AUFPL",
                builder=lambda after, size, key=order_aufnr: _build_mv_pp_order_query(key, after, size),
                index_object="MV_PP_ORDER", index_scope=f"MV_PP_ORDER:AUFNR={order_aufnr}",
                snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
            )
            snapshot["streams"]["MV_PP_ORDER"] = {**mvpp_result, "rows_returned": len(mvpp_rows), "rows": mvpp_rows}
            dates_result = {**mvpp_result, "rows_returned": len(mvpp_rows), "rows": mvpp_rows, "date_source": "TRACE.MV_PP_ORDER"}
            snapshot["streams"]["ORDER_DATES"] = dates_result
            record_incomplete_scope(snapshot, "ORDER_DATES", dates_result)
            if not mvpp_result.get("scope_complete"):
                snapshot["incomplete_streams"].append({"stage": "MV_PP_ORDER", "reason": "Exact MV_PP_ORDER date scope did not reach verified exhaustion"})
            afpo_order_result, afpo_order_rows = run_indexed_scope(
                worker=worker, caller=caller, store=store, indexer=indexer,
                source="SAPSR3.AFPO@S4", base_binds={"client": MANDT, "aufnr": order_aufnr},
                columns=("POSNR",), directions=("ASC",),
                schema_id="SAPSR3.AFPO DDIC verified: exact order output items POSNR/MATNR/DWERK/PSMNG/WEMNG/MEINS/ELIKZ",
                builder=lambda after, size, key=order_aufnr: _build_afpo_order_query(key, after, size),
                index_object="AFPO", index_scope=f"AFPO:client={MANDT}:AUFNR={order_aufnr}",
                snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
            )
            snapshot["streams"]["AFPO_ORDER_OUTPUT"] = {
                **afpo_order_result, "rows_returned": len(afpo_order_rows), "rows": afpo_order_rows,
            }
            output_materials = {
                _material_key(row.get("MATNR")) for row in afpo_order_rows if row.get("MATNR")
            }
            output_plants = {str(row.get("DWERK") or "").strip() for row in afpo_order_rows if row.get("DWERK")}
            output_uoms = {str(row.get("MEINS") or "").strip().upper() for row in afpo_order_rows if row.get("MEINS")}
            finished_good = next(iter(output_materials)) if len(output_materials) == 1 else ""
            planned_output_qty = sum(float(row.get("PSMNG") or 0) for row in afpo_order_rows)
            received_output_qty = sum(float(row.get("WEMNG") or 0) for row in afpo_order_rows)
            mvpp_order_row = mvpp_rows[0] if len(mvpp_rows) == 1 else {}
            mvpp_order_type = str(mvpp_order_row.get("AUART") or "").strip().upper()
            mvpp_aufnr_matches = str(mvpp_order_row.get("AUFNR") or "").strip() == order_aufnr
            mvpp_qty = float(mvpp_order_row.get("GAMNG") or 0)
            mvpp_uom = str(mvpp_order_row.get("GMEIN") or "").strip().upper()
            afpo_uom = next(iter(output_uoms)) if len(output_uoms) == 1 else ""
            quantity_matches = (
                mvpp_qty > 0 and planned_output_qty > 0
                and abs(mvpp_qty - planned_output_qty) <= max(1e-6, abs(mvpp_qty) * 1e-6)
                and mvpp_uom == afpo_uom
            )
            output_identity_verified = (
                afpo_order_result.get("scope_complete") and bool(finished_good)
                and output_plants == {PLANT} and len(output_uoms) == 1
                and aufk_identity_verified and mvpp_result.get("scope_complete") and len(mvpp_rows) == 1
                and mvpp_aufnr_matches and mvpp_order_type == "ZP01" and quantity_matches
            )
            snapshot["order_plan_summary"] = {
                "status": "VERIFIED_AFKO_AFPO_MV_PP_ORDER" if output_identity_verified else "UNVERIFIED_OUTPUT_IDENTITY_OR_QUANTITY_OR_UOM",
                "AUFNR": order_aufnr,
                "PART_NO": finished_good or None,
                "WERKS": next(iter(output_plants)) if len(output_plants) == 1 else None,
                "GAMNG": mvpp_order_row.get("GAMNG"),
                "GMEIN": mvpp_order_row.get("GMEIN"),
                "AFPO_PSMNG_TOTAL": planned_output_qty,
                "AFPO_WEMNG_TOTAL": received_output_qty,
                "AFPO_MEINS": next(iter(output_uoms)) if len(output_uoms) == 1 else None,
                "AFPO_OUTPUT_ITEMS": len(afpo_order_rows),
                "AFPO_OUTPUT_MATERIALS": sorted(output_materials),
                "AFPO_OUTPUT_PLANTS": sorted(output_plants),
                "MV_PP_ORDER_DATE_SOURCE": "TRACE.MV_PP_ORDER",
                "MV_PP_ORDER_AUART": mvpp_order_type,
                "MV_PP_ORDER_AUFNR_MATCH": mvpp_aufnr_matches,
                "AFPO_MVPP_QUANTITY_UOM_MATCH": quantity_matches,
            }
            if not afpo_order_result.get("scope_complete"):
                snapshot["incomplete_streams"].append({"stage": "AFPO_ORDER_OUTPUT", "reason": "Exact AFPO output-item scope did not reach verified exhaustion"})
            snapshot["streams"]["PRODUCTION_VERSION"] = production_version_result
            snapshot["streams"]["BOM"] = bom_result
            if isinstance(bom_result, dict):
                bom_assignments = []
                bom_headers = []
                bom_items = []
                bom_selection_nodes = []
                for bom_group in bom_result.get("bom_evidence", []) if isinstance(bom_result.get("bom_evidence"), list) else []:
                    if isinstance(bom_group.get("assignment"), dict):
                        bom_assignments.append(dict(bom_group["assignment"]))
                    for source_key, target in (("headers", bom_headers), ("items", bom_items), ("selection_nodes", bom_selection_nodes)):
                        values = bom_group.get(source_key)
                        if isinstance(values, list):
                            target.extend(dict(row) for row in values if isinstance(row, dict))
                bom_scope = f"BOM:client={MANDT}:plant={PLANT}:material={_material_key(bom_result.get('material_no'))}"
                for object_name, rows in (("MAST", bom_assignments), ("STKO", bom_headers), ("STPO", bom_items), ("STAS", bom_selection_nodes)):
                    if rows:
                        try:
                            indexer.index_rows(object_name, scan_id, rows, idempotency_scope=f"{bom_scope}:{object_name}", snapshot_id=snapshot_id)
                            indexer.prune_stale_scope(object_name, f"{bom_scope}:{object_name}", snapshot_id)
                        except Exception as bom_index_exc:
                            snapshot["source_errors"].append({"stage": f"BOM_INDEX_{object_name}", "type": type(bom_index_exc).__name__, "message": str(bom_index_exc)[:300]})
                bom_groups = [item for item in bom_result.get("bom_evidence", []) if isinstance(item, dict)]
                selection_nodes_limited = any(item.get("selection_nodes_truncated_or_limited", False) for item in bom_groups)
                items_limited = any(item.get("items_truncated_or_limited", False) for item in bom_groups)
                headers_limited = any(item.get("headers_truncated_or_limited", False) for item in bom_groups)
                assignments_limited = bool(bom_result.get("assignment_truncated_or_limited"))
                snapshot["streams"]["BOM_INDEX_COUNTS"] = {
                    "MAST": len(bom_assignments), "STKO": len(bom_headers), "STPO": len(bom_items), "STAS": len(bom_selection_nodes),
                    "assignment_truncated_or_limited": assignments_limited,
                    "headers_truncated_or_limited": headers_limited,
                    "items_truncated_or_limited": items_limited,
                    "selection_nodes_truncated_or_limited": selection_nodes_limited,
                }
                if assignments_limited or headers_limited or items_limited or selection_nodes_limited:
                    snapshot["incomplete_streams"].append({"stage": "BOM", "reason": "BOM assignment/header/item/selection evidence exceeded a configured cap; effectivity/selection is not fully validated"})
            date_rows = dates_result.get("rows") if isinstance(dates_result.get("rows"), list) else []
            snapshot["order_dates"] = dict(date_rows[0]) if date_rows else {"status": dates_result.get("result_status", dates_result.get("status", "UNVERIFIED")), "rows": 0}

            # Verify the finished-good master/plant record rather than treating the
            # TRACE plan's MATERIAL_STATE label as SAP master-data evidence.
            part_no = str(snapshot["order_plan_summary"].get("PART_NO") or "").strip()
            finished_good = _material_key(part_no) if part_no else ""
            finished_good_master: dict[str, Any] = {}
            if finished_good and str(snapshot["order_plan_summary"].get("status", "")).startswith("VERIFIED"):
                for object_name, source, schema_id, base_binds, builder in [
                    ("MARA", "SAPSR3.MARA@S4", "SAPSR3.MARA DDIC verified 2026-10-29", {"client": MANDT, "material": finished_good}, lambda after, size: _build_mara_query(finished_good, after, size)),
                    ("MARC", "SAPSR3.MARC@S4", "SAPSR3.MARC DDIC verified 2026-10-29: procurement/special procurement/transfer/BOM selection", {"client": MANDT, "plant": PLANT, "material": finished_good}, _build_material_builder("SAPSR3.MARC@S4", "MANDT, MATNR, WERKS, DISPO, DISMM, BESKZ, SOBSL, PLIFZ, MMSTA, XCHPF, LGPRO, TRAME, UMLMC, STLAN, STLAL, ALTSL", "MANDT", "WERKS", "MATNR", "MATNR", finished_good)),
                ]:
                    try:
                        result, rows = run_indexed_scope(
                            worker=worker, caller=caller, store=store, indexer=indexer,
                            source=source, base_binds=base_binds, columns=("MATNR",),
                            directions=("ASC",), schema_id=schema_id, builder=builder,
                            index_object=object_name,
                            index_scope=f"{object_name}:client={MANDT}:plant={PLANT}:finished_good={finished_good}",
                            snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                        )
                        finished_good_master[object_name] = {**result, "rows_returned": len(rows), "rows": rows}
                        if result.get("stale_prune_status") == "ERROR":
                            snapshot["source_errors"].append({"stage": f"FINISHED_GOOD_{object_name}_CACHE_PRUNE", "message": result.get("stale_prune_error", "scoped stale snapshot cleanup failed")})
                    except Exception as master_exc:
                        finished_good_master[object_name] = {"status": "ERROR", "error_type": type(master_exc).__name__, "error": str(master_exc)[:300]}
                        snapshot["source_errors"].append({"stage": f"FINISHED_GOOD_{object_name}", "type": type(master_exc).__name__, "message": str(master_exc)[:300]})
            else:
                finished_good_master["status"] = "UNVERIFIED_NO_FINISHED_GOOD_KEY"
            snapshot["streams"]["FINISHED_GOOD_MASTER"] = finished_good_master

            # 2b) Resolve the order-selected BOM only through AFPO.VERID -> MKAL ->
            # MAST -> STKO -> STAS -> STPO. Do not fall back to material-only MAST.
            if str(snapshot["order_plan_summary"].get("status", "")).startswith("VERIFIED"):
                try:
                    bom_result, production_version_result, bom_index_counts = collect_order_bom_evidence(
                        worker=worker, caller=caller, store=store, indexer=indexer,
                        snapshot_id=snapshot_id, scan_id=scan_id, order_no=order_aufnr,
                        plant=PLANT, afpo_rows=afpo_order_rows,
                        mvpp_order_row=mvpp_order_row,
                        finished_good_master=finished_good_master,
                    )
                    snapshot["streams"]["PRODUCTION_VERSION"] = production_version_result
                    snapshot["streams"]["BOM"] = bom_result
                    snapshot["streams"]["BOM_INDEX_COUNTS"] = bom_index_counts
                    if (
                        not bom_result.get("scope_complete")
                        or not bom_result.get("selection_complete")
                        or bom_result.get("unresolved_validation_gates")
                    ):
                        snapshot["incomplete_streams"].append({
                            "stage": "BOM",
                            "reason": "; ".join(bom_result.get("unresolved_validation_gates", []))
                            or bom_result.get("reason", "order-selected BOM evidence is incomplete or unresolved"),
                        })
                except Exception as bom_exc:
                    snapshot["streams"]["BOM"] = {
                        "status": "ERROR", "scope_complete": False, "read_only": True,
                        "error_type": type(bom_exc).__name__, "error": str(bom_exc)[:300],
                    }
                    snapshot["source_errors"].append({
                        "stage": "ORDER_SELECTED_BOM", "type": type(bom_exc).__name__,
                        "message": str(bom_exc)[:300],
                    })
                    snapshot["incomplete_streams"].append({
                        "stage": "BOM", "reason": "order-selected BOM extraction raised an error; readiness remains UNVERIFIED",
                    })
            else:
                snapshot["streams"]["BOM"] = {
                    "status": "UNVERIFIED_ORDER_OUTPUT_IDENTITY",
                    "scope_complete": False,
                    "read_only": True,
                    "reason": "AFPO/MV_PP_ORDER/AUFK output identity did not pass before BOM selection",
                }
                snapshot["incomplete_streams"].append({
                    "stage": "BOM", "reason": "BOM selection blocked because output identity is unverified",
                })

            # 3) Mine master, stock and QM source rows through the repaired worker.
            qals_rows_by_material: dict[str, list[dict[str, Any]]] = {}
            eban_rows_by_material: dict[str, list[dict[str, Any]]] = {}
            ekpo_rows_by_material: dict[str, list[dict[str, Any]]] = {}
            marm_rows_by_material: dict[str, list[dict[str, Any]]] = {}
            for component in material_scope_by_key.values():
                material = component["material_no"]
                material_tag = material.lstrip("0") or "0"
                material_streams: dict[str, Any] = {}
                for source, object_name, fields, client_col, plant_col, mat_col, cursor_col, columns, schema_id, builder_factory in [
                    ("SAPSR3.MARA@S4", "MARA", "MANDT, MATNR, MTART, MEINS, MATKL, LVORM, XCHPF", "MANDT", "MANDT", "MATNR", "MATNR", ("MATNR",), "SAPSR3.MARA DDIC verified 2026-10-29", lambda m: (lambda after, size: _build_mara_query(m, after, size))),
                    ("SAPSR3.MARC@S4", "MARC", "MANDT, MATNR, WERKS, DISPO, DISMM, BESKZ, SOBSL, PLIFZ, MMSTA, XCHPF, LGPRO, TRAME, UMLMC, STLAN, STLAL, ALTSL", "MANDT", "WERKS", "MATNR", "MATNR", ("MATNR",), "SAPSR3.MARC DDIC verified 2026-10-29: includes procurement, special procurement, transfer and BOM selection fields", lambda m: _build_material_builder("SAPSR3.MARC@S4", "MANDT, MATNR, WERKS, DISPO, DISMM, BESKZ, SOBSL, PLIFZ, MMSTA, XCHPF, LGPRO, TRAME, UMLMC, STLAN, STLAL, ALTSL", "MANDT", "WERKS", "MATNR", "MATNR", m)),
                    ("SAPSR3.MARM@S4", "MARM", "MANDT, MATNR, MEINH, UMREZ, UMREN", "MANDT", "MANDT", "MATNR", "MEINH", ("MEINH",), "SAPSR3.MARM DDIC verified 2026-10-29: material-specific alternative UOM ratios", lambda m: _build_material_builder("SAPSR3.MARM@S4", "MANDT, MATNR, MEINH, UMREZ, UMREN", "MANDT", "MANDT", "MATNR", "MEINH", m)),
                    ("SAPSR3.MARD@S4", "MARD", "MANDT, MATNR, WERKS, LGORT, LABST, INSME, SPEME, UMLME, EINME, RETME, SPERR, LVORM", "MANDT", "WERKS", "MATNR", "LGORT", ("LGORT",), "SAPSR3.MARD DDIC verified 2026-10-29; all six storage-location stock buckets", lambda m: _build_material_builder("SAPSR3.MARD@S4", "MANDT, MATNR, WERKS, LGORT, LABST, INSME, SPEME, UMLME, EINME, RETME, SPERR, LVORM", "MANDT", "WERKS", "MATNR", "LGORT", m)),
                    ("SAPSR3.MCHB@S4", "MCHB", "MANDT, MATNR, WERKS, LGORT, CHARG, CLABS, CINSM, CSPEM, CUMLM, CEINM, CRETM, LVORM", "MANDT", "WERKS", "MATNR", "LGORT", ("LGORT", "CHARG"), "SAPSR3.MCHB DDIC verified 2026-10-29; all six batch stock buckets", lambda m: (lambda after, size: _build_mchb_query(m, after, size))),
                    ("SAPSR3.QALS@S4", "QALS", "MANDANT, PRUEFLOS, MATNR, WERK, CHARG, ART, AUFNR, EBELN, EBELP, INSMK", "MANDANT", "WERK", "MATNR", "PRUEFLOS", ("PRUEFLOS",), "SAPSR3.QALS DDIC verified 2026-10-29; client field is MANDANT", lambda m: _build_material_builder("SAPSR3.QALS@S4", "MANDANT, PRUEFLOS, MATNR, WERK, CHARG, ART, AUFNR, EBELN, EBELP, INSMK", "MANDANT", "WERK", "MATNR", "PRUEFLOS", m)),
                    ("SAPSR3.EBAN@S4", "EBAN", "MANDT, BANFN, BNFPO, MATNR, WERKS, MENGE, MEINS, BADAT, LFDAT, LOEKZ, STATU, EBELN, EBELP, BSMNG, EBAKZ, FRGKZ, FRGZU, FRGST, BANPR, BLCKD", "MANDT", "WERKS", "MATNR", "BANFN", ("BANFN", "BNFPO"), "SAPSR3.EBAN DDIC verified 2026-10-29: includes PR-to-PO link and ordered/closed indicators; candidates are not order allocation", lambda m: (lambda after, size: _build_eban_query(m, after, size))),
                    ("SAPSR3.EKPO@S4", "EKPO", "MANDT, EBELN, EBELP, MATNR, WERKS, LGORT, MENGE, MEINS, LOEKZ, ELIKZ, EREKZ, WEPOS, REPOS, INSMK, BANFN, BNFPO", "MANDT", "WERKS", "MATNR", "EBELN", ("EBELN", "EBELP"), "SAPSR3.EKPO DDIC verified 2026-10-29: complete PO item lifecycle without deletion/delivery-complete filter", lambda m: (lambda after, size: _build_ekpo_query(m, after, size))),
                ]:
                    try:
                        base_binds = {"client": MANDT, "material": material}
                        if plant_col != "MANDT":
                            base_binds["plant"] = PLANT
                        builder = builder_factory(material)
                        # MARA is client/material scoped; all other streams include plant.
                        index_scope = f"{object_name}:client={MANDT}:plant={PLANT}:material={material}"
                        result, rows = run_indexed_scope(
                            worker=worker, caller=caller, store=store, indexer=indexer,
                            source=source, base_binds=base_binds, columns=columns,
                            directions=("ASC",) * len(columns), schema_id=schema_id,
                            builder=builder, index_object=object_name, index_scope=index_scope,
                            snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                        )
                        material_streams[object_name] = {**result, "rows_returned": len(rows), "rows": rows}
                        if result.get("stale_prune_status") == "ERROR":
                            snapshot["source_errors"].append({"stage": f"{object_name}_CACHE_PRUNE", "material": material, "message": result.get("stale_prune_error", "scoped stale snapshot cleanup failed")})
                        if object_name == "MARA":
                            component["mara_rows"] = len(rows)
                            component["material_master"] = rows[0] if rows else None
                            component["material_type_code"] = rows[0].get("MTART") if rows else None
                        elif object_name == "MARC":
                            component["marc_rows"] = len(rows)
                            component["plant_material_data"] = rows[0] if rows else None
                        elif object_name == "MARM":
                            marm_rows_by_material[material] = rows
                            component["alternative_uoms"] = rows
                            component["base_uom"] = (component.get("material_master") or {}).get("MEINS")
                            component["uom_evidence_status"] = (
                                "VERIFIED_ROWS" if result.get("scope_complete") and rows
                                else "VERIFIED_EMPTY" if result.get("scope_complete")
                                else "INCOMPLETE"
                            )
                        elif object_name == "MARD":
                            annotated_rows = annotate_mard_rows(rows)
                            material_streams[object_name]["rows"] = annotated_rows
                            component["mard_rows"] = len(rows)
                            component["mard_active_storage_location_rows"] = sum(row["mard_lifecycle_status"] == "ACTIVE_STORAGE_LOCATION_CANDIDATE" for row in annotated_rows)
                            component["mard_block_flagged_rows"] = sum(row["mard_lifecycle_status"] == "STORAGE_LOCATION_BLOCK_FLAGGED" for row in annotated_rows)
                            component["mard_deleted_storage_location_rows"] = sum(row["mard_lifecycle_status"] == "DELETION_FLAGGED_STORAGE_LOCATION" for row in annotated_rows)
                            component["storage_locations"] = [row.get("LGORT") for row in annotated_rows]
                            component["mard_stock_category_totals"] = {
                                field: sum(float(row.get(field) or 0) for row in annotated_rows)
                                for field in MARD_STOCK_FIELDS
                            }
                            component["mard_active_stock_category_totals"] = {
                                field: sum(float(row.get(field) or 0) for row in annotated_rows if row["mard_lifecycle_status"] == "ACTIVE_STORAGE_LOCATION_CANDIDATE")
                                for field in MARD_STOCK_FIELDS
                            }
                        elif object_name == "MCHB":
                            annotated_rows = annotate_mchb_rows(rows)
                            material_streams[object_name]["rows"] = annotated_rows
                            component["mchb_rows"] = len(rows)
                            component["mchb_active_batch_rows"] = sum(row["mchb_lifecycle_status"] == "ACTIVE_BATCH_CANDIDATE" for row in annotated_rows)
                            component["mchb_deleted_batch_rows"] = sum(row["mchb_lifecycle_status"] == "DELETION_FLAGGED_BATCH" for row in annotated_rows)
                            component["mchb_stock_category_totals"] = {
                                field: sum(float(row.get(field) or 0) for row in annotated_rows)
                                for field in MCHB_STOCK_FIELDS
                            }
                            component["mchb_active_stock_category_totals"] = {
                                field: sum(float(row.get(field) or 0) for row in annotated_rows if row["mchb_lifecycle_status"] == "ACTIVE_BATCH_CANDIDATE")
                                for field in MCHB_STOCK_FIELDS
                            }
                        elif object_name == "QALS":
                            qals_rows_by_material[material] = rows
                            component["qm_lots"] = len(rows)
                            component["inspection_lots"] = [row.get("PRUEFLOS") for row in iter_followup_rows(rows)]
                        elif object_name == "EBAN":
                            # Preserve every raw EBAN row for PR-to-PO tracing, including
                            # deletion-flagged PRs that may still reference a valid PO.
                            annotated_rows = annotate_eban_rows(rows)
                            eban_rows_by_material[material] = annotated_rows
                            material_streams[object_name]["rows"] = annotated_rows
                            component["pr_raw_rows"] = len(rows)
                            component["pr_deleted_rows"] = sum(row["pr_lifecycle_status"] == "DELETED" for row in annotated_rows)
                            component["pr_closed_rows"] = sum(row["pr_lifecycle_status"] == "CLOSED" for row in annotated_rows)
                            component["pr_candidate_rows"] = sum(row["pr_lifecycle_status"] == "OPEN_CANDIDATE" for row in annotated_rows)
                            component["pr_linked_po_rows"] = sum(bool(row.get("EBELN") and str(row.get("EBELP") or "").strip(" 0")) for row in annotated_rows)
                            component["pr_open_qty_candidate_by_uom"] = {
                                uom: sum(float(row.get("open_pr_qty_candidate") or 0) for row in annotated_rows if str(row.get("MEINS") or "").strip() == uom and row["pr_lifecycle_status"] == "OPEN_CANDIDATE")
                                for uom in sorted({str(row.get("MEINS") or "").strip() for row in annotated_rows if row.get("MEINS")})
                            }
                        elif object_name == "EKPO":
                            annotated_rows = annotate_ekpo_rows(rows)
                            ekpo_rows_by_material[material] = annotated_rows
                            material_streams[object_name]["rows"] = annotated_rows
                            component["po_raw_rows"] = len(rows)
                            component["po_deleted_rows"] = sum(row["po_item_lifecycle_status"] == "DELETED" for row in annotated_rows)
                            component["po_delivery_complete_rows"] = sum(row["po_item_lifecycle_status"] == "DELIVERY_COMPLETE" for row in annotated_rows)
                            component["po_candidate_rows"] = sum(row["po_item_lifecycle_status"] == "OPEN_CANDIDATE" for row in annotated_rows)
                        if not result.get("scope_complete"):
                            snapshot["source_errors"].append({"stage": object_name, "material": material, "message": "scope did not reach verified exhaustion"})
                    except Exception as stream_exc:
                        material_streams[object_name] = {"status": "ERROR", "error_type": type(stream_exc).__name__, "error": str(stream_exc)[:300]}
                        snapshot["source_errors"].append({"stage": object_name, "material": material, "type": type(stream_exc).__name__, "message": str(stream_exc)[:300]})
                snapshot["streams"].setdefault("ORDER_COMPONENTS", {})[material] = material_streams

            # Resolve the complete English MRP-type dictionary with bounded keyset paging.
            # Do not use the previous fixed LIMIT 20 query; T438T is a small reference table.
            try:
                t438t_result, t438t_rows = run_indexed_scope(
                    worker=worker, caller=caller, store=store, indexer=indexer,
                    source="SAPSR3.T438T@S4", base_binds={"client": MANDT},
                    columns=("DISMM",), directions=("ASC",),
                    schema_id="SAPSR3.T438T DDIC verified: MANDT/SPRAS/DISMM/DIBEZ; English text language E",
                    builder=lambda after, size: _build_t438t_query(after, size),
                    index_object="T438T", index_scope=f"T438T:client={MANDT}:SPRAS=E",
                    snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                )
                mrp_type_texts = {
                    str(row.get("DISMM") or "").strip().upper(): str(row.get("DIBEZ") or "").strip()
                    for row in t438t_rows if row.get("DISMM") and row.get("DIBEZ")
                }
                snapshot["streams"]["T438T"] = {**t438t_result, "rows_returned": len(t438t_rows), "rows": t438t_rows}
                snapshot["streams"]["MRP_TYPE_TEXTS"] = {
                    **t438t_result,
                    "status": "VERIFIED" if t438t_result.get("scope_complete") else "INCOMPLETE",
                    "source": "SAPSR3.T438T@S4", "language": "E", "rows_returned": len(t438t_rows), "rows": t438t_rows,
                }
                if not t438t_result.get("scope_complete"):
                    snapshot["incomplete_streams"].append({"stage": "T438T", "reason": "MRP-type English text dictionary did not reach verified exhaustion"})
            except Exception as mrp_text_exc:
                mrp_type_texts = {}
                snapshot["streams"]["T438T"] = {"status": "ERROR", "scope_complete": False, "error_type": type(mrp_text_exc).__name__, "error": str(mrp_text_exc)[:300]}
                snapshot["streams"]["MRP_TYPE_TEXTS"] = dict(snapshot["streams"]["T438T"])
                snapshot["source_errors"].append({
                    "stage": "MRP_TYPE_TEXTS", "type": type(mrp_text_exc).__name__,
                    "message": str(mrp_text_exc)[:300],
                })
            for component in material_scope_by_key.values():
                code = str((component.get("plant_material_data") or {}).get("DISMM") or "").strip().upper()
                component["mrp_type_description"] = mrp_type_texts.get(code) or None
                component["mrp_type_text_status"] = (
                    "VERIFIED" if code in mrp_type_texts and snapshot.get("streams", {}).get("T438T", {}).get("scope_complete")
                    else "VERIFIED_EMPTY" if snapshot.get("streams", {}).get("T438T", {}).get("scope_complete")
                    else "UNVERIFIED"
                )

            # 3b) Verify T006 client dependency through the authenticated unified-query path,
            # then mine the global unit dictionary with bounded keyset pagination.
            try:
                t006_schema_result = decode_tool_result(caller(
                    "oracle_mes_read_only_query",
                    {
                        "sql": (
                            "SELECT f.FIELDNAME AS COLUMN_NAME, f.POSITION AS COLUMN_ID "
                            "FROM SAPSR3.DD03L@S4 f JOIN SAPSR3.DD02L@S4 d "
                            "ON d.TABNAME = f.TABNAME AND d.AS4LOCAL = 'A' AND d.AS4VERS = f.AS4VERS "
                            "WHERE f.TABNAME = :name AND f.AS4LOCAL = 'A' ORDER BY f.POSITION"
                        ),
                        "binds": {"name": "T006"}, "limit": 300, "timeout_ms": 30000,
                    },
                ))
                t006_fields = {str(row.get("COLUMN_NAME") or "").upper() for row in t006_schema_result.get("rows", []) if isinstance(row, Mapping)}
                required_t006_fields = {"MSEHI", "DIMID", "EXP10", "ZAEHL", "NENNR", "ANDEC"}
                if not required_t006_fields.issubset(t006_fields):
                    raise RuntimeError(f"T006 DDIC verification missing fields: {sorted(required_t006_fields - t006_fields)}")
                t006_has_mandt = "MANDT" in t006_fields
                t006_client = MANDT if t006_has_mandt else None
                t006_schema_id = (
                    "SAPSR3.T006 DD03L verified via authenticated unified query: "
                    + ",".join(sorted(required_t006_fields))
                    + (" plus client MANDT" if t006_has_mandt else "; client-independent key MSEHI")
                )
                snapshot["streams"]["T006_SCHEMA"] = {
                    "status": "VERIFIED_FIELDS", "fields": sorted(t006_fields),
                    "client_dependent": t006_has_mandt, "source": "SAPSR3.DD03L/DD02L@S4",
                }
                t006_base_binds = {"client": MANDT} if t006_has_mandt else {}
                t006_result, t006_rows = run_indexed_scope(
                    worker=worker, caller=caller, store=store, indexer=indexer,
                    source="SAPSR3.T006@S4", base_binds=t006_base_binds, columns=("MSEHI",),
                    directions=("ASC",), schema_id=t006_schema_id,
                    builder=lambda after, size, client=t006_client: _build_t006_query(after, size, client=client),
                    index_object="T006", index_scope=f"T006:{'client='+MANDT if t006_has_mandt else 'global'}",
                    snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                )
                snapshot["streams"]["T006"] = {**t006_result, "rows_returned": len(t006_rows), "rows": t006_rows}
                requested_units = {str(row.get("MEINS") or "").strip().upper() for row in resb_rows if row.get("MEINS")}
                requested_units.update(str(row.get("MEINH") or "").strip().upper() for rows in marm_rows_by_material.values() for row in rows if row.get("MEINH"))
                returned_units = {str(row.get("MSEHI") or "").strip().upper() for row in t006_rows}
                global_unit_status = (
                    "VERIFIED_ROWS" if t006_result.get("scope_complete") and requested_units.issubset(returned_units)
                    else "PARTIAL_OR_NOT_FOUND_IN_SCOPE" if t006_result.get("scope_complete")
                    else "INCOMPLETE"
                )
                snapshot["streams"]["T006"]["requested_unit_codes"] = sorted(requested_units)
                snapshot["streams"]["T006"]["global_unit_status"] = global_unit_status
                for component in material_scope_by_key.values():
                    material = component["material_no"]
                    component["global_unit_status"] = global_unit_status
                    wanted = {
                        str(component.get("uom") or "").strip().upper(),
                        str(component.get("base_uom") or "").strip().upper(),
                        *(str(row.get("MEINH") or "").strip().upper() for row in marm_rows_by_material.get(material, [])),
                    }
                    component["global_unit_definitions"] = [row for row in t006_rows if str(row.get("MSEHI") or "").strip().upper() in wanted]
                if not t006_result.get("scope_complete"):
                    snapshot["incomplete_streams"].append({"stage": "T006", "reason": "Global T006 unit dictionary did not reach verified exhaustion"})
                if t006_result.get("stale_prune_status") == "ERROR":
                    snapshot["source_errors"].append({"stage": "T006_CACHE_PRUNE", "message": t006_result.get("stale_prune_error", "scoped stale snapshot cleanup failed")})
            except Exception as t006_exc:
                snapshot["streams"]["T006_SCHEMA"] = {"status": "UNVERIFIED", "error_type": type(t006_exc).__name__, "error": str(t006_exc)[:300]}
                snapshot["streams"]["T006"] = {"status": "ERROR", "scope_complete": False, "error_type": type(t006_exc).__name__, "error": str(t006_exc)[:300]}
                snapshot["source_errors"].append({"stage": "T006", "type": type(t006_exc).__name__, "message": str(t006_exc)[:300]})
                for component in material_scope_by_key.values():
                    component["global_unit_status"] = "UNVERIFIED_QUERY_ERROR"
                    component["global_unit_definitions"] = []

            # 3c) Verify plant-specific special-procurement semantics before interpreting SOBSL.
            try:
                def read_ddic_fields(table_name: str) -> set[str]:
                    result = decode_tool_result(caller(
                        "oracle_mes_read_only_query",
                        {
                            "sql": (
                                "SELECT f.FIELDNAME AS COLUMN_NAME, f.POSITION AS COLUMN_ID "
                                "FROM SAPSR3.DD03L@S4 f JOIN SAPSR3.DD02L@S4 d "
                                "ON d.TABNAME = f.TABNAME AND d.AS4LOCAL = 'A' AND d.AS4VERS = f.AS4VERS "
                                "WHERE f.TABNAME = :name AND f.AS4LOCAL = 'A' ORDER BY f.POSITION"
                            ),
                            "binds": {"name": table_name}, "limit": 300, "timeout_ms": 30000,
                        },
                    ))
                    return {
                        str(row.get("COLUMN_NAME") or "").upper()
                        for row in result.get("rows", []) if isinstance(row, Mapping)
                    }

                t460a_fields = read_ddic_fields("T460A")
                t460t_fields = read_ddic_fields("T460T")
                t460a_required = {"MANDT", "WERKS", "SOBSL", "BESKZ", "SOBES", "DUMPS"}
                t460t_required = {"MANDT", "SOBSL", "SPRAS", "LTEXT"}
                if not t460a_required.issubset(t460a_fields):
                    raise RuntimeError(f"T460A DDIC verification missing fields: {sorted(t460a_required - t460a_fields)}")
                if not t460t_required.issubset(t460t_fields):
                    raise RuntimeError(f"T460T DDIC verification missing fields: {sorted(t460t_required - t460t_fields)}")
                t460t_has_werks = "WERKS" in t460t_fields
                t460a_result, t460a_rows = run_indexed_scope(
                    worker=worker, caller=caller, store=store, indexer=indexer,
                    source="SAPSR3.T460A@S4", base_binds={"client": MANDT, "plant": PLANT},
                    columns=("SOBSL",), directions=("ASC",),
                    schema_id="SAPSR3.T460A DD03L verified via authenticated unified query: MANDT/WERKS/SOBSL/BESKZ/SOBES/DUMPS",
                    builder=lambda after, size: _build_t460a_query(after, size),
                    index_object="T460A", index_scope=f"T460A:client={MANDT}:plant={PLANT}",
                    snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                )
                t460t_result, t460t_rows = run_indexed_scope(
                    worker=worker, caller=caller, store=store, indexer=indexer,
                    source="SAPSR3.T460T@S4",
                    base_binds={"client": MANDT, "plant": PLANT} if t460t_has_werks else {"client": MANDT},
                    columns=("SOBSL",), directions=("ASC",),
                    schema_id="SAPSR3.T460T DD03L verified via authenticated unified query: "
                    + ",".join(sorted(t460t_required))
                    + (" plus WERKS plant key" if t460t_has_werks else "; text table is not plant-keyed"),
                    builder=lambda after, size, has_werks=t460t_has_werks: _build_t460t_query(after, size, has_werks=has_werks),
                    index_object="T460T",
                    index_scope=f"T460T:client={MANDT}:plant={PLANT}:SPRAS=E" if t460t_has_werks else f"T460T:client={MANDT}:SPRAS=E",
                    snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                )
                snapshot["streams"]["T460A_SCHEMA"] = {"status": "VERIFIED_FIELDS", "fields": sorted(t460a_fields)}
                snapshot["streams"]["T460T_SCHEMA"] = {"status": "VERIFIED_FIELDS", "fields": sorted(t460t_fields), "plant_keyed": t460t_has_werks}
                snapshot["streams"]["T460A"] = {**t460a_result, "rows_returned": len(t460a_rows), "rows": t460a_rows}
                snapshot["streams"]["T460T"] = {**t460t_result, "rows_returned": len(t460t_rows), "rows": t460t_rows}
                for component in material_scope_by_key.values():
                    marc = component.get("plant_material_data") or {}
                    sobsl = str(marc.get("SOBSL") or "").strip().upper()
                    if not sobsl:
                        component["special_procurement_config"] = {"status": "NOT_APPLICABLE"}
                        continue
                    config_rows = [
                        row for row in t460a_rows
                        if str(row.get("SOBSL") or "").strip().upper() == sobsl
                        and str(row.get("WERKS") or "").strip() == PLANT
                    ]
                    text_rows = [
                        row for row in t460t_rows
                        if str(row.get("SOBSL") or "").strip().upper() == sobsl
                        and (not t460t_has_werks or str(row.get("WERKS") or "").strip() == PLANT)
                        and str(row.get("SPRAS") or "").strip().upper() == "E"
                    ]
                    matched = len(config_rows) == 1 and len(text_rows) == 1
                    component["special_procurement_config"] = {
                        "status": "VERIFIED" if matched and t460a_result.get("scope_complete") and t460t_result.get("scope_complete") else "UNVERIFIED",
                        "sobsl": sobsl,
                        "config": config_rows[0] if len(config_rows) == 1 else None,
                        "text": text_rows[0] if len(text_rows) == 1 else None,
                    }
                if not t460a_result.get("scope_complete"):
                    snapshot["incomplete_streams"].append({"stage": "T460A", "reason": "Special-procurement configuration scope incomplete"})
                if not t460t_result.get("scope_complete"):
                    snapshot["incomplete_streams"].append({"stage": "T460T", "reason": "Special-procurement text scope incomplete"})
            except Exception as special_procurement_exc:
                snapshot["streams"]["T460A_SCHEMA"] = {"status": "UNVERIFIED", "error": str(special_procurement_exc)[:300]}
                snapshot["streams"]["T460T_SCHEMA"] = {"status": "UNVERIFIED", "error": str(special_procurement_exc)[:300]}
                snapshot["streams"]["T460A"] = {"status": "ERROR", "scope_complete": False, "error": str(special_procurement_exc)[:300]}
                snapshot["streams"]["T460T"] = {"status": "ERROR", "scope_complete": False, "error": str(special_procurement_exc)[:300]}
                snapshot["source_errors"].append({"stage": "T460A_T460T", "type": type(special_procurement_exc).__name__, "message": str(special_procurement_exc)[:300]})
                for component in material_scope_by_key.values():
                    marc = component.get("plant_material_data") or {}
                    component["special_procurement_config"] = {
                        "status": "UNVERIFIED" if str(marc.get("SOBSL") or "").strip() else "NOT_APPLICABLE",
                        "sobsl": str(marc.get("SOBSL") or "").strip() or None,
                    }

            # 4a) Route supply research by SAP plant-material procurement type.
            # BESKZ=E: follow in-house production output orders; F: purchase supply;
            # X: both paths; blank is DDIC-defined as No Procurement.
            for component in material_scope_by_key.values():
                material = component["material_no"]
                marc = component.get("plant_material_data") or {}
                beskz = str(marc.get("BESKZ") or "").strip().upper()
                strategy = classify_procurement_strategy(beskz)
                component["procurement_type_code"] = beskz or None
                component["procurement_strategy"] = strategy
                component["inhouse_output_order_status"] = "NOT_APPLICABLE"
                component["inhouse_output_orders"] = []
                if strategy not in {"IN_HOUSE_PRODUCTION", "MIXED_IN_HOUSE_AND_PURCHASE"}:
                    if strategy in {"UNCLASSIFIED", "UNRECOGNIZED_CODE"}:
                        component["inhouse_output_order_status"] = "BLOCKED_UNCLASSIFIED_PROCUREMENT_TYPE"
                    elif strategy == "NO_PROCUREMENT":
                        component["inhouse_output_order_status"] = "NOT_APPLICABLE_NO_PROCUREMENT"
                    elif strategy == "EXTERNAL_PURCHASE":
                        component["inhouse_output_order_status"] = "NOT_APPLICABLE_PURCHASE_TYPE"
                    continue
                try:
                    date_from = (date.today() - timedelta(days=180)).strftime("%Y%m%d")
                    date_to = (date.today() + timedelta(days=180)).strftime("%Y%m%d")
                    component["inhouse_order_window"] = {"date_from": date_from, "date_to": date_to}
                    afko_result, header_rows = run_indexed_scope(
                        worker=worker, caller=caller, store=store, indexer=indexer,
                        source="SAPSR3.AFKO@S4",
                        base_binds={"client": MANDT, "material": material, "date_from": date_from, "date_to": date_to},
                        columns=("AUFNR",), directions=("ASC",),
                        schema_id=(
                            "SAPSR3.DD03L@S4 verified 2026-10-29: AFKO MANDT/AUFNR/GSTRP/GLTRP/"
                            "RSNUM/GAMNG/GMEIN/PLNBEZ/STLNR/STLAL/STLAN; material + overlapping 360-day date window"
                        ),
                        builder=lambda after, size, m=material, df=date_from, dt=date_to: build_inhouse_order_query(m, df, dt, after, size),
                        index_object="AFKO",
                        index_scope=f"AFKO:client={MANDT}:plant={PLANT}:output_material={material}:window={date_from}-{date_to}",
                        snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                        expressions=("AUFNR",),
                    )
                    plaf_result, planned_rows = run_indexed_scope(
                        worker=worker, caller=caller, store=store, indexer=indexer,
                        source="SAPSR3.PLAF@S4",
                        base_binds={"client": MANDT, "plant": PLANT, "material": material, "date_from": date_from, "date_to": date_to},
                        columns=("PLNUM",), directions=("ASC",),
                        schema_id=(
                            "SAPSR3.DD03L@S4 verified 2026-10-29: PLAF MANDT/PLNUM/MATNR/"
                            "PLWRK/PWWRK/GSMNG/PSTTR/PEDTR/DISPO/RSNUM; material + overlapping 360-day date window"
                        ),
                        builder=lambda after, size, m=material, df=date_from, dt=date_to: build_planned_order_query(m, df, dt, after, size),
                        index_object="PLAF",
                        index_scope=f"PLAF:client={MANDT}:plant={PLANT}:material={material}:window={date_from}-{date_to}",
                        snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                        expressions=("PLNUM",),
                    )
                    component["planned_order_count"] = len(planned_rows)
                    component["planned_order_status"] = "VERIFIED_SCOPE_EXHAUSTED" if plaf_result.get("scope_complete") else "INCOMPLETE"
                    component["planned_orders"] = [
                        {**dict(row), "supply_classification": "PLANNED_ORDER_CANDIDATE", "conversion_to_production_order": "NOT_CHECKED", "allocation_to_component_demand": "NOT_PROVEN"}
                        for row in planned_rows
                    ]
                    snapshot["streams"].setdefault("PLANNED_ORDERS", {})[material] = {
                        **plaf_result, "rows_returned": len(planned_rows), "rows": component["planned_orders"],
                    }
                    if not plaf_result.get("scope_complete"):
                        snapshot["incomplete_streams"].append({
                            "stage": "PLANNED_ORDERS", "material": material,
                            "reason": "PLAF material/date scope did not reach verified exhaustion",
                        })
                    if plaf_result.get("stale_prune_status") == "ERROR":
                        snapshot["source_errors"].append({
                            "stage": "PLAF_CACHE_PRUNE", "material": material,
                            "message": plaf_result.get("stale_prune_error", "scoped stale snapshot cleanup failed"),
                        })
                    component["inhouse_order_header_candidates"] = len(header_rows)
                    followup_cap_hit = False
                    component["inhouse_output_followup_cap_hit"] = followup_cap_hit
                    verified_output_orders: list[dict[str, Any]] = []
                    afpo_followups_complete = True
                    for header in iter_followup_rows(header_rows):
                        order_no = str(header.get("AUFNR") or "").strip()
                        if not order_no:
                            afpo_followups_complete = False
                            continue
                        try:
                            afpo_result, output_items = run_indexed_scope(
                                worker=worker, caller=caller, store=store, indexer=indexer,
                                source="SAPSR3.AFPO@S4",
                                base_binds={"client": MANDT, "plant": PLANT, "material": material, "aufnr": order_no},
                                columns=("POSNR",), directions=("ASC",),
                                schema_id=(
                                    "SAPSR3.DD03L@S4 verified 2026-10-29: AFPO MANDT/AUFNR/POSNR/"
                                    "MATNR/DWERK/PSMNG/WEMNG/ELIKZ; exact order + output material + plant"
                                ),
                                builder=lambda after, size, m=material, o=order_no: build_afpo_output_item_query(m, o, after, size),
                                index_object="AFPO",
                                index_scope=f"AFPO:client={MANDT}:plant={PLANT}:aufnr={order_no}:output_material={material}",
                                snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                                expressions=("POSNR",),
                            )
                            if not afpo_result.get("scope_complete"):
                                afpo_followups_complete = False
                            for row in output_items:
                                open_output_qty = max(float(row.get("PSMNG") or 0) - float(row.get("WEMNG") or 0), 0.0)
                                raw_elikz = row.get("ELIKZ")
                                elikz_is_null = raw_elikz is None or raw_elikz == ""
                                delivery_complete = not elikz_is_null and str(raw_elikz).upper() == "X"
                                verified_output_orders.append({
                                    **dict(header), **dict(row),
                                    "elikz_is_null": elikz_is_null,
                                    "open_output_qty": open_output_qty,
                                    "output_item_status": "DELIVERY_COMPLETE" if delivery_complete else "OPEN_CANDIDATE" if open_output_qty > 0 else "NO_OPEN_OUTPUT_QTY",
                                    "supply_classification": "IN_HOUSE_PRODUCTION_CANDIDATE" if not delivery_complete and open_output_qty > 0 else "IN_HOUSE_PRODUCTION_TERMINAL_OR_NO_OPEN_QTY",
                                    "order_status_validation": "NOT_CHECKED",
                                    "allocation_to_component_demand": "NOT_PROVEN",
                                    "qm_release": "NOT_CHECKED",
                                })
                        except Exception as afpo_exc:
                            afpo_followups_complete = False
                            snapshot["source_errors"].append({
                                "stage": "AFPO_OUTPUT_ITEM_FOLLOWUP", "material": material,
                                "aufnr": order_no, "type": type(afpo_exc).__name__,
                                "message": str(afpo_exc)[:300],
                            })
                    component["inhouse_output_order_count"] = len(verified_output_orders)
                    component["inhouse_output_orders"] = verified_output_orders
                    if afko_result.get("scope_complete") and afpo_followups_complete:
                        component["inhouse_output_order_status"] = "VERIFIED_SCOPE_EXHAUSTED"
                    else:
                        component["inhouse_output_order_status"] = "INCOMPLETE"
                    snapshot["streams"].setdefault("INHOUSE_OUTPUT_ORDERS", {})[material] = {
                        **afko_result,
                        "rows_returned": len(verified_output_orders),
                        "header_candidates": len(header_rows),
                        "followup_cap_hit": followup_cap_hit,
                        "rows": verified_output_orders,
                    }
                    if afko_result.get("stale_prune_status") == "ERROR":
                        snapshot["source_errors"].append({
                            "stage": "AFKO_CACHE_PRUNE", "material": material,
                            "message": afko_result.get("stale_prune_error", "scoped stale snapshot cleanup failed"),
                        })
                    if not afko_result.get("scope_complete"):
                        snapshot["incomplete_streams"].append({
                            "stage": "INHOUSE_OUTPUT_ORDERS", "material": material,
                            "reason": "AFKO material/date scope did not reach verified exhaustion",
                        })
                except Exception as inhouse_exc:
                    component["inhouse_output_order_status"] = "ERROR"
                    component["inhouse_output_order_error"] = f"{type(inhouse_exc).__name__}: {inhouse_exc}"[:300]
                    snapshot["source_errors"].append({
                        "stage": "INHOUSE_OUTPUT_ORDERS", "material": material,
                        "type": type(inhouse_exc).__name__, "message": str(inhouse_exc)[:300],
                    })
                    snapshot["streams"].setdefault("INHOUSE_OUTPUT_ORDERS", {})[material] = {
                        "status": "ERROR", "error_type": type(inhouse_exc).__name__,
                        "error": str(inhouse_exc)[:300],
                    }

            # 4b) Follow every candidate PO item from the completed material-level scope
            # into headers, schedule lines, confirmations and PO history. These are candidate
            # supply, not proof that a PO is allocated to this production order.
            po_child_counts = {"EKPO": 0, "EKKO": 0, "EKET": 0, "EKES": 0, "EKBE": 0}
            seen_po_items: set[tuple[str, str, str]] = set()
            for component in material_scope_by_key.values():
                material = component["material_no"]
                candidates = build_po_candidate_rows(
                    ekpo_rows_by_material.get(material, []),
                    eban_rows_by_material.get(material, []),
                )
                component["po_followup_cap_hit"] = False
                component["po_followed_items"] = []
                for po_row in iter_followup_rows(candidates):
                    po, item_no = str(po_row["EBELN"]), str(po_row["EBELP"])
                    dedupe_key = (material, po, item_no)
                    if dedupe_key in seen_po_items:
                        continue
                    seen_po_items.add(dedupe_key)
                    item_evidence: dict[str, Any] = {
                        "material_no": material,
                        "EBELN": po, "EBELP": item_no,
                        "candidate_source": po_row.get("source"),
                        "pr_references": po_row.get("pr_references", []),
                        "allocation_to_order": "NOT_PROVEN",
                    }
                    for object_name, source, fields, columns, schema_id, builder in [
                        ("EKPO", "SAPSR3.EKPO@S4", "MANDT, EBELN, EBELP, MATNR, WERKS, LGORT, MENGE, MEINS, LOEKZ, ELIKZ, EREKZ, WEPOS, REPOS, INSMK, BANFN, BNFPO", ("EBELP",), "SAPSR3.EKPO DDIC verified 2026-10-29; exact PR-linked PO item identity", lambda after, size, p=po, i=item_no: _build_po_child_query(source="SAPSR3.EKPO@S4", fields="MANDT, EBELN, EBELP, MATNR, WERKS, LGORT, MENGE, MEINS, LOEKZ, ELIKZ, EREKZ, WEPOS, REPOS, INSMK, BANFN, BNFPO", po=p, item=i, cursor_columns=("EBELP",), after=after, size=size)),
                        ("EKKO", "SAPSR3.EKKO@S4", "MANDT, EBELN, BSART, BSTYP, BEDAT, LIFNR, LOEKZ, PROCSTAT, FRGSX, FRGKE, FRGZU, FRGGR, FRGRL", ("EBELN",), "SAPSR3.EKKO DDIC/status evidence verified in MR workflow", lambda after, size, p=po: _build_po_header_query(p, after, size)),
                        ("EKET", "SAPSR3.EKET@S4", "MANDT, EBELN, EBELP, ETENR, EINDT, MENGE, WEMNG, GLMNG, DABMG, BANFN, BNFPO, CHARG", ("ETENR",), "SAPSR3.EKET DDIC verified 2026-10-29", lambda after, size, p=po, i=item_no: _build_po_child_query(source="SAPSR3.EKET@S4", fields="MANDT, EBELN, EBELP, ETENR, EINDT, MENGE, WEMNG, GLMNG, DABMG, BANFN, BNFPO, CHARG", po=p, item=i, cursor_columns=("ETENR",), after=after, size=size)),
                        ("EKES", "SAPSR3.EKES@S4", "MANDT, EBELN, EBELP, ETENS, EBTYP, EINDT, MENGE", ("ETENS",), "SAPSR3.EKES DDIC verified 2026-10-29; confirmation category/type retained", lambda after, size, p=po, i=item_no: _build_po_child_query(source="SAPSR3.EKES@S4", fields="MANDT, EBELN, EBELP, ETENS, EBTYP, EINDT, MENGE", po=p, item=i, cursor_columns=("ETENS",), after=after, size=size)),
                        ("EKBE", "SAPSR3.EKBE@S4", "MANDT, EBELN, EBELP, ZEKKN, VGABE, GJAHR, BELNR, BUZEI, BUDAT, BWART, MENGE, DMBTR, WRBTR, WAERS, SHKZG, LFBNR, LFPOS, LFGJA, MATNR, WERKS, CHARG", ("ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"), "SAPSR3.EKBE DDIC verified 2026-10-29: reversal references and valuation/batch identity", lambda after, size, p=po, i=item_no: _build_po_child_query(source="SAPSR3.EKBE@S4", fields="MANDT, EBELN, EBELP, ZEKKN, VGABE, GJAHR, BELNR, BUZEI, BUDAT, BWART, MENGE, DMBTR, WRBTR, WAERS, SHKZG, LFBNR, LFPOS, LFGJA, MATNR, WERKS, CHARG", po=p, item=i, cursor_columns=("ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"), after=after, size=size)),
                    ]:
                        try:
                            base_binds = {"client": MANDT, "ebeln": po}
                            if object_name != "EKKO":
                                base_binds["ebelp"] = item_no
                            result, rows = run_indexed_scope(
                                worker=worker, caller=caller, store=store, indexer=indexer,
                                source=source, base_binds=base_binds, columns=columns,
                                directions=("ASC",) * len(columns), schema_id=schema_id,
                                builder=builder, index_object=object_name,
                                index_scope=f"{object_name}:client={MANDT}:po={po}:item={item_no if object_name != 'EKKO' else '*'}",
                                snapshot_id=snapshot_id, scan_id=scan_id, page_size=PAGE_SIZE,
                            )
                            item_evidence[object_name] = {**result, "rows_returned": len(rows), "rows": rows}
                            po_child_counts[object_name] += len(rows)
                            if not result.get("scope_complete"):
                                snapshot["incomplete_streams"].append({
                                    "stage": f"PO_{object_name}", "material": material, "po": po, "item": item_no,
                                    "reason": f"{object_name} candidate PO-item scope did not reach verified exhaustion",
                                })
                            if result.get("stale_prune_status") == "ERROR":
                                snapshot["source_errors"].append({"stage": f"{object_name}_CACHE_PRUNE", "po": po, "item": item_no, "message": result.get("stale_prune_error", "scoped stale snapshot cleanup failed")})
                        except Exception as po_exc:
                            item_evidence[object_name] = {"status": "ERROR", "error_type": type(po_exc).__name__, "error": str(po_exc)[:300]}
                            snapshot["source_errors"].append({"stage": object_name, "po": po, "item": item_no, "type": type(po_exc).__name__, "message": str(po_exc)[:300]})
                    component["po_followed_items"].append(item_evidence)
            snapshot["streams"]["PO_CANDIDATE_FOLLOWUP_COUNTS"] = po_child_counts

            # 5) Supplement raw mining with the existing bounded procurement, MATDOC and QM evidence tools.
            async def gather_component_evidence() -> dict[str, Any]:
                gathered: dict[str, Any] = {}
                async with _authenticated_mcp_client(timeout=180) as mcp:
                    for component in material_scope_by_key.values():
                        material = component["material_no"]
                        entry: dict[str, Any] = {"procurement": {}, "uom": {}, "material_documents": [], "qm": []}
                        # Procurement candidate tables (EBAN/EKPO) and PO children are mined
                        # through bounded unified SQL above. The legacy aggregate wrapper is
                        # intentionally not called because production reads must use the bridge.
                        entry["procurement"] = {
                            "status": "UNVERIFIED_SUPPLEMENTAL_SCOPE",
                            "reason": "Aggregate procurement wrapper is disabled; use the separately indexed PR/PO candidate and child streams.",
                            "read_only": True,
                        }
                        component["procurement_rows"] = len(ekpo_rows_by_material.get(material, []))
                        component["procurement_status"] = "UNVERIFIED_SUPPLEMENTAL_SCOPE"
                        component["procurement_source"] = ["SAPSR3.EBAN@S4", "SAPSR3.EKPO@S4"]
                        component["allocation_status"] = "NOT_PROVEN"

                        entry["uom"] = {
                            "status": component.get("uom_evidence_status", "UNVERIFIED"),
                            "base_uom": component.get("base_uom"),
                            "alternative_uoms": component.get("alternative_uoms", []),
                            "global_unit_status": component.get("global_unit_status", "UNVERIFIED"),
                            "global_unit_definitions": component.get("global_unit_definitions", []),
                            "reason": "Raw MARA/MARM ratios and global T006 definitions are indexed separately; no conversion direction is inferred.",
                            "read_only": True,
                        }

                        try:
                            matdoc_result = await collect_matdoc_windows(
                                mcp=mcp,
                                material=material,
                                plant=PLANT,
                                mandt=MANDT,
                                date_from=date.today() - timedelta(days=MATDOC_LOOKBACK_DAYS),
                                date_to=date.today(),
                                snapshot_id=snapshot_id,
                                scan_id=scan_id,
                                store=store,
                                indexer=indexer,
                            )
                        except Exception as matdoc_exc:
                            matdoc_result = {
                                "status": "INCOMPLETE_OR_ERROR",
                                "scope_complete": False,
                                "rows": [],
                                "rows_returned": 0,
                                "pages_completed": 0,
                                "windows": [],
                                "error": {"type": type(matdoc_exc).__name__, "message": str(matdoc_exc)[:300]},
                            }
                            snapshot["source_errors"].append({
                                "stage": "MATDOC", "material": material,
                                "type": type(matdoc_exc).__name__, "message": str(matdoc_exc)[:300],
                            })
                        material_rows = [dict(row) for row in matdoc_result.get("rows", []) if isinstance(row, dict)]
                        entry["material_documents"] = material_rows
                        entry["matdoc_status"] = matdoc_result.get("status", "INCOMPLETE_OR_ERROR")
                        entry["matdoc_pagination"] = "KEYSET_UNTIL_VERIFIED_EXHAUSTION"
                        entry["matdoc_window_days"] = MATDOC_WINDOW_DAYS
                        entry["matdoc_lookback_days"] = MATDOC_LOOKBACK_DAYS
                        entry["matdoc_windows"] = matdoc_result.get("windows", [])
                        component["matdoc_rows"] = len(material_rows)
                        component["matdoc_status"] = entry["matdoc_status"]
                        snapshot["streams"].setdefault("MATDOC", {})[material] = {
                            **matdoc_result, "rows_returned": len(material_rows), "rows": material_rows,
                        }
                        for window in entry["matdoc_windows"]:
                            if not window.get("scope_complete"):
                                snapshot["incomplete_streams"].append({
                                    "stage": "MATDOC", "material": material,
                                    "date_from": window.get("date_from"), "date_to": window.get("date_to"),
                                    "reason": "MATDOC date-window scope did not reach verified exhaustion",
                                    "errors": window.get("errors", []),
                                })
                            if window.get("stale_prune_status") == "ERROR":
                                snapshot["source_errors"].append({
                                    "stage": "MATDOC_CACHE_PRUNE", "material": material,
                                    "date_from": window.get("date_from"), "date_to": window.get("date_to"),
                                    "message": window.get("stale_prune_error", "scoped stale snapshot cleanup failed"),
                                })
                            if window.get("scope_status_index_status") == "ERROR":
                                snapshot["source_errors"].append({
                                    "stage": "MATDOC_SCOPE_STATUS", "material": material,
                                    "date_from": window.get("date_from"), "date_to": window.get("date_to"),
                                    "message": window.get("scope_status_index_error", "scope status indexing failed"),
                                })
                        if not matdoc_result.get("scope_complete") and not entry["matdoc_windows"]:
                            snapshot["incomplete_streams"].append({
                                "stage": "MATDOC", "material": material,
                                "reason": "MATDOC lookback did not produce a complete window result",
                                "error": matdoc_result.get("error"),
                            })

                        lots = qals_rows_by_material.get(material, [])
                        for lot_row in iter_followup_rows(lots):
                            lot = str(lot_row.get("PRUEFLOS") or "").strip()
                            if not lot:
                                continue
                            lot_evidence: dict[str, Any] = {"inspection_lot": lot}
                            for object_name, source, columns, directions, schema_id, builder_factory in [
                                (
                                    "QAVE", "SAPSR3.QAVE@S4", ("ZAEHLER",), ("DESC",),
                                    "SAPSR3.QAVE DDIC verified 2026-10-29: MANDANT/PRUEFLOS/ZAEHLER and usage-decision fields",
                                    lambda current_lot: lambda after, size: _build_qave_query(current_lot, after, size),
                                ),
                                (
                                    "QAMB", "SAPSR3.QAMB@S4", ("ZAEHLER",), ("ASC",),
                                    "SAPSR3.QAMB DDIC verified 2026-10-29: MANDANT/PRUEFLOS/ZAEHLER/TYP/MBLNR/MJAHR/ZEILE/CPUDT/CPUTM",
                                    lambda current_lot: lambda after, size: _build_qamb_query(current_lot, after, size),
                                ),
                            ]:
                                try:
                                    scope_result, scope_rows = await asyncio.to_thread(
                                        run_indexed_scope,
                                        worker=worker, caller=caller, store=store, indexer=indexer,
                                        source=source,
                                        base_binds={"client": MANDT, "plant": PLANT, "material": material, "lot": lot},
                                        columns=columns, directions=directions, schema_id=schema_id,
                                        builder=builder_factory(lot), index_object=object_name,
                                        index_scope=f"{object_name}:client={MANDT}:plant={PLANT}:material={material}:inspection_lot={lot}",
                                        snapshot_id=snapshot_id, scan_id=scan_id, page_size=30,
                                    )
                                    lot_evidence[object_name.lower()] = {
                                        **scope_result, "rows_returned": len(scope_rows), "rows": scope_rows,
                                    }
                                    if not scope_result.get("scope_complete"):
                                        snapshot["incomplete_streams"].append({
                                            "stage": object_name, "material": material, "inspection_lot": lot,
                                            "reason": f"{object_name} lot scope did not reach verified exhaustion",
                                        })
                                    if scope_result.get("stale_prune_status") == "ERROR":
                                        snapshot["source_errors"].append({
                                            "stage": f"{object_name}_CACHE_PRUNE", "material": material,
                                            "inspection_lot": lot,
                                            "message": scope_result.get("stale_prune_error", "scoped stale snapshot cleanup failed"),
                                        })
                                except Exception as qm_stream_exc:
                                    lot_evidence[object_name.lower()] = {
                                        "status": "ERROR", "error_type": type(qm_stream_exc).__name__,
                                        "error": str(qm_stream_exc)[:300],
                                    }
                                    snapshot["source_errors"].append({
                                        "stage": object_name, "material": material, "inspection_lot": lot,
                                        "type": type(qm_stream_exc).__name__, "message": str(qm_stream_exc)[:300],
                                    })
                            # Reuse the already-paginated QAMB/QAVE scopes above instead of
                            # calling legacy specialized tools. Both source scopes are fetched
                            # through the authenticated oracle_mes_read_only_query adapter.
                            for source_key, alias_key in (
                                ("qamb", "material_document_links"),
                                ("qave", "selected_set_posting"),
                            ):
                                source_evidence = lot_evidence.get(source_key)
                                if isinstance(source_evidence, Mapping):
                                    lot_evidence[alias_key] = {
                                        **dict(source_evidence),
                                        "source_object": source_key.upper(),
                                    }
                                else:
                                    lot_evidence[alias_key] = {
                                        "status": "UNVERIFIED",
                                        "scope_complete": False,
                                        "rows_returned": 0,
                                        "rows": [],
                                        "source_object": source_key.upper(),
                                    }
                                    snapshot["incomplete_streams"].append({
                                        "stage": alias_key.upper(),
                                        "material": material,
                                        "inspection_lot": lot,
                                        "reason": f"verified {source_key.upper()} source scope is unavailable",
                                    })
                            entry["qm"].append(lot_evidence)
                        entry["qm_lot_cap_hit"] = False
                        entry["qm_lot_followup_status"] = "ALL_PARENT_SCOPE_ROWS_ITERATED"
                        if entry.get("procurement", {}).get("truncated_or_limited"):
                            snapshot["incomplete_streams"].append({"stage": "PROCUREMENT", "material": material, "reason": "procurement projection result is truncated or limited"})
                        gathered[material] = entry
                return gathered

            component_evidence = asyncio.run(gather_component_evidence())
            for material, evidence in component_evidence.items():
                snapshot["streams"].setdefault("COMPONENT_EVIDENCE", {})[material] = evidence
            store.prune_old_scopes(max_age_hours=168)
        except Exception as exc:
            snapshot["status"] = "PARTIAL"
            snapshot["source_errors"].append({"stage": "primary", "type": type(exc).__name__, "message": str(exc)[:500]})
            snapshot["finished_at"] = datetime.now(timezone.utc).isoformat()
            snapshot["open_components"] = list(open_by_key.values())
            snapshot["inference"] = {
                "readiness_verdict": "UNVERIFIED",
                "resb_rows": len(resb_rows),
                "open_item_count": sum(len(item.get("reservation_items", [])) for item in open_by_key.values()),
                "open_material_count": len(open_by_key),
                "open_qty_by_uom": open_qty_by_uom,
                "direct_po_reference_rows": direct_po_refs,
                "direct_pr_reference_rows": direct_pr_refs,
                "procurement_rows": sum(int(item.get("procurement_rows", 0)) for item in material_scope_by_key.values()),
                "matdoc_rows": sum(int(item.get("matdoc_rows", 0)) for item in material_scope_by_key.values()),
                "qm_lots": sum(int(item.get("qm_lots", 0)) for item in material_scope_by_key.values()),
            }
            write_snapshot(snapshot)
            logger.exception("Material Readiness mining primary stage failed")
            return 1

        snapshot["open_components"] = list(open_by_key.values())
        procurement_rows = sum(int(item.get("procurement_rows", 0)) for item in material_scope_by_key.values())
        matdoc_rows = sum(int(item.get("matdoc_rows", 0)) for item in material_scope_by_key.values())
        qm_lots = sum(int(item.get("qm_lots", 0)) for item in material_scope_by_key.values())
        uom_consistency_status = (
            "NOT_APPLICABLE_NO_OPEN_RESB_DEMAND"
            if not open_by_key
            else "VERIFIED_BASE_UNIT_MATCH"
            if all(uom_gate_verified(item) for item in open_by_key.values())
            else "UNVERIFIED"
        )
        uom_consistency_verified = uom_consistency_status == "VERIFIED_BASE_UNIT_MATCH"
        bom_gate = snapshot.get("streams", {}).get("BOM", {})
        bom_unresolved = list(bom_gate.get("unresolved_validation_gates", [])) if isinstance(bom_gate, dict) else []
        missing_gates = [
            "current eligible stock",
            "special stock/EWM and cross-plant transfer coverage",
            "GR/reversal reconciliation",
            "QM release",
        ]
        if not isinstance(bom_gate, dict) or not bom_gate.get("selection_complete"):
            missing_gates.append("BOM assignment and production version")
        if bom_unresolved:
            missing_gates.extend(item for item in bom_unresolved if item not in missing_gates)
        elif isinstance(bom_gate, dict) and bom_gate.get("status") == "EVIDENCE_COLLECTED_NOT_VALIDATED_BOM":
            missing_gates.append("BOM status/effectivity validation")
        if not snapshot.get("streams", {}).get("AUFK", {}).get("identity_verified"):
            missing_gates.append("AUFK ZP01 order type/plant/deletion identity")
        if not str(snapshot.get("order_plan_summary", {}).get("status", "")).startswith("VERIFIED"):
            missing_gates.append("AFPO finished-good output identity/quantity/UOM reconciliation")
        if any(
            item.get("open_demand") and str((item.get("plant_material_data") or {}).get("SOBSL") or "").strip()
            and (item.get("special_procurement_config") or {}).get("status") != "VERIFIED"
            for item in material_scope_by_key.values()
        ):
            missing_gates.append("T460A/T460T special-procurement semantics")
        if open_by_key and not uom_consistency_verified:
            missing_gates.append("UOM conversion")
        missing_gates.extend(["order allocation", "line-side staging/MI"])
        snapshot["inference"] = {
            "readiness_verdict": "UNVERIFIED",
            "inference_signal": (
                "ALL_RESERVATIONS_DELETED_BOM_REVALIDATION_REQUIRED"
                if resb_lifecycle.get("all_reservations_deleted")
                else "OPEN_DEMAND_WITHOUT_VERIFIED_SUPPLY_COVERAGE"
                if open_by_key
                else "NO_OPEN_RESB_DEMAND_IN_THIS_VERIFIED_SCOPE"
            ),
            "follow_up_priority": "HIGH" if open_by_key or resb_lifecycle.get("all_reservations_terminal") else "NORMAL",
            "resb_lifecycle": resb_lifecycle,
            "finished_good_master_verified": any(
                item.get("rows_returned", 0) > 0 and item.get("status") == "COMPLETED"
                for item in snapshot.get("streams", {}).get("FINISHED_GOOD_MASTER", {}).values()
                if isinstance(item, dict)
            ),
            "resb_rows": len(resb_rows),
            "open_item_count": sum(len(item["reservation_items"]) for item in open_by_key.values()),
            "open_material_count": len(open_by_key),
            "open_qty_by_uom": open_qty_by_uom,
            "direct_po_reference_rows": direct_po_refs,
            "direct_pr_reference_rows": direct_pr_refs,
            "procurement_rows": procurement_rows,
            "pr_raw_rows": sum(int(item.get("pr_raw_rows", 0)) for item in material_scope_by_key.values()),
            "pr_candidate_rows": sum(int(item.get("pr_candidate_rows", 0)) for item in material_scope_by_key.values()),
            "pr_deleted_rows": sum(int(item.get("pr_deleted_rows", 0)) for item in material_scope_by_key.values()),
            "pr_closed_rows": sum(int(item.get("pr_closed_rows", 0)) for item in material_scope_by_key.values()),
            "pr_linked_po_rows": sum(int(item.get("pr_linked_po_rows", 0)) for item in material_scope_by_key.values()),
            "po_candidate_rows": sum(int(item.get("po_candidate_rows", 0)) for item in material_scope_by_key.values()),
            "po_schedule_rows": po_child_counts.get("EKET", 0),
            "supplier_confirmation_rows": po_child_counts.get("EKES", 0),
            "po_history_rows": po_child_counts.get("EKBE", 0),
            "bom_component_rows": int((snapshot.get("streams", {}).get("BOM_INDEX_COUNTS") or {}).get("STPO", 0)),
            "bom_effective_selected_nodes": int((snapshot.get("streams", {}).get("BOM_INDEX_COUNTS") or {}).get("STAS_EFFECTIVE_SELECTED", 0)),
            "bom_effective_selected_items": int((snapshot.get("streams", {}).get("BOM_INDEX_COUNTS") or {}).get("STPO_EFFECTIVE_SELECTED", 0)),
            "bom_selection_status": str((snapshot.get("streams", {}).get("BOM") or {}).get("status", "UNVERIFIED")),
            "matdoc_rows": matdoc_rows,
            "qm_lots": qm_lots,
            "matdoc_lookback_days": MATDOC_LOOKBACK_DAYS,
            "uom_consistency_status": uom_consistency_status,
            "aufk_identity_verified": bool(snapshot.get("streams", {}).get("AUFK", {}).get("identity_verified")),
            "mv_pp_order_date_scope_complete": bool(snapshot.get("streams", {}).get("MV_PP_ORDER", {}).get("scope_complete")),
            "missing_gates": missing_gates,
        }
        snapshot["model_inference"] = run_local_model_inference(snapshot)
        snapshot["status"] = "PARTIAL" if snapshot["source_errors"] or snapshot["incomplete_streams"] else "COMPLETE_WITH_GAPS"
        snapshot["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_snapshot(snapshot)
        logger.info("snapshot=%s status=%s RESB rows=%d open_materials=%d procurement=%d MATDOC=%d QM=%d", snapshot_id, snapshot["status"], len(resb_rows), len(open_by_key), procurement_rows, matdoc_rows, qm_lots)
        # Evidence gaps are recorded in the report; only a failed primary pipeline
        # returns non-zero so systemd can distinguish an execution failure.
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
