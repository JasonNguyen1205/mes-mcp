from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from mes_mcp.mining.local_cline_dispatch import (
    AuthenticatedLocalClineBridgeCaller,
    AuthenticatedLocalClineFixedPurposeCaller,
    AuthenticatedLocalClineToolCaller,
    CLINE_TOOL_NAME,
    TOOL_NAME,
)
from mes_mcp.pagination import PaginationContractError

ARGS = {
    "sql": "SELECT :probe FROM DUAL@S4",
    "binds": {"probe": 1},
    "limit": 1,
    "timeout_ms": 5000,
}
RESULT = {
    "rows": [{"PROBE": 1}],
    "count": 1,
    "result_status": "VERIFIED",
    "page_limit": 1,
    "page_may_be_incomplete": False,
    "page_exhausted": True,
}


def _event(event_type: str, *, tool_name: str = CLINE_TOOL_NAME, call_id: str = "query-1", input_value: Any = None, output: Any = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "type": "agent_event",
        "event": {
            "type": event_type,
            "contentType": "tool",
            "toolName": tool_name,
            "toolCallId": call_id,
        },
    }
    if input_value is not None:
        payload["event"]["input"] = input_value
    if output is not None:
        payload["event"]["output"] = output
    return {"event_id": 1 if event_type == "content_start" else 2, "stream": "stdout", "message": json.dumps(payload)}


def _valid_events(arguments: dict[str, Any] = ARGS, output: Any = None) -> list[dict[str, Any]]:
    tool_output = output if output is not None else {
        "isError": False,
        "content": [{"type": "text", "text": json.dumps(RESULT)}],
    }
    return [
        _event("content_start", input_value=arguments),
        _event("content_end", output=tool_output),
        {"event_id": 3, "stream": "stdout", "message": json.dumps({"type": "run_result", "finishReason": "stop"})},
    ]


class FakeLocalClineClient:
    def __init__(self, *, status: str = "completed", events: list[dict[str, Any]] | None = None):
        self.status = status
        self.events = list(events or _valid_events())
        self.create_args: dict[str, Any] | None = None
        self.cancelled: list[str] = []
        self.cursor_calls: list[int] = []

    async def task_create(self, **kwargs):
        self.create_args = kwargs
        return {"task_id": "task-offline-1", "status": "queued"}

    async def task_events_since(self, task_id, after_event_id=0, limit=100, wait_seconds=5):
        self.cursor_calls.append(after_event_id)
        events = [event for event in self.events if event["event_id"] > after_event_id]
        next_id = max([after_event_id, *(event["event_id"] for event in events)])
        return {
            "task_id": task_id,
            "status": self.status,
            "events": events,
            "next_event_id": next_id,
            "has_more": False,
        }

    async def call(self, name, arguments=None):
        if name == "task_cancel":
            self.cancelled.append(arguments["task_id"])
            return {"task_id": arguments["task_id"], "status": "cancelled"}
        raise AssertionError(f"unexpected Local Cline control call: {name}")


def _caller(client: FakeLocalClineClient, **kwargs):
    return AuthenticatedLocalClineToolCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: client,
        **kwargs,
    )


@pytest.mark.parametrize("endpoint", [
    "http://127.0.0.1:4000/mcp",
    "http://127.0.0.1:4000/mcp/",
    "http://10.100.10.156:8765/mcp",
])
def test_mcp_endpoint_normalizes_trailing_slash(endpoint):
    caller = AuthenticatedLocalClineToolCaller(
        endpoint=endpoint,
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: FakeLocalClineClient(),
    )
    assert caller._endpoint.endswith("/mcp/")

def test_authenticated_local_cline_returns_exact_structured_tool_result():
    client = FakeLocalClineClient()
    result = _caller(client)(TOOL_NAME, ARGS)
    assert result == RESULT
    assert client.create_args is not None
    assert client.create_args["allowed_tools"] == [CLINE_TOOL_NAME, "attempt_completion"]
    assert client.create_args["require_tool_use"] is True
    assert client.cursor_calls == [0]


def test_missing_token_fails_before_client_creation():
    client = FakeLocalClineClient()
    caller = AuthenticatedLocalClineToolCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: pytest.fail("client must not be created without token"),
    )
    with pytest.raises(PaginationContractError, match="CLINE_MCP_TOKEN"):
        caller(TOOL_NAME, ARGS)
    assert client.create_args is None


def test_non_unified_tool_name_is_rejected():
    with pytest.raises(PaginationContractError, match="only oracle_mes_read_only_query"):
        _caller(FakeLocalClineClient())("sap_material_readiness_order_discovery", {})


def test_changed_arguments_fail_closed():
    changed = {**ARGS, "limit": 2}
    client = FakeLocalClineClient(events=_valid_events(arguments=changed))
    with pytest.raises(PaginationContractError, match="changed or omitted"):
        _caller(client)(TOOL_NAME, ARGS)


def test_duplicate_query_tool_calls_fail_closed():
    events = _valid_events()
    duplicate_start = _event("content_start", call_id="query-2", input_value=ARGS)
    duplicate_end = _event("content_end", call_id="query-2", output={"isError": False, "content": [{"type": "text", "text": json.dumps(RESULT)}]})
    events = [events[0], duplicate_start, events[1], duplicate_end, events[2]]
    client = FakeLocalClineClient(events=events)
    with pytest.raises(PaginationContractError, match="exactly one"):
        _caller(client)(TOOL_NAME, ARGS)


def test_failed_task_is_not_treated_as_empty_success():
    client = FakeLocalClineClient(status="failed", events=[])
    with pytest.raises(PaginationContractError, match="status=failed"):
        _caller(client)(TOOL_NAME, ARGS)


def test_invalid_or_truncated_tool_output_is_rejected():
    client = FakeLocalClineClient(events=_valid_events(output={"isError": False, "content": [{"type": "text", "text": "{truncated"}]}))
    with pytest.raises(PaginationContractError, match="valid structured JSON|JSON object|complete rows list"):
        _caller(client)(TOOL_NAME, ARGS)


def test_external_cancellation_requests_remote_task_cancellation():
    class BlockingLocalClineClient(FakeLocalClineClient):
        def __init__(self):
            super().__init__(status="running", events=[])
            self.waiting_for_events = asyncio.Event()

        async def task_events_since(self, task_id, after_event_id=0, limit=100, wait_seconds=5):
            self.waiting_for_events.set()
            await asyncio.Event().wait()

    client = BlockingLocalClineClient()
    caller = _caller(client)

    async def cancel_inflight_dispatch():
        task = asyncio.create_task(caller._dispatch(ARGS))
        await client.waiting_for_events.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_inflight_dispatch())
    assert client.cancelled == ["task-offline-1"]


def test_timeout_requests_task_cancellation():
    class FastTimeoutCaller(AuthenticatedLocalClineToolCaller):
        def _task_timeout_seconds(self, timeout_ms: int) -> float:
            return 0.01

    client = FakeLocalClineClient(status="running", events=[])
    caller = FastTimeoutCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: client,
    )
    with pytest.raises(TimeoutError, match="deadline"):
        caller(TOOL_NAME, ARGS)
    assert client.cancelled == ["task-offline-1"]



def test_authenticated_bridge_caller_uses_fixed_local_cline_tool_without_task_dispatch():
    class FakeBridgeClient:
        def __init__(self):
            self.calls = []

        async def call(self, name, arguments=None):
            self.calls.append((name, arguments))
            return {
                "schema_version": "1.0",
                "result_type": "mes_read_only_query",
                "source_tool": "mes_mcp-oracle_mes_read_only_query",
                "result": RESULT,
            }

        async def task_create(self, **kwargs):
            raise AssertionError("bridge caller must not dispatch an LLM task")

    client = FakeBridgeClient()
    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: client,
    )

    assert caller(TOOL_NAME, ARGS) == RESULT
    assert client.calls == [("local_cline-mes_read_only_query", ARGS)]


def test_authenticated_bridge_retries_transient_transport_failures(monkeypatch):
    import mes_mcp.mining.local_cline_dispatch as dispatch

    monkeypatch.setattr(dispatch, "BRIDGE_MAX_RETRIES", 2)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_INITIAL_DELAY_SECONDS", 0)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_MAX_DELAY_SECONDS", 0)
    attempts = []

    class FlakyBridgeClient:
        async def call(self, name, arguments=None):
            attempts.append(name)
            if len(attempts) == 1:
                raise ConnectionResetError("simulated connection reset")
            if len(attempts) == 2:
                raise TimeoutError("simulated transport timeout")
            return {
                "result_type": "mes_read_only_query",
                "source_tool": "mes_mcp-oracle_mes_read_only_query",
                "result": RESULT,
            }

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: FlakyBridgeClient(),
    )

    assert caller(TOOL_NAME, ARGS) == RESULT
    assert len(attempts) == 3
    assert set(attempts) == {"local_cline-mes_read_only_query"}


def test_authenticated_bridge_retries_transient_db_link_result(monkeypatch):
    import mes_mcp.mining.local_cline_dispatch as dispatch

    monkeypatch.setattr(dispatch, "BRIDGE_MAX_RETRIES", 1)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_INITIAL_DELAY_SECONDS", 0)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_MAX_DELAY_SECONDS", 0)
    responses = [
        {
            "result_type": "mes_read_only_query",
            "source_tool": "mes_mcp-oracle_mes_read_only_query",
            "result": {"result_status": "ERROR", "error": "ORA-03135: connection lost contact"},
        },
        {
            "result_type": "mes_read_only_query",
            "source_tool": "mes_mcp-oracle_mes_read_only_query",
            "result": RESULT,
        },
    ]
    attempts = []

    class FlakyDbLinkClient:
        async def call(self, name, arguments=None):
            attempts.append(name)
            return responses[len(attempts) - 1]

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: FlakyDbLinkClient(),
    )

    assert caller(TOOL_NAME, ARGS) == RESULT
    assert len(attempts) == 2


def test_authenticated_bridge_does_not_retry_permanent_transport_error(monkeypatch):
    import mes_mcp.mining.local_cline_dispatch as dispatch

    monkeypatch.setattr(dispatch, "BRIDGE_MAX_RETRIES", 2)
    attempts = []

    class PermanentBridgeClient:
        async def call(self, name, arguments=None):
            attempts.append(name)
            raise ValueError("invalid bridge request")

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: PermanentBridgeClient(),
    )

    with pytest.raises(PaginationContractError, match="ValueError"):
        caller(TOOL_NAME, ARGS)
    assert len(attempts) == 1


def test_authenticated_bridge_retry_exhaustion_fails_closed(monkeypatch):
    import mes_mcp.mining.local_cline_dispatch as dispatch

    monkeypatch.setattr(dispatch, "BRIDGE_MAX_RETRIES", 2)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_INITIAL_DELAY_SECONDS", 0)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_MAX_DELAY_SECONDS", 0)
    attempts = []

    class FailingBridgeClient:
        async def call(self, name, arguments=None):
            attempts.append(name)
            raise ConnectionResetError("simulated persistent transport reset")

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: FailingBridgeClient(),
    )

    with pytest.raises(PaginationContractError, match="exhausted bounded transient retries"):
        caller(TOOL_NAME, ARGS)
    assert len(attempts) == 3


def test_authenticated_bridge_caller_rejects_unexpected_bridge_result():
    class FakeBridgeClient:
        async def call(self, name, arguments=None):
            return {
                "result_type": "mes_read_only_query",
                "source_tool": "sap_query",
                "result": RESULT,
            }

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: FakeBridgeClient(),
    )

    with pytest.raises(PaginationContractError, match="did not identify"):
        caller(TOOL_NAME, ARGS)



def test_authenticated_bridge_caller_rejects_unqualified_source_tool_alias():
    class FakeBridgeClient:
        async def call(self, name, arguments=None):
            return {
                "result_type": "mes_read_only_query",
                "source_tool": TOOL_NAME,
                "result": RESULT,
            }

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: FakeBridgeClient(),
    )

    with pytest.raises(PaginationContractError, match="did not identify"):
        caller(TOOL_NAME, ARGS)


def test_authenticated_bridge_caller_enforces_total_transport_deadline(monkeypatch):
    import mes_mcp.mining.local_cline_dispatch as dispatch

    monkeypatch.setattr(dispatch, "TRANSPORT_CLEANUP_MARGIN_SECONDS", 0)
    monkeypatch.setattr(dispatch, "BRIDGE_MAX_RETRIES", 0)
    class HangingBridgeClient:
        async def call(self, name, arguments=None):
            await asyncio.Event().wait()

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: HangingBridgeClient(),
    )

    with pytest.raises(PaginationContractError, match="bounded transport deadline"):
        caller(TOOL_NAME, ARGS)


def test_transient_classifier_recognizes_nested_mcp_connection_closed():
    from mes_mcp.mining.local_cline_dispatch import _is_transient_bridge_exception

    class McpError(Exception):
        pass

    transient = ExceptionGroup("bridge transport closed", [McpError("Connection closed")])
    permanent = ExceptionGroup("bridge request rejected", [McpError("Invalid params")])

    assert _is_transient_bridge_exception(transient) is True
    assert _is_transient_bridge_exception(permanent) is False


def test_transient_classifier_recognizes_local_cline_taskgroup_tool_error_only():
    from mes_mcp.mining.local_cline_dispatch import _is_transient_bridge_exception

    class MCPClientError(Exception):
        pass

    nested = ExceptionGroup("client session task group", [RuntimeError("no running event loop"), MCPClientError("Error executing tool mes_read_only_query: unhandled errors in a TaskGroup (1 sub-exception)")])
    transient = ExceptionGroup("bridge tool task group", [nested])
    invalid_sql = MCPClientError("Error executing tool mes_read_only_query: invalid SQL")
    wrong_tool = MCPClientError("Error executing tool sap_query: unhandled errors in a TaskGroup")

    assert _is_transient_bridge_exception(transient) is True
    assert _is_transient_bridge_exception(invalid_sql) is False
    assert _is_transient_bridge_exception(wrong_tool) is False


def test_authenticated_bridge_retries_local_cline_taskgroup_error(monkeypatch):
    import mes_mcp.mining.local_cline_dispatch as dispatch

    monkeypatch.setattr(dispatch, "BRIDGE_MAX_RETRIES", 1)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_INITIAL_DELAY_SECONDS", 0)
    monkeypatch.setattr(dispatch, "BRIDGE_RETRY_MAX_DELAY_SECONDS", 0)

    class MCPClientError(Exception):
        pass

    class FlakyBridgeClient:
        def __init__(self):
            self.calls = 0

        async def call(self, name, arguments=None):
            self.calls += 1
            if self.calls == 1:
                nested = ExceptionGroup(
                    "client session task group",
                    [
                        RuntimeError("no running event loop"),
                        MCPClientError(
                            "Error executing tool mes_read_only_query: "
                            "unhandled errors in a TaskGroup (1 sub-exception)"
                        ),
                    ],
                )
                raise ExceptionGroup("bridge tool task group", [nested])
            return {
                "schema_version": "1.0",
                "result_type": "mes_read_only_query",
                "source_tool": "mes_mcp-oracle_mes_read_only_query",
                "result": RESULT,
            }

    client = FlakyBridgeClient()
    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://127.0.0.1:4000/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: client,
    )

    assert caller(TOOL_NAME, ARGS) == RESULT
    assert client.calls == 2


def test_authenticated_bridge_logs_nested_exception_group_traceback(caplog, monkeypatch):
    import mes_mcp.mining.local_cline_dispatch as dispatch
    monkeypatch.setattr(dispatch, "BRIDGE_MAX_RETRIES", 0)

    class FailingBridgeClient:
        async def call(self, name, arguments=None):
            try:
                raise ConnectionResetError("simulated bridge transport reset")
            except OSError as inner:
                raise ExceptionGroup("bridge request failed", [inner])

    caller = AuthenticatedLocalClineBridgeCaller(
        endpoint="http://10.100.10.156:8765/mcp",
        token="offline-test-token",
        workspace="/tmp/mes-mcp-offline-tests",
        client_factory=lambda *_args, **_kwargs: FailingBridgeClient(),
    )

    with caplog.at_level("ERROR", logger="mes_mcp.mining.local_cline_dispatch"):
        with pytest.raises(PaginationContractError, match="ExceptionGroup"):
            caller(TOOL_NAME, ARGS)

    diagnostic = caplog.text
    assert "Authenticated Local Cline read-only bridge call failed" in diagnostic
    assert "ExceptionGroup: bridge request failed" in diagnostic
    assert "ConnectionResetError: simulated bridge transport reset" in diagnostic
    assert "Traceback (most recent call last)" in diagnostic
    assert "offline-test-token" not in diagnostic
    assert ARGS["sql"] not in diagnostic


def test_fixed_purpose_caller_uses_only_approved_litellm_bridge_tool():
    calls = []

    class FakeBridgeClient:
        async def call(self, name, arguments=None):
            calls.append((name, arguments))
            return {
                "schema_version": "1.0",
                "result_type": "sap_material_readiness_evidence",
                "source_tool": "sap_material_readiness_evidence",
                "result": {"workflow_checklist": {"demand_coverage": "VERIFIED"}},
            }

    caller = AuthenticatedLocalClineFixedPurposeCaller(
        endpoint="http://127.0.0.1:4000/mcp",
        token="test-token",
        client_factory=lambda *args, **kwargs: FakeBridgeClient(),
    )
    result = caller(
        "sap_material_readiness_evidence",
        {"order_no": "1027591", "plant": "6730", "limit": 200},
    )

    assert calls == [
        (
            "local_cline-sap_material_readiness_evidence",
            {"order_no": "1027591", "plant": "6730", "limit": 200},
        )
    ]
    assert result["result"]["workflow_checklist"]["demand_coverage"] == "VERIFIED"


def test_fixed_purpose_caller_rejects_unapproved_tools_and_arguments():
    caller = AuthenticatedLocalClineFixedPurposeCaller(
        endpoint="http://127.0.0.1:4000/mcp",
        token="test-token",
        client_factory=lambda *args, **kwargs: None,
    )
    with pytest.raises(PaginationContractError, match="allowlist"):
        caller("oracle_mes_read_only_query", ARGS)
    with pytest.raises(PaginationContractError, match="exact 7-"):
        caller("sap_material_readiness_evidence", {"order_no": "102", "limit": 10})
    with pytest.raises(PaginationContractError, match="unexpected arguments"):
        caller(
            "sap_material_readiness_evidence",
            {"order_no": "1027591", "limit": 10, "arbitrary_tool": "no"},
        )


def test_fixed_purpose_caller_routes_kanban_layout_through_litellm():
    calls = []

    class FakeBridgeClient:
        async def call(self, name, arguments=None):
            calls.append((name, arguments))
            return {
                "schema_version": "1.0",
                "result_type": "oracle_mes_kanban_layout_evidence",
                "source_tool": "oracle_mes_kanban_layout_evidence",
                "result": {
                    "status": "VERIFIED_QUERY",
                    "source": "LINECONTROL.PROD_LINE_LAYOUT + TRACE.SI_EQUIPMENT_PLAN",
                    "read_only": True,
                },
            }

    caller = AuthenticatedLocalClineFixedPurposeCaller(
        endpoint="http://127.0.0.1:4000/mcp",
        token="test-token",
        client_factory=lambda *args, **kwargs: FakeBridgeClient(),
    )
    result = caller(
        "oracle_mes_kanban_layout_evidence",
        {"order_no": "1027591", "part_no": "20003377", "limit": 500},
    )

    assert calls == [
        (
            "local_cline-mes_kanban_layout_evidence",
            {"order_no": "1027591", "part_no": "20003377", "limit": 500},
        )
    ]
    assert result["source_tool"] == "oracle_mes_kanban_layout_evidence"


def test_fixed_purpose_caller_rejects_invalid_kanban_layout_arguments():
    caller = AuthenticatedLocalClineFixedPurposeCaller(
        endpoint="http://127.0.0.1:4000/mcp",
        token="test-token",
        client_factory=lambda *args, **kwargs: None,
    )
    with pytest.raises(PaginationContractError, match="part_no"):
        caller(
            "oracle_mes_kanban_layout_evidence",
            {"order_no": "1027591", "part_no": "bad part", "limit": 10},
        )
    with pytest.raises(PaginationContractError, match="limit"):
        caller(
            "oracle_mes_kanban_layout_evidence",
            {"order_no": "1027591", "part_no": "20003377", "limit": 501},
        )
    with pytest.raises(PaginationContractError, match="unexpected arguments"):
        caller(
            "oracle_mes_kanban_layout_evidence",
            {
                "order_no": "1027591",
                "part_no": "20003377",
                "limit": 10,
                "sql": "SELECT 1 FROM dual",
            },
        )
