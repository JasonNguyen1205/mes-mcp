from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

from fastmcp import Client

from mes_mcp.app import _build_instructions, create_server
from mes_mcp.config import AppSettings
from mes_mcp.library import build_default_library


def _settings() -> AppSettings:
    return AppSettings(
        name="mes_mcp_test",
        version="0.3.0",
        library_name="mes_mcp_test",
        library_namespace="mes.mcp.test",
        library_description="MES MCP startup contract test.",
        environment="test",
        log_level="WARNING",
        transport="stdio",
        host="127.0.0.1",
        port=8000,
    )


def test_get_agent_profile_is_read_only(tmp_path: Path) -> None:
    async def check() -> None:
        server = create_server(_settings())
        with (
            patch("mes_mcp.tools.agent._workspace_root", return_value=tmp_path),
            patch(
                "mes_mcp.tools.agent.memory_store",
                side_effect=AssertionError("read-only profile lookup must not access memory store"),
            ),
        ):
            async with Client(server) as client:
                result = await client.call_tool("get_agent_profile", {})

        assert not result.is_error
        assert result.data["mode"] == "agent"
        assert "bootstrap_agent_runtime" not in result.data["recommended_flow"]
        assert "bootstrap_agent_runtime" in result.data["capability_gated_operations"]
        assert not (tmp_path / ".mes_mcp").exists()

    asyncio.run(check())


def test_startup_instructions_respect_task_scoped_capabilities() -> None:
    settings = _settings()
    instructions = _build_instructions(settings, build_default_library(settings))

    assert "All registered tools are available to an unscoped agent" in instructions
    assert "when an explicit profile is active, use only its exact granted tools" in instructions
    assert "Tool availability is not user consent" in instructions
    assert "bootstrap_agent_runtime persists workspace memory" in instructions
    assert "workspace_snapshot persists a workspace fingerprint" in instructions
    assert "Never call tools absent from the current provider registry" in instructions
