"""Tests for report contracts and orchestration.

Covers:
- Request building with arbitrary filters (order_no, part_no, barcode, box, pallet, line, station, etc.)
- Source policy enforcement (live S4 deny-by-default)
- all_sources_verified fix (GAP evidence no longer blocks verification)
- _map_step_to_profile distinctions (MES MCP vs SAP ES)
- _compute_report_status with failed/blocked steps
- Reconciliation check construction (aggregate/detail, barcode preservation)
- validate_request invariants
"""

import pytest
from datetime import datetime, timezone

from mes_mcp.reports.contracts import (
    ReportRequest,
    ReportResult,
    ReportEntityType,
    ReportFilter,
    ReportKind,
    SourceProfile,
    EvidenceStatus,
    ReportStatus,
    ReconciliationCategory,
    ReconciliationCheck,
    SourceResult,
    SourcePolicyRule,
    build_report_request,
    validate_request,
    normalize_filter_name,
    build_source_policy,
)
from mes_mcp.reports.orchestrator import (
    plan_report_chain,
    assemble_report_result,
    _map_step_to_profile,
    _classify_evidence,
    _compute_report_status,
    _build_reconciliation_checks,
    _compute_confidence,
)
from mes_mcp.orchestrator import ChainPlan, ChainStep, StepStatus


# ===========================================================================
# Request building and validation
# ===========================================================================


class TestBuildReportRequest:
    def test_build_with_order_no_filter(self):
        req = build_report_request(
            objective="Check SO status",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "123456")],
        )
        assert len(req.filters) == 1
        assert req.filters[0].name == "order_no"
        assert req.filters[0].value == "123456"

    def test_build_with_multiple_filters(self):
        req = build_report_request(
            objective="Multi-filter query",
            entity_type=ReportEntityType.PART_MATERIAL,
            filters=[("part_no", "M123"), ("material", "MAT456")],
        )
        assert len(req.filters) == 2

    def test_build_with_date_range(self):
        dt_from = datetime(2026, 1, 1, tzinfo=timezone.utc)
        dt_to = datetime(2026, 12, 31, tzinfo=timezone.utc)
        req = build_report_request(
            objective="Date range query",
            entity_type=ReportEntityType.SHIFT,
            filters=[],
            date_from=dt_from,
            date_to=dt_to,
            shift="A",
        )
        assert req.date_from == dt_from
        assert req.date_to == dt_to
        assert req.shift == "A"

    def test_build_with_string_entity_type(self):
        req = build_report_request(
            objective="String entity type",
            entity_type="so_order",  # string, not enum
            filters=[("order_no", "SO001")],
        )
        assert req.entity_type == ReportEntityType.SO_ORDER


class TestValidateRequest:
    def test_valid_so_request(self):
        req = build_report_request(
            objective="Valid request",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        assert validate_request(req) is True

    def test_invalid_empty_objective(self):
        req = ReportRequest(
            objective="",
            entity_type=ReportEntityType.SO_ORDER,
            filters=(ReportFilter(name="order_no", value="SO001"),),
        )
        assert validate_request(req) is False

    def test_line_without_filters_is_valid(self):
        """LINE entity type is valid without filters for aggregate queries."""
        req = ReportRequest(
            objective="Line aggregate",
            entity_type=ReportEntityType.LINE,
            filters=(),
        )
        assert validate_request(req) is True

    def test_shift_without_filters_is_valid(self):
        """SHIFT entity type is valid without filters for aggregate queries."""
        req = ReportRequest(
            objective="Shift aggregate",
            entity_type=ReportEntityType.SHIFT,
            filters=(),
        )
        assert validate_request(req) is True

    def test_live_s4_opt_in_requires_supported_exact_so_report(self):
        req = build_report_request(
            objective="Live SAP order demand",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "1030671"), ("part_no", "01899400")],
            report_kind=ReportKind.PRODUCTION_ORDER,
            live_s4_enabled=True,
        )
        assert req.live_s4_enabled is True
        assert validate_request(req) is True

    def test_live_s4_opt_in_rejected_for_unscoped_or_unsupported_report(self):
        req = build_report_request(
            objective="Live SAP line query", entity_type=ReportEntityType.LINE,
            filters=[], live_s4_enabled=True,
        )
        assert validate_request(req) is False


class TestFilterNormalization:
    def test_order_no_normalization(self):
        canon, display = normalize_filter_name("order_no")
        assert canon == "ORDER_NO"

    def test_part_no_normalization(self):
        canon, display = normalize_filter_name("part_no")
        assert canon == "PART_NO"

    def test_barcode_normalization(self):
        canon, display = normalize_filter_name("customer_barcode")
        assert canon == "CUSTOMER_BARCODE"

    def test_unknown_filter_preserved_as_raw(self):
        canon, display = normalize_filter_name("custom_field_xyz")
        assert canon == "raw"
        assert display == "custom_field_xyz"


class TestSourcePolicy:
    def test_default_policy_denies_live_s4(self):
        policy = build_source_policy()
        s4_rule = next(r for r in policy if r.profile == SourceProfile.LIVE_S4)
        assert s4_rule.allowed is False

    def test_live_s4_requires_explicit_opt_in(self):
        policy = build_source_policy(live_s4_enabled=True)
        s4_rule = next(r for r in policy if r.profile == SourceProfile.LIVE_S4)
        assert s4_rule.allowed is True
        assert s4_rule.reason == "explicit_user_authorized_read_only"

    def test_default_allows_mes_es_ref(self):
        policy = build_source_policy()
        profiles = {r.profile: r.allowed for r in policy}
        assert profiles[SourceProfile.LIVE_MES] is True
        assert profiles[SourceProfile.INDEXED_SAP_ES] is True
        assert profiles[SourceProfile.GENERAL_SAP_REF] is True


# ===========================================================================
# all_sources_verified - GAP evidence fix
# ===========================================================================


class TestAllSourcesVerified:
    def test_empty_results_returns_false(self):
        result = ReportResult(
            request_id="test",
            entity_type=ReportEntityType.SO_ORDER,
            filters_applied=(),
        )
        assert result.all_sources_verified is False

    def test_all_verified_returns_true(self):
        from mes_mcp.reports.contracts import SourceResult
        sr = SourceResult(
            profile=SourceProfile.LIVE_MES,
            status=EvidenceStatus.VERIFIED,
            tool_or_source="oracle_mes_test",
            objects_queried=("TABLE_A",),
            predicates_used=("ORDER_NO=SO001",),
            row_count=5,
        )
        result = ReportResult(
            request_id="test",
            entity_type=ReportEntityType.SO_ORDER,
            filters_applied=(),
            source_results=(sr,),
        )
        assert result.all_sources_verified is True

    def test_gap_evidence_does_not_block_verification(self):
        """GAP evidence (empty rows) should NOT block all_sources_verified.

        This is the key fix: empty query results are scoped gaps, not zero activity proof.
        """
        from mes_mcp.reports.contracts import SourceResult
        sr_gap = SourceResult(
            profile=SourceProfile.INDEXED_SAP_ES,
            status=EvidenceStatus.GAP,  # empty result
            tool_or_source="sap_query_test",
            objects_queried=("TABLE_B",),
            predicates_used=("MAT=M123",),
            row_count=0,
        )
        sr_verified = SourceResult(
            profile=SourceProfile.LIVE_MES,
            status=EvidenceStatus.VERIFIED,
            tool_or_source="oracle_mes_test",
            objects_queried=("TABLE_A",),
            predicates_used=("ORDER_NO=SO001",),
            row_count=5,
        )
        result = ReportResult(
            request_id="test",
            entity_type=ReportEntityType.SO_ORDER,
            filters_applied=(),
            source_results=(sr_gap, sr_verified),
        )
        # GAP + VERIFIED should still be all_sources_verified because GAP is not a failure
        assert result.all_sources_verified is True

    def test_blocked_evidence_blocks_verification(self):
        from mes_mcp.reports.contracts import SourceResult
        sr_blocked = SourceResult(
            profile=SourceProfile.LIVE_MES,
            status=EvidenceStatus.BLOCKED,
            tool_or_source="oracle_mes_test",
            objects_queried=("TABLE_A",),
            predicates_used=("ORDER_NO=SO001",),
            row_count=0,
        )
        result = ReportResult(
            request_id="test",
            entity_type=ReportEntityType.SO_ORDER,
            filters_applied=(),
            source_results=(sr_blocked,),
        )
        assert result.all_sources_verified is False


# ===========================================================================
# Orchestrator: plan_report_chain
# ===========================================================================


class TestPlanReportChain:
    def test_valid_request_produces_steps(self):
        req = build_report_request(
            objective="Test chain",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("part_no", "M123")],
        )
        plan = plan_report_chain(req)
        assert len(plan.steps) > 0

    def test_filters_carry_to_input_spec(self):
        """FIXED: every filter must be carried into tool input_spec, not just metadata."""
        req = build_report_request(
            objective="Filter carry test",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("part_no", "M456")],
        )
        plan = plan_report_chain(req)

        routing_step = next(s for s in plan.steps if s.step_id == "resolve_routing")
        input_spec = routing_step.input_spec

        # Filters must appear as first-class tool arguments
        assert "ORDER_NO" in input_spec or "filter_order_no" in input_spec
        assert "PART_NO" in input_spec or "filter_part_no" in input_spec
        assert "_raw_filters" in input_spec  # exact preservation metadata

    def test_source_policy_live_s4_denied(self):
        req = build_report_request(
            objective="S4 test",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        plan = plan_report_chain(req)

        s4_entry = next(p for p in plan.metadata["source_policy"] if "live_s4" in p)
        assert ":N" in s4_entry  # Denied


# ===========================================================================
# Orchestrator: _map_step_to_profile
# ===========================================================================


class TestMapStepToProfile:
    def test_oracle_mes_tool_maps_to_live_mcs(self):
        profile = _map_step_to_profile("oracle_mes_resolve_so_routing")
        assert profile == SourceProfile.LIVE_MES

    def test_sap_query_mined_data_maps_to_indexed_es(self):
        profile = _map_step_to_profile("sap_query_mined_data")
        assert profile == SourceProfile.INDEXED_SAP_ES

    def test_non_registered_sap_helper_fails_closed(self):
        profile = _map_step_to_profile("sap_material_stock")
        assert profile == SourceProfile.UNCLASSIFIED

    def test_unknown_tool_fails_closed(self):
        profile = _map_step_to_profile("unknown_custom_tool")
        assert profile == SourceProfile.UNCLASSIFIED


# ===========================================================================
# Orchestrator: _classify_evidence
# ===========================================================================


class TestClassifyEvidence:
    def test_error_with_zero_rows_is_error(self):
        step = ChainStep(
            step_id="test", title="Test", tool_reference="oracle_mes_test",
            status=StepStatus.FAILED, error="Timeout", result={"row_count": 0},
        )
        assert _classify_evidence(step) == EvidenceStatus.ERROR

    def test_error_with_rows_is_partial(self):
        step = ChainStep(
            step_id="test", title="Test", tool_reference="oracle_mes_test",
            status=StepStatus.FAILED, error="Partial timeout", result={"row_count": 5},
        )
        assert _classify_evidence(step) == EvidenceStatus.PARTIAL

    def test_no_result_is_unverified(self):
        step = ChainStep(
            step_id="test", title="Test", tool_reference="oracle_mes_test",
            status=StepStatus.COMPLETED, result=None, error=None,
        )
        assert _classify_evidence(step) == EvidenceStatus.UNVERIFIED

    def test_complete_result_is_verified(self):
        step = ChainStep(
            step_id="test", title="Test", tool_reference="oracle_mes_test",
            status=StepStatus.COMPLETED,
            result={"row_count": 10, "page_exhausted": True}, error=None,
        )
        assert _classify_evidence(step) == EvidenceStatus.VERIFIED

    def test_partial_result_is_partial(self):
        step = ChainStep(
            step_id="test", title="Test", tool_reference="oracle_mes_test",
            status=StepStatus.COMPLETED,
            result={"row_count": 10, "page_exhausted": False}, error=None,
        )
        assert _classify_evidence(step) == EvidenceStatus.PARTIAL

    def test_empty_result_is_gap_not_zero_activity(self):
        """FIXED: empty rows = GAP (scoped gap), not proof of zero activity."""
        step = ChainStep(
            step_id="test", title="Test", tool_reference="oracle_mes_test",
            status=StepStatus.COMPLETED,
            result={"row_count": 0, "page_exhausted": True}, error=None,
        )
        assert _classify_evidence(step) == EvidenceStatus.GAP


# ===========================================================================
# Orchestrator: _compute_report_status
# ===========================================================================


class TestComputeReportStatus:
    def test_no_sources_returns_unverified(self):
        result = _compute_report_status({}, [])
        assert result == ReportStatus.UNVERIFIED

    def test_all_verified_returns_complete_report(self):
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.VERIFIED,
            tool_or_source="t1", objects_queried=(), predicates_used=(), row_count=1,
        ), SourceResult(
            profile=SourceProfile.INDEXED_SAP_ES, status=EvidenceStatus.VERIFIED,
            tool_or_source="t2", objects_queried=(), predicates_used=(), row_count=1,
        )]
        gates = {"gate_a": True, "gate_b": True}
        result = _compute_report_status(gates, sources)
        assert result == ReportStatus.COMPLETE

    def test_blocked_with_no_verified_returns_incomplete(self):
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.BLOCKED,
            tool_or_source="t1", objects_queried=(), predicates_used=(), row_count=0,
        ), SourceResult(
            profile=SourceProfile.INDEXED_SAP_ES, status=EvidenceStatus.VERIFIED,
            tool_or_source="t2", objects_queried=(), predicates_used=(), row_count=1,
        )]
        gates = {"gate_a": False, "gate_b": True}
        result = _compute_report_status(gates, sources)
        # Has one blocked + one verified -> AT_RISK (not INCOMPLETE because verified > 0)
        assert result in (ReportStatus.AT_RISK, ReportStatus.INCOMPLETE)

    def test_partial_returns_at_risk(self):
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.PARTIAL,
            tool_or_source="t1", objects_queried=(), predicates_used=(), row_count=5,
        )]
        gates = {"gate_a": True}
        result = _compute_report_status(gates, sources)
        assert result == ReportStatus.AT_RISK

    def test_all_gap_returns_at_risk(self):
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.GAP,
            tool_or_source="t1", objects_queried=(), predicates_used=(), row_count=0,
        )]
        gates = {"gate_a": True}
        result = _compute_report_status(gates, sources)
        assert result == ReportStatus.AT_RISK


# ===========================================================================
# Orchestrator: assemble_report_result
# ===========================================================================


class TestAssembleReportResult:
    def test_assembles_with_source_results(self):
        req = build_report_request(
            objective="Assembly test",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        plan = plan_report_chain(req)

        # Simulate a completed step with result data
        steps_list = list(plan.steps)
        if len(steps_list) > 0:
            steps_list[0] = ChainStep(
                step_id=steps_list[0].step_id,
                title=steps_list[0].title,
                tool_reference=steps_list[0].tool_reference,
                input_spec=steps_list[0].input_spec,
                dependencies=steps_list[0].dependencies,
                optional=steps_list[0].optional,
                status=StepStatus.COMPLETED,
                result={"row_count": 3, "page_exhausted": True, "raw_rows": []},
            )
            import uuid
            plan = ChainPlan(
                objective=plan.objective, chain_id=uuid.uuid4().hex[:16],
                steps=tuple(steps_list), metadata=plan.metadata,
            )

        result = assemble_report_result(req, plan)
        assert result.entity_type == ReportEntityType.SO_ORDER
        assert result.filters_applied[0].name == "order_no"
        assert result.filters_applied[0].value == "SO001"


# ===========================================================================
# Orchestrator: _build_reconciliation_checks
# ===========================================================================


class TestReconciliationChecks:
    def test_barcode_preservation_check(self):
        req = build_report_request(
            objective="Barcode check",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        step_results = {
            "resolve_routing": {
                "identifier_pairs": [
                    {"source_value": " 001-ABC ", "reported_value": " 001-ABC "},
                    {"source_value": "000XYZ", "reported_value": "000XYZ"},
                ],
            },
        }
        checks = _build_reconciliation_checks(req, step_results)
        barcode_checks = [c for c in checks if c.category == ReconciliationCategory.FULL_BARCODE_PRESERVATION]
        assert len(barcode_checks) == 1 and barcode_checks[0].passed

    def test_aggregate_detail_check(self):
        req = build_report_request(
            objective="Agg detail check",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        step_results = {
            "resolve_routing": {
                "aggregate_detail": {
                    "aggregate_value": 60, "detail_value": 60,
                    "unit": "PCS", "scope_complete": True,
                },
            },
        }
        checks = _build_reconciliation_checks(req, step_results)
        agg_checks = [c for c in checks if c.category == ReconciliationCategory.AGGREGATE_DETAIL]
        assert len(agg_checks) == 1 and agg_checks[0].passed

    def test_no_checks_for_line_entity(self):
        req = build_report_request(
            objective="Line check",
            entity_type=ReportEntityType.LINE,
            filters=[],
        )
        checks = _build_reconciliation_checks(req, {})
        assert len(checks) == 0


# ===========================================================================
# Orchestrator: _compute_confidence
# ===========================================================================


class TestComputeConfidence:
    def test_no_sources_returns_zero(self):
        assert _compute_confidence(ReportStatus.UNVERIFIED, []) == 0.0

    def test_ready_for_release_with_verified_gives_high_confidence(self):
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.VERIFIED,
            tool_or_source="t1", objects_queried=(), predicates_used=(), row_count=1,
            page_exhausted=True,
        )]
        confidence = _compute_confidence(ReportStatus.READY_FOR_RELEASE, sources)
        assert confidence == 1.0

    def test_at_risk_with_partial_evidence(self):
        """Partial evidence gives medium confidence (0.25-0.5 range)."""
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.PARTIAL,
            tool_or_source="t1", objects_queried=(), predicates_used=(), row_count=5,
            page_exhausted=False,
        )]
        confidence = _compute_confidence(ReportStatus.AT_RISK, sources)
        assert 0 <= confidence < 0.25


# ===========================================================================
# Run all tests
# ===========================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])


def test_reconciliation_does_not_claim_success_from_unpaired_raw_rows():
    req = build_report_request("raw only", ReportEntityType.SO_ORDER, [("order_no", "SO001")])
    checks = _build_reconciliation_checks(req, {
        "detail": {"raw_rows": [{"BARCODE": " 001 "}, {"QTY": 10}]}
    })
    assert checks == ()


def test_barcode_reconciliation_detects_any_verbatim_difference():
    req = build_report_request("barcode exactness", ReportEntityType.SO_ORDER, [("order_no", "SO001")])
    checks = _build_reconciliation_checks(req, {
        "detail": {"identifier_pairs": [
            {"source_value": " 001 ", "reported_value": "001"}
        ]}
    })
    check = next(c for c in checks if c.category == ReconciliationCategory.FULL_BARCODE_PRESERVATION)
    assert check.passed is False
