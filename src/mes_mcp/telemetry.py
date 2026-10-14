"""Structured chain telemetry and audit for MCP tool calls.

Records chain-level and step-level events with provenance, timing,
tool names, results, and error classification into a structured log.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


# ---------------------------------------------------------------------------
# Event types
# ---------------------------------------------------------------------------

CHAIN_EVENT = "chain"
STEP_EVENT = "step"
TOOL_CALL_EVENT = "tool_call"
RETRY_EVENT = "retry"


@dataclass(frozen=True, slots=True)
class ChainEvent:
    """Audit event for chain lifecycle."""
    event_id: str
    chain_id: str
    event_type: str = CHAIN_EVENT
    action: str = ""             # create, step_start, step_complete, complete, fail, cancel
    status: str = ""             # draft, running, completed, failed
    tool_summary: str = ""       # brief summary of what the chain did
    duration_ms: float = 0.0
    error_category: str = ""
    provenance_sources: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "chain_id": self.chain_id,
            "event_type": self.event_type,
            "action": self.action,
            "status": self.status,
            "tool_summary": self.tool_summary,
            "duration_ms": round(self.duration_ms, 2),
            "error_category": self.error_category,
            "provenance_sources": list(self.provenance_sources),
            "created_at": self.created_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class StepEvent:
    """Audit event for individual step execution."""
    event_id: str
    chain_id: str
    step_id: str
    tool_name: str = ""
    input_hash: str = ""         # truncated hash of input for dedup
    status: str = "success"      # success, failed, blocked, skipped
    result_keys: tuple[str, ...] = ()
    row_count: int = 0
    duration_ms: float = 0.0
    retry_count: int = 0
    error_category: str = ""
    read_only: bool = True
    provenance_sources: tuple[str, ...] = ()
    confidence: str = "unknown"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "chain_id": self.chain_id,
            "step_id": self.step_id,
            "tool_name": self.tool_name,
            "input_hash": self.input_hash,
            "status": self.status,
            "result_keys": list(self.result_keys),
            "row_count": self.row_count,
            "duration_ms": round(self.duration_ms, 2),
            "retry_count": self.retry_count,
            "error_category": self.error_category,
            "read_only": self.read_only,
            "provenance_sources": list(self.provenance_sources),
            "confidence": self.confidence,
            "created_at": self.created_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class ToolCallEvent:
    """Audit event for individual tool call within a step."""
    event_id: str
    chain_id: str
    step_id: str
    tool_name: str
    input_preview: str = ""     # first 200 chars of serialized input
    output_size_bytes: int = 0
    read_only: bool = True
    guardrail_passed: bool = True
    error_category: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "chain_id": self.chain_id,
            "step_id": self.step_id,
            "tool_name": self.tool_name,
            "input_preview": self.input_preview[:200],
            "output_size_bytes": self.output_size_bytes,
            "read_only": self.read_only,
            "guardrail_passed": self.guardrail_passed,
            "error_category": self.error_category,
            "created_at": self.created_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class RetryEvent:
    """Audit event for retry attempt."""
    event_id: str
    chain_id: str
    step_id: str
    attempt: int
    delay_ms: float = 0.0
    error_category: str = ""
    retry_policy: str = "no_retry"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "chain_id": self.chain_id,
            "step_id": self.step_id,
            "attempt": self.attempt,
            "delay_ms": round(self.delay_ms, 2),
            "error_category": self.error_category,
            "retry_policy": self.retry_policy,
            "created_at": self.created_at.isoformat(),
        }


# ---------------------------------------------------------------------------
# Telemetry collector
# ---------------------------------------------------------------------------

@dataclass
class TelemetryCollector:
    """Accumulates chain-level and step-level telemetry events."""
    chain_id: str = ""
    _events: list[dict[str, Any]] = field(default_factory=list)
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def record(self, event: dict[str, Any]) -> None:
        self._events.append(event)

    @property
    def events(self) -> list[dict[str, Any]]:
        return list(self._events)

    @property
    def step_events(self) -> list[StepEvent]:
        return [s for s in self._events if isinstance(s, StepEvent)]

    @property
    def tool_events(self) -> list[ToolCallEvent]:
        return [t for t in self._events if isinstance(t, ToolCallEvent)]

    @property
    def chain_events(self) -> list[ChainEvent]:
        return [c for c in self._events if isinstance(c, ChainEvent)]

    @property
    def total_tool_calls(self) -> int:
        return len(self.tool_events)

    @property
    def failed_steps(self) -> list[StepEvent]:
        return [s for s in self.step_events if s.status == "failed"]

    @property
    def total_duration_ms(self) -> float:
        now = datetime.now(timezone.utc)
        return (now - self.start_time).total_seconds() * 1000

    def summary(self) -> dict[str, Any]:
        """Return a compact telemetry summary for audit/completion reporting."""
        step_summaries = [s.as_dict() for s in self.step_events]
        tool_summaries = [t.as_dict() for t in self.tool_events]
        return {
            "chain_id": self.chain_id,
            "duration_ms": round(self.total_duration_ms, 2),
            "total_tool_calls": self.total_tool_calls,
            "step_events_count": len(self.step_events),
            "failed_step_count": len(self.failed_steps),
            "error_categories_seen": sorted(set(
                s.error_category for s in self.step_events if s.error_category
            )),
            "steps": step_summaries,
            "tool_calls": tool_summaries,
        }

    def as_json(self) -> str:
        return json.dumps({
            "chain_id": self.chain_id,
            "start_time": self.start_time.isoformat(),
            "duration_ms": round(self.total_duration_ms, 2),
            "total_tool_calls": self.total_tool_calls,
            "events_count": len(self._events),
            "events": [e.as_dict() if hasattr(e, "as_dict") else e for e in self._events],
        }, indent=2, default=str)


# ---------------------------------------------------------------------------
# Builder helpers
# ---------------------------------------------------------------------------

def build_chain_event(
    chain_id: str, action: str, status: str = "", **kwargs
) -> ChainEvent:
    """Build a chain lifecycle audit event."""
    return ChainEvent(
        event_id=uuid.uuid4().hex[:16],
        chain_id=chain_id,
        action=action,
        status=status,
        **kwargs,
    )


def build_step_event(
    chain_id: str, step_id: str, tool_name: str = "",
    input_data: Any | None = None, **kwargs
) -> StepEvent:
    """Build a step audit event."""
    input_hash = ""
    if input_data and isinstance(input_data, (dict, list)):
        import hashlib
        h = hashlib.md5(json.dumps(input_data, default=str).encode())
        input_hash = h.hexdigest()[:16]

    return StepEvent(
        event_id=uuid.uuid4().hex[:16],
        chain_id=chain_id,
        step_id=step_id,
        tool_name=tool_name,
        input_hash=input_hash,
        **kwargs,
    )


def build_tool_call_event(
    chain_id: str, step_id: str, tool_name: str,
    input_data: Any | None = None, **kwargs
) -> ToolCallEvent:
    """Build a tool-call audit event."""
    preview = ""
    if input_data and isinstance(input_data, (str, dict)):
        preview = json.dumps(input_data, default=str)[:200]

    return ToolCallEvent(
        event_id=uuid.uuid4().hex[:16],
        chain_id=chain_id,
        step_id=step_id,
        tool_name=tool_name,
        input_preview=preview,
        **kwargs,
    )


def build_retry_event(
    chain_id: str, step_id: str, attempt: int,
    delay_ms: float = 0.0, error_category: str = "", **kwargs
) -> RetryEvent:
    """Build a retry audit event."""
    return RetryEvent(
        event_id=uuid.uuid4().hex[:16],
        chain_id=chain_id,
        step_id=step_id,
        attempt=attempt,
        delay_ms=delay_ms,
        error_category=error_category,
        **kwargs,
    )
