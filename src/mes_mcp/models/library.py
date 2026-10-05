from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ToolDescriptor(BaseModel):
    name: str = Field(description="Tool name exposed through MCP.")
    namespace: str = Field(description="Logical namespace for the tool.")
    description: str = Field(description="Human-readable tool description.")
    tags: list[str] = Field(default_factory=list, description="Semantic tags.")


class ToolBundleDescriptor(BaseModel):
    name: str = Field(description="Bundle name.")
    description: str = Field(description="Bundle description.")
    tool_count: int = Field(description="Number of tools in the bundle.")


class LibraryManifest(BaseModel):
    name: str = Field(description="Library name.")
    namespace: str = Field(description="Library namespace.")
    description: str = Field(description="Library summary.")
    version: str = Field(description="Library version.")
    environment: str = Field(description="Runtime environment.")
    bundles: list[ToolBundleDescriptor] = Field(default_factory=list)
    tools: list[ToolDescriptor] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

