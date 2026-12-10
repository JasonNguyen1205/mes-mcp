from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastmcp import FastMCP

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.agent import (
    WorkspaceWriteOperation,
    WorkspaceWritePolicy,
    WorkspaceWriteRequest,
    WorkspaceWriteResult,
    WorkspaceWriteStatus,
)
from ..models.audit import AuditAction, AuditRecord
from ..models.library import ToolDescriptor
from ..models.runtime import AgentBootstrap, IntegrationEntrypoint, RuntimeContract
from ..models.thinking import ThinkingSession, ThinkingSessionStatus, ThinkingStep
from ..models.workspace import (
    WorkspacePlan,
    WorkspacePlanStatus,
    WorkspacePlanStep,
    WorkspaceSnapshot,
    WorkspaceSnapshotFile,
)
from ..runtime.workspace_memory import memory_store
from ..tool_metadata import register_tool
from .models import _default_session_policy, _model_strategy

_APPROVALS: dict[str, WorkspaceWriteRequest] = {}
_THINKING_SESSIONS: dict[str, ThinkingSession] = {}
_AUDIT_CACHE: list[AuditRecord] = []
_WORKSPACE_PLANS: dict[str, WorkspacePlan] = {}


def _workspace_root() -> Path:
    return Path.cwd().resolve()


def _state_dir() -> Path:
    path = _workspace_root() / ".mes_mcp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _audit_path() -> Path:
    return _state_dir() / "audit.jsonl"


def _plans_path() -> Path:
    return _state_dir() / "plans.json"


def _backups_dir() -> Path:
    path = _state_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_path(path: str) -> Path:
    root = _workspace_root()
    candidate = (root / path).resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError("Path must stay within the current workspace root.")
    return candidate


def _policy(settings: AppSettings) -> WorkspaceWritePolicy:
    return WorkspaceWritePolicy(
        mode=settings.write_policy,
        max_bytes=settings.write_max_bytes,
        allow_new_files=settings.write_allow_new_files,
        allow_patch_apply=settings.write_allow_patch_apply,
    )


def _now() -> datetime:
    return datetime.now(tz=UTC)


def _event_id() -> str:
    return uuid4().hex[:16]


def _approval_id() -> str:
    return uuid4().hex[:12]


def _session_id() -> str:
    return uuid4().hex[:12]


def _preview_text(text: str, limit: int = 1600) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...<truncated>"


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record_audit(
    *,
    action: AuditAction,
    target: str,
    status: str,
    summary: str,
    actor: str = "agent",
    approval_id: str | None = None,
    session_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditRecord:
    record = AuditRecord(
        event_id=_event_id(),
        action=action,
        target=target,
        status=status,
        created_at=_now(),
        actor=actor,
        approval_id=approval_id,
        session_id=session_id,
        summary=summary,
        details=details or {},
    )
    _AUDIT_CACHE.append(record)
    with _audit_path().open("a", encoding="utf-8") as handle:
        handle.write(record.model_dump_json())
        handle.write("\n")
    return record


def _load_plans() -> dict[str, WorkspacePlan]:
    path = _plans_path()
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    plans: dict[str, WorkspacePlan] = {}
    for item in payload if isinstance(payload, list) else []:
        try:
            plan = WorkspacePlan.model_validate(item)
        except Exception:
            continue
        plans[plan.plan_id] = plan
    return plans


def _save_plans() -> None:
    path = _plans_path()
    payload = [plan.model_dump(mode="json") for plan in sorted(_WORKSPACE_PLANS.values(), key=lambda item: item.updated_at, reverse=True)]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


_WORKSPACE_PLANS.update(_load_plans())


def _store_request(
    *,
    operation: WorkspaceWriteOperation,
    target: str,
    summary: str,
    preview: str,
) -> WorkspaceWriteRequest:
    request = WorkspaceWriteRequest(
        approval_id=_approval_id(),
        operation=operation,
        target=target,
        summary=summary,
        status="pending",
        created_at=_now(),
        preview=preview,
    )
    _APPROVALS[request.approval_id] = request
    _record_audit(
        action="write.request",
        target=target,
        status="pending",
        summary=summary,
        approval_id=request.approval_id,
        details={"operation": operation, "preview": preview},
    )
    return request


def _get_request(approval_id: str) -> WorkspaceWriteRequest:
    request = _APPROVALS.get(approval_id)
    if request is None:
        raise KeyError(f"Unknown approval_id: {approval_id}")
    return request


def _update_request(approval_id: str, **changes: Any) -> WorkspaceWriteRequest:
    request = _get_request(approval_id)
    updated = request.model_copy(update=changes)
    _APPROVALS[approval_id] = updated
    return updated


def _is_auto_approved(settings: AppSettings) -> bool:
    return settings.write_auto_approve or settings.write_policy == "auto_approve"


def _is_approved(approval_id: str | None, settings: AppSettings) -> bool:
    if _is_auto_approved(settings):
        return True
    if approval_id is None:
        return False
    request = _APPROVALS.get(approval_id)
    return request is not None and request.status == "approved"


def _file_preview(path: Path, previous: str | None, content: str) -> tuple[str, list[dict[str, Any]]]:
    relative = str(path.relative_to(_workspace_root()))
    diff = "".join(
        difflib.unified_diff(
            previous.splitlines(keepends=True) if previous is not None else [],
            content.splitlines(keepends=True),
            fromfile=f"a/{relative}" if previous is not None else "/dev/null",
            tofile=f"b/{relative}",
        )
    )
    if not diff:
        diff = "(no textual diff)"
    summary = "\n".join(
        [
            f"target: {relative}",
            f"bytes: {len(content.encode('utf-8'))}",
            f"sha256: {_hash_bytes(content.encode('utf-8'))}",
            "diff:",
            _preview_text(diff),
        ]
    )
    rollback = []
    if previous is not None:
        rollback.append(
            {
                "target": relative,
                "rollback_strategy": "restore_backup_file",
            }
        )
    return summary, rollback


def _patch_preview(patch: str) -> dict[str, Any]:
    targets: list[str] = []
    hunks: list[str] = []
    for line in patch.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            hunks.append(line)
            match = re.match(r"^[+-]{3} [ab]/(.+)$", line)
            if match:
                targets.append(match.group(1))
        elif line.startswith("@@"):
            hunks.append(line)

    targets = sorted(set(targets))
    return {
        "target_count": len(targets),
        "targets": targets,
        "preview": _preview_text(patch),
        "summary": "\n".join(
            [
                f"targets: {', '.join(targets) if targets else 'workspace'}",
                f"bytes: {len(patch.encode('utf-8'))}",
                "patch:",
                _preview_text("\n".join(hunks) if hunks else patch),
            ]
        ),
    }


def _list_files(root: Path, max_depth: int, limit: int) -> list[str]:
    items: list[str] = []
    for file_path in sorted(root.rglob("*")):
        if len(items) >= limit:
            break
        if not file_path.is_file():
            continue
        depth = len(file_path.relative_to(root).parts)
        if depth > max_depth:
            continue
        items.append(str(file_path.relative_to(root)))
    return items


def _search_with_rg(pattern: str, root: Path, limit: int) -> list[dict[str, object]]:
    if shutil.which("rg") is None:
        return []

    result = subprocess.run(
        [
            "rg",
            "-n",
            "--no-heading",
            "--color",
            "never",
            pattern,
            str(root),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    matches: list[dict[str, object]] = []
    for raw_line in result.stdout.splitlines():
        if len(matches) >= limit:
            break
        parts = raw_line.split(":", 3)
        if len(parts) < 3:
            continue
        file_path, line_number, text = parts[0], parts[1], parts[-1]
        matches.append(
            {
                "path": str(Path(file_path).resolve().relative_to(root)),
                "line": int(line_number),
                "text": text,
            }
        )
    return matches


def _search_with_python(pattern: str, root: Path, limit: int) -> list[dict[str, object]]:
    needle = re.compile(pattern)
    matches: list[dict[str, object]] = []
    for file_path in sorted(root.rglob("*")):
        if len(matches) >= limit:
            break
        if not file_path.is_file():
            continue
        try:
            text = file_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_number, line in enumerate(text.splitlines(), start=1):
            if needle.search(line):
                matches.append(
                    {
                        "path": str(file_path.relative_to(root)),
                        "line": line_number,
                        "text": line,
                    }
                )
                if len(matches) >= limit:
                    break
    return matches


def _write_text_file(path: Path, content: str, create_parents: bool) -> dict[str, Any]:
    if create_parents:
        path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.parent.exists():
        raise FileNotFoundError(f"Parent directory does not exist: {path.parent}")

    previous = path.read_text(encoding="utf-8") if path.exists() else None
    summary, rollback = _file_preview(path, previous, content)
    path.write_text(content, encoding="utf-8")

    backup_path = None
    if previous is not None:
        backup_root = _backups_dir() / _event_id()
        backup_root.mkdir(parents=True, exist_ok=True)
        backup_path = backup_root / path.name
        backup_path.write_text(previous, encoding="utf-8")

    return {
        "bytes_written": len(content.encode("utf-8")),
        "preview": summary,
        "rollback": {
            "backup_path": str(backup_path) if backup_path else None,
            "strategy": "restore_backup_file" if backup_path else "delete_created_file",
            "backup_created": backup_path is not None,
            "targets": rollback,
        },
        "sha256": _hash_bytes(content.encode("utf-8")),
    }


def _apply_patch(root: Path, patch: str) -> dict[str, Any]:
    if shutil.which("git") is None:
        raise RuntimeError("The git executable is required for apply_patch_workspace.")

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".diff", delete=False) as handle:
        handle.write(patch)
        patch_file = Path(handle.name)

    try:
        check = subprocess.run(
            ["git", "apply", "--check", "--unsafe-paths", str(patch_file)],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
        )
        if check.returncode != 0:
            output = "\n".join(
                part for part in [check.stdout.strip(), check.stderr.strip()] if part
            )
            return {
                "applied": False,
                "output": output,
                "preview": _patch_preview(patch),
                "rollback": {"strategy": "no_changes_applied", "targets": []},
                "touched_files": [],
            }

        touched = _patch_preview(patch)["targets"]
        backup_root = _backups_dir() / _event_id()
        backup_root.mkdir(parents=True, exist_ok=True)
        backup_targets: list[str] = []
        for relative in touched:
            candidate = _safe_path(relative)
            if candidate.exists() and candidate.is_file():
                backup_candidate = backup_root / candidate.name
                backup_candidate.write_text(candidate.read_text(encoding="utf-8"), encoding="utf-8")
                backup_targets.append(str(backup_candidate))

        result = subprocess.run(
            [
                "git",
                "apply",
                "--whitespace=nowarn",
                "--unsafe-paths",
                str(patch_file),
            ],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
        )
        output = "\n".join(
            part for part in [result.stdout.strip(), result.stderr.strip()] if part
        )
        applied = result.returncode == 0
        return {
            "applied": applied,
            "output": output,
            "preview": _patch_preview(patch),
            "rollback": {
                "strategy": "restore_backup_files",
                "backup_dir": str(backup_root),
                "backup_targets": backup_targets,
                "targets": touched,
            },
            "touched_files": touched,
        }
    finally:
        patch_file.unlink(missing_ok=True)


def _serialize_request(request: WorkspaceWriteRequest) -> dict[str, object]:
    return request.model_dump(mode="json")


def _approval_pending_response(
    request: WorkspaceWriteRequest,
    *,
    policy: WorkspaceWritePolicy,
    notes: list[str] | None = None,
) -> dict[str, object]:
    payload = _serialize_request(request)
    payload["policy"] = policy.model_dump()
    payload["applied"] = False
    payload["requires_approval"] = True
    payload["notes"] = notes or ["Approval required before applying this workspace write."]
    return payload


def _thinking_summary(session: ThinkingSession) -> dict[str, Any]:
    return {
        "session_id": session.session_id,
        "objective": session.objective,
        "status": session.status,
        "summary": session.summary,
        "confidence": session.confidence,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
        "observations": session.observations,
        "assumptions": session.assumptions,
        "hypotheses": session.hypotheses,
        "decisions": session.decisions,
        "next_actions": session.next_actions,
        "evidence": session.evidence,
        "steps": [step.model_dump(mode="json") for step in session.steps],
    }


def _resolve_thinking_session_id(session_id: str) -> str | None:
    """Resolve the documented `current` alias to the newest active session."""
    requested = str(session_id or "").strip()
    if not requested:
        return None
    if requested.lower() != "current":
        return requested
    active = [
        session for session in _THINKING_SESSIONS.values()
        if str(session.status).lower() == "active"
    ]
    if not active:
        return None
    return max(active, key=lambda item: item.updated_at).session_id


def _store_thinking_session(
    *,
    objective: str,
    summary: str,
    confidence: float,
    status: ThinkingSessionStatus = "active",
    observations: list[str] | None = None,
    assumptions: list[str] | None = None,
    hypotheses: list[str] | None = None,
    decisions: list[str] | None = None,
    next_actions: list[str] | None = None,
    evidence: list[str] | None = None,
) -> ThinkingSession:
    session = ThinkingSession(
        session_id=_session_id(),
        objective=objective,
        status=status,
        summary=summary,
        confidence=confidence,
        created_at=_now(),
        updated_at=_now(),
        observations=observations or [],
        assumptions=assumptions or [],
        hypotheses=hypotheses or [],
        decisions=decisions or [],
        next_actions=next_actions or [],
        evidence=evidence or [],
        steps=[],
    )
    _THINKING_SESSIONS[session.session_id] = session
    _record_audit(
        action="thinking.start",
        target=objective,
        status=status,
        summary=summary,
        session_id=session.session_id,
        details={"confidence": confidence},
    )
    return session


def _update_thinking_session(
    session_id: str,
    *,
    status: ThinkingSessionStatus | None = None,
    summary: str | None = None,
    confidence: float | None = None,
    observation: str | None = None,
    assumption: str | None = None,
    hypothesis: str | None = None,
    decision: str | None = None,
    next_action: str | None = None,
    evidence: str | None = None,
) -> ThinkingSession:
    session = _THINKING_SESSIONS.get(session_id)
    if session is None:
        raise KeyError(f"Unknown session_id: {session_id}")

    updates: dict[str, Any] = {"updated_at": _now()}
    if status is not None:
        updates["status"] = status
    if summary is not None:
        updates["summary"] = summary
    if confidence is not None:
        updates["confidence"] = confidence

    updated = session.model_copy(update=updates)
    if observation is not None:
        updated.observations.append(observation)
        updated.steps.append(ThinkingStep(kind="observation", text=observation, created_at=_now()))
    if assumption is not None:
        updated.assumptions.append(assumption)
        updated.steps.append(ThinkingStep(kind="assumption", text=assumption, created_at=_now()))
    if hypothesis is not None:
        updated.hypotheses.append(hypothesis)
        updated.steps.append(ThinkingStep(kind="hypothesis", text=hypothesis, created_at=_now()))
    if decision is not None:
        updated.decisions.append(decision)
        updated.steps.append(ThinkingStep(kind="decision", text=decision, created_at=_now()))
    if next_action is not None:
        updated.next_actions.append(next_action)
        updated.steps.append(ThinkingStep(kind="next_action", text=next_action, created_at=_now()))
    if evidence is not None:
        updated.evidence.append(evidence)
    updated.updated_at = _now()

    _THINKING_SESSIONS[session_id] = updated
    _record_audit(
        action="thinking.update",
        target=updated.objective,
        status=updated.status,
        summary=updated.summary,
        session_id=session_id,
        details={
            "confidence": updated.confidence,
            "new_steps": [step.model_dump(mode="json") for step in updated.steps[-5:]],
        },
    )
    return updated


def _complete_thinking_session(session_id: str, summary: str | None = None) -> ThinkingSession:
    session = _update_thinking_session(session_id, status="completed", summary=summary)
    _record_audit(
        action="thinking.complete",
        target=session.objective,
        status=session.status,
        summary=session.summary,
        session_id=session_id,
    )
    return session


def _file_digest(path: Path) -> str | None:
    try:
        return _hash_bytes(path.read_bytes())
    except OSError:
        return None


def _workspace_snapshot(
    library,
    settings: AppSettings,
    *,
    root: str = ".",
    max_depth: int = 3,
    file_limit: int = 200,
) -> WorkspaceSnapshot:
    workspace = _safe_path(root)
    if not workspace.exists():
        raise FileNotFoundError(root)

    files: list[WorkspaceSnapshotFile] = []
    total_bytes = 0
    for file_path in sorted(workspace.rglob("*")):
        if len(files) >= file_limit:
            break
        if not file_path.is_file():
            continue
        depth = len(file_path.relative_to(workspace).parts)
        if depth > max_depth:
            continue
        try:
            size = file_path.stat().st_size
            modified_at = datetime.fromtimestamp(
                file_path.stat().st_mtime, tz=UTC
            )
        except OSError:
            size = 0
            modified_at = None
        total_bytes += size
        files.append(
            WorkspaceSnapshotFile(
                path=str(file_path.relative_to(workspace)),
                size=size,
                modified_at=modified_at,
                digest=_file_digest(file_path),
            )
        )

    return WorkspaceSnapshot(
        workspace_root=str(workspace),
        generated_at=_now(),
        file_count=len(files),
        total_bytes=total_bytes,
        bundles=[bundle.name for bundle in library.bundles],
        tools=[tool.name for tool in library.tools],
        thinking_sessions=len(_THINKING_SESSIONS),
        pending_writes=len([request for request in _APPROVALS.values() if request.status == "pending"]),
        recent_audit_events=min(len(_AUDIT_CACHE), 25),
        files=files,
        notes=[
            f"transport={settings.transport}",
            f"agent_mode={settings.library_namespace}",
            f"write_policy={settings.write_policy}",
        ],
    )


def _plan_summary(plan: WorkspacePlan) -> dict[str, object]:
    return plan.model_dump(mode="json")


def _store_plan(
    *,
    objective: str,
    summary: str,
    steps: list[WorkspacePlanStep] | None = None,
    dependencies: list[str] | None = None,
    artifacts: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> WorkspacePlan:
    plan = WorkspacePlan(
        plan_id=_event_id(),
        objective=objective,
        status="draft",
        summary=summary,
        created_at=_now(),
        updated_at=_now(),
        steps=steps or [],
        dependencies=dependencies or [],
        artifacts=artifacts or [],
        metadata=metadata or {},
    )
    _WORKSPACE_PLANS[plan.plan_id] = plan
    _save_plans()
    _record_audit(
        action="plan.create",
        target=objective,
        status=plan.status,
        summary=summary,
        details={"plan_id": plan.plan_id, "step_count": len(plan.steps)},
    )
    return plan


def _update_plan(
    plan_id: str,
    *,
    status: WorkspacePlanStatus | None = None,
    summary: str | None = None,
    add_step: WorkspacePlanStep | None = None,
    dependencies: list[str] | None = None,
    artifacts: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> WorkspacePlan:
    plan = _WORKSPACE_PLANS.get(plan_id)
    if plan is None:
        raise KeyError(f"Unknown plan_id: {plan_id}")

    updates: dict[str, Any] = {"updated_at": _now()}
    if status is not None:
        updates["status"] = status
    if summary is not None:
        updates["summary"] = summary
    if dependencies is not None:
        updates["dependencies"] = dependencies
    if artifacts is not None:
        updates["artifacts"] = artifacts
    if metadata is not None:
        updates["metadata"] = metadata

    updated = plan.model_copy(update=updates)
    if add_step is not None:
        updated.steps.append(
            add_step.model_copy(update={"index": len(updated.steps) + 1})
        )
    updated.updated_at = _now()

    _WORKSPACE_PLANS[plan_id] = updated
    _save_plans()
    _record_audit(
        action="plan.update",
        target=updated.objective,
        status=updated.status,
        summary=updated.summary,
        details={"plan_id": plan_id, "step_count": len(updated.steps)},
    )
    return updated


def _complete_plan(plan_id: str, summary: str | None = None) -> WorkspacePlan:
    plan = _update_plan(plan_id, status="completed", summary=summary)
    _record_audit(
        action="plan.complete",
        target=plan.objective,
        status=plan.status,
        summary=plan.summary,
        details={"plan_id": plan_id},
    )
    return plan


def _archive_plan(plan_id: str) -> WorkspacePlan:
    plan = _update_plan(plan_id, status="archived")
    _record_audit(
        action="plan.archive",
        target=plan.objective,
        status=plan.status,
        summary=plan.summary,
        details={"plan_id": plan_id},
    )
    return plan


def _runtime_contract(settings: AppSettings, library) -> RuntimeContract:
    return RuntimeContract(
        name=settings.name,
        library_name=settings.library_name,
        namespace=settings.library_namespace,
        purpose="Local agent runtime for MES MCP with safe workspace writes, structured thinking, and audit trails.",
        transport=settings.transport,
        model_strategy=_model_strategy(settings),
        entrypoints=[
            IntegrationEntrypoint(
                name="stdio",
                kind="stdio",
                command=["uv", "run", "python", "-m", "mes_mcp"],
                environment={
                    "MES_MCP_NAME": settings.name,
                    "MES_MCP_LIBRARY_NAME": settings.library_name,
                    "MES_MCP_LIBRARY_NAMESPACE": settings.library_namespace,
                    "MES_MCP_TRANSPORT": "stdio",
                },
                description="Primary local agent entrypoint for IDE and coding-agent runtimes.",
            ),
        ],
        capabilities=[
            "structured-thinking",
            "workspace-snapshot",
            "workspace-plan",
            "workspace-memory",
            "model-cache",
            "model-routing",
            "model-session-budgeting",
            "model-invocation",
            "safe-write-approval",
            "audit-trail",
            "rollback-metadata",
        ],
        workspace_policy={
            "approval_required": settings.write_policy != "auto_approve",
            "auto_approve": settings.write_auto_approve,
            "allow_new_files": settings.write_allow_new_files,
            "allow_patch_apply": settings.write_allow_patch_apply,
            "max_bytes": settings.write_max_bytes,
        },
        recommended_session_lifecycle=[
            "bootstrap_agent_runtime",
            "get_workspace_memory",
            "start_thinking_session",
            "start_model_session",
            "remember_workspace_context",
            "invoke_model",
            "workspace_snapshot",
            "create_workspace_plan",
            "approve_workspace_write",
            "edit_workspace_file",
            "apply_patch_workspace",
            "list_audit_events",
        ],
        plan_statuses=["draft", "active", "blocked", "completed", "archived"],
    )


def _agent_profile(settings: AppSettings, library) -> dict[str, object]:
    manifest = library.manifest(settings)
    return {
        "mode": "agent",
        "library": manifest.model_dump(),
        "policy": _policy(settings).model_dump(),
        "thinking_loop": {
            "goal": "Reason deliberately before acting.",
            "steps": [
                "observe",
                "plan",
                "inspect",
                "hypothesize",
                "decide",
                "act",
                "verify",
            ],
            "rules": [
                "Convert internal reasoning into concise structured summaries.",
                "Store explicit assumptions, evidence, and next actions.",
                "Approve all workspace writes before applying them unless auto-approval is enabled.",
                "Record audit events for every request, approval, update, and write.",
                "Prefer local model sessions for short planning and summarization tasks.",
                "Escalate to hosted providers only when task complexity or context budget requires it.",
            ],
        },
        "recommended_flow": [
            "get_runtime_contract",
            "get_model_strategy",
            "get_workspace_memory",
            "get_library_manifest",
            "list_library_tools",
            "list_model_providers",
            "list_workspace_files",
            "search_workspace",
            "read_workspace_file",
            "health_check",
        ],
        "capability_gated_operations": {
            "bootstrap_agent_runtime": "Persists the library manifest in workspace memory.",
            "workspace_snapshot": "Persists a workspace fingerprint.",
            "create_workspace_plan": "Creates or updates workspace planning state.",
            "remember_workspace_context": "Writes workspace memory context.",
            "workspace_write_tools": "Require their dedicated write and approval capabilities.",
        },
        "workspace_root": str(_workspace_root()),
        "audit_path": str(_workspace_root() / ".mes_mcp" / "audit.jsonl"),
    }


def build_agent_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="get_agent_profile",
            namespace="agent",
            description="Read the recommended agent-mode operating profile without changing workspace state.",
            tags=["agent", "profile", "industrial"],
        ),
        ToolDescriptor(
            name="bootstrap_agent_runtime",
            namespace="agent",
            description="Persist the current library manifest in workspace memory and return the combined bootstrap payload; requires explicit write authorization.",
            tags=["agent", "bootstrap", "runtime", "industrial"],
        ),
        ToolDescriptor(
            name="start_thinking_session",
            namespace="agent",
            description="Start a structured agent-thinking session.",
            tags=["agent", "thinking", "industrial"],
        ),
        ToolDescriptor(
            name="update_thinking_session",
            namespace="agent",
            description="Update an existing structured thinking session.",
            tags=["agent", "thinking", "industrial"],
        ),
        ToolDescriptor(
            name="complete_thinking_session",
            namespace="agent",
            description="Mark a structured thinking session as completed.",
            tags=["agent", "thinking", "industrial"],
        ),
        ToolDescriptor(
            name="get_thinking_session",
            namespace="agent",
            description="Read a structured thinking session.",
            tags=["agent", "thinking", "industrial"],
        ),
        ToolDescriptor(
            name="list_thinking_sessions",
            namespace="agent",
            description="List structured thinking sessions.",
            tags=["agent", "thinking", "industrial"],
        ),
        ToolDescriptor(
            name="workspace_snapshot",
            namespace="agent",
            description="Return a compact workspace snapshot for agent planning.",
            tags=["agent", "snapshot", "industrial"],
        ),
        ToolDescriptor(
            name="create_workspace_plan",
            namespace="agent",
            description="Create a persistent workspace execution plan.",
            tags=["agent", "plan", "industrial"],
        ),
        ToolDescriptor(
            name="update_workspace_plan",
            namespace="agent",
            description="Update a persistent workspace execution plan.",
            tags=["agent", "plan", "industrial"],
        ),
        ToolDescriptor(
            name="get_workspace_plan",
            namespace="agent",
            description="Get a persistent workspace execution plan.",
            tags=["agent", "plan", "industrial"],
        ),
        ToolDescriptor(
            name="list_workspace_plans",
            namespace="agent",
            description="List workspace execution plans.",
            tags=["agent", "plan", "industrial"],
        ),
        ToolDescriptor(
            name="list_workspace_files",
            namespace="agent",
            description="List files under the current workspace root.",
            tags=["agent", "filesystem", "industrial"],
        ),
        ToolDescriptor(
            name="search_workspace",
            namespace="agent",
            description="Search the current workspace for a pattern.",
            tags=["agent", "search", "industrial"],
        ),
        ToolDescriptor(
            name="read_workspace_file",
            namespace="agent",
            description="Read a file from the current workspace root with line bounds.",
            tags=["agent", "filesystem", "industrial"],
        ),
        ToolDescriptor(
            name="request_workspace_write_approval",
            namespace="agent",
            description="Create a pending approval request for a workspace write.",
            tags=["agent", "approval", "industrial"],
        ),
        ToolDescriptor(
            name="list_pending_workspace_writes",
            namespace="agent",
            description="List pending or completed workspace write approvals.",
            tags=["agent", "approval", "industrial"],
        ),
        ToolDescriptor(
            name="approve_workspace_write",
            namespace="agent",
            description="Approve a pending workspace write request.",
            tags=["agent", "approval", "industrial"],
        ),
        ToolDescriptor(
            name="reject_workspace_write",
            namespace="agent",
            description="Reject a pending workspace write request.",
            tags=["agent", "approval", "industrial"],
        ),
        ToolDescriptor(
            name="edit_workspace_file",
            namespace="agent",
            description="Safely write a full file after approval is granted.",
            tags=["agent", "filesystem", "write", "industrial"],
        ),
        ToolDescriptor(
            name="apply_patch_workspace",
            namespace="agent",
            description="Apply a unified diff patch after approval is granted.",
            tags=["agent", "filesystem", "patch", "industrial"],
        ),
        ToolDescriptor(
            name="list_audit_events",
            namespace="agent",
            description="List workspace audit events recorded by the agent runtime.",
            tags=["agent", "audit", "industrial"],
        ),
        ToolDescriptor(
            name="get_runtime_contract",
            namespace="agent",
            description="Return the canonical integration contract for IDE and agent runtimes.",
            tags=["agent", "runtime", "industrial"],
        ),
    )

    def register(server: FastMCP, settings: AppSettings, library) -> None:
        policy = _policy(settings)

        @register_tool(server,
            name="get_agent_profile",
            description="Read the recommended agent-mode operating profile without changing workspace state.",
        )
        def get_agent_profile() -> dict[str, object]:
            return _agent_profile(settings, library)

        @register_tool(server,
            name="bootstrap_agent_runtime",
            description=(
                "Persist the current library manifest in workspace memory and return the combined "
                "bootstrap payload. This tool has a workspace-write side effect and requires explicit "
                "authorization from the active task profile."
            ),
        )
        def bootstrap_agent_runtime() -> dict[str, object]:
            store = memory_store()
            manifest = library.manifest(settings)
            store.remember_context(
                manifest_hash=store.fingerprint(manifest.model_dump(mode="json")),
                source="agent",
                notes=["Bootstrap runtime requested; manifest remembered."],
            )
            bootstrap = AgentBootstrap(
                agent_profile=_agent_profile(settings, library),
                runtime_contract=_runtime_contract(settings, library),
                model_strategy=_model_strategy(settings),
                session_policy=_default_session_policy(settings),
                workspace_memory=store.summary(),
                bootstrap_order=[
                    "get_agent_profile",
                    "get_runtime_contract",
                    "get_model_strategy",
                    "start_model_session",
                ],
            )
            return bootstrap.model_dump(mode="json")

        @register_tool(server,
            name="start_thinking_session",
            description="Start a structured agent-thinking session.",
        )
        def start_thinking_session(
            objective: str,
            summary: str = "Initial reasoning state.",
            confidence: float = 0.5,
            observations: list[str] | None = None,
            assumptions: list[str] | None = None,
            hypotheses: list[str] | None = None,
            next_actions: list[str] | None = None,
            evidence: list[str] | None = None,
        ) -> dict[str, object]:
            session = _store_thinking_session(
                objective=objective,
                summary=summary,
                confidence=confidence,
                observations=observations,
                assumptions=assumptions,
                hypotheses=hypotheses,
                next_actions=next_actions,
                evidence=evidence,
            )
            return _thinking_summary(session)

        @register_tool(server,
            name="update_thinking_session",
            description="Update a structured thinking session by ID or the `current` active-session alias.",
        )
        def update_thinking_session(
            session_id: str,
            status: ThinkingSessionStatus | None = None,
            summary: str | None = None,
            confidence: float | None = None,
            observation: str | None = None,
            assumption: str | None = None,
            hypothesis: str | None = None,
            decision: str | None = None,
            next_action: str | None = None,
            evidence: str | None = None,
        ) -> dict[str, object]:
            resolved_id = _resolve_thinking_session_id(session_id)
            if resolved_id is None:
                return {
                    "session_id": "current",
                    "status": "not_found",
                    "error": "No active thinking session exists; call start_thinking_session first.",
                }
            session = _update_thinking_session(
                resolved_id,
                status=status,
                summary=summary,
                confidence=confidence,
                observation=observation,
                assumption=assumption,
                hypothesis=hypothesis,
                decision=decision,
                next_action=next_action,
                evidence=evidence,
            )
            return _thinking_summary(session)

        @register_tool(server,
            name="complete_thinking_session",
            description="Complete a structured thinking session by ID or the `current` active-session alias.",
        )
        def complete_thinking_session(
            session_id: str,
            summary: str | None = None,
        ) -> dict[str, object]:
            resolved_id = _resolve_thinking_session_id(session_id)
            if resolved_id is None:
                return {
                    "session_id": "current",
                    "status": "not_found",
                    "error": "No active thinking session exists; call start_thinking_session first.",
                }
            session = _complete_thinking_session(resolved_id, summary=summary)
            return _thinking_summary(session)

        @register_tool(server,
            name="get_thinking_session",
            description="Read a structured thinking session by ID or the `current` active-session alias.",
        )
        def get_thinking_session(session_id: str) -> dict[str, object]:
            resolved_id = _resolve_thinking_session_id(session_id)
            if resolved_id is None:
                if str(session_id or "").strip().lower() == "current":
                    return {
                        "session_id": "current",
                        "status": "not_found",
                        "error": "No active thinking session exists; call start_thinking_session first.",
                    }
                raise KeyError(f"Unknown session_id: {session_id}")
            session = _THINKING_SESSIONS.get(resolved_id)
            if session is None:
                raise KeyError(f"Unknown session_id: {resolved_id}")
            return _thinking_summary(session)

        @register_tool(server,
            name="list_thinking_sessions",
            description="List structured thinking sessions.",
        )
        def list_thinking_sessions(
            status: ThinkingSessionStatus | None = None,
            limit: int = 50,
        ) -> list[dict[str, object]]:
            sessions = sorted(
                _THINKING_SESSIONS.values(), key=lambda item: item.updated_at, reverse=True
            )
            if status is not None:
                sessions = [session for session in sessions if session.status == status]
            return [_thinking_summary(session) for session in sessions[:limit]]

        @register_tool(server,
            name="workspace_snapshot",
            description="Return a compact workspace snapshot for agent planning.",
        )
        def workspace_snapshot(
            root: str = ".",
            max_depth: int = 3,
            file_limit: int = 200,
        ) -> dict[str, object]:
            snapshot = _workspace_snapshot(
                library,
                settings,
                root=root,
                max_depth=max_depth,
                file_limit=file_limit,
            )
            store = memory_store()
            store.remember_context(
                snapshot_hash=store.fingerprint(snapshot.model_dump(mode="json")),
                source="agent",
                notes=[f"workspace_snapshot(root={root}) remembered."],
            )
            return snapshot.model_dump(mode="json")

        @register_tool(server,
            name="create_workspace_plan",
            description="Create a persistent workspace execution plan.",
        )
        def create_workspace_plan(
            objective: str,
            summary: str,
            steps: list[WorkspacePlanStep] | None = None,
            dependencies: list[str] | None = None,
            artifacts: list[str] | None = None,
            metadata: dict[str, Any] | None = None,
        ) -> dict[str, object]:
            plan = _store_plan(
                objective=objective,
                summary=summary,
                steps=steps,
                dependencies=dependencies,
                artifacts=artifacts,
                metadata=metadata,
            )
            store = memory_store()
            store.remember_context(
                plan_hash=store.fingerprint(plan.model_dump(mode="json")),
                source="agent",
                notes=[f"create_workspace_plan({plan.plan_id}) remembered."],
            )
            return _plan_summary(plan)

        @register_tool(server,
            name="update_workspace_plan",
            description="Update a persistent workspace execution plan.",
        )
        def update_workspace_plan(
            plan_id: str,
            status: WorkspacePlanStatus | None = None,
            summary: str | None = None,
            add_step: WorkspacePlanStep | None = None,
            dependencies: list[str] | None = None,
            artifacts: list[str] | None = None,
            metadata: dict[str, Any] | None = None,
        ) -> dict[str, object]:
            plan = _update_plan(
                plan_id,
                status=status,
                summary=summary,
                add_step=add_step,
                dependencies=dependencies,
                artifacts=artifacts,
                metadata=metadata,
            )
            store = memory_store()
            store.remember_context(
                plan_hash=store.fingerprint(plan.model_dump(mode="json")),
                source="agent",
                notes=[f"update_workspace_plan({plan.plan_id}) remembered."],
            )
            return _plan_summary(plan)

        @register_tool(server,
            name="get_workspace_plan",
            description="Get a persistent workspace execution plan.",
        )
        def get_workspace_plan(plan_id: str) -> dict[str, object]:
            plan = _WORKSPACE_PLANS.get(plan_id)
            if plan is None:
                raise KeyError(f"Unknown plan_id: {plan_id}")
            return _plan_summary(plan)

        @register_tool(server,
            name="list_workspace_plans",
            description="List workspace execution plans.",
        )
        def list_workspace_plans(
            status: WorkspacePlanStatus | None = None,
            limit: int = 50,
        ) -> list[dict[str, object]]:
            plans = sorted(
                _WORKSPACE_PLANS.values(), key=lambda item: item.updated_at, reverse=True
            )
            if status is not None:
                plans = [plan for plan in plans if plan.status == status]
            return [_plan_summary(plan) for plan in plans[:limit]]

        @register_tool(server,
            name="list_workspace_files",
            description="List files under the current workspace root.",
        )
        def list_workspace_files(
            root: str = ".",
            max_depth: int = 3,
            limit: int = 200,
        ) -> list[str]:
            workspace = _safe_path(root)
            if not workspace.exists():
                raise FileNotFoundError(root)
            return _list_files(workspace, max_depth=max_depth, limit=limit)

        @register_tool(server,
            name="search_workspace",
            description="Search the current workspace for a pattern.",
        )
        def search_workspace(
            pattern: str,
            root: str = ".",
            limit: int = 50,
        ) -> list[dict[str, object]]:
            workspace = _safe_path(root)
            if not workspace.exists():
                raise FileNotFoundError(root)

            matches = _search_with_rg(pattern, workspace, limit)
            if matches:
                return matches
            return _search_with_python(pattern, workspace, limit)

        @register_tool(server,
            name="read_workspace_file",
            description="Read a file from the current workspace root with line bounds.",
        )
        def read_workspace_file(
            path: str,
            start_line: int = 1,
            end_line: int = 200,
        ) -> dict[str, object]:
            file_path = _safe_path(path)
            if not file_path.is_file():
                raise FileNotFoundError(path)

            lines = file_path.read_text(encoding="utf-8").splitlines()
            start_index = max(start_line - 1, 0)
            end_index = max(end_line, start_line)
            selected = lines[start_index:end_index]
            return {
                "path": str(file_path.relative_to(_workspace_root())),
                "start_line": start_line,
                "end_line": min(end_line, len(lines)),
                "content": "\n".join(selected),
            }

        @register_tool(server,
            name="request_workspace_write_approval",
            description="Create a pending approval request for a workspace write.",
        )
        def request_workspace_write_approval(
            operation: WorkspaceWriteOperation,
            target: str,
            summary: str,
            preview: str,
        ) -> dict[str, object]:
            request = _store_request(
                operation=operation,
                target=target,
                summary=summary,
                preview=preview,
            )
            return _approval_pending_response(
                request,
                policy=policy,
                notes=["Approval request created. Approve it before writing."],
            )

        @register_tool(server,
            name="list_pending_workspace_writes",
            description="List pending or completed workspace write approvals.",
        )
        def list_pending_workspace_writes(
            status: WorkspaceWriteStatus | None = None,
        ) -> list[dict[str, object]]:
            requests = sorted(_APPROVALS.values(), key=lambda item: item.created_at)
            if status is not None:
                requests = [request for request in requests if request.status == status]
            return [_serialize_request(request) for request in requests]

        @register_tool(server,
            name="approve_workspace_write",
            description="Approve a pending workspace write request.",
        )
        def approve_workspace_write(
            approval_id: str,
            reviewer: str = "agent",
            reviewer_note: str | None = None,
        ) -> dict[str, object]:
            request = _get_request(approval_id)
            updated = _update_request(
                approval_id,
                status="approved",
                approved_at=_now(),
                reviewer=reviewer,
                reviewer_note=reviewer_note,
            )
            _record_audit(
                action="write.approve",
                target=request.target,
                status="approved",
                summary=f"Approved write request for {request.target}",
                approval_id=approval_id,
                details={"reviewer": reviewer, "reviewer_note": reviewer_note},
            )
            return {
                "status": "approved",
                "request": updated.model_dump(mode="json"),
                "notes": [
                    f"Approval granted for {request.operation} on {request.target}.",
                ],
            }

        @register_tool(server,
            name="reject_workspace_write",
            description="Reject a pending workspace write request.",
        )
        def reject_workspace_write(
            approval_id: str,
            reviewer: str = "agent",
            reviewer_note: str | None = None,
        ) -> dict[str, object]:
            updated = _update_request(
                approval_id,
                status="rejected",
                rejected_at=_now(),
                reviewer=reviewer,
                reviewer_note=reviewer_note,
            )
            _record_audit(
                action="write.reject",
                target=updated.target,
                status="rejected",
                summary=f"Rejected write request for {updated.target}",
                approval_id=approval_id,
                details={"reviewer": reviewer, "reviewer_note": reviewer_note},
            )
            return {
                "status": "rejected",
                "request": updated.model_dump(mode="json"),
            }

        @register_tool(server,
            name="edit_workspace_file",
            description="Safely write a full file after approval is granted.",
        )
        def edit_workspace_file(
            path: str,
            content: str,
            approval_id: str | None = None,
            create_parents: bool = False,
        ) -> dict[str, object]:
            file_path = _safe_path(path)
            preview, rollback_targets = _file_preview(
                file_path,
                file_path.read_text(encoding="utf-8") if file_path.exists() else None,
                content,
            )

            if not _is_approved(approval_id, settings):
                request = _store_request(
                    operation="edit_workspace_file",
                    target=str(file_path.relative_to(_workspace_root())),
                    summary=f"Write file {file_path.name}",
                    preview=preview,
                )
                return _approval_pending_response(
                    request,
                    policy=policy,
                    notes=["File write blocked until approval is granted."],
                )

            if len(content.encode("utf-8")) > policy.max_bytes:
                raise ValueError(
                    f"Write exceeds max_bytes policy ({policy.max_bytes})."
                )

            if not policy.allow_new_files and not file_path.exists():
                raise PermissionError("Creating new files is disabled by policy.")

            result = _write_text_file(
                file_path,
                content,
                create_parents=create_parents,
            )

            if approval_id and approval_id in _APPROVALS:
                _update_request(
                    approval_id,
                    status="applied",
                    applied_at=_now(),
                )

            _record_audit(
                action="write.edit",
                target=str(file_path.relative_to(_workspace_root())),
                status="applied",
                summary=f"Edited file {file_path.name}",
                approval_id=approval_id,
                details={
                    "bytes_written": result["bytes_written"],
                    "sha256": result["sha256"],
                    "rollback": result["rollback"],
                },
            )
            return {
                "approval_id": approval_id or "auto-approved",
                "operation": "edit_workspace_file",
                "target": str(file_path.relative_to(_workspace_root())),
                "status": "applied",
                "applied": True,
                "preview": preview,
                "bytes_written": result["bytes_written"],
                "rollback": result["rollback"],
                "notes": ["Workspace file updated."],
            }

        @register_tool(server,
            name="apply_patch_workspace",
            description="Apply a unified diff patch after approval is granted.",
        )
        def apply_patch_workspace(
            patch: str,
            approval_id: str | None = None,
        ) -> dict[str, object]:
            preview = _patch_preview(patch)

            if not policy.allow_patch_apply:
                raise PermissionError("Patch application is disabled by policy.")

            if not _is_approved(approval_id, settings):
                request = _store_request(
                    operation="apply_patch_workspace",
                    target="workspace",
                    summary="Apply workspace patch",
                    preview=preview["summary"],
                )
                return _approval_pending_response(
                    request,
                    policy=policy,
                    notes=["Patch application blocked until approval is granted."],
                )

            if len(patch.encode("utf-8")) > policy.max_bytes:
                raise ValueError(
                    f"Patch exceeds max_bytes policy ({policy.max_bytes})."
                )

            result = _apply_patch(_workspace_root(), patch)
            status: WorkspaceWriteStatus = "applied" if result["applied"] else "failed"
            if approval_id and approval_id in _APPROVALS:
                _update_request(
                    approval_id,
                    status=status,
                    applied_at=_now() if result["applied"] else None,
                    reviewer_note=result["output"] or None,
                )

            _record_audit(
                action="write.patch",
                target="workspace",
                status=status,
                summary="Applied workspace patch" if result["applied"] else "Workspace patch failed",
                approval_id=approval_id,
                details={
                    "touched_files": result["touched_files"],
                    "rollback": result["rollback"],
                    "output": result["output"],
                },
            )
            return {
                "approval_id": approval_id or "approved",
                "operation": "apply_patch_workspace",
                "target": "workspace",
                "status": status,
                "applied": result["applied"],
                "preview": preview,
                "bytes_written": len(patch.encode("utf-8")),
                "rollback": result["rollback"],
                "touched_files": result["touched_files"],
                "notes": [result["output"]] if result["output"] else [],
            }

        @register_tool(server,
            name="list_audit_events",
            description="List workspace audit events recorded by the agent runtime.",
        )
        def list_audit_events(
            action: AuditAction | None = None,
            limit: int = 50,
        ) -> list[dict[str, object]]:
            records = _AUDIT_CACHE
            if action is not None:
                records = [record for record in records if record.action == action]
            records = sorted(records, key=lambda record: record.created_at, reverse=True)
            return [record.model_dump(mode="json") for record in records[:limit]]

        @register_tool(server,
            name="get_runtime_contract",
            description="Return the canonical integration contract for IDE and agent runtimes.",
        )
        def get_runtime_contract() -> dict[str, object]:
            return _runtime_contract(settings, library).model_dump(mode="json")

    return ToolBundle(
        name="agent",
        description="Agent-mode workspace tools for MES MCP.",
        tools=tools,
        register=register,
    )
