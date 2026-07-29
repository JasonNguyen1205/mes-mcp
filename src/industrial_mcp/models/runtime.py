from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .workspace import WorkspacePlanStatus


class IntegrationEntrypoint(BaseModel):
    name: str = Field(description="Entrypoint name.")
    kind: Literal["cli", "stdio", "http", "json"] = Field(description="Entrypoint transport kind.")
    command: list[str] = Field(default_factory=list, description="Command to start the runtime.")
    environment: dict[str, str] = Field(default_factory=dict, description="Environment variables.")
    description: str = Field(description="Entrypoint description.")


class RuntimeContract(BaseModel):
    name: str = Field(description="Runtime name.")
    library_name: str = Field(description="Library name.")
    namespace: str = Field(description="Library namespace.")
    purpose: str = Field(description="Primary runtime purpose.")
    transport: str = Field(description="Default transport.")
    entrypoints: list[IntegrationEntrypoint] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)
    workspace_policy: dict[str, Any] = Field(default_factory=dict)
    recommended_session_lifecycle: list[str] = Field(default_factory=list)
    plan_statuses: list[WorkspacePlanStatus] = Field(default_factory=list)

