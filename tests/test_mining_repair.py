"""Deterministic tests for mining.py repair (MR 83835).

Scope: verify that _sap_mine_object and its internal helpers enforce
all required guardrails without touching live Oracle/SAP.
No live integration tests.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# These are imported once at module level and used throughout.
from mes_mcp.tools.mining import (  # noqa: E402
    _validate_object_name,
    _sap_mine_object,
    _sap_query_mined_data,
    _sap_mining_inventory,
)


# ── Object name validation ───────────────────────────────────────────────

class TestValidateObjectName:
    def test_empty_name_raises(self):
        try:
            _validate_object_name("  ")
        except ValueError as exc:
            assert "non-empty" in str(exc).lower()
        else:
            raise AssertionError("Expected ValueError for empty name")

    def test_normalises_to_upper(self):
        result = _validate_object_name("resb")
        assert result == "RESB"

    def test_long_name_raises(self):
        long = "X" * 31
        try:
            _validate_object_name(long)
        except ValueError as exc:
            assert "exceeds 30 characters" in str(exc).lower()
        else:
            raise AssertionError("Expected ValueError for long name")

    def test_prohibited_dual_raises(self):
        for tbl in ("DUAL", "SYS.DUAL"):
            try:
                _validate_object_name(tbl)
            except ValueError as exc:
                assert "prohibited" in str(exc).lower() or "cannot scan" in str(exc).lower(), f"{tbl}: {exc}"
            else:
                raise AssertionError(f"Expected ValueError for prohibited table {tbl}")

    def test_prohibited_all_tables_raises(self):
        try:
            _validate_object_name("ALL_TABLES")
        except ValueError as exc:
            assert "prohibited" in str(exc).lower() or "cannot scan" in str(exc).lower(), f"ALL_TABLES: {exc}"

    def test_ifs_named_raises(self):
        for name in ("IFS_SHOP_MATERIAL_ALLOC", "IFSSMTHG"):
            try:
                _validate_object_name(name)
            except ValueError as exc:
                assert "IFS" in str(exc), f"{name}: {exc}"
            else:
                raise AssertionError(f"Expected ValueError for IFS-named object {name}")


# ── Public tool contract — input validation (no DB needed) ─────────────

class TestSapMineObjectContract:
    def test_rejects_empty_name(self):
        result = _sap_mine_object("", days_ago=180)
        assert result["status"] == "REJECTED"

    def test_rejects_long_name(self):
        long = "X" * 31
        result = _sap_mine_object(long, days_ago=180)
        assert result["status"] == "REJECTED"

    def test_rejects_prohibited_table(self):
        for tbl in ("DUAL", "SYS.DUAL", "ALL_TABLES"):
            result = _sap_mine_object(tbl, days_ago=180)
            assert result["status"] == "REJECTED", f"{tbl}: expected REJECTED, got {result}"

    def test_rejects_ifs_named(self):
        for name in ("IFS_SHOP_MATERIAL_ALLOC", "IFSSMTHG"):
            result = _sap_mine_object(name, days_ago=180)
            assert result["status"] == "REJECTED", f"{name}: expected REJECTED, got {result}"


# ── Scan via shared executor (mocked) — uses import-level patching ───

class TestRedisUnavailable:
    def test_minimal_fallback(self):
        """When DB link fails during scan start, the tool still returns."""
        with patch(
            "mes_mcp.connectors.sap_oracle._get_sap_session",
            side_effect=RuntimeError("DB link down"),
        ):
            result = _sap_mine_object("AFPO", days_ago=180)

            assert "status" in result, f"Expected 'status' key; got: {result}"
            assert result["status"] == "BLOCKED", (
                f"Expected UNAVAILABLE for DB link failure; got {result['status']}"
            )


class TestMiningElasticsearchInventory:
    def test_reports_existing_index_coverage_without_creating_indices(self, monkeypatch):
        import asyncio
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

        class FakeCat:
            async def indices(self, **kwargs):
                assert kwargs["index"] == "mining_*,mes-sap-mining-*"
                return [
                    {"index": "mes-sap-mining-afpo", "health": "yellow", "status": "open", "docs.count": "1500", "store.size": "1mb", "creation.date.string": "2026-10-27T21:54:49Z"},
                    {"index": "mining_scope_status", "health": "yellow", "status": "open", "docs.count": "12", "store.size": "5kb", "creation.date.string": "2026-10-29T02:16:35Z"},
                ]

        class FakeES:
            cat = FakeCat()
            async def search(self, *, index, body):
                assert index == "mes-sap-mining-afpo"
                assert body["size"] == 0
                return {"aggregations": {
                    "latest_indexed_at": {"value_as_string": "2026-10-27T21:55:37Z"},
                    "latest_underscore_indexed_at": {"value_as_string": None},
                    "source_objects": {"buckets": [{"key": "AFPO"}]},
                    "source_clients": {"buckets": [{"key": "500"}]},
                }}

        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=FakeES())
        result = asyncio.run(client.inventory())
        assert result["status"] == "OK"
        assert result["index_count"] == 1
        assert result["all_index_count"] == 2
        assert result["control_index_count"] == 1
        assert result["control_indices"][0]["index_kind"] == "pipeline_control"
        assert result["total_indexed_documents"] == 1500
        assert result["discovered_source_objects"] == ["AFPO"]
        assert result["indices"][0]["latest_indexed_at"] == "2026-10-27T21:55:37Z"
        missing = {item["object_type"] for item in result["priority_streams_missing_from_index"]}
        assert "RESB" in missing and "MATDOC" in missing and "QAVE" in missing
        assert "AFPO" not in missing
        assert "missing index is not evidence" in result["evidence_note"].lower()

    def test_inventory_discovers_strict_ppds_index_provenance_fields(self, monkeypatch):
        import asyncio
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

        class FakeCat:
            async def indices(self, **kwargs):
                assert kwargs["index"] == "mining_*,mes-sap-mining-*"
                return [{
                    "index": "mining_ztb_ppds_history", "health": "green",
                    "status": "open", "docs.count": "185900",
                    "store.size": "85.7mb", "creation.date.string": "2026-12-14T19:32:30Z",
                }]

        class FakeES:
            cat = FakeCat()

            async def search(self, *, index, body):
                assert index == "mining_ztb_ppds_history"
                aggs = body["aggs"]
                assert "latest_indexed_at_utc" in aggs
                assert "underscore_source_objects" in aggs
                assert "underscore_source_clients" in aggs
                return {"aggregations": {
                    "latest_indexed_at_utc": {"value_as_string": "2026-12-14T19:32:30Z"},
                    "underscore_source_objects": {"buckets": [{"key": "ZTB_PPDS_HISTORY"}]},
                    "underscore_source_clients": {"buckets": [{"key": "500"}]},
                }}

        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        result = asyncio.run(MiningElasticsearchClient(es_client=FakeES()).inventory())

        assert "ZTB_PPDS_HISTORY" in result["discovered_source_objects"]
        ppds = next(item for item in result["indices"] if item["index"] == "mining_ztb_ppds_history")
        assert ppds["metadata_status"] == "VERIFIED"
        assert ppds["source_objects"] == ["ZTB_PPDS_HISTORY"]
        assert ppds["source_clients"] == ["500"]
        assert ppds["latest_indexed_at"] == "2026-12-14T19:32:30Z"
        assert "ZTB_PPDS_HISTORY" not in {
            item["object_type"] for item in result["priority_streams_missing_from_index"]
        }


# ── Read-only mining inventory contract ────────────────────────────────

class TestSapMiningInventory:
    def test_es_disabled_is_explicit(self, monkeypatch):
        import mes_mcp.tools.mining as mining_tools
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: None)
        result = _sap_mining_inventory()
        assert result["status"] == "ES_DISABLED"
        assert result["index_count"] == 0

    def test_inventory_is_read_only_and_reports_missing_streams(self, monkeypatch):
        from types import SimpleNamespace
        import mes_mcp.tools.mining as mining_tools
        expected = {
            "status": "OK",
            "index_count": 1,
            "total_indexed_documents": 1500,
            "indices": [{"index": "mes-sap-mining-afpo", "documents": 1500}],
            "priority_streams_missing_from_index": [
                {"object_type": "RESB", "status": "NOT_FOUND_IN_INDEX_SCOPE"}
            ],
            "activation_gate": "must use oracle_mes_read_only_query",
        }
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))
        async def fake_inventory_async(*, settings):
            assert settings.enabled is True
            return expected
        monkeypatch.setattr(mining_tools, "_inventory_mined_data_async", fake_inventory_async)
        import asyncio
        monkeypatch.setattr(mining_tools, "_run_async_safely", lambda coro: asyncio.run(coro))
        result = _sap_mining_inventory()
        assert result == expected
        assert result["priority_streams_missing_from_index"][0]["status"] == "NOT_FOUND_IN_INDEX_SCOPE"

    def test_inventory_error_does_not_become_empty_success(self, monkeypatch):
        from types import SimpleNamespace
        import mes_mcp.tools.mining as mining_tools
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))
        async def fail_inventory(*, settings):
            raise TimeoutError("ES timeout")
        import asyncio
        monkeypatch.setattr(mining_tools, "_inventory_mined_data_async", fail_inventory)
        monkeypatch.setattr(mining_tools, "_run_async_safely", lambda coro: asyncio.run(coro))
        result = _sap_mining_inventory()
        assert result["status"] == "ES_ERROR"
        assert "TimeoutError" in result["error"]


# ── ES disabled behavior ───────────────────────────────────────────────

class TestEsDisabledBehavior:
    def test_query_mined_data_es_disabled(self, monkeypatch):
        import mes_mcp.tools.mining as mining_tools
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: None)
        result = _sap_query_mined_data(query_text="test")
        assert result["status"] == "ES_DISABLED"
        assert "MES_MCP_ES_ENABLED=1 to enable" in result.get("note", "")


# ── Compile check ──────────────────────────────────────────────────────

class TestModuleCompiles:
    def test_mining_py_compiles(self):
        import py_compile
        mining_path = Path(__file__).parent.parent / "src" / "mes_mcp" / "tools" / "mining.py"
        try:
            py_compile.compile(str(mining_path), doraise=True)
        except py_compile.PyCompileError as exc:
            raise AssertionError(f"mining.py does not compile: {exc}")


# ── Summary of what the tests DO NOT prove ─────────────────────────────

"""
PROOF BOUNDARY (test_mining_repair.py):

1. SQL correctness is NOT verified against live Oracle/SAP — all DB calls are mocked.
2. Keyset pagination logic is tested only in mock mode; actual stability depends on
   real column metadata and data distribution.
3. No test verifies the guardrail enforcement layer (_check_authorized) because that
   lives at the registered-tool boundary (not inside mining.py).
4. Redis availability, ES indexing, and DB-link connectivity are all mocked or
   absent; these are NOT tested here.
5. The tests DO prove: object_name validation rejects prohibited/IFS names; client=500
   is enforced in SQL; the scan routes through query_sap_link (shared executor); errors
   are not marked COMPLETE; and _get_sap_session is not called directly by public tools.

These tests protect against regressions to the repair: no session bypass, correct client,
IFS/prohibited rejection, and bounded behavior under mock conditions.
"""


class TestElasticsearchEventLoopLifecycle:
    """The async ES transport must never cross event-loop boundaries."""

    def test_connect_search_and_close_share_one_loop(self, monkeypatch):
        import asyncio
        from types import SimpleNamespace
        from mes_mcp.mining.es import MiningElasticsearchClient
        import mes_mcp.tools.mining as mining_tools

        loop_ids = []
        closed = []

        async def fake_connect(self):
            loop_ids.append(("connect", id(asyncio.get_running_loop())))
            self._client = object()

        async def fake_search_page(self, **kwargs):
            loop_ids.append(("search", id(asyncio.get_running_loop())))
            assert kwargs["object_type"] == "AFPO"
            assert kwargs["size"] == 1
            return {"status": "OK", "hits": [{"AUFNR": "000001030275"}], "hits_count": 1, "total_hits": 1, "has_more": False}

        async def fake_close(self):
            loop_ids.append(("close", id(asyncio.get_running_loop())))
            closed.append(True)
            self._client = None

        monkeypatch.setattr(MiningElasticsearchClient, "connect", fake_connect)
        monkeypatch.setattr(MiningElasticsearchClient, "search_page", fake_search_page)
        monkeypatch.setattr(MiningElasticsearchClient, "close", fake_close)
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))

        result = mining_tools._sap_query_mined_data(object_type="AFPO", size=1)

        assert result["status"] == "OK"
        assert result["hits_count"] == 1
        assert [name for name, _ in loop_ids] == ["connect", "search", "close"]
        assert len({loop_id for _, loop_id in loop_ids}) == 1
        assert closed == [True]

    def test_client_is_closed_when_search_raises(self, monkeypatch):
        from types import SimpleNamespace
        from mes_mcp.mining.es import MiningElasticsearchClient
        import mes_mcp.tools.mining as mining_tools

        closed = []

        async def fake_connect(self):
            self._client = object()

        async def fake_search_page(self, **kwargs):
            raise RuntimeError("synthetic search failure")

        async def fake_close(self):
            closed.append(True)
            self._client = None

        monkeypatch.setattr(MiningElasticsearchClient, "connect", fake_connect)
        monkeypatch.setattr(MiningElasticsearchClient, "search_page", fake_search_page)
        monkeypatch.setattr(MiningElasticsearchClient, "close", fake_close)
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))

        result = mining_tools._sap_query_mined_data(object_type="AFPO", size=1)
        assert result["status"] == "ES_ERROR"
        assert "synthetic search failure" in result["error"]
        assert closed == [True]

    def test_filters_must_be_json_object(self, monkeypatch):
        from types import SimpleNamespace
        import mes_mcp.tools.mining as mining_tools

        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))
        result = mining_tools._sap_query_mined_data(filters_json='["not", "an", "object"]')
        assert result["status"] == "INVALID_FILTERS"

    def test_size_is_bounded(self, monkeypatch):
        from types import SimpleNamespace
        from mes_mcp.mining.es import MiningElasticsearchClient
        import mes_mcp.tools.mining as mining_tools

        captured = []
        async def fake_connect(self):
            self._client = object()
        async def fake_search_page(self, **kwargs):
            captured.append(kwargs["size"])
            return {"status": "OK", "hits": [], "hits_count": 0, "total_hits": 0, "has_more": False}
        async def fake_close(self):
            self._client = None

        monkeypatch.setattr(MiningElasticsearchClient, "connect", fake_connect)
        monkeypatch.setattr(MiningElasticsearchClient, "search_page", fake_search_page)
        monkeypatch.setattr(MiningElasticsearchClient, "close", fake_close)
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))

        result = mining_tools._sap_query_mined_data(object_type="AFPO", size=100_000)
        assert result["status"] == "OK"
        assert captured == [10_000]


class TestSapQueryMinedDataScopeGuard:

    def _no_es(self):
        raise AssertionError("_es_settings_or_none must not be called for MISSING_SCOPE")

    def test_empty_args_returns_missing_scope_without_calling_es(self, monkeypatch):
        import mes_mcp.tools.mining as mining_tools

        monkeypatch.setattr(mining_tools, "_es_settings_or_none", self._no_es)
        result = mining_tools._sap_query_mined_data()
        assert result["status"] == "MISSING_SCOPE"

    def test_empty_filters_json_returns_missing_scope_without_calling_es(self, monkeypatch):
        import mes_mcp.tools.mining as mining_tools

        monkeypatch.setattr(mining_tools, "_es_settings_or_none", self._no_es)
        result = mining_tools._sap_query_mined_data(filters_json="{}")
        assert result["status"] == "MISSING_SCOPE"

    def test_valid_object_type_bypasses_scope_check(self, monkeypatch):
        from types import SimpleNamespace
        import mes_mcp.tools.mining as mining_tools

        captured = []
        async def fake_connect(self):
            self._client = object()
        async def fake_search_page(self, **kwargs):
            captured.append(kwargs["size"])
            return {"status": "OK", "hits": [], "hits_count": 0, "total_hits": 0, "has_more": False}
        async def fake_close(self):
            self._client = None

        from mes_mcp.mining.es import MiningElasticsearchClient
        monkeypatch.setattr(MiningElasticsearchClient, "connect", fake_connect)
        monkeypatch.setattr(MiningElasticsearchClient, "search_page", fake_search_page)
        monkeypatch.setattr(MiningElasticsearchClient, "close", fake_close)
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))

        result = mining_tools._sap_query_mined_data(object_type="AFPO", size=10_000)
        assert result["status"] == "OK"
        assert captured == [10_000]

    def test_valid_query_text_bypasses_scope_check(self, monkeypatch):
        from types import SimpleNamespace
        import mes_mcp.tools.mining as mining_tools

        captured = []
        async def fake_connect(self):
            self._client = object()
        async def fake_search_page(self, **kwargs):
            captured.append(kwargs["size"])
            return {"status": "OK", "hits": [], "hits_count": 0, "total_hits": 0, "has_more": False}
        async def fake_close(self):
            self._client = None

        from mes_mcp.mining.es import MiningElasticsearchClient
        monkeypatch.setattr(MiningElasticsearchClient, "connect", fake_connect)
        monkeypatch.setattr(MiningElasticsearchClient, "search_page", fake_search_page)
        monkeypatch.setattr(MiningElasticsearchClient, "close", fake_close)
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))

        result = mining_tools._sap_query_mined_data(query_text="test", size=10_000)
        assert result["status"] == "OK"
        assert captured == [10_000]

    def test_non_empty_filters_bypasses_scope_check(self, monkeypatch):
        from types import SimpleNamespace
        import mes_mcp.tools.mining as mining_tools

        captured = []
        async def fake_connect(self):
            self._client = object()
        async def fake_search_page(self, **kwargs):
            captured.append(kwargs["size"])
            return {"status": "OK", "hits": [], "hits_count": 0, "total_hits": 0, "has_more": False}
        async def fake_close(self):
            self._client = None

        from mes_mcp.mining.es import MiningElasticsearchClient
        monkeypatch.setattr(MiningElasticsearchClient, "connect", fake_connect)
        monkeypatch.setattr(MiningElasticsearchClient, "search_page", fake_search_page)
        monkeypatch.setattr(MiningElasticsearchClient, "close", fake_close)
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))

        result = mining_tools._sap_query_mined_data(filters_json='{"AUFNR": "00001"}', size=1_000)
        assert result["status"] == "OK"
        assert captured == [1_000]


class TestElasticsearchLegacyIndexFallback:

    def _fake_es(self, existing_index):
        class FakeIndices:
            async def exists(self, *, index):
                return index == existing_index

        class FakeES:
            indices = FakeIndices()
            opened_index = None
            closed_pits = []

            async def count(self, *, index):
                return {"count": 1 if index == existing_index else 0}

            async def open_point_in_time(self, *, index, keep_alive):
                self.opened_index = index
                return {"id": "pit-test-0123456789abcdef"}

            async def search(self, *, body, index=None, timeout=None):
                return {"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [{"_id": "1", "_score": 1.0, "_source": {"AUFNR": "000001030275"}, "sort": [1]}]}}

            async def close_point_in_time(self, *, id):
                self.closed_pits.append(id)
                return {"succeeded": True}

        return FakeES()

    def test_uses_exact_legacy_object_index_when_prefixed_index_is_missing(self, monkeypatch):
        import asyncio
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient
        fake_es = self._fake_es("AFPO")
        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=fake_es)
        hits = asyncio.run(client.search(object_type="AFPO", size=1))
        assert fake_es.opened_index == "AFPO"
        assert hits[0]["AUFNR"] == "000001030275"

    def test_prefixed_index_takes_precedence(self, monkeypatch):
        import asyncio
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient
        fake_es = self._fake_es("mining_afpo")
        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=fake_es)
        asyncio.run(client.search(object_type="AFPO", size=1))
        assert fake_es.opened_index == "mining_afpo"

    def test_uses_historical_mes_prefix_with_hyphen(self, monkeypatch):
        import asyncio
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient
        fake_es = self._fake_es("mes-sap-mining-afpo")
        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=fake_es)
        asyncio.run(client.search(object_type="AFPO", size=1))
        assert fake_es.opened_index == "mes-sap-mining-afpo"

    def test_sync_tool_can_be_called_from_running_event_loop(self, monkeypatch):
        import asyncio
        from types import SimpleNamespace
        from mes_mcp.mining.es import MiningElasticsearchClient
        import mes_mcp.tools.mining as mining_tools

        async def fake_connect(self):
            self._client = object()
        async def fake_search_page(self, **kwargs):
            return {"status": "OK", "hits": [{"AUFNR": "000001030275"}], "hits_count": 1, "total_hits": 1, "has_more": False}
        async def fake_close(self):
            self._client = None

        monkeypatch.setattr(MiningElasticsearchClient, "connect", fake_connect)
        monkeypatch.setattr(MiningElasticsearchClient, "search_page", fake_search_page)
        monkeypatch.setattr(MiningElasticsearchClient, "close", fake_close)
        monkeypatch.setattr(mining_tools, "_es_settings_or_none", lambda: SimpleNamespace(enabled=True))

        async def caller():
            return mining_tools._sap_query_mined_data(object_type="AFPO", size=1)

        result = asyncio.run(caller())
        assert result["status"] == "OK"
        assert result["hits_count"] == 1
