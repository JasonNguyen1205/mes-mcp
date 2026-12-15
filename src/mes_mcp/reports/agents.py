"""Declarative logical-agent contracts and least-privilege source/tool policy.

This code registry does not claim each role is deployed as an autonomous process.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

from .contracts import SourceProfile


@dataclass(frozen=True, slots=True)
class AgentContract:
    agent_id: str
    purpose: str
    supported_intents: tuple[str, ...]
    allowed_sources: frozenset[SourceProfile]
    allowed_tools: tuple[str, ...]
    required_output_fields: tuple[str, ...] = (
        "status", "scope", "evidence", "provenance", "completeness", "uncertainties",
    )
    max_steps: int = 12
    max_pages_per_source: int = 100


_MES = frozenset({SourceProfile.LIVE_MES})
_MES_REF = frozenset({SourceProfile.LIVE_MES, SourceProfile.GENERAL_SAP_REF})
_ES = frozenset({SourceProfile.INDEXED_SAP_ES, SourceProfile.GENERAL_SAP_REF})
_REF = frozenset({SourceProfile.GENERAL_SAP_REF})
_COORDINATOR = frozenset({
    SourceProfile.LIVE_MES, SourceProfile.INDEXED_SAP_ES, SourceProfile.GENERAL_SAP_REF,
    SourceProfile.LIVE_S4,
})

# Exact fixed-purpose S/4 tools approved for explicit, bounded SO report opt-in.
_LIVE_S4_REPORT_TOOLS = frozenset({"sap_order_component_requirements"})

AGENT_REGISTRY = MappingProxyType({
    "mes_orchestrator": AgentContract(
        "mes_orchestrator", "Resolve intent, plan evidence, route specialists and reconcile results.",
        ("all_supported_reports",), _COORDINATOR,
        ("oracle_mes_*", "sap_query_mined_data", "ppds_history_analytics", "sap_knowledge_search", "sap_order_component_requirements"),
        max_steps=24, max_pages_per_source=200,
    ),
    "mes_reporting": AgentContract(
        "mes_reporting", "Interpret report scope and enforce common report/evidence contracts.",
        ("all_supported_reports",), _COORDINATOR,
        ("oracle_mes_*", "sap_query_mined_data", "sap_knowledge_search"),
        max_steps=24, max_pages_per_source=200,
    ),
    "production_order": AgentContract(
        "production_order", "Resolve canonical MES order identity and order-scoped evidence.",
        ("so_order", "part_material"), _MES_REF, ("oracle_mes_*", "sap_knowledge_search"),
    ),
    "genealogy_traceability": AgentContract(
        "genealogy_traceability", "Resolve verified serial, order, material and packaging genealogy.",
        ("serial", "customer_barcode", "internal_barcode", "box", "pallet"), _MES_REF, ("oracle_mes_*", "sap_knowledge_search"),
    ),
    "routing_timeline": AgentContract(
        "routing_timeline", "Compare planned routing with observed station execution and timeline.",
        ("routing", "station_process", "production_timeline"), _MES_REF, ("oracle_mes_*", "sap_knowledge_search"),
    ),
    "quality_fpy": AgentContract(
        "quality_fpy", "Analyze station-scoped test, quality, rework and yield evidence.",
        ("quality", "fpy", "rework", "wip"), _MES_REF, ("oracle_mes_*", "sap_knowledge_search"),
    ),
    "material_readiness": AgentContract(
        "material_readiness", "Reconcile MES demand context with indexed SAP supply evidence.",
        ("material_readiness", "material", "so_order"), _COORDINATOR,
        ("oracle_mes_*", "sap_query_mined_data", "sap_knowledge_search"),
        max_steps=16, max_pages_per_source=200,
    ),
    "line_control": AgentContract(
        "line_control", "Report line state, station events and fulfillment evidence.",
        ("line", "station_process", "shift"), _MES, ("oracle_mes_*",),
    ),
    "indexed_sap_es": AgentContract(
        "indexed_sap_es", "Mine only already-indexed SAP Elasticsearch documents.",
        ("sap_object_mining", "material", "procurement", "production_order"), _ES,
        ("sap_query_mined_data", "sap_knowledge_search"),
        max_steps=12, max_pages_per_source=200,
    ),
    "general_sap_ref": AgentContract(
        "general_sap_ref", "Explain SAP standard semantics using curated and authoritative references.",
        ("sap_semantics", "business_process_reference"), _REF,
        ("sap_knowledge_search", "documentation_search"),
    ),
    "schema_learning": AgentContract(
        "schema_learning", "Maintain verified schema and relationship knowledge without granting row access.",
        ("schema_discovery", "data_lineage"), _REF,
        ("documentation_search", "schema_reference_search"),
    ),
    "knowledge_learning": AgentContract(
        "knowledge_learning", "Capture, validate, approve and promote reusable evidence-backed rules.",
        ("knowledge_capture", "knowledge_validation", "knowledge_promotion"), _REF,
        ("knowledge_read", "knowledge_write_approved"),
    ),
    "engineering_validation": AgentContract(
        "engineering_validation", "Validate code, tests, policies and implementation artifacts.",
        ("implementation", "testing", "code_review"), frozenset(),
        ("repository_read", "repository_test"),
    ),
})


def get_agent_contract(agent_id: str) -> AgentContract:
    """Return a registered contract or fail closed for unknown agents."""
    try:
        return AGENT_REGISTRY[agent_id]
    except KeyError as exc:
        raise KeyError(f"Unknown MES/MOM agent: {agent_id}") from exc


def validate_agent_tool_access(
    agent_id: str, source_profile: SourceProfile, tool_reference: str,
) -> bool:
    """Fail closed when source profile or concrete tool is outside agent scope."""
    if source_profile == SourceProfile.UNCLASSIFIED:
        return False
    contract = get_agent_contract(agent_id)
    if source_profile not in contract.allowed_sources:
        return False
    tool = tool_reference.strip()
    profile_tool_ok = False
    if source_profile == SourceProfile.LIVE_S4:
        profile_tool_ok = agent_id == "mes_orchestrator" and tool in _LIVE_S4_REPORT_TOOLS
    elif source_profile == SourceProfile.LIVE_MES:
        profile_tool_ok = tool.startswith("oracle_mes_") or tool.startswith("mes-mcp__oracle_mes_")
    elif source_profile == SourceProfile.INDEXED_SAP_ES:
        profile_tool_ok = tool in {
            "sap_query_mined_data", "mes-mcp__sap_query_mined_data",
            "ppds_history_analytics", "mes-mcp__ppds_history_analytics",
        }
    elif source_profile == SourceProfile.GENERAL_SAP_REF:
        profile_tool_ok = tool in {
            "sap_knowledge_search", "mes-mcp__sap_knowledge_search",
            "documentation_search", "schema_reference_search",
            "knowledge_read", "knowledge_write_approved",
        }
    if not profile_tool_ok:
        return False
    return any(
        tool == pattern or (
            pattern.endswith("_*") and tool.startswith(pattern[:-1])
        )
        for pattern in contract.allowed_tools
    )
