from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from .models import LearningCandidate, LearningQuestion, LearningRun
from .sync import trigger_approved_sync


def new_run(topic: str) -> LearningRun:
    if not topic.strip():
        raise ValueError("learning topic must not be empty")
    now = datetime.now(timezone.utc)
    return LearningRun(run_id=now.strftime("%Y%m%dT%H%M%SZ"), started_at=now, topic=topic.strip())


def attach_candidate(run: LearningRun, candidate: LearningCandidate) -> LearningRun:
    if run.status not in {"draft", "evidence_validated"}:
        raise ValueError(f"cannot attach candidate in status {run.status}")
    if not candidate.evidence:
        raise ValueError("candidate requires evidence")
    return replace(run, candidate=candidate, question=None, status="draft")


def attach_question(run: LearningRun, question: LearningQuestion) -> LearningRun:
    if run.status not in {"draft", "evidence_validated"}:
        raise ValueError(f"cannot attach question in status {run.status}")
    if not question.evidence:
        raise ValueError("question requires evidence")
    return replace(run, question=question, candidate=None, status="draft")


def validate_evidence(run: LearningRun, notes: tuple[str, ...] = ()) -> LearningRun:
    if run.status != "draft":
        raise ValueError(f"evidence validation requires draft status, got {run.status}")
    if not run.evidence:
        raise ValueError("cannot validate a learning run without evidence")
    if not any(item.kind in {"oracle", "schema"} for item in run.evidence):
        raise ValueError("validation requires live Oracle or schema evidence")
    return replace(run, status="evidence_validated", validation_notes=notes)


def approve_candidate(run: LearningRun, note: str) -> LearningRun:
    if run.status != "evidence_validated":
        raise ValueError(f"approval requires evidence_validated status, got {run.status}")
    if run.candidate is None:
        raise ValueError("only learning candidates can be approved")
    if not note.strip():
        raise ValueError("approval note must not be empty")
    return replace(
        run,
        status="approved",
        validation_notes=run.validation_notes + (note.strip(),),
    )


def reject(run: LearningRun, note: str) -> LearningRun:
    if not note.strip():
        raise ValueError("rejection note must not be empty")
    if run.status in {"promoted", "rejected"}:
        raise ValueError(f"cannot reject terminal status {run.status}")
    return replace(run, status="rejected", validation_notes=run.validation_notes + (note.strip(),))


def promote_to_rag(run: LearningRun, rag_root: Path, target_relative_path: str) -> LearningRun:
    if run.status != "approved":
        raise ValueError(f"promotion requires approved status, got {run.status}")
    if run.candidate is None:
        raise ValueError("only candidates can be promoted")
    target = (rag_root / target_relative_path).resolve()
    root = rag_root.resolve()
    if root not in target.parents:
        raise ValueError("promotion target must remain under RAG root")
    if target.suffix.lower() != ".md":
        raise ValueError("promotion target must be a Markdown file")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_candidate(run.candidate), encoding="utf-8")
    promoted = replace(run, status="promoted", promoted_target=str(target))
    canonical_rag_root = (Path(__file__).resolve().parents[3] / "rag").resolve()
    if root != canonical_rag_root:
        sync_result = {"status": "NOT_APPLICABLE"}
    else:
        sync_result = trigger_approved_sync(
            run_id=run.run_id,
            promoted_target=target,
            rag_root=root,
        )
    return replace(
        promoted,
        sync_status=str(sync_result.get("status", "BLOCKED")),
        sync_trigger_id=sync_result.get("trigger_id"),
    )


def render_question(question: LearningQuestion) -> str:
    lines = [
        f"# MES Logic Question: {question.question}",
        "",
        f"Why it matters: {question.why_it_matters}",
        "",
        "## Evidence",
    ]
    lines.extend(
        f"- [{item.kind}] `{item.source}` — {item.detail}"
        for item in question.evidence
    )
    return "\n".join(lines) + "\n"


def render_candidate(candidate: LearningCandidate) -> str:
    lines = [
        f"# MES Learning Candidate: {candidate.topic}",
        "",
        f"**Confidence:** {candidate.confidence}",
        "",
        "## Observation",
        candidate.observation,
        "",
        "## Evidence",
    ]
    lines.extend(
        f"- [{item.kind}] `{item.source}` — {item.detail}"
        for item in candidate.evidence
    )
    if candidate.proposed_knowledge_target:
        lines.extend(["", "## Proposed knowledge target", candidate.proposed_knowledge_target])
    if candidate.unresolved_question:
        lines.extend(["", "## Unresolved question", candidate.unresolved_question.question])
    return "\n".join(lines) + "\n"


def write_learning_artifact(root: Path, run: LearningRun) -> Path:
    target_dir = root / "outputs" / "mes-learning"
    target_dir.mkdir(parents=True, exist_ok=True)
    suffix = "question" if run.question else "candidate"
    target = target_dir / f"{run.run_id}-{suffix}.md"
    if run.question:
        target.write_text(render_question(run.question), encoding="utf-8")
    elif run.candidate:
        target.write_text(render_candidate(run.candidate), encoding="utf-8")
    else:
        raise ValueError("learning run has neither question nor candidate")
    return target
