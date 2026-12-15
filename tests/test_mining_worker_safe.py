"""Offline regression tests for the fail-closed, unified-MCP mining worker."""
from __future__ import annotations

import pytest

from mes_mcp.mining.worker import MinerWorker, MiningActivationBlocked
from mes_mcp.mr_pagination import UnifiedMcpPageFetcher
from mes_mcp.pagination import PaginationContractError
from mes_mcp.mr_pagination import DurablePaginationStore


class FakeToolCaller:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []

    def __call__(self, name, arguments):
        self.calls.append((name, arguments))
        assert name == "oracle_mes_read_only_query"
        assert arguments["limit"] == 2
        return self.pages.pop(0)


def make_fetcher(caller):
    def builder(after, size):
        after_id = after[0] if after else 0
        return (
            "SELECT ID FROM SAPSR3.ZTEST@S4 WHERE ID > :after "
            "ORDER BY ID ASC FETCH FIRST :lim ROWS ONLY",
            {"after": after_id, "lim": size},
        )

    return UnifiedMcpPageFetcher(
        caller,
        builder,
        page_size=2,
        cursor_columns=("ID",),
        verified_columns=("ID",),
        schema_evidence_id="offline-test-schema-fixture",
        timeout_ms=5000,
    )


def verified_page(rows, *, may_be_incomplete, exhausted):
    return {
        "rows": rows,
        "count": len(rows),
        "result_status": "VERIFIED_ROWS" if rows else "NOT_FOUND",
        "page_limit": 2,
        "page_may_be_incomplete": may_be_incomplete,
        "page_exhausted": exhausted,
        "truncated": False,
    }


def test_run_scope_uses_unified_tool_and_commits_verified_pages(tmp_path):
    caller = FakeToolCaller([
        verified_page([{"ID": 1}, {"ID": 2}], may_be_incomplete=True, exhausted=False),
        verified_page([{"ID": 3}], may_be_incomplete=False, exhausted=True),
    ])
    store = DurablePaginationStore(tmp_path / "checkpoint.sqlite")
    result = MinerWorker().run_scope(
        object_name="ZTEST",
        scan_id=12,
        page_fetcher=make_fetcher(caller),
        store=store,
        scope_id="scope-test",
        cursor_columns=("ID",),
        page_size=2,
    )
    assert result["status"] == "COMPLETED"
    assert result["total_rows"] == 3
    assert result["pages_fetched"] == 2
    assert [row["ID"] for row in store.read_rows("scope-test")] == [1, 2, 3]
    assert all(name == "oracle_mes_read_only_query" for name, _ in caller.calls)


def test_run_scope_emits_per_page_durable_progress(caplog, tmp_path):
    import logging

    caller = FakeToolCaller([
        verified_page([{"ID": 1}, {"ID": 2}], may_be_incomplete=True, exhausted=False),
        verified_page([{"ID": 3}], may_be_incomplete=False, exhausted=True),
    ])
    store = DurablePaginationStore(tmp_path / "progress.sqlite")
    with caplog.at_level(logging.INFO, logger="mes_mcp.mining.worker"):
        result = MinerWorker().run_scope(
            object_name="ZTEST", scan_id=120, page_fetcher=make_fetcher(caller),
            store=store, scope_id="scope-progress", cursor_columns=("ID",), page_size=2,
            snapshot_id="snapshot-progress",
            progress_context={"material": "000000000001841754", "plant": "6730", "order": "000001031075"},
        )
    progress = [record.getMessage() for record in caplog.records if "Mining page checkpointed:" in record.getMessage()]
    assert result["scope_complete"] is True
    assert len(progress) == 2
    assert "page=1 page_rows=2 total_rows=2 complete=False" in progress[0]
    assert "page=2 page_rows=1 total_rows=3 complete=True" in progress[1]
    assert all("retry_count=0" in line and "scope_elapsed=" in line for line in progress)
    assert all("000000000001841754" in line and "6730" in line for line in progress)


def test_interrupted_scope_resumes_from_last_durable_keyset_checkpoint(tmp_path):
    class TimeoutAfterFirstPage:
        def __init__(self):
            self.calls = []
        def __call__(self, name, arguments):
            self.calls.append((name, arguments))
            assert name == "oracle_mes_read_only_query"
            assert arguments["limit"] == 2
            if len(self.calls) == 1:
                return verified_page([{"ID": 1}, {"ID": 2}], may_be_incomplete=True, exhausted=False)
            raise TimeoutError("synthetic MCP page timeout")

    store = DurablePaginationStore(tmp_path / "resume.sqlite")
    interrupted = TimeoutAfterFirstPage()
    with pytest.raises(TimeoutError, match="synthetic MCP page timeout"):
        MinerWorker().run_scope(
            object_name="ZTEST", scan_id=121, page_fetcher=make_fetcher(interrupted),
            store=store, scope_id="scope-resume", cursor_columns=("ID",), page_size=2,
            snapshot_id="snapshot-resume",
        )
    checkpoint = store.load_checkpoint("scope-resume")
    assert checkpoint is not None
    assert checkpoint.pages_completed == 1 and checkpoint.rows_seen == 2
    assert checkpoint.after_values == (2,) and checkpoint.scope_complete is False
    assert [row["ID"] for row in store.read_rows("scope-resume")] == [1, 2]

    resumed_caller = FakeToolCaller([
        verified_page([{"ID": 3}], may_be_incomplete=False, exhausted=True),
    ])
    result = MinerWorker().run_scope(
        object_name="ZTEST", scan_id=121, page_fetcher=make_fetcher(resumed_caller),
        store=store, scope_id="scope-resume", cursor_columns=("ID",), page_size=2,
        snapshot_id="snapshot-resume",
    )
    assert resumed_caller.calls[0][1]["binds"]["after"] == 2
    assert result["status"] == "COMPLETED"
    assert result["total_rows"] == 3 and result["pages_fetched"] == 2
    assert [row["ID"] for row in store.read_rows("scope-resume")] == [1, 2, 3]


def test_query_error_does_not_commit_rows_or_checkpoint(tmp_path):
    caller = FakeToolCaller([{
        **verified_page([], may_be_incomplete=False, exhausted=True),
        "result_status": "ERROR",
        "error": "synthetic query failure",
    }])
    store = DurablePaginationStore(tmp_path / "checkpoint.sqlite")
    with pytest.raises(PaginationContractError):
        MinerWorker().run_scope(
            object_name="ZTEST",
            scan_id=13,
            page_fetcher=make_fetcher(caller),
            store=store,
            scope_id="scope-error",
            cursor_columns=("ID",),
            page_size=2,
        )
    assert store.load_checkpoint("scope-error") is None
    assert store.count_rows("scope-error") == 0


def test_arbitrary_fetch_callback_is_rejected(tmp_path):
    store = DurablePaginationStore(tmp_path / "checkpoint.sqlite")
    with pytest.raises(MiningActivationBlocked):
        MinerWorker().run_scope(
            object_name="ZTEST",
            scan_id=14,
            page_fetcher=lambda *_: {},
            store=store,
            scope_id="scope-callback",
            cursor_columns=("ID",),
            page_size=2,
        )


def test_nonadvancing_cursor_is_not_checkpointed(tmp_path):
    caller = FakeToolCaller([
        verified_page([{"ID": 1}, {"ID": 1}], may_be_incomplete=True, exhausted=False),
    ])
    store = DurablePaginationStore(tmp_path / "checkpoint.sqlite")
    with pytest.raises(PaginationContractError):
        MinerWorker().run_scope(
            object_name="ZTEST",
            scan_id=15,
            page_fetcher=make_fetcher(caller),
            store=store,
            scope_id="scope-duplicate",
            cursor_columns=("ID",),
            page_size=2,
        )
    assert store.load_checkpoint("scope-duplicate") is None


def test_es_index_failure_does_not_advance_checkpoint(tmp_path):
    class BrokenES:
        async def index_rows(self, object_type, scan_id, rows, **kwargs):
            raise RuntimeError('synthetic ES bulk failure')

    caller = FakeToolCaller([
        verified_page([{'ID': 1}, {'ID': 2}], may_be_incomplete=True, exhausted=False),
    ])
    store = DurablePaginationStore(tmp_path / 'checkpoint.sqlite')
    with pytest.raises(RuntimeError, match='synthetic ES bulk failure'):
        MinerWorker().run_scope(
            object_name='ZTEST', scan_id=16, page_fetcher=make_fetcher(caller),
            store=store, scope_id='scope-es-error', cursor_columns=('ID',),
            page_size=2, es_client=BrokenES(),
        )
    assert store.load_checkpoint('scope-es-error') is None
    assert store.count_rows('scope-es-error') == 0


def test_completed_scope_is_idempotently_skipped(tmp_path):
    caller = FakeToolCaller([
        verified_page([{'ID': 1}], may_be_incomplete=False, exhausted=True),
    ])
    store = DurablePaginationStore(tmp_path / 'checkpoint.sqlite')
    worker = MinerWorker()
    kwargs = dict(
        object_name='ZTEST', scan_id=17, page_fetcher=make_fetcher(caller),
        store=store, scope_id='scope-complete', cursor_columns=('ID',), page_size=2,
    )
    first = worker.run_scope(**kwargs)
    second = worker.run_scope(**kwargs)
    assert first['status'] == 'COMPLETED'
    assert second['status'] == 'COMPLETED_ALREADY'
    assert len(caller.calls) == 1
    assert store.count_rows('scope-complete') == 1


def test_es_document_id_is_stable_across_snapshots_for_same_scope(monkeypatch):
    import asyncio
    from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

    class FakeES:
        def __init__(self):
            self.operations = []
        async def bulk(self, *, operations, refresh):
            self.operations.append(operations)
            return {"items": [{"index": {"status": 201}}]}

    fake = FakeES()
    monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
    client = MiningElasticsearchClient(es_client=fake)
    row = {"MANDT": "500", "RSNUM": "0001", "RSPOS": "0001", "RSART": None, "AUFNR": "000001029568"}
    assert asyncio.run(client.index_rows("RESB", 100, [row], idempotency_scope="order-scope", snapshot_id="snapshot-a")) == 1
    assert asyncio.run(client.index_rows("RESB", 200, [row], idempotency_scope="order-scope", snapshot_id="snapshot-b")) == 1
    first_id = fake.operations[0][0]["index"]["_id"]
    second_id = fake.operations[1][0]["index"]["_id"]
    assert first_id == second_id
    assert fake.operations[0][1]["_snapshot_id"] == "snapshot-a"
    assert fake.operations[1][1]["_snapshot_id"] == "snapshot-b"
    assert fake.operations[1][1]["source_object"] == "RESB"
    assert fake.operations[1][1]["source_client"] == "500"


def test_scoped_stale_prune_filters_only_the_target_scope_and_keeps_current_snapshot(monkeypatch):
    import asyncio
    from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

    class FakeIndices:
        async def exists(self, *, index):
            assert index == "mining_resb"
            return True

        async def get_mapping(self, *, index):
            return {index: {"mappings": {"properties": {
                "_index_scope_id": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
                "_snapshot_id": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            }}}}

    class FakeES:
        def __init__(self):
            self.indices = FakeIndices()
            self.kwargs = None
        async def delete_by_query(self, **kwargs):
            self.kwargs = kwargs
            return {"deleted": 4}

    fake = FakeES()
    monkeypatch.setattr(ESSettings, "is_enabled", staticmethod(lambda: True))
    client = MiningElasticsearchClient(es_client=fake)
    deleted = asyncio.run(client.prune_stale_scope_docs("RESB", "order-scope", "snapshot-current"))
    assert deleted == 4
    query = fake.kwargs["body"]["query"]["bool"]
    assert query["filter"] == [{"term": {"_index_scope_id.keyword": "order-scope"}}]
    assert query["must_not"] == [{"term": {"_snapshot_id.keyword": "snapshot-current"}}]
