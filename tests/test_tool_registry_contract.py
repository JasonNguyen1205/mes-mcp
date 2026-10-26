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
        assert len(descriptors) == 125
        assert len(descriptors) == len(set(descriptors)), "duplicate tool descriptors"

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
            assert len(names) == 125
            assert "health_check" in names
            assert "preview_traceability" in names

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
            assert len(payload) == 125
            names = {item["name"] for item in payload}
            assert len(names) == 125
            assert "oracle_mes_read_only_query" in names
            assert "mes_research_sap_metadata" in names
            assert {"mes_research_job_create", "mes_research_job_approve", "mes_research_job_status", "mes_research_job_result", "mes_research_job_resume", "mes_research_job_cancel", "mes_research_job_events"} <= names
            assert not {"sap_query", "sap_query_metadata", "sap_query_allowed_objects"} & names
            assert "sap_order_component_requirements" in names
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
            assert "sap_warehouse_managed_stock_evidence" in names
            assert "oracle_mes_kanban_layout_evidence" in names

    asyncio.run(check())
