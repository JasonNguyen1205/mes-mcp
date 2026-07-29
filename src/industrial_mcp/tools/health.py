from __future__ import annotations

from fastmcp import FastMCP

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.health import HealthCheckResult
from ..models.common import ServerInfo
from ..models.library import ToolDescriptor


def build_health_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="health_check",
            namespace="core",
            description="Return a readiness payload for the industrial MCP tool library.",
            tags=["health", "core", "fcoder"],
        ),
    )

    def register(server: FastMCP, settings: AppSettings, library) -> None:
        @server.tool(
            name="health_check",
            description="Return a readiness payload for the industrial MCP tool library.",
        )
        def health_check() -> dict[str, object]:
            result = HealthCheckResult(
                status="ok",
                service=ServerInfo(
                    name=settings.name,
                    version=settings.version,
                    environment=settings.environment,
                    library_name=settings.library_name,
                    library_namespace=settings.library_namespace,
                ),
                library=library.manifest(settings),
                transport=settings.transport,
            )
            return result.model_dump()

    return ToolBundle(
        name="core",
        description="Core operational tools.",
        tools=tools,
        register=register,
    )
