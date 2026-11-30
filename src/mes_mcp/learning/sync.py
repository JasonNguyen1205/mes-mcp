"""Automatic, durable dispatch of approved canonical knowledge to AnythingLLM."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MES_MCP_ROOT = Path("/home/jason_nguyen/mes-mcp")
MES_ANYTHING_ROOT = Path("/home/jason_nguyen/mes-anything")
PUBLISHER_RUNNER = MES_ANYTHING_ROOT / "scripts" / "knowledge-sync" / "run_publisher.py"
SYNC_SCRIPT = MES_ANYTHING_ROOT / "scripts" / "knowledge-sync" / "sync.py"
EVENT_ROOT = MES_ANYTHING_ROOT / "knowledge" / "manifests" / "auto-sync-events"


def _write_event(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(event, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def trigger_approved_sync(*, run_id: str, promoted_target: Path, rag_root: Path) -> dict[str, Any]:
    """Queue and launch the canonical AnythingLLM sync for an approved promotion.

    Non-production/test RAG roots are deliberately local-only. A missing publisher
    is recorded as BLOCKED rather than silently claiming that downstream sync ran.
    """
    root = rag_root.resolve()
    target = promoted_target.resolve()
    if root != (MES_MCP_ROOT / "rag").resolve():
        return {"status": "NOT_APPLICABLE", "reason": "non-production RAG root"}
    if root not in target.parents or not target.is_file():
        return {"status": "BLOCKED", "reason": "promoted target is outside canonical RAG or missing"}
    if not PUBLISHER_RUNNER.is_file() or not SYNC_SCRIPT.is_file():
        return {"status": "BLOCKED", "reason": "AnythingLLM publisher runner or script is unavailable"}

    content_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    trigger_id = hashlib.sha256(f"{target}:{content_hash}".encode()).hexdigest()[:24]
    event_path = EVENT_ROOT / f"{trigger_id}.json"
    if event_path.is_file():
        previous = json.loads(event_path.read_text(encoding="utf-8"))
        if previous.get("status") in {"QUEUED", "DISPATCHED", "RUNNING", "COMPLETED"}:
            return {"status": previous["status"], "trigger_id": trigger_id, "idempotent": True}

    event = {
        "trigger_id": trigger_id,
        "run_id": run_id,
        "status": "DISPATCHED",
        "target": str(target),
        "sha256": content_hash,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_event(event_path, event)
    log_path = EVENT_ROOT / f"{trigger_id}.log"
    try:
        with log_path.open("ab") as log_file:
            process = subprocess.Popen(
                [sys.executable, str(PUBLISHER_RUNNER), "--trigger-id", trigger_id],
                cwd=str(MES_ANYTHING_ROOT),
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                close_fds=True,
            )
    except OSError as exc:
        event.update(status="BLOCKED", reason=f"publisher launch failed: {type(exc).__name__}")
        _write_event(event_path, event)
        return {"status": "BLOCKED", "trigger_id": trigger_id, "reason": event["reason"]}

    latest = json.loads(event_path.read_text(encoding="utf-8"))
    latest.update(pid=process.pid, log=str(log_path))
    _write_event(event_path, latest)
    return {"status": latest.get("status", "DISPATCHED"), "trigger_id": trigger_id, "pid": process.pid}


def update_sync_event(trigger_id: str | None, status: str, **details: Any) -> None:
    """Update a trigger event without ever recording credentials or payloads."""
    if not trigger_id or not trigger_id.isalnum() or len(trigger_id) != 24:
        return
    path = EVENT_ROOT / f"{trigger_id}.json"
    if not path.is_file():
        return
    try:
        event = json.loads(path.read_text(encoding="utf-8"))
        event.update(status=status, updated_at=datetime.now(timezone.utc).isoformat())
        event.update({key: value for key, value in details.items() if isinstance(value, (str, int, float, bool))})
        _write_event(path, event)
    except (OSError, ValueError, TypeError):
        return
