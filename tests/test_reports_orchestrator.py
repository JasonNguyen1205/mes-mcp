"""Tests for the report orchestration layer (orchestrator.py).

Validates deterministic chain planning, step-to-profile mapping, evidence
classification, and result assembly from completed chains.
"""

from __future__ import annotations

import pytest

from mes_mcp.reports.contracts import (
    EvidenceStatus,
    ReportEntityType,
    ReportFilter,
    ReportRequest,
    ReportResult,
    ReportStatus,
    SourceProfile,
    SourceResult,
    build_report_request,
)
from mes_mcp.reports.orchestrator import (
    assemble_report_result,
    plan_report_chain,
    _classify_evidence,
    _map_step_to_profile,
    _compute_report_status,
)
from mes_mcp.orchestrator import ChainPlan, ChainStep, StepStatus


# ---------------------------------------------------------------------------
# plan_report_chain — deterministic step generation
# ---------------------------------------------------------------------------


class TestPlanReportChain:

    def test_valid_request_succeeds(self) -> None:
        req = build_report_request(
            objective="Test chain",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001")],
        )
        chain = plan_report_chain(req)
        assert chain.objective == "Test chain"
        assert len(chain.steps) > 0

    def test_invalid_request_raises(self) -> None:
        # Empty objective fails validation
        req = ReportRequest(
            objective="",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001")],
        )
        with pytest.raises(ValueError):
            plan_report_chain(req)

    def test_so_order_chain_has_required_steps(self) -> None:
        req = build_report_request(
            objective="Test SO chain",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001")],
        )
        chain = plan_report_chain(req)
        step_ids = {s.step_id for s in chain.steps}
        assert "resolve_routing" in step_ids
        assert "resolve_genealogy" in step_ids
        assert "collect_production_evidence" in step_ids
        assert "query_station_remaining" in step_ids

    def test_so_order_chain_step_dependencies(self) -> None:
        """Genealogy must depend on routing resolution."""
        req = build_report_request(
            objective="Test deps",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001")],
        )
        chain = plan_report_chain(req)
        genealogy_step = next(s for s in chain.steps if s.step_id == "resolve_genealogy")
        assert genealogy_step.dependencies == ("resolve_routing",)

    def test_station_process_chain_has_production_and_remaining(self) -> None:
        req = build_report_request(
            objective="Station report",
            entity_type=ReportEntityType.STATION_PROCESS,
            filters=[("station", "A1")],
        )
        chain = plan_report_chain(req)
        step_ids = {s.step_id for s in chain.steps}
        assert "collect_production_evidence" in step_ids
        assert "query_station_remaining" in step_ids

    def test_station_process_chain_skips_genealogy(self) -> None:
        """Station process should NOT have genealogy (SO-only)."""
        req = build_report_request(
            objective="Station report",
            entity_type=ReportEntityType.STATION_PROCESS,
            filters=[("station", "A1")],
        )
        chain = plan_report_chain(req)
        step_ids = {s.step_id for s in chain.steps}
        assert "resolve_genealogy" not in step_ids

    def test_line_chain_has_line_state_only(self) -> None:
        req = build_report_request(
            objective="Line report",
            entity_type=ReportEntityType.LINE,
            filters=[],
        )
        chain = plan_report_chain(req)
        tool_refs = {s.tool_reference for s in chain.steps}
        assert "oracle_mes_line_current_state" in tool_refs
        # Should NOT have SO-only steps
        step_ids = {s.step_id for s in chain.steps}
        assert "resolve_genealogy" not in step_ids


# ---------------------------------------------------------------------------
# _map_step_to_profile — correct profile assignment
# ---------------------------------------------------------------------------


class TestMapStepToProfile:

    def test_oracle_mes_tool_maps_to_live_mes(self) -> None:
        assert _map_step_to_profile("oracle_mes_read_only_query") == SourceProfile.LIVE_MES
        assert _map_step_to_profile("oracle_mes_resolve_so_routing") == SourceProfile.LIVE_MES
        assert _map_step_to_profile("oracle_mes_line_current_state") == SourceProfile.LIVE_MES
        assert _map_step_to_profile("oracle_mes_so_station_remaining") == SourceProfile.LIVE_MES

    def test_sap_knowledge_search_maps_to_general_reference(self) -> None:
        assert _map_step_to_profile("sap_knowledge_search") == SourceProfile.GENERAL_SAP_REF

    def test_sap_query_mined_data_maps_to_indexed_es(self) -> None:
        assert _map_step_to_profile("sap_query_mined_data") == SourceProfile.INDEXED_SAP_ES

    def test_unknown_tool_fails_closed_as_unclassified(self) -> None:
        assert _map_step_to_profile("general_tool") == SourceProfile.UNCLASSIFIED


# ---------------------------------------------------------------------------
# _classify_evidence — correct classification logic
# ---------------------------------------------------------------------------


class TestClassifyEvidence:

    def test_error_with_rows_returns_partial(self) -> None:
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes",
            status=StepStatus.COMPLETED,
            error="Connection timeout",
            result={"row_count": 5},
        )
        assert _classify_evidence(step) == EvidenceStatus.PARTIAL

    def test_error_with_no_rows_returns_error(self) -> None:
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes",
            status=StepStatus.COMPLETED,
            error="Empty result",
            result={"row_count": 0},
        )
        assert _classify_evidence(step) == EvidenceStatus.ERROR

    def test_no_result_returns_unverified(self) -> None:
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes",
            status=StepStatus.COMPLETED,
            result=None,
        )
        assert _classify_evidence(step) == EvidenceStatus.UNVERIFIED

    def test_completed_with_rows_and_exhausted_returns_verified(self) -> None:
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes",
            status=StepStatus.COMPLETED,
            result={"row_count": 50, "page_exhausted": True},
        )
        assert _classify_evidence(step) == EvidenceStatus.VERIFIED

    def test_completed_with_rows_no_exhaustion_returns_partial(self) -> None:
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes",
            status=StepStatus.COMPLETED,
            result={"row_count": 50, "page_exhausted": False},
        )
        assert _classify_evidence(step) == EvidenceStatus.PARTIAL

    def test_completed_with_zero_rows_returns_gap(self) -> None:
        """Zero rows is GAP per Admin Rule: empty result != zero activity."""
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes",
            status=StepStatus.COMPLETED,
            result={"row_count": 0},
        )
        assert _classify_evidence(step) == EvidenceStatus.GAP

    def test_exhausted_zero_failure_query_is_verified_when_empty_is_valid(self) -> None:
        step = ChainStep(
            step_id="ict", title="ICT failures", tool_reference="oracle_mes_ict_failures",
            status=StepStatus.COMPLETED,
            result={
                "row_count": 0,
                "empty_result_is_valid": True,
                "page_exhausted": True,
                "scope_complete": True,
            },
        )
        assert _classify_evidence(step) == EvidenceStatus.VERIFIED

    def test_empty_failure_query_without_exhaustion_remains_partial(self) -> None:
        step = ChainStep(
            step_id="ict", title="ICT failures", tool_reference="oracle_mes_ict_failures",
            status=StepStatus.COMPLETED,
            result={
                "row_count": 0,
                "empty_result_is_valid": True,
                "page_exhausted": False,
                "scope_complete": False,
            },
        )
        assert _classify_evidence(step) == EvidenceStatus.PARTIAL


# ---------------------------------------------------------------------------
# assemble_report_result — correct assembly from chain
# ---------------------------------------------------------------------------


class TestAssembleReportResult:

    def test_assembly_with_complete_chain(self) -> None:
        req = build_report_request(
            objective="Complete report",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001")],
        )
        chain = plan_report_chain(req)

        # Simulate all steps completed with full data
        chain_steps = list(chain.steps)
        for i, step in enumerate(chain_steps):
            chain_steps[i] = ChainStep(
                step_id=step.step_id,
                title=step.title,
                tool_reference=step.tool_reference,
                input_spec=step.input_spec,
                dependencies=step.dependencies,
                optional=step.optional,
                status=StepStatus.COMPLETED,
                result={"row_count": 10, "page_exhausted": True},
            )
        chain = ChainPlan(
            chain_id=chain.chain_id,
            objective=chain.objective,
            steps=tuple(chain_steps),
            metadata=chain.metadata,
        )

        result = assemble_report_result(req, chain)
        assert result.request_id == req.id
        assert len(result.source_results) > 0
        assert len(result.evidence_gates) > 0
        assert all(v for v in result.evidence_gates.values())  # All resolved

    def test_assembly_with_failed_step(self) -> None:
        req = build_report_request(
            objective="Partial report",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001")],
        )
        chain = plan_report_chain(req)

        # Make genealogy fail
        chain_steps = list(chain.steps)
        for i, step in enumerate(chain_steps):
            if step.step_id == "resolve_genealogy":
                chain_steps[i] = ChainStep(
                    step_id=step.step_id,
                    title=step.title,
                    tool_reference=step.tool_reference,
                    input_spec=step.input_spec,
                    dependencies=step.dependencies,
                    optional=step.optional,
                    status=StepStatus.FAILED,
                    error="Genealogy lookup failed",
                )
            else:
                chain_steps[i] = ChainStep(
                    step_id=step.step_id,
                    title=step.title,
                    tool_reference=step.tool_reference,
                    input_spec=step.input_spec,
                    dependencies=step.dependencies,
                    optional=step.optional,
                    status=StepStatus.COMPLETED,
                    result={"row_count": 10, "page_exhausted": True},
                )
        chain = ChainPlan(
            chain_id=chain.chain_id,
            objective=chain.objective,
            steps=tuple(chain_steps),
            metadata=chain.metadata,
        )

        result = assemble_report_result(req, chain)
        assert len(result.source_results) == len(chain.steps) - 1  # Failed step excluded
        assert "resolve_genealogy" not in result.provenance_chain

    def test_assembly_provenance_chain(self) -> None:
        req = build_report_request(
            objective="Provenance test",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001")],
        )
        chain = plan_report_chain(req)

        chain_steps = list(chain.steps)
        for i, step in enumerate(chain_steps):
            chain_steps[i] = ChainStep(
                step_id=step.step_id,
                title=step.title,
                tool_reference=step.tool_reference,
                input_spec=step.input_spec,
                dependencies=step.dependencies,
                optional=step.optional,
                status=StepStatus.COMPLETED,
                result={"row_count": 5},
            )
        chain = ChainPlan(
            chain_id=chain.chain_id,
            objective=chain.objective,
            steps=tuple(chain_steps),
            metadata=chain.metadata,
        )

        result = assemble_report_result(req, chain)
        for step in chain.steps:
            assert step.step_id in result.provenance_chain


# ---------------------------------------------------------------------------
# _compute_report_status — correct verdict logic
# ---------------------------------------------------------------------------


class TestComputeReportStatus:

    def test_all_verified_returns_ready(self) -> None:
        sources = (
            SourceResult(
                profile=SourceProfile.LIVE_MES,
                status=EvidenceStatus.VERIFIED,
                tool_or_source="oracle_mes",
                objects_queried=(),
                predicates_used=(),
                row_count=10,
            ),
        )
        gates = {"resolve_routing": True}
        result = _compute_report_status(gates, sources)
        assert result == ReportStatus.COMPLETE

    def test_half_verified_returns_at_risk(self) -> None:
        sources = (
            SourceResult(
                profile=SourceProfile.LIVE_MES,
                status=EvidenceStatus.PARTIAL,
                tool_or_source="oracle_mes",
                objects_queried=(),
                predicates_used=(),
                row_count=5,
            ),
        )
        gates = {"resolve_routing": True}
        result = _compute_report_status(gates, sources)
        assert result == ReportStatus.AT_RISK

    def test_zero_gates_returns_unverified(self) -> None:
        sources = (
            SourceResult(
                profile=SourceProfile.LIVE_MES,
                status=EvidenceStatus.UNVERIFIED,
                tool_or_source="oracle_mes",
                objects_queried=(),
                predicates_used=(),
                row_count=0,
            ),
        )
        gates: dict[str, bool] = {}
        result = _compute_report_status(gates, sources)
        assert result == ReportStatus.UNVERIFIED

    def test_no_sources_returns_unverified(self) -> None:
        result = _compute_report_status({"gate": True}, [])
        assert result == ReportStatus.UNVERIFIED


# ---------------------------------------------------------------------------
# ChainPlan metadata preservation
# ---------------------------------------------------------------------------


class TestChainPlanMetadata:

    def test_chain_preserves_entity_type(self) -> None:
        req = build_report_request(
            objective="Test metadata",
            entity_type=ReportEntityType.PART_MATERIAL,
            filters=[("part_no", "P-12345")],
        )
        chain = plan_report_chain(req)
        assert chain.metadata["entity_type"] == "part_material"

    def test_chain_preserves_filters(self) -> None:
        req = build_report_request(
            objective="Test filters",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001"), ("plant", "A001")],
        )
        chain = plan_report_chain(req)
        # Filters are carried in metadata["filters_carry"] as normalized keys → values
        fc = chain.metadata["filters_carry"]
        assert "ORDER_NO" in fc or "order_no" in fc  # canonical or raw key


# ---------------------------------------------------------------------------
# Integration — full request-to-result round trip
# ---------------------------------------------------------------------------


class TestRoundTrip:

    def test_so_order_full_round_trip(self) -> None:
        req = build_report_request(
            objective="Full SO report",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO-001"), ("part_no", "P-999")],
        )
        chain = plan_report_chain(req)

        # Simulate all steps completing with partial data (realistic scenario)
        chain_steps = list(chain.steps)
        for i, step in enumerate(chain_steps):
            chain_steps[i] = ChainStep(
                step_id=step.step_id,
                title=step.title,
                tool_reference=step.tool_reference,
                input_spec=step.input_spec,
                dependencies=step.dependencies,
                optional=step.optional,
                status=StepStatus.COMPLETED,
                result={"row_count": 5, "page_exhausted": False},
            )
        chain = ChainPlan(
            chain_id=chain.chain_id,
            objective=chain.objective,
            steps=tuple(chain_steps),
            metadata=chain.metadata,
        )

        result = assemble_report_result(req, chain)
        assert result.status in (ReportStatus.AT_RISK, ReportStatus.UNVERIFIED)
        assert len(result.source_results) == len(chain.steps)
        assert len(result.evidence_gates) > 0
        assert result.entity_type == ReportEntityType.SO_ORDER


def test_sap_knowledge_search_is_general_reference_not_es():
    assert _map_step_to_profile("mes-mcp__sap_knowledge_search") == SourceProfile.GENERAL_SAP_REF


def test_only_indexed_mining_tool_maps_to_es():
    assert _map_step_to_profile("sap_query_mined_data") == SourceProfile.INDEXED_SAP_ES
    assert _map_step_to_profile("mes-mcp__sap_query_mined_data") == SourceProfile.INDEXED_SAP_ES


def test_unrecognized_tool_is_not_classified_as_general_reference():
    assert _map_step_to_profile("sap_live_gateway_call") == SourceProfile.UNCLASSIFIED


def test_all_verified_typed_report_returns_complete_not_production_release():
    from mes_mcp.reports.orchestrator import _compute_report_status
    from mes_mcp.reports.contracts import EvidenceStatus, SourceProfile, SourceResult

    sources = [SourceResult(
        profile=SourceProfile.LIVE_MES,
        status=EvidenceStatus.VERIFIED,
        tool_or_source="oracle_mes_so_timeline",
        objects_queried=("TRACE.DATA_*",),
        predicates_used=("ORDER_NO=:order_no",),
        row_count=10,
        page_exhausted=True,
        scope_complete=True,
    )]
    assert _compute_report_status({}, sources).value == "complete"


def test_traceability_report_adds_exact_barcode_ict_attempt_evidence() -> None:
    barcode = "20007381-0000001-1030248-101"
    req = build_report_request(
        objective="Trace one unit including every ICT attempt",
        entity_type=ReportEntityType.SO_ORDER,
        report_kind=None,
        filters=[
            ("order_no", "1030247"),
            ("part_no", "20003377"),
            ("barcode", barcode),
        ],
    )
    # Exercise the governed Traceability report family explicitly.
    from mes_mcp.reports.contracts import ReportKind
    req = ReportRequest(
        objective=req.objective,
        entity_type=ReportEntityType.SO_ORDER,
        filters=req.filters,
        report_kind=ReportKind.TRACEABILITY,
    )
    chain = plan_report_chain(req)
    step = next(s for s in chain.steps if s.step_id == "ict_unit_test_evidence")
    assert step.tool_reference == "oracle_mes_ict_unit_test_evidence"
    assert step.input_spec == {
        "order_no": "1030247",
        "part_no": "20003377",
        "barcode": barcode,
        "limit": 20,
        "include_test_steps": True,
    }
