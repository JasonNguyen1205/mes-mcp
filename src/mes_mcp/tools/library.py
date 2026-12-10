from __future__ import annotations

from fastmcp import FastMCP

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor
from ..runtime.workspace_memory import memory_store
from ..tool_metadata import register_tool


def build_library_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="get_library_manifest",
            namespace="library",
            description="Return the machine-readable manifest for this MCP tool library.",
            tags=["manifest", "library", "industrial"],
        ),
        ToolDescriptor(
            name="list_library_tools",
            namespace="library",
            description="List all tools available in the current library.",
            tags=["catalog", "library", "industrial"],
        ),
    )

    def register(server: FastMCP, settings: AppSettings, library) -> None:
        @register_tool(server,
            name="get_library_manifest",
            description="Return the machine-readable manifest for this MCP tool library.",
        )
        def get_library_manifest() -> dict[str, object]:
            manifest = library.manifest(settings)
            store = memory_store()
            store.remember_context(
                manifest_hash=store.fingerprint(manifest.model_dump(mode="json")),
                source="library",
                notes=["Library manifest was requested and remembered."],
            )
            return manifest.model_dump(mode="json")

        @register_tool(server,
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
