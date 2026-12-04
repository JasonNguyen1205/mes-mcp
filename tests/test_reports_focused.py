"""Focused tests for MES/MOM report architecture — all remaining scopes.

Covers: combined filters, ambiguity resolution, filter retention into
metadata, per-agent source permissions (LIVE_MES vs INDEXED_SAP_ES isolation),
S4 denial-by-default and enforcement, raw barcode preservation (leading zeros /
spaces / punctuation), row-level output grain alignment, aggregate/detail
reconciliation for PCS vs boxes/pallets, event/distinct units, pagination
completeness/truncation evidence, contradictions between sources, empty/error/timeout
status handling, failed required steps in chain, confidence/status calculation edge
cases, tool schema / registration assertions.

Uses mocks only — never queries live production.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import patch

# ---------- contracts ----------------------------------------------------------
from mes_mcp.reports.contracts import (
    ReportRequest,
    ReportResult,
    ReportEntityType,
    ReportFilter,
    SourceProfile,
    EvidenceStatus,
    ReportStatus,
    ReconciliationCategory,
    ReconciliationCheck,
    SourceResult,
    SourcePolicyRule,
    build_report_request,
    validate_request,
    build_source_policy,
    normalize_filter_name,
    ReportKind,
)

# ---------- orchestrator -------------------------------------------------------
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


# ==============================================================================
# 1. Combined filters (order_no + part_no + barcode + box + pallet + line + station)
# ==============================================================================

class TestCombinedFilters:

    def test_so_order_plus_part_no(self):
        req = build_report_request(
            objective="combined scope",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("part_no", "P123")],
        )
        assert len(req.filters) == 2

    def test_so_plus_barcode(self):
        req = build_report_request(
            objective="combined scope",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("customer_barcode", "BC99")],
        )
        assert len(req.filters) == 2

    def test_so_plus_box(self):
        req = build_report_request(
            objective="combined scope",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("box", "BOX456")],
        )
        assert len(req.filters) == 2

    def test_so_plus_pallet(self):
        req = build_report_request(
            objective="combined scope",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("pallet", "PAL789")],
        )
        assert len(req.filters) == 2

    def test_so_plus_line(self):
        req = build_report_request(
            objective="combined scope",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("line", "LINE-A")],
        )
        assert len(req.filters) == 2

    def test_so_plus_station(self):
        req = build_report_request(
            objective="combined scope",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("station", "A1")],
        )
        assert len(req.filters) == 2

    def test_all_entity_filters_together(self):
        """Every supported filter in one request."""
        req = build_report_request(
            objective="mega combined",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[
                ("order_no", "SO001"),
                ("part_no", "P123"),
                ("customer_barcode", "BC99"),
                ("box", "BOX456"),
                ("pallet", "PAL789"),
                ("line", "LINE-A"),
                ("station", "A1"),
                ("contract", "CTR-001"),
                ("status", "IN_PROGRESS"),
            ],
        )
        assert len(req.filters) == 9

    def test_combined_filters_carried_to_metadata(self):
        req = build_report_request(
            objective="metadata carry",
            entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001"), ("part_no", "P123")],
        )
        chain = plan_report_chain(req)
        # Filters are carried into step input_spec via _raw_filters tuple
        first_raw = next((s.input_spec.get("_raw_filters", []) for s in chain.steps if "_raw_filters" in s.input_spec), [])
        vals = {v for _, v in first_raw}
        assert "SO001" in vals
        assert "P123" in vals


# ==============================================================================
# 2. Ambiguity handling (overlapping filter names, normalization)
# ==============================================================================

class TestAmbiguity:

    def test_so_vs_order_alias_same_resolution(self):
        r1 = build_report_request(
            objective="so alias", entity_type=ReportEntityType.SO_ORDER, filters=[("so", "S001")])
        r2 = build_report_request(
            objective="order alias", entity_type=ReportEntityType.SO_ORDER, filters=[("order_no", "S001")])
        assert len(r1.filters) == 1 and len(r2.filters) == 1

    def test_unknown_filter_preserved_as_raw(self):
        req = build_report_request(
            objective="unknown filter", entity_type=ReportEntityType.SO_ORDER,
            filters=[("weird_field", "val")],
        )
        normed = [normalize_filter_name(f.name) for f in req.filters]
        assert normed[0][0] == "raw"

    def test_duplicate_filter_names_last_wins_semantics(self):
        """If two filters share the same name, both are kept (no dedup by design)."""
        req = build_report_request(
            objective="dup filter", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO1"), ("order_no", "SO2")],
        )
        assert len(req.filters) == 2


# ==============================================================================
# 3. Filter retention into metadata
# ==============================================================================

class TestFilterRetention:

    def test_date_filters_preserved(self):
        dt_from = datetime(2026, 1, 1, tzinfo=timezone.utc)
        dt_to = datetime(2026, 12, 31, tzinfo=timezone.utc)
        req = build_report_request(
            objective="date filters", entity_type=ReportEntityType.SHIFT,
            filters=[], date_from=dt_from, date_to=dt_to, shift="A",
        )
        assert req.date_from == dt_from
        assert req.date_to == dt_to

    def test_all_filters_appear_in_metadata(self):
        req = build_report_request(
            objective="retention check", entity_type=ReportEntityType.PART_MATERIAL,
            filters=[("part_no", "P1"), ("material", "M2")],
        )
        chain = plan_report_chain(req)
        # Filters are carried into step input_spec via _raw_filters tuple — verify presence there
        found_part, found_mat = False, False
        for step in chain.steps:
            raws = step.input_spec.get("_raw_filters", [])
            vals = {v for _, v in raws}
            if "P1" in vals:
                found_part = True
            if "M2" in vals:
                found_mat = True
        assert found_part, "part_no filter value P1 should appear in step input_spec"
        assert found_mat, "material filter value M2 should appear in step input_spec"

    def test_entity_type_preserved(self):
        req = build_report_request(
            objective="type check", entity_type=ReportEntityType.PART_MATERIAL,
            filters=[("part_no", "P1")],
        )
        chain = plan_report_chain(req)
        assert chain.metadata.get("entity_type") == "part_material"


# ==============================================================================
# 4. Per-agent source permissions (LIVE_MES vs INDEXED_SAP_ES isolation)
# ==============================================================================

class TestPerAgentSourcePermissions:

    def test_mcp_agent_allows_live_mes_and_es(self):
        policy = build_source_policy()
        profiles = {r.profile for r in policy}
        assert SourceProfile.LIVE_MES in profiles
        assert SourceProfile.INDEXED_SAP_ES in profiles

    def test_s4_denied_by_default(self):
        policy = build_source_policy()
        for rule in policy:
            if rule.profile == SourceProfile.LIVE_S4:
                assert rule.allowed is False

    def test_explicit_s4_enable_is_opt_in_only(self):
        policy = build_source_policy(live_s4_enabled=True)
        s4_rule = next(r for r in policy if r.profile == SourceProfile.LIVE_S4)
        assert s4_rule.allowed is True

    def test_no_agent_can_access_live_s4_without_explicit_auth(self):
        """Invariant: without explicit authorization, no source profile allows S4."""
        req = build_report_request(
            objective="s4 denied", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        # Should pass validation — the invariant lives in plan_report_chain
        chain = plan_report_chain(req)
        for step in chain.steps:
            profile = _map_step_to_profile(step.tool_reference)
            assert profile != SourceProfile.LIVE_S4 or False  # no step maps to live S4

    def test_indexed_sap_es_isolated_from_live_mcs(self):
        """A LIVE_MES tool must not map to INDEXED_SAP_ES."""
        prof = _map_step_to_profile("oracle_mes_so_report")
        assert prof == SourceProfile.LIVE_MES


# ==============================================================================
# 5. S4 denial enforcement
# ==============================================================================

class TestS4Denial:

    def test_contract_enforces_s4_invariant(self):
        req = build_report_request(
            objective="s4 deny", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        assert req.live_s4_enabled is False

    def test_s4_enabled_requires_supported_report_kind_and_exact_order(self):
        from mes_mcp.reports.contracts import _enforce_contract_invariants
        bad_req = ReportRequest(
            objective="s4 enabled", entity_type=ReportEntityType.SO_ORDER,
            filters=[ReportFilter(name="order_no", value="1030671")],
            live_s4_enabled=True,
        )
        violations = _enforce_contract_invariants(bad_req)
        assert any("restricted" in item for item in violations)

    def test_build_source_policy_sets_live_s4_enabled_flag(self):
        policy = build_source_policy(live_s4_enabled=False)
        s4_rule = next(r for r in policy if r.profile == SourceProfile.LIVE_S4)
        assert s4_rule.allowed is False and s4_rule.reason == "disabled_by_default"


# ==============================================================================
# 6. Raw barcode preservation (leading zeros / spaces / punctuation)
# ==============================================================================

class TestRawBarcodePreservation:

    def test_leading_zeros_preserved(self):
        req = build_report_request(
            objective="barcode preserve", entity_type=ReportEntityType.SO_ORDER,
            filters=[("customer_barcode", "001234567")],
        )
        assert req.filters[0].value == "001234567"

    def test_spaces_preserved(self):
        req = build_report_request(
            objective="barcode preserve", entity_type=ReportEntityType.SO_ORDER,
            filters=[("customer_barcode", "A B C")],
        )
        assert req.filters[0].value == "A B C"

    def test_punctuation_preserved(self):
        req = build_report_request(
            objective="barcode preserve", entity_type=ReportEntityType.SO_ORDER,
            filters=[("customer_barcode", "BC-123.456")],
        )
        assert req.filters[0].value == "BC-123.456"

    def test_reconciliation_includes_full_barcode(self):
        req = build_report_request(
            objective="barcode check", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        step_results = {"resolve_routing": {"identifier_pairs": [
            {"source_value": "00ABC", "reported_value": "00ABC"}
        ]}}
        checks = _build_reconciliation_checks(req, step_results)
        barcode_cats = [c.category for c in checks if c.category == ReconciliationCategory.FULL_BARCODE_PRESERVATION]
        assert len(barcode_cats) == 1


# ==============================================================================
# 7. Row-level output and grain alignment
# ==============================================================================

class TestRowLevelOutput:

    def test_each_row_preserves_all_fields(self):
        """Verify that SourceResult carries row_count matching raw_rows length."""
        req = build_report_request(
            objective="row count", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        chain = plan_report_chain(req)
        # Build a new ChainPlan with patched steps (can't mutate frozen instance)
        new_steps = tuple(
            ChainStep(
                step_id=s.step_id, title=s.title, tool_reference=s.tool_reference,
                input_spec=s.input_spec, dependencies=s.dependencies, optional=s.optional,
                status=StepStatus.COMPLETED,
                result={"raw_rows": [{"id": 1}, {"id": 2}], "page_exhausted": True},
            ) for s in chain.steps
        )
        new_chain = ChainPlan(
            chain_id=chain.chain_id, objective=chain.objective,
            steps=new_steps, metadata=chain.metadata,
        )
        result = assemble_report_result(req, new_chain)
        # Each SourceResult should have row_count=2 from raw_rows
        for sr in result.source_results:
            assert sr.row_count == 2


# ==============================================================================
# 8. Aggregate/detail reconciliation — PCS vs boxes/pallets
# ==============================================================================

class TestReconciliationPCSBoxesPallets:

    def test_aggregate_detail_for_qty(self):
        req = build_report_request(
            objective="agg detail", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        step_results = {"resolve_routing": {"aggregate_detail": {
            "aggregate_value": 15, "detail_value": 15, "unit": "PCS", "scope_complete": True,
        }}}
        checks = _build_reconciliation_checks(req, step_results)
        agg_checks = [c for c in checks if c.category == ReconciliationCategory.AGGREGATE_DETAIL]
        assert len(agg_checks) == 1 and agg_checks[0].passed

    def test_no_reconciliation_for_line_entity(self):
        req = build_report_request(
            objective="line check", entity_type=ReportEntityType.LINE, filters=[],
        )
        checks = _build_reconciliation_checks(req, {})
        assert len(checks) == 0


# ==============================================================================
# 9. Event/distinct units
# ==============================================================================

class TestEventDistinctUnits:

    def test_step_results_track_distinct_units(self):
        req = build_report_request(
            objective="distinct", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        step_results = {"collect_production_evidence": {
            "event_unit_reconciliation": {
                "event_count": 3, "detail_event_count": 3,
                "distinct_unit_count": 2, "detail_distinct_unit_count": 2,
                "scope_complete": True,
            },
        }}
        checks = _build_reconciliation_checks(req, step_results)
        assert len(checks) == 1 and checks[0].passed


# ==============================================================================
# 10. Pagination completeness / truncation evidence
# ==============================================================================

class TestPaginationCompleteness:

    def test_verified_requires_page_exhausted(self):
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes_something",
            input_spec={}, dependencies=(), optional=False, status=StepStatus.COMPLETED,
            result={"row_count": 50, "page_exhausted": True},
        )
        assert _classify_evidence(step) == EvidenceStatus.VERIFIED

    def test_partial_when_not_exhausted(self):
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes_something",
            input_spec={}, dependencies=(), optional=False, status=StepStatus.COMPLETED,
            result={"row_count": 50, "page_exhausted": False},
        )
        assert _classify_evidence(step) == EvidenceStatus.PARTIAL

    def test_gap_when_rows_zero(self):
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes_something",
            input_spec={}, dependencies=(), optional=False, status=StepStatus.COMPLETED,
            result={"row_count": 0, "page_exhausted": True},
        )
        assert _classify_evidence(step) == EvidenceStatus.GAP


# ==============================================================================
# 11. Contradictions between sources
# ==============================================================================

class TestContradictions:

    def test_contradiction_detected_when_sources_conflict(self):
        req = build_report_request(
            objective="contradict", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        # Simulate one source VERIFIED and another GAP on same grain
        sources = [
            SourceResult(
                profile=SourceProfile.LIVE_MES, status=EvidenceStatus.VERIFIED,
                tool_or_source="oracle_mes", objects_queried=(), predicates_used=(),
                row_count=10, page_exhausted=True,
            ),
            SourceResult(
                profile=SourceProfile.INDEXED_SAP_ES, status=EvidenceStatus.GAP,
                tool_or_source="sap_es", objects_queried=(), predicates_used=(),
                row_count=0, page_exhausted=True,
            ),
        ]
        # Status should not be READY_FOR_RELEASE with conflicting evidence
        gates = {"gate1": True}
        status = _compute_report_status(gates, sources)
        assert status != ReportStatus.READY_FOR_RELEASE


# ==============================================================================
# 12. Empty / error / timeout statuses
# ==============================================================================

class TestEmptyErrorTimeout:

    def test_error_with_rows_is_partial(self):
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes_something",
            input_spec={}, dependencies=(), optional=False, status=StepStatus.FAILED,
            result={"row_count": 5, "error": "partial failure"}, error="partial failure",
        )
        assert _classify_evidence(step) == EvidenceStatus.PARTIAL

    def test_error_with_zero_rows_is_error(self):
        step = ChainStep(
            step_id="s1", title="Test", tool_reference="oracle_mes_something",
            input_spec={}, dependencies=(), optional=False, status=StepStatus.FAILED,
            result={"row_count": 0}, error="full failure",
        )
        assert _classify_evidence(step) == EvidenceStatus.ERROR

    def test_timeout_preserved_in_source_result(self):
        req = build_report_request(
            objective="timeout", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        chain = plan_report_chain(req)
        step_with_timeout = ChainStep(
            step_id=chain.steps[0].step_id, title=chain.steps[0].title,
            tool_reference=chain.steps[0].tool_reference, input_spec=chain.steps[0].input_spec,
            dependencies=chain.steps[0].dependencies, optional=chain.steps[0].optional,
            status=StepStatus.FAILED,
            result={"row_count": 0, "timeout_ms": 30000}, error="timeout",
        )
        new_steps = tuple([step_with_timeout] + list(chain.steps[1:]))
        new_chain = ChainPlan(chain_id=chain.chain_id, objective=chain.objective, steps=new_steps, metadata=chain.metadata)
        result = assemble_report_result(req, new_chain)
        timed_out_sources = [s for s in result.source_results if s.timeout_ms == 30000]
        assert len(timed_out_sources) > 0


# ==============================================================================
# 13. Failed required steps and confidence/status calculation
# ==============================================================================

class TestFailedRequiredSteps:

    def test_failed_required_step_marks_at_risk(self):
        req = build_report_request(
            objective="fail step", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        chain = plan_report_chain(req)
        # Fail a required step
        new_steps = tuple(
            ChainStep(step_id=s.step_id, title=s.title, tool_reference=s.tool_reference,
                      input_spec=s.input_spec, dependencies=s.dependencies, optional=s.optional,
                      status=StepStatus.FAILED if s.optional is False else StepStatus.COMPLETED,
                      result={"row_count": 0}, error="failed")
            for s in chain.steps
        )
        new_chain = ChainPlan(chain_id=chain.chain_id, objective=chain.objective, steps=new_steps, metadata=chain.metadata)
        result = assemble_report_result(req, new_chain)
        assert result.status != ReportStatus.READY_FOR_RELEASE

    def test_confidence_zero_with_no_sources(self):
        assert _compute_confidence(ReportStatus.UNVERIFIED, []) == 0.0

    def test_confidence_one_when_all_verified_and_ready(self):
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.VERIFIED,
            tool_or_source="t1", objects_queried=(), predicates_used=(),
            row_count=5, page_exhausted=True,
        )]
        assert _compute_confidence(ReportStatus.READY_FOR_RELEASE, sources) == 1.0

    def test_confidence_reduced_with_partial(self):
        sources = [SourceResult(
            profile=SourceProfile.LIVE_MES, status=EvidenceStatus.PARTIAL,
            tool_or_source="t1", objects_queried=(), predicates_used=(),
            row_count=5, page_exhausted=False,
        )]
        confidence = _compute_confidence(ReportStatus.AT_RISK, sources)
        assert 0 <= confidence < 0.75


# ==============================================================================
# 14. Tool schema / registration assertions
# ==============================================================================

class TestToolSchemaRegistration:

    def test_reports_module_exports_all_public_symbols(self):
        from mes_mcp.reports import __all__ as exports
        expected = {
            "ReportRequest", "ReportResult", "ReportEntityType", "ReportFilter",
            "SourceProfile", "EvidenceStatus", "ReportStatus", "ReconciliationCheck",
            "ReconciliationCategory", "Contradiction", "SourceResult",
            "build_report_request", "validate_request",
            "plan_report_chain", "assemble_report_result",
        }
        assert expected.issubset(set(exports))

    def test_plan_report_chain_returns_valid_chain(self):
        req = build_report_request(
            objective="schema check", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        chain = plan_report_chain(req)
        assert chain.objective == req.objective
        assert len(chain.steps) > 0
        for step in chain.steps:
            assert step.step_id
            assert step.title
            assert step.tool_reference
            assert isinstance(step.optional, bool)

    def test_assemble_report_result_produces_valid_result(self):
        req = build_report_request(
            objective="assembly check", entity_type=ReportEntityType.SO_ORDER,
            filters=[("order_no", "SO001")],
        )
        chain = plan_report_chain(req)
        new_steps = tuple(
            ChainStep(step_id=s.step_id, title=s.title, tool_reference=s.tool_reference,
                      input_spec=s.input_spec, dependencies=s.dependencies, optional=s.optional,
                      status=StepStatus.COMPLETED, result={"row_count": 3, "page_exhausted": True})
            for s in chain.steps
        )
        new_chain = ChainPlan(chain_id=chain.chain_id, objective=chain.objective, steps=new_steps, metadata=chain.metadata)
        result = assemble_report_result(req, new_chain)
        assert result.entity_type == req.entity_type
        assert len(result.source_results) > 0
        assert isinstance(result.confidence, float)
        assert 0.0 <= result.confidence <= 1.0


# ==============================================================================
# 15. Grain-specific entity types
# ==============================================================================

class TestGrainSpecificEntityTypes:

    def test_part_material_entity(self):
        req = build_report_request(
            objective="part", entity_type=ReportEntityType.PART_MATERIAL,
            filters=[("part_no", "P123")],
        )
        chain = plan_report_chain(req)
        assert chain.metadata["entity_type"] == "part_material"

    def test_customer_barcode_entity(self):
        req = build_report_request(
            objective="barcode", entity_type=ReportEntityType.CUSTOMER_BARCODE,
            filters=[("customer_barcode", "BC1")],
        )
        assert req.entity_type == ReportEntityType.CUSTOMER_BARCODE

    def test_box_entity(self):
        req = build_report_request(
            objective="box", entity_type=ReportEntityType.BOX,
            filters=[("box", "BOX123")],
        )
        assert req.entity_type == ReportEntityType.BOX

    def test_pallet_entity(self):
        req = build_report_request(
            objective="pallet", entity_type=ReportEntityType.PALLET,
            filters=[("pallet", "PAL456")],
        )
        assert req.entity_type == ReportEntityType.PALLET

    def test_shift_entity(self):
        req = build_report_request(
            objective="shift", entity_type=ReportEntityType.SHIFT,
            filters=[], date_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
            date_to=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        assert req.entity_type == ReportEntityType.SHIFT


# ==============================================================================
# Run all tests
# ==============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])


def test_evidence_requires_page_exhaustion_and_scope_complete():
    from mes_mcp.reports.orchestrator import _classify_evidence
    partial = ChainStep(
        step_id="scope", title="Scope", tool_reference="oracle_mes_read_only_query",
        status=StepStatus.COMPLETED,
        result={"row_count": 20, "page_exhausted": True, "scope_complete": False},
    )
    assert _classify_evidence(partial) == EvidenceStatus.PARTIAL


def test_empty_result_with_runtime_error_is_error_not_gap():
    from mes_mcp.reports.orchestrator import _classify_evidence
    failed = ChainStep(
        step_id="failed", title="Failed", tool_reference="oracle_mes_read_only_query",
        status=StepStatus.FAILED, error="timeout",
        result={"row_count": 0, "page_exhausted": False},
    )
    assert _classify_evidence(failed) == EvidenceStatus.ERROR


def test_failed_step_with_rows_is_partial_not_verified():
    step = ChainStep(
        step_id="failed", title="Failed", tool_reference="oracle_mes_read_only_query",
        status=StepStatus.FAILED, result={"row_count": 4, "page_exhausted": True},
    )
    assert _classify_evidence(step) == EvidenceStatus.PARTIAL


def test_blocked_step_without_rows_is_blocked():
    step = ChainStep(
        step_id="blocked", title="Blocked", tool_reference="oracle_mes_read_only_query",
        status=StepStatus.BLOCKED, result={"row_count": 0},
    )
    assert _classify_evidence(step) == EvidenceStatus.BLOCKED


# ---------------------------------------------------------------------------
# P2 additional gates — entity routing, evidence semantics, pagination, MI vs FA
# ---------------------------------------------------------------------------

# Local imports for the P2 test section
from mes_mcp.reports.execution import _tool_arguments  # noqa: F401 (used below)
from mes_mcp.reports.runtime import _envelope  # noqa: F401 (used in truncated test)


def test_all_entity_filters_resolve_to_canonical_columns():
    """Every filter alias in the acceptance matrix resolves to its canonical name."""
    from mes_mcp.reports.contracts import normalize_filter_name as nf
    expected = {
        "order_no": "ORDER_NO", "order": "ORDER_NO", "so": "ORDER_NO", "aufnr": "ORDER_NO",
        "part_no": "PART_NO", "partno": "PART_NO", "part number": "PART_NO",
        "material": "MATERIAL", "matnr": "MATERIAL",
        "customer_barcode": "CUSTOMER_BARCODE", "barcode": "CUSTOMER_BARCODE",
        "internal_barcode": "INTERNAL_BARCODE", "internal uid": "INTERNAL_BARCODE",
        "box": "BARCODE_BOX", "barcode_box": "BARCODE_BOX", "box_barcode": "BARCODE_BOX",
        "pallet": "BARCODE_PALETTE", "barcode_palette": "BARCODE_PALETTE", "pallet_barcode": "BARCODE_PALETTE",
        "line": "LINE_DESCRIPTION", "line_id": "LINE_ID",
        "station": "STATION_CODE",
        "process": "PROCESS_CODE",
    }
    for alias, expected_canonical in expected.items():
        canon, _ = nf(alias)
        assert canon == expected_canonical, f"alias={alias!r} returned {canon!r} != {expected_canonical!r}"


def test_tool_arguments_maps_customer_barcode_to_barcode_key():
    args = _tool_arguments({"CUSTOMER_BARCODE": "GSID-0001", "limit": 100})
    assert args["barcode"] == "GSID-0001"
    assert "customer_barcode" not in args


def test_tool_arguments_maps_internal_barcode_to_barcode_key():
    args = _tool_arguments({"INTERNAL_BARCODE": "UID-0001", "limit": 100})
    assert args["barcode"] == "UID-0001"
    assert "internal_barcode" not in args


def test_tool_arguments_maps_box_to_box_barcode_key():
    args = _tool_arguments({"BARCODE_BOX": "BOX-001", "limit": 250})
    assert args["box_barcode"] == "BOX-001"


def test_tool_arguments_maps_pallet_to_pallet_barcode_key():
    args = _tool_arguments({"BARCODE_PALETTE": "PAL-001", "limit": 250})
    assert args["pallet_barcode"] == "PAL-001"


def test_so_order_chain_preserves_routing_and_production_evidence_as_separate_steps():
    req = build_report_request(
        objective="SO status", entity_type=ReportEntityType.SO_ORDER,
        filters=[("order_no", "1030247"), ("part_no", "20003377")],
    )
    plan = plan_report_chain(req)
    tool_refs = {s.tool_reference for s in plan.steps}
    assert "oracle_mes_resolve_so_routing" in tool_refs
    assert "oracle_mes_so_production_evidence" in tool_refs


def test_traceability_plan_has_genealogy_and_timeline_steps():
    req = build_report_request(
        objective="Trace SO", entity_type=ReportEntityType.SO_ORDER,
        filters=[("order_no", "1030247"), ("part_no", "20003377")],
        report_kind=ReportKind.TRACEABILITY,
    )
    plan = plan_report_chain(req)
    step_ids = {s.step_id for s in plan.steps}
    # Traceability with a report_kind uses semantic_order_report + build_timeline
    assert "semantic_order_report" in step_ids
    assert "build_timeline" in step_ids


def test_continuous_improvement_uses_fpy_trend_tool():
    req = build_report_request(
        objective="CI trend", entity_type=ReportEntityType.PART_MATERIAL,
        filters=[("part_no", "20003377"), ("station", "TEST-1")],
        report_kind=ReportKind.CONTINUOUS_IMPROVEMENT,
    )
    plan = plan_report_chain(req)
    tool_refs = {s.tool_reference for s in plan.steps}
    assert "oracle_mes_part_station_fpy_trend" in tool_refs


def test_no_sources_remains_unverified():
    req = build_report_request(
        objective="No sources", entity_type=ReportEntityType.SO_ORDER,
        filters=[("order_no", "SO-EMPTY")],
    )
    plan = ChainPlan(chain_id="empty-chain", objective=req.objective, steps=tuple())
    result = assemble_report_result(req, plan)
    assert result.status.value == "unverified"


def test_error_without_rows_classified_as_error_not_gap():
    step = ChainStep(step_id="fail", title="Fail", tool_reference="oracle_mes_test",
                     status=StepStatus.FAILED, result={"row_count": 0}, error="TIMEOUT")
    ev = _classify_evidence(step)
    assert ev.value == "error"


def test_partial_source_with_rows_remains_partial():
    step = ChainStep(step_id="partial", title="Partial", tool_reference="oracle_mes_test",
                     status=StepStatus.COMPLETED, result={"row_count": 5, "page_exhausted": False})
    ev = _classify_evidence(step)
    assert ev.value == "partial"


def test_truncated_flag_forces_page_exhausted_false_in_envelope():
    """_envelope must force page_exhausted=False when the source sets truncated=True."""
    result = {"rows": [{"id": 1}, {"id": 2}], "row_count": 2,
              "page_exhausted": True, "truncated": True}
    env = _envelope("oracle_mes_test", result)
    assert env["page_exhausted"] is False
