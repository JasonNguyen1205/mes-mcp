"""Registry and MCP protocol regression checks for the complete tool library.

All protocol calls run in-process against a test-configured server. They do not
connect to production MES/SAP, remote model providers, or external services.
"""

import asyncio
import json

from fastmcp import Client

from mes_mcp.app import create_server
from mes_mcp.config import AppSettings
from mes_mcp.library import build_default_library


def _test_settings() -> AppSettings:
    return AppSettings(
        name="mes_mcp_test",
        version="0.3.0",
        library_name="mes_mcp_test",
        library_namespace="mes.mcp.test",
        library_description="Isolated MCP protocol contract test.",
        environment="test",
        log_level="WARNING",
        transport="stdio",
        host="127.0.0.1",
        port=8000,
    )


def test_all_tool_descriptors_match_registered_tools_and_have_schemas() -> None:
    async def check() -> None:
        settings = _test_settings()
        library = build_default_library(settings)
        server = create_server(settings)
        descriptors = [tool.name for tool in library.tools]
        assert descriptors
        assert len(descriptors) == len(set(descriptors)), "duplicate tool descriptors"
        async with Client(server) as client:
            registered = {tool.name for tool in await client.list_tools()}
        assert set(descriptors) == registered

        for name, tool in [(t.name, t) for t in library.tools]:
            assert tool.name == name
            assert tool.description and tool.description.strip(), name

    asyncio.run(check())


def test_mcp_protocol_lists_tools_and_calls_safe_handlers() -> None:
    async def check() -> None:
        server = create_server(_test_settings())
        async with Client(server) as client:
            listed = await client.list_tools()
            names = {tool.name for tool in listed}
            expected_names = {tool.name for tool in build_default_library(_test_settings()).tools}
            assert names == expected_names
            assert "health_check" in names
            assert "preview_traceability" in names
            assert "sap_mr_stock_evidence_bundle" in names
            assert {"mes_intelligence_worker", "kanban_evidence_worker", "mes_learning_worker", "material_readiness_worker"} <= names

            rejected = await client.call_tool(
                "sap_mr_stock_evidence_bundle", {"material_no": "", "plant": "6730"}
            )
            assert not rejected.is_error
            rejected_payload = json.loads(rejected.content[0].text)
            assert rejected_payload["status"] == "REJECTED"

            from unittest.mock import patch

            with (
                patch("mes_mcp.tools.sap.material_stock_evidence", return_value={"status": "VERIFIED_ROWS", "rows": [{"LGORT": "673C"}]}),
                patch("mes_mcp.tools.sap.material_batch_stock_evidence", return_value={"status": "VERIFIED_ROWS", "rows": [{"CHARG": "0000161548"}]}),
                patch("mes_mcp.tools.sap.material_special_stock_evidence", return_value={"status": "VERIFIED_SCOPE", "results": []}),
            ):
                bundled = await client.call_tool(
                    "sap_mr_stock_evidence_bundle",
                    {
                        "material_no": "1854064",
                        "plant": "6730",
                        "batches": ["0000161548"],
                        "include_special_stock": True,
                    },
                )
            assert not bundled.is_error
            bundled_payload = json.loads(bundled.content[0].text)
            assert bundled_payload["status"] == "VERIFIED_EVIDENCE_LAYERS"
            assert bundled_payload["readiness_verdict"] == "UNVERIFIED"
            assert bundled_payload["stock_by_storage_location"]["rows"][0]["LGORT"] == "673C"
            assert bundled_payload["exact_batch_stock"][0]["rows"][0]["CHARG"] == "0000161548"

            health = await client.call_tool("health_check", {})
            assert not health.is_error
            assert health.data["status"] == "ok"
            assert health.data["service"]["name"] == "mes_mcp_test"

            traceability = await client.call_tool(
                "preview_traceability", {"lot_number": "TEST-LOT-001"}
            )
            assert not traceability.is_error
            # FastMCP 2.14.1 exposes the serialized list in text content; its
            # generic `data` conversion wraps list items in an empty Root type.
            payload = json.loads(traceability.content[0].text)
            assert isinstance(payload, list) and len(payload) == 1
            assert payload[0]["lot_number"] == "TEST-LOT-001"
            assert payload[0]["station"] == "unconfigured"

    asyncio.run(check())


def test_intelligence_tool_protocol_uses_mocked_service() -> None:
    """Exercise the intelligence handler without touching MES or SAP sources."""
    from unittest.mock import patch
    from types import SimpleNamespace

    async def check() -> None:
        server = create_server(_test_settings())
        expected = {
            "status": "VERIFIED_FOR_TEST",
            "question": "Summarize test order evidence",
            "provenance": ["mock-semantic-tool"],
        }
        with patch(
            "mes_mcp.tools.intelligence.MESIntelligenceService.execute",
            return_value=SimpleNamespace(as_dict=lambda: expected),
        ) as execute:
            async with Client(server) as client:
                result = await client.call_tool(
                    "mes_intelligence_report",
                    {"question": "Summarize test order evidence", "order_no": "1020001"},
                )
            assert not result.is_error
            assert result.data == expected
            execute.assert_called_once()
            request = execute.call_args.args[0]
            assert request.question == "Summarize test order evidence"
            assert request.order_no == "1020001"

    asyncio.run(check())


def test_library_catalog_tool_protocol_returns_all_descriptors() -> None:
    async def check() -> None:
        server = create_server(_test_settings())
        async with Client(server) as client:
            result = await client.call_tool("list_library_tools", {})
            assert not result.is_error
            payload = json.loads(result.content[0].text)
            assert isinstance(payload, list)
            expected_names = {tool.name for tool in build_default_library(_test_settings()).tools}
            names = {item["name"] for item in payload}
            assert len(payload) == len(expected_names)
            assert names == expected_names
            assert "oracle_mes_read_only_query" in names
            assert "mes_research_sap_metadata" in names
            assert {"mes_research_job_create", "mes_research_job_approve", "mes_research_job_status", "mes_research_job_result", "mes_research_job_resume", "mes_research_job_cancel", "mes_research_job_events"} <= names
            assert not {"sap_query", "sap_query_metadata", "sap_query_allowed_objects"} & names
            assert "sap_order_component_requirements" in names
            assert "sap_mining_inventory" in names
            assert "sap_material_readiness_order_discovery" in names
            assert "sap_quality_release_evidence" in names
            assert "sap_production_version_evidence" in names
            assert "sap_qm_code_text_evidence" in names
            assert "sap_dwh_material_readiness_metadata" in names
            assert "sap_dwh_material_readiness_snapshot" in names
            assert "sap_qm_selected_set_posting_evidence" in names
            assert "sap_qm_material_document_link_evidence" in names
            assert "sap_component_supply_pipeline_evidence" in names
            assert "sap_pr_scope_diagnostic_evidence" in names
            assert "sap_material_plant_stock_evidence" in names
            assert "sap_material_special_stock_evidence" in names
            assert "sap_component_production_order_evidence" in names
            assert "sap_material_uom_evidence" in names
            assert "sap_material_batch_stock_evidence" in names
            assert "sap_mr_stock_evidence_bundle" in names
            assert {"mes_intelligence_worker", "kanban_evidence_worker", "mes_learning_worker", "material_readiness_worker"} <= names
            assert "sap_warehouse_managed_stock_evidence" in names
            assert "oracle_mes_kanban_layout_evidence" in names
            assert "kanban_layout_evidence_collector" in names
            assert "kanban_evidence_collector" in names

    asyncio.run(check())


def test_oracle_mes_read_only_query_description_matches_timeout_policy() -> None:
    """Verify the tool description encodes the same timeout ceilings as query_timeout.py.

    Regression gate for the public contract — a stale or missing ceiling in the
    description is a mismatch against enforced policy.
    """
    import asyncio

    from mes_mcp.config import AppSettings
    from mes_mcp.library import build_default_library
    from mes_mcp.query_timeout import (
        DEFAULT_QUERY_TIMEOUT_MS,
        DUAL_S4_CAP_MS,
        MAX_STANDARD_QUERY_TIMEOUT_MS,
        MAX_SAP_DB_LINK_TIMEOUT_MS,
    )

    def _test_settings() -> AppSettings:
        return AppSettings(
            name="mes_mcp_test",
            version="0.3.0",
            library_name="mes_mcp_test",
            library_namespace="mes.mcp.test",
            library_description="Isolated MCP protocol contract test.",
            environment="test",
            log_level="WARNING",
            transport="stdio",
            host="127.0.0.1",
            port=8000,
        )

    async def check() -> None:
        library = build_default_library(_test_settings())
        desc_map = {tool.name: tool.description for tool in library.tools}
        description = desc_map.get("oracle_mes_read_only_query")
        assert description and description.strip(), "oracle_mes_read_only_query must have a non-empty description"

        # Default timeout must be stated (30s)
        assert "30s" in description, f"description must state 30s default; got: {description}"

        # SAP ceiling — verify the numeric value matches policy exactly
        sap_ceiling = str(MAX_SAP_DB_LINK_TIMEOUT_MS)
        assert sap_ceiling in description, (
            f"SAP ceiling {MAX_SAP_DB_LINK_TIMEOUT_MS} ms not found in description; got: {description}"
        )

        # DUAL@S4 ceiling
        dual_ceiling = str(DUAL_S4_CAP_MS)
        assert dual_ceiling in description, (
            f"DUAL@S4 ceiling {DUAL_S4_CAP_MS} ms not found in description; got: {description}"
        )

        # Standard MES ceiling
        std_ceiling = str(MAX_STANDARD_QUERY_TIMEOUT_MS)
        assert std_ceiling in description, (
            f"Standard ceiling {MAX_STANDARD_QUERY_TIMEOUT_MS} ms not found in description; got: {description}"
        )

    asyncio.run(check())


def test_material_readiness_worker_tool_accepts_omitted_gates() -> None:
    async def check() -> None:
        server = create_server(_test_settings())
        async with Client(server) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            tool = tools["material_readiness_worker"]
            assert "gates" not in tool.inputSchema.get("required", [])

            result = await client.call_tool(
                "material_readiness_worker",
                {
                    "order_no": "1027591",
                    "material_no": "MAT-1",
                    "demand_qty": 1,
                    "eligible_supply_qty": 1,
                    "uom": "PCS",
                    "need_date_covered": True,
                },
            )
            assert not result.is_error
            payload = json.loads(result.content[0].text)
            assert payload["verdict"] == "UNVERIFIED"
            assert "gate_not_verified:demand" in payload["blockers"]

    asyncio.run(check())


def test_worker_tool_persists_and_replays_request_idempotently() -> None:
    from uuid import uuid4

    async def check() -> None:
        server = create_server(_test_settings())
        request_id = f"worker-replay-{uuid4().hex}"
        args = {
            "order_no": "1027591",
            "material_no": "MAT-1",
            "demand_qty": 1,
            "eligible_supply_qty": 1,
            "uom": "PCS",
            "need_date_covered": True,
            "request_id": request_id,
        }
        async with Client(server) as client:
            first = await client.call_tool("material_readiness_worker", args)
            second = await client.call_tool("material_readiness_worker", args)
        first_payload = json.loads(first.content[0].text)
        second_payload = json.loads(second.content[0].text)
        assert first_payload["replayed"] is False
        assert second_payload["replayed"] is True
        assert first_payload["durable_run_id"] == second_payload["durable_run_id"]
        assert second_payload["verdict"] == "UNVERIFIED"

    asyncio.run(check())


def test_all_worker_tools_expose_optional_idempotency_request_id() -> None:
    async def check() -> None:
        server = create_server(_test_settings())
        async with Client(server) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
        worker_names = {
            "mes_intelligence_worker",
            "kanban_evidence_worker",
            "mes_learning_worker",
            "material_readiness_worker",
        }
        assert worker_names.issubset(tools)
        for name in worker_names:
            schema = tools[name].inputSchema
            assert "request_id" in schema.get("properties", {})
            assert "request_id" not in schema.get("required", [])

        collector = tools["material_readiness_evidence_collector"]
        collector_schema = collector.inputSchema
        assert {"order_no", "plant", "limit", "request_id"}.issubset(
            collector_schema.get("properties", {})
        )
        assert "request_id" not in collector_schema.get("required", [])

        combined_kanban = tools["kanban_evidence_collector"]
        combined_schema = combined_kanban.inputSchema
        assert {
            "contract", "order_no", "part_no", "plant", "demand_limit",
            "layout_limit", "request_id",
        }.issubset(combined_schema.get("properties", {}))
        assert "request_id" not in combined_schema.get("required", [])

        kanban_collector = tools["kanban_layout_evidence_collector"]
        kanban_schema = kanban_collector.inputSchema
        assert {"order_no", "part_no", "limit", "request_id"}.issubset(
            kanban_schema.get("properties", {})
        )
        assert "request_id" not in kanban_schema.get("required", [])

    asyncio.run(check())
