from __future__ import annotations
import pytest
from mes_mcp.reports.agents import AGENT_REGISTRY, get_agent_contract, validate_agent_tool_access
from mes_mcp.reports.contracts import SourceProfile


def test_registry_has_expected_specialist_roles():
    expected = {"mes_orchestrator", "mes_reporting", "production_order", "genealogy_traceability",
        "routing_timeline", "quality_fpy", "material_readiness", "line_control",
        "indexed_sap_es", "general_sap_ref", "schema_learning", "knowledge_learning",
        "engineering_validation"}
    assert expected.issubset(AGENT_REGISTRY)


def test_all_agent_contracts_are_bounded_and_typed():
    for agent_id, contract in AGENT_REGISTRY.items():
        assert contract.agent_id == agent_id
        assert contract.max_steps > 0 and contract.max_pages_per_source > 0
        assert contract.required_output_fields


def test_es_specialist_cannot_access_live_mes_or_s4():
    assert validate_agent_tool_access("indexed_sap_es", SourceProfile.INDEXED_SAP_ES, "sap_query_mined_data")
    assert not validate_agent_tool_access("indexed_sap_es", SourceProfile.LIVE_MES, "oracle_mes_read_only_query")
    assert not validate_agent_tool_access("indexed_sap_es", SourceProfile.LIVE_S4, "sap_query_mined_data")


def test_mes_domain_agent_cannot_access_indexed_sap_rows():
    assert validate_agent_tool_access("production_order", SourceProfile.LIVE_MES, "oracle_mes_so_report")
    assert not validate_agent_tool_access("production_order", SourceProfile.INDEXED_SAP_ES, "sap_query_mined_data")


def test_orchestrator_can_coordinate_only_approved_sources():
    assert validate_agent_tool_access("mes_orchestrator", SourceProfile.LIVE_MES, "oracle_mes_read_only_query")
    assert validate_agent_tool_access("mes_orchestrator", SourceProfile.INDEXED_SAP_ES, "sap_query_mined_data")
    assert validate_agent_tool_access("mes_orchestrator", SourceProfile.GENERAL_SAP_REF, "sap_knowledge_search")
    assert not validate_agent_tool_access("mes_orchestrator", SourceProfile.LIVE_S4, "sap_live_api")


def test_tool_name_must_match_source_profile():
    assert not validate_agent_tool_access("indexed_sap_es", SourceProfile.INDEXED_SAP_ES, "sap_knowledge_search")
    assert not validate_agent_tool_access("general_sap_ref", SourceProfile.GENERAL_SAP_REF, "sap_query_mined_data")


def test_unknown_agent_fails_closed():
    with pytest.raises(KeyError, match="Unknown MES/MOM agent"):
        get_agent_contract("not_registered")


def test_agent_allowed_tool_patterns_are_enforced():
    assert not validate_agent_tool_access(
        "production_order", SourceProfile.LIVE_MES, "sap_query_mined_data"
    )
    assert not validate_agent_tool_access(
        "indexed_sap_es", SourceProfile.INDEXED_SAP_ES, "sap_material_stock"
    )


def test_live_s4_is_denied_even_if_source_is_requested():
    for agent_id in AGENT_REGISTRY:
        assert not validate_agent_tool_access(agent_id, SourceProfile.LIVE_S4, "sap_live_api")


def test_evidence_status_distinguishes_not_found_and_error():
    from mes_mcp.reports.contracts import EvidenceStatus
    assert EvidenceStatus.NOT_FOUND.value == "not_found"
    assert EvidenceStatus.GAP is EvidenceStatus.NOT_FOUND
    assert EvidenceStatus.ERROR.value == "error"


def test_report_planning_enforces_coordinator_agent_contract():
    from mes_mcp.reports.contracts import ReportEntityType, build_report_request
    from mes_mcp.reports.orchestrator import plan_report_chain
    request = build_report_request("SO report", ReportEntityType.SO_ORDER, [("order_no", "123456")])
    chain = plan_report_chain(request)
    assert chain.steps
    assert all(step.tool_reference for step in chain.steps)


def test_domain_agents_can_use_curated_sap_reference_without_sap_live_access():
    for agent_id in ("production_order", "genealogy_traceability", "routing_timeline", "quality_fpy"):
        assert validate_agent_tool_access(
            agent_id, SourceProfile.GENERAL_SAP_REF, "sap_knowledge_search"
        )
        assert not validate_agent_tool_access(
            agent_id, SourceProfile.LIVE_S4, "sap_live_api"
        )


def test_unknown_source_profile_fails_closed():
    assert not validate_agent_tool_access(
        "mes_orchestrator", SourceProfile.UNCLASSIFIED, "unknown_tool"
    )


def test_live_s4_agent_access_is_exact_tool_and_coordinator_only():
    from mes_mcp.reports.agents import validate_agent_tool_access
    from mes_mcp.reports.contracts import SourceProfile

    assert validate_agent_tool_access("mes_orchestrator", SourceProfile.LIVE_S4, "sap_order_component_requirements")
    assert not validate_agent_tool_access("production_order", SourceProfile.LIVE_S4, "sap_order_component_requirements")
    assert not validate_agent_tool_access("mes_orchestrator", SourceProfile.LIVE_S4, "sap_query")
    assert not validate_agent_tool_access("mes_orchestrator", SourceProfile.LIVE_S4, "oracle_mes_read_only_query")
