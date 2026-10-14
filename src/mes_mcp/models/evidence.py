from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal

EvidenceKind = Literal[
    "identity",
    "planning",
    "genealogy",
    "actual_production",
    "finished_packing",
    "material",
    "quality",
    "line_control",
]
EvidenceSourceType = Literal["oracle", "api", "rag", "derived"]
ProductionState = Literal[
    "unknown",
    "known",
    "planned",
    "started",
    "production_active",
    "packed",
]
ProductionConfidence = Literal[
    "unknown", "known_only", "planned", "direct_order_evidence", "strong", "very_strong"
]


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    """Provenance for one MES fact or conclusion."""

    kind: EvidenceKind
    source: str
    detail: str = ""
    source_type: EvidenceSourceType = "oracle"
    observed_at: datetime | None = None
    verified: bool = True


@dataclass(frozen=True, slots=True)
class ProductionIdentity:
    contract: str | None
    order_no: str
    part_no: str | None
    release_no: int | str | None = None
    sequence_no: int | str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class EvidenceMatrix:
    """Explicit evidence coverage; absence means not found in the queried source."""

    identity: bool = False
    planning: bool = False
    genealogy: bool = False
    actual_production: bool = False
    finished_packing: bool = False
    material: bool = False
    quality: bool = False
    line_control: bool = False

    @property
    def actual_production_verified(self) -> bool:
        return self.actual_production and self.genealogy

    def as_dict(self) -> dict[str, bool]:
        return {
            "identity": self.identity,
            "planning": self.planning,
            "genealogy": self.genealogy,
            "actual_production": self.actual_production,
            "finished_packing": self.finished_packing,
            "material": self.material,
            "quality": self.quality,
            "line_control": self.line_control,
        }


@dataclass(frozen=True, slots=True)
class ProductionEvidence:
    identity: ProductionIdentity
    state: ProductionState
    evidence_matrix: EvidenceMatrix
    provenance: tuple[EvidenceRef, ...] = field(default_factory=tuple)
    confidence: ProductionConfidence = "unknown"

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["evidence_matrix"] = self.evidence_matrix.as_dict()
        result["provenance"] = [asdict(item) for item in self.provenance]
        return result


def build_production_evidence(
    *,
    identity: ProductionIdentity,
    state: ProductionState,
    matrix: EvidenceMatrix,
    confidence: ProductionConfidence = "unknown",
    provenance: tuple[EvidenceRef, ...] = (),
) -> ProductionEvidence:
    """Create a validated evidence contract without changing source-specific semantics."""
    return ProductionEvidence(
        identity=identity,
        state=state,
        evidence_matrix=matrix,
        confidence=confidence,
        provenance=provenance,
    )
