from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


AuditAction = Literal[
    "thinking.start",
    "thinking.update",
    "thinking.complete",
    "plan.create",
    "plan.update",
    "plan.complete",
    "plan.archive",
    "model.session.start",
    "model.session.update",
    "model.invoke",
    "write.request",
    "write.approve",
    "write.reject",
    "write.edit",
    "write.patch",
]


class AuditRecord(BaseModel):
    event_id: str = Field(description="Stable audit event identifier.")
    action: AuditAction = Field(description="Audit action type.")
    target: str = Field(description="Affected target path or session.")
    status: str = Field(description="Resulting status.")
    created_at: datetime = Field(description="UTC timestamp of the event.")
    actor: str = Field(description="Actor performing the action.")
    approval_id: str | None = Field(default=None, description="Related approval identifier.")
    session_id: str | None = Field(default=None, description="Related thinking session identifier.")
    summary: str = Field(description="Human-readable summary.")
    details: dict[str, Any] = Field(default_factory=dict, description="Structured metadata.")
