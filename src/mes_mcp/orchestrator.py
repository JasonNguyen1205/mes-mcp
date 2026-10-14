"""Bounded chain planning, dependency resolution, continuation state, and telemetry.

Provides a deterministic workflow engine for orchestrating MCP tool calls with:
- Explicit step graph with dependencies (topological execution order)
- Continuation state for resuming after interruption
- Structured context/evidence/provenance propagation between steps
- Integration with guardrails for safety enforcement
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class StepStatus(str, Enum):
    PENDING = "pending"
    READY = "ready"          # all dependencies satisfied
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"      # unresolvable dependency failure
    SKIPPED = "skipped"      # optional step, not required


class ChainStatus(str, Enum):
    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ContextEnvelope:
    """Structured context carried between steps."""
    evidence_refs: tuple[str, ...] = ()
    provenance_chain: tuple[str, ...] = ()
    read_only: bool = True
    confidence: str = "unknown"
    uncertainty: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "evidence_refs": list(self.evidence_refs),
            "provenance_chain": list(self.provenance_chain),
            "read_only": self.read_only,
            "confidence": self.confidence,
            "uncertainty": list(self.uncertainty),
        }


@dataclass(frozen=True, slots=True)
class ChainStep:
    """A single executable step in the chain."""
    step_id: str
    title: str
    tool_reference: str
    input_spec: dict[str, Any] = field(default_factory=dict)
    dependencies: tuple[str, ...] = ()
    optional: bool = False
    status: StepStatus = StepStatus.PENDING
    result: dict[str, Any] | None = None
    error: str | None = None
    context_out: ContextEnvelope = field(default_factory=ContextEnvelope)

    def as_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "title": self.title,
            "tool_reference": self.tool_reference,
            "input_spec": self.input_spec,
            "dependencies": list(self.dependencies),
            "optional": self.optional,
            "status": self.status.value,
            "result_summary": self._summary(self.result),
            "error": self.error,
            "context_out": self.context_out.as_dict(),
        }

    @staticmethod
    def _summary(result: dict[str, Any] | None) -> str | None:
        if result is None:
            return None
        keys = list(result.keys())[:5]
        parts = [f"{k}={type(result[k]).__name__}" for k in keys]
        return "{" + ", ".join(parts) + f"}} (keys: {len(keys)})"


@dataclass(frozen=True, slots=True)
class ChainPlan:
    """Bounded chain plan with dependencies and continuation state."""
    chain_id: str
    objective: str
    steps: tuple[ChainStep, ...] = ()
    status: ChainStatus = ChainStatus.DRAFT
    current_step_index: int = 0
    continuation_token: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def completed_steps(self) -> tuple[ChainStep, ...]:
        return tuple(s for s in self.steps if s.status == StepStatus.COMPLETED)

    @property
    def failed_steps(self) -> tuple[ChainStep, ...]:
        return tuple(s for s in self.steps if s.status == StepStatus.FAILED)

    @property
    def blocked_step_ids(self) -> tuple[str, ...]:
        """Return step IDs whose dependencies have failed or are blocked."""
        failed_ids = {s.step_id for s in self.failed_steps}
        blocked: set[str] = set()
        visited: set[str] = set()

        def propagate(sid: str):
            if sid in visited:
                return
            visited.add(sid)
            for s in self.steps:
                if sid in s.dependencies and s.status not in (StepStatus.COMPLETED, StepStatus.SKIPPED):
                    blocked.add(s.step_id)
                    propagate(s.step_id)

        for fid in failed_ids:
            propagate(fid)
        return tuple(sorted(blocked))

    @property
    def ready_steps(self) -> tuple[ChainStep, ...]:
        """Steps whose dependencies are all satisfied."""
        completed_ids = {s.step_id for s in self.completed_steps}
        failed_ids = {s.step_id for s in self.failed_steps}
        blocked_ids = set(self.blocked_step_ids)
        ready: list[ChainStep] = []
        for s in self.steps:
            if s.status not in (StepStatus.PENDING, StepStatus.READY):
                continue
            if s.step_id in failed_ids or s.step_id in blocked_ids:
                continue
            deps_ok = all(d in completed_ids for d in s.dependencies)
            has_blocked_deps = any(d in blocked_ids for d in s.dependencies)
            if has_blocked_deps and not s.optional:
                continue
            if deps_ok:
                ready.append(s)
        return tuple(ready)

    def progress_ratio(self) -> float:
        total = max(len(self.steps), 1)
        completed = sum(1 for s in self.steps if s.status == StepStatus.COMPLETED)
        return round(completed / total, 3)

    def as_dict(self) -> dict[str, Any]:
        return {
            "chain_id": self.chain_id,
            "objective": self.objective,
            "status": self.status.value,
            "current_step_index": self.current_step_index,
            "continuation_token": self.continuation_token,
            "progress_ratio": self.progress_ratio(),
            "step_count": len(self.steps),
            "completed_count": sum(1 for s in self.steps if s.status == StepStatus.COMPLETED),
            "failed_count": sum(1 for s in self.steps if s.status == StepStatus.FAILED),
            "steps": [s.as_dict() for s in self.steps],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "metadata": self.metadata,
        }


# ---------------------------------------------------------------------------
# Planner helpers
# ---------------------------------------------------------------------------

def build_chain_plan(
    objective: str,
    step_defs: tuple[dict[str, Any], ...],
    metadata: dict[str, Any] | None = None,
) -> ChainPlan:
    """Build a bounded chain plan from step definitions.

    Each step_def: {step_id, title, tool_reference, input_spec, dependencies?, optional?}
    Steps are sorted topologically by dependency order.
    """
    steps_map: dict[str, ChainStep] = {}
    for sd in step_defs:
        sid = sd["step_id"]
        if sid not in ("all_step_ids",):
            deps = set(sd.get("dependencies", ()))
            all_step_ids = {d2["step_id"] for d2 in step_defs}
            assert deps <= all_step_ids, (
                f"Step '{sid}' has unsatisfied dependencies: {deps - all_step_ids}"
            )
        steps_map[sid] = ChainStep(
            step_id=sid,
            title=sd["title"],
            tool_reference=sd["tool_reference"],
            input_spec=sd.get("input_spec", {}),
            dependencies=tuple(sd.get("dependencies", ())),
            optional=sd.get("optional", False),
        )

    # Topological sort via Kahn's algorithm
    in_degree: dict[str, int] = {sid: 0 for sid in steps_map}
    adj: dict[str, list[str]] = {sid: [] for sid in steps_map}
    for sd in step_defs:
        sid = sd["step_id"]
        for dep in sd.get("dependencies", ()):
            if dep in steps_map:
                adj[dep].append(sid)
                in_degree[sid] += 1

    queue = sorted([sid for sid, deg in in_degree.items() if deg == 0])
    topo_order: list[str] = []
    while queue:
        node = queue.pop(0)
        topo_order.append(node)
        for dep in adj[node]:
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                queue.append(dep)
        queue.sort()

    steps = tuple(steps_map[sid] for sid in topo_order)
    chain_id = uuid.uuid4().hex[:16]
    return ChainPlan(
        chain_id=chain_id,
        objective=objective,
        steps=steps,
        metadata=metadata or {},
    )


def advance_step(chain: ChainPlan, step_index: int, result: dict[str, Any], context: ContextEnvelope) -> ChainPlan:
    """Mark a step as completed and update chain state."""
    if step_index >= len(chain.steps):
        raise ValueError(f"Step index {step_index} out of range for chain {chain.chain_id}")

    steps = list(chain.steps)
    prev = steps[step_index]
    steps[step_index] = ChainStep(
        step_id=prev.step_id,
        title=prev.title,
        tool_reference=prev.tool_reference,
        input_spec=prev.input_spec,
        dependencies=prev.dependencies,
        optional=prev.optional,
        status=StepStatus.COMPLETED,
        result=result,
        context_out=context,
    )

    all_done = all(s.status == StepStatus.COMPLETED for s in steps)
    new_status = ChainStatus.COMPLETED if all_done else chain.status

    return ChainPlan(
        chain_id=chain.chain_id,
        objective=chain.objective,
        steps=tuple(steps),
        status=new_status,
        current_step_index=step_index + 1,
        continuation_token=json.dumps({
            "chain_id": chain.chain_id,
            "resume_from": step_index + 1,
        }),
        updated_at=datetime.now(timezone.utc),
        metadata={**chain.metadata, "last_completed_step": steps[step_index].step_id},
    )


def fail_step(chain: ChainPlan, step_index: int, error_msg: str) -> ChainPlan:
    """Mark a step as failed and propagate blocked status to dependents."""
    if step_index >= len(chain.steps):
        raise ValueError(f"Step index {step_index} out of range for chain {chain.chain_id}")

    steps = list(chain.steps)
    prev = steps[step_index]
    failed_step_id = prev.step_id

    steps[step_index] = ChainStep(
        step_id=prev.step_id,
        title=prev.title,
        tool_reference=prev.tool_reference,
        input_spec=prev.input_spec,
        dependencies=prev.dependencies,
        optional=prev.optional,
        status=StepStatus.FAILED,
        error=error_msg,
    )

    # Propagate blocked status transitively
    changed = True
    while changed:
        changed = False
        for i, s in enumerate(steps):
            if s.status == StepStatus.BLOCKED or s.optional or s.status == StepStatus.COMPLETED:
                continue
            for dep_id in s.dependencies:
                dep_idx = next((j for j, st in enumerate(steps) if st.step_id == dep_id), None)
                if dep_idx is not None and steps[dep_idx].status in (StepStatus.FAILED, StepStatus.BLOCKED):
                    steps[i] = ChainStep(
                        step_id=s.step_id, title=s.title, tool_reference=s.tool_reference,
                        input_spec=s.input_spec, dependencies=s.dependencies,
                        optional=s.optional, status=StepStatus.BLOCKED,
                    )
                    changed = True
                    break

    return ChainPlan(
        chain_id=chain.chain_id,
        objective=chain.objective,
        steps=tuple(steps),
        status=ChainStatus.FAILED,
        continuation_token=json.dumps({
            "chain_id": chain.chain_id,
            "failed_at": failed_step_id,
        }),
        updated_at=datetime.now(timezone.utc),
    )
