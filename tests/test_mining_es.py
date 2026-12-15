"""Tests for MiningElasticsearchClient (ES indexing + search).

Run with: pytest tests/test_mining_es.py -v

Requires a running Elasticsearch 8.x instance at MES_MCP_ES_URL
(e.g. docker compose up elasticsearch in anythingllm/).
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict

import pytest

# Determine ES URL — override with a real endpoint to run integration tests.
ES_URL = os.getenv("MES_MCP_ES_URL", "http://localhost:9200")


def _make_client(es_url: str | None = None):
    from mes_mcp.mining.es import MiningElasticsearchClient

    es_client_kw: Dict[str, Any] = {}
    if es_url:
        es_client_kw["hosts"] = [es_url]
        es_client_kw["request_timeout"] = 10
        es_client_kw["retry_on_timeout"] = False

    from elasticsearch import AsyncElasticsearch
    return MiningElasticsearchClient(es_client=AsyncElasticsearch(**es_client_kw))


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


class TestMappingConfig:
    """Verify MappingConfig generates correct field lists."""

    def test_default_ekbe_fields(self):
        from mes_mcp.mining.es import mapping_config_for_object

        cfg = mapping_config_for_object("EKBE")
        fields = {f.name: f for f in cfg.fields}
        expected_keys = {"MANDT", "BELNR", "BUZEI", "GJAHR", "AWTYP", "AWKEY"}
        assert expected_keys.issubset(fields), f"Missing keys: {expected_keys - set(fields.keys())}"

    def test_default_mseg_fields(self):
        from mes_mcp.mining.es import mapping_config_for_object

        cfg = mapping_config_for_object("MSEG")
        fields = {f.name: f for f in cfg.fields}
        expected_keys = {"MATNR", "WERKS", "LGORT", "CHARG", "BWART"}
        assert expected_keys.issubset(fields), f"Missing keys: {expected_keys - set(fields.keys())}"

    def test_bom_change_and_status_objects_have_explicit_mappings_and_keys(self):
        from mes_mcp.mining.es import _INDEX_ROW_KEY_FIELDS, mapping_config_for_object

        expected = {
            "AENR": {"MANDT", "AENNR", "AENST", "DATUV", "AETXT"},
            "AEOI": {"MANDT", "AENNR", "AETYP", "OBJKT", "USOBJ", "OITXT"},
            "T415S": {"MANDT", "STLST", "KZBDP", "KZPAF", "KZKLF", "KZAPF", "KZAUF"},
            "T415T": {"MANDT", "SPRAS", "STLST", "STTXT"},
            "T419S": {"MANDT", "AENST", "AEFLG", "DTFLG"},
            "T419T": {"MANDT", "SPRAS", "AENST", "AESTX"},
            "TCC01": {"AETYP", "STLTY", "CCMAT", "OBJACT"},
        }
        for object_name, required_fields in expected.items():
            mapped = {field.name for field in mapping_config_for_object(object_name).fields}
            assert required_fields <= mapped, f"{object_name} missing {required_fields - mapped}"
            assert _INDEX_ROW_KEY_FIELDS.get(object_name)

    def test_custom_fields_override_defaults(self):
        from mes_mcp.mining.es import mapping_config_for_object

        cfg = mapping_config_for_object("CUSTOM")
        # CUSTOM falls through to default: one 'ALL' field in fields list.
        assert len(cfg.fields) >= 1


class TestESClientIndex:
    """Test index creation and management (no real ES required for unit tests)."""

    def _client_with_fake_indices(self, indices):
        from types import SimpleNamespace

        client = _make_client(es_url="http://invalid:9999")
        client._client = SimpleNamespace(indices=indices)
        return client

    def test_ensure_index_skips_existing(self):
        from mes_mcp.mining.es import MappingConfig, MappingField

        class FakeIndices:
            created = False

            async def exists(self, *, index):
                return True

            async def create(self, **kwargs):
                self.created = True
                raise AssertionError("existing index must not be recreated")

        fake = FakeIndices()
        client = self._client_with_fake_indices(fake)
        config = MappingConfig(fields=[MappingField(name="MANDT", type="keyword")], search_fields=[])

        assert asyncio.run(client.ensure_index("RESB", config)) is True
        assert fake.created is False
        assert client._initialized["RESB"] is True

    def test_ensure_index_handles_concurrent_create_race(self):
        from types import SimpleNamespace
        from mes_mcp.mining.es import MappingConfig, MappingField

        class ResourceAlreadyExists(Exception):
            body = {"error": {"type": "resource_already_exists_exception"}}
            meta = SimpleNamespace(status=400)

        class FakeIndices:
            def __init__(self):
                self.exists_results = iter([False, True])
                self.create_calls = 0

            async def exists(self, *, index):
                return next(self.exists_results)

            async def create(self, **kwargs):
                self.create_calls += 1
                raise ResourceAlreadyExists("index already exists")

        fake = FakeIndices()
        client = self._client_with_fake_indices(fake)
        config = MappingConfig(fields=[MappingField(name="MANDT", type="keyword")], search_fields=[])

        assert asyncio.run(client.ensure_index("RESB", config)) is True
        assert fake.create_calls == 1
        assert client._initialized["RESB"] is True

    def test_ensure_index_propagates_unrelated_create_errors(self):
        from types import SimpleNamespace
        from mes_mcp.mining.es import MappingConfig, MappingField

        class MappingError(Exception):
            body = {"error": {"type": "mapper_parsing_exception"}}
            meta = SimpleNamespace(status=400)

        class FakeIndices:
            async def exists(self, *, index):
                return False

            async def create(self, **kwargs):
                raise MappingError("invalid mapping")

        client = self._client_with_fake_indices(FakeIndices())
        config = MappingConfig(fields=[MappingField(name="MANDT", type="keyword")], search_fields=[])

        with pytest.raises(MappingError):
            asyncio.run(client.ensure_index("RESB", config))


class TestESSettings:
    """Verify ESSettings env-var configuration."""

    def test_environment_overrides_connection_and_index_settings(self, monkeypatch):
        from mes_mcp.mining.es import ESSettings

        monkeypatch.setenv("MES_MCP_ES_URL", "http://127.0.0.1:9200")
        monkeypatch.setenv("MES_MCP_ES_INDEX_PREFIX", "mr_acceptance_20261215")
        monkeypatch.setenv("MES_MCP_ES_TIMEOUT_MS", "1234")

        settings = ESSettings()

        assert settings.es_url == "http://127.0.0.1:9200"
        assert settings.index_prefix == "mr_acceptance_20261215"
        assert settings.timeout_ms == 1234

    def test_defaults(self):
        from mes_mcp.mining.es import ESSettings

        try:
            class _TestSettings(ESSettings):
                pass
        except Exception:
            pytest.skip("pydantic-settings not available")
            return

        s = _TestSettings()
        assert not isinstance(s.enabled, (list, dict))


# --- Integration tests (run with MES_MCP_ES_URL set) ---
class TestESIntegration:
    """End-to-end test against a real ES instance."""

    @pytest.fixture(scope="session", autouse=True)
    def es_client(self):
        if not os.getenv("MES_MCP_ES_URL"):
            pytest.skip("Set MES_MCP_ES_URL to run integration tests")
        return _make_client(ES_URL)

    def test_index_creation_and_search(self, event_loop, es_client):
        import uuid

        idx = f"test_mining_{uuid.uuid4().hex[:8]}"
        try:
            result = event_loop.run_until_complete(es_client.ensure_index(idx))
            assert "error" not in str(result).lower() or "already_exists" in str(result).get("message", "").lower(), f"Index creation failed: {result}"

            # Index a few rows.
            rows = [
                {"MANDT": "100", "BELNR": "5000000001", "BUZEI": "001", "_scan_id": 42, "WRBTR": 1500.0},
                {"MANDT": "100", "BELNR": "5000000002", "BUZEI": "002", "_scan_id": 42, "WRBTR": 3000.0},
            ]

            event_loop.run_until_complete(es_client.index_rows(idx, scan_id=42, rows=rows))

            # Search for the document.
            hits = event_loop.run_until_complete(
                es_client.search(object_type=idx, query_text="5000000001", size=10)
            )
            assert len(hits) >= 1, f"Expected at least 1 hit; got {len(hits)}"

        finally:
            # Cleanup.
            try:
                from elasticsearch import AsyncElasticsearch
                es = AsyncElasticsearch(ES_URL, request_timeout=10)
                event_loop.run_until_complete(es.indices.delete(index=idx))
                event_loop.run_until_complete(es.close())
            except Exception:
                pass


class TestMiningSearchPage:
    """Deterministic tests for explicit status handling and PIT pagination."""

    class FakeIndices:
        def __init__(self, exists=True):
            self._exists = exists

        async def exists(self, *, index):
            return self._exists and index == "mining_afpo"

    class FakeES:
        def __init__(self, *, exists=True, fail_open=False):
            self.indices = TestMiningSearchPage.FakeIndices(exists=exists)
            self.fail_open = fail_open
            self.count_indices = []
            self.fallback_searches = []
            self.opened_index = None
            self.closed_pits = []
            self.bodies = []
            self.docs = [
                {"_id": "a", "_score": 1.0, "_source": {"AUFNR": "A", "indexed_at": "2026-10-01T00:00:00Z"}, "sort": [1]},
                {"_id": "b", "_score": 1.0, "_source": {"AUFNR": "B", "indexed_at": "2026-10-02T00:00:00Z"}, "sort": [2]},
                {"_id": "c", "_score": 1.0, "_source": {"AUFNR": "C", "indexed_at": "2026-10-03T00:00:00Z"}, "sort": [3]},
            ]

        async def count(self, *, index):
            self.count_indices.append(index)
            return {"count": 0}

        async def open_point_in_time(self, *, index, keep_alive):
            if self.fail_open:
                raise RuntimeError("synthetic ES unavailable")
            self.opened_index = index
            return {"id": "pit-0123456789abcdef"}

        async def search(self, *, body, index=None, timeout=None):
            if index is not None:
                self.fallback_searches.append(index)
                return {"hits": {"total": {"value": 0, "relation": "eq"}, "hits": []}}
            self.bodies.append(body)
            docs = self.docs
            after = body.get("search_after")
            if after:
                docs = [doc for doc in docs if doc["sort"] > after]
            page = docs[:body["size"]]
            return {
                "pit_id": "pit-0123456789abcdef",
                "hits": {
                    "total": {"value": len(self.docs), "relation": "eq"},
                    "hits": page,
                },
            }

        async def close_point_in_time(self, *, id):
            self.closed_pits.append(id)
            return {"succeeded": True}

    @staticmethod
    def _client(monkeypatch, fake):
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient
        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        return MiningElasticsearchClient(es_client=fake)

    def test_index_resolution_uses_document_count_api(self, monkeypatch):
        fake = self.FakeES()
        client = self._client(monkeypatch, fake)
        resolved = asyncio.run(client._resolve_index("AFPO"))
        assert resolved == "mining_afpo"
        assert fake.count_indices == ["mining_afpo"]
        assert fake.fallback_searches == []

    def test_count_failure_with_confirmed_empty_fallback_is_not_unavailable(self, monkeypatch):
        class CountFailES(self.FakeES):
            async def count(self, *, index):
                self.count_indices.append(index)
                raise RuntimeError("count endpoint unavailable")

        fake = CountFailES()
        client = self._client(monkeypatch, fake)
        resolved = asyncio.run(client._resolve_index("AFPO"))
        assert resolved == "mining_afpo"
        assert fake.fallback_searches == ["mining_afpo"]

    def test_missing_index_is_not_reported_as_empty_success(self, monkeypatch):
        import asyncio
        fake = self.FakeES(exists=False)
        result = asyncio.run(self._client(monkeypatch, fake).search_page(object_type="AFPO", size=2))
        assert result["status"] == "NOT_FOUND_IN_INDEX_SCOPE"
        assert result["hits"] == []

    def test_es_open_failure_is_explicit_error(self, monkeypatch):
        import asyncio
        fake = self.FakeES(fail_open=True)
        result = asyncio.run(self._client(monkeypatch, fake).search_page(object_type="AFPO", size=2))
        assert result["status"] == "ES_UNAVAILABLE"
        assert "synthetic ES unavailable" in result["error"]

    def test_malformed_cursor_is_rejected(self, monkeypatch):
        import asyncio
        fake = self.FakeES()
        result = asyncio.run(self._client(monkeypatch, fake).search_page(
            object_type="AFPO", size=2, cursor_json="not-json"
        ))
        assert result["status"] == "INVALID_CURSOR"

    def test_two_page_cursor_walk_has_no_duplicates_and_closes_pit(self, monkeypatch):
        import asyncio
        fake = self.FakeES()
        client = self._client(monkeypatch, fake)
        first = asyncio.run(client.search_page(object_type="AFPO", size=2))
        assert first["status"] == "OK"
        assert first["has_more"] is True
        assert first["completeness"] == "INCOMPLETE"
        assert [hit["AUFNR"] for hit in first["hits"]] == ["A", "B"]
        assert first["next_cursor"]

        second = asyncio.run(client.search_page(
            object_type="AFPO", size=2, cursor_json=first["next_cursor"]
        ))
        assert second["status"] == "OK"
        assert second["has_more"] is False
        assert [hit["AUFNR"] for hit in second["hits"]] == ["C"]
        assert len({hit["AUFNR"] for hit in first["hits"] + second["hits"]}) == 3
        assert fake.closed_pits == ["pit-0123456789abcdef"]

    def test_descending_sort_is_applied_and_cursor_page_size_is_bounded(self, monkeypatch):
        import asyncio
        fake = self.FakeES()
        client = self._client(monkeypatch, fake)
        result = asyncio.run(client.search_page(
            object_type="AFPO", sort_by="indexed_at", sort_order="desc", size=2,
        ))
        assert result["status"] == "OK"
        assert fake.bodies[0]["sort"][0]["indexed_at"]["order"] == "desc"
        bounded = asyncio.run(client.search_page(
            object_type="AFPO", size=1001, cursor_json="{}",
        ))
        assert bounded["status"] == "INVALID_SIZE"


def test_plaf_and_mrp_type_text_have_stable_keys_and_explicit_es_mappings():
    from mes_mcp.mining.es import _INDEX_ROW_KEY_FIELDS, mapping_config_for_object

    assert _INDEX_ROW_KEY_FIELDS["PLAF"] == ("MANDT", "PLNUM")
    fields = {field.name for field in mapping_config_for_object("PLAF").fields}
    assert {"MANDT", "PLNUM", "MATNR", "PLWRK", "PWWRK", "GSMNG", "PSTTR", "PEDTR", "RSNUM"} <= fields
    assert _INDEX_ROW_KEY_FIELDS["T438T"] == ("MANDT", "SPRAS", "DISMM")
    assert {"MANDT", "SPRAS", "DISMM", "DIBEZ"} <= {
        field.name for field in mapping_config_for_object("T438T").fields
    }
    assert _INDEX_ROW_KEY_FIELDS["MATDOC"] == (
        "MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"
    )
    assert {"KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"} <= {
        field.name for field in mapping_config_for_object("MATDOC").fields
    }
    assert _INDEX_ROW_KEY_FIELDS["EKKN"] == ("MANDT", "EBELN", "EBELP", "ZEKKN")
    assert {"MANDT", "EBELN", "EBELP", "ZEKKN", "AUFNR", "MENGE", "VPROZ"} <= {
        field.name for field in mapping_config_for_object("EKKN").fields
    }
    assert _INDEX_ROW_KEY_FIELDS["QAVE"] == ("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER")
    assert _INDEX_ROW_KEY_FIELDS["QAMB"] == ("MANDANT", "PRUEFLOS", "ZAEHLER")
    assert _INDEX_ROW_KEY_FIELDS["MKAL"] == ("MANDT", "MATNR", "WERKS", "VERID")
    assert _INDEX_ROW_KEY_FIELDS["MSKU"] == ("MANDT", "MATNR", "WERKS", "KUNNR", "CHARG", "SOBKZ")
    assert _INDEX_ROW_KEY_FIELDS["MSLB"] == ("MANDT", "MATNR", "WERKS", "LIFNR", "CHARG", "SOBKZ")
    assert _INDEX_ROW_KEY_FIELDS["STPO"] == ("MANDT", "STLTY", "STLNR", "STLKN", "STPOZ")
    assert _INDEX_ROW_KEY_FIELDS["STAS"] == ("MANDT", "STLTY", "STLNR", "STLAL", "STLKN", "STASZ")
    assert _INDEX_ROW_KEY_FIELDS["QPAC"] == ("MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "CODEGRUPPE", "CODE", "VERSIONAM")
    assert _INDEX_ROW_KEY_FIELDS["QPAM"] == ("MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE")
    assert _INDEX_ROW_KEY_FIELDS["QPCT"] == ("MANDT", "KATALOGART", "CODEGRUPPE", "CODE", "SPRACHE", "VERSION")
    assert _INDEX_ROW_KEY_FIELDS["QPGT"] == ("MANDANT", "KATALOGART", "CODEGRUPPE", "SPRACHE")
    assert _INDEX_ROW_KEY_FIELDS["TQ07"] == ("MANDT", "FOLGEAKTI")
    for object_name, expected in {
        "MATDOC": {"MATNR", "WERKS", "BUDAT", "STOCK_QTY", "RECORD_TYPE", "REVERSAL_MOVEMENT"},
        "MCHB": {"MATNR", "WERKS", "LGORT", "CHARG", "CLABS", "CINSM", "CSPEM"},
        "QALS": {"MANDANT", "PRUEFLOS", "MATNR", "WERK"},
        "QAVE": {"MANDANT", "PRUEFLOS", "ZAEHLER", "VCODE"},
        "MARM": {"MANDT", "MATNR", "MEINH", "UMREZ", "UMREN"},
        "AFPO": {"MANDT", "AUFNR", "POSNR", "MATNR", "DWERK", "PSMNG", "WEMNG", "MEINS", "ELIKZ", "VERID"},
        "MKAL": {"MANDT", "MATNR", "WERKS", "VERID", "ADATU", "BDATU", "BSTMI", "BSTMA", "STLAN", "STLAL"},
        "MAST": {"MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL", "LOSVN", "LOSBS"},
        "STKO": {"MANDT", "STLTY", "STLNR", "STLAL", "STKOZ", "DATUV", "AENNR", "LKENZ", "LOEKZ", "BMEIN", "BMENG", "STLST"},
        "STAS": {"MANDT", "STLTY", "STLNR", "STLAL", "STLKN", "STASZ", "DATUV", "AENNR", "LKENZ"},
        "STPO": {"MANDT", "STLTY", "STLNR", "STLKN", "STPOZ", "DATUV", "AENNR", "LKENZ", "IDNRK", "MENGE", "MEINS", "POSTP", "POSNR"},
        "MSKU": {"MANDT", "MATNR", "WERKS", "KUNNR", "CHARG", "SOBKZ", "KULAB", "KUINS", "KUSPR"},
        "MSLB": {"MANDT", "MATNR", "WERKS", "LIFNR", "CHARG", "SOBKZ", "LBLAB", "LBINS", "LBSPR"},
        "QPAC": {"MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "CODEGRUPPE", "CODE", "BEWERTUNG", "FOLGEAKTI"},
        "QPAM": {"MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "KTX01", "STATUS", "DEFAULTCODEGR", "DEFAULTCODE"},
        "QPCT": {"MANDT", "KATALOGART", "CODEGRUPPE", "CODE", "SPRACHE", "VERSION", "KURZTEXT"},
        "QPGT": {"MANDANT", "KATALOGART", "CODEGRUPPE", "SPRACHE", "KURZTEXT"},
        "TQ07": {"MANDT", "FOLGEAKTI", "FOLGEAKTI_EWM", "STATUS"},
        "T006": {"MSEHI", "DIMID", "ANDEC"},
        "SCOPE_STATUS": {"scope_id", "material_no", "date_from", "date_to", "scope_status"},
    }.items():
        assert expected <= {field.name for field in mapping_config_for_object(object_name).fields}


class TestScopeStatusIndexing:
    class FakeIndices:
        def __init__(self):
            self.created = []

        async def exists(self, *, index):
            return False

        async def create(self, *, index, body):
            self.created.append({"index": index, "body": body})
            return {"acknowledged": True}

    class FakeES:
        def __init__(self, fail=False):
            self.calls = []
            self.fail = fail
            self.indices = TestScopeStatusIndexing.FakeIndices()

        async def index(self, **kwargs):
            if self.fail:
                raise RuntimeError("synthetic index failure")
            self.calls.append(kwargs)
            return {"result": "created"}

    def test_verified_empty_scope_is_indexed_separately_from_business_rows(self, monkeypatch):
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        fake = self.FakeES()
        client = MiningElasticsearchClient(es_client=fake)
        doc_id = asyncio.run(client.index_scope_status(
            source_object="MARD", scope_id="scope-hash", snapshot_id="snap-1",
            scan_id=12, status="COMPLETED_EMPTY", rows_seen=0, pages_completed=1,
            source="SAPSR3.MARD@S4", client="500", plant="6730", order_no="1029568",
            material_no="1851960", date_from="20261029", date_to="20261029",
            schema_evidence_id="verified-ddic-2026-10-29",
        ))

        assert doc_id == fake.calls[0]["id"]
        assert fake.calls[0]["index"] == "mining_scope_status"
        doc = fake.calls[0]["document"]
        assert doc["scope_status"] == "COMPLETED_EMPTY"
        assert doc["rows_seen"] == 0
        assert doc["source_object"] == "MARD"
        assert doc["source_client"] == "500"
        assert doc["scope_id"] == "scope-hash"
        assert doc["material_no"] == "1851960"
        assert doc["date_from"] == "20261029" and doc["date_to"] == "20261029"
        assert doc["_snapshot_id"] == "snap-1"
        assert fake.indices.created[0]["index"] == "mining_scope_status"
        assert {"scope_id", "material_no", "date_from", "date_to"} <= set(
            fake.indices.created[0]["body"]["mappings"]["properties"]
        )

    def test_scope_status_rejects_incomplete_as_empty(self, monkeypatch):
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=self.FakeES())
        with pytest.raises(ValueError, match="verified completed scope"):
            asyncio.run(client.index_scope_status(
                source_object="MARD", scope_id="scope-hash", snapshot_id="snap-1",
                scan_id=12, status="INCOMPLETE", rows_seen=0, pages_completed=0,
                source="SAPSR3.MARD@S4",
            ))

    def test_scope_status_index_failure_is_not_swallowed(self, monkeypatch):
        from mes_mcp.mining.es import ES_ERROR, ESSettings, MiningElasticsearchClient

        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=self.FakeES(fail=True))
        with pytest.raises(ES_ERROR):
            asyncio.run(client.index_scope_status(
                source_object="MARD", scope_id="scope-hash", snapshot_id="snap-1",
                scan_id=12, status="COMPLETED_EMPTY", rows_seen=0, pages_completed=1,
                source="SAPSR3.MARD@S4",
            ))


class TestMiningIndexRows:
    def test_document_ids_are_deterministic_per_scan_and_business_key(self, monkeypatch):
        import asyncio
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

        class FakeES:
            def __init__(self):
                self.operations = []

            async def bulk(self, *, operations, refresh):
                self.operations.append(operations)
                return {"items": [{"index": {"status": 201}} for _ in range(len(operations) // 2)]}

        fake = FakeES()
        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=fake)
        row = {"MANDT": "500", "AUFNR": "000001030275", "POSNR": "0001", "MATNR": "100"}
        assert asyncio.run(client.index_rows("AFPO", 42, [row])) == 1
        assert asyncio.run(client.index_rows("AFPO", 42, [row])) == 1
        first_id = fake.operations[0][0]["index"]["_id"]
        retry_id = fake.operations[1][0]["index"]["_id"]
        assert first_id == retry_id
        assert first_id

    def test_snapshot_history_mode_uses_distinct_ids_and_disables_stale_pruning(self, monkeypatch):
        import asyncio
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

        class FakeIndices:
            async def exists(self, *, index):
                return True

        class FakeES:
            def __init__(self):
                self.operations = []
                self.indices = FakeIndices()
                self.delete_calls = []

            async def bulk(self, *, operations, refresh):
                self.operations.append(operations)
                return {"items": [{"index": {"status": 201}}]}

            async def delete_by_query(self, **kwargs):
                self.delete_calls.append(kwargs)
                return {"deleted": 1}

        monkeypatch.setenv("MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY", "true")
        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        fake = FakeES()
        client = MiningElasticsearchClient(es_client=fake)
        row = {"MANDT": "500", "RSNUM": "0001", "RSPOS": "0001", "RSART": "1"}

        assert ESSettings.preserve_snapshot_history_enabled() is True
        asyncio.run(client.index_rows("RESB", 100, [row], idempotency_scope="scope-a", snapshot_id="snapshot-a"))
        asyncio.run(client.index_rows("RESB", 200, [row], idempotency_scope="scope-a", snapshot_id="snapshot-b"))
        first_id = fake.operations[0][0]["index"]["_id"]
        second_id = fake.operations[1][0]["index"]["_id"]
        assert first_id != second_id

        deleted = asyncio.run(client.prune_stale_scope_docs("RESB", "scope-a", "snapshot-b"))
        assert deleted == 0
        assert fake.delete_calls == []

    def test_partial_bulk_failure_raises_instead_of_reporting_success(self, monkeypatch):
        import asyncio
        import pytest
        from mes_mcp.mining.es import ES_ERROR, ESSettings, MiningElasticsearchClient

        class FakeES:
            async def bulk(self, *, operations, refresh):
                return {"items": [
                    {"index": {"status": 201}},
                    {"index": {"status": 400, "error": {"type": "mapper_parsing_exception"}}},
                ]}

        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        client = MiningElasticsearchClient(es_client=FakeES())
        with pytest.raises(ES_ERROR, match="Bulk indexing incomplete"):
            asyncio.run(client.index_rows("AFPO", 42, [
                {"MANDT": "500", "AUFNR": "1", "POSNR": "1"},
                {"MANDT": "500", "AUFNR": "2", "POSNR": "1"},
            ]))


class TestResolveIndexFilling:
    """Verify preferred/legacy index resolution and fail-closed count fallback."""

    class FakeIndices:
        def __init__(self, exists: set[str]):
            self._exists = exists

        async def exists(self, *, index):
            return index in self._exists

    class FakeClient:
        def __init__(
            self, *, exists: set[str], doc_counts: dict[str, int],
            count_errors: set[str] | None = None,
            search_counts: dict[str, int] | None = None,
            search_errors: set[str] | None = None,
        ):
            self.indices = TestResolveIndexFilling.FakeIndices(exists)
            self.doc_counts = doc_counts
            self.count_errors = count_errors or set()
            self.search_counts = search_counts or {}
            self.search_errors = search_errors or set()
            self.count_calls: list[str] = []
            self.search_calls: list[str] = []

        async def count(self, *, index):
            self.count_calls.append(index)
            if index in self.count_errors:
                raise ConnectionError(f"count failed for {index}")
            return {"count": self.doc_counts.get(index, 0)}

        async def search(self, *, index, body, timeout=None):
            self.search_calls.append(index)
            if index in self.search_errors:
                raise TimeoutError(f"search failed for {index}")
            return {"hits": {"total": {"value": self.search_counts.get(index, self.doc_counts.get(index, 0))}}}

    @staticmethod
    def _client(monkeypatch, fake):
        from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient
        monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
        return MiningElasticsearchClient(es_client=fake)

    def test_populated_preferred_index_wins(self, monkeypatch):
        fake = self.FakeClient(
            exists={"mining_afpo"}, doc_counts={"mining_afpo": 1500}
        )
        result = asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert result == "mining_afpo"
        assert fake.count_calls == ["mining_afpo"]

    def test_empty_preferred_falls_back_to_populated_legacy(self, monkeypatch):
        fake = self.FakeClient(
            exists={"mining_afpo", "mes-sap-mining-afpo"},
            doc_counts={"mining_afpo": 0, "mes-sap-mining-afpo": 1500},
        )
        result = asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert result == "mes-sap-mining-afpo"

    def test_all_empty_preserves_first_deterministic(self, monkeypatch):
        fake = self.FakeClient(
            exists={"mining_afpo", "mes-sap-mining-afpo"},
            doc_counts={"mining_afpo": 0, "mes-sap-mining-afpo": 0},
        )
        result = asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert result == "mining_afpo"

    def test_all_count_errors_and_fallback_errors_raise_unavailable(self, monkeypatch):
        from mes_mcp.mining.es import ES_UNAVAILABLE
        candidates = {"mining_afpo", "mes-sap-mining-afpo", "AFPO"}
        fake = self.FakeClient(
            exists=candidates, doc_counts={}, count_errors=candidates, search_errors=candidates
        )
        with pytest.raises(ES_UNAVAILABLE):
            asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert set(fake.search_calls) == candidates

    def test_legacy_has_docs_when_preferred_count_fails(self, monkeypatch):
        fake = self.FakeClient(
            exists={"mining_afpo", "mes-sap-mining-afpo"},
            doc_counts={"mes-sap-mining-afpo": 1500},
            count_errors={"mining_afpo"},
        )
        result = asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert result == "mes-sap-mining-afpo"

    def test_count_error_fallback_search_can_confirm_populated_index(self, monkeypatch):
        fake = self.FakeClient(
            exists={"mining_afpo", "mes-sap-mining-afpo"},
            doc_counts={"mes-sap-mining-afpo": 0},
            count_errors={"mining_afpo"},
            search_counts={"mining_afpo": 69},
        )
        result = asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert result == "mining_afpo"
        assert fake.search_calls == ["mining_afpo"]

    def test_count_error_fallback_search_failure_remains_unavailable(self, monkeypatch):
        from mes_mcp.mining.es import ES_UNAVAILABLE
        fake = self.FakeClient(
            exists={"mining_afpo", "mes-sap-mining-afpo"},
            doc_counts={"mes-sap-mining-afpo": 0},
            count_errors={"mining_afpo"},
            search_errors={"mining_afpo"},
        )
        with pytest.raises(ES_UNAVAILABLE):
            asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))

    def test_count_error_fallback_search_confirmed_empty_is_not_unavailable(self, monkeypatch):
        fake = self.FakeClient(
            exists={"mining_afpo"}, doc_counts={}, count_errors={"mining_afpo"},
            search_counts={"mining_afpo": 0},
        )
        result = asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert result == "mining_afpo"
        assert fake.search_calls == ["mining_afpo"]

    def test_exact_object_fallback_when_prefixed_and_legacy_are_empty(self, monkeypatch):
        fake = self.FakeClient(
            exists={"mining_afpo", "mes-sap-mining-afpo", "AFPO"},
            doc_counts={"mining_afpo": 0, "mes-sap-mining-afpo": 0, "AFPO": 42},
        )
        result = asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))
        assert result == "AFPO"

    def test_missing_index_is_not_reported_as_empty_success(self, monkeypatch):
        from mes_mcp.mining.es import NOT_FOUND_IN_INDEX_SCOPE
        fake = self.FakeClient(exists=set(), doc_counts={})
        with pytest.raises(NOT_FOUND_IN_INDEX_SCOPE):
            asyncio.run(self._client(monkeypatch, fake)._resolve_index("AFPO"))


class TestMinedDataFilterCompatibility:
    """Accept JSON filter payloads before and after client-side decoding."""

    @staticmethod
    def _run_search(monkeypatch, filters_json):
        from mes_mcp.tools import mining

        captured = {}
        monkeypatch.setattr(mining, "_es_settings_or_none", lambda: object())

        async def fake_search_mined_data_async(**kwargs):
            captured.update(kwargs)
            return {"status": "OK", "hits": []}

        monkeypatch.setattr(mining, "_search_mined_data_async", fake_search_mined_data_async)
        monkeypatch.setattr(mining, "_run_async_safely", lambda awaitable: asyncio.run(awaitable))
        result = mining._sap_query_mined_data(
            query_text="000001030901",
            object_type="AFPO",
            filters_json=filters_json,
            size=10,
        )
        return result, captured

    def test_accepts_already_decoded_filter_object(self, monkeypatch):
        filters = {"AUFNR": "000001030901"}
        result, captured = self._run_search(monkeypatch, filters)

        assert result["status"] == "OK"
        assert result["filters"] == filters
        assert captured["filters"] == filters

    def test_accepts_json_string_filter_for_backward_compatibility(self, monkeypatch):
        filters = {"AUFNR": "000001030901"}
        result, captured = self._run_search(monkeypatch, json.dumps(filters))

        assert result["status"] == "OK"
        assert result["filters"] == filters
        assert captured["filters"] == filters

    def test_rejects_non_object_filter_payload(self, monkeypatch):
        result, _ = self._run_search(monkeypatch, ["not", "an", "object"])

        assert result["status"] == "INVALID_FILTERS"


def test_material_readiness_es_ids_use_complete_ddic_business_keys():
    from mes_mcp.mining.es import _INDEX_ROW_KEY_FIELDS, mapping_config_for_object

    expected = {
        "RESB": ("MANDT", "RSNUM", "RSPOS", "RSART"),
        "QAVE": ("MANDANT", "PRUEFLOS", "KZART", "ZAEHLER"),
        "MATDOC": ("MANDT", "KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6"),
        "EKBE": ("MANDT", "EBELN", "EBELP", "ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"),
        "T006": ("MANDT", "MSEHI"),
        "T460A": ("MANDT", "WERKS", "SOBSL"),
        "T460T": ("MANDT", "SPRAS", "WERKS", "SOBSL"),
        "MAST": ("MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL"),
        "STKO": ("MANDT", "STLTY", "STLNR", "STLAL", "STKOZ"),
        "STAS": ("MANDT", "STLTY", "STLNR", "STLAL", "STLKN", "STASZ"),
        "STPO": ("MANDT", "STLTY", "STLNR", "STLKN", "STPOZ"),
        "EKES": ("MANDT", "EBELN", "EBELP", "ETENS"),
    }
    for object_name, key_fields in expected.items():
        assert _INDEX_ROW_KEY_FIELDS[object_name] == key_fields
        mapped = {field.name for field in mapping_config_for_object(object_name).fields}
        assert set(key_fields) <= mapped



@pytest.mark.parametrize(
    ("field_mapping", "expected_path"),
    [
        ({"type": "keyword"}, "_index_scope_id"),
        ({"type": "text", "fields": {"keyword": {"type": "keyword"}}}, "_index_scope_id.keyword"),
    ],
)
def test_stale_prune_uses_mapping_aware_exact_keyword_paths(monkeypatch, field_mapping, expected_path):
    from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

    class FakeIndices:
        async def exists(self, *, index):
            return True

        async def get_mapping(self, *, index):
            return {index: {"mappings": {"properties": {
                "_index_scope_id": field_mapping,
                "_snapshot_id": field_mapping,
            }}}}

    class FakeES:
        def __init__(self):
            self.indices = FakeIndices()
            self.delete_kwargs = None
            self.options_kwargs = None

        def options(self, **kwargs):
            self.options_kwargs = kwargs
            return self

        async def delete_by_query(self, **kwargs):
            self.delete_kwargs = kwargs
            return {"deleted": 3}

    monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
    fake = FakeES()
    client = MiningElasticsearchClient(es_client=fake)

    assert asyncio.run(client.prune_stale_scope_docs("MCHB", "scope-a", "snapshot-b")) == 3
    assert fake.options_kwargs == {"request_timeout": 30.0}
    query = fake.delete_kwargs["body"]["query"]["bool"]
    assert query["filter"] == [{"term": {expected_path: "scope-a"}}]
    assert query["must_not"] == [{"term": {expected_path.replace("_index_scope_id", "_snapshot_id"): "snapshot-b"}}]


def test_stale_prune_supports_elasticsearch_object_api_response_body(monkeypatch):
    from types import SimpleNamespace
    from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

    class FakeIndices:
        async def exists(self, *, index):
            return True

        async def get_mapping(self, *, index):
            return SimpleNamespace(body={index: {"mappings": {"properties": {
                "_index_scope_id": {"type": "keyword"},
                "_snapshot_id": {"type": "keyword"},
            }}}})

    class FakeES:
        def __init__(self):
            self.indices = FakeIndices()
            self.delete_kwargs = None

        async def delete_by_query(self, **kwargs):
            self.delete_kwargs = kwargs
            return {"deleted": 2}

    monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
    fake = FakeES()
    client = MiningElasticsearchClient(es_client=fake)

    assert asyncio.run(client.prune_stale_scope_docs("RESB", "scope-live", "snapshot-new")) == 2
    query = fake.delete_kwargs["body"]["query"]["bool"]
    assert query["filter"] == [{"term": {"_index_scope_id": "scope-live"}}]
    assert query["must_not"] == [{"term": {"_snapshot_id": "snapshot-new"}}]


def test_stale_prune_fails_closed_when_populated_index_has_no_exact_metadata_mapping(monkeypatch):
    from mes_mcp.mining.es import ES_ERROR, ESSettings, MiningElasticsearchClient

    class FakeIndices:
        async def exists(self, *, index):
            return True

        async def get_mapping(self, *, index):
            return {index: {"mappings": {"properties": {"_index_scope_id": {"type": "text"}}}}}

    class FakeES:
        def __init__(self):
            self.indices = FakeIndices()
            self.delete_called = False

        async def count(self, *, index):
            return {"count": 7}

        async def delete_by_query(self, **kwargs):
            self.delete_called = True
            return {"deleted": 7}

    monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
    fake = FakeES()
    client = MiningElasticsearchClient(es_client=fake)

    with pytest.raises(ES_ERROR, match="Cannot safely prune"):
        asyncio.run(client.prune_stale_scope_docs("MCHB", "scope-a", "snapshot-b"))
    assert fake.delete_called is False


def test_stale_prune_treats_unmapped_empty_index_as_noop(monkeypatch):
    from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

    class FakeIndices:
        async def exists(self, *, index):
            return True

        async def get_mapping(self, *, index):
            return {index: {"mappings": {"properties": {}}}}

    class FakeES:
        def __init__(self):
            self.indices = FakeIndices()
            self.delete_called = False

        async def count(self, *, index):
            return {"count": 0}

        async def delete_by_query(self, **kwargs):
            self.delete_called = True
            return {"deleted": 0}

    monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
    fake = FakeES()
    client = MiningElasticsearchClient(es_client=fake)

    assert asyncio.run(client.prune_stale_scope_docs("EKKN", "scope-a", "snapshot-b")) == 0
    assert fake.delete_called is False
