from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


WorkspacePlanStatus = Literal["draft", "active", "blocked", "completed", "archived"]


class WorkspaceSnapshotFile(BaseModel):
    path: str = Field(description="Relative file path inside the workspace.")
    size: int = Field(description="File size in bytes.")
    modified_at: datetime | None = Field(
        default=None, description="Last modified time if available."
    )
    digest: str | None = Field(default=None, description="Optional SHA256 digest.")


class WorkspaceSnapshot(BaseModel):
    workspace_root: str = Field(description="Absolute workspace root path.")
    generated_at: datetime = Field(description="UTC timestamp when the snapshot was generated.")
    file_count: int = Field(description="Number of discovered files.")
    total_bytes: int = Field(description="Total byte size of indexed files.")
    bundles: list[str] = Field(default_factory=list, description="Active tool bundle names.")
    tools: list[str] = Field(default_factory=list, description="Active tool names.")
    thinking_sessions: int = Field(description="Number of active thinking sessions.")
    pending_writes: int = Field(description="Number of pending write approvals.")
    recent_audit_events: int = Field(description="Number of audit events included in the snapshot.")
    files: list[WorkspaceSnapshotFile] = Field(default_factory=list, description="Indexed files.")
    notes: list[str] = Field(default_factory=list, description="Snapshot notes.")


class WorkspacePlanStep(BaseModel):
    index: int = Field(description="Step index starting from 1.")
    title: str = Field(description="Short action title.")
    detail: str = Field(description="Detailed step description.")
    status: Literal["todo", "doing", "blocked", "done"] = Field(
        default="todo",
        description="Current step status.",
    )


class WorkspacePlan(BaseModel):
    plan_id: str = Field(description="Stable plan identifier.")
    objective: str = Field(description="Plan objective.")
    status: WorkspacePlanStatus = Field(description="Plan lifecycle status.")
    summary: str = Field(description="Plan summary.")
    created_at: datetime = Field(description="UTC creation timestamp.")
    updated_at: datetime = Field(description="UTC update timestamp.")
    owner: str = Field(default="agent", description="Plan owner or actor.")
    steps: list[WorkspacePlanStep] = Field(default_factory=list, description="Ordered execution steps.")
    dependencies: list[str] = Field(default_factory=list, description="External dependencies or blockers.")
    artifacts: list[str] = Field(default_factory=list, description="Related artifact paths.")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Free-form metadata.")

