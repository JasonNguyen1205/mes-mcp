from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Intent = Literal[
    "order_report",
    "find_orders_by_part",
    "routing",
    "genealogy",
    "production_timeline",
    "quality_wip_material",
    "unresolved",
]

EvidenceKind = Literal[
    "identity",
    "planning_routing",
    "genealogy",
    "actual_production",
    "finished_packing",
    "quality",
    "material",
    "line_control",
]


@dataclass(frozen=True, slots=True)
class ResolvedEntities:
    order_no: str | None = None
    part_no: str | None = None
    serial: str | None = None
    station: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class IntelligenceRequest:
    question: str
    order_no: str | None = None
    part_no: str | None = None
    serial: str | None = None
    station: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class EvidencePlan:
    required: tuple[EvidenceKind, ...]
    optional: tuple[EvidenceKind, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "required": list(self.required),
            "optional": list(self.optional),
        }


@dataclass(frozen=True, slots=True)
class IntelligenceResult:
    status: Literal["ready", "needs_clarification", "completed", "source_error"]
    intent: Intent
    entities: ResolvedEntities
    evidence_plan: EvidencePlan
    data: dict[str, Any] = field(default_factory=dict)
    provenance: tuple[str, ...] = ()
    uncertainty: tuple[str, ...] = ()
    clarification: tuple[str, ...] = ()
    evidence_graph: dict[str, Any] = field(default_factory=dict)
    contradictions: tuple[dict[str, Any], ...] = ()
    coverage: dict[str, Any] = field(default_factory=dict)
    confidence: str = "unknown"
    read_only: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "intent": self.intent,
            "entities": self.entities.as_dict(),
            "evidence_plan": self.evidence_plan.as_dict(),
            "data": self.data,
            "provenance": list(self.provenance),
            "uncertainty": list(self.uncertainty),
            "clarification": list(self.clarification),
            "evidence_graph": self.evidence_graph,
            "contradictions": list(self.contradictions),
            "coverage": self.coverage,
            "confidence": self.confidence,
            "read_only": self.read_only,
        }
