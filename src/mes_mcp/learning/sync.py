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


def validate_approval_before_dispatch(
    run_id: str,
    target_path: Path,
) -> dict[str, Any]:
    """Pre-dispatch W4 proof-revalidation.

    Returns {"allowed": True, "ledger_verified": bool} when a signed
    approval for *run_id* on *target_path* exists and verifies against the
    authorized public key.  When no ledger or verified signature is found,
    returns {"allowed": False, "reason": <string>}.
    """
    rag_root = (MES_MCP_ROOT / "rag").resolve()
    target = target_path.resolve()
    if rag_root not in target.parents or not target.is_file():
        return {"allowed": False, "reason": "promoted target is outside canonical RAG"}

    try:
        from ..models.apply_gate import ApprovalGate
        gate = ApprovalGate()
        result = gate.verify(
            approval_id=run_id,
            operation="edit_workspace_file",
            target=str(target),
            run_id=run_id,
        )
        return {
            "allowed": result.approved,
            "reason": result.reason if not result.approved else "ledger_verified",
            "ledger_verified": True,
        }
    except FileNotFoundError:
        return {"allowed": False, "reason": "no_approval_ledger_found"}
    except Exception as exc:  # noqa: BLE001
        return {"allowed": False, "reason": f"approval_verification_failed: {type(exc).__name__}"}


def trigger_approved_sync(*, run_id: str, promoted_target: Path, rag_root: Path) -> dict[str, Any]:
    """Queue and launch the canonical AnythingLLM sync for an approved promotion.

    W4 approval gate: proof-revalidation is required before dispatch.  If no
    signed approval exists, dispatch is blocked with reason
    ``no_approved_evidence``.

    AUTO-PUBLISH is DISABLED by default until blockers are resolved (see
    _AUTO_PUBLISH_ENABLED and _AUTO_PUBLISH_BLOCKERS).
    """
    # W4 proof-revalidation
    validation = validate_approval_before_dispatch(run_id, promoted_target)
    if not validation["allowed"]:
        return {
            "status": "BLOCKED",
            "reason": f"W4 approval gate: {validation['reason']}",
            "auto_publish_enabled": _AUTO_PUBLISH_ENABLED,
        }

    # --- AUTO-PUBLISH GATE (default DISABLED) ---
    if not _AUTO_PUBLISH_ENABLED:
        return {
            "status": "BLOCKED",
            "reason": "auto_publish_disabled",
            "blockers": _AUTO_PUBLISH_BLOCKERS,
            "auto_publish_enabled": False,
            "approved_evidence": validation.get("ledger_verified", False),
        }

    # Below runs only when auto-publish is enabled (future state).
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


# ---------------------------------------------------------------------------
# AUTO-PUBLISH configuration (W4) - DISABLED by default
# ---------------------------------------------------------------------------

_AUTO_PUBLISH_ENABLED = False
_AUTO_PUBLISH_BLOCKERS: list[str] = [
    "No applied-approval proof record in process-local store.",
    "Downstream AnythingLLM/Qdrant auth path unresolved (HTTP 403 on recovery-test endpoint).",
    "Idempotent ingestion-retrieval verification not validated end-to-end.",
]
