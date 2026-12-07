from __future__ import annotations

from dataclasses import dataclass

from fastmcp import FastMCP

from .bundles import ToolBundle
from .config import AppSettings
from .models.library import (
    LibraryManifest,
    ToolBundleDescriptor,
    ToolDescriptor,
)
from .tools.agent import build_agent_bundle
from .tools.health import build_health_bundle
from .tools.intelligence import build_intelligence_bundle
from .tools.library import build_library_bundle
from .tools.models import build_model_bundle
from .tools.oracle_mes import build_oracle_mes_bundle
from .tools.sap import build_sap_bundle
from .tools.sql_builder import build_sql_builder_bundle
from .tools.traceability import build_traceability_bundle
from .tools.workers import build_workers_bundle
from .tools.mining import build_mining_bundle  # noqa: F401


@dataclass(frozen=True, slots=True)
class ToolLibrary:
    name: str
    namespace: str
    description: str
    version: str
    bundles: tuple[ToolBundle, ...]

    @property
    def tools(self) -> tuple[ToolDescriptor, ...]:
        return tuple(tool for bundle in self.bundles for tool in bundle.tools)

    def manifest(self, settings: AppSettings) -> LibraryManifest:
        return LibraryManifest(
            name=self.name,
            namespace=self.namespace,
            description=self.description,
            version=self.version,
            environment=settings.environment,
            bundles=[
                ToolBundleDescriptor(
                    name=bundle.name,
                    description=bundle.description,
                    tool_count=len(bundle.tools),
                )
                for bundle in self.bundles
            ],
            tools=list(self.tools),
            metadata={
                "server_name": settings.name,
                "transport": settings.transport,
                "agent_mode": True,
                "model_routing_enabled": True,
                "model_session_budgeting_enabled": True,
                "model_invocation_enabled": True,
                "model_default_token_budget": settings.model_default_token_budget,
                "model_default_remote_call_budget": settings.model_default_remote_call_budget,
                "model_local_first": settings.model_local_first,
                "workspace_snapshot_enabled": True,
                "workspace_plan_enabled": True,
                "runtime_contract_enabled": True,
                "model_routing_mode": settings.model_routing_mode,
                "write_policy": settings.write_policy,
                "write_auto_approve": settings.write_auto_approve,
                "write_max_bytes": settings.write_max_bytes,
                "integration_entrypoint": {
                    "name": "mes_mcp",
                    "kind": "stdio",
                    "command": ["mes_mcp"],
                    "secondary_command": ["uv", "run", "python", "-m", "mes_mcp"],
                },
            },
        )

    def register(self, server: FastMCP, settings: AppSettings) -> None:
        for bundle in self.bundles:
            bundle.register(server, settings, self)


def build_default_library(settings: AppSettings) -> ToolLibrary:
    return ToolLibrary(
        name=settings.library_name,
        namespace=settings.library_namespace,
        description=settings.library_description,
        version=settings.version,
        bundles=(
            build_agent_bundle(),
            build_model_bundle(),
            build_library_bundle(),
            build_health_bundle(),
            build_intelligence_bundle(),
            build_workers_bundle(),
            build_traceability_bundle(),
            build_oracle_mes_bundle(),
            build_sql_builder_bundle(),
            build_sap_bundle(),
            build_mining_bundle(),  # mining scan + ES search
        ),
    )
