from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


WorkspaceWriteOperation = Literal["edit_workspace_file", "apply_patch_workspace"]
WorkspaceWriteStatus = Literal["pending", "approved", "rejected", "applied", "failed"]


class WorkspaceWritePolicy(BaseModel):
    mode: Literal["approval_required", "auto_approve"] = Field(
        default="approval_required",
        description="Whether write operations require explicit approval.",
    )
    max_bytes: int = Field(default=100_000, description="Maximum bytes per write.")
    allow_new_files: bool = Field(
        default=True,
        description="Whether new files may be created through agent writes.",
    )
    allow_patch_apply: bool = Field(
        default=True,
        description="Whether patch-based writes are enabled.",
    )


class WorkspaceWriteRequest(BaseModel):
    approval_id: str = Field(description="Approval identifier.")
    operation: WorkspaceWriteOperation = Field(description="Requested write operation.")
    target: str = Field(description="Target file or workspace path.")
    summary: str = Field(description="Human-readable summary of the requested write.")
    status: WorkspaceWriteStatus = Field(description="Current approval or execution state.")
    created_at: datetime = Field(description="UTC timestamp of creation.")
    approved_at: datetime | None = Field(default=None, description="UTC approval timestamp.")
    rejected_at: datetime | None = Field(default=None, description="UTC rejection timestamp.")
    applied_at: datetime | None = Field(default=None, description="UTC write timestamp.")
    reviewer: str | None = Field(default=None, description="Reviewer identity, if any.")
    reviewer_note: str | None = Field(default=None, description="Optional reviewer note.")
    preview: str = Field(description="Preview of the intended content or patch.")


class WorkspaceWriteResult(BaseModel):
    approval_id: str = Field(description="Approval identifier used for the write.")
    operation: WorkspaceWriteOperation = Field(description="Applied write operation.")
    target: str = Field(description="Target file or workspace path.")
    status: WorkspaceWriteStatus = Field(description="Execution result.")
    applied: bool = Field(description="Whether the write was applied.")
    preview: str = Field(description="Preview or diff summary.")
    bytes_written: int = Field(description="Number of bytes written to disk.")
    notes: list[str] = Field(default_factory=list, description="Execution notes.")

