#!/usr/bin/env python3
"""Resumable hourly queue for explicitly approved ZP01 material-readiness orders."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ORDERS_FILE = ROOT / "config/material-readiness/zp01-orders.json"
DEFAULT_STATE_FILE = Path.home() / ".cache/mes-mcp/material-readiness/zp01-queue-state.json"
DEFAULT_REPORT_ROOT = Path(
    "/home/jason_nguyen/mes-anything/outputs/knowledge-discovery/"
    "material-readiness-live-mining/zp01-prpo-fix"
)
DEFAULT_LOG_ROOT = ROOT / "outputs/mes-learning/zp01-queue-runs"
RUNNER_PATH = ROOT / "scripts/material-readiness-mining/runner.py"
RUNNER_LOCK_PATH = Path.home() / ".cache/mes-mcp/material-readiness/runner.lock"
ALLOWED_PLANTS = {"1020", "6730"}
MAX_CONCURRENT_WORKERS = 2
NON_RETRYABLE_BOM_VALIDATION_GATES = {
    "CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED",
}
TERMINAL_REPORT_STATUSES = {
    "COMPLETE_WITH_GAPS",
    "COMPLETE_WITH_VALIDATION_GATES",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _new_snapshot_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def load_orders(path: Path) -> list[dict[str, str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or not payload:
        raise ValueError("ZP01 order file must contain a non-empty JSON array")
    orders: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("Each ZP01 order entry must be an object")
        order_no = str(item.get("order_no") or "").strip()
        plant = str(item.get("plant") or "").strip()
        if not order_no.isdigit() or not order_no.startswith("103") or len(order_no) < 7:
            raise ValueError(f"Invalid explicit ZP01 order number: {order_no!r}")
        if plant not in ALLOWED_PLANTS:
            raise ValueError(f"Unsupported ZP01 plant for this queue: {plant!r}")
        if order_no in seen:
            raise ValueError(f"Duplicate ZP01 order number: {order_no}")
        seen.add(order_no)
        orders.append({"order_no": order_no, "plant": plant})
    return orders


def _read_state(path: Path, orders: list[dict[str, str]]) -> dict[str, Any]:
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("orders") == orders and not state.get("cycle_complete", False):
            return state
    return {
        "snapshot_id": _new_snapshot_id(),
        "orders": orders,
        "completed_orders": [],
        "order_results": {},
        "cycle_complete": False,
        "cycle_started_at": _utc_now(),
        "updated_at": _utc_now(),
    }


def _is_complete_with_validation_gates(report: dict[str, Any]) -> bool:
    """Recognize only known, non-retryable validation gates after all mining scopes finish."""
    if report.get("source_errors"):
        return False
    incomplete = report.get("incomplete_streams")
    if not isinstance(incomplete, list) or not incomplete:
        return False
    if any(
        not isinstance(item, dict)
        or str(item.get("stage") or "").strip().upper() != "BOM"
        or str(item.get("reason") or "").strip().upper() not in NON_RETRYABLE_BOM_VALIDATION_GATES
        for item in incomplete
    ):
        return False
    streams = report.get("streams")
    if not isinstance(streams, dict) or not streams:
        return False
    bom = streams.get("BOM")
    if not isinstance(bom, dict) or not bom.get("scope_complete") or not bom.get("selection_complete"):
        return False
    change_validation = bom.get("change_number_validation") or {}
    status_customizing = bom.get("bom_status_customizing") or {}
    if (
        change_validation.get("status") != "VERIFIED_DATE_AND_OBJECT_ASSOCIATION"
        or not change_validation.get("scope_complete")
        or status_customizing.get("status") != "VERIFIED"
    ):
        return False
    unresolved = set(bom.get("unresolved_validation_gates") or [])
    if not unresolved or not unresolved.issubset(NON_RETRYABLE_BOM_VALIDATION_GATES):
        return False
    for stream in streams.values():
        if isinstance(stream, dict) and stream.get("scope_complete") is False:
            if stream.get("status") != "UNVERIFIED_SOURCE_EXCLUDED":
                return False
    return True


def _read_report_status(report_dir: Path, expected_snapshot_id: str) -> str:
    """Return a fail-closed status for the order's durable snapshot report."""
    report_path = report_dir / "latest.json"
    if not report_path.is_file():
        return "MISSING_REPORT"
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "INVALID_REPORT"
    if not isinstance(report, dict) or report.get("snapshot_id") != expected_snapshot_id:
        return "STALE_REPORT"
    status = str(report.get("status") or "").strip().upper()
    if status == "COMPLETE_WITH_GAPS":
        if report.get("source_errors") or report.get("incomplete_streams"):
            return "PARTIAL"
        return "COMPLETE_WITH_GAPS"
    if status == "PARTIAL" and _is_complete_with_validation_gates(report):
        return "COMPLETE_WITH_VALIDATION_GATES"
    return status or "UNVERIFIED_REPORT"


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = _utc_now()
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temp_path = Path(handle.name)
    temp_path.replace(path)


def _runner_lock_available(lock_path: Path | None = None) -> bool:
    lock_path = lock_path or Path(os.environ.get("MR_MINING_RUNNER_LOCK_PATH", str(RUNNER_LOCK_PATH)))
    lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with lock_path.open("a+") as lock_handle:
        try:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
    return True


def _wait_for_runner_lock(deadline: float, lock_path: Path | None = None) -> bool:
    lock_path = lock_path or Path(os.environ.get("MR_MINING_RUNNER_LOCK_PATH", str(RUNNER_LOCK_PATH)))
    while time.monotonic() < deadline:
        if _runner_lock_available(lock_path):
            return True
        print("Waiting for the current single-order miner to release runner.lock", flush=True)
        time.sleep(min(5.0, max(0.1, deadline - time.monotonic())))
    return _runner_lock_available(lock_path)


def _build_child_env(
    order: dict[str, str],
    snapshot_id: str,
    report_root: Path,
    state_file: Path = DEFAULT_STATE_FILE,
) -> dict[str, str]:
    env = os.environ.copy()
    worker_lock = state_file.parent / "worker-locks" / f"{order['order_no']}.lock"
    worker_lock.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    env.update(
        {
            "MR_MINING_AUTHENTICATED_CLINE_DISPATCH": "1",
            "MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER": "true",
            "MR_MINING_QUEUE_CHILD": "1",
            "MR_MINING_QUEUE_LOCK_PATH": str(state_file.with_suffix(".lock").resolve()),
            "MR_MINING_RUNNER_LOCK_PATH": str(worker_lock.resolve()),
            "MR_MINING_ORDER_NO": order["order_no"],
            "MR_MINING_PLANT": order["plant"],
            "MR_MINING_SNAPSHOT_ID": snapshot_id,
            "MR_MINING_REPORT_DIR": str(report_root / order["order_no"]),
            "MES_MCP_ES_ENABLED": "true",
        }
    )
    env.pop("MR_MINING_ALLOW_LEGACY_RANDOM_DISCOVERY", None)
    env.pop("MR_MINING_ALLOW_MANUAL_TEST_OVERRIDE", None)
    return env


def _run_order(
    *, order: dict[str, str], snapshot_id: str, report_root: Path,
    run_dir: Path, state_file: Path, deadline: float,
) -> dict[str, Any]:
    """Run one isolated order worker; durable page checkpoints remain resumable."""
    order_no = order["order_no"]
    remaining = int(deadline - time.monotonic())
    if remaining < 60:
        return {
            "plant": order["plant"], "status": "PAUSED_BUDGET_RESUMABLE",
            "return_code": None, "report_status": "NOT_STARTED",
            "started_at": None, "finished_at": _utc_now(),
            "log_path": str(run_dir / f"{order_no}.log"),
        }
    log_path = run_dir / f"{order_no}.log"
    command = [sys.executable, str(RUNNER_PATH)]
    started = _utc_now()
    child_env = _build_child_env(order, snapshot_id, report_root, state_file)
    try:
        with log_path.open("a", encoding="utf-8") as log_handle:
            result = subprocess.run(
                command, cwd=ROOT, env=child_env,
                stdout=log_handle, stderr=subprocess.STDOUT,
                check=False, timeout=remaining,
            )
        return_code = result.returncode
        if return_code == 0:
            report_status = _read_report_status(Path(child_env["MR_MINING_REPORT_DIR"]), snapshot_id)
            status = {
                "COMPLETE_WITH_GAPS": "COMPLETED",
                "COMPLETE_WITH_VALIDATION_GATES": "COMPLETED_WITH_VALIDATION_GATES",
            }.get(report_status, f"INCOMPLETE_{report_status}")
        else:
            report_status = _read_report_status(Path(child_env["MR_MINING_REPORT_DIR"]), snapshot_id)
            status = "FAILED"
    except subprocess.TimeoutExpired:
        return_code = 124
        report_status = _read_report_status(Path(child_env["MR_MINING_REPORT_DIR"]), snapshot_id)
        status = "INTERRUPTED_CHECKPOINT_RETAINED"
    return {
        "plant": order["plant"], "status": status,
        "return_code": return_code, "report_status": report_status,
        "started_at": started, "finished_at": _utc_now(),
        "log_path": str(log_path),
    }


def run_queue(
    *,
    orders_file: Path = DEFAULT_ORDERS_FILE,
    state_file: Path = DEFAULT_STATE_FILE,
    report_root: Path = DEFAULT_REPORT_ROOT,
    log_root: Path = DEFAULT_LOG_ROOT,
    budget_seconds: int = 3300,
    max_workers: int = 2,
    dry_run: bool = False,
) -> int:
    """Run approved orders concurrently with isolated runner locks and shared WAL checkpoints."""
    if budget_seconds < 60:
        raise ValueError("Queue budget must be at least 60 seconds")
    if (
        isinstance(max_workers, bool)
        or not isinstance(max_workers, int)
        or not 1 <= max_workers <= MAX_CONCURRENT_WORKERS
    ):
        raise ValueError(f"max_workers must be between 1 and {MAX_CONCURRENT_WORKERS}")
    orders = load_orders(orders_file)
    if dry_run:
        print(json.dumps({"orders": orders, "budget_seconds": budget_seconds, "max_workers": max_workers}, indent=2))
        return 0

    state_file.parent.mkdir(parents=True, exist_ok=True)
    queue_lock_path = state_file.with_suffix(".lock")
    with queue_lock_path.open("a", encoding="utf-8") as queue_lock:
        try:
            fcntl.flock(queue_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("ZP01 coordinator already active; leaving current workers untouched")
            return 0

        state = _read_state(state_file, orders)
        snapshot_id = str(state["snapshot_id"])
        completed = set(state.get("completed_orders", []))
        for order in orders:
            order_no = order["order_no"]
            report_status = _read_report_status(report_root / order_no, snapshot_id)
            if report_status in TERMINAL_REPORT_STATUSES:
                completed.add(order_no)
                result = state.setdefault("order_results", {}).setdefault(order_no, {})
                result["status"] = (
                    "COMPLETED_WITH_VALIDATION_GATES"
                    if report_status == "COMPLETE_WITH_VALIDATION_GATES" else "COMPLETED"
                )
                result["report_status"] = report_status
            elif order_no in completed:
                completed.discard(order_no)
                result = state.setdefault("order_results", {}).setdefault(order_no, {})
                result["status"] = f"INCOMPLETE_{report_status}_REQUIRES_RETRY"
                result["report_status"] = report_status
        state["completed_orders"] = sorted(completed)
        state["active_orders"] = []  # old active entries are resumable after process loss
        run_dir = log_root / snapshot_id
        run_dir.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + budget_seconds
        had_failure = False

        # Hold the canonical runner lock as coordinator so an hourly single-order
        # miner cannot overlap this worker pool. Each child receives its own lock.
        global_lock_path = Path(os.environ.get("MR_MINING_RUNNER_LOCK_PATH", str(RUNNER_LOCK_PATH)))
        if not _wait_for_runner_lock(deadline):
            state["cycle_complete"] = False
            state["cycle_status"] = "PAUSED_WAITING_FOR_RUNNER_LOCK"
            _write_state(state_file, state)
            return 0
        global_lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with global_lock_path.open("a+") as coordinator_lock:
            try:
                fcntl.flock(coordinator_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                state["cycle_complete"] = False
                state["cycle_status"] = "PAUSED_WAITING_FOR_RUNNER_LOCK"
                _write_state(state_file, state)
                return 0
            pending = [order for order in orders if order["order_no"] not in completed]
            state["cycle_status"] = "RUNNING_PARALLEL"
            state["max_workers"] = max_workers
            _write_state(state_file, state)
            with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="mr-order") as pool:
                futures = {
                    pool.submit(
                        _run_order, order=order, snapshot_id=snapshot_id,
                        report_root=report_root, run_dir=run_dir,
                        state_file=state_file, deadline=deadline,
                    ): order for order in pending
                }
                state["active_orders"] = [order["order_no"] for order in pending]
                _write_state(state_file, state)
                for future in as_completed(futures):
                    order = futures[future]
                    order_no = order["order_no"]
                    try:
                        result = future.result()
                    except Exception as exc:  # defensive worker isolation
                        result = {
                            "plant": order["plant"], "status": "FAILED_WORKER_EXCEPTION",
                            "return_code": None, "report_status": "UNVERIFIED",
                            "started_at": None, "finished_at": _utc_now(),
                            "log_path": str(run_dir / f"{order_no}.log"),
                            "error": f"{type(exc).__name__}: {exc}"[:500],
                        }
                    state.setdefault("order_results", {})[order_no] = result
                    state["active_orders"] = [item for item in state.get("active_orders", []) if item != order_no]
                    if (
                        result["status"] == "COMPLETED"
                        and result["report_status"] == "COMPLETE_WITH_GAPS"
                    ) or (
                        result["status"] == "COMPLETED_WITH_VALIDATION_GATES"
                        and result["report_status"] == "COMPLETE_WITH_VALIDATION_GATES"
                    ):
                        completed.add(order_no)
                    elif result["status"] == "PAUSED_BUDGET_RESUMABLE":
                        state["cycle_status"] = "PAUSED_BUDGET_RESUMABLE"
                    else:
                        had_failure = True
                    state["completed_orders"] = sorted(completed)
                    _write_state(state_file, state)
            state["active_orders"] = []
            state["cycle_complete"] = len(completed) == len(orders)
            if state["cycle_complete"]:
                has_validation_gates = any(
                    state.get("order_results", {}).get(order_no, {}).get("report_status")
                    == "COMPLETE_WITH_VALIDATION_GATES"
                    for order_no in completed
                )
                state["cycle_status"] = (
                    "COMPLETED_WITH_VALIDATION_GATES" if has_validation_gates else "COMPLETED"
                )
            else:
                state["cycle_status"] = (
                    "PAUSED_BUDGET_RESUMABLE"
                    if any(item.get("status") == "PAUSED_BUDGET_RESUMABLE" for item in state.get("order_results", {}).values())
                    else "INCOMPLETE_RESUMABLE"
                )
            _write_state(state_file, state)
            print(json.dumps({
                "snapshot_id": snapshot_id,
                "completed_orders": len(completed),
                "total_orders": len(orders),
                "active_orders": state["active_orders"],
                "max_workers": max_workers,
                "cycle_complete": state["cycle_complete"],
                "cycle_status": state["cycle_status"],
                "state_file": str(state_file),
            }, indent=2))
            return 1 if had_failure else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders-file", type=Path, default=DEFAULT_ORDERS_FILE)
    parser.add_argument("--state-file", type=Path, default=DEFAULT_STATE_FILE)
    parser.add_argument("--report-root", type=Path, default=DEFAULT_REPORT_ROOT)
    parser.add_argument("--log-root", type=Path, default=DEFAULT_LOG_ROOT)
    parser.add_argument(
        "--budget-seconds",
        type=int,
        default=int(os.environ.get("MR_MINING_QUEUE_BUDGET_SECONDS", "3300")),
    )
    parser.add_argument("--max-workers", type=int, default=int(os.environ.get("MR_MINING_MAX_WORKERS", "2")))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return run_queue(
        orders_file=args.orders_file,
        state_file=args.state_file,
        report_root=args.report_root,
        log_root=args.log_root,
        budget_seconds=args.budget_seconds,
        max_workers=args.max_workers,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
