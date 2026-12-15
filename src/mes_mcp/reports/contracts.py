"""Source-neutral typed report request/result contracts.

Elevates MES/MOM agent reporting from prompt-only rules into shared, tested
types and deterministic orchestration workflows.  Supports arbitrary requested
report scopes (SO/order, Part No/material, customer/internal barcode, box,
pallet, line, station/process, date/time, shift, contract, status and
combinations) with source-specific permissions and evidence-grade reporting.

Design decisions
----------------
* Request types are entity-agnostic: any combination of filters is valid.
  The orchestrator resolves them to concrete tool calls per source profile.
* Result types carry complete provenance, page completeness, contradictions,
  freshness, and reconciliation metadata — never rely on prompt text for these.
* Source profiles remain distinct (live MES MCP, indexed SAP ES, general SAP
  reference, live S4). Live S4 is disabled by default and requires explicit
  per-report opt-in with a fixed-purpose allowlisted reader.
* No duplicate graph/registry/tool surfaces: the orchestrator reuses
  ``ChainPlan`` / ``ChainStep`` from ``src/mes_mcp/orchestrator.py`` and
  ``SourceScope`` from ``src/mes_mcp/mining/contracts.py`` for provenance;
  evidence types from ``src/mes_mcp/models/evidence.py``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Source profiles — distinct identity boundaries
# ---------------------------------------------------------------------------


class SourceProfile(Enum):
    """Immutable identity for each evidence source category."""

    LIVE_MES = "live_mes"        # oracle_mes_read_only_query (Oracle TRACE/LINECONTROL)
    INDEXED_SAP_ES = "indexed_sap_es"  # Elasticsearch mining of SAPSR3 data
    GENERAL_SAP_REF = "general_sap_ref"  # RAG / documentation / knowledge search
    LIVE_S4 = "live_s4"          # SAPSR3 @S4 via unified MES read-only query path
    UNCLASSIFIED = "unclassified"


SOURCE_PROFILE_DENY_LIVE_S4_IN_DEFAULT = True


# ---------------------------------------------------------------------------
# Request model
# ---------------------------------------------------------------------------


class ReportKind(str, Enum):
    """Governed MES/MOM report families, including indexed PPDS history."""

    TRACEABILITY = "traceability"
    PRODUCTION_ORDER = "production_order"
    PRODUCTION_HEALTH = "production_health"
    EFFICIENCY_OEE = "efficiency_oee"
    TECHNICAL_PROCESS = "technical_process"
    CONTINUOUS_IMPROVEMENT = "continuous_improvement"
    PPDS_HISTORY = "ppds_history"


class ReportEntityType(Enum):
    """Entity type the request targets."""
    SO_ORDER = "so_order"
    PART_MATERIAL = "part_material"
    CUSTOMER_BARCODE = "customer_barcode"
    INTERNAL_BARCODE = "internal_barcode"
    BOX = "box"
    PALLET = "pallet"
    LINE = "line"
    STATION_PROCESS = "station_process"
    SHIFT = "shift"


@dataclass(frozen=True, slots=True)
class ReportFilter:
    """One filter applied across all sources."""

    name: str
    value: str
    grain: ReportEntityType | None = None


@dataclass(frozen=True, slots=True)
class SourcePolicyRule:
    """Permissions for one source profile in a given report scope."""

    profile: SourceProfile
    allowed: bool
    reason: str


@dataclass(frozen=True, slots=True)
class RequestedMetric:
    """One metric the caller wants included in the result."""

    name: str
    grain: ReportEntityType


@dataclass(frozen=True, slots=True)
class ReportRequest:
    """Source-neutral typed report request that the orchestrator executes."""

    objective: str
    entity_type: ReportEntityType
    filters: tuple[ReportFilter, ...] = ()
    report_kind: ReportKind | None = None

    id: str = ""
    requested_grain: dict[str, ReportEntityType] = field(default_factory=dict)
    metrics: tuple[RequestedMetric, ...] = ()

    date_from: datetime | None = None
    date_to: datetime | None = None
    shift: str | None = None
    live_s4_enabled: bool = False

    _source_policy: tuple[SourcePolicyRule, ...] = ()

    def __post_init__(self) -> None:
        if not self.id:
            object.__setattr__(self, "id", uuid.uuid4().hex[:16])

    @property
    def source_policy(self) -> tuple[SourcePolicyRule, ...]:
        if self._source_policy:
            return self._source_policy
        base = SourcePolicyRule(SourceProfile.LIVE_MES, True, "approved_mcp_tool")
        es_rule = SourcePolicyRule(SourceProfile.INDEXED_SAP_ES, True, "approved_es_query")
        ref_rule = SourcePolicyRule(SourceProfile.GENERAL_SAP_REF, True, "rag_knowledge")
        s4_rule = SourcePolicyRule(
            SourceProfile.LIVE_S4,
            self.live_s4_enabled,
            "explicit_user_authorized_read_only" if self.live_s4_enabled else "disabled_by_default",
        )
        unknown_rule = SourcePolicyRule(SourceProfile.UNCLASSIFIED, False, "fail_closed_unknown_source")
        return (base, es_rule, ref_rule, s4_rule, unknown_rule)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "objective": self.objective,
            "entity_type": self.entity_type.value,
            "report_kind": self.report_kind.value if self.report_kind else None,
            "filters": [
                {"name": f.name, "value": f.value}
                if isinstance(f, ReportFilter) else {"name": f[0], "value": f[1]}
                for f in self.filters
            ],
            "date_from": self.date_from.isoformat() if self.date_from else None,
            "date_to": self.date_to.isoformat() if self.date_to else None,
            "shift": self.shift,
            "live_s4_enabled": self.live_s4_enabled,
            "source_policy_count": len(self.source_policy),
        }


# ---------------------------------------------------------------------------
# Result model — deterministic contract output
# ---------------------------------------------------------------------------


class EvidenceStatus(Enum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    NOT_FOUND = "not_found"
    GAP = "not_found"  # Backward-compatible alias for scoped NOT_FOUND.
    UNVERIFIED = "unverified"
    BLOCKED = "blocked"
    ERROR = "error"


class ReportStatus(Enum):
    COMPLETE = "complete"  # requested report scope is evidence-complete; not a production release decision
    READY_FOR_RELEASE = "ready_for_release"  # reserved for fully reconciled Material Readiness decisions
    AT_RISK = "at_risk"
    SHORTAGE = "shortage"
    UNVERIFIED = "unverified"
    INCOMPLETE = "incomplete"


class ReconciliationCategory(Enum):
    AGGREGATE_DETAIL = "aggregate_detail"
    PCS_VS_BOXES_PALLETS = "pcs_vs_boxes_pallets"
    EVENT_COUNT_VS_DISTINCT_UNITS = "event_count_vs_distinct_units"
    FULL_BARCODE_PRESERVATION = "full_barcode_preservation"


@dataclass(frozen=True, slots=True)
class SourceResult:
    """Evidence for one source profile within a report result."""

    profile: SourceProfile
    status: EvidenceStatus
    tool_or_source: str
    objects_queried: tuple[str, ...]
    predicates_used: tuple[str, ...]
    row_count: int
    observed_at: datetime | None = None
    page_exhausted: bool = False
    timeout_ms: int | None = None
    error: str | None = None
    verified_columns: tuple[str, ...] = ()
    freshness_seconds: float | None = None
    reported_total_count: int | None = None
    scope_complete: bool | None = None
    page_count: int | None = None
    cursor_present: bool | None = None
    freshness_class: str | None = None
    source_snapshot_at: datetime | None = None
    reported_total_relation: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile.value,
            "status": self.status.value,
            "tool_or_source": self.tool_or_source,
            "objects_queried": list(self.objects_queried),
            "predicates_used": list(self.predicates_used),
            "verified_columns": list(self.verified_columns),
            "row_count": self.row_count,
            "reported_total_count": self.reported_total_count,
            "reported_total_relation": self.reported_total_relation,
            "page_exhausted": self.page_exhausted,
            "scope_complete": self.scope_complete,
            "page_count": self.page_count,
            "cursor_present": self.cursor_present,
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
            "source_snapshot_at": self.source_snapshot_at.isoformat() if self.source_snapshot_at else None,
            "freshness_seconds": self.freshness_seconds,
            "freshness_class": self.freshness_class,
            "timeout_ms": self.timeout_ms,
            "error": self.error,
        }


@dataclass(frozen=True, slots=True)
class ReconciliationCheck:
    """One reconciliation invariant result."""

    category: ReconciliationCategory
    passed: bool
    detail: str
    aggregate_value: float | int | None = None
    detail_sum: float | int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "category": self.category.value,
            "passed": self.passed,
            "detail": self.detail,
            "aggregate_value": self.aggregate_value,
            "detail_sum": self.detail_sum,
        }


@dataclass(frozen=True, slots=True)
class Contradiction:
    """One detected contradiction across sources."""

    description: str
    conflicting_sources: tuple[str, ...]
    resolution: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "conflicting_sources": list(self.conflicting_sources),
            "resolution": self.resolution,
        }


@dataclass(frozen=True, slots=True)
class ReportResult:
    """Source-neutral typed report result — the deterministic contract output."""

    request_id: str
    entity_type: ReportEntityType
    filters_applied: tuple[ReportFilter, ...]
    status: ReportStatus = ReportStatus.UNVERIFIED
    confidence: float = 0.0
    evidence_gates: dict[str, bool] = field(default_factory=dict)

    source_results: tuple[SourceResult, ...] = ()
    provenance_chain: tuple[str, ...] = ()
    reconciliation_checks: tuple[ReconciliationCheck, ...] = ()
    contradictions: tuple[Contradiction, ...] = ()

    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)
    metrics_produced: tuple[dict[str, Any], ...] = ()

    @property
    def all_sources_verified(self) -> bool:
        """True when every non-blocked source shows VERIFIED and at least one non-blocked/non-gap source exists.

        Empty query results are NOT proof of zero activity — they're scoped gaps, not blockers.
        However, if *all* sources are blocked or gap, there is nothing that actually verified anything,
        so the report cannot be considered fully verified.
        """
        if not self.source_results:
            return False
        has_verified = False
        for sr in self.source_results:
            if sr.status == EvidenceStatus.BLOCKED:
                continue
            if sr.status == EvidenceStatus.GAP:
                continue
            if sr.status != EvidenceStatus.VERIFIED:
                return False
            has_verified = True
        # Must have at least one non-blocked, non-gap source that actually verified
        return has_verified

    def as_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "entity_type": self.entity_type.value,
            "filters_applied": [
                {"name": item.name, "value": item.value,
                 "grain": item.grain.value if item.grain else None}
                for item in self.filters_applied
            ],
            "status": self.status.value,
            "confidence": self.confidence,
            "evidence_gates": dict(self.evidence_gates),
            "source_results": [item.as_dict() for item in self.source_results],
            "provenance_chain": list(self.provenance_chain),
            "reconciliation_checks": [item.as_dict() for item in self.reconciliation_checks],
            "reconciliation_passed": (
                all(item.passed for item in self.reconciliation_checks)
                if self.reconciliation_checks else None
            ),
            "contradictions": [item.as_dict() for item in self.contradictions],
            "generated_at": self.generated_at.isoformat(),
            "metadata": dict(self.metadata),
            "metrics_produced": list(self.metrics_produced),
            "all_sources_verified": self.all_sources_verified,
        }


# ---------------------------------------------------------------------------
# Request builder helpers — deterministic factory
# ---------------------------------------------------------------------------


def build_report_request(
    objective: str,
    entity_type: ReportEntityType | str,
    filters: list[tuple[str, str]],
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    shift: str | None = None,
    report_kind: ReportKind | str | None = None,
    live_s4_enabled: bool = False,
) -> ReportRequest:
    """Deterministic factory for ReportRequest.

    Accepts arbitrary filter names (order_no, part_no, barcode, box, pallet, line,
    station, contract, status, etc.) and carries every supplied filter into verified
    tool arguments — never stores them in metadata or silently drops them.
    """
    if isinstance(entity_type, str):
        entity_type = ReportEntityType(entity_type)
    if isinstance(report_kind, str):
        report_kind = ReportKind(report_kind)
    filter_objs = tuple(ReportFilter(name=name, value=value) for name, value in filters)
    return ReportRequest(
        objective=objective,
        entity_type=entity_type,
        filters=filter_objs,
        report_kind=report_kind,
        date_from=date_from,
        date_to=date_to,
        shift=shift,
        live_s4_enabled=live_s4_enabled,
    )


# ---------------------------------------------------------------------------
# Invariant enforcement
# ---------------------------------------------------------------------------


def _enforce_contract_invariants(request: ReportRequest) -> list[str]:
    """Return list of invariant violations (empty = valid)."""
    violations: list[str] = []
    if any(rule.profile == SourceProfile.LIVE_S4 and rule.allowed for rule in request._source_policy) and not request.live_s4_enabled:
        violations.append("An injected LIVE_S4 source policy requires the explicit live_s4_enabled opt-in")
    if request.live_s4_enabled:
        if request.report_kind not in (ReportKind.PRODUCTION_ORDER, ReportKind.TECHNICAL_PROCESS):
            violations.append("Live S4 opt-in is restricted to SO-scoped Production Order and Technical/Process reports")
        names = {normalize_filter_name(item.name)[0] for item in request.filters if isinstance(item, ReportFilter)}
        if "ORDER_NO" not in names:
            violations.append("Live S4 opt-in requires an exact order_no filter")
    if not isinstance(request.objective, str) or not request.objective.strip():
        violations.append("ReportRequest objective must be non-empty")
    for index, item in enumerate(request.filters):
        if isinstance(item, ReportFilter):
            name, value = item.name, item.value
        elif isinstance(item, (tuple, list)) and len(item) == 2:
            name, value = item
        else:
            violations.append(f"filter[{index}] must be a ReportFilter or a (name, value) pair")
            continue
        if not isinstance(name, str) or not name.strip():
            violations.append(f"filter[{index}] name must be non-empty")
        if not isinstance(value, str) or not value:
            violations.append(f"filter[{index}] value must be a non-empty string")
    if request.date_from and request.date_to and request.date_from > request.date_to:
        violations.append("date_from must be earlier than or equal to date_to")
    # Only SO_ORDER and PART_MATERIAL require at least one filter — other entity types
    # (LINE, SHIFT) are valid without filters for aggregate queries.
    if request.entity_type in (ReportEntityType.SHIFT, ReportEntityType.LINE):
        pass  # aggregate queries are valid with no filters
    elif not request.filters:
        violations.append(f"entity_type={request.entity_type.value} requires at least one filter")
    return violations


def validate_request(request: ReportRequest) -> bool:
    """Return True if the request satisfies all contract invariants."""
    return len(_enforce_contract_invariants(request)) == 0


# ---------------------------------------------------------------------------
# Filter normalization helpers
# ---------------------------------------------------------------------------

# Canonical mapping from user-facing filter names to canonical SQL predicate names.
# Every filter is carried into tool input_spec as a first-class parameter, never
# stored silently in metadata.

_FILTER_ALIASES: dict[str, str] = {
    "order_no": "ORDER_NO", "order": "ORDER_NO", "so": "ORDER_NO", "aufnr": "ORDER_NO",
    "part_no": "PART_NO", "partno": "PART_NO", "part number": "PART_NO",
    "material": "MATERIAL", "matnr": "MATERIAL",
    "customer_barcode": "CUSTOMER_BARCODE", "barcode": "CUSTOMER_BARCODE",
    "internal_barcode": "INTERNAL_BARCODE", "internal uid": "INTERNAL_BARCODE",
    "box": "BARCODE_BOX", "barcode_box": "BARCODE_BOX", "box_barcode": "BARCODE_BOX",
    "pallet": "BARCODE_PALETTE", "barcode_palette": "BARCODE_PALETTE",
    "pallet_barcode": "BARCODE_PALETTE",
    "line": "LINE_DESCRIPTION", "line_id": "LINE_ID", "order_id": "LINECONTROL_ORDER_ID",
    "station": "STATION_CODE", "process": "PROCESS_CODE",
    "date_from": "DATE_FROM", "date_to": "DATE_TO", "shift": "SHIFT",
    "contract": "CONTRACT", "status": "STATUS",
}


def normalize_filter_name(raw_name: str) -> tuple[str, str]:
    """Map a raw filter name to (canonical_name, display_name).

    Returns ('raw', raw_name) when no pattern matches — the raw name is preserved.
    """
    normalized = " ".join(raw_name.strip().lower().split())
    canonical = _FILTER_ALIASES.get(normalized)
    return (canonical, raw_name) if canonical else ("raw", raw_name)


def build_source_policy(
    live_s4_enabled: bool = False,
    allow_live_mcs: bool = True,
    allow_indexed_sap_es: bool = True,
    allow_general_sap_ref: bool = True,
) -> tuple[SourcePolicyRule, ...]:
    """Build coordinator policy with an unconditional live-S4 deny.

    Live S/4 remains disabled by default. Explicit opt-in only authorizes the
    fixed-purpose order-component reader; arbitrary SQL and other S/4 tools
    remain outside the report orchestrator's allowlist.
    """
    return (
        SourcePolicyRule(SourceProfile.LIVE_MES, allow_live_mcs, "approved_mcp_tool"),
        SourcePolicyRule(SourceProfile.INDEXED_SAP_ES, allow_indexed_sap_es, "approved_es_query"),
        SourcePolicyRule(SourceProfile.GENERAL_SAP_REF, allow_general_sap_ref, "rag_knowledge"),
        SourcePolicyRule(
            SourceProfile.LIVE_S4, live_s4_enabled,
            "explicit_user_authorized_read_only" if live_s4_enabled else "disabled_by_default",
        ),
        SourcePolicyRule(SourceProfile.UNCLASSIFIED, False, "fail_closed_unknown_source"),
    )
