from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

EvidenceStatus = Literal["supported", "missing", "contradicted"]
EvidenceRelation = Literal["supports", "derived_from", "contradicts", "context"]


@dataclass(frozen=True, slots=True)
class EvidenceNode:
    node_id: str
    kind: str
    status: EvidenceStatus
    source: str | None = None
    detail: str = ""
    direct: bool = True
    temporal_scope: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class EvidenceEdge:
    source_id: str
    target_id: str
    relation: EvidenceRelation
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Contradiction:
    code: str
    severity: Literal["info", "warning", "error"]
    subject: str
    detail: str
    evidence_node_ids: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["evidence_node_ids"] = list(self.evidence_node_ids)
        return result


@dataclass(frozen=True, slots=True)
class EvidenceGraph:
    nodes: tuple[EvidenceNode, ...] = ()
    edges: tuple[EvidenceEdge, ...] = ()
    contradictions: tuple[Contradiction, ...] = ()
    coverage: dict[str, Any] = field(default_factory=dict)
    confidence: str = "unknown"

    def as_dict(self) -> dict[str, Any]:
        return {
            "nodes": [item.as_dict() for item in self.nodes],
            "edges": [item.as_dict() for item in self.edges],
            "contradictions": [item.as_dict() for item in self.contradictions],
            "coverage": self.coverage,
            "confidence": self.confidence,
        }


def build_evidence_graph(
    *,
    intent: str,
    evidence_plan: dict[str, Any],
    data: dict[str, Any],
    provenance: tuple[str, ...] | list[str] = (),
) -> EvidenceGraph:
    matrix = _matrix(data)
    nodes: list[EvidenceNode] = []
    edges: list[EvidenceEdge] = []

    for kind, present in matrix.items():
        status: EvidenceStatus = "supported" if present else "missing"
        node_id = f"evidence:{kind}"
        source = _source_for_kind(kind, provenance)
        direct = kind != "genealogy" or _genealogy_is_direct(data)
        nodes.append(EvidenceNode(
            node_id=node_id,
            kind=kind,
            status=status,
            source=source,
            detail=_detail_for_kind(kind, data, present),
            direct=direct,
            temporal_scope=_temporal_scope(data),
        ))

    existing = {node.node_id for node in nodes}
    for node in nodes:
        if node.status == "supported" and node.kind == "actual_production" and "evidence:identity" in existing:
            edges.append(EvidenceEdge(node.node_id, "evidence:identity", "supports", "Actual production is scoped to the resolved identity."))
        if node.status == "supported" and node.kind == "finished_packing" and "evidence:actual_production" in existing:
            edges.append(EvidenceEdge(node.node_id, "evidence:actual_production", "context", "Packing is completion evidence; it does not prove every routed operation executed."))

    contradictions = detect_contradictions(nodes, data)
    coverage = _coverage(evidence_plan, matrix)
    confidence = _confidence(matrix, contradictions)

    return EvidenceGraph(
        nodes=tuple(nodes),
        edges=tuple(edges),
        contradictions=tuple(contradictions),
        coverage=coverage,
        confidence=confidence,
    )


def detect_contradictions(
    nodes: list[EvidenceNode] | tuple[EvidenceNode, ...],
    data: dict[str, Any],
) -> list[Contradiction]:
    by_kind = {node.kind: node for node in nodes}
    result: list[Contradiction] = []

    routing = by_kind.get("planning_routing") or by_kind.get("planning")
    production = by_kind.get("actual_production")
    packing = by_kind.get("finished_packing")
    genealogy = by_kind.get("genealogy")

    # Missing evidence is not a contradiction.
    # Only flag an inconsistency when an explicit source fact supports both sides.
    if routing and routing.status == "supported" and production and production.status == "supported":
        if _explicit_execution_conflict(data):
            result.append(Contradiction(
                "ROUTING_EXECUTION_CONFLICT", "warning", "routing",
                "Routing evidence and explicit execution evidence disagree.",
                (routing.node_id, production.node_id),
            ))

    if packing and packing.status == "supported":
        if _explicit_unpacked_conflict(data):
            result.append(Contradiction(
                "PACKING_STATE_CONFLICT", "error", "production_state",
                "Finished/packing evidence conflicts with an explicit unpacked/failed terminal state.",
                (packing.node_id,),
            ))

    if genealogy and genealogy.status == "supported":
        if _explicit_genealogy_conflict(data):
            result.append(Contradiction(
                "GENEALOGY_CONFLICT", "error", "genealogy",
                "Direct and derived genealogy evidence contain conflicting verified relationships.",
                (genealogy.node_id,),
            ))

    return result


def _matrix(data: dict[str, Any]) -> dict[str, bool]:
    raw = data.get("evidence_matrix")
    if isinstance(raw, dict):
        return {
            "identity": bool(raw.get("identity")),
            "planning_routing": bool(raw.get("planning") or raw.get("routing")),
            "genealogy": bool(raw.get("genealogy")),
            "actual_production": bool(raw.get("actual_production")),
            "finished_packing": bool(raw.get("finished_packing")),
            "quality": bool(raw.get("quality")),
            "material": bool(raw.get("material")),
            "line_control": bool(raw.get("line_control")),
        }
    return {
        "identity": bool(data.get("identity")),
        "planning_routing": bool(data.get("routing") or data.get("planning")),
        "genealogy": bool(data.get("genealogy")),
        "actual_production": bool(data.get("actual_production")),
        "finished_packing": bool(data.get("finished_packing") or data.get("packing")),
        "quality": bool(data.get("quality")),
        "material": bool(data.get("material")),
        "line_control": bool(data.get("line_control")),
    }


def _coverage(plan: dict[str, Any], matrix: dict[str, bool]) -> dict[str, Any]:
    required = list(plan.get("required", []))
    normalized = {"planning": "planning_routing", "routing": "planning_routing"}
    required_keys = [normalized.get(item, item) for item in required]
    found = [item for item in required_keys if matrix.get(item, False)]
    return {
        "required_count": len(required_keys),
        "required_supported": len(found),
        "required_missing": [item for item in required_keys if not matrix.get(item, False)],
        "ratio": round(len(found) / len(required_keys), 3) if required_keys else 0.0,
    }


def _confidence(matrix: dict[str, bool], contradictions: list[Contradiction]) -> str:
    if contradictions:
        return "conflicted"
    if not matrix.get("identity"):
        return "unknown"
    if matrix.get("actual_production") and matrix.get("genealogy") and matrix.get("finished_packing"):
        return "strong"
    if matrix.get("actual_production") or matrix.get("finished_packing"):
        return "direct_order_evidence"
    if matrix.get("planning_routing"):
        return "planned"
    return "known_only"


def _source_for_kind(kind: str, provenance: tuple[str, ...] | list[str]) -> str | None:
    hints = {
        "identity": ("SHOP_ORDER_HISTORY",),
        "planning_routing": ("V_PRODUCTION_PLAN",),
        "genealogy": ("LINK_ORDER_PCB",),
        "actual_production": ("DATA_",),
        "finished_packing": ("FINISHED_GOOD_PS",),
        "quality": ("DATA_",),
        "material": ("MATERIAL_TRANSFER",),
        "line_control": ("LINECONTROL",),
    }
    for source in provenance:
        if any(hint in source for hint in hints.get(kind, ())):
            return source
    return provenance[0] if provenance else None


def _detail_for_kind(kind: str, data: dict[str, Any], present: bool) -> str:
    if not present:
        return "Not found in the queried source; this is not proof of absence."
    if kind == "planning_routing":
        return "Planning/routing evidence; does not prove execution."
    if kind == "genealogy":
        return "Verified genealogy evidence when present; direct and derived relationships remain distinct."
    if kind == "finished_packing":
        return "Finished/packing evidence; does not by itself prove every routed operation."
    if kind == "actual_production":
        return "Actual production evidence scoped to the resolved order/source."
    return "Evidence present in the queried source."


def _temporal_scope(data: dict[str, Any]) -> str | None:
    for key in ("timeline_window", "window", "time_window", "date_range"):
        value = data.get(key)
        if isinstance(value, str):
            return value
    return None


def _genealogy_is_direct(data: dict[str, Any]) -> bool:
    value = data.get("genealogy_source")
    return value in (None, "LINK_ORDER_PCB")


def _explicit_execution_conflict(data: dict[str, Any]) -> bool:
    return bool(data.get("contradictions") and "routing_execution" in str(data.get("contradictions")))


def _explicit_unpacked_conflict(data: dict[str, Any]) -> bool:
    state = str(data.get("state", "")).lower()
    return state in {"failed", "rejected", "cancelled"} and bool(data.get("packed") or data.get("packing"))


def _explicit_genealogy_conflict(data: dict[str, Any]) -> bool:
    return bool(data.get("genealogy_conflict") is True)
