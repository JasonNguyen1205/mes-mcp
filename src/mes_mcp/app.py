from __future__ import annotations

from fastmcp import FastMCP

from .config import AppSettings, load_settings
from .library import build_default_library
from .logging import configure_logging


def _build_instructions(settings: AppSettings, library) -> str:
    bundle_names = ", ".join(bundle.name for bundle in library.bundles)
    tool_names = ", ".join(tool.name for tool in library.tools)
    return (
        f"{settings.library_description} "
        "This server is optimized as a stdio MCP tool library for MES. "
        "Use it in agent mode the same way a coding agent would use a tool "
        "library: inspect the manifest first, then discover tools, then read "
        "or search the workspace as needed. "
        "Public-output policy: never expose model-internal reasoning. When referring to historical ERP naming, "
        "use only the phrase 'previous ERP'; mask restricted legacy naming even when embedded in a physical "
        "identifier. Do not infer source-system provenance from an object name. Missing or failed evidence is "
        "UNVERIFIED, not zero activity. This instruction complements, but does not replace, output sanitization. "
        "For full agent-mode startup, call bootstrap_agent_runtime, get_agent_profile, "
        "get_runtime_contract, get_model_strategy, workspace_snapshot, and create_workspace_plan before making writes. "
        f"Available bundles: {bundle_names}. "
        f"Registered tools: {tool_names}."
    )


def create_server(settings: AppSettings | None = None) -> FastMCP:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    library = build_default_library(settings)

    server = FastMCP(
        name=settings.name,
        instructions=_build_instructions(settings, library),
        version=settings.version,
    )

    library.register(server, settings)
    return server
