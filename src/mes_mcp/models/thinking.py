from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


ThinkingSessionStatus = Literal["active", "blocked", "completed", "abandoned"]


class ThinkingStep(BaseModel):
    kind: Literal["observation", "assumption", "hypothesis", "decision", "next_action"] = Field(
        description="Semantic type of the thinking step."
    )
    text: str = Field(description="Human-readable thinking step.")
    created_at: datetime = Field(description="UTC timestamp for the step.")


class ThinkingSession(BaseModel):
    session_id: str = Field(description="Stable session identifier.")
    objective: str = Field(description="Current task objective.")
    status: ThinkingSessionStatus = Field(description="Current reasoning status.")
    summary: str = Field(description="Compact executive summary of the current thinking state.")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score for the working plan.")
    created_at: datetime = Field(description="UTC creation timestamp.")
    updated_at: datetime = Field(description="UTC update timestamp.")
    observations: list[str] = Field(default_factory=list, description="Observed facts.")
    assumptions: list[str] = Field(default_factory=list, description="Working assumptions.")
    hypotheses: list[str] = Field(default_factory=list, description="Candidate hypotheses.")
    decisions: list[str] = Field(default_factory=list, description="Recorded decisions.")
    next_actions: list[str] = Field(default_factory=list, description="Next execution steps.")
    evidence: list[str] = Field(default_factory=list, description="Referenced evidence or file paths.")
    steps: list[ThinkingStep] = Field(default_factory=list, description="Structured reasoning steps.")

