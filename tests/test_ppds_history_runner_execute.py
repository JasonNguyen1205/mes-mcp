"""execute() paths of the PPDS history runner, with all I/O faked (no SAP/MES/LiteLLM access)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
import stat
from datetime import datetime, timezone
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "ppds_service_tests", Path(__file__).with_name("test_ppds_history_mining_service.py"))
_svc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_svc)
load, payload = _svc.load, _svc.payload

GOOD = {"scope_complete": True, "total_rows": 3, "pages_fetched": 1, "checkpoint": {"scope_id": "s1"}}
EMPTY = {"scope_complete": True, "total_rows": 0, "pages_fetched": 1, "checkpoint": {"scope_id": "s2"}}
ROWS = [{"MANDT": "500", "ORDNO": "000001030247", "CREATE_DATE": "20261201", "CREATE_TIME": "010101",
         "ITEM": i, "CATEGORY": "AU", "QUANTITY": "1", "MATNR": "M1"} for i in range(3)]


class _FixedDT(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 6, 10, tzinfo=timezone.utc)


class _FakeStore:
    rows: dict = {}

    def __init__(self, path):
        sqlite3.connect(path).close()

    def read_rows(self, scope_id):
        return list(self.rows.get(scope_id, []))


def _setup(tmp_path, monkeypatch, results, rows):
    m = load()
    monkeypatch.setattr(m, "datetime", _FixedDT)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "build_caller", lambda: object())
    _FakeStore.rows = rows
    monkeypatch.setattr(m, "DurablePaginationStore", _FakeStore)

    def fake_run(**kwargs):
        outcome = results[kwargs["order_number"]]
        if isinstance(outcome, Exception):
            raise outcome
        return dict(outcome)

    monkeypatch.setattr(m, "run_ppds_history_scope", fake_run)
    preflight = tmp_path / "preflight.json"
    preflight.write_text(json.dumps(payload()))
    return m, preflight


def _manifest(tmp_path):
    path = next(tmp_path.glob("outputs/**/final_manifest.json"))
    return path, json.loads(path.read_text())


def test_complete_run_writes_verifiable_manifest(tmp_path, monkeypatch):
    m, pre = _setup(tmp_path, monkeypatch, {"000001030247": GOOD, "000001030248": EMPTY},
                    {"s1": ROWS, "s2": []})
    assert m.execute(pre) == 0
    path, man = _manifest(tmp_path)
    assert (man["status"], man["ppds_rows"], man["failed_orders"], man["errors"]) == ("COMPLETE", 3, 0, [])
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    for name, meta in man["files"].items():
        data = (path.parent / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["sha256"] and len(data) == meta["size_bytes"]
        if not name.endswith(".sqlite3"):
            assert stat.S_IMODE((path.parent / name).stat().st_mode) == 0o600
    assert len((path.parent / "ppds_history_rows.jsonl").read_text().splitlines()) == 3


def test_rows_without_checkpoint_are_never_dropped_silently(tmp_path, monkeypatch):
    m, pre = _setup(tmp_path, monkeypatch,
                    {"000001030247": {**GOOD, "checkpoint": None}, "000001030248": EMPTY}, {"s2": []})
    assert m.execute(pre) == 2
    _, man = _manifest(tmp_path)
    assert man["status"] == "INCOMPLETE"
    assert [e["error_type"] for e in man["errors"]] == ["MissingCheckpoint"]
    assert "3 rows" in man["errors"][0]["error"]


def test_durable_count_mismatch_marks_run_incomplete(tmp_path, monkeypatch):
    m, pre = _setup(tmp_path, monkeypatch, {"000001030247": GOOD, "000001030248": EMPTY},
                    {"s1": ROWS[:2], "s2": []})
    assert m.execute(pre) == 2
    _, man = _manifest(tmp_path)
    assert man["status"] == "INCOMPLETE" and man["ppds_rows"] == 0
    assert man["errors"][0]["error_type"] == "DurableCountMismatch"
    assert "2 rows" in man["errors"][0]["error"]


def test_scope_failure_is_isolated_and_reported(tmp_path, monkeypatch):
    m, pre = _setup(tmp_path, monkeypatch,
                    {"000001030247": RuntimeError("gateway timeout"), "000001030248": EMPTY}, {"s2": []})
    assert m.execute(pre) == 2
    _, man = _manifest(tmp_path)
    assert (man["status"], man["completed_orders"], man["failed_orders"]) == ("INCOMPLETE", 1, 1)
    assert man["errors"][0]["order_no"] == "000001030247"
    assert man["errors"][0]["error_type"] == "RuntimeError"


def test_scope_that_did_not_complete_is_a_failure(tmp_path, monkeypatch):
    m, pre = _setup(tmp_path, monkeypatch,
                    {"000001030247": {**GOOD, "scope_complete": False}, "000001030248": EMPTY},
                    {"s1": ROWS, "s2": []})
    assert m.execute(pre) == 2
    _, man = _manifest(tmp_path)
    assert man["errors"][0]["error_type"] == "MiningGateError"
