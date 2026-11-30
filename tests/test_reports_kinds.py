from __future__ import annotations

import pytest

from mes_mcp.reports import ReportEntityType, ReportKind, build_report_request
from mes_mcp.reports.orchestrator import plan_report_chain


def _plan(kind, entity, filters, **kwargs):
    request = build_report_request(
        objective=f"{kind.value} report",
        entity_type=entity,
        report_kind=kind,
        filters=filters,
        **kwargs,
    )
    return request, plan_report_chain(request)


def test_traceability_report_uses_genealogy_execution_timeline_and_order_report():
    _, plan = _plan(
        ReportKind.TRACEABILITY, ReportEntityType.SO_ORDER,
        [("order_no", "1030247"), ("part_no", "20003377")],
    )
    refs = {step.tool_reference for step in plan.steps}
    assert {"oracle_mes_so_timeline", "oracle_mes_so_report"} <= refs
    assert "oracle_mes_resolve_so_genealogy" not in refs  # already included by so_report


def test_production_order_report_uses_mes_and_indexed_sap_only():
    _, plan = _plan(
        ReportKind.PRODUCTION_ORDER, ReportEntityType.SO_ORDER,
        [("order_no", "1030247"), ("part_no", "20003377")],
    )
    refs = {step.tool_reference for step in plan.steps}
    assert "oracle_mes_so_report" in refs
    assert "oracle_mes_resolve_so_routing" in refs
    assert "oracle_mes_so_station_remaining" in refs
    assert "sap_query_mined_data" in refs
    assert "sap_query" not in refs
    sap_step = next(step for step in plan.steps if step.step_id == "indexed_sap_context")
    assert sap_step.input_spec["query_text"] == "000001030247"
    assert any("live_s4:N" in item for item in plan.metadata["source_policy"])


def test_production_health_uses_daily_report_with_mes_shift_date():
    _, plan = _plan(
        ReportKind.PRODUCTION_HEALTH, ReportEntityType.SHIFT, [],
        date_from=__import__("datetime").datetime(2026, 11, 20),
    )
    step = next(step for step in plan.steps if step.step_id == "daily_production")
    assert step.input_spec["report_date"] == "2026-11-20"

def test_production_health_scopes_line_timeline_to_same_mes_shift_window():
    _, plan = _plan(
        ReportKind.PRODUCTION_HEALTH, ReportEntityType.SHIFT,
        [("line", "Assembly 2")],
        date_from=__import__("datetime").datetime(2026, 11, 25),
    )
    step = next(step for step in plan.steps if step.step_id == "line_timeline")
    assert step.input_spec["date_from"] == "2026-11-25 06:00:00"
    assert step.input_spec["date_to"] == "2026-11-26 06:00:00"
    assert step.input_spec["limit"] == 250


def test_efficiency_report_never_calculates_oee_without_missing_components():
    _, plan = _plan(
        ReportKind.EFFICIENCY_OEE, ReportEntityType.LINE,
        [("line_id", "12")],
    )
    assert any(step.tool_reference == "oracle_mes_line_output" for step in plan.steps)
    assert plan.metadata["report_metadata"]["oee_components"]["oee"] is None
    assert "UNVERIFIED" in plan.metadata["report_metadata"]["oee_components"]["availability"]


def test_technical_process_report_documents_exact_barcode_parser_without_unfiltered_call():
    _, plan = _plan(
        ReportKind.TECHNICAL_PROCESS, ReportEntityType.SO_ORDER,
        [("order_no", "1030247"), ("part_no", "20003377")],
    )
    refs = {step.tool_reference for step in plan.steps}
    assert "oracle_mes_result_data_blob_sample" not in refs
    assert "oracle_mes_ict_unit_test_evidence" not in refs
    assert "RUNTIME VERIFIED" in plan.metadata["report_metadata"]["ict_test_parser"]


def test_continuous_improvement_uses_bounded_multi_order_adapter():
    _, plan = _plan(
        ReportKind.CONTINUOUS_IMPROVEMENT, ReportEntityType.PART_MATERIAL,
        [("part_no", "20003377"), ("station", "HIGH VOLTAGE")],
    )
    step = plan.steps[0]
    assert step.tool_reference == "oracle_mes_part_station_fpy_trend"
    assert step.input_spec["limit"] == 10


@pytest.mark.parametrize(
    "entity,filters,step_id,tool,input_spec",
    [
        (ReportEntityType.CUSTOMER_BARCODE, [("customer_barcode", "GSID-0001")],
         "customer_barcode_ict_evidence", "oracle_mes_customer_barcode_ict_failures",
         {"customer_barcode": "GSID-0001", "limit": 100}),
        (ReportEntityType.INTERNAL_BARCODE, [("internal_barcode", "UID-0001")],
         "internal_barcode_traceability", "oracle_mes_internal_barcode_traceability",
         {"internal_barcode": "UID-0001", "limit": 100}),
        (ReportEntityType.BOX, [("box", "10000002120617")],
         "box_traceability", "oracle_mes_box_traceability",
         {"box_barcode": "10000002120617", "limit": 250}),
        (ReportEntityType.PALLET, [("pallet", "00000020000000098254")],
         "pallet_traceability", "oracle_mes_pallet_traceability",
         {"pallet_barcode": "00000020000000098254", "limit": 250}),
    ],
)
def test_exact_identifier_scopes_route_to_registered_exact_key_tools(entity, filters, step_id, tool, input_spec):
    request = build_report_request(
        objective="Exact identifier report", entity_type=entity, filters=filters,
    )
    plan = plan_report_chain(request)
    step = next(step for step in plan.steps if step.step_id == step_id)
    assert step.tool_reference == tool
    assert step.input_spec == input_spec
    assert step.status.value == "pending"


def test_report_kind_requires_exact_order_and_part_for_traceability():
    request = build_report_request(
        objective="Traceability", entity_type=ReportEntityType.SO_ORDER,
        report_kind=ReportKind.TRACEABILITY, filters=[("order_no", "1030247")],
    )
    with pytest.raises(ValueError, match="order_no and part_no"):
        plan_report_chain(request)


def test_production_order_report_adds_only_fixed_purpose_sap_reader_on_explicit_opt_in():
    request, plan = _plan(
        ReportKind.PRODUCTION_ORDER, ReportEntityType.SO_ORDER,
        [("order_no", "1030671"), ("part_no", "01899400")],
        live_s4_enabled=True,
    )
    live_steps = [step for step in plan.steps if step.tool_reference == "sap_order_component_requirements"]
    assert len(live_steps) == 1
    assert live_steps[0].input_spec == {"order_no": "1030671", "limit": 200}
    assert any("live_s4:Y" in item for item in plan.metadata["source_policy"])
    assert request.live_s4_enabled is True
