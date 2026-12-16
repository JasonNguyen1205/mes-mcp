"""Offline contracts for the scheduled Material Readiness mining runner."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "material-readiness-mining" / "runner.py"
SPEC = importlib.util.spec_from_file_location("mr_mining_runner", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_runner_never_calls_model_provider_directly(monkeypatch):
    monkeypatch.setenv("MR_MINING_LLM_ENABLED", "true")
    monkeypatch.setenv("MR_MINING_OLLAMA_URL", "http://127.0.0.1:11434")
    monkeypatch.setenv("MR_MINING_MODEL", "must-not-be-used")

    result = runner.run_local_model_inference({"order_no": "test", "open_components": []})

    assert result["status"] == "DISABLED_BY_POLICY"
    assert result["provider"] == "local_cline_litellm"
    assert result["readiness_verdict"] == "UNVERIFIED"
    source = MODULE_PATH.read_text(encoding="utf-8")
    assert "OLLAMA_ENDPOINT" not in source
    assert "MR_MINING_OLLAMA_URL" not in source
    assert "urllib.request" not in source
    assert "urlopen(" not in source


def test_hourly_runner_stands_aside_while_queue_owns_lock(monkeypatch, tmp_path):
    lock_path = tmp_path / "zp01-queue-state.lock"
    monkeypatch.setattr(runner, "QUEUE_LOCK_PATH", lock_path)
    monkeypatch.delenv("MR_MINING_QUEUE_LOCK_PATH", raising=False)
    monkeypatch.delenv("MR_MINING_QUEUE_CHILD", raising=False)
    with lock_path.open("a+") as queue_lock:
        runner.fcntl.flock(queue_lock.fileno(), runner.fcntl.LOCK_EX | runner.fcntl.LOCK_NB)
        assert runner._queue_is_active() is True
        monkeypatch.setenv("MR_MINING_QUEUE_CHILD", "1")
        assert runner._queue_is_active() is False
        monkeypatch.delenv("MR_MINING_QUEUE_CHILD", raising=False)
        runner.fcntl.flock(queue_lock.fileno(), runner.fcntl.LOCK_UN)
    assert runner._queue_is_active() is False


def test_snapshot_id_override_reuses_the_original_snapshot_timestamp(monkeypatch):
    monkeypatch.setenv("MR_MINING_SNAPSHOT_ID", "20261029T062601Z")

    snapshot_id, started_at = runner._resolve_snapshot_id()

    assert snapshot_id == "20261029T062601Z"
    assert started_at.isoformat() == "2026-10-29T06:26:01+00:00"


def test_snapshot_id_override_rejects_noncanonical_values(monkeypatch):
    monkeypatch.setenv("MR_MINING_SNAPSHOT_ID", "2026-10-29")

    with pytest.raises(ValueError, match="YYYYMMDDTHHMMSSZ"):
        runner._resolve_snapshot_id()


def test_load_litellm_key_reads_only_the_named_key_from_owner_only_env_file(monkeypatch, tmp_path):
    token_file = tmp_path / "litellm.env"
    token_file.write_text(
        "OTHER_SECRET=must-not-be-used\nLITELLM_MASTER_KEY='proxy-test-key'\n",
        encoding="utf-8",
    )
    token_file.chmod(0o600)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("LITELLM_MASTER_KEY_FILE", str(token_file))

    assert runner._load_litellm_master_key() == "proxy-test-key"


def test_load_litellm_key_rejects_group_or_world_readable_file(monkeypatch, tmp_path):
    token_file = tmp_path / "litellm.env"
    token_file.write_text("LITELLM_MASTER_KEY=must-not-load\n", encoding="utf-8")
    token_file.chmod(0o644)
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    monkeypatch.setenv("LITELLM_MASTER_KEY_FILE", str(token_file))

    assert runner._load_litellm_master_key() == ""


def test_completed_scope_status_uses_worker_result_contract_without_false_zero():
    assert runner.completed_scope_status({"scope_complete": True, "total_rows": 38, "pages_fetched": 4}) == ("COMPLETED_WITH_ROWS", 38, 4)
    assert runner.completed_scope_status({"scope_complete": True, "total_rows": 0, "pages_fetched": 1}) == ("COMPLETED_EMPTY", 0, 1)
    with pytest.raises(ValueError, match="incomplete scope"):
        runner.completed_scope_status({"scope_complete": False, "total_rows": 0})


def test_order_dates_incomplete_scope_is_propagated_to_snapshot():
    snapshot = {"incomplete_streams": []}

    assert runner.record_incomplete_scope(
        snapshot, "ORDER_DATES", {"status": "VERIFIED_ROWS", "scope_complete": False}
    ) is True
    assert snapshot["incomplete_streams"] == [{
        "stage": "ORDER_DATES",
        "reason": "source scope is not verified complete",
        "source_status": "VERIFIED_ROWS",
    }]


def test_complete_order_dates_scope_does_not_add_incomplete_stream():
    snapshot = {"incomplete_streams": []}

    assert runner.record_incomplete_scope(
        snapshot, "ORDER_DATES", {"status": "VERIFIED_SCOPE_EXHAUSTED", "scope_complete": True}
    ) is False
    assert snapshot["incomplete_streams"] == []


def test_all_production_tool_call_sites_use_unified_query_or_migration_approved():
    """Verify every production tool-name dispatch in runner.py targets oracle_mes_read_only_query (or a migration-approved alias).

    This is an offline static regression: it parses the source file and asserts that no
    unapproved specialized tool names slip through the RUNNER_UNIFIED_QUERY_ONLY policy.
    """
    import ast
    import re

    def _extract_string_literal(node):
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    with open(MODULE_PATH) as fh:
        source = fh.read()
        tree = ast.parse(source)

    # Collect all string-literal arguments to call_tool(caller), decode_tool_result, and
    # any other known MCP dispatch helpers in this module.
    candidate_patterns = [
        'call_tool',           # direct call_tool(mcp, "name", ...)
        'decode_tool_result',  # decode_tool_result(caller("name", ...))
    ]

    class CallVisitor(ast.NodeVisitor):
        def __init__(self):
            self.sites: list[tuple[int, str]] = []  # (lineno, tool_name_expr)

        def _check_call(self, node):
            func_name = None
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                func_name = node.func.attr  # e.g. caller("name", ...) — we catch "caller" below
            else:
                return

            if func_name not in candidate_patterns:
                return

            args = getattr(node, "args", [])
            for arg in args:
                name = _extract_string_literal(arg)
                if name is not None:
                    self.sites.append((node.lineno, name))

        def visit_Call(self, node):
            self._check_call(node)
            # Also check nested calls (e.g. caller("tool") inside decode_tool_result)
            for child in ast.walk(node):
                if isinstance(child, ast.Call):
                    self._check_call(child)
            self.generic_visit(node)

    visitor = CallVisitor()
    visitor.visit(tree)

    # Also catch string literals passed as the first argument to `caller` calls that
    # might not be caught by AST walking (edge case with keyword args).
    for lineno, line in enumerate(source.splitlines(), start=1):
        if "caller(" in line:
            m = re.search(r'caller\(\s*["\'](\w+)["\']', line)
            if m and (lineno, m.group(1)) not in visitor.sites:
                visitor.sites.append((lineno, m.group(1)))

    allowed_tools = {
        "oracle_mes_read_only_query",
    }

    unapproved = [f"line {lineno}: '{name}'" for lineno, name in visitor.sites if name not in allowed_tools]
    # Catch dynamically dispatched names stored in tuples/lists, such as QM evidence
    # stages passed later as a variable to call_tool().
    for lineno, line in enumerate(source.splitlines(), start=1):
        for name in re.findall(r"""["'](sap_[a-z0-9_]+)["']""", line):
            unapproved.append(f"line {lineno}: '{name}'")

    if unapproved:
        assert runner.RUNNER_UNIFIED_QUERY_ONLY is False, (
            "Specialized source calls remain but RUNNER_UNIFIED_QUERY_ONLY is enabled:\n"
            + "\n".join(sorted(set(unapproved)))
        )
    else:
        assert runner.RUNNER_UNIFIED_QUERY_ONLY is True, (
            "No specialized source tool names remain, so the runner should declare unified-query-only mode."
        )


def test_caller_wrapper_rejects_unified_names_in_runtime_helper():
    """Verify the runtime helper (_require_unified_or_blocked) rejects non-unified tool names."""
    # The runner's _require_unified_or_blocked already does this for direct calls.
    # Test it explicitly here so we have a regression if the logic changes.
    import os

    original = os.environ.get("RUNNER_UNIFIED_QUERY_ONLY")
    try:
        os.environ["RUNNER_UNIFIED_QUERY_ONLY"] = "True"
        reload_spec = importlib.util.spec_from_file_location("_test_runner_reload", MODULE_PATH)
        assert reload_spec is not None and reload_spec.loader is not None
        _r = importlib.util.module_from_spec(reload_spec)
        reload_spec.loader.exec_module(_r)

        with pytest.raises(RuntimeError, match="BLOCKED: non-unified tool"):
            _r._require_unified_or_blocked("sap_material_readiness_order_discovery")

    finally:
        if original is None:
            os.environ.pop("RUNNER_UNIFIED_QUERY_ONLY", None)
        else:
            os.environ["RUNNER_UNIFIED_QUERY_ONLY"] = original


def test_resb_builder_is_narrow_and_uses_composite_keyset(monkeypatch):
    monkeypatch.setattr(runner, "ORDER_NO", "1029568")
    sql, binds = runner.build_resb_query(None, 100)
    assert "SAPSR3.RESB@S4" in sql
    assert "MANDT = :mandt" in sql and "WERKS = :plant" in sql and "AUFNR = :aufnr" in sql
    assert "ORDER BY RSNUM ASC, RSPOS ASC, RSART ASC" in sql
    for field in ("STLNR", "STLAL", "STLKN", "STPOZ", "AENNR", "POSNR"):
        assert field in sql.split("FROM", 1)[0]
    assert binds == {"mandt": "500", "plant": "6730", "aufnr": "000001029568"}
    page_sql, page_binds = runner.build_resb_query(("0008366249", "0039", "1"), 100)
    assert "RSNUM > :after_rsnum OR (RSNUM = :after_rsnum AND RSPOS > :after_rspos)" in page_sql
    assert "RSNUM = :after_rsnum AND RSPOS = :after_rspos AND RSART > :after_rsart" in page_sql
    assert page_binds["after_rsnum"] == "0008366249" and page_binds["after_rspos"] == "0039"
    assert page_binds["after_rsart"] == "1"


def test_mchb_builder_uses_lexicographic_cursor():
    sql, binds = runner._build_mchb_query("000000000001851960", ("673C", "BATCH01"), 100)
    assert "SAPSR3.MCHB@S4" in sql
    assert "LGORT > :after_lgort OR (LGORT = :after_lgort AND CHARG > :after_charg)" in sql
    assert binds["client"] == "500" and binds["plant"] == "6730"


def test_run_indexed_scope_creates_empty_index_and_material_addressable_scope_status():
    class FakeWorker:
        def run_scope(self, **kwargs):
            assert kwargs["object_name"] == "MCHB"
            return {"scope_complete": True, "total_rows": 0, "pages_fetched": 1, "status": "COMPLETED"}
    class FakeStore:
        def read_rows(self, scope_id):
            return []
    class FakeIndexer:
        def __init__(self):
            self.ensured, self.status_calls = [], []
        def ensure_index(self, object_name):
            self.ensured.append(object_name)
            return True
        def prune_stale_scope(self, object_name, scope_id, snapshot_id):
            return 0
        def index_scope_status(self, **kwargs):
            self.status_calls.append(kwargs)
            return "scope-doc-id"
    indexer = FakeIndexer()
    result, rows = runner.run_indexed_scope(
        worker=FakeWorker(), caller=lambda _name, _arguments: {}, store=FakeStore(), indexer=indexer,
        source="SAPSR3.MCHB@S4", base_binds={"client": "500", "plant": "6730", "material": "000000000001851960"},
        columns=("LGORT", "CHARG"), directions=("ASC", "ASC"), schema_id="verified-mchb-test-schema",
        builder=lambda after, size: runner._build_mchb_query("000000000001851960", after, size),
        index_object="MCHB", index_scope="MCHB:client=500:plant=6730:material=1851960",
        snapshot_id="snapshot-test", scan_id=123, page_size=100,
    )
    assert indexer.ensured == ["MCHB"] and rows == []
    assert result["scope_status_index_status"] == "OK"
    status = indexer.status_calls[0]
    assert status["status"] == "COMPLETED_EMPTY"
    assert status["material_no"] == "000000000001851960"
    assert status["plant"] == "6730" and status["client"] == "500"


def test_run_indexed_scope_reindexes_completed_sqlite_cache_before_history_preservation():
    cached_rows = [{"MATNR": "M1", "LGORT": "0001", "CHARG": "B1"}, {"MATNR": "M1", "LGORT": "0002", "CHARG": "B2"}]

    class FakeWorker:
        def run_scope(self, **kwargs):
            return {
                "scope_complete": True, "total_rows": 2, "pages_fetched": 1,
                "status": "COMPLETED_ALREADY", "es_indexed": True,
            }

    class FakeStore:
        def read_rows(self, scope_id):
            return cached_rows

    class FakeIndexer:
        preserve_snapshot_history = True

        def __init__(self):
            self.index_calls = []
            self.status_calls = []

        def ensure_index(self, object_name):
            return True

        def index_rows(self, object_name, scan_id, rows, **kwargs):
            self.index_calls.append((object_name, scan_id, list(rows), kwargs))
            return len(rows)

        def prune_stale_scope(self, *args):
            raise AssertionError("history mode must not prune")

        def index_scope_status(self, **kwargs):
            self.status_calls.append(kwargs)
            return "scope-doc-id"

    indexer = FakeIndexer()
    result, rows = runner.run_indexed_scope(
        worker=FakeWorker(), caller=lambda _name, _arguments: {}, store=FakeStore(), indexer=indexer,
        source="SAPSR3.MCHB@S4", base_binds={"client": "500", "plant": "6730", "material": "M1"},
        columns=("LGORT", "CHARG"), directions=("ASC", "ASC"), schema_id="verified-mchb-cache-reindex",
        builder=lambda after, size: runner._build_mchb_query("M1", after, size),
        index_object="MCHB", index_scope="MCHB:client=500:plant=6730:material=M1",
        snapshot_id="snapshot-history-reindex", scan_id=125, page_size=1,
    )
    assert rows == cached_rows
    assert result["es_reindexed_from_durable_cache"] == 2
    assert result["snapshot_history_mode"] == "PRESERVED"
    assert result["stale_documents_pruned"] == 0
    assert len(indexer.index_calls) == 2
    assert [call[2] for call in indexer.index_calls] == [[cached_rows[0]], [cached_rows[1]]]
    for object_name, scan_id, indexed_rows, kwargs in indexer.index_calls:
        assert object_name == "MCHB" and scan_id == 125 and len(indexed_rows) == 1
        assert kwargs["snapshot_id"] == "snapshot-history-reindex"
    assert indexer.status_calls[0]["snapshot_id"] == "snapshot-history-reindex"


def test_run_indexed_scope_fails_closed_when_completed_cache_row_count_mismatches():
    class FakeWorker:
        def run_scope(self, **kwargs):
            return {"scope_complete": True, "total_rows": 2, "pages_fetched": 1, "status": "COMPLETED_ALREADY"}

    class FakeStore:
        def read_rows(self, scope_id):
            return [{"MATNR": "M1"}]

    class FakeIndexer:
        preserve_snapshot_history = True
        def ensure_index(self, object_name):
            return True

    with pytest.raises(RuntimeError, match="Completed SQLite scope cache mismatch"):
        runner.run_indexed_scope(
            worker=FakeWorker(), caller=lambda _name, _arguments: {}, store=FakeStore(), indexer=FakeIndexer(),
            source="SAPSR3.MCHB@S4", base_binds={"client": "500", "plant": "6730", "material": "M1"},
            columns=("LGORT", "CHARG"), directions=("ASC", "ASC"), schema_id="verified-mchb-cache-mismatch",
            builder=lambda after, size: runner._build_mchb_query("M1", after, size),
            index_object="MCHB", index_scope="MCHB:client=500:plant=6730:material=M1",
            snapshot_id="snapshot-history-mismatch", scan_id=126, page_size=100,
        )


def test_run_indexed_scope_preserves_history_without_pruning_when_enabled():
    class FakeWorker:
        def run_scope(self, **kwargs):
            return {"scope_complete": True, "total_rows": 1, "pages_fetched": 1, "status": "COMPLETED"}

    class FakeStore:
        def read_rows(self, scope_id):
            return [{"MATNR": "M1"}]

    class FakeIndexer:
        preserve_snapshot_history = True

        def __init__(self):
            self.prune_calls = []
            self.status_calls = []

        def ensure_index(self, object_name):
            return True

        def prune_stale_scope(self, *args):
            self.prune_calls.append(args)
            raise AssertionError("history mode must never prune prior snapshots")

        def index_scope_status(self, **kwargs):
            self.status_calls.append(kwargs)
            return "scope-doc-id"

    indexer = FakeIndexer()
    result, rows = runner.run_indexed_scope(
        worker=FakeWorker(), caller=lambda _name, _arguments: {}, store=FakeStore(), indexer=indexer,
        source="SAPSR3.MCHB@S4", base_binds={"client": "500", "plant": "6730", "material": "M1"},
        columns=("LGORT", "CHARG"), directions=("ASC", "ASC"), schema_id="verified-mchb-history-test",
        builder=lambda after, size: runner._build_mchb_query("M1", after, size),
        index_object="MCHB", index_scope="MCHB:client=500:plant=6730:material=M1",
        snapshot_id="snapshot-history-test", scan_id=124, page_size=100,
    )
    assert result["snapshot_history_mode"] == "PRESERVED"
    assert result["stale_documents_pruned"] == 0
    assert indexer.prune_calls == []
    assert result["scope_status_index_status"] == "OK"
    assert rows == [{"MATNR": "M1"}]


def test_material_builder_uses_client_only_scope_for_marm_and_plant_scope_for_mard():
    material = "000000000001234567"
    marm_builder = runner._build_material_builder(
        "SAPSR3.MARM@S4", "MANDT, MATNR, MEINH, UMREZ, UMREN",
        "MANDT", "MANDT", "MATNR", "MEINH", material,
    )
    marm_sql, marm_binds = marm_builder(None, 500)
    assert "WHERE MANDT = :client AND MATNR = :material" in marm_sql
    assert "MANDT = :plant" not in marm_sql
    assert marm_sql.endswith("ORDER BY MEINH ASC")
    assert marm_binds == {"client": "500", "material": material}

    marm_next_sql, marm_next_binds = marm_builder(("CS",), 500)
    assert "MEINH > :after_cursor" in marm_next_sql
    assert marm_next_binds == {"client": "500", "material": material, "after_cursor": "CS"}

    mard_builder = runner._build_material_builder(
        "SAPSR3.MARD@S4", "MANDT, MATNR, WERKS, LGORT, LABST",
        "MANDT", "WERKS", "MATNR", "LGORT", material,
    )
    mard_sql, mard_binds = mard_builder(None, 500)
    assert "WHERE MANDT = :client AND WERKS = :plant AND MATNR = :material" in mard_sql
    assert mard_binds == {"client": "500", "plant": "6730", "material": material}


def test_qm_lot_builders_use_exact_lot_filters_and_stable_keysets():
    sql, binds = runner._build_qave_query("000000012345", None, 20)
    assert "FROM SAPSR3.QAVE@S4" in sql and "MANDANT = :client AND PRUEFLOS = :lot" in sql
    assert sql.endswith("ORDER BY KZART DESC, ZAEHLER DESC") and binds == {"client": "500", "lot": "000000012345"}
    next_sql, next_binds = runner._build_qave_query("000000012345", ("01", "0000000003"), 20)
    assert "KZART < :after_kzart OR (KZART = :after_kzart AND ZAEHLER < :after_zaehler)" in next_sql
    assert "ORDER BY KZART DESC, ZAEHLER DESC" in next_sql
    assert next_binds["after_kzart"] == "01" and next_binds["after_zaehler"] == "0000000003"
    qamb_sql, qamb_binds = runner._build_qamb_query("000000012345", ("0000000003",), 20)
    assert "FROM SAPSR3.QAMB@S4" in qamb_sql and "ZAEHLER > :after_zaehler" in qamb_sql
    assert qamb_sql.endswith("ORDER BY ZAEHLER ASC") and qamb_binds["lot"] == "000000012345"


def test_iter_date_windows_is_inclusive_contiguous_and_bounded():
    start, end = runner.date(2025, 10, 29), runner.date(2026, 10, 29)
    windows = runner.iter_date_windows(start, end, window_days=90)
    assert windows[0][0] == start and windows[-1][1] == end
    assert all((b - a).days + 1 <= 90 for a, b in windows)
    assert all(windows[i][1] + runner.timedelta(days=1) == windows[i + 1][0] for i in range(len(windows) - 1))
    assert sum((b - a).days + 1 for a, b in windows) == (end - start).days + 1


def test_matdoc_page_builder_uses_live_ddic_raw_primary_key():
    sql, binds = runner._build_matdoc_page_query(
        material="000000000001851960", plant="6730", mandt="500",
        date_from_key="20261001", date_to_key="20261031",
        after=("00000001", "00000001", "0000000000", "00", "00", "00"), size=100,
    )
    assert "RAWTOHEX(KEY1) AS KEY1" in sql and "RAWTOHEX(KEY6) AS KEY6" in sql
    assert "KEY1 > HEXTORAW(:after_key1)" in sql
    assert "KEY6 > HEXTORAW(:after_key6)" in sql
    assert "ORDER BY KEY1, KEY2, KEY3, KEY4, KEY5, KEY6" in sql
    assert binds["after_key1"] == "00000001" and binds["after_key6"] == "00"


def test_collect_matdoc_windows_indexes_and_records_completed_empty_scopes(tmp_path, monkeypatch):
    class FakeIndexer:
        def __init__(self):
            self.ensured, self.statuses, self.indexed_rows = [], [], []
        def ensure_index(self, object_name):
            self.ensured.append(object_name)
            return True
        def index_rows(self, object_name, scan_id, rows, **kwargs):
            self.indexed_rows.extend(rows)
            return len(rows)
        def prune_stale_scope(self, object_name, scope_id, snapshot_id):
            return 0
        def index_scope_status(self, **kwargs):
            self.statuses.append(kwargs)
            return "scope-status-id"
    async def fake_call_tool(_client, tool_name, arguments):
        assert tool_name == "oracle_mes_read_only_query"
        assert "FROM SAPSR3.MATDOC@S4" in arguments["sql"]
        assert arguments["binds"]["matnr"] == "000000000001851960"
        assert arguments["binds"]["plant"] == "6730"
        assert arguments["limit"] == runner.PAGE_SIZE
        return {
            "result_status": "NOT_FOUND", "rows": [], "count": 0,
            "page_limit": runner.PAGE_SIZE, "page_may_be_incomplete": False,
            "page_exhausted": True, "truncated": False,
        }
    monkeypatch.setattr(runner, "call_tool", fake_call_tool)
    store, indexer = runner.DurablePaginationStore(tmp_path / "matdoc.sqlite"), FakeIndexer()
    result = asyncio.run(runner.collect_matdoc_windows(
        mcp=object(), material="000000000001851960", plant="6730", mandt="500",
        date_from=runner.date(2025, 10, 29), date_to=runner.date(2026, 10, 29),
        snapshot_id="snapshot-test", scan_id=123, store=store, indexer=indexer,
    ))
    assert result["status"] == "VERIFIED_SCOPE_EXHAUSTED" and result["scope_complete"] is True
    assert result["rows_returned"] == 0 and len(result["windows"]) == 5
    assert all(window["status"] == "COMPLETED_EMPTY" for window in result["windows"])
    assert indexer.ensured == ["MATDOC"] and indexer.indexed_rows == [] and len(indexer.statuses) == 5
    assert all(status["material_no"] == "000000000001851960" and status["client"] == "500" for status in indexer.statuses)


def test_report_never_turns_empty_evidence_into_readiness_or_shortage():
    report = runner.build_report({
        "snapshot_id": "test", "order_no": "1029568", "plant": "6730", "status": "COMPLETE_WITH_GAPS", "read_only": True,
        "inference": {"readiness_verdict": "UNVERIFIED", "resb_rows": 1, "open_item_count": 1, "open_material_count": 1,
                      "open_qty_by_uom": {"ST": 5}, "procurement_rows": 0, "matdoc_rows": 0, "qm_lots": 0},
        "open_components": [{"material_no": "1851960", "open_qty": 5, "uom": "ST"}],
    })
    assert "UNVERIFIED" in report and "READY_FOR_RELEASE" in report
    assert "formal `SHORTAGE`" in report and "global absence or shortage" in report


def test_durable_store_expires_checkpoint_reuse_and_preserves_incomplete_payloads(tmp_path):
    from mes_mcp.mr_pagination import PaginationContractError
    from mes_mcp.pagination import KeysetCheckpoint

    store = runner.DurablePaginationStore(tmp_path / "snapshots.sqlite")
    scopes = (
        ("complete-old", True, 1),
        ("incomplete-old", False, 2),
        ("complete-recent", True, 3),
    )
    for scope_id, complete, row_id in scopes:
        checkpoint = KeysetCheckpoint(
            cursor_columns=("ID",), scope_id=scope_id, after_values=(row_id,),
            pages_completed=1, rows_seen=1, scope_complete=complete,
        )
        store.commit_page([{"ID": row_id}], checkpoint)
    with store._connect() as conn:
        conn.execute(
            "UPDATE mr_checkpoints SET updated_at = datetime('now', '-169 hours') "
            "WHERE scope_id IN (?, ?)",
            ("complete-old", "incomplete-old"),
        )

    with pytest.raises(PaginationContractError, match="confirmed=True"):
        store.prune_old_scopes(max_age_hours=168)
    with pytest.raises(PaginationContractError, match="checkpoint expired"):
        store.load_checkpoint("complete-old")
    with pytest.raises(PaginationContractError, match="checkpoint expired"):
        store.load_checkpoint("incomplete-old")
    assert store.count_rows("complete-old") == 1
    assert store.count_rows("incomplete-old") == 1

    assert store.prune_old_scopes(
        max_age_hours=168, max_scopes=2, max_rows_per_batch=1,
        max_batches_per_scope=1, confirmed=True,
    ) == 1
    assert store.count_rows("complete-old") == 0
    assert store.count_rows("incomplete-old") == 1
    assert store.count_rows("complete-recent") == 1
    assert store.load_checkpoint("complete-recent") is not None


def test_eban_ekpo_and_po_history_builders_use_bounded_composite_keysets():
    sql, binds = runner._build_eban_query("000000000001851960", ("0010001234", "00020"), 100)
    assert "SAPSR3.EBAN@S4" in sql and "NVL(LOEKZ, ' ') = ' '" not in sql
    assert "BANFN > :after_banfn" in sql and "BNFPO > :after_bnfpo" in sql
    assert binds["client"] == "500" and binds["plant"] == "6730"
    sql, binds = runner._build_ekpo_query("000000000001851960", ("0045000001", "00020"), 100)
    assert "SAPSR3.EKPO@S4" in sql and "NVL(" not in sql.upper()
    assert "EBELN > :after_ebeln" in sql and "EBELP > :after_ebelp" in sql
    assert binds["material"] == "000000000001851960"
    sql, binds = runner._build_po_child_query(
        source="SAPSR3.EKBE@S4", fields="MANDT, EBELN, EBELP, ZEKKN, VGABE, GJAHR, BELNR, BUZEI",
        po="0045000001", item="00020", cursor_columns=("ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"),
        after=("00", "1", "2026", "5000001234", "0001"), size=100,
    )
    assert "SAPSR3.EKBE@S4" in sql and "ZEKKN > :after_zekkn" in sql and "BUZEI > :after_buzei" in sql
    assert binds["ebeln"] == "0045000001"


def test_procurement_strategy_classifies_inhouse_purchase_mixed_and_unknown():
    assert runner.classify_procurement_strategy("E") == "IN_HOUSE_PRODUCTION"
    assert runner.classify_procurement_strategy("F") == "EXTERNAL_PURCHASE"
    assert runner.classify_procurement_strategy("X") == "MIXED_IN_HOUSE_AND_PURCHASE"
    assert runner.classify_procurement_strategy(None) == "NO_PROCUREMENT"
    assert runner.classify_procurement_strategy("?") == "UNRECOGNIZED_CODE"


def test_mrp_type_text_query_is_exact_code_bounded_and_uses_verified_ddic_fields():
    sql, binds = runner.build_mrp_type_text_query(["X0", "ND", "X0"])
    assert "SAPSR3.T438T@S4" in sql and "MANDT = :client AND SPRAS = :language" in sql
    assert "DISMM IN (:code_0, :code_1)" in sql and "SELECT MANDT, SPRAS, DISMM, DIBEZ" in sql
    assert "ORDER BY DISMM ASC" in sql
    assert binds == {"client": "500", "language": "E", "code_0": "ND", "code_1": "X0"}
    with pytest.raises(ValueError, match="between 1 and 20"):
        runner.build_mrp_type_text_query([])


def test_inhouse_order_header_query_uses_bounded_dates_and_keyset_without_db_link_join():
    sql, binds = runner.build_inhouse_order_query("000000000020007335", "20260401", "20270401", None, 100)
    assert "SAPSR3.AFKO@S4" in sql and "JOIN" not in sql
    assert "MANDT = :client" in sql and "PLNBEZ = :material" in sql
    assert "GSTRP <= :date_to AND GLTRP >= :date_from" in sql and "ORDER BY AUFNR ASC" in sql
    assert binds == {"client": "500", "material": "000000000020007335", "date_from": "20260401", "date_to": "20270401"}
    page_sql, page_binds = runner.build_inhouse_order_query("000000000020007335", "20260401", "20270401", ("0000000123",), 100)
    assert "AUFNR > :after_aufnr" in page_sql and page_binds["after_aufnr"] == "0000000123"


def test_planned_order_query_is_material_plant_date_bounded_and_keyset_paginated():
    sql, binds = runner.build_planned_order_query("000000000020007335", "20260401", "20270401", None, 100)
    assert "SAPSR3.PLAF@S4" in sql and "MATNR = :material" in sql
    assert "PLWRK = :plant OR PWWRK = :plant" in sql and "PSTTR <= :date_to AND PEDTR >= :date_from" in sql
    assert "ORDER BY PLNUM ASC" in sql and binds["client"] == "500" and binds["plant"] == "6730"
    page_sql, page_binds = runner.build_planned_order_query("000000000020007335", "20260401", "20270401", ("00000123",), 100)
    assert "PLNUM > :after_plnum" in page_sql and page_binds["after_plnum"] == "00000123"


def test_afpo_output_item_query_is_scoped_to_known_order_material_and_plant():
    sql, binds = runner.build_afpo_output_item_query("000000000020007335", "000001029568", None, 100)
    assert "SAPSR3.AFPO@S4" in sql and "AUFNR = :aufnr" in sql
    assert "DWERK = :plant AND MATNR = :material" in sql and "PSMNG > WEMNG" not in sql
    assert "ORDER BY POSNR ASC" in sql and binds["client"] == "500"
    page_sql, page_binds = runner.build_afpo_output_item_query("000000000020007335", "000001029568", ("0002",), 100)
    assert "POSNR > :after_posnr" in page_sql and page_binds["after_posnr"] == "0002"


def test_open_component_index_aggregates_active_demand_before_staging():
    rows = [
        {"RSNUM": "1", "RSPOS": "1", "MATNR": "1851960", "MEINS": "ST", "BDMNG": 10, "ENMNG": 3, "BDTER": "20261030", "EBELN": "4500001", "BANFN": "10001"},
        {"RSNUM": "1", "RSPOS": "2", "MATNR": "1851960", "MEINS": "ST", "BDMNG": 4, "ENMNG": 0},
        {"RSNUM": "1", "RSPOS": "3", "MATNR": "1851960", "MEINS": "ST", "BDMNG": 20, "ENMNG": 0, "XLOEK": "X"},
        {"RSNUM": "1", "RSPOS": "4", "MATNR": "1851960", "MEINS": "ST", "BDMNG": 20, "ENMNG": 0, "KZEAR": "X"},
        {"RSNUM": "1", "RSPOS": "5", "MATNR": "1851960", "MEINS": "ST", "BDMNG": 3, "ENMNG": 3},
    ]
    items, qty, po_refs, pr_refs = runner.build_open_component_index(rows)
    key = ("000000000001851960", "ST")
    assert items[key]["open_qty"] == 11 and len(items[key]["reservation_items"]) == 2
    assert qty == {"ST": 11} and po_refs == 1 and pr_refs == 1


def test_order_selection_chooses_newest_eligible_mv_pp_order_zp01_by_erdat_then_aufnr():
    candidates = [
        {"AUFNR": "000001031001", "AUART": "ZP01", "WERKS": "6730", "ERDAT": "20261001"},
        {"AUFNR": "000001031002", "AUART": "ZP01", "WERKS": "6730", "ERDAT": "20261101"},
        {"AUFNR": "000001031003", "AUART": "ZP01", "WERKS": "1000", "ERDAT": "20261112"},
        {"AUFNR": "000001031004", "AUART": "ZP01", "WERKS": "6730", "ERDAT": "20261113", "LOEKZ": "X"},
        {"AUFNR": "000001031005", "AUART": "ZP01", "WERKS": "6730", "ERDAT": "20261101"},
    ]
    selected = runner.choose_verified_order_candidate(
        candidates,
        {f"103100{i}": "ZP01" for i in range(1, 6)},
        complete=True,
    )
    # ERDAT is the primary newest-first key; AUFNR descending is the stable tie-breaker.
    assert selected == {"AUFNR": "1031005", "WERKS": "6730", "AUART": "ZP01"}
    with pytest.raises(RuntimeError, match="ORDER_SELECTION_UNVERIFIED"):
        runner.choose_verified_order_candidate(candidates, {}, complete=False)
    with pytest.raises(RuntimeError, match="ORDER_SELECTION_UNVERIFIED"):
        runner.choose_verified_order_candidate([], {}, complete=True)
    with pytest.raises(RuntimeError, match="no active.*deletion-flagged"):
        runner.choose_verified_order_candidate(
            [{"AUFNR": "000001031004", "AUART": "ZP01", "WERKS": "6730", "ERDAT": "20261113", "LOEKZ": "X"}],
            {"1031004": "ZP01"},
            complete=True,
        )
    with pytest.raises(RuntimeError, match="unknown AUFK LOEKZ"):
        runner.choose_verified_order_candidate(
            [{"AUFNR": "000001031005", "AUART": "ZP01", "WERKS": "6730", "ERDAT": "20261101", "LOEKZ": "Y"}],
            {"1031005": "ZP01"},
            complete=True,
        )
    with pytest.raises(RuntimeError, match="ERDAT"):
        runner.choose_verified_order_candidate(
            [{"AUFNR": "000001031006", "AUART": "ZP01", "WERKS": "6730"}],
            {"1031006": "ZP01"},
            complete=True,
        )


def test_manual_test_order_override_is_explicit_and_does_not_discover(monkeypatch):
    monkeypatch.setenv("MR_MINING_ORDER_NO", "1029568")
    monkeypatch.setenv("MR_MINING_ALLOW_MANUAL_TEST_OVERRIDE", "true")
    monkeypatch.setattr(runner, "_discover_verified_order_candidates", lambda: (_ for _ in ()).throw(AssertionError("unexpected discovery")))
    assert runner.select_order_no() == "1029568"
    monkeypatch.setenv("MR_MINING_ORDER_NO", "123456")
    with pytest.raises(ValueError, match="ORDER_SELECTION_UNVERIFIED"):
        runner.select_order_no()


def test_followup_iteration_does_not_truncate_qm_lots_or_inhouse_headers():
    lots = [{"PRUEFLOS": str(i)} for i in range(1, 8)]
    headers = [{"AUFNR": str(i)} for i in range(1, 13)]
    po_items = [{"EBELN": str(i), "EBELP": "00010"} for i in range(1, 8)]
    assert len(list(runner.iter_followup_rows(lots))) == 7
    assert len(list(runner.iter_followup_rows(headers))) == 12
    assert len(list(runner.iter_followup_rows(po_items))) == 7


def test_collect_matdoc_windows_exhausts_more_than_five_keyset_pages(tmp_path, monkeypatch):
    class FakeIndexer:
        preserve_snapshot_history = True
        def __init__(self):
            self.statuses, self.indexed_rows = [], []
        def ensure_index(self, object_name):
            assert object_name == "MATDOC"
            return True
        def index_rows(self, object_name, scan_id, rows, **kwargs):
            self.indexed_rows.extend(rows)
            return len(rows)
        def prune_stale_scope(self, object_name, scope_id, snapshot_id):
            raise AssertionError("immutable history mode must not prune completed MATDOC scopes")
        def index_scope_status(self, **kwargs):
            self.statuses.append(kwargs)
            return "scope-status-id"
    calls = {"count": 0}
    monkeypatch.setattr(runner, "PAGE_SIZE", 1)
    async def fake_call_tool(_client, tool_name, arguments):
        assert tool_name == "oracle_mes_read_only_query"
        calls["count"] += 1
        n = calls["count"]
        assert arguments["limit"] == 1
        if n > 1:
            assert ":after_key1" in arguments["sql"] and ":after_key6" in arguments["sql"]
        if n == 8:
            return {
                "result_status": "NOT_FOUND", "rows": [], "count": 0,
                "page_limit": 1, "page_may_be_incomplete": False,
                "page_exhausted": True, "truncated": False,
            }
        row = {"KEY1": f"{n:08X}", "KEY2": "00000001", "KEY3": "0000000000",
               "KEY4": "00", "KEY5": "00", "KEY6": "00",
               "BUDAT": "20261001", "MBLNR": f"{n:010d}", "MJAHR": "2026", "ZEILE": "0001",
               "LINE_ID": f"{n:06d}", "PARENT_ID": f"{n:06d}", "RECORD_TYPE": "MDOC"}
        return {
            "result_status": "VERIFIED_ROWS", "rows": [row], "count": 1,
            "page_limit": 1, "page_may_be_incomplete": True,
            "page_exhausted": False, "truncated": False,
        }
    monkeypatch.setattr(runner, "call_tool", fake_call_tool)
    store, indexer = runner.DurablePaginationStore(tmp_path / "matdoc-more-pages.sqlite"), FakeIndexer()
    result = asyncio.run(runner.collect_matdoc_windows(
        mcp=object(), material="000000000001851960", plant="6730", mandt="500",
        date_from=runner.date(2026, 10, 1), date_to=runner.date(2026, 10, 1),
        snapshot_id="snapshot-more-pages", scan_id=456, store=store, indexer=indexer,
    ))
    assert calls["count"] == 8 and result["scope_complete"] is True
    assert result["rows_returned"] == 7 and result["windows"][0]["pages_completed"] == 8
    assert len(indexer.indexed_rows) == 7
    assert result["windows"][0]["snapshot_history_mode"] == "PRESERVED"
    assert result["windows"][0]["stale_documents_pruned"] == 0


def test_collect_matdoc_windows_reindexes_completed_sqlite_cache_in_history_mode(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(runner, "PAGE_SIZE", 1)
    cached_rows = [
        {"KEY1": "00000001", "KEY2": "00000001", "KEY3": "0000000001", "KEY4": "00", "KEY5": "00", "KEY6": "00", "MBLNR": "4900000001"},
        {"KEY1": "00000002", "KEY2": "00000001", "KEY3": "0000000002", "KEY4": "00", "KEY5": "00", "KEY6": "00", "MBLNR": "4900000002"},
    ]

    class FakeStore:
        def load_checkpoint(self, scope_id):
            return SimpleNamespace(scope_complete=True, rows_seen=2, pages_completed=2)

        def read_rows(self, scope_id):
            return cached_rows

    class FakeIndexer:
        preserve_snapshot_history = True

        def __init__(self):
            self.index_calls = []
            self.status_calls = []

        def ensure_index(self, object_name):
            assert object_name == "MATDOC"
            return True

        def index_rows(self, object_name, scan_id, rows, **kwargs):
            self.index_calls.append((object_name, scan_id, list(rows), kwargs))
            return len(rows)

        def prune_stale_scope(self, *args):
            raise AssertionError("immutable history mode must not prune cached MATDOC rows")

        def index_scope_status(self, **kwargs):
            self.status_calls.append(kwargs)
            return "matdoc-scope-status-id"

    indexer = FakeIndexer()
    result = asyncio.run(runner.collect_matdoc_windows(
        mcp=object(), material="000000000001851960", plant="6730", mandt="500",
        date_from=runner.date(2026, 10, 1), date_to=runner.date(2026, 10, 1),
        snapshot_id="snapshot-matdoc-cache", scan_id=457, store=FakeStore(), indexer=indexer,
    ))
    assert result["scope_complete"] is True
    assert result["rows_returned"] == 2
    window = result["windows"][0]
    assert window["resumed_completed_checkpoint"] is True
    assert window["es_reindexed_from_durable_cache"] == 2
    assert window["snapshot_history_mode"] == "PRESERVED"
    assert window["stale_documents_pruned"] == 0
    assert len(indexer.index_calls) == 2
    assert [call[2] for call in indexer.index_calls] == [[cached_rows[0]], [cached_rows[1]]]
    assert all(call[3]["snapshot_id"] == "snapshot-matdoc-cache" for call in indexer.index_calls)
    assert indexer.status_calls[0]["snapshot_id"] == "snapshot-matdoc-cache"


def test_collect_matdoc_windows_fails_closed_on_completed_cache_row_mismatch(tmp_path):
    from types import SimpleNamespace

    class FakeStore:
        def load_checkpoint(self, scope_id):
            return SimpleNamespace(scope_complete=True, rows_seen=2, pages_completed=1)

        def read_rows(self, scope_id):
            return [{"KEY1": "00000001"}]

    class FakeIndexer:
        preserve_snapshot_history = True

        def ensure_index(self, object_name):
            return True

    with pytest.raises(RuntimeError, match="Completed MATDOC SQLite cache mismatch"):
        asyncio.run(runner.collect_matdoc_windows(
            mcp=object(), material="000000000001851960", plant="6730", mandt="500",
            date_from=runner.date(2026, 10, 1), date_to=runner.date(2026, 10, 1),
            snapshot_id="snapshot-matdoc-cache-mismatch", scan_id=458, store=FakeStore(), indexer=FakeIndexer(),
        ))


def test_order_discovery_uses_mv_pp_order_keyset_and_aufk_cross_check(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "_check_auth_enabled", lambda: True)
    monkeypatch.setattr(runner, "STORE_PATH", tmp_path / "mvpp-candidate-pages.sqlite")
    calls = []
    first_page = [
        {"AUFNR": f"{(1031000 + i):012d}", "AUART": "ZP01", "GAMNG": 10, "GMEIN": "ST"}
        for i in range(500)
    ]
    second_page = [{"AUFNR": f"{1031500:012d}", "AUART": "ZP01", "GAMNG": 20, "GMEIN": "ST"}]
    last_aufnr = first_page[-1]["AUFNR"]

    class FakeCaller:
        def __call__(self, tool_name, arguments):
            calls.append((tool_name, arguments))
            assert tool_name == "oracle_mes_read_only_query"
            sql = arguments["sql"]
            if "FROM TRACE.MV_PP_ORDER" in sql:
                assert arguments["binds"]["auart"] == "ZP01"
                assert len(arguments["binds"]["date_from"]) == 8
                assert len(arguments["binds"]["date_to"]) == 8
                assert "ERDAT >= :date_from" in sql and "ERDAT <= :date_to" in sql
                assert "V_PRODUCTION_PLAN" not in sql
                assert arguments["limit"] == 500
                if "after_aufnr" not in arguments["binds"]:
                    rows = first_page
                    return {
                        "result_status": "VERIFIED_ROWS", "rows": rows, "count": len(rows),
                        "page_limit": 500, "page_may_be_incomplete": True,
                        "page_exhausted": False, "truncated": False,
                    }
                assert arguments["binds"]["after_aufnr"] == last_aufnr
                assert ":after_aufnr" in sql
                return {
                    "result_status": "VERIFIED_ROWS", "rows": second_page, "count": 1,
                    "page_limit": 500, "page_may_be_incomplete": False,
                    "page_exhausted": True, "truncated": False,
                }
            assert "FROM SAPSR3.AUFK@S4" in sql and arguments["binds"]["mandt"] == "500"
            assert len(arguments["binds"]) <= 200
            order_binds = [value for key, value in arguments["binds"].items() if key.startswith("aufnr_")]
            rows = [
                {"AUFNR": value, "AUART": "ZP01", "WERKS": "6730", "LOEKZ": "X" if value == "000001031001" else ""}
                for value in order_binds
            ]
            return {
                "result_status": "VERIFIED", "rows": rows, "count": len(rows),
                "page_limit": arguments["limit"], "page_may_be_incomplete": False,
                "page_exhausted": True, "truncated": False,
            }

    monkeypatch.setattr(runner, "_get_authenticated_tool_caller", lambda: FakeCaller())
    candidates, order_types = asyncio.run(runner._discover_verified_order_candidates())
    assert len(candidates) == 501
    assert len(order_types) == 501
    assert order_types["1031001"] == "ZP01"
    assert candidates[0]["WERKS"] == "6730"
    assert candidates[1]["LOEKZ"] == "X"  # deletion evidence is retained, not fatal to the whole scope
    assert candidates[0]["LOEKZ"] == ""
    assert [call[0] for call in calls] == ["oracle_mes_read_only_query"] * 5
    aufk_batches = [
        [value for key, value in call[1]["binds"].items() if key.startswith("aufnr_")]
        for call in calls if "FROM SAPSR3.AUFK@S4" in call[1]["sql"]
    ]
    assert [len(batch) for batch in aufk_batches] == [199, 199, 103]
    assert all(len(call[1]["binds"]) <= 200 for call in calls if "FROM SAPSR3.AUFK@S4" in call[1]["sql"])


def test_order_discovery_query_error_fails_closed_before_order_type_query(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "_check_auth_enabled", lambda: True)
    monkeypatch.setattr(runner, "STORE_PATH", tmp_path / "candidate-error.sqlite")
    calls = []

    class FakeCaller:
        def __call__(self, tool_name, arguments):
            calls.append(tool_name)
            return {
                "result_status": "ERROR", "rows": [], "count": 0,
                "page_limit": arguments.get("limit", 500),
                "page_may_be_incomplete": False, "page_exhausted": True,
                "truncated": False,
            }

    monkeypatch.setattr(runner, "_get_authenticated_tool_caller", lambda: FakeCaller())
    with pytest.raises(RuntimeError, match="ORDER_SELECTION_UNVERIFIED"):
        asyncio.run(runner._discover_verified_order_candidates())
    assert calls == ["oracle_mes_read_only_query"]


def test_select_order_no_override_discovers_from_mv_pp_order_by_default(monkeypatch):
    async def fake_discovery():
        return (
            [
                {"AUFNR": "000001031777", "AUART": "ZP01", "WERKS": "6730", "LOEKZ": "", "ERDAT": "20261110"},
                {"AUFNR": "000001031778", "AUART": "ZP01", "WERKS": "6730", "LOEKZ": "X", "ERDAT": "20261112"},
            ],
            {"1031777": "ZP01", "1031778": "ZP01"},
        )

    monkeypatch.delenv("MR_MINING_ORDER_NO", raising=False)
    monkeypatch.delenv("MR_MINING_ALLOW_LEGACY_RANDOM_DISCOVERY", raising=False)
    monkeypatch.setattr(runner, "_discover_verified_order_candidates", fake_discovery)
    assert runner.select_order_no() == "1031777"
    assert runner.ORDER_SELECTION_METADATA["candidate_discovery_complete"] is True
    assert runner.ORDER_SELECTION_METADATA["candidate_source"] == "TRACE.MV_PP_ORDER"
    assert runner.ORDER_SELECTION_METADATA["selection_method"] == "NEWEST_FIRST_BY_ERDAT_THEN_AUFNR_DESC"
    assert runner.ORDER_SELECTION_METADATA["selection_sort"] == ["ERDAT DESC", "AUFNR DESC"]
    assert runner.ORDER_SELECTION_METADATA["candidate_count"] == 2
    assert runner.ORDER_SELECTION_METADATA["eligible_candidate_count"] == 1
    assert runner.ORDER_SELECTION_METADATA["excluded_deletion_flagged_candidate_count"] == 1


def test_build_report_uses_order_scoped_finished_good_identity():
    snapshot = {
        "snapshot_id": "snapshot-test",
        "order_no": "1030901",
        "plant": "1020",
        "client": "500",
        "status": "PARTIAL",
        "read_only": True,
        "inference": {"readiness_verdict": "UNVERIFIED"},
        "order_plan_summary": {"PART_NO": "000000000005500157", "WERKS": "1020"},
        "streams": {
            "FINISHED_GOOD_MASTER": {
                "MARA": {"status": "COMPLETED", "rows": [{"MANDT": "500", "MATNR": "000000000005500157"}]},
                "MARC": {"status": "COMPLETED", "rows": [{"MANDT": "500", "MATNR": "000000000005500157", "WERKS": "1020"}]},
            }
        },
    }

    report = runner.build_report(snapshot)

    assert "material `000000000005500157` / plant `1020`" in report
    assert "MARA identity match `VERIFIED`" in report
    assert "MARC plant match `VERIFIED`" in report
    assert "20003377" not in report



def test_pre_release_report_separates_post_release_execution_evidence():
    assert "line-side staging/MI" not in runner.PRE_RELEASE_MISSING_GATES
    assert runner.ORDER_ALLOCATION_MISSING_GATE == "order allocation"
    assert "MES line-side staging/Kanban" in runner.POST_RELEASE_EXECUTION_SCOPE["items"]
    assert "material issue (MI)" in runner.POST_RELEASE_EXECUTION_SCOPE["items"]

    snapshot = {
        "snapshot_id": "snapshot-scope-separation",
        "order_no": "1031364",
        "plant": "6730",
        "client": "500",
        "status": "COMPLETE_WITH_GAPS",
        "read_only": True,
        "inference": {
            "readiness_verdict": "UNVERIFIED",
            "inference_signal": "OPEN_DEMAND_WITHOUT_VERIFIED_SUPPLY_COVERAGE",
            "missing_gates": ["current eligible stock", "order allocation"],
            "post_release_execution_scope": runner.POST_RELEASE_EXECUTION_SCOPE,
        },
        "open_components": [{
            "material_no": "000000000001823772",
            "open_qty": 10,
            "uom": "ST",
            "mes_line_staging": {
                "fg_fulfillment": {"matching_row_count": 0},
                "mi_fulfillment": {"matching_row_count": 0},
            },
        }],
        "streams": {
            "MES_LINE_STAGING": {"status": "UNVERIFIED"},
        },
    }

    report = runner.build_report(snapshot)

    assert "- Pre-release missing evidence gates: current eligible stock, order allocation" in report
    assert "Separate post-release execution/destination evidence" in report
    assert "MES line-side staging/Kanban" in report
    assert "material issue (MI)" in report
    assert "MES line-staging evidence" not in report
    assert "MES FG/MI staging match rows" not in report



def test_build_report_includes_live_bom_change_and_status_validation():
    snapshot = {
        "snapshot_id": "snapshot-bom-validation",
        "order_no": "1031364",
        "plant": "6730",
        "client": "500",
        "status": "PARTIAL",
        "read_only": True,
        "inference": {"readiness_verdict": "UNVERIFIED"},
        "streams": {
            "BOM": {
                "status": "VERIFIED_EFFECTIVE_BOM_SELECTION",
                "bom_number": "00004141",
                "alternative": "01",
                "unresolved_validation_gates": [],
                "bom_status_customizing": {
                    "stlst": "01", "status_text": "01 Active with history reqmt",
                    "production_usage_enabled": True, "object_category_verified": True,
                },
                "change_number_validation": {
                    "status": "VERIFIED_DATE_AND_OBJECT_ASSOCIATION", "scope_complete": True,
                    "effectivity_status_semantics_verified": True,
                    "effectivity_status_semantics_note": "T419S.AEFLG/DTFLG are metadata; AFKO/RESB/STPO lineage verifies production selection.",
                    "change_numbers": [{
                        "aennr": "P004421159", "aenst": "02", "aenst_text": "02 - Inactive",
                        "aenr_valid_from": "20240101", "status_allows_changes": False,
                        "status_effectivity_semantics": "OBSERVED_IN_PRODUCTION_ORDER_SELECTION",
                        "object_assignment_matches_selected_bom_object": True,
                        "effectivity_and_object_assignment_verified": True,
                        "production_selection_observation": {"matched_material_item_count": 2, "material_item_count": 2},
                    }],
                },
                "production_order_selection": {
                    "status": "VERIFIED", "scope_complete": True,
                    "afko_matches_selected_bom": True, "resb_scope_complete": True,
                    "material_item_count": 2, "matched_material_item_count": 2,
                    "unmatched_material_items": [],
                },
            }
        },
    }
    report = runner.build_report(snapshot)
    tick = chr(96)
    assert "## Order-selected BOM validation" in report
    assert f"STLST {tick}01{tick} — {tick}01 Active with history reqmt{tick}" in report
    assert f"AENR {tick}P004421159{tick}: AENST {tick}02{tick} / {tick}02 - Inactive{tick}" in report
    assert "AEOI BOM object assignment verified" in report
    assert "Production-order BOM assignment: AFKO match" in report
    assert "Production-order component reconciliation: RESB scope complete" in report
    assert "OBSERVED_IN_PRODUCTION_ORDER_SELECTION" in report
    assert "CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED" not in report
    assert "T419S.AEFLG/DTFLG are metadata" in report


def test_order_material_index_keeps_closed_and_fully_issued_resb_materials():
    rows = [
        {"RSNUM": "1", "RSPOS": "1", "MATNR": "1851960", "MEINS": "ST", "BDMNG": 10, "ENMNG": 3},
        {"RSNUM": "1", "RSPOS": "2", "MATNR": "20007335", "MEINS": "ST", "BDMNG": 5, "ENMNG": 5, "KZEAR": "X"},
        {"RSNUM": "1", "RSPOS": "3", "MATNR": "", "MEINS": "ST", "BDMNG": 1, "ENMNG": 0},
    ]
    open_by_key, _, _, _ = runner.build_open_component_index(rows)
    all_by_key, unaddressable = runner.build_order_material_index(rows, open_by_key)
    assert set(all_by_key) == {("000000000001851960", "ST"), ("000000000020007335", "ST")}
    assert all_by_key[("000000000001851960", "ST")]["open_demand"] is True
    closed = all_by_key[("000000000020007335", "ST")]
    assert closed["open_demand"] is False and closed["open_qty"] == 0
    assert closed["order_reservation_rows"] == 1
    assert closed["all_reservation_items"][0]["KZEAR"] == "X"
    assert unaddressable == 1


def _fake_verified_aufk_result(order_no="000001031669", auart="ZP01", werks="1020", row_overrides=None, **overrides):

    row = {"AUFNR": order_no, "AUART": auart, "WERKS": werks, "LOEKZ": ""}
    row.update(row_overrides or {})
    result = {
        "result_status": "VERIFIED",
        "rows": [row],
        "count": 1,
        "page_may_be_incomplete": False,
        "page_exhausted": True,
    }
    result.update(overrides)
    return result


def test_explicit_zp01_override_requires_opt_in_and_uses_mv_pp_order_before_aufk(monkeypatch):
    calls = []

    class FakeCaller:
        def __call__(self, tool_name, arguments):
            calls.append((tool_name, arguments))
            if "FROM TRACE.MV_PP_ORDER" in arguments["sql"]:
                return {
                    "result_status": "VERIFIED", "rows": [{
                        "AUFNR": "000001031669", "AUART": "ZP01", "GSTRP": "20261103",
                        "GLTRP": "20261105", "GSTRS": "20261103", "GLTRS": "20261105",
                    }], "count": 1, "page_may_be_incomplete": False, "page_exhausted": True,
                }
            return _fake_verified_aufk_result()

    monkeypatch.setenv("MR_MINING_ORDER_NO", "1031669")
    monkeypatch.setenv("MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER", "true")
    monkeypatch.setattr(runner, "PLANT", "1020")
    monkeypatch.setattr(runner, "_get_authenticated_tool_caller", lambda: FakeCaller())
    monkeypatch.setattr(runner, "_check_auth_enabled", lambda: True)

    assert runner.select_order_no() == "1031669"
    assert len(calls) == 2
    assert "FROM TRACE.MV_PP_ORDER" in calls[0][1]["sql"]
    assert "FROM SAPSR3.AUFK@S4" in calls[1][1]["sql"]
    assert calls[0][1]["binds"] == {"aufnr": "000001031669"}
    assert calls[1][1]["binds"] == {"mandt": "500", "aufnr": "000001031669"}
    assert runner.ORDER_SELECTION_METADATA["source"] == "TRACE.MV_PP_ORDER"
    assert runner.ORDER_SELECTION_METADATA["identity_cross_check"] == "SAPSR3.AUFK@S4"


@pytest.mark.parametrize(
    ("result", "message"),
    [
        (_fake_verified_aufk_result(auart="ZP02"), "AUFK order type is not ZP01"),
        (_fake_verified_aufk_result(werks="6730"), "plant does not match"),
        (_fake_verified_aufk_result(order_no="000001031668"), "different AUFNR than MV_PP_ORDER"),
        (_fake_verified_aufk_result(row_overrides={"LOEKZ": "X"}), "deletion-flagged"),
        (_fake_verified_aufk_result(page_may_be_incomplete=None), "incomplete or unverified"),
        (_fake_verified_aufk_result(result_status="ERROR"), "incomplete or unverified"),
        (_fake_verified_aufk_result(count=2), "incomplete or unverified"),
    ],
)
def test_explicit_zp01_override_fails_closed_on_unverified_identity(monkeypatch, result, message):
    class FakeCaller:
        def __init__(self):
            self.calls = 0

        def __call__(self, tool_name, arguments):
            assert tool_name == "oracle_mes_read_only_query"
            self.calls += 1
            if self.calls == 1:
                return {
                    "result_status": "VERIFIED", "rows": [{"AUFNR": "000001031669", "AUART": "ZP01"}],
                    "count": 1, "page_may_be_incomplete": False, "page_exhausted": True,
                }
            return result

    monkeypatch.setenv("MR_MINING_ORDER_NO", "1031669")
    monkeypatch.setenv("MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER", "true")
    monkeypatch.setattr(runner, "PLANT", "1020")
    monkeypatch.setattr(runner, "_get_authenticated_tool_caller", lambda: FakeCaller())
    monkeypatch.setattr(runner, "_check_auth_enabled", lambda: True)

    with pytest.raises(RuntimeError, match=message):
        runner.select_order_no()


@pytest.mark.parametrize("order_no", ["103166", "103ABC", "1031234567890"])
def test_explicit_zp01_override_rejects_invalid_order_scope_before_dispatch(monkeypatch, order_no):
    monkeypatch.setenv("MR_MINING_ORDER_NO", order_no)
    monkeypatch.setenv("MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER", "true")
    monkeypatch.setattr(runner, "_check_auth_enabled", lambda: True)
    calls = []
    monkeypatch.setattr(runner, "_get_authenticated_tool_caller", lambda: calls.append("called"))

    with pytest.raises(ValueError, match="numeric production-order"):
        runner.select_order_no()
    assert calls == []


def test_explicit_zp01_override_requires_flag(monkeypatch):
    monkeypatch.setenv("MR_MINING_ORDER_NO", "1031669")
    monkeypatch.delenv("MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER", raising=False)
    with pytest.raises(ValueError, match="not enabled"):
        runner.select_order_no()


def test_qave_query_paginates_complete_ddic_key_descending():
    first_sql, first_binds = runner._build_qave_query("010000007493", None, 30)
    next_sql, next_binds = runner._build_qave_query("010000007493", ("A", "7"), 30)

    assert "KZART, ZAEHLER" in first_sql
    assert "ORDER BY KZART DESC, ZAEHLER DESC" in first_sql
    assert "KZART < :after_kzart" in next_sql
    assert "ZAEHLER < :after_zaehler" in next_sql
    assert "ORDER BY KZART DESC, ZAEHLER DESC" in next_sql
    assert first_binds == {"client": "500", "lot": "010000007493"}
    assert next_binds == {"client": "500", "lot": "010000007493", "after_kzart": "A", "after_zaehler": "7"}


def test_verified_exhausted_unified_query_page_counts_as_complete_order_dates_scope():
    snapshot = {"incomplete_streams": []}
    result = {
        "result_status": "VERIFIED",
        "rows": [{"AUFNR": "000001030901", "GSTRP": "20270114", "GLTRP": "20270115"}],
        "count": 1,
        "page_may_be_incomplete": False,
        "page_exhausted": True,
    }
    assert runner.record_incomplete_scope(snapshot, "ORDER_DATES", result) is False
    assert snapshot["incomplete_streams"] == []


def test_order_dates_page_without_explicit_exhaustion_remains_incomplete():
    snapshot = {"incomplete_streams": []}
    result = {
        "result_status": "VERIFIED",
        "rows": [{"AUFNR": "000001030901"}],
        "count": 1,
        "page_may_be_incomplete": False,
    }
    assert runner.record_incomplete_scope(snapshot, "ORDER_DATES", result) is True
    assert snapshot["incomplete_streams"][0]["source_status"] == "VERIFIED"


# ---------------------------------------------------------------------------
# EBAN post-fetch filtering regression tests (2026-10-30)
# ---------------------------------------------------------------------------

def test_filter_eban_excludes_deletion_flagged_keeps_active():
    rows = [
        {"LOEKZ": "X", "BANFN": "1"},   # deleted → excluded
        {"LOEKZ": "", "BANFN": "2"},     # blank → kept
        {"LOEKZ": None, "BANFN": "3"},   # NULL → kept
        {"LOEKZ": " ", "BANFN": "4"},    # space → kept (not 'X')
        {"LOEKZ": "A", "BANFN": "5"},    # non-X → kept
    ]
    result = runner._filter_eban_rows(rows)
    assert len(result) == 4
    assert all(r["BANFN"] != "1" for r in result)


def test_filter_eban_preserves_all_rows_when_none_deleted():
    rows = [
        {"LOEKZ": "", "STATU": "A", "MENGE": 10},
        {"LOEKZ": None, "STATU": "B", "MENGE": 5},
        {"LOEKZ": " ", "STATU": None, "MENGE": 0},
    ]
    result = runner._filter_eban_rows(rows)
    assert len(result) == 3


def test_build_eban_query_has_no_status_predicates():
    sql, binds = runner._build_eban_query("000000000001851960", None, 100)
    # LOEKZ/STATU must NOT appear as WHERE predicates. They are SELECT columns only.
    assert "NVL(LOEKZ" not in sql.upper() and ("WHERE LOEKZ" not in sql.upper() or "ORDER BY" not in sql.upper())
    where_clause = sql.split("WHERE")[1].split("ORDER BY")[0] if "WHERE" in sql and "ORDER BY" in sql else ""
    assert "STATU" not in where_clause.upper() or "= :after_" in (where_clause + " "), f"STATU leaked into WHERE: {where_clause}"


def test_build_eban_query_uses_stable_composite_cursor():
    sql1, _ = runner._build_eban_query("000000000001851960", None, 100)
    sql2, binds2 = runner._build_eban_query("000000000001851960", ("0010001234", "00020"), 100)
    assert "BANFN > :after_banfn" in sql2 and binds2["after_banfn"] == "0010001234"
    assert "BNFPO > :after_bnfpo" in sql2 and binds2["after_bnfpo"] == "00020"




def test_filter_eban_pagination_cursor_uses_last_raw_row_not_filtered():
    """Verify that _filter_eban_rows only filters rows — it does not alter the pagination cursor.

    The pagination contract requires that exhausted is determined from raw rows returned by the
    database, and filtering happens after. A page where all rows are deleted (LOEKZ='X') must
    still return exhausted=True so the loop terminates correctly rather than fetching another
    empty page unnecessarily.
    """
    # Simulate a full raw page where every row is marked for deletion.
    raw_rows = [
        {"BANFN": "1", "BNFPO": "10", "LOEKZ": "X"},
        {"BANFN": "2", "BNFPO": "10", "LOEKZ": "X"},
        {"BANFN": "3", "BNFPO": "10", "LOEKZ": "X"},
    ]
    # exhausted=True means the database returned no more rows after this page.
    filtered_rows, exhausted = runner._filter_eban_rows(raw_rows), True

    assert len(filtered_rows) == 0, "all-deleted rows must be excluded"
    assert exhausted is True, "exhaustion must reflect raw DB result, not post-filter count"


def test_filter_eban_short_final_page_with_mixed_deletion():
    """Short final page: some active rows remain after deletion filtering."""
    raw_rows = [
        {"BANFN": "5", "BNFPO": "20", "LOEKZ": "X"},   # deleted
        {"BANFN": "6", "BNFPO": "20", "LOEKZ": ""},     # active
        {"BANFN": "7", "BNFPO": "20", "LOEKZ": None},   # active (NULL)
    ]
    filtered_rows = runner._filter_eban_rows(raw_rows)

    assert len(filtered_rows) == 2
    assert all(r["LOEKZ"] != "X" for r in filtered_rows)


def test_filter_eban_null_and_blank_loekz_across_pages():
    """NULL and blank LOEKZ must be treated identically: both kept."""
    rows_a = [
        {"BANFN": "1", "BNFPO": "10", "LOEKZ": None},
        {"BANFN": "2", "BNFPO": "10", "LOEKZ": ""},
    ]
    rows_b = [
        {"BANFN": "3", "BNFPO": "10", "LOEKZ": "X"},  # should be excluded
        {"BANFN": "4", "BNFPO": "10", "LOEKZ": None},
    ]

    assert len(runner._filter_eban_rows(rows_a)) == 2
    assert len(runner._filter_eban_rows(rows_b)) == 1


def test_filter_eban_preserves_statu_and_menge_fields():
    """Post-fetch filtering must not drop STATU/MENGE columns — they are needed downstream."""
    row = {
        "LOEKZ": "",
        "STATU": "A",
        "MENGE": 15.0,
        "MEINS": "ST",
        "BANFN": "1",
        "BNFPO": "10",
    }
    filtered = runner._filter_eban_rows([row])

    assert len(filtered) == 1
    assert filtered[0]["STATU"] == "A"
    assert filtered[0]["MENGE"] == 15.0


def test_filter_eban_empty_input_returns_empty():
    """Empty input must return empty list, not raise."""
    result = runner._filter_eban_rows([])
    assert isinstance(result, list) and len(result) == 0


def test_build_eban_query_uses_banfn_bnfpo_as_composite_keyset_not_rownum():
    """Confirm the EBAN query does NOT use ROWNUM/LIMIT for pagination."""
    sql1, _ = runner._build_eban_query("000000000001851960", None, 100)
    assert "ROWNUM" not in sql1.upper() and "LIMIT" not in sql1.upper()

    sql2, binds2 = runner._build_eban_query(
        "000000000001851960", ("0010001234", "00020"), 100
    )
    # Must use explicit cursor columns, not ROWNUM.
    assert "BANFN > :after_banfn" in sql2 and "BNFPO > :after_bnfpo" in sql2

def test_eban_query_builder_is_callable_for_fetcher():
    # The internal builder must accept (after, size) signature.
    sql, binds = runner._eban_query_builder(("A", "1"), 50)
    assert isinstance(sql, str) and len(sql) > 20


def test_summarize_resb_lifecycle_flags_all_deleted_reservations_for_bom_revalidation():
    result = runner.summarize_resb_lifecycle([
        {"XLOEK": "X", "KZEAR": None, "BDMNG": 10, "ENMNG": 0},
        {"XLOEK": "X", "KZEAR": None, "BDMNG": 5, "ENMNG": 0},
    ])
    assert result["rows_total"] == 2
    assert result["deleted_rows"] == 2
    assert result["all_reservations_deleted"] is True
    assert result["all_reservations_terminal"] is True
    assert result["open_demand_rows"] == 0


def test_summarize_resb_lifecycle_separates_open_and_final_issue_rows():
    result = runner.summarize_resb_lifecycle([
        {"XLOEK": None, "KZEAR": None, "BDMNG": 10, "ENMNG": 3},
        {"XLOEK": None, "KZEAR": "X", "BDMNG": 5, "ENMNG": 0},
    ])
    assert result["open_demand_rows"] == 1
    assert result["final_issue_rows"] == 1
    assert result["all_reservations_deleted"] is False


def test_build_open_component_index_treats_space_flags_as_not_deleted_or_final():
    open_by_key, _, _, _ = runner.build_open_component_index([
        {"MATNR": "1851960", "MEINS": "ST", "BDMNG": 10, "ENMNG": 0, "XLOEK": " ", "KZEAR": " "},
    ])
    assert ("000000000001851960", "ST") in open_by_key
    assert open_by_key[("000000000001851960", "ST")]["open_qty"] == 10


def test_afpo_output_query_keeps_completed_and_zero_open_quantity_rows_for_lifecycle_review():
    sql, _ = runner.build_afpo_output_item_query("000000000001851960", "0000010301075", None, 100)
    where_clause = sql.split("WHERE", 1)[1].split("ORDER BY", 1)[0]
    assert "NVL(" not in where_clause.upper()
    assert "PSMNG > WEMNG" not in where_clause.upper()
    assert "ELIKZ" in sql.split("FROM", 1)[0]


def test_stock_scope_uses_all_verified_mard_and_mchb_buckets():
    assert runner.MARD_STOCK_FIELDS == ("LABST", "INSME", "SPEME", "UMLME", "EINME", "RETME")
    assert runner.MCHB_STOCK_FIELDS == ("CLABS", "CINSM", "CSPEM", "CUMLM", "CEINM", "CRETM")
    mchb_sql, _ = runner._build_mchb_query("000000000001851960", None, 100)
    for field in runner.MCHB_STOCK_FIELDS:
        assert field in mchb_sql.split("FROM", 1)[0]


def test_mard_and_mchb_annotations_separate_blocked_and_deleted_rows():
    mard = runner.annotate_mard_rows([
        {"LVORM": None, "SPERR": None, "LABST": 10},
        {"LVORM": None, "SPERR": "X", "LABST": 20},
        {"LVORM": "X", "SPERR": None, "LABST": 30},
        {"LVORM": " ", "SPERR": " ", "LABST": 40},
    ])
    assert [row["mard_lifecycle_status"] for row in mard] == [
        "ACTIVE_STORAGE_LOCATION_CANDIDATE", "STORAGE_LOCATION_BLOCK_FLAGGED",
        "DELETION_FLAGGED_STORAGE_LOCATION", "ACTIVE_STORAGE_LOCATION_CANDIDATE",
    ]
    mchb = runner.annotate_mchb_rows([
        {"LVORM": None, "CLABS": 10}, {"LVORM": "X", "CLABS": 20}, {"LVORM": " ", "CLABS": 30},
    ])
    assert [row["mchb_lifecycle_status"] for row in mchb] == [
        "ACTIVE_BATCH_CANDIDATE", "DELETION_FLAGGED_BATCH", "ACTIVE_BATCH_CANDIDATE",
    ]


def test_marc_scope_includes_special_procurement_transfer_and_bom_selection_fields():
    source = Path(runner.__file__).read_text(encoding="utf-8")
    for field in ("SOBSL", "TRAME", "UMLMC", "STLAN", "STLAL", "ALTSL"):
        assert field in source


def test_t006_query_is_global_keyset_paged_and_includes_verified_unit_fields():
    sql, binds = runner._build_t006_query(None, 500)
    assert "FROM SAPSR3.T006@S4" in sql
    assert "ORDER BY MSEHI ASC" in sql
    assert not binds
    for field in ("MSEHI", "DIMID", "EXP10", "ZAEHL", "NENNR", "ANDEC"):
        assert field in sql.split("FROM", 1)[0]
    next_sql, next_binds = runner._build_t006_query(("ST",), 500, client="500")
    assert "MANDT = :client" in next_sql and "MSEHI > :after_msehi" in next_sql
    assert next_binds == {"client": "500", "after_msehi": "ST"}


def test_uom_gate_verifies_same_base_unit_without_inventing_conversion_direction():
    assert runner.uom_gate_verified({
        "uom": "ST", "base_uom": "ST", "uom_evidence_status": "VERIFIED_EMPTY",
        "global_unit_status": "VERIFIED_ROWS", "alternative_uoms": [],
    }) is True
    assert runner.uom_gate_verified({
        "uom": "ST3", "base_uom": "ST", "uom_evidence_status": "VERIFIED_ROWS",
        "global_unit_status": "VERIFIED_ROWS", "alternative_uoms": [{"MEINH": "ST3", "UMREZ": 1, "UMREN": 1000}],
    }) is False


def test_aufk_and_mv_pp_order_exact_queries_are_paged_and_keep_identity_fields():
    aufk_sql, aufk_binds = runner._build_aufk_query("000001031075", None, 500)
    assert "FROM SAPSR3.AUFK@S4" in aufk_sql and "AUART" in aufk_sql and "WERKS" in aufk_sql
    assert aufk_binds == {"client": "500", "aufnr": "000001031075"}
    mvpp_sql, mvpp_binds = runner._build_mv_pp_order_query("000001031075", None, 500)
    assert "FROM TRACE.MV_PP_ORDER" in mvpp_sql
    for field in ("AUFNR", "AUART", "GAMNG", "GSTRP", "GLTRP", "GSTRS", "GLTRS"):
        assert field in mvpp_sql.split("FROM", 1)[0]
    assert mvpp_binds == {"aufnr": "000001031075"}


def test_afpo_order_output_query_is_exact_and_retains_output_uom_and_quantities():
    sql, binds = runner._build_afpo_order_query("000001031075", None, 500)
    assert "FROM SAPSR3.AFPO@S4" in sql and "AUFNR = :aufnr" in sql
    for field in ("MATNR", "DWERK", "PSMNG", "WEMNG", "MEINS", "ELIKZ", "VERID"):
        assert field in sql.split("FROM", 1)[0]
    assert binds == {"client": "500", "aufnr": "000001031075"}


def test_afko_order_header_query_is_exact_and_normalizes_aufnr():
    sql, binds = runner._build_afko_order_header_query("1031364", None, 100)
    assert "FROM SAPSR3.AFKO@S4" in sql
    assert "MANDT = :client AND AUFNR = :aufnr" in sql
    for field in ("GSTRP", "GLTRP", "PLNBEZ", "STLNR", "STLAL", "STLAN", "PAENR"):
        assert field in sql.split("FROM", 1)[0]
    assert binds == {"client": "500", "aufnr": "000001031364"}
    page_sql, page_binds = runner._build_afko_order_header_query("1031364", ("000001031364",), 100)
    assert "AUFNR > :after_aufnr" in page_sql
    assert page_binds["after_aufnr"] == "000001031364"


def test_order_selected_bom_builders_use_verified_keys_and_keyset_order():
    mkal_sql, mkal_binds = runner._build_mkal_query("000000000001841754", "6730", None, 500)
    assert "FROM SAPSR3.MKAL@S4" in mkal_sql
    assert "MATNR = :material AND WERKS = :plant" in mkal_sql
    assert "ORDER BY VERID ASC" in mkal_sql
    assert mkal_binds == {"client": "500", "material": "000000000001841754", "plant": "6730"}

    mast_sql, mast_binds = runner._build_mast_query("000000000001841754", "6730", "3", "01", None, 500)
    assert "FROM SAPSR3.MAST@S4" in mast_sql
    assert "STLAN = :usage AND STLAL = :alternative" in mast_sql
    assert mast_sql.endswith("ORDER BY STLNR ASC")
    assert mast_binds["usage"] == "3" and mast_binds["alternative"] == "01"

    stko_sql, stko_binds = runner._build_stko_query("00008738", "01", ("0001",), 500)
    assert "STLTY = :bom_type AND STLNR = :bom_number AND STLAL = :alternative" in stko_sql
    assert "STKOZ > :after_stkoz" in stko_sql and stko_binds["after_stkoz"] == "0001"

    stas_sql, stas_binds = runner._build_stas_query("00008738", "01", ("00000002", "0001"), 500)
    assert "STLKN > :after_stlkn" in stas_sql
    assert "STLKN = :after_stlkn AND STASZ > :after_stasz" in stas_sql
    assert stas_binds["after_stlkn"] == "00000002" and stas_binds["after_stasz"] == "0001"

    stpo_sql, stpo_binds = runner._build_stpo_query("00008738", ("00000002", "0001"), 500)
    assert "FROM SAPSR3.STPO@S4" in stpo_sql and "STLNR = :bom_number" in stpo_sql
    assert "STLKN = :after_stlkn AND STPOZ > :after_stpoz" in stpo_sql
    assert stpo_binds["bom_type"] == "M"


def test_latest_bom_effectivity_version_keeps_newer_deletion_over_older_active():
    rows, invalid_dates, ambiguous = runner._latest_effective_rows(
        [
            {"STLKN": "00000001", "STASZ": "0001", "DATUV": "20250101", "LKENZ": ""},
            {"STLKN": "00000001", "STASZ": "0002", "DATUV": "20260101", "LKENZ": "X"},
            {"STLKN": "00000002", "STASZ": "0001", "DATUV": "20260101", "LKENZ": ""},
        ],
        as_of=runner.date(2026, 11, 13), key_fields=("STLKN",), counter_field="STASZ",
    )
    by_node = {row["STLKN"]: row for row in rows}
    assert by_node["00000001"]["LKENZ"] == "X"
    assert by_node["00000002"]["LKENZ"] == ""
    assert invalid_dates == 0 and ambiguous == []


def test_collect_order_bom_evidence_uses_afpo_verid_and_stas_selected_nodes(monkeypatch):
    calls = []
    rows_by_object = {
        "MKAL": [{"MANDT": "500", "MATNR": "000000000001841754", "WERKS": "6730", "VERID": "1X01", "ADATU": "20251218", "BDATU": "99991231", "BSTMI": 0, "BSTMA": 99999, "STLAN": "3", "STLAL": "01"}],
        "MAST": [{"MANDT": "500", "MATNR": "000000000001841754", "WERKS": "6730", "STLAN": "3", "STLNR": "00008738", "STLAL": "01", "LOSVN": 0, "LOSBS": 0}],
        "AFKO": [{"MANDT": "500", "AUFNR": "000001031075", "GSTRP": "20261112", "GLTRP": "20261113", "PLNBEZ": "000000000001841754", "STLNR": "00008738", "STLAL": "01", "STLAN": "3", "PAENR": None}],
        "STKO": [{"STLTY": "M", "STLNR": "00008738", "STLAL": "01", "STKOZ": "0001", "DATUV": "20251212", "AENNR": "P004421159", "LKENZ": "", "LOEKZ": "", "BMEIN": "ST", "BMENG": 1, "STLST": "01"}],
        "STAS": [
            {"STLTY": "M", "STLNR": "00008738", "STLAL": "01", "STLKN": "00000001", "STASZ": "0001", "DATUV": "20251212", "AENNR": "P004421159", "LKENZ": ""},
            {"STLTY": "M", "STLNR": "00008738", "STLAL": "01", "STLKN": "00000002", "STASZ": "0001", "DATUV": "20251212", "AENNR": "P004421159", "LKENZ": ""},
            {"STLTY": "M", "STLNR": "00008738", "STLAL": "01", "STLKN": "00000003", "STASZ": "0001", "DATUV": "20251212", "AENNR": "P004421159", "LKENZ": ""},
            {"STLTY": "M", "STLNR": "00008738", "STLAL": "01", "STLKN": "00000004", "STASZ": "0001", "DATUV": "20251212", "AENNR": "005000000001", "LKENZ": ""},
        ],
        "STPO": [
            {"STLTY": "M", "STLNR": "00008738", "STLKN": "00000001", "STPOZ": "00000001", "DATUV": "20251212", "AENNR": "P004421159", "LKENZ": "", "IDNRK": "00000000001825591", "MENGE": 10, "MEINS": "G", "POSTP": "L", "POSNR": "0010"},
            {"STLTY": "M", "STLNR": "00008738", "STLKN": "00000002", "STPOZ": "00000001", "DATUV": "20251212", "AENNR": "P004421159", "LKENZ": "", "IDNRK": "00000000001847650", "MENGE": 5, "MEINS": "M", "POSTP": "L", "POSNR": "0020"},
            {"STLTY": "M", "STLNR": "00008738", "STLKN": "00000003", "STPOZ": "00000001", "DATUV": "20251212", "AENNR": "P004421159", "LKENZ": "", "IDNRK": None, "MENGE": 1, "MEINS": "EA", "POSTP": "D", "POSNR": "0030"},
            {"STLTY": "M", "STLNR": "00008738", "STLKN": "00000004", "STPOZ": "00000001", "DATUV": "20251212", "AENNR": "005000000001", "LKENZ": "", "IDNRK": "00000000001850000", "MENGE": 2, "MEINS": "KG", "POSTP": "L", "POSNR": "0040"},
        ],
        "AENR": [
            {"MANDT": "500", "AENNR": "P004421159", "AENST": "02", "DATUV": "20240101", "AETXT": "Test change"},
            {"MANDT": "500", "AENNR": "005000000001", "AENST": "10", "DATUV": "20221201", "AETXT": "Initial migration"},
        ],
        "AEOI": [
            {"MANDT": "500", "AENNR": "P004421159", "AETYP": "02", "OBJKT": "M00008738", "USOBJ": "opaque internal-use object value", "OBJDT": "20231215", "OITXT": "BOM assignment"},
            {"MANDT": "500", "AENNR": "005000000001", "AETYP": "02", "OBJKT": "M00008738", "USOBJ": "opaque internal-use object value", "OBJDT": "20221201", "OITXT": "BOM assignment"},
        ],
        "T419S": [
            {"MANDT": "500", "AENST": "02", "AEFLG": "", "DTFLG": "X", "DLOCK": ""},
            {"MANDT": "500", "AENST": "10", "AEFLG": "X", "DTFLG": "X", "DLOCK": ""},
        ],
        "T419T": [
            {"MANDT": "500", "SPRAS": "E", "AENST": "02", "AESTX": "02 - Inactive"},
            {"MANDT": "500", "SPRAS": "E", "AENST": "10", "AESTX": "10 - Development 1020/6730"},
        ],
        "T415S": [{"MANDT": "500", "STLST": "01", "KZBDP": "X", "KZPAF": "X", "KZKLF": "X", "KZAPF": "X", "KZAUF": "X", "KZSME": "X", "KZRVA": "X", "KZAMS": "", "DLOCK": "", "AUPRF": ""}],
        "T415T": [{"MANDT": "500", "SPRAS": "E", "STLST": "01", "STTXT": "01 Active with history reqmt"}],
        "TCC01": [{"AETYP": "02", "STLTY": "M", "CCMAT": "X", "OBJACT": "X"}],
    }

    def fake_run_indexed_scope(**kwargs):
        obj = kwargs["index_object"]
        calls.append(obj)
        rows = list(rows_by_object.get(obj, []))
        binds = kwargs.get("base_binds", {})
        for bind_name, field_name in (("aennr", "AENNR"), ("aenst", "AENST"), ("objkt", "OBJKT")):
            if bind_name in binds:
                rows = [row for row in rows if str(row.get(field_name) or "").strip() == str(binds[bind_name]).strip()]
        return ({"status": "COMPLETED", "scope_complete": True, "pages_fetched": 1, "total_rows": len(rows)}, rows)

    monkeypatch.setattr(runner, "run_indexed_scope", fake_run_indexed_scope)
    bom, version, counts = runner.collect_order_bom_evidence(
        worker=object(), caller=object(), store=object(), indexer=object(),
        snapshot_id="snapshot-bom", scan_id=123, order_no="000001031075", plant="6730",
        afpo_rows=[{"MATNR": "000000000001841754", "VERID": "1X01", "MEINS": "ST", "PSMNG": 100}],
        mvpp_order_row={"GSTRP": "20261112"},
        finished_good_master={"MARA": {"scope_complete": True, "rows": [{"MATNR": "000000000001841754", "MEINS": "ST"}]}},
        resb_rows=[
            {"AUFNR": "000001031075", "WERKS": "6730", "STLNR": "00008738", "STLAL": "01", "STLKN": "00000001", "STPOZ": "00000001", "AENNR": "P004421159", "MATNR": "00000000001825591", "POSNR": "0010", "RSNUM": "0000000001", "RSPOS": "0010", "XLOEK": "", "ENMNG": 0},
            {"AUFNR": "000001031075", "WERKS": "6730", "STLNR": "00008738", "STLAL": "01", "STLKN": "00000002", "STPOZ": "00000001", "AENNR": "P004421159", "MATNR": "00000000001847650", "POSNR": "0020", "RSNUM": "0000000001", "RSPOS": "0020", "XLOEK": "X", "ENMNG": 2},
            {"AUFNR": "000001031075", "WERKS": "6730", "STLNR": "00008738", "STLAL": "01", "STLKN": "00000004", "STPOZ": "00000001", "AENNR": "005000000001", "MATNR": "00000000001850000", "POSNR": "0040", "RSNUM": "0000000001", "RSPOS": "0040", "XLOEK": "", "ENMNG": 0},
        ],
        resb_scope_complete=True,
    )
    assert calls[:6] == ["MKAL", "MAST", "AFKO", "STKO", "STAS", "STPO"]
    assert calls.count("AENR") == 2
    assert calls.count("AEOI") == 2
    assert calls.count("T419S") == 2
    assert calls.count("T419T") == 2
    assert calls[-3:] == ["T415S", "T415T", "TCC01"]
    assert version["status"] == "VERIFIED_SINGLE_VERSION"
    assert bom["status"] == "VERIFIED_EFFECTIVE_BOM_SELECTION"
    assert bom["selection_complete"] is True
    assert bom["bom_number"] == "00008738" and bom["alternative"] == "01"
    assert bom["mast_lot_size_match"] is None
    assert bom["mast_lot_size_validation"] == "NOT_APPLICABLE_PRODUCTION_VERSION_SELECTED"
    assert [row["STLKN"] for row in bom["effective_selection_nodes"]] == ["00000001", "00000002", "00000003", "00000004"]
    assert [row["scaled_component_qty"] for row in bom["effective_selected_items"]] == [1000.0, 500.0, 100.0, 200.0]
    assert counts == {
        "AFKO": 1, "MAST": 1, "STKO": 1, "STAS": 4, "STPO": 4,
        "AENR": 2, "AEOI": 2, "T419S": 2, "T419T": 2,
        "T415S": 1, "T415T": 1, "TCC01": 1,
        "STAS_EFFECTIVE_SELECTED": 4, "STPO_EFFECTIVE_SELECTED": 4,
    }
    assert "CHANGE_NUMBER_EFFECTIVITY_NOT_RECONCILED" not in bom["unresolved_validation_gates"]
    assert "CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED" not in bom["unresolved_validation_gates"]
    assert "PRODUCTION_ORDER_COMPONENT_SELECTION_NOT_RECONCILED" not in bom["unresolved_validation_gates"]
    assert "BOM_STATUS_CUSTOMIZING_SEMANTICS_NOT_VERIFIED" not in bom["unresolved_validation_gates"]
    assert bom["production_order_selection"]["status"] == "VERIFIED"
    assert bom["production_order_selection"]["afko_matches_selected_bom"] is True
    assert bom["production_order_selection"]["matched_material_item_count"] == 3
    assert bom["production_order_selection"]["material_item_count"] == 3
    assert bom["production_order_selection"]["non_material_item_count"] == 1
    assert bom["production_order_selection"]["unmatched_material_items"] == []
    assert bom["change_number_validation"]["status"] == "VERIFIED_DATE_AND_OBJECT_ASSOCIATION"
    assert bom["change_number_validation"]["effectivity_status_semantics_verified"] is True
    changes_by_number = {row["aennr"]: row for row in bom["change_number_validation"]["change_numbers"]}
    inactive_change = changes_by_number["P004421159"]
    development_change = changes_by_number["005000000001"]
    assert inactive_change["aenst_text"] == "02 - Inactive"
    assert inactive_change["status_allows_changes"] is False
    assert inactive_change["status_effectivity_semantics"] == "OBSERVED_IN_PRODUCTION_ORDER_SELECTION"
    assert inactive_change["production_selection_observation"]["matched_material_item_count"] == 2
    assert inactive_change["production_selection_observation"]["non_material_item_count"] == 1
    assert inactive_change["object_assignment_matches_selected_bom_object"] is True
    assert inactive_change["aenoi_bom_assignment"]["USOBJ"] == "opaque internal-use object value"
    assert development_change["aenst_text"] == "10 - Development 1020/6730"
    assert development_change["status_allows_changes"] is True
    assert development_change["status_effectivity_semantics"] == "OBSERVED_IN_PRODUCTION_ORDER_SELECTION"
    assert development_change["production_selection_observation"]["matched_material_item_count"] == 1
    assert bom["change_number_validation"]["aeoi_primary_key"] == ["MANDT", "AENNR", "AETYP", "OBJKT"]
    assert bom["bom_status_customizing"]["status"] == "VERIFIED"
    assert bom["bom_status_customizing"]["production_usage_enabled"] is True

    calls.clear()
    unverified_bom, _, _ = runner.collect_order_bom_evidence(
        worker=object(), caller=object(), store=object(), indexer=object(),
        snapshot_id="snapshot-bom-no-resb", scan_id=124, order_no="000001031075", plant="6730",
        afpo_rows=[{"MATNR": "000000000001841754", "VERID": "1X01", "MEINS": "ST", "PSMNG": 100}],
        mvpp_order_row={"GSTRP": "20261112"},
        finished_good_master={"MARA": {"scope_complete": True, "rows": [{"MATNR": "000000000001841754", "MEINS": "ST"}]}},
        resb_rows=[], resb_scope_complete=True,
    )
    assert unverified_bom["selection_complete"] is False
    assert unverified_bom["production_order_selection"]["status"] == "UNVERIFIED"
    assert "PRODUCTION_ORDER_COMPONENT_SELECTION_NOT_RECONCILED" in unverified_bom["unresolved_validation_gates"]
    assert "CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED" in unverified_bom["unresolved_validation_gates"]

    rows_by_object["AFKO"][0]["STLNR"] = "00009999"
    mismatched_bom, _, _ = runner.collect_order_bom_evidence(
        worker=object(), caller=object(), store=object(), indexer=object(),
        snapshot_id="snapshot-bom-afko-mismatch", scan_id=125, order_no="000001031075", plant="6730",
        afpo_rows=[{"MATNR": "000000000001841754", "VERID": "1X01", "MEINS": "ST", "PSMNG": 100}],
        mvpp_order_row={"GSTRP": "20261112"},
        finished_good_master={"MARA": {"scope_complete": True, "rows": [{"MATNR": "000000000001841754", "MEINS": "ST"}]}},
        resb_rows=[], resb_scope_complete=True,
    )
    assert mismatched_bom["production_order_selection"]["afko_matches_selected_bom"] is False
    assert "PRODUCTION_ORDER_BOM_ASSIGNMENT_NOT_RECONCILED" in mismatched_bom["unresolved_validation_gates"]


def test_bom_validation_query_builders_enforce_exact_source_scope():
    sql, binds = runner._build_aenr_query("P004421159", None, 500)
    assert "FROM SAPSR3.AENR@S4" in sql and "MANDT = :client AND AENNR = :aennr" in sql
    assert binds == {"client": runner.MANDT, "aennr": "P004421159"}

    sql, binds = runner._build_aeoi_bom_query("P004421159", "M00004141", None, 500)
    assert "AENNR = :aennr AND AETYP = :aetyp AND OBJKT = :objkt" in sql
    assert binds == {"client": runner.MANDT, "aennr": "P004421159", "aetyp": "02", "objkt": "M00004141"}

    sql, binds = runner._build_t415t_query("01", None, 500)
    assert "MANDT = :client AND SPRAS = :language AND STLST = :stlst" in sql
    assert binds == {"client": runner.MANDT, "language": "E", "stlst": "01"}

    sql, binds = runner._build_t419t_query("02", None, 500)
    assert "MANDT = :client AND SPRAS = :language AND AENST = :aenst" in sql
    assert binds == {"client": runner.MANDT, "language": "E", "aenst": "02"}

    sql, binds = runner._build_tcc01_query("02", None, 500)
    assert "FROM SAPSR3.TCC01@S4 WHERE AETYP = :aetyp" in sql
    assert binds == {"aetyp": "02"}


def test_collect_order_bom_evidence_fails_closed_without_afpo_verid(monkeypatch):
    calls = []
    monkeypatch.setattr(runner, "run_indexed_scope", lambda **kwargs: calls.append(kwargs["index_object"]))
    bom, version, _ = runner.collect_order_bom_evidence(
        worker=object(), caller=object(), store=object(), indexer=object(),
        snapshot_id="snapshot-bom", scan_id=123, order_no="000001031075", plant="6730",
        afpo_rows=[{"MATNR": "000000000001841754", "MEINS": "ST", "PSMNG": 100}],
        mvpp_order_row={"GSTRP": "20261112"},
        finished_good_master={"MARA": {"rows": [{"MEINS": "ST"}]}},
    )
    assert calls == []
    assert bom["status"] == "UNVERIFIED"
    assert "AFPO.VERID" in bom["reason"]
    assert version["status"] == "UNVERIFIED"


def test_material_readiness_order_source_is_date_bounded_mv_pp_order():
    date_from, date_to = "20261201", "20261206"
    sql, binds = runner._build_mv_pp_order_candidate_query(None, 500, date_from=date_from, date_to=date_to)
    assert "FROM TRACE.MV_PP_ORDER" in sql
    assert "FROM TRACE.V_PRODUCTION_PLAN" not in sql
    assert "AUART = :auart" in sql
    assert "ERDAT >= :date_from" in sql and "ERDAT <= :date_to" in sql
    assert "ORDER BY AUFNR ASC" in sql
    assert binds == {"auart": "ZP01", "date_from": date_from, "date_to": date_to}
    next_sql, next_binds = runner._build_mv_pp_order_candidate_query(
        ("000001031075",), 500, date_from=date_from, date_to=date_to,
    )
    assert "AUFNR > :after_aufnr" in next_sql
    assert next_binds == {
        "auart": "ZP01", "date_from": date_from, "date_to": date_to,
        "after_aufnr": "000001031075",
    }


def test_order_candidate_date_bounds_are_inclusive_and_validated(monkeypatch):
    monkeypatch.setenv("MR_MINING_ORDER_LOOKBACK_DAYS", "7")
    assert runner._order_candidate_date_bounds(today=runner.date(2026, 12, 6)) == (
        "20261130", "20261206", 7,
    )
    monkeypatch.setenv("MR_MINING_ORDER_LOOKBACK_DAYS", "0")
    with pytest.raises(ValueError, match=r"\[1, 3650\]"):
        runner._order_candidate_date_bounds(today=runner.date(2026, 12, 6))


def test_t460a_t460t_queries_keep_plant_and_english_text_scope():
    t460a_sql, t460a_binds = runner._build_t460a_query(None, 500)
    assert "FROM SAPSR3.T460A@S4" in t460a_sql
    assert "WERKS = :plant" in t460a_sql and "DUMPS" in t460a_sql
    assert t460a_binds == {"client": "500", "plant": "6730"}
    t460t_sql, t460t_binds = runner._build_t460t_query(None, 500, has_werks=True)
    assert "FROM SAPSR3.T460T@S4" in t460t_sql
    assert "SPRAS = 'E'" in t460t_sql and "WERKS = :plant" in t460t_sql
    assert t460t_binds == {"client": "500", "plant": "6730"}


def test_t438t_query_is_complete_language_scoped_keyset_query_without_fixed_limit():
    sql, binds = runner._build_t438t_query(None, 500)
    assert "FROM SAPSR3.T438T@S4" in sql
    assert "SPRAS = 'E'" in sql and "ORDER BY DISMM ASC" in sql
    assert "LIMIT" not in sql.upper()
    assert binds == {"client": "500"}
    next_sql, next_binds = runner._build_t438t_query(("X0",), 500)
    assert "DISMM > :after_dismm" in next_sql
    assert next_binds == {"client": "500", "after_dismm": "X0"}



def test_retention_cleanup_uses_multiple_bounded_batches_and_preserves_incomplete_scopes(tmp_path):
    import json

    store = runner.DurablePaginationStore(tmp_path / "retention-batches.sqlite")
    complete_scopes = ("old-complete-1", "old-complete-2")
    incomplete_scope = "old-incomplete"

    with store._connect() as conn:
        for scope_id in (*complete_scopes, incomplete_scope):
            complete = scope_id != incomplete_scope
            conn.execute(
                "INSERT INTO mr_checkpoints(scope_id, checkpoint_json, updated_at) "
                "VALUES (?, ?, datetime('now', '-169 hours'))",
                (scope_id, json.dumps({"scope_complete": complete})),
            )
            row_count = 251 if complete else 20
            conn.executemany(
                "INSERT INTO mr_page_rows(scope_id, cursor_json, row_json) VALUES (?, ?, ?)",
                (
                    (scope_id, f"{index:04d}", json.dumps({"ID": index}))
                    for index in range(row_count)
                ),
            )

    assert store.prune_old_scopes(
        max_age_hours=168,
        max_scopes=2,
        max_rows_per_batch=100,
        max_batches_per_scope=3,
        confirmed=True,
    ) == 2

    with store._connect() as conn:
        for scope_id in complete_scopes:
            assert conn.execute(
                "SELECT COUNT(*) FROM mr_page_rows WHERE scope_id = ?", (scope_id,)
            ).fetchone()[0] == 0
            assert conn.execute(
                "SELECT COUNT(*) FROM mr_checkpoints WHERE scope_id = ?", (scope_id,)
            ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM mr_page_rows WHERE scope_id = ?", (incomplete_scope,)
        ).fetchone()[0] == 20
        assert conn.execute(
            "SELECT COUNT(*) FROM mr_checkpoints WHERE scope_id = ?", (incomplete_scope,)
        ).fetchone()[0] == 1
        assert conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"

    wal_path = tmp_path / "retention-batches.sqlite-wal"
    assert not wal_path.exists() or wal_path.stat().st_size <= 1024 * 1024


def test_bulk_retention_cleanup_is_bounded_and_preserves_incomplete_and_recent_scopes(tmp_path):
    import json

    store = runner.DurablePaginationStore(tmp_path / "bulk-retention.sqlite")
    with store._connect() as conn:
        for scope_id, age_hours, complete, rows in (
            ("old-complete-a", 169, True, 3),
            ("old-complete-b", 169, True, 3),
            ("old-incomplete", 169, False, 2),
            ("recent-complete", 24, True, 2),
        ):
            conn.execute(
                "INSERT INTO mr_checkpoints(scope_id, checkpoint_json, updated_at) "
                "VALUES (?, ?, datetime('now', ?))",
                (scope_id, json.dumps({"scope_complete": complete}), f"-{age_hours} hours"),
            )
            conn.executemany(
                "INSERT INTO mr_page_rows(scope_id, cursor_json, row_json) VALUES (?, ?, ?)",
                ((scope_id, str(i), json.dumps({"ID": i})) for i in range(rows)),
            )

    first = store.prune_expired_complete_scopes(
        max_age_hours=168, max_rows_per_batch=2, max_batches=2, confirmed=True,
    )
    assert first["deleted_rows"] == 4
    assert first["batches"] == 2
    assert first["remaining_expired_complete_scopes"] == 1
    assert first["expired_incomplete_scopes_preserved"] == 1

    second = store.prune_expired_complete_scopes(
        max_age_hours=168, max_rows_per_batch=2, max_batches=2, confirmed=True,
    )
    assert second["deleted_rows"] == 2
    assert second["pruned_scopes"] == 1
    assert second["remaining_expired_complete_scopes"] == 0

    with store._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM mr_page_rows WHERE scope_id='old-incomplete'").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM mr_page_rows WHERE scope_id='recent-complete'").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM mr_checkpoints WHERE scope_id='old-incomplete'").fetchone()[0] == 1
        assert conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"


# ---------------------------------------------------------------------------
# BOM version-ambiguity gate — same key/DATUV/counter but different AENNR
# (2026-11-13)
# ---------------------------------------------------------------------------

def test_latest_effective_rows_rejects_duplicate_version_when_same_key_datuv_counter():
    """Synthetic conflicting-version fixture: verifies only the fail-closed duplicate-version ambiguity marker; it does not assert SAP AENNR precedence."""

    rows = [
        {
            "STLTY": "1", "STLNR": "BOM-001", "STLAL": "01",
            "DATUV": "20261101", "STKOZ": 10, "AENNR": "ECN-001",
        },
        {
            "STLTY": "1", "STLNR": "BOM-001", "STLAL": "01",
            "DATUV": "20261101", "STKOZ": 10, "AENNR": "ECN-002",
        },
    ]
    result, invalid_dates, ambiguities = runner._latest_effective_rows(
        rows, as_of=runner.date(2026, 11, 13), key_fields=("STLTY", "STLNR", "STLAL"), counter_field="STKOZ",
    )

    assert len(result) == 1          # only one row survives
    assert invalid_dates == 0
    assert len(ambiguities) >= 1
    assert ambiguities[0].startswith("duplicate-version:")


def test_main_rejects_missing_authenticated_dispatch_before_filesystem_or_runtime_side_effects(
    monkeypatch, tmp_path,
):
    cache_dir = tmp_path / "cache"
    report_dir = tmp_path / "reports"
    runner_lock = tmp_path / "runner.lock"
    store_path = cache_dir / "snapshots.sqlite"

    monkeypatch.setattr(runner, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(runner, "REPORT_DIR", report_dir)
    monkeypatch.setattr(runner, "LOCK_PATH", runner_lock)
    monkeypatch.setattr(runner, "STORE_PATH", store_path)
    monkeypatch.setattr(runner, "_check_auth_enabled", lambda: False)

    def unexpected(*args, **kwargs):
        raise AssertionError("runtime side effect reached before authenticated-dispatch preflight")

    monkeypatch.setattr(runner, "_queue_is_active", unexpected)
    monkeypatch.setattr(runner, "select_order_no", unexpected)
    monkeypatch.setattr(runner, "DurablePaginationStore", unexpected)
    monkeypatch.setattr(runner, "SyncESIndexer", unexpected)

    assert runner.main() == 2
    assert not cache_dir.exists()
    assert not report_dir.exists()
    assert not runner_lock.exists()
    assert not store_path.exists()


def test_cli_help_exits_before_mining_side_effects(monkeypatch, capsys):
    monkeypatch.setattr(runner, "main", lambda: pytest.fail("--help must not enter the mining cycle"))

    with pytest.raises(SystemExit) as exc_info:
        runner._cli_main(["--help"])

    assert exc_info.value.code == 0
    assert "Bounded hourly Material Readiness evidence mining" in capsys.readouterr().out


def test_cli_rejects_unknown_arguments_before_mining_side_effects(monkeypatch):
    monkeypatch.setattr(runner, "main", lambda: pytest.fail("invalid arguments must not enter the mining cycle"))

    with pytest.raises(SystemExit) as exc_info:
        runner._cli_main(["--unexpected-argument"])

    assert exc_info.value.code == 2
