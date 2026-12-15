from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import pytest
from fastmcp import Client

from mes_mcp.app import create_server
from mes_mcp.config import AppSettings
from mes_mcp.reports.agents import validate_agent_tool_access
from mes_mcp.reports.contracts import (
    EvidenceStatus,
    ReportEntityType,
    ReportKind,
    SourceProfile,
    build_report_request,
)
from mes_mcp.reports.orchestrator import _classify_evidence, _map_step_to_profile, plan_report_chain
from mes_mcp.reports.runtime import (
    MESMOMReportService,
    _ppds_history_analytics_envelope,
)
from mes_mcp.orchestrator import ChainStep, StepStatus


def _settings():
    return AppSettings(
        name="mes_mcp_test",
        version="0.3.0",
        library_name="mes_mcp_test",
        library_namespace="mes.mcp.test",
        library_description="test",
        environment="test",
        log_level="WARNING",
        transport="stdio",
        host="127.0.0.1",
        port=8000,
    )


def _request(filters):
    return build_report_request(
        objective="PPDS history snapshot report",
        entity_type=ReportEntityType.PART_MATERIAL,
        report_kind=ReportKind.PPDS_HISTORY,
        filters=list(filters.items()),
    )


def test_ppds_history_report_plan_requires_snapshot_and_selective_filter():
    with pytest.raises(ValueError, match="snapshot_id"):
        plan_report_chain(_request({"order_no": "1028255"}))
    with pytest.raises(ValueError, match="order_no, material_no, or raw category"):
        plan_report_chain(_request({"snapshot_id": "20261214T190813Z"}))


@pytest.mark.parametrize(
    "filters, expected",
    [
        ({"snapshot_id": "20261214T190813Z", "order_no": "1028255"}, {"order_no": "1028255"}),
        ({"snapshot_id": "20261214T190813Z", "material_no": "1823089"}, {"material_no": "1823089"}),
        ({"snapshot_id": "20261214T190813Z", "category": "AV"}, {"category": "AV"}),
        ({"snapshot_id": "20261214T190813Z", "matnr": "1823089"}, {"material_no": "1823089"}),
    ],
)
def test_ppds_history_plan_preserves_exact_selective_scope(filters, expected):
    plan = plan_report_chain(_request(filters))
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.step_id == "ppds_history_snapshot"
    assert step.tool_reference == "ppds_history_analytics"
    assert step.input_spec["snapshot_id"] == "20261214T190813Z"
    assert step.input_spec["size"] == 1000
    assert step.input_spec["max_pages"] == 20
    for key, value in expected.items():
        assert step.input_spec[key] == value
    assert _map_step_to_profile(step.tool_reference) is SourceProfile.INDEXED_SAP_ES
    assert validate_agent_tool_access(
        "mes_orchestrator", SourceProfile.INDEXED_SAP_ES, "ppds_history_analytics"
    )
    assert any("indexed_sap_es:Y" in item for item in plan.metadata["source_policy"])


def test_ppds_history_report_exhausts_multiple_cursor_pages_and_reconciles_rows():
    calls = []

    def fake_query(**kwargs):
        calls.append(kwargs)
        if kwargs["cursor_json"] is None:
            return {
                "status": "OK",
                "source": {"profile": "INDEXED_SAP_ES", "index": "mining_ztb_ppds_history"},
                "scope": {"filters": {"ORDNO": "000001028255"}},
                "hits": [{"_id": "a", "ORDNO": "000001028255"}],
                "hits_count": 1,
                "total_hits": 2,
                "total_relation": "eq",
                "has_more": True,
                "next_cursor": {"search_after": ["20260925", "a"]},
            }
        assert json.loads(kwargs["cursor_json"]) == {"search_after": ["20260925", "a"]}
        return {
            "status": "OK",
            "source": {"profile": "INDEXED_SAP_ES", "index": "mining_ztb_ppds_history"},
            "scope": {"filters": {"ORDNO": "000001028255"}},
            "hits": [{"_id": "b", "ORDNO": "000001028255"}],
            "hits_count": 1,
            "total_hits": 2,
            "total_relation": "eq",
            "has_more": False,
            "next_cursor": None,
        }

    with patch("mes_mcp.reports.runtime._ppds_history_analytics", side_effect=fake_query):
        result = _ppds_history_analytics_envelope(
            snapshot_id="20261214T190813Z",
            order_no="1028255",
        )

    assert len(calls) == 2
    assert [call["size"] for call in calls] == [1000, 1000]
    assert result["status"] == "OK"
    assert result["row_count"] == result["hits_count"] == 2
    assert result["total_hits"] == 2
    assert result["page_count"] == 2
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True
    assert result["has_more"] is False
    assert result["raw_rows"] == result["hits"]


def test_ppds_history_report_stays_partial_when_page_budget_is_exhausted():
    def fake_query(**kwargs):
        return {
            "status": "OK",
            "hits": [{"_id": "a"}],
            "hits_count": 1,
            "total_hits": 100,
            "total_relation": "eq",
            "has_more": True,
            "next_cursor": {"search_after": ["next"]},
        }

    with patch("mes_mcp.reports.runtime._ppds_history_analytics", side_effect=fake_query):
        result = _ppds_history_analytics_envelope(
            snapshot_id="20261214T190813Z",
            order_no="1028255",
            max_pages=1,
        )

    assert result["status"] == "PARTIAL"
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert result["pagination_status"] == "CONTINUATION_ERROR"
    assert result["pagination_errors"]


def test_ppds_history_report_detects_duplicate_documents_across_pages():
    def fake_query(**kwargs):
        if kwargs["cursor_json"] is None:
            return {
                "status": "OK",
                "hits": [{"_id": "duplicate"}],
                "hits_count": 1,
                "total_hits": 2,
                "has_more": True,
                "next_cursor": {"search_after": ["next"]},
            }
        return {
            "status": "OK",
            "hits": [{"_id": "duplicate"}],
            "hits_count": 1,
            "total_hits": 2,
            "has_more": False,
        }

    with patch("mes_mcp.reports.runtime._ppds_history_analytics", side_effect=fake_query):
        result = _ppds_history_analytics_envelope(
            snapshot_id="20261214T190813Z",
            order_no="1028255",
        )

    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert "Duplicate PPDS document" in result["pagination_errors"][0]


def test_ppds_history_source_error_is_classified_as_error_not_not_found():
    step = ChainStep(
        step_id="ppds_history_snapshot",
        title="PPDS history",
        tool_reference="ppds_history_analytics",
        status=StepStatus.COMPLETED,
        result={
            "status": "ES_DISABLED",
            "error": "ES disabled",
            "row_count": 0,
            "page_exhausted": False,
        },
    )
    assert _classify_evidence(step) is EvidenceStatus.ERROR


def test_ppds_history_report_service_routes_to_indexed_snapshot_handler():
    captured = {}

    def handler(**kwargs):
        captured.update(kwargs)
        return {
            "status": "OK",
            "source": {"index": "mining_ztb_ppds_history"},
            "scope": {"filters": {"ORDNO": "000001028255"}},
            "hits": [{"_id": "one", "ORDNO": "000001028255"}],
            "hits_count": 1,
            "row_count": 1,
            "total_hits": 1,
            "page_count": 1,
            "page_exhausted": True,
            "scope_complete": True,
            "has_more": False,
            "raw_rows": [{"_id": "one", "ORDNO": "000001028255"}],
            "read_only": True,
        }

    with patch(
        "mes_mcp.reports.runtime.build_report_tool_handlers",
        return_value={
            "ppds_history_analytics": handler,
        },
    ):
        report = MESMOMReportService().execute(
            report_kind="ppds_history",
            objective="PPDS history for order 1028255",
            filters={"snapshot_id": "20261214T190813Z", "order_no": "1028255"},
        )

    assert captured["snapshot_id"] == "20261214T190813Z"
    assert captured["order_no"] == "1028255"
    assert report["status"] == "complete"
    assert report["metadata"]["report_kind"] == "ppds_history"
    assert report["source_results"][0]["profile"] == "indexed_sap_es"
    evidence = report["metadata"]["evidence_payloads"]["ppds_history_snapshot"]["result"]
    assert evidence["row_count"] == 1
    assert "planning snapshots" in " ".join(
        report["metadata"]["report_metadata"]["source_semantics"]
    )


def test_mes_intelligence_tool_routes_ppds_without_rag_lookup():
    async def check():
        server = create_server(_settings())
        with (
            patch("mes_mcp.tools.intelligence._mes_rag_search") as rag,
            patch(
                "mes_mcp.tools.intelligence.MESMOMReportService.execute",
                return_value={"status": "MOCK_PPDS_REPORT"},
            ) as execute,
        ):
            async with Client(server) as client:
                result = await client.call_tool(
                    "mes_intelligence_report",
                    {
                        "question": "Summarize PPDS history for order 1028255",
                        "report_kind": "ppds_history",
                        "filters": {
                            "snapshot_id": "20261214T190813Z",
                            "order_no": "1028255",
                        },
                    },
                )
        assert not result.is_error
        assert result.data["status"] == "MOCK_PPDS_REPORT"
        rag.assert_not_called()
        execute.assert_called_once()
        assert execute.call_args.kwargs["report_kind"] is ReportKind.PPDS_HISTORY
        assert execute.call_args.kwargs["filters"]["snapshot_id"] == "20261214T190813Z"

    asyncio.run(check())
