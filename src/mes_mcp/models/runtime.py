from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .memory import WorkspaceMemorySummary
from .providers import ModelSessionPolicy, ModelStrategy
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
    model_strategy: ModelStrategy = Field(description="Active model routing strategy.")
    recommended_session_lifecycle: list[str] = Field(default_factory=list)
    plan_statuses: list[WorkspacePlanStatus] = Field(default_factory=list)


class AgentBootstrap(BaseModel):
    agent_profile: dict[str, Any] = Field(description="Agent operating profile.")
    runtime_contract: RuntimeContract = Field(description="Runtime contract for IDE bootstrap.")
    model_strategy: ModelStrategy = Field(description="Model routing strategy for the runtime.")
    session_policy: ModelSessionPolicy = Field(description="Default model session policy.")
    workspace_memory: WorkspaceMemorySummary | None = Field(
        default=None,
        description="Workspace memory summary captured during bootstrap.",
    )
    bootstrap_order: list[str] = Field(default_factory=list, description="Suggested bootstrap sequence.")
