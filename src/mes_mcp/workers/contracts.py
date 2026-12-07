from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

WorkerStatus = Literal["completed", "partial", "blocked", "unverified", "error"]


@dataclass(frozen=True, slots=True)
class WorkerResult:
    worker: str
    status: WorkerStatus
    verdict: str
    summary: str
    evidence: tuple[dict[str, Any], ...] = ()
    blockers: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    read_only: bool = True
    side_effects: bool = False
    execution_id: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: int | None = None

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["evidence"] = list(self.evidence)
        payload["blockers"] = list(self.blockers)
        return payload


@dataclass(frozen=True, slots=True)
class WorkerExecution:
    """Per-invocation metadata shared by all governed workers."""
    execution_id: str
    started_at: datetime

    @classmethod
    def start(cls) -> WorkerExecution:
        return cls(uuid4().hex, datetime.now(UTC))

    def result(self, **values: Any) -> dict[str, Any]:
        completed_at = datetime.now(UTC)
        return WorkerResult(
            **values,
            execution_id=self.execution_id,
            started_at=self.started_at.isoformat(),
            completed_at=completed_at.isoformat(),
            duration_ms=max(0, int((completed_at - self.started_at).total_seconds() * 1000)),
        ).as_dict()


def has_complete_source_metadata(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    observed_at = value.get("observed_at")
    try:
        if isinstance(observed_at, datetime):
            parsed_at = observed_at
        elif isinstance(observed_at, str):
            parsed_at = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
        else:
            return False
    except ValueError:
        return False
    row_count = value.get("row_count")
    return (
        parsed_at.tzinfo is not None
        and parsed_at.utcoffset() is not None
        and isinstance(value.get("scope_id"), str)
        and bool(value["scope_id"].strip())
        and isinstance(row_count, int)
        and not isinstance(row_count, bool)
        and row_count >= 0
    )


def is_complete_read_only_source(value: Any) -> bool:
    """Require explicit source success, completeness and read-only provenance."""
    if not isinstance(value, dict):
        return False
    return (
        str(value.get("status") or "").upper()
        in {"VERIFIED", "VERIFIED_ROWS", "VERIFIED_SCOPE", "OK", "COMPLETE"}
        and value.get("scope_complete") is True
        and value.get("read_only") is True
        and bool(str(value.get("source") or "").strip())
        and value.get("error") in (None, "")
        and has_complete_source_metadata(value)
    )
