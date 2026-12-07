from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

EvidenceKind = Literal["rag", "oracle", "schema", "user"]
LearningStatus = Literal[
    "draft",
    "evidence_validated",
    "approved",
    "promoted",
    "rejected",
]


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    kind: EvidenceKind
    source: str
    detail: str
    observed_at: datetime | None = None
    case_id: str | None = None
    counterexample: bool = False


@dataclass(frozen=True, slots=True)
class LearningQuestion:
    question: str
    why_it_matters: str
    evidence: tuple[EvidenceRef, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class LearningCandidate:
    topic: str
    observation: str
    confidence: Literal["low", "medium", "high"]
    evidence: tuple[EvidenceRef, ...] = field(default_factory=tuple)
    unresolved_question: LearningQuestion | None = None
    proposed_knowledge_target: str | None = None


@dataclass(frozen=True, slots=True)
class LearningRun:
    run_id: str
    started_at: datetime
    topic: str
    status: LearningStatus = "draft"
    candidate: LearningCandidate | None = None
    question: LearningQuestion | None = None
    validation_notes: tuple[str, ...] = field(default_factory=tuple)
    promoted_target: str | None = None
    sync_status: str | None = None
    sync_trigger_id: str | None = None

    @property
    def evidence(self) -> tuple[EvidenceRef, ...]:
        if self.candidate is not None:
            return self.candidate.evidence
        if self.question is not None:
            return self.question.evidence
        return tuple()
