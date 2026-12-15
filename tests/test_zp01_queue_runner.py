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


@pytest.fixture(autouse=True)
def isolate_runner_lock_for_tests(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MR_MINING_RUNNER_LOCK_PATH", str(tmp_path / "runner.lock"))


def _write_report(env: dict[str, str], status: str = "COMPLETE_WITH_GAPS", **extra: Any) -> None:
    report_dir = Path(env["MR_MINING_REPORT_DIR"])
    report_dir.mkdir(parents=True, exist_ok=True)
    payload = {"snapshot_id": env["MR_MINING_SNAPSHOT_ID"], "status": status, **extra}
    (report_dir / "latest.json").write_text(json.dumps(payload), encoding="utf-8")


def _orders_file(tmp_path: Path, orders: list[dict[str, str]]) -> Path:
    path = tmp_path / "orders.json"
    path.write_text(json.dumps(orders), encoding="utf-8")
    return path


def test_queue_waits_for_active_single_order_runner_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lock_path = tmp_path / "runner.lock"
    lock_handle = lock_path.open("a+")
    queue.fcntl.flock(lock_handle.fileno(), queue.fcntl.LOCK_EX | queue.fcntl.LOCK_NB)
    sleep_calls: list[float] = []

    def release_after_wait(seconds: float) -> None:
        sleep_calls.append(seconds)
        queue.fcntl.flock(lock_handle.fileno(), queue.fcntl.LOCK_UN)

    monkeypatch.setattr(queue.time, "sleep", release_after_wait)
    try:
        assert queue._runner_lock_available(lock_path) is False
        assert queue._wait_for_runner_lock(queue.time.monotonic() + 10, lock_path) is True
        assert sleep_calls
    finally:
        lock_handle.close()


def test_queue_child_env_marks_queue_ownership_and_lock_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    state_file = tmp_path / "cache" / "state.json"
    env = queue._build_child_env(
        {"order_no": "1031075", "plant": "1020"},
        "20261112T085920Z",
        tmp_path / "reports",
        state_file,
    )
    assert env["MR_MINING_QUEUE_CHILD"] == "1"
    assert env["MR_MINING_QUEUE_LOCK_PATH"] == str(state_file.with_suffix(".lock").resolve())
    assert env["MR_MINING_RUNNER_LOCK_PATH"].endswith("worker-locks/1031075.lock")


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


def _validation_gated_report_payload(snapshot_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "snapshot_id": snapshot_id,
        "status": "PARTIAL",
        "source_errors": [],
        "incomplete_streams": [{
            "stage": "BOM",
            "reason": "CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED",
        }],
        "streams": {
            "BOM": {
                "scope_complete": True,
                "selection_complete": True,
                "unresolved_validation_gates": [
                    "CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED"
                ],
                "change_number_validation": {
                    "status": "VERIFIED_DATE_AND_OBJECT_ASSOCIATION",
                    "scope_complete": True,
                },
                "bom_status_customizing": {"status": "VERIFIED"},
            },
            "PRODUCTION_PLAN": {
                "scope_complete": False,
                "status": "UNVERIFIED_SOURCE_EXCLUDED",
            },
        },
    }
    payload.update(overrides)
    return payload


def test_read_report_status_accepts_only_known_complete_bom_validation_gate(tmp_path: Path) -> None:
    report_dir = tmp_path / "1031234"
    report_dir.mkdir()
    report = _validation_gated_report_payload("snapshot-validation-gate")
    (report_dir / "latest.json").write_text(json.dumps(report), encoding="utf-8")
    assert queue._read_report_status(report_dir, "snapshot-validation-gate") == "COMPLETE_WITH_VALIDATION_GATES"

    unknown_gate = _validation_gated_report_payload(
        "snapshot-validation-gate",
        incomplete_streams=[{"stage": "BOM", "reason": "UNKNOWN_BOM_GATE"}],
    )
    (report_dir / "latest.json").write_text(json.dumps(unknown_gate), encoding="utf-8")
    assert queue._read_report_status(report_dir, "snapshot-validation-gate") == "PARTIAL"

    failed_scope = _validation_gated_report_payload(
        "snapshot-validation-gate",
        streams={
            "BOM": {
                "scope_complete": False,
                "selection_complete": True,
                "unresolved_validation_gates": ["CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED"],
                "change_number_validation": {"status": "VERIFIED_DATE_AND_OBJECT_ASSOCIATION", "scope_complete": True},
                "bom_status_customizing": {"status": "VERIFIED"},
            },
        },
    )
    (report_dir / "latest.json").write_text(json.dumps(failed_scope), encoding="utf-8")
    assert queue._read_report_status(report_dir, "snapshot-validation-gate") == "PARTIAL"


def test_queue_discovers_validation_gated_report_without_restarting_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    orders = [{"order_no": "1031234", "plant": "6730"}]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"
    state_file.parent.mkdir()
    state_file.write_text(json.dumps({
        "snapshot_id": "snapshot-validation-gate",
        "orders": orders,
        "completed_orders": [],
        "order_results": {},
        "cycle_complete": False,
    }), encoding="utf-8")
    report_dir = tmp_path / "reports" / "1031234"
    report_dir.mkdir(parents=True)
    (report_dir / "latest.json").write_text(
        json.dumps(_validation_gated_report_payload("snapshot-validation-gate")),
        encoding="utf-8",
    )

    def unexpected_worker(**kwargs: Any) -> dict[str, Any]:
        raise AssertionError("complete validation-gated report must not restart mining")

    monkeypatch.setattr(queue, "_run_order", unexpected_worker)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=600,
        max_workers=1,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert result == 0
    assert state["cycle_complete"] is True
    assert state["cycle_status"] == "COMPLETED_WITH_VALIDATION_GATES"
    assert state["completed_orders"] == ["1031234"]
    assert state["order_results"]["1031234"]["status"] == "COMPLETED_WITH_VALIDATION_GATES"
    assert state["order_results"]["1031234"]["report_status"] == "COMPLETE_WITH_VALIDATION_GATES"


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
    report_root = tmp_path / "reports"
    _write_report({"MR_MINING_REPORT_DIR": str(report_root / "1030901"), "MR_MINING_SNAPSHOT_ID": "20261102T031000Z"})
    calls: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append((command, kwargs["env"]))
        _write_report(kwargs["env"])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=report_root,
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


def test_queue_does_not_mark_partial_snapshot_complete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    orders = [{"order_no": "1031075", "plant": "1020"}]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        _write_report(kwargs["env"], "PARTIAL", source_errors=[{"stage": "EKPO"}])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=600,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert result == 1
    assert state["cycle_complete"] is False
    assert state["completed_orders"] == []
    assert state["order_results"]["1031075"]["status"] == "INCOMPLETE_PARTIAL"
    assert state["order_results"]["1031075"]["report_status"] == "PARTIAL"


def test_queue_requires_exact_snapshot_report_before_marking_complete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    orders = [{"order_no": "1031075", "plant": "1020"}]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=600,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert result == 1
    assert state["cycle_complete"] is False
    assert state["completed_orders"] == []
    assert state["order_results"]["1031075"]["report_status"] == "MISSING_REPORT"


def test_queue_retries_old_completed_order_when_its_report_is_partial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    orders = [{"order_no": "1030901", "plant": "1020"}]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"
    snapshot_id = "20261102T031000Z"
    state_file.parent.mkdir(parents=True)
    state_file.write_text(
        json.dumps({"snapshot_id": snapshot_id, "orders": orders, "completed_orders": ["1030901"], "order_results": {"1030901": {"status": "COMPLETED"}}, "cycle_complete": False}),
        encoding="utf-8",
    )
    report_root = tmp_path / "reports"
    _write_report({"MR_MINING_REPORT_DIR": str(report_root / "1030901"), "MR_MINING_SNAPSHOT_ID": snapshot_id}, "PARTIAL")
    calls: list[str] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(kwargs["env"]["MR_MINING_ORDER_NO"])
        _write_report(kwargs["env"], "COMPLETE_WITH_GAPS")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=report_root,
        log_root=tmp_path / "logs",
        budget_seconds=600,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert result == 0
    assert calls == ["1030901"]
    assert state["completed_orders"] == ["1030901"]
    assert state["order_results"]["1030901"]["report_status"] == "COMPLETE_WITH_GAPS"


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


def test_queue_rejects_worker_pool_above_shared_db_link_cap(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="between 1 and 2"):
        queue.run_queue(
            orders_file=tmp_path / "missing-orders.json",
            state_file=tmp_path / "state.json",
            report_root=tmp_path / "reports",
            log_root=tmp_path / "logs",
            budget_seconds=600,
            max_workers=3,
            dry_run=True,
        )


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
    monkeypatch.setattr(queue, "_wait_for_runner_lock", lambda deadline: True)
    calls: list[str] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(kwargs["env"]["MR_MINING_ORDER_NO"])
        _write_report(kwargs["env"])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file,
        state_file=state_file,
        report_root=tmp_path / "reports",
        log_root=tmp_path / "logs",
        budget_seconds=100,
        max_workers=1,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert result == 0
    assert calls == ["1030901"]
    assert state["cycle_complete"] is False
    assert state["completed_orders"] == ["1030901"]
    assert state["cycle_status"] == "PAUSED_BUDGET_RESUMABLE"


def test_queue_runs_orders_concurrently_with_isolated_runner_locks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from threading import Barrier

    orders = [
        {"order_no": "1031075", "plant": "1020"},
        {"order_no": "1031364", "plant": "6730"},
    ]
    orders_file = _orders_file(tmp_path, orders)
    state_file = tmp_path / "cache" / "state.json"
    rendezvous = Barrier(2)
    seen: list[tuple[str, str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        env = kwargs["env"]
        rendezvous.wait(timeout=3)  # both child invocations must be live at once
        seen.append((env["MR_MINING_ORDER_NO"], env["MR_MINING_RUNNER_LOCK_PATH"]))
        _write_report(env)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    result = queue.run_queue(
        orders_file=orders_file, state_file=state_file,
        report_root=tmp_path / "reports", log_root=tmp_path / "logs",
        budget_seconds=600, max_workers=2,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert result == 0
    assert {item[0] for item in seen} == {"1031075", "1031364"}
    assert len({item[1] for item in seen}) == 2
    assert state["completed_orders"] == ["1031075", "1031364"]
    assert state["cycle_complete"] is True
