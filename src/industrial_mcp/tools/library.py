from __future__ import annotations

from fastmcp import FastMCP

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor


def build_library_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="get_library_manifest",
            namespace="library",
            description="Return the machine-readable manifest for this MCP tool library.",
            tags=["manifest", "library", "fcoder"],
        ),
        ToolDescriptor(
            name="list_library_tools",
            namespace="library",
            description="List all tools available in the current library.",
            tags=["catalog", "library", "fcoder"],
        ),
    )

    def register(server: FastMCP, settings: AppSettings, library) -> None:
        @server.tool(
            name="get_library_manifest",
            description="Return the machine-readable manifest for this MCP tool library.",
        )
        def get_library_manifest() -> dict[str, object]:
            return library.manifest(settings).model_dump()

        @server.tool(
            name="list_library_tools",
            description="List all tools available in the current library.",
        )
        def list_library_tools() -> list[dict[str, object]]:
            return [tool.model_dump() for tool in library.tools]

    return ToolBundle(
        name="library",
        description="Self-describing library metadata tools.",
        tools=tools,
        register=register,
    )
