from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastmcp import Client, FastMCP

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from mes_mcp.app import create_server
from mes_mcp.config import AppSettings, load_settings
from mes_mcp.revision import SOURCE_REVISION
from mes_mcp.library import build_default_library
from mes_mcp.runtime import model_runtime
from mes_mcp.tools import agent as agent_tools
from mes_mcp.tools import models as model_tools


class SmokeTests(unittest.TestCase):
    def test_load_settings_uses_defaults(self) -> None:
        settings = load_settings({})

        self.assertEqual(settings.name, "mes_mcp")
        self.assertEqual(settings.transport, "stdio")
        self.assertEqual(settings.port, 8000)

    def test_load_settings_loads_dotenv_without_overriding_process_env(self) -> None:
        from unittest.mock import patch

        with patch("mes_mcp.config.load_dotenv") as load_dotenv:
            load_settings()
        load_dotenv.assert_called_once_with(override=False)

    def test_create_server_returns_fastmcp(self) -> None:
        settings = AppSettings(
            name="mes_mcp",
            version="0.3.0",
            library_name="mes_mcp",
            library_namespace="mes.mcp",
            library_description="MES MCP tool library.",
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
        self.assertIn("bootstrap_agent_runtime", getattr(server, "_tool_manager")._tools)
        self.assertIn("start_thinking_session", getattr(server, "_tool_manager")._tools)
        self.assertIn("start_model_session", getattr(server, "_tool_manager")._tools)
        self.assertIn("workspace_snapshot", getattr(server, "_tool_manager")._tools)
        self.assertIn("create_workspace_plan", getattr(server, "_tool_manager")._tools)
        self.assertIn("get_runtime_contract", getattr(server, "_tool_manager")._tools)
        self.assertIn("list_model_providers", getattr(server, "_tool_manager")._tools)
        self.assertIn("invoke_model", getattr(server, "_tool_manager")._tools)
        self.assertIn("recommend_model_route", getattr(server, "_tool_manager")._tools)
        self.assertIn("get_model_strategy", getattr(server, "_tool_manager")._tools)
        self.assertIn("edit_workspace_file", getattr(server, "_tool_manager")._tools)
        self.assertIn("apply_patch_workspace", getattr(server, "_tool_manager")._tools)
        self.assertIn("list_audit_events", getattr(server, "_tool_manager")._tools)
        registered_tools = getattr(server, "_tool_manager")._tools
        for tool_name in (
            "oracle_mes_program_inventory",
            "oracle_mes_source_search",
            "oracle_mes_connection_status",
            "oracle_mes_semantic_objects",
            "oracle_mes_semantic_sample",
            "oracle_mes_semantic_overlap",
            "oracle_mes_semantic_column_candidates",
            "sap_knowledge_search",
            "sap_link_health",
            "sap_connection_status",
            "sap_object_inventory",
            "sap_object_columns",
            "sap_custom_po_source_metadata",
            "sap_allowed_objects",
            "sap_order_component_requirements",
            "sap_material_procurement_evidence",
            "sap_material_stock",
            "sap_bom_assignments",
            "sap_verify_reference_schema",
            "sap_bom_structure_evidence",
            "sap_material_document_evidence",
            "sap_order_shortage_evidence_check",
            "sap_material_readiness_evidence",
            "sap_order_material_staging_readiness",
        ):
            self.assertIn(tool_name, registered_tools)

        # Legacy SAP query wrappers must not be registered in the default runtime.
        self.assertNotIn("sap_query", registered_tools)
        self.assertNotIn("sap_query_metadata", registered_tools)
        self.assertNotIn("sap_query_allowed_objects", registered_tools)

    def test_library_manifest_includes_mes_catalog(self) -> None:
        settings = AppSettings(
            name="mes_mcp",
            version="0.3.0",
            library_name="mes_mcp",
            library_namespace="mes.mcp",
            library_description="MES MCP tool library.",
            environment="test",
            log_level="WARNING",
            transport="stdio",
            host="127.0.0.1",
            port=8000,
        )
        library = build_default_library(settings)
        manifest = library.manifest(settings)

        self.assertEqual(manifest.name, "mes_mcp")
        self.assertEqual(manifest.namespace, "mes.mcp")
        self.assertGreaterEqual(len(manifest.tools), 30)
        self.assertTrue(manifest.metadata["workspace_snapshot_enabled"])
        self.assertTrue(manifest.metadata["workspace_plan_enabled"])
        self.assertTrue(manifest.metadata["runtime_contract_enabled"])
        self.assertTrue(manifest.metadata["model_routing_enabled"])
        self.assertTrue(manifest.metadata["model_session_budgeting_enabled"])
        self.assertTrue(manifest.metadata["model_invocation_enabled"])
        self.assertEqual(manifest.metadata["model_default_token_budget"], 20_000)
        self.assertEqual(manifest.metadata["model_routing_mode"], "balanced")
        self.assertEqual(
            manifest.metadata["integration_entrypoint"]["secondary_command"],
            ["uv", "run", "python", "-m", "mes_mcp"],
        )

    def test_source_revision_tracks_app_version(self) -> None:
        self.assertEqual(SOURCE_REVISION, AppSettings().version)
        self.assertEqual(SOURCE_REVISION, "0.3.0")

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
            observations=["Workspace contains a working MES MCP scaffold."],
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

    def test_current_thinking_session_alias_does_not_error_when_uninitialized(self) -> None:
        previous_sessions = dict(agent_tools._THINKING_SESSIONS)
        agent_tools._THINKING_SESSIONS.clear()
        server = create_server(AppSettings())

        async def exercise() -> None:
            async with Client(server) as client:
                missing = await client.call_tool("get_thinking_session", {"session_id": "current"})
                self.assertFalse(missing.is_error)
                missing_payload = json.loads(missing.content[0].text)
                self.assertEqual(missing_payload["status"], "not_found")

                started = await client.call_tool(
                    "start_thinking_session",
                    {"objective": "test current alias", "summary": "test session", "confidence": 0.5},
                )
                self.assertFalse(started.is_error)
                started_payload = json.loads(started.content[0].text)
                current = await client.call_tool("get_thinking_session", {"session_id": "current"})
                self.assertFalse(current.is_error)
                current_payload = json.loads(current.content[0].text)
                self.assertEqual(current_payload["session_id"], started_payload["session_id"])

        try:
            asyncio.run(exercise())
        finally:
            agent_tools._THINKING_SESSIONS.clear()
            agent_tools._THINKING_SESSIONS.update(previous_sessions)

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
                strategy = model_tools._model_strategy(settings)

                self.assertEqual(updated.status, "active")
                self.assertEqual(len(updated.steps), 2)
                self.assertEqual(contract.transport, "stdio")
                self.assertIn("workspace-plan", contract.capabilities)
                self.assertEqual(contract.model_strategy.routing_mode, "balanced")
                self.assertEqual(contract.entrypoints[0].command, ["uv", "run", "python", "-m", "mes_mcp"])
                self.assertGreaterEqual(len(strategy.providers), 1)
                self.assertEqual(strategy.recommended_routes[0].selected_provider_id, "litellm")
            finally:
                os.chdir(previous_cwd)

    def test_model_provider_registry_detects_api_key_backends(self) -> None:
        previous_value = os.environ.get("OPENAI_API_KEY")
        try:
            os.environ["OPENAI_API_KEY"] = "test-key"
            settings = AppSettings(
                openai_model_enabled=True,
                openai_model_api_key_env="OPENAI_API_KEY",
            )

            providers = model_tools._build_model_providers(settings)
            openai_provider = next(
                provider for provider in providers if provider.provider_id == "openai"
            )
            recommendation = model_tools._select_route(
                settings,
                task_kind="coding",
                complexity="high",
                context_window=16_000,
                needs_tools=True,
            )

            self.assertTrue(openai_provider.available)
            self.assertEqual(openai_provider.api_key_env, "OPENAI_API_KEY")
            self.assertIn(recommendation.selected_provider_id, {"local", "openai"})
        finally:
            if previous_value is None:
                os.environ.pop("OPENAI_API_KEY", None)
            else:
                os.environ["OPENAI_API_KEY"] = previous_value

    def test_model_session_policy_forces_local_when_remote_budget_is_exhausted(self) -> None:
        settings = AppSettings(
            model_local_first=False,
            model_allow_remote=True,
            model_default_token_budget=10_000,
            model_default_remote_call_budget=0,
        )
        session = model_tools._store_model_session(
            objective="Keep the next task local.",
            settings=settings,
            policy=model_tools.ModelSessionPolicy(
                local_first=False,
                allow_remote=True,
                token_budget=10_000,
                remote_call_budget=0,
            ),
        )

        force_local, notes = model_tools._should_force_local(
            session=session,
            task_kind="coding",
            complexity="high",
            estimated_prompt_tokens=12,
            max_output_tokens=32,
        )

        self.assertTrue(force_local)
        self.assertTrue(any("Remote call budget exhausted" in note for note in notes))

    def test_model_session_lookup_refreshes_persisted_state_and_resolves_current(self) -> None:
        previous_cwd = Path.cwd()
        previous_sessions = dict(model_tools._MODEL_SESSIONS)
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                os.chdir(temp_dir)
                model_tools._MODEL_SESSIONS.clear()
                session = model_tools._store_model_session(
                    objective="test persisted model session lookup",
                    settings=AppSettings(),
                )
                model_tools._MODEL_SESSIONS.clear()
                by_id = model_tools._get_model_session(session.session_id)
                self.assertEqual(by_id.session_id, session.session_id)
                by_current = model_tools._get_model_session("current")
                self.assertEqual(by_current.session_id, session.session_id)
                updated = model_tools._update_model_session("current", status="completed")
                self.assertEqual(updated.session_id, session.session_id)
                self.assertNotIn("current", model_tools._MODEL_SESSIONS)
        finally:
            os.chdir(previous_cwd)
            model_tools._MODEL_SESSIONS.clear()
            model_tools._MODEL_SESSIONS.update(previous_sessions)

    def test_model_runtime_adapter_returns_real_payload_shape(self) -> None:
        settings = AppSettings()
        provider = model_tools._build_model_providers(settings)[0]
        original = model_runtime._call_sdk_if_available
        try:
            model_runtime._call_sdk_if_available = lambda *args, **kwargs: (
                "adapter response",
                {"backend": "fake"},
            )
            result = model_runtime.invoke_model(
                settings=settings,
                provider=provider,
                task_kind="planning",
                complexity="low",
                prompt="Plan the next refactor step.",
                system_prompt="Be concise.",
                max_output_tokens=64,
            )

            self.assertEqual(result.response_text, "adapter response")
            self.assertEqual(result.selected_provider_id, provider.provider_id)
            self.assertEqual(result.raw_metadata["backend"], "fake")
        finally:
            model_runtime._call_sdk_if_available = original

    def test_model_runtime_uses_workspace_cache_for_identical_snapshot(self) -> None:
        settings = AppSettings()
        provider = model_tools._build_model_providers(settings)[0]
        original = model_runtime._call_sdk_if_available
        calls: list[str] = []

        try:
            def fake_sdk(*args, **kwargs):
                calls.append("called")
                return "cached response", {"backend": "fake"}

            model_runtime._call_sdk_if_available = fake_sdk

            with tempfile.TemporaryDirectory() as temp_dir:
                first = model_runtime.invoke_model(
                    settings=settings,
                    provider=provider,
                    task_kind="planning",
                    complexity="low",
                    prompt="Plan the next refactor step.",
                    system_prompt="Be concise.",
                    max_output_tokens=64,
                    workspace_root=temp_dir,
                    manifest_hash="manifest-hash",
                    snapshot_hash="snapshot-hash",
                    plan_hash="plan-hash",
                )
                second = model_runtime.invoke_model(
                    settings=settings,
                    provider=provider,
                    task_kind="planning",
                    complexity="low",
                    prompt="Plan the next refactor step.",
                    system_prompt="Be concise.",
                    max_output_tokens=64,
                    workspace_root=temp_dir,
                    manifest_hash="manifest-hash",
                    snapshot_hash="snapshot-hash",
                    plan_hash="plan-hash",
                )

                self.assertEqual(first.response_text, "cached response")
                self.assertEqual(second.response_text, "cached response")
                self.assertEqual(len(calls), 1)
                self.assertTrue(second.raw_metadata["cache_hit"])
        finally:
            model_runtime._call_sdk_if_available = original


if __name__ == "__main__":
    unittest.main()
