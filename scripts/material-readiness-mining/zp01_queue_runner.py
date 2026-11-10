#!/usr/bin/env python3
"""Resumable hourly queue for explicitly approved ZP01 material-readiness orders."""

from __future__ import annotations

import argparse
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
ALLOWED_PLANTS = {"1020", "6730"}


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


def _build_child_env(
    order: dict[str, str],
    snapshot_id: str,
    report_root: Path,
) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "MR_MINING_AUTHENTICATED_CLINE_DISPATCH": "1",
            "MR_MINING_ALLOW_EXPLICIT_ZP01_ORDER": "true",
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


def run_queue(
    *,
    orders_file: Path = DEFAULT_ORDERS_FILE,
    state_file: Path = DEFAULT_STATE_FILE,
    report_root: Path = DEFAULT_REPORT_ROOT,
    log_root: Path = DEFAULT_LOG_ROOT,
    budget_seconds: int = 3300,
    dry_run: bool = False,
) -> int:
    if budget_seconds < 60:
        raise ValueError("Queue budget must be at least 60 seconds")
    orders = load_orders(orders_file)
    if dry_run:
        print(json.dumps({"orders": orders, "budget_seconds": budget_seconds}, indent=2))
        return 0

    state_file.parent.mkdir(parents=True, exist_ok=True)
    lock_path = state_file.with_suffix(".lock")
    with lock_path.open("a", encoding="utf-8") as lock_handle:
        try:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("ZP01 queue already active; leaving current worker untouched")
            return 0

        state = _read_state(state_file, orders)
        snapshot_id = str(state["snapshot_id"])
        completed = set(state.get("completed_orders", []))
        run_dir = log_root / snapshot_id
        run_dir.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + budget_seconds
        had_failure = False

        for order in orders:
            order_no = order["order_no"]
            if order_no in completed:
                continue
            remaining = int(deadline - time.monotonic())
            if remaining < 60:
                state["cycle_complete"] = False
                state["cycle_status"] = "PAUSED_BUDGET_RESUMABLE"
                _write_state(state_file, state)
                print(f"Paused before {order_no}; same snapshot {snapshot_id} will resume next cycle")
                return 0

            log_path = run_dir / f"{order_no}.log"
            command = [sys.executable, str(RUNNER_PATH)]
            started = _utc_now()
            try:
                with log_path.open("a", encoding="utf-8") as log_handle:
                    result = subprocess.run(
                        command,
                        cwd=ROOT,
                        env=_build_child_env(order, snapshot_id, report_root),
                        stdout=log_handle,
                        stderr=subprocess.STDOUT,
                        check=False,
                        timeout=remaining,
                    )
                return_code = result.returncode
                status = "COMPLETED" if return_code == 0 else "FAILED"
            except subprocess.TimeoutExpired:
                return_code = 124
                status = "INTERRUPTED_CHECKPOINT_RETAINED"
                had_failure = True

            state.setdefault("order_results", {})[order_no] = {
                "plant": order["plant"],
                "status": status,
                "return_code": return_code,
                "started_at": started,
                "finished_at": _utc_now(),
                "log_path": str(log_path),
            }
            if return_code == 0:
                completed.add(order_no)
                state["completed_orders"] = sorted(completed)
            else:
                had_failure = True
            _write_state(state_file, state)
            if return_code == 124:
                break

        state["cycle_complete"] = len(completed) == len(orders)
        state["cycle_status"] = "COMPLETED" if state["cycle_complete"] else "INCOMPLETE_RESUMABLE"
        _write_state(state_file, state)
        print(
            json.dumps(
                {
                    "snapshot_id": snapshot_id,
                    "completed_orders": len(completed),
                    "total_orders": len(orders),
                    "cycle_complete": state["cycle_complete"],
                    "state_file": str(state_file),
                },
                indent=2,
            )
        )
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
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return run_queue(
        orders_file=args.orders_file,
        state_file=args.state_file,
        report_root=args.report_root,
        log_root=args.log_root,
        budget_seconds=args.budget_seconds,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
