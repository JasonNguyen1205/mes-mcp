from __future__ import annotations

from mes_mcp.orchestrator import ChainStatus, StepStatus
from mes_mcp.reports import (
    ReportEntityType,
    build_report_request,
    execute_report_chain,
)


def _request():
    return build_report_request(
        objective="Report on production order",
        entity_type=ReportEntityType.SO_ORDER,
        filters=[("order_no", "1030247"), ("part_no", "20003377")],
    )


def test_execute_report_chain_calls_only_injected_handlers_and_preserves_scope():
    calls = []

    def handler(**kwargs):
        calls.append(kwargs)
        return {"row_count": 2, "raw_rows": [{"id": 1}, {"id": 2}], "page_exhausted": True}

    # Use a one-step plan to isolate execution behavior from source query breadth.
    from mes_mcp.orchestrator import ChainPlan, ChainStep

    request = _request()
    plan = ChainPlan(
        chain_id="chain-1",
        objective=request.objective,
        steps=(ChainStep(
            step_id="identity",
            title="Resolve identity",
            tool_reference="oracle_mes_find_orders_by_part",
            input_spec={"PART_NO": "20003377", "entity_type": "part_material"},
        ),),
        metadata={"agent_id": "mes_orchestrator"},
    )
    chain, report = execute_report_chain(
        request,
        {"oracle_mes_find_orders_by_part": handler},
        plan=plan,
    )
    assert chain.status == ChainStatus.COMPLETED
    assert chain.steps[0].status == StepStatus.COMPLETED
    assert calls == [{"part_no": "20003377"}]
    assert report.source_results[0].row_count == 2


def test_missing_required_handler_is_blocked_not_empty_or_verified():
    from mes_mcp.orchestrator import ChainPlan, ChainStep

    request = _request()
    plan = ChainPlan(
        chain_id="chain-2",
        objective=request.objective,
        steps=(ChainStep(
            step_id="identity",
            title="Resolve identity",
            tool_reference="oracle_mes_find_orders_by_part",
            input_spec={"PART_NO": "20003377"},
        ),),
        metadata={"agent_id": "mes_orchestrator"},
    )
    chain, report = execute_report_chain(request, {}, plan=plan)
    assert chain.status == ChainStatus.FAILED
    assert chain.steps[0].status == StepStatus.BLOCKED
    assert report.source_results[0].status.value == "blocked"
    assert report.status.value != "ready_for_release"


def test_dependency_failure_blocks_dependent_steps_without_calling_them():
    from mes_mcp.orchestrator import ChainPlan, ChainStep

    request = _request()
    called = []

    def fail(**kwargs):
        raise TimeoutError("source timeout")

    def should_not_run(**kwargs):
        called.append(kwargs)
        return {"row_count": 1, "page_exhausted": True}

    plan = ChainPlan(
        chain_id="chain-3",
        objective=request.objective,
        steps=(
            ChainStep(
                step_id="first", title="First", tool_reference="oracle_mes_find_orders_by_part",
                input_spec={"PART_NO": "20003377"},
            ),
            ChainStep(
                step_id="second", title="Second", tool_reference="oracle_mes_latest_packed_order",
                input_spec={"PART_NO": "20003377"}, dependencies=("first",),
            ),
        ),
        metadata={"agent_id": "mes_orchestrator"},
    )
    chain, report = execute_report_chain(
        request,
        {
            "oracle_mes_find_orders_by_part": fail,
            "oracle_mes_latest_packed_order": should_not_run,
        },
        plan=plan,
    )
    assert chain.steps[0].status == StepStatus.FAILED
    assert chain.steps[1].status == StepStatus.BLOCKED
    assert called == []
    assert report.status.value == "incomplete"


def test_optional_missing_handler_is_skipped_without_failing_chain():
    from mes_mcp.orchestrator import ChainPlan, ChainStep

    request = _request()
    plan = ChainPlan(
        chain_id="chain-4",
        objective=request.objective,
        steps=(ChainStep(
            step_id="optional", title="Optional", tool_reference="sap_knowledge_search",
            input_spec={"query": "MES"}, optional=True,
        ),),
        metadata={"agent_id": "mes_orchestrator"},
    )
    chain, report = execute_report_chain(request, {}, plan=plan)
    assert chain.status == ChainStatus.COMPLETED
    assert chain.steps[0].status == StepStatus.SKIPPED
    assert report.source_results == ()
    assert report.status.value == "unverified"


def test_live_s4_tool_is_denied_even_if_handler_is_injected():
    from mes_mcp.orchestrator import ChainPlan, ChainStep

    request = _request()
    called = []
    plan = ChainPlan(
        chain_id="chain-5",
        objective=request.objective,
        steps=(ChainStep(
            step_id="s4", title="Forbidden", tool_reference="sap_query",
            input_spec={"query": "SELECT 1"},
        ),),
        metadata={"agent_id": "mes_orchestrator"},
    )
    chain, report = execute_report_chain(
        request,
        {"sap_query": lambda **kwargs: called.append(kwargs) or {"row_count": 1}},
        plan=plan,
    )
    assert chain.steps[0].status == StepStatus.BLOCKED
    assert called == []
    assert report.status.value == "incomplete"


def test_live_s4_fixed_purpose_reader_requires_explicit_request_opt_in():
    from mes_mcp.orchestrator import ChainPlan, ChainStep
    from mes_mcp.reports.contracts import ReportKind

    request = build_report_request(
        objective="Live S4 component demand",
        entity_type=ReportEntityType.SO_ORDER,
        report_kind=ReportKind.PRODUCTION_ORDER,
        filters=[("order_no", "1030671"), ("part_no", "01899400")],
        live_s4_enabled=True,
    )
    called = []
    plan = ChainPlan(
        chain_id="chain-live-s4",
        objective=request.objective,
        steps=(ChainStep(
            step_id="sap_demand", title="Exact order component demand",
            tool_reference="sap_order_component_requirements",
            input_spec={"order_no": "1030671", "limit": 200},
        ),),
        metadata={"agent_id": "mes_orchestrator"},
    )
    chain, report = execute_report_chain(
        request,
        {"sap_order_component_requirements": lambda **kwargs: called.append(kwargs) or {
            "rows": [{"AUFNR": "000001030671"}], "row_count": 1,
            "page_exhausted": True, "scope_complete": True,
        }},
        plan=plan,
    )
    assert chain.steps[0].status == StepStatus.COMPLETED
    assert called == [{"order_no": "1030671", "limit": 200}]
    assert report.source_results[0].profile.value == "live_s4"


def test_live_s4_reader_remains_blocked_without_opt_in():
    from mes_mcp.orchestrator import ChainPlan, ChainStep
    request = _request()
    called = []
    plan = ChainPlan(
        chain_id="chain-live-s4-denied", objective=request.objective,
        steps=(ChainStep(
            step_id="sap_demand", title="Exact order component demand",
            tool_reference="sap_order_component_requirements",
            input_spec={"order_no": "1030247", "limit": 10},
        ),), metadata={"agent_id": "mes_orchestrator"},
    )
    chain, _ = execute_report_chain(
        request,
        {"sap_order_component_requirements": lambda **kwargs: called.append(kwargs) or {"row_count": 1}},
        plan=plan,
    )
    assert chain.steps[0].status == StepStatus.BLOCKED
    assert called == []


import pytest


@pytest.mark.parametrize(
    "entity,filter_name,filter_value,tool_name,expected_arguments",
    [
        (ReportEntityType.CUSTOMER_BARCODE, "customer_barcode", "GSID-0001",
         "oracle_mes_customer_barcode_ict_failures", {"customer_barcode": "GSID-0001", "limit": 100}),
        (ReportEntityType.INTERNAL_BARCODE, "internal_barcode", "UID-0001",
         "oracle_mes_internal_barcode_traceability", {"internal_barcode": "UID-0001", "limit": 100}),
        (ReportEntityType.BOX, "box", "10000002120617",
         "oracle_mes_box_traceability", {"box_barcode": "10000002120617", "limit": 250}),
        (ReportEntityType.PALLET, "pallet", "00000020000000098254",
         "oracle_mes_pallet_traceability", {"pallet_barcode": "00000020000000098254", "limit": 250}),
    ],
)
def test_exact_identifier_report_dispatch_preserves_full_key(
    entity, filter_name, filter_value, tool_name, expected_arguments,
):
    calls = []

    def handler(**kwargs):
        calls.append(kwargs)
        return {
            "rows": [{"exact_identifier": filter_value}],
            "raw_rows": [{"exact_identifier": filter_value}],
            "row_count": 1,
            "page_exhausted": True,
            "scope_complete": True,
        }

    request = build_report_request(
        objective="Exact identifier lookup",
        entity_type=entity,
        filters=[(filter_name, filter_value)],
    )
    chain, report = execute_report_chain(request, {tool_name: handler})

    assert chain.status == ChainStatus.COMPLETED
    assert chain.steps[0].tool_reference == tool_name
    assert chain.steps[0].status == StepStatus.COMPLETED
    assert calls == [expected_arguments]
    assert report.source_results[0].status.value == "verified"
    assert report.source_results[0].row_count == 1
