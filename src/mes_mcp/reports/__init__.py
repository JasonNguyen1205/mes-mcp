"""Source-neutral report contracts and orchestration.

Public API — import from this package directly:

    from mes_mcp.reports import (
        ReportRequest, ReportResult, build_report_request,
        validate_request, SourceProfile, EvidenceStatus,
        ReportEntityType, ReportFilter, ReportStatus,
    )
"""

from .contracts import (
    ReportRequest,
    ReportResult,
    ReportEntityType,
    ReportKind,
    ReportFilter,
    SourcePolicyRule,
    RequestedMetric,
    SourceProfile,
    EvidenceStatus,
    ReportStatus,
    ReconciliationCategory,
    ReconciliationCheck,
    Contradiction,
    SourceResult,
    build_report_request,
    validate_request,
)
from .orchestrator import (
    plan_report_chain,
    assemble_report_result,
)

__all__ = [
    "ReportRequest",
    "ReportResult",
    "ReportEntityType",
    "ReportKind",
    "ReportFilter",
    "SourcePolicyRule",
    "RequestedMetric",
    "SourceProfile",
    "EvidenceStatus",
    "ReportStatus",
    "ReconciliationCategory",
    "ReconciliationCheck",
    "Contradiction",
    "SourceResult",
    "build_report_request",
    "validate_request",
    "plan_report_chain",
    "assemble_report_result",
]

from .agents import AGENT_REGISTRY, AgentContract, get_agent_contract, validate_agent_tool_access
__all__ += ["AGENT_REGISTRY", "AgentContract", "get_agent_contract", "validate_agent_tool_access"]

from .execution import execute_report_chain
__all__ += ["execute_report_chain"]
