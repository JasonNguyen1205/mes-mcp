from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastmcp import FastMCP

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from industrial_mcp.app import create_server
from industrial_mcp.config import AppSettings, load_settings
from industrial_mcp.library import build_default_library
from industrial_mcp.tools import agent as agent_tools


class SmokeTests(unittest.TestCase):
    def test_load_settings_uses_defaults(self) -> None:
        settings = load_settings({})

        self.assertEqual(settings.name, "fcoder-mcp")
        self.assertEqual(settings.transport, "stdio")
        self.assertEqual(settings.port, 8000)

    def test_create_server_returns_fastmcp(self) -> None:
        settings = AppSettings(
            name="fcoder-mcp",
            version="0.3.0",
            library_name="fcoder-mcp",
            library_namespace="fcoder.mcp",
            library_description="FCoder MCP tool library.",
            environment="test",
            log_level="WARNING",
            transport="stdio",
            host="127.0.0.1",
            port=8000,
        )
        server = create_server(settings)

        self.assertIsInstance(server, FastMCP)
        self.assertTrue(hasattr(server, "run"))
        self.assertIn("health_check", getattr(server, "_tool_manager")._tools)
        self.assertIn("get_agent_profile", getattr(server, "_tool_manager")._tools)
        self.assertIn("start_thinking_session", getattr(server, "_tool_manager")._tools)
        self.assertIn("workspace_snapshot", getattr(server, "_tool_manager")._tools)
        self.assertIn("create_workspace_plan", getattr(server, "_tool_manager")._tools)
        self.assertIn("get_runtime_contract", getattr(server, "_tool_manager")._tools)
        self.assertIn("edit_workspace_file", getattr(server, "_tool_manager")._tools)
        self.assertIn("apply_patch_workspace", getattr(server, "_tool_manager")._tools)
        self.assertIn("list_audit_events", getattr(server, "_tool_manager")._tools)

    def test_library_manifest_includes_fcoder_catalog(self) -> None:
        settings = AppSettings(
            name="fcoder-mcp",
            version="0.3.0",
            library_name="fcoder-mcp",
            library_namespace="fcoder.mcp",
            library_description="FCoder MCP tool library.",
            environment="test",
            log_level="WARNING",
            transport="stdio",
            host="127.0.0.1",
            port=8000,
        )
        library = build_default_library(settings)
        manifest = library.manifest(settings)

        self.assertEqual(manifest.name, "fcoder-mcp")
        self.assertEqual(manifest.namespace, "fcoder.mcp")
        self.assertGreaterEqual(len(manifest.tools), 20)
        self.assertTrue(manifest.metadata["workspace_snapshot_enabled"])
        self.assertTrue(manifest.metadata["workspace_plan_enabled"])
        self.assertTrue(manifest.metadata["runtime_contract_enabled"])
        self.assertEqual(
            manifest.metadata["integration_entrypoint"]["secondary_command"],
            ["python", "-m", "industrial_mcp"],
        )

    def test_write_approval_helpers_cycle_state(self) -> None:
        agent_tools._APPROVALS.clear()
        request = agent_tools._store_request(
            operation="edit_workspace_file",
            target="README.md",
            summary="Update README",
            preview="target: README.md\nbytes: 12\ncontent:\nhello",
        )

        self.assertEqual(request.status, "pending")
        approved = agent_tools._update_request(
            request.approval_id,
            status="approved",
        )
        self.assertEqual(approved.status, "approved")
        self.assertIn(request.approval_id, agent_tools._APPROVALS)

    def test_thinking_session_helpers_store_structured_state(self) -> None:
        agent_tools._THINKING_SESSIONS.clear()
        session = agent_tools._store_thinking_session(
            objective="Refactor the agent runtime",
            summary="Start with a structured plan.",
            confidence=0.7,
            observations=["Workspace contains a working fcoder MCP scaffold."],
            assumptions=["Current workspace is the source of truth."],
            next_actions=["Inspect agent tools", "Add write approval flow"],
        )

        updated = agent_tools._update_thinking_session(
            session.session_id,
            observation="Audit trail is required for every write.",
            decision="Use explicit approval gating before writes.",
            next_action="Verify patch preview and rollback metadata.",
        )

        self.assertEqual(updated.status, "active")
        self.assertGreaterEqual(len(updated.steps), 3)
        self.assertIn(session.session_id, agent_tools._THINKING_SESSIONS)

    def test_workspace_snapshot_and_plan_helpers(self) -> None:
        agent_tools._THINKING_SESSIONS.clear()
        agent_tools._APPROVALS.clear()
        agent_tools._AUDIT_CACHE.clear()
        agent_tools._WORKSPACE_PLANS.clear()

        with tempfile.TemporaryDirectory() as temp_dir:
            previous_cwd = Path.cwd()
            try:
                os.chdir(temp_dir)
                Path("src").mkdir(parents=True, exist_ok=True)
                Path("src/app.py").write_text("print('hello')\n", encoding="utf-8")

                settings = AppSettings()
                library = build_default_library(settings)

                snapshot = agent_tools._workspace_snapshot(
                    library,
                    settings,
                    root=".",
                    max_depth=2,
                    file_limit=20,
                )
                self.assertGreaterEqual(snapshot.file_count, 1)
                self.assertTrue(any(item.path == "src/app.py" for item in snapshot.files))

                plan = agent_tools._store_plan(
                    objective="Deliver local Codex-grade workflow",
                    summary="Seed a plan for workspace orchestration.",
                    steps=[
                        agent_tools.WorkspacePlanStep(
                            index=1,
                            title="Inspect workspace",
                            detail="Collect the snapshot and identify key modules.",
                        )
                    ],
                )
                updated = agent_tools._update_plan(
                    plan.plan_id,
                    status="active",
                    add_step=agent_tools.WorkspacePlanStep(
                        index=2,
                        title="Implement tools",
                        detail="Add snapshot, plan, and runtime contract support.",
                    ),
                )
                contract = agent_tools._runtime_contract(settings, library)

                self.assertEqual(updated.status, "active")
                self.assertEqual(len(updated.steps), 2)
                self.assertEqual(contract.transport, "stdio")
                self.assertIn("workspace-plan", contract.capabilities)
            finally:
                os.chdir(previous_cwd)


if __name__ == "__main__":
    unittest.main()
