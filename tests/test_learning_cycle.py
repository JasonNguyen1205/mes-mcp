from pathlib import Path

import pytest

from mes_mcp.learning import EvidenceRef, LearningCandidate, LearningQuestion
from mes_mcp.learning.cycle import (
    approve_candidate,
    attach_candidate,
    attach_question,
    new_run,
    promote_to_rag,
    reject,
    validate_evidence,
    write_learning_artifact,
)


def _oracle_evidence() -> EvidenceRef:
    return EvidenceRef(
        kind="oracle",
        source="TRACE.V_PRODUCTION_PLAN",
        detail="live query observed routing evidence",
    )


def test_candidate_requires_evidence() -> None:
    run = new_run("routing semantics")
    candidate = LearningCandidate("routing", "observed", "medium")
    with pytest.raises(ValueError, match="requires evidence"):
        attach_candidate(run, candidate)


def test_question_can_be_validated_from_live_evidence() -> None:
    run = new_run("ORDER_ID mapping")
    question = LearningQuestion(
        question="What maps Line Control ORDER_ID to TRACE.ORDER_NO?",
        why_it_matters="Prevents incorrect order identity joins.",
        evidence=(_oracle_evidence(),),
    )
    run = attach_question(run, question)
    run = validate_evidence(run, ("Observed gap in current mapping.",))
    assert run.status == "evidence_validated"
    assert run.question is question


def test_validation_requires_oracle_or_schema_evidence() -> None:
    run = new_run("unsupported semantics")
    question = LearningQuestion(
        question="Unknown",
        why_it_matters="Unknown",
        evidence=(EvidenceRef("rag", "RAG_INDEX.md", "known rule"),),
    )
    run = attach_question(run, question)
    with pytest.raises(ValueError, match="live Oracle or schema"):
        validate_evidence(run)


def test_candidate_must_be_approved_before_promotion(tmp_path: Path) -> None:
    run = new_run("line state semantics")
    candidate = LearningCandidate(
        "line state",
        "LINE_LAST_STATE is a current-state source.",
        "high",
        evidence=(_oracle_evidence(),),
    )
    run = validate_evidence(attach_candidate(run, candidate))
    with pytest.raises(ValueError, match="approved status"):
        promote_to_rag(run, tmp_path, "mes/LINE_STATE_SEMANTICS.md")


def test_approved_candidate_can_be_promoted(tmp_path: Path) -> None:
    run = new_run("line state semantics")
    candidate = LearningCandidate(
        "line state",
        "LINE_LAST_STATE is a current-state source.",
        "high",
        evidence=(_oracle_evidence(),),
        proposed_knowledge_target="rag/mes/LINE_STATE_SEMANTICS.md",
    )
    run = validate_evidence(attach_candidate(run, candidate), ("Dictionary verified.",))
    run = approve_candidate(run, "Reviewed against live Oracle dictionary.")
    run = promote_to_rag(run, tmp_path, "mes/LINE_STATE_SEMANTICS.md")
    target = tmp_path / "mes/LINE_STATE_SEMANTICS.md"
    assert run.status == "promoted"
    assert run.sync_status == "NOT_APPLICABLE"  # isolated test RAG roots never dispatch external sync
    assert run.promoted_target == str(target.resolve())
    assert target.exists()
    assert "LINE_LAST_STATE" in target.read_text(encoding="utf-8")


def test_promotion_rejects_path_escape(tmp_path: Path) -> None:
    run = new_run("line state")
    candidate = LearningCandidate("line state", "observed", "high", (_oracle_evidence(),))
    run = approve_candidate(validate_evidence(attach_candidate(run, candidate)), "approved")
    with pytest.raises(ValueError, match="under RAG root"):
        promote_to_rag(run, tmp_path, "../outside.md")


def test_question_and_candidate_are_mutually_exclusive() -> None:
    run = new_run("routing")
    question = LearningQuestion("q", "why", (_oracle_evidence(),))
    run = attach_question(run, question)
    candidate = LearningCandidate("routing", "observed", "medium", (_oracle_evidence(),))
    run = attach_candidate(run, candidate)
    assert run.question is None
    assert run.candidate is candidate


def test_runtime_artifact_is_written_outside_rag(tmp_path: Path) -> None:
    run = attach_question(
        new_run("routing"),
        LearningQuestion("q", "why", (_oracle_evidence(),)),
    )
    target = write_learning_artifact(tmp_path, run)
    assert target.parent == tmp_path / "outputs" / "mes-learning"
    assert "MES Logic Question" in target.read_text(encoding="utf-8")
