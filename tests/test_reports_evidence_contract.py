from datetime import datetime, timezone

from mes_mcp.orchestrator import ChainPlan, ChainStep, StepStatus
from mes_mcp.reports.contracts import EvidenceStatus, ReportEntityType, build_report_request
from mes_mcp.reports.orchestrator import assemble_report_result, _classify_evidence


def test_report_result_keeps_index_total_separate_from_retrieved_rows():
    request = build_report_request("ES scope", ReportEntityType.LINE, [])
    observed = "2026-11-17T03:00:00+00:00"
    indexed = "2026-11-16T22:00:00+00:00"
    step = ChainStep(
        step_id="es", title="ES query", tool_reference="sap_query_mined_data",
        status=StepStatus.COMPLETED,
        result={
            "raw_rows": [{"id": 1}, {"id": 2}],
            "row_count": 2,
            "total_hits": 842,
            "page_exhausted": True,
            "scope_complete": False,
            "page_count": 2,
            "next_cursor": "opaque-cursor",
            "observed_at": observed,
            "indexed_at": indexed,
            "freshness_class": "historical_snapshot",
        },
    )
    result = assemble_report_result(
        request,
        ChainPlan(chain_id="c1", objective="ES scope", steps=(step,)),
    )
    source = result.source_results[0]
    assert source.row_count == 2
    assert source.reported_total_count == 842
    assert source.scope_complete is False
    assert source.page_count == 2
    assert source.cursor_present is True
    assert source.observed_at == datetime.fromisoformat(observed)
    assert source.source_snapshot_at == datetime.fromisoformat(indexed)
    assert source.freshness_class == "historical_snapshot"
    assert source.status == EvidenceStatus.PARTIAL


def test_missing_source_observation_time_is_not_replaced_with_assembly_time():
    request = build_report_request("MES scope", ReportEntityType.LINE, [])
    step = ChainStep(
        step_id="mes", title="MES query", tool_reference="oracle_mes_read_only_query",
        status=StepStatus.COMPLETED,
        result={"row_count": 1, "page_exhausted": True},
    )
    result = assemble_report_result(
        request,
        ChainPlan(chain_id="c2", objective="MES scope", steps=(step,)),
    )
    assert result.source_results[0].observed_at is None


def test_rows_without_row_count_are_counted_from_raw_rows():
    step = ChainStep(
        step_id="mes", title="MES query", tool_reference="oracle_mes_read_only_query",
        status=StepStatus.COMPLETED,
        result={"raw_rows": [{"id": 1}], "page_exhausted": True},
    )
    assert _classify_evidence(step) == EvidenceStatus.VERIFIED


def test_report_serialization_contains_complete_source_provenance():
    request = build_report_request("ES scope", ReportEntityType.LINE, [])
    step = ChainStep(
        step_id="es", title="ES", tool_reference="sap_query_mined_data",
        status=StepStatus.COMPLETED,
        result={
            "row_count": 2, "total_hits": {"value": 99, "relation": "gte"},
            "page_exhausted": False, "scope_complete": False,
            "indexed_at": "2026-11-16T22:00:00+00:00",
        },
    )
    report = assemble_report_result(
        request, ChainPlan(chain_id="c3", objective="ES scope", steps=(step,))
    ).as_dict()
    source = report["source_results"][0]
    assert source["row_count"] == 2
    assert source["reported_total_count"] == 99
    assert source["reported_total_relation"] == "gte"
    assert source["scope_complete"] is False
    assert source["source_snapshot_at"] == "2026-11-16T22:00:00+00:00"
    assert report["status"] == "at_risk"


def test_missing_source_timestamps_remain_null_in_serialized_result():
    request = build_report_request("MES scope", ReportEntityType.LINE, [])
    step = ChainStep(
        step_id="mes", title="MES", tool_reference="oracle_mes_read_only_query",
        status=StepStatus.COMPLETED, result={"row_count": 1, "page_exhausted": True},
    )
    source = assemble_report_result(
        request, ChainPlan(chain_id="c4", objective="MES scope", steps=(step,))
    ).as_dict()["source_results"][0]
    assert source["observed_at"] is None
    assert source["source_snapshot_at"] is None


def test_filter_alias_matching_is_exact_not_substring_based():
    from mes_mcp.reports.contracts import normalize_filter_name
    assert normalize_filter_name("order_no")[0] == "ORDER_NO"
    assert normalize_filter_name("not_order_no")[0] == "raw"


def test_request_rejects_blank_filter_and_inverted_date_range():
    from datetime import datetime, timezone
    from mes_mcp.reports.contracts import ReportFilter, ReportRequest, validate_request
    request = ReportRequest(
        objective="invalid scope", entity_type=ReportEntityType.SO_ORDER,
        filters=(ReportFilter(name="order_no", value=""),),
        date_from=datetime(2026, 11, 2, tzinfo=timezone.utc),
        date_to=datetime(2026, 11, 1, tzinfo=timezone.utc),
    )
    assert validate_request(request) is False


def test_structured_report_envelope_count_is_not_overwritten_by_empty_raw_rows():
    from mes_mcp.reports.orchestrator import _result_row_count

    assert _result_row_count({"row_count": 1, "raw_rows": []}) == 1
    assert _result_row_count({"row_count": 1, "raw_rows": [{"id": 1}, {"id": 2}]}) == 2
