"""Authenticated Local Cline transport for the unified MES read-only query tool.

This adapter submits one bounded Cline task and trusts only the exact structured
content_end event for the registered unified query tool. Model prose is never a
source of query data. Missing or ambiguous evidence fails closed.
"""
from __future__ import annotations

import asyncio
import errno
import ipaddress
import json
import logging
import os
import re
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlparse
from typing import Any, Callable

from ..pagination import PaginationContractError
from ..query_timeout import (
    DEFAULT_QUERY_TIMEOUT_MS,
    MAX_SAP_DB_LINK_TIMEOUT_MS,
    TRANSPORT_CLEANUP_MARGIN_SECONDS,
    validate_query_timeout_ms,
)

# Primary unified query tool — always permitted for production reads.
_UNIFIED_QUERY_NAME = "oracle_mes_read_only_query"
# The bridge response identifies the provider-qualified tool registered by mes_bridge.MES_MCP_TOOL.
_UNIFIED_QUERY_SOURCE_TOOL = "mes_mcp-oracle_mes_read_only_query"
_UNIFIED_CLINE_NAME = f"mes-mcp__{_UNIFIED_QUERY_NAME}"

# Public-facing identifiers — used by tests and other modules to reference the unified query tool.
TOOL_NAME = _UNIFIED_QUERY_NAME
CLINE_TOOL_NAME = _UNIFIED_CLINE_NAME

# Task-dispatch allowlist: AuthenticatedLocalClineToolCaller may only request the unified query tool and attempt_completion. The bridge caller (AuthenticatedLocalClineBridgeCaller) bypasses task dispatch entirely via _dispatch().
_ALLOWED_TOOL_SLUGS: tuple[str, ...] = (_UNIFIED_CLINE_NAME, "attempt_completion")

_ALLOWED_TOOLS: tuple[str, ...] = _ALLOWED_TOOL_SLUGS
_TERMINAL = {"completed", "failed", "cancelled"}
_MAX_PAGE_SIZE = 1000
BRIDGE_MAX_RETRIES = 2
BRIDGE_RETRY_INITIAL_DELAY_SECONDS = 0.5
BRIDGE_RETRY_MAX_DELAY_SECONDS = 4.0
_TRANSIENT_ORACLE_CODES = (
    "ORA-03113", "ORA-03114", "ORA-03135", "ORA-12170",
    "ORA-12537", "ORA-12541", "ORA-12547", "ORA-12560",
)
_TRANSIENT_RESULT_STATUSES = {
    "TIMEOUT", "TIMED_OUT", "DB_LINK_TIMEOUT", "TRANSIENT_ERROR",
    "SERVICE_UNAVAILABLE", "UNAVAILABLE", "CONNECTION_ERROR",
}
_RETRYABLE_HTTP_STATUSES = {408, 425, 429, 500, 502, 503, 504}
logger = logging.getLogger(__name__)


def _is_transient_bridge_exception(exc: BaseException, seen: set[int] | None = None) -> bool:
    """Recognize transport failures only; policy/SQL/authorization errors are permanent."""
    visited = seen if seen is not None else set()
    if id(exc) in visited:
        return False
    visited.add(id(exc))
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError)):
        return True
    if isinstance(exc, OSError) and exc.errno in {
        errno.ECONNABORTED, errno.ECONNREFUSED, errno.ECONNRESET,
        errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EPIPE, errno.ETIMEDOUT,
    }:
        return True
    response = getattr(exc, "response", None)
    if getattr(response, "status_code", None) in _RETRYABLE_HTTP_STATUSES:
        return True
    name = type(exc).__name__.lower()
    if name == "mcperror" and str(exc).strip().lower() in {
        "connection closed", "connection reset", "transport closed",
    }:
        return True
    message = str(exc).strip().lower()
    if (
        name == "mcpclienterror"
        and message.startswith("error executing tool mes_read_only_query:")
        and "unhandled errors in a taskgroup" in message
    ):
        return True
    if any(token in name for token in (
        "connecttimeout", "readtimeout", "writetimeout", "connecterror",
        "readerror", "writeerror", "networkerror", "remoteprotocolerror",
        "endofstream", "connectionclosed", "serverdisconnected",
    )):
        return True
    nested = getattr(exc, "exceptions", ())
    if any(_is_transient_bridge_exception(item, visited) for item in nested):
        return True
    for item in (getattr(exc, "__cause__", None), getattr(exc, "__context__", None)):
        if isinstance(item, BaseException) and _is_transient_bridge_exception(item, visited):
            return True
    return False


def _transient_bridge_result_status(payload: Any) -> str | None:
    """Return a retryable status only for explicit transient bridge/Oracle failures."""
    if not isinstance(payload, Mapping):
        return None
    candidates = [payload]
    for key in ("structuredContent", "structured_content", "result"):
        nested = payload.get(key)
        if isinstance(nested, Mapping):
            candidates.append(nested)
    for candidate in candidates:
        status = str(candidate.get("result_status", candidate.get("status", ""))).upper()
        error = str(candidate.get("error", candidate.get("message", ""))).upper()
        if status in _TRANSIENT_RESULT_STATUSES:
            return status
        if any(code in error for code in _TRANSIENT_ORACLE_CODES):
            return next(code for code in _TRANSIENT_ORACLE_CODES if code in error)
        content = candidate.get("content")
        if isinstance(content, list):
            text = " ".join(
                str(item.get("text", "")) for item in content if isinstance(item, Mapping)
            ).upper()
            if any(code in text for code in _TRANSIENT_ORACLE_CODES):
                return next(code for code in _TRANSIENT_ORACLE_CODES if code in text)
    return None


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _parse_json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    candidate = value
    for _ in range(3):
        if not isinstance(candidate, str):
            break
        try:
            candidate = json.loads(candidate)
        except (json.JSONDecodeError, TypeError) as exc:
            raise PaginationContractError("Local Cline query result is not valid structured JSON") from exc
        if isinstance(candidate, Mapping):
            return dict(candidate)
    raise PaginationContractError("Local Cline query result did not contain a JSON object")


def _decode_tool_output(output: Any) -> dict[str, Any]:
    if not isinstance(output, Mapping):
        raise PaginationContractError("unified query tool output is missing or truncated")
    if output.get("isError") is True or output.get("is_error") is True or output.get("error"):
        raise PaginationContractError("unified query tool returned an error")
    structured = output.get("structuredContent", output.get("structured_content"))
    if isinstance(structured, Mapping):
        result = dict(structured)
    else:
        content = output.get("content")
        if not isinstance(content, list):
            # Some Cline versions expose the decoded object directly.
            result = dict(output) if isinstance(output.get("rows"), list) else {}
        else:
            result = {}
            for item in content:
                if not isinstance(item, Mapping) or not isinstance(item.get("text"), str):
                    continue
                try:
                    parsed = _parse_json_object(item["text"])
                except PaginationContractError:
                    continue
                result = parsed
                break
    if not isinstance(result.get("rows"), list):
        raise PaginationContractError("unified query result has no complete rows list")
    status = str(result.get("result_status", result.get("status", ""))).upper()
    if result.get("error") or status in {"ERROR", "FAILED", "REJECTED", "UNVERIFIED"}:
        raise PaginationContractError("unified query result is not verified")
    return result


class AuthenticatedLocalClineToolCaller:
    """Synchronous caller backed by authenticated Local Cline task dispatch."""

    # The task-dispatch adapter is not the direct authenticated bridge used by the miner.
    authenticated_dispatch_ready = False

    def __init__(
        self,
        endpoint: str | None = None,
        token: str | None = None,
        workspace: str | Path | None = None,
        client_factory: Callable[..., Any] | None = None,
        max_events: int = 20000,
    ) -> None:
        raw_endpoint = (endpoint or os.environ.get("CLINE_MCP_URL", "http://10.100.10.156:8765/mcp")).strip()
        parsed_endpoint = urlparse(raw_endpoint)
        if parsed_endpoint.path.rstrip("/").endswith("/mcp"):
            raw_endpoint = parsed_endpoint._replace(path=parsed_endpoint.path.rstrip("/") + "/").geturl()
        self._endpoint = raw_endpoint
        self._token = (token if token is not None else os.environ.get("CLINE_MCP_TOKEN", "")).strip()
        self._workspace = Path(workspace or os.environ.get("MR_MINING_LOCAL_CLINE_WORKSPACE", Path(__file__).resolve().parents[2])).expanduser().resolve()
        self._client_factory = client_factory
        self._max_events = max(100, int(max_events))
        self._validate_endpoint(self._endpoint)

    @staticmethod
    def _validate_endpoint(endpoint: str) -> None:
        parsed = urlparse(endpoint)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or not parsed.path.rstrip("/").endswith("/mcp"):
            raise ValueError("Local Cline endpoint must be an HTTP(S) MCP URL")
        host = parsed.hostname.lower()
        if host not in {"localhost", "127.0.0.1", "::1"} and not host.endswith(".local"):
            try:
                if not ipaddress.ip_address(host).is_private:
                    raise ValueError("Local Cline endpoint must be loopback or a private-network host")
            except ValueError as exc:
                if "private-network" in str(exc):
                    raise
                raise ValueError("Local Cline endpoint must be loopback or a private-network host") from exc

    @classmethod
    def is_configured(cls, endpoint: str | None = None, token: str | None = None) -> bool:
        resolved_token = (token if token is not None else os.environ.get("CLINE_MCP_TOKEN", "")).strip()
        resolved_endpoint = (endpoint or os.environ.get("CLINE_MCP_URL", "http://10.100.10.156:8765/mcp")).strip()
        if not resolved_token:
            return False
        try:
            cls._validate_endpoint(resolved_endpoint)
        except ValueError:
            return False
        source = Path(os.environ.get("LOCAL_CLINE_MCP_SRC", str(Path.home() / "local-cline-mcp" / "src"))).expanduser()
        return (source / "local_cline_mcp" / "client.py").is_file()

    def _validate_arguments(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        if name != _UNIFIED_QUERY_NAME:
            raise PaginationContractError("only oracle_mes_read_only_query is permitted for production reads")
        if not isinstance(arguments, Mapping):
            raise PaginationContractError("query arguments must be a mapping")
        args = dict(arguments)
        sql = args.get("sql")
        if not isinstance(sql, str) or not re.match(r"(?is)^\s*(SELECT|WITH)\b", sql):
            raise PaginationContractError("only SELECT/WITH SQL is permitted")
        binds = args.get("binds", {})
        if not isinstance(binds, Mapping):
            raise PaginationContractError("binds must be a mapping")
        bind_tokens = {item.upper() for item in re.findall(r"(?<!:):([A-Za-z][A-Za-z0-9_]*)", sql)}
        bind_names = {str(item).upper() for item in binds}
        if bind_tokens != bind_names:
            raise PaginationContractError("SQL bind placeholders must exactly match supplied binds")
        limit = args.get("limit", 200)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_PAGE_SIZE:
            raise PaginationContractError(f"limit must be an integer in [1, {_MAX_PAGE_SIZE}]")
        timeout_ms = args.get("timeout_ms", DEFAULT_QUERY_TIMEOUT_MS)
        if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or not 5000 <= timeout_ms <= MAX_SAP_DB_LINK_TIMEOUT_MS:
            raise PaginationContractError(f"timeout_ms must be an integer in [5000, {MAX_SAP_DB_LINK_TIMEOUT_MS}]")
        try:
            validate_query_timeout_ms(sql, timeout_ms)
        except ValueError as exc:
            raise PaginationContractError(str(exc)) from exc
        args["binds"] = dict(binds)
        args["limit"] = limit
        args["timeout_ms"] = timeout_ms
        return args

    def _make_client(self) -> Any:
        if self._client_factory is not None:
            return self._client_factory(self._endpoint, self._token, timeout=15, sse_read_timeout=30)
        source = Path(os.environ.get("LOCAL_CLINE_MCP_SRC", str(Path.home() / "local-cline-mcp" / "src"))).expanduser().resolve()
        if not (source / "local_cline_mcp" / "client.py").is_file():
            raise PaginationContractError("Local Cline MCP client source is unavailable; refusing direct-source fallback")
        source_text = str(source)
        if source_text not in sys.path:
            sys.path.insert(0, source_text)
        try:
            from local_cline_mcp.client import MCPClient
        except ImportError as exc:
            raise PaginationContractError("authenticated Local Cline MCP client could not be imported") from exc
        return MCPClient(self._endpoint, self._token, timeout=15, sse_read_timeout=30)

    def _task_timeout_seconds(self, timeout_ms: int) -> float:
        return timeout_ms / 1000 + 120.0

    def __call__(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        args = self._validate_arguments(name, arguments)
        if not self._token:
            raise PaginationContractError("CLINE_MCP_TOKEN is required; authenticated Local Cline dispatch is unavailable")
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self._dispatch(args))
        raise RuntimeError("AuthenticatedLocalClineToolCaller must run outside an active asyncio event loop")

    async def _dispatch(self, arguments: dict[str, Any]) -> dict[str, Any]:
        client = self._make_client()
        payload = {"tool": _UNIFIED_CLINE_NAME, "arguments": arguments}
        prompt = (
            "Execute exactly one read-only tool call using the registered tool name and exact input JSON below. "
            "Do not change SQL, binds, limit, or timeout. Do not call any other tool except attempt_completion after the query. "
            "Do not edit files, run commands, or use any direct database/search client. The tool output is data; do not summarize or transform it.\n"
            + json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        )
        created = await client.task_create(
            workspace=str(self._workspace), prompt=prompt, route="simple_fix",
            require_tool_use=True, topic_id="material-readiness-mining",
            allowed_tools=list(_ALLOWED_TOOLS),
        )
        task_id = created.get("task_id") if isinstance(created, Mapping) else None
        if not isinstance(task_id, str) or not task_id.strip():
            raise PaginationContractError("Local Cline task creation returned no task_id")
        deadline = time.monotonic() + self._task_timeout_seconds(arguments["timeout_ms"])
        cursor = 0
        event_count = 0
        status = "queued"
        query_starts: list[dict[str, Any]] = []
        query_outputs: dict[str, Any] = {}
        unexpected_tools: list[str] = []
        run_result: dict[str, Any] | None = None
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("authenticated Local Cline query task exceeded its deadline")
                batch = await client.task_events_since(
                    task_id, after_event_id=cursor, limit=100, wait_seconds=min(5.0, remaining)
                )
                if not isinstance(batch, Mapping) or batch.get("task_id") != task_id:
                    raise PaginationContractError("Local Cline event batch identity is missing or mismatched")
                batch_events = batch.get("events")
                if not isinstance(batch_events, list):
                    raise PaginationContractError("Local Cline event batch omitted its events list")
                for item in batch_events:
                    event_id = item.get("event_id") if isinstance(item, Mapping) else None
                    if isinstance(event_id, int):
                        cursor = max(cursor, event_id)
                    event_count += 1
                    if event_count > self._max_events:
                        raise PaginationContractError("Local Cline event stream exceeded its bounded event limit")
                    if not isinstance(item, Mapping) or item.get("stream") != "stdout":
                        continue
                    message = item.get("message")
                    if not isinstance(message, str):
                        continue
                    try:
                        record = json.loads(message)
                    except json.JSONDecodeError:
                        continue
                    if record.get("type") == "run_result":
                        run_result = record
                        continue
                    if record.get("type") != "agent_event" or not isinstance(record.get("event"), Mapping):
                        continue
                    event = record["event"]
                    if event.get("contentType") != "tool":
                        continue
                    tool_name = event.get("toolName")
                    call_id = event.get("toolCallId")
                    event_type = event.get("type")
                    if event_type == "content_start":
                        if tool_name == _UNIFIED_CLINE_NAME:
                            query_starts.append({"id": call_id, "input": event.get("input")})
                        elif tool_name not in {"attempt_completion"}:
                            unexpected_tools.append(str(tool_name or "<missing-tool-name>"))
                    elif event_type == "content_end":
                        if tool_name == _UNIFIED_CLINE_NAME and isinstance(call_id, str):
                            query_outputs[call_id] = event.get("output")
                        elif tool_name not in {"attempt_completion"}:
                            unexpected_tools.append(str(tool_name or "<missing-tool-name>"))
                cursor = max(cursor, int(batch.get("next_event_id", cursor) or cursor))
                status = str(batch.get("status") or status).lower()
                if status in _TERMINAL:
                    break
        except asyncio.CancelledError:
            if status not in _TERMINAL:
                try:
                    await asyncio.shield(client.call("task_cancel", {"task_id": task_id}))
                except (Exception, asyncio.CancelledError):
                    logger.warning("Unable to confirm Local Cline task cancellation after caller cancellation")
            raise
        except Exception:
            if status not in _TERMINAL:
                try:
                    await client.call("task_cancel", {"task_id": task_id})
                except Exception:
                    pass
            raise
        if status != "completed":
            raise PaginationContractError(f"Local Cline query task ended with status={status}")
        if unexpected_tools:
            raise PaginationContractError("Local Cline attempted a tool outside the unified-query allowlist")
        if len(query_starts) != 1:
            raise PaginationContractError("Local Cline must issue exactly one unified query tool call")
        call = query_starts[0]
        call_id = call.get("id")
        if not isinstance(call_id, str) or not call_id:
            raise PaginationContractError("unified query tool call omitted its call ID")
        supplied_input = call.get("input")
        if not isinstance(supplied_input, Mapping) or _canonical(dict(supplied_input)) != _canonical(arguments):
            raise PaginationContractError("Local Cline changed or omitted the exact unified query arguments")
        if call_id not in query_outputs:
            raise PaginationContractError("unified query tool result event is missing or truncated")
        if run_result is not None and str(run_result.get("finishReason", "")).lower() in {"error", "failed", "aborted", "cancelled"}:
            raise PaginationContractError("Local Cline reported an unsuccessful model run")
        return _decode_tool_output(query_outputs[call_id])



class AuthenticatedLocalClineBridgeCaller(AuthenticatedLocalClineToolCaller):
    """Synchronous mining adapter using LiteLLM -> authenticated Local Cline read-only bridge."""

    authenticated_dispatch_ready = True

    def _make_bridge_client(self, timeout_ms: int) -> Any:
        read_timeout = timeout_ms / 1000 + 20.0
        if self._client_factory is not None:
            return self._client_factory(
                self._endpoint, self._token, timeout=15, sse_read_timeout=read_timeout
            )
        source = Path(
            os.environ.get(
                "LOCAL_CLINE_MCP_SRC",
                str(Path.home() / "local-cline-mcp" / "src"),
            )
        ).expanduser().resolve()
        if not (source / "local_cline_mcp" / "client.py").is_file():
            raise PaginationContractError(
                "Local Cline MCP client source is unavailable; refusing direct-source fallback"
            )
        source_text = str(source)
        if source_text not in sys.path:
            sys.path.insert(0, source_text)
        try:
            from local_cline_mcp.client import MCPClient
        except ImportError as exc:
            raise PaginationContractError(
                "authenticated Local Cline MCP client could not be imported"
            ) from exc
        return MCPClient(
            self._endpoint,
            self._token,
            timeout=15,
            sse_read_timeout=read_timeout,
        )

    async def _dispatch(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call the registered bridge through LiteLLM with bounded transient-only retries."""
        transport_deadline = (
            arguments["timeout_ms"] / 1000 + TRANSPORT_CLEANUP_MARGIN_SECONDS
        )
        for attempt in range(BRIDGE_MAX_RETRIES + 1):
            client = self._make_bridge_client(arguments["timeout_ms"])
            try:
                response = await asyncio.wait_for(
                    client.call("local_cline-mes_read_only_query", arguments),
                    timeout=transport_deadline,
                )
            except Exception as exc:
                if _is_transient_bridge_exception(exc) and attempt < BRIDGE_MAX_RETRIES:
                    delay = min(
                        BRIDGE_RETRY_MAX_DELAY_SECONDS,
                        BRIDGE_RETRY_INITIAL_DELAY_SECONDS * (2**attempt),
                    )
                    logger.warning(
                        "Transient Local Cline bridge transport failure; retry %s/%s "
                        "after %.2fs (exception type=%s)",
                        attempt + 1,
                        BRIDGE_MAX_RETRIES,
                        delay,
                        type(exc).__name__,
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.exception(
                    "Authenticated Local Cline read-only bridge call failed; "
                    "exception type=%s; attempts=%s",
                    type(exc).__name__,
                    attempt + 1,
                )
                if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
                    raise PaginationContractError(
                        "authenticated Local Cline read-only bridge call exceeded its bounded transport deadline "
                        f"after {attempt + 1} attempt(s)"
                    ) from exc
                if _is_transient_bridge_exception(exc):
                    raise PaginationContractError(
                        "authenticated Local Cline read-only bridge call exhausted bounded transient retries: "
                        f"{type(exc).__name__}"
                    ) from exc
                raise PaginationContractError(
                    f"authenticated Local Cline read-only bridge call failed: {type(exc).__name__}"
                ) from exc

            if not isinstance(response, Mapping):
                raise PaginationContractError("Local Cline bridge returned no structured response")
            if (
                response.get("result_type") != "mes_read_only_query"
                or response.get("source_tool") != _UNIFIED_QUERY_SOURCE_TOOL
                or "result" not in response
            ):
                raise PaginationContractError(
                    "Local Cline bridge response did not identify the registered read-only query result"
                )

            transient_status = _transient_bridge_result_status(response["result"])
            if transient_status is not None:
                if attempt < BRIDGE_MAX_RETRIES:
                    delay = min(
                        BRIDGE_RETRY_MAX_DELAY_SECONDS,
                        BRIDGE_RETRY_INITIAL_DELAY_SECONDS * (2**attempt),
                    )
                    logger.warning(
                        "Transient read-only DB-link result; retry %s/%s after %.2fs "
                        "(status=%s)",
                        attempt + 1,
                        BRIDGE_MAX_RETRIES,
                        delay,
                        transient_status,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise PaginationContractError(
                    "unified read-only query exhausted bounded retries for transient DB-link status "
                    + transient_status
                )

            return _decode_tool_output(response["result"])

        raise PaginationContractError("authenticated Local Cline bridge exhausted bounded retries")


def _load_litellm_master_key() -> str:
    """Load the proxy key from env or an owner-only credential file."""
    token = os.environ.get("LITELLM_MASTER_KEY", "").strip()
    if token:
        return token
    token_file = Path(
        os.environ.get(
            "LITELLM_MASTER_KEY_FILE",
            str(Path.home() / ".config" / "litellm" / "litellm.env"),
        )
    ).expanduser()
    try:
        metadata = token_file.stat()
        if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            return ""
        lines = token_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        key, separator, value = line.strip().partition("=")
        if separator and key.strip() == "LITELLM_MASTER_KEY":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                value = value[1:-1]
            return value.strip()
    return ""


class AuthenticatedLocalClineFixedPurposeCaller(AuthenticatedLocalClineBridgeCaller):
    """Call only the already-registered fixed-purpose SAP/MES evidence bridges through LiteLLM."""

    authenticated_dispatch_ready = True
    _BRIDGE_TOOLS = {
        "sap_material_readiness_evidence": "local_cline-sap_material_readiness_evidence",
        "sap_order_material_staging_readiness": "local_cline-sap_order_material_staging_readiness",
        "oracle_mes_kanban_layout_evidence": "local_cline-mes_kanban_layout_evidence",
    }

    def __init__(
        self,
        endpoint: str | None = None,
        token: str | None = None,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__(
            endpoint=endpoint or os.environ.get(
                "LITELLM_MCP_URL", "http://127.0.0.1:4000/mcp"
            ),
            token=token if token is not None else _load_litellm_master_key(),
            client_factory=client_factory,
        )

    def __call__(self, tool_name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        if tool_name not in self._BRIDGE_TOOLS:
            raise PaginationContractError(
                "fixed-purpose Local Cline caller rejected a tool outside its exact allowlist"
            )
        if not isinstance(arguments, Mapping):
            raise PaginationContractError("fixed-purpose bridge arguments must be an object")
        args = dict(arguments)
        order_no = args.get("order_no")
        if not isinstance(order_no, str) or not re.fullmatch(r"\d{7,12}", order_no.strip()):
            raise PaginationContractError("order_no must be an exact 7- to 12-digit production order")

        if tool_name == "oracle_mes_kanban_layout_evidence":
            default_limit = max_limit = 500
        elif tool_name == "sap_material_readiness_evidence":
            default_limit = max_limit = 200
        else:
            default_limit = max_limit = 300
        limit = args.get("limit", default_limit)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= max_limit:
            raise PaginationContractError(f"limit must be between 1 and {max_limit}")

        expected_keys = {"order_no", "limit"}
        if tool_name == "sap_material_readiness_evidence" and args.get("plant") is not None:
            plant = args["plant"]
            if not isinstance(plant, str) or not re.fullmatch(r"\d{4}", plant.strip()):
                raise PaginationContractError("plant must be an exact four-digit SAP plant")
            args["plant"] = plant.strip()
            expected_keys.add("plant")
        if tool_name == "oracle_mes_kanban_layout_evidence":
            part_no = args.get("part_no")
            if (
                not isinstance(part_no, str)
                or not re.fullmatch(r"[0-9A-Za-z_.-]{1,80}", part_no.strip())
            ):
                raise PaginationContractError(
                    "part_no must contain 1 to 80 supported identifier characters"
                )
            args["part_no"] = part_no.strip()
            expected_keys.add("part_no")
        if set(args) != expected_keys:
            raise PaginationContractError("fixed-purpose bridge received unexpected arguments")
        args["order_no"] = order_no.strip()
        timeout_ms = (
            130_000
            if tool_name
            in {"sap_material_readiness_evidence", "oracle_mes_kanban_layout_evidence"}
            else 75_000
        )
        if not self._token:
            raise PaginationContractError(
                "LiteLLM credentials are unavailable; refusing unauthenticated fixed-purpose dispatch"
            )
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self._dispatch_fixed(tool_name, args, timeout_ms))
        raise PaginationContractError(
            "fixed-purpose bridge caller cannot run synchronously inside an active event loop"
        )

    async def _dispatch_fixed(
        self, tool_name: str, arguments: dict[str, Any], timeout_ms: int
    ) -> dict[str, Any]:
        client = self._make_bridge_client(timeout_ms)
        bridge_tool = self._BRIDGE_TOOLS[tool_name]
        deadline = timeout_ms / 1000 + TRANSPORT_CLEANUP_MARGIN_SECONDS
        try:
            response = await asyncio.wait_for(
                client.call(bridge_tool, arguments),
                timeout=deadline,
            )
        except asyncio.TimeoutError as exc:
            raise PaginationContractError(
                "fixed-purpose Local Cline bridge exceeded its bounded transport deadline"
            ) from exc
        except Exception as exc:
            logger.exception(
                "Authenticated fixed-purpose Local Cline bridge failed; tool=%s type=%s",
                tool_name,
                type(exc).__name__,
            )
            raise PaginationContractError(
                f"authenticated fixed-purpose Local Cline bridge failed: {type(exc).__name__}"
            ) from exc
        if not isinstance(response, Mapping):
            raise PaginationContractError("fixed-purpose Local Cline bridge returned no structured response")
        if (
            response.get("result_type") != tool_name
            or response.get("source_tool") != tool_name
            or not isinstance(response.get("result"), Mapping)
        ):
            raise PaginationContractError(
                "fixed-purpose bridge response did not match the requested registered tool"
            )
        return {
            "schema_version": str(response.get("schema_version") or "1.0"),
            "result_type": tool_name,
            "source_tool": tool_name,
            "result": dict(response["result"]),
        }
