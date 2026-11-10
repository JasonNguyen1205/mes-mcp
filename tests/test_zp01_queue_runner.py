from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

MODULE_PATH = Path(__file__).parents[1] / "scripts/material-readiness-mining/zp01_queue_runner.py"
SPEC = importlib.util.spec_from_file_location("zp01_queue_runner", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
queue = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(queue)


def _orders_file(tmp_path: Path, orders: list[dict[str, str]]) -> Path:
    path = tmp_path / "orders.json"
    path.write_text(json.dumps(orders), encoding="utf-8")
    return path


def test_load_orders_validates_order_plant_and_duplicate(tmp_path: Path) -> None:
    path = _orders_file(
        tmp_path,
        [{"order_no": "1031075", "plant": "1020"}, {"order_no": "1031542", "plant": "6730"}],
    )
    assert queue.load_orders(path) == [
        {"order_no": "1031075", "plant": "1020"},
        {"order_no": "1031542", "plant": "6730"},
    ]

    duplicate = _orders_file(
        tmp_path,
        [{"order_no": "1031075", "plant": "1020"}, {"order_no": "1031075", "plant": "6730"}],
    )
    with pytest.raises(ValueError, match="Duplicate"):
        queue.load_orders(duplicate)

    invalid_plant = _orders_file(tmp_path, [{"order_no": "1031075", "plant": "9999"}])
    with pytest.raises(ValueError, match="Unsupported"):
        queue.load_orders(invalid_plant)


def test_queue_resumes_same_snapshot_and_skips_completed_orders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    orders = [
        {"order_no": "1030901", "plant": "1020"},
        {"order_no": "1031075", "plant": "1020"},
    ]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"
    state_file.parent.mkdir()
    state_file.write_text(
        json.dumps(
            {
                "snapshot_id": "20261102T031000Z",
                "orders": orders,
                "completed_orders": ["1030901"],
                "order_results": {},
                "cycle_complete": False,
            }
        ),
        encoding="utf-8",
    )
    calls: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append((command, kwargs["env"]))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=600,
    )
    assert result == 0
    assert len(calls) == 1
    env = calls[0][1]
    assert env["MR_MINING_ORDER_NO"] == "1031075"
    assert env["MR_MINING_PLANT"] == "1020"
    assert env["MR_MINING_SNAPSHOT_ID"] == "20261102T031000Z"
    assert env["MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER"] == "true"
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert state["cycle_complete"] is True
    assert state["completed_orders"] == ["1030901", "1031075"]


def test_queue_timeout_keeps_order_incomplete_for_checkpoint_resume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    orders = [{"order_no": "1031075", "plant": "1020"}]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, timeout=kwargs["timeout"])

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=600,
    )
    assert result == 1
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert state["cycle_complete"] is False
    assert state["completed_orders"] == []
    assert state["order_results"]["1031075"]["status"] == "INTERRUPTED_CHECKPOINT_RETAINED"
    assert state["order_results"]["1031075"]["return_code"] == 124


def test_queue_dry_run_does_not_create_state(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    orders_file = _orders_file(tmp_path, [{"order_no": "1031075", "plant": "1020"}])
    state_file = tmp_path / "cache" / "state.json"
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=600,
        dry_run=True,
    )
    assert result == 0
    assert not state_file.exists()
    assert json.loads(capsys.readouterr().out)["orders"][0]["order_no"] == "1031075"


def test_queue_budget_yields_between_orders_and_keeps_same_cycle_resumable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    orders = [
        {"order_no": "1030901", "plant": "1020"},
        {"order_no": "1031075", "plant": "1020"},
    ]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"
    clock = iter([0.0, 0.0, 100.0])
    monkeypatch.setattr(queue.time, "monotonic", lambda: next(clock))
    calls: list[str] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(kwargs["env"]["MR_MINING_ORDER_NO"])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=100,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert result == 0
    assert calls == ["1030901"]
    assert state["cycle_complete"] is False
    assert state["completed_orders"] == ["1030901"]
    assert state["cycle_status"] == "PAUSED_BUDGET_RESUMABLE"
