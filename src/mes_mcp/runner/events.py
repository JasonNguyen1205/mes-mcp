"""Event types and chain contract for the durable event-driven runner.

All events carry parent_id -> child_id lineage so chains can be replayed,
resumed or cancelled at any rung. Events are serialised through the same
WorkerRunStore that individual workers use today.
"""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from uuid import uuid4


class EventStatus(str, Enum):
    """Lifecycle of a single event in the chain."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class RunnerEvent:
    """Immutable event payload for one rung in a durable chain."""
    event_id: str
    chain_id: str
    parent_id: str | None
    label: str
    worker: str
    status: EventStatus
    request: dict[str, Any]
    started_at: str | None = None
    completed_at: str | None = None
    result_summary: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    child_ids: list[str] = field(default_factory=list)
    retry_config: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        chain_id: str,
        label: str,
        worker: str,
        *,
        parent_id: str | None = None,
        request: dict[str, Any] | None = None,
        child_ids: list[str] | None = None,
        retry_config: dict[str, Any] | None = None,
    ) -> RunnerEvent:
        return cls(
            event_id=uuid4().hex,
            chain_id=chain_id,
            parent_id=parent_id,
            label=label,
            worker=worker,
            status=EventStatus.PENDING,
            request=request or {},
            child_ids=child_ids or [],
            retry_config=retry_config or {},
        )

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RunnerEvent:
        status = EventStatus(d["status"]) if isinstance(d["status"], str) else d["status"]
        return cls(
            event_id=d["event_id"],
            chain_id=d["chain_id"],
            parent_id=d.get("parent_id"),
            label=d["label"],
            worker=d["worker"],
            status=status,
            request=d.get("request", {}),
            started_at=d.get("started_at"),
            completed_at=d.get("completed_at"),
            result_summary=d.get("result_summary", {}),
            error=d.get("error"),
            child_ids=d.get("child_ids", []),
            retry_config=d.get("retry_config", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def transition_to(self, status: EventStatus) -> RunnerEvent:
        kwargs = {
            "event_id": self.event_id,
            "chain_id": self.chain_id,
            "parent_id": self.parent_id,
            "label": self.label,
            "worker": self.worker,
            "status": status,
            "request": copy.deepcopy(self.request),
            "started_at": self.started_at or datetime.now(UTC).isoformat() if status == EventStatus.RUNNING else self.started_at,
            "completed_at": (datetime.now(UTC).isoformat()
                           if status in (EventStatus.COMPLETED, EventStatus.PARTIAL, EventStatus.BLOCKED, EventStatus.FAILED, EventStatus.CANCELLED) else self.completed_at),
            "result_summary": copy.deepcopy(self.result_summary),
            "error": self.error,
            "child_ids": copy.deepcopy(self.child_ids),
            "retry_config": copy.deepcopy(self.retry_config),
        }
        return RunnerEvent(**kwargs)


class ChainStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


def chain_status(events: list[RunnerEvent]) -> ChainStatus:
    if not events:
        return ChainStatus.PENDING
    statuses = {e.status for e in events}
    if all(s in (EventStatus.COMPLETED,) for s in statuses):
        return ChainStatus.COMPLETED
    if EventStatus.FAILED in statuses:
        return ChainStatus.FAILED
    if EventStatus.CANCELLED in statuses:
        return ChainStatus.CANCELLED
    if EventStatus.BLOCKED in statuses:
        return ChainStatus.BLOCKED
    if any(s == EventStatus.RUNNING for s in statuses):
        return ChainStatus.RUNNING
    return ChainStatus.PARTIAL


@dataclass(frozen=True, slots=True)
class RunnerOutcome:
    """Structured result published by the runner after a chain completes."""
    chain_id: str
    label: str
    status: ChainStatus
    events: list[dict[str, Any]]
    metrics: dict[str, Any] = field(default_factory=dict)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
