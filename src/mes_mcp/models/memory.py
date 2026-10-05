from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from .providers import ModelInvocationResult


WorkspaceMemoryKind = Literal[
    "manifest",
    "snapshot",
    "plan",
    "bootstrap",
    "model_invocation",
]


class WorkspaceMemoryContext(BaseModel):
    workspace_root: str = Field(description="Absolute workspace root path.")
    manifest_hash: str | None = Field(default=None, description="Last known manifest hash.")
    snapshot_hash: str | None = Field(default=None, description="Last known snapshot hash.")
    plan_hash: str | None = Field(default=None, description="Last known plan hash.")
    updated_at: datetime = Field(description="UTC timestamp of the latest context update.")
    source: str = Field(default="agent", description="Source of the remembered context.")
    notes: list[str] = Field(default_factory=list, description="Human-readable memory notes.")


class WorkspaceMemoryCacheEntry(BaseModel):
    key: str = Field(description="Stable cache key.")
    kind: WorkspaceMemoryKind = Field(description="Memory entry kind.")
    workspace_root: str = Field(description="Absolute workspace root path.")
    created_at: datetime = Field(description="UTC creation timestamp.")
    updated_at: datetime = Field(description="UTC update timestamp.")
    manifest_hash: str | None = Field(default=None, description="Manifest hash used in the cache key.")
    snapshot_hash: str | None = Field(default=None, description="Snapshot hash used in the cache key.")
    plan_hash: str | None = Field(default=None, description="Plan hash used in the cache key.")
    provider_id: str | None = Field(default=None, description="Provider associated with the cached result.")
    task_kind: str | None = Field(default=None, description="Task kind associated with the cache entry.")
    result: ModelInvocationResult | None = Field(
        default=None,
        description="Cached model invocation result, if applicable.",
    )
    metadata: dict[str, Any] = Field(default_factory=dict, description="Auxiliary cache metadata.")


class WorkspaceMemorySummary(BaseModel):
    workspace_root: str = Field(description="Absolute workspace root path.")
    context: WorkspaceMemoryContext | None = Field(default=None, description="Last remembered workspace context.")
    cache_entry_count: int = Field(description="Number of cached entries.")
    cache_hit_count: int = Field(description="Number of cache hits served in the current store.")
    cache_miss_count: int = Field(description="Number of cache misses served in the current store.")
    last_cache_key: str | None = Field(default=None, description="Last cache key used.")
    last_updated_at: datetime = Field(description="UTC timestamp of the latest cache update.")
    entries: list[WorkspaceMemoryCacheEntry] = Field(default_factory=list, description="Cached entries.")
