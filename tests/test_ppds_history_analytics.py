"""Regression tests for the snapshot-scoped PPDS history analytics MCP API."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mes_mcp.tools import mining


SNAPSHOT_ID = "20261214T190813Z"


def _stub_search(monkeypatch, result=None):
    captured = {}
    monkeypatch.setattr(mining, "_es_settings_or_none", lambda: object())

    async def fake_search(**kwargs):
        captured.update(kwargs)
        return result or {
            "status": "OK",
            "index_name": "mining_ztb_ppds_history",
            "hits": [{"ORDNO": "000001028255", "MATNR": "20007381", "CATEGORY": "AV"}],
            "hits_count": 1,
            "total_hits": 1,
            "total_relation": "eq",
            "has_more": False,
            "next_cursor": None,
        }

    monkeypatch.setattr(mining, "_search_mined_data_async", fake_search)
    monkeypatch.setattr(mining, "_run_async_safely", lambda awaitable: asyncio.run(awaitable))
    return captured


def test_ppds_analytics_enforces_source_client_snapshot_and_exact_filters(monkeypatch):
    captured = _stub_search(monkeypatch)

    result = mining._ppds_history_analytics(
        snapshot_id=SNAPSHOT_ID,
        order_no="1028255",
        material_no="20007381",
        category="AV",
        size=250,
    )

    assert result["status"] == "OK"
    assert result["source"]["index"] == "mining_ztb_ppds_history"
    assert result["source"]["snapshot_id"] == SNAPSHOT_ID
    assert result["scope"]["filters"] == {
        "MANDT": "500",
        "_source_client": "500",
        "_source_object": "ZTB_PPDS_HISTORY",
        "_snapshot_id": SNAPSHOT_ID,
        "ORDNO": "000001028255",
        "MATNR": "20007381",
        "CATEGORY": "AV",
    }
    assert captured["object_type"] == "ZTB_PPDS_HISTORY"
    assert captured["sort_by"] == "CREATE_DATE"
    assert captured["sort_order"] == "asc"
    assert captured["size"] == 250
    assert captured["cursor_json"] is None
    assert result["pagination"]["page_exhausted"] is True
    assert result["interpretation"]["category"].startswith("raw source code")


def test_ppds_analytics_preserves_cursor_and_sort_direction(monkeypatch):
    captured = _stub_search(
        monkeypatch,
        {
            "status": "OK",
            "index_name": "mining_ztb_ppds_history",
            "hits": [{"ORDNO": "000001028255"}],
            "hits_count": 1,
            "total_hits": 1680,
            "total_relation": "eq",
            "has_more": True,
            "next_cursor": '{"v":1,"search_after":["20261214",1]}',
        },
    )

    result = mining._ppds_history_analytics(
        snapshot_id=SNAPSHOT_ID,
        order_no="000001028255",
        size=1000,
        sort_order="desc",
        cursor_json='{"v":1,"opaque":"cursor"}',
    )

    assert captured["cursor_json"] == '{"v":1,"opaque":"cursor"}'
    assert captured["sort_order"] == "desc"
    assert captured["size"] == 1000
    assert result["pagination"]["has_more"] is True
    assert result["pagination"]["page_exhausted"] is False
    assert result["pagination"]["next_cursor"] == '{"v":1,"search_after":["20261214",1]}'


@pytest.mark.parametrize(
    "snapshot_id", ["", "2026-12-14T19:08:13Z", "20261314T190813Z", "not-a-snapshot"]
)
def test_ppds_analytics_rejects_invalid_snapshot_before_es(monkeypatch, snapshot_id):
    monkeypatch.setattr(
        mining,
        "_es_settings_or_none",
        lambda: pytest.fail("Elasticsearch must not be touched for invalid snapshot IDs"),
    )
    result = mining._ppds_history_analytics(snapshot_id=snapshot_id)
    assert result["status"] == "INVALID_SNAPSHOT_ID"


@pytest.mark.parametrize(
    ("kwargs", "expected_status"),
    [
        ({"order_no": "12A"}, "INVALID_ORDER_NO"),
        ({"order_no": "1234567890123"}, "INVALID_ORDER_NO"),
        ({"material_no": "  "}, "INVALID_MATERIAL_NO"),
        ({"category": ""}, "INVALID_CATEGORY"),
        ({"size": 0}, "INVALID_SIZE"),
        ({"size": 1001}, "INVALID_SIZE"),
        ({"size": True}, "INVALID_SIZE"),
        ({"sort_order": "sideways"}, "INVALID_SORT"),
        ({"cursor_json": ""}, "INVALID_CURSOR"),
    ],
)
def test_ppds_analytics_rejects_invalid_filter_and_page_inputs(
    monkeypatch, kwargs, expected_status
):
    monkeypatch.setattr(
        mining,
        "_es_settings_or_none",
        lambda: pytest.fail("Elasticsearch must not be touched for invalid API inputs"),
    )
    result = mining._ppds_history_analytics(snapshot_id=SNAPSHOT_ID, **kwargs)
    assert result["status"] == expected_status


def test_ppds_analytics_requires_a_business_filter_beyond_snapshot(monkeypatch):
    monkeypatch.setattr(
        mining,
        "_es_settings_or_none",
        lambda: pytest.fail("Elasticsearch must not be touched for an unscoped request"),
    )
    result = mining._ppds_history_analytics(snapshot_id=SNAPSHOT_ID)
    assert result["status"] == "MISSING_SCOPE"


def test_ppds_analytics_reports_es_disabled_without_claiming_empty_scope(monkeypatch):
    monkeypatch.setattr(mining, "_es_settings_or_none", lambda: None)
    result = mining._ppds_history_analytics(snapshot_id=SNAPSHOT_ID, order_no="1028255")

    assert result["status"] == "ES_DISABLED"
    assert result["hits"] == []
    assert result["pagination"]["page_exhausted"] is False
    assert result["source"]["snapshot_id"] == SNAPSHOT_ID
    assert result["scope"]["filters"]["ORDNO"] == "000001028255"


def test_ppds_analytics_keeps_search_errors_unverified(monkeypatch):
    captured = _stub_search(
        monkeypatch,
        {
            "status": "ES_UNAVAILABLE",
            "error": "connection timeout",
            "hits": [],
            "hits_count": 0,
            "has_more": False,
        },
    )
    result = mining._ppds_history_analytics(snapshot_id=SNAPSHOT_ID, order_no="1028255")

    assert result["status"] == "ES_UNAVAILABLE"
    assert result["pagination"]["page_exhausted"] is False
    assert captured["filters"]["_snapshot_id"] == SNAPSHOT_ID


def test_ppds_analytics_tool_is_registered_in_mining_bundle():
    names = {descriptor.name for descriptor in mining.build_mining_bundle().tools}
    assert "ppds_history_analytics" in names


def test_ppds_analytics_registers_callable_mcp_handler(monkeypatch):
    handlers = {}

    class FakeServer:
        def tool(self, *, name, description):
            def register(function):
                handlers[name] = function
                return function

            return register

    monkeypatch.setattr(
        mining,
        "_ppds_history_analytics",
        lambda **kwargs: {"status": "OK", "received": kwargs},
    )
    mining.build_mining_bundle().register(FakeServer(), settings=None, library=None)

    assert "ppds_history_analytics" in handlers
    result = handlers["ppds_history_analytics"](
        snapshot_id=SNAPSHOT_ID,
        order_no="1028255",
        material_no="20007381",
        category="AV",
        size=50,
    )
    assert result["status"] == "OK"
    assert result["received"]["snapshot_id"] == SNAPSHOT_ID
    assert result["received"]["order_no"] == "1028255"
    assert result["received"]["material_no"] == "20007381"
    assert result["received"]["category"] == "AV"
    assert result["received"]["size"] == 50
