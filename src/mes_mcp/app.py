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
        "Start with get_agent_profile, get_runtime_contract, and get_model_strategy when those tools are available. "
        "All registered tools are available to an unscoped agent. Task profiles are optional restrictions: "
        "when an explicit profile is active, use only its exact granted tools; otherwise do not impose a "
        "default allowlist. Never call tools absent from the current provider registry. Tool availability "
        "is not user consent: the MCP client must request Allow, Always Allow, or Deny before each tool call, "
        "and a denial must never be bypassed or retried. "
        "bootstrap_agent_runtime persists workspace memory, workspace_snapshot persists a workspace fingerprint, "
        "and create_workspace_plan creates workspace state; invoke each only when the active task explicitly "
        "authorizes the corresponding capability. For full agent-mode workflows outside a restricted task, "
        "use these capabilities only when authorized and required. "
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
