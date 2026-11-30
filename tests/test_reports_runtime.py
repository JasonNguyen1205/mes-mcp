from __future__ import annotations

import asyncio
from unittest.mock import patch

from fastmcp import Client

from mes_mcp.app import create_server
from mes_mcp.config import AppSettings
from mes_mcp.reports.runtime import MESMOMReportService


def _settings():
    return AppSettings(
        name="mes_mcp_test", version="0.3.0", library_name="mes_mcp_test",
        library_namespace="mes.mcp.test", library_description="test",
        environment="test", log_level="WARNING", transport="stdio",
        host="127.0.0.1", port=8000,
    )


def test_report_service_executes_traceability_with_injected_mcp_handlers():
    calls = []

    def result(**kwargs):
        calls.append(kwargs)
        return {
            "row_count": 1,
            "rows": [{"evidence": True}],
            "page_exhausted": True,
            "complete": True,
        }

    def semantic_report_result(**kwargs):
        calls.append(kwargs)
        return {
            "evidence_contract": {"status": "PARTIAL"},
            "unit_traceability": {
                "status": "PARTIAL",
                "unit_rows": [{"internal_uid": "I-001"}],
                "raw_rows": [{"source": "TRACE.MES_INTERNAL_UID", "INTERNAL_UID": "I-001"}],
                "page_exhausted": True,
                "scope_complete": True,
            },
        }

    handlers = {
        "oracle_mes_resolve_so_genealogy": result,
        "oracle_mes_so_production_evidence": result,
        "oracle_mes_so_timeline": result,
        "oracle_mes_so_report": semantic_report_result,
        "oracle_mes_so_unit_traceability": result,
    }
    with patch("mes_mcp.reports.runtime.build_report_tool_handlers", return_value=handlers):
        payload = MESMOMReportService().execute(
            report_kind="traceability",
            objective="Trace SO 1030247",
            filters={"order_no": "1030247", "part_no": "20003377"},
            knowledge_context=[{"source": "MES_CORE_LOGIC.md", "section": "traceability"}],
        )
    assert payload["metadata"]["report_kind"] == "traceability"
    assert payload["metadata"]["live_s4_enabled"] is False
    assert len(payload["source_results"]) == 2
    assert sum(call.get("order_no") == "1030247" for call in calls) == 2
    assert any(call.get("include_unit_traceability") is True for call in calls)
    assert payload["execution_chain"]["status"] == "completed"
    assert payload["status"] == "at_risk"
    assert payload["source_results"][0]["status"] == "partial"
    assert set(payload["metadata"]["evidence_payloads"]) == {
        "semantic_order_report", "build_timeline"
    }
    assert (
        payload["metadata"]["evidence_payloads"]["semantic_order_report"]["result"]
        ["unit_traceability"]["status"]
        == "PARTIAL"
    )


def test_report_service_executes_exact_box_entity_lookup():
    calls = []

    def box_result(**kwargs):
        calls.append(kwargs)
        return {
            "status": "ok",
            "rows": [{"BARCODE_BOX": "10000002120617", "BARCODE": "9675954026294012577"}],
            "page_exhausted": True,
            "scope_complete": True,
        }

    handlers = {"oracle_mes_box_traceability": box_result}
    with patch("mes_mcp.reports.runtime.build_report_tool_handlers", return_value=handlers):
        payload = MESMOMReportService().execute_entity(
            entity_type="box",
            objective="Trace exact SAP HU Box 10000002120617",
            filters={"box": "10000002120617"},
        )

    assert payload["request"]["entity_type"] == "box"
    assert payload["request"]["filters"] == [{"name": "box", "value": "10000002120617"}]
    assert calls == [{"box_barcode": "10000002120617", "limit": 250}]
    assert payload["metadata"]["live_s4_enabled"] is False
    assert payload["execution_chain"]["status"] == "completed"
    assert payload["metadata"]["evidence_payloads"]["box_traceability"]["result"]["rows"][0]["BARCODE"] == "9675954026294012577"


def test_report_service_oee_keeps_unverified_components_null():
    handlers = {
        "oracle_mes_line_output": lambda **kwargs: {
            "rows": [{"ACTUAL_PPH": 100, "TARGET_PPH": 120}],
            "page_exhausted": False,
            "scope_complete": False,
        }
    }
    with patch("mes_mcp.reports.runtime.build_report_tool_handlers", return_value=handlers):
        payload = MESMOMReportService().execute(
            report_kind="efficiency_oee",
            objective="OEE for line 12",
            filters={"line_id": "12"},
        )
    oee = payload["metadata"]["report_metadata"]["oee_components"]
    assert oee["oee"] is None
    assert "UNVERIFIED" in oee["availability"]
    assert payload["status"] != "ready_for_release"


def test_mes_intelligence_tool_routes_structured_report_kind():
    async def check():
        server = create_server(_settings())
        with (
            patch("mes_mcp.tools.intelligence._mes_rag_search", return_value={"results": []}),
            patch(
                "mes_mcp.tools.intelligence.MESMOMReportService.execute",
                return_value={"status": "MOCK_REPORT", "report_kind": "traceability"},
            ) as execute,
        ):
            async with Client(server) as client:
                result = await client.call_tool(
                    "mes_intelligence_report",
                    {
                        "question": "Trace SO 1030247",
                        "report_kind": "traceability",
                        "filters": {"order_no": "1030247", "part_no": "20003377"},
                    },
                )
        assert not result.is_error
        assert result.data["status"] == "MOCK_REPORT"
        execute.assert_called_once()
        assert execute.call_args.kwargs["report_kind"].value == "traceability"

    asyncio.run(check())


def test_mes_intelligence_tool_routes_exact_box_entity_lookup():
    async def check():
        server = create_server(_settings())
        with patch(
            "mes_mcp.tools.intelligence.MESMOMReportService.execute_entity",
            return_value={"status": "MOCK_BOX_REPORT", "entity_type": "box"},
        ) as execute:
            async with Client(server) as client:
                result = await client.call_tool(
                    "mes_intelligence_report",
                    {
                        "question": "Trace exact Box 10000002120617",
                        "entity_type": "box",
                        "filters": {"box": "10000002120617"},
                    },
                )
        assert not result.is_error
        assert result.data["status"] == "MOCK_BOX_REPORT"
        execute.assert_called_once()
        assert execute.call_args.kwargs["entity_type"].value == "box"
        assert execute.call_args.kwargs["filters"] == {"box": "10000002120617"}

    asyncio.run(check())


def test_production_evidence_envelope_counts_source_records_and_keeps_query_errors():
    from mes_mcp.reports.runtime import _production_evidence_envelope

    with patch(
        "mes_mcp.reports.runtime.oracle_mes.so_production_evidence",
        return_value={
            "sources": [
                {"source": "TRACE.FINISHED_GOOD_PS", "status": "rows", "records": 5},
                {"source": "TRACE.DATA_HIGH_VOLTAGE", "status": "rows", "records": 7},
                {"source": "TRACE.DATA_REWORK", "status": "error", "records": 0},
            ],
            "source_errors": [{"source": "TRACE.DATA_REWORK", "error": "DatabaseError"}],
            "actual_evidence_found": True,
        },
    ):
        result = _production_evidence_envelope(order_no="1030671", part_no="01899400")
    assert result["row_count"] == 12
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert result["source_errors"][0]["source"] == "TRACE.DATA_REWORK"


def test_fpy_trend_adapter_reads_uppercase_mes_order_fields_and_keeps_candidates(monkeypatch):
    from mes_mcp.reports.runtime import _fpy_trend_adapter
    from mes_mcp.connectors import oracle_mes

    monkeypatch.setattr(
        oracle_mes, "find_orders_by_part",
        lambda **kwargs: {"orders": [{"MES_ORDER_NO": "1001"}, {"MES_ORDER_NO": "1002"}, {"MES_ORDER_NO": "1003"}], "truncated": False},
    )
    def fpy(**kwargs):
        return {
            "fpy_by_order": [{"order_no": kwargs["target_order_no"], "station_results": [{"denominator_units": 10, "fpy_percent": 98.0}]}]
        }
    monkeypatch.setattr(oracle_mes, "station_fpy_by_mapped_orders", fpy)

    result = _fpy_trend_adapter("P1", "ATE", 10)
    assert result["trend_eligible"] is True
    assert result["orders_checked"] == 3
    assert result["orders_with_station_data"] == 3
    assert result["row_count"] == 3
    assert [item["target_order_no"] for item in result["fpy_by_order"]] == ["1001", "1002", "1003"]


def test_fpy_observation_preserves_zero_first_fail_units(monkeypatch):
    from mes_mcp.reports.runtime import _fpy_trend_adapter
    from mes_mcp.connectors import oracle_mes

    monkeypatch.setattr(
        oracle_mes, "find_orders_by_part",
        lambda **kwargs: {"orders": [{"MES_ORDER_NO": "1001"}, {"MES_ORDER_NO": "1002"}, {"MES_ORDER_NO": "1003"}], "truncated": False},
    )
    def fpy(**kwargs):
        return {"fpy_by_order": [{"station_results": [{
            "denominator_units": 23, "fpy_percent": 100.0,
            "first_pass_units": 23, "first_fail_units": 0,
        }]}]}
    monkeypatch.setattr(oracle_mes, "station_fpy_by_mapped_orders", fpy)
    result = _fpy_trend_adapter("P1", "ATE", 10)
    assert result["highest_observed"]["first_fail_units"] == 0
    assert result["observations"][0]["first_fail_units"] == 0


def test_live_sap_order_components_adapter_preserves_complete_resb_scope(monkeypatch):
    from mes_mcp.reports.runtime import build_report_tool_handlers
    from mes_mcp.connectors import sap_oracle

    monkeypatch.setattr(sap_oracle, "order_component_requirements", lambda **kwargs: {
        "source": "SAPSR3.RESB@S4", "rows": [{"AUFNR": "000001030671"}],
        "returned": 1, "pagination_complete": True, "status": "VERIFIED_ROWS",
    })
    result = build_report_tool_handlers()["sap_order_component_requirements"](order_no="1030671", limit=200)
    assert result["row_count"] == 1
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True
    assert result["objects_queried"] == ["SAPSR3.RESB@S4", "TRACE.MV_PP_ORDER"]
    assert result["read_only"] is True
    assert result["access_mode"] == "explicit_live_s4_opt_in"
    assert result["source_scope"] == {"order_no": "1030671", "aufnr": None, "mandt": "500", "row_limit": 200}
    assert result["query_started_at"] and result["query_completed_at"]


def test_live_sap_order_components_adapter_keeps_incomplete_pagination_partial(monkeypatch):
    from mes_mcp.reports.runtime import build_report_tool_handlers
    from mes_mcp.connectors import sap_oracle

    monkeypatch.setattr(sap_oracle, "order_component_requirements", lambda **kwargs: {
        "source": "SAPSR3.RESB@S4", "rows": [{"AUFNR": "000001030671"}],
        "returned": 1, "pagination_complete": False, "status": "PARTIAL",
    })
    result = build_report_tool_handlers()["sap_order_component_requirements"](order_no="1030671", limit=200)
    assert result["row_count"] == 1
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False


def test_pallet_report_handler_collects_all_safe_keyset_pages(monkeypatch):
    from mes_mcp.connectors import oracle_mes
    from mes_mcp.reports.runtime import build_report_tool_handlers

    rows = [
        {"CUSTOMER_BARCODE": f"C{i:04d}", "INTERNAL_BARCODE": f"I{i:04d}"}
        for i in range(256)
    ]
    calls = []

    def pallet_page(pallet_barcode, limit=250, after_barcode=None):
        calls.append(after_barcode)
        start = 0 if after_barcode is None else int(after_barcode[1:]) + 1
        page_rows = rows[start:start + limit]
        end = start + len(page_rows)
        has_more = end < len(rows)
        return {
            "pallet_barcode": pallet_barcode,
            "rows": page_rows,
            "row_count": len(page_rows),
            "reported_total_count": len(rows),
            "reported_distinct_barcode_count": len(rows),
            "reported_distinct_internal_barcode_count": len(rows),
            "count_error": None,
            "cursor_key_unique": True,
            "next_after_barcode": f"C{end - 1:04d}" if has_more else None,
            "page_exhausted": not has_more,
            "scope_complete": not has_more,
            "has_more": has_more,
        }

    monkeypatch.setattr(oracle_mes, "pallet_traceability", pallet_page)
    result = build_report_tool_handlers()["oracle_mes_pallet_traceability"](
        pallet_barcode="00000020000000098254", limit=250,
    )
    assert calls == [None, "C0249"]
    assert result["row_count"] == 256
    assert len(result["raw_rows"]) == 256
    assert result["page_count"] == 2
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True
    assert result["reconciliation"]["passed"] is True


def test_pallet_report_handler_stops_on_unsafe_cursor_and_keeps_partial_scope(monkeypatch):
    from mes_mcp.connectors import oracle_mes
    from mes_mcp.reports.runtime import build_report_tool_handlers

    calls = []

    def pallet_page(**kwargs):
        calls.append(kwargs)
        return {
            "rows": [{"CUSTOMER_BARCODE": "C1", "INTERNAL_BARCODE": "I1"}],
            "reported_total_count": 2,
            "reported_distinct_barcode_count": 2,
            "reported_distinct_internal_barcode_count": 2,
            "count_error": None,
            "cursor_key_unique": False,
            "next_after_barcode": None,
            "page_exhausted": False,
            "scope_complete": False,
        }

    monkeypatch.setattr(oracle_mes, "pallet_traceability", pallet_page)
    result = build_report_tool_handlers()["oracle_mes_pallet_traceability"](
        pallet_barcode="P1", limit=250,
    )
    assert len(calls) == 1
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert result["source_errors"] == [{"page": "1", "error": "UNSAFE_OR_MISSING_CURSOR"}]
