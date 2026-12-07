from __future__ import annotations

from datetime import datetime
from typing import Any

from ..learning.cycle import attach_candidate, attach_question, render_candidate, render_question, validate_evidence
from ..learning.models import EvidenceRef, LearningCandidate, LearningQuestion, LearningRun
from .contracts import WorkerExecution


class MESLearningWorker:
    """Prepare evidence-backed learning artifacts; never auto-approve or promote."""

    def run(
        self, *, topic: str, evidence: list[dict[str, Any]],
        observation: str | None = None, confidence: str = "medium",
        why_it_matters: str | None = None, proposed_knowledge_target: str | None = None,
        case_ids: list[str] | None = None, counterexample_present: bool = False,
    ) -> dict[str, Any]:
        execution = WorkerExecution.start()
        if not topic or not topic.strip():
            raise ValueError("topic must not be blank")
        if not isinstance(evidence, list):
            raise ValueError("evidence must be a list")

        refs: list[EvidenceRef] = []
        normalized: list[dict[str, Any]] = []
        for index, item in enumerate(evidence):
            if not isinstance(item, dict):
                raise ValueError(f"evidence[{index}] must be an object")
            kind = str(item.get("kind") or "").lower()
            if kind not in {"rag", "oracle", "schema", "user"}:
                raise ValueError(f"unsupported evidence kind: {kind or '<empty>'}")
            source, detail = str(item.get("source") or "").strip(), str(item.get("detail") or "").strip()
            if not source or not detail:
                raise ValueError(f"evidence[{index}] requires source and detail")
            observed_at = item.get("observed_at")
            parsed_at = datetime.fromisoformat(observed_at) if isinstance(observed_at, str) else None
            case_id = str(item.get("case_id") or "").strip() or None
            counterexample = item.get("counterexample") is True
            refs.append(EvidenceRef(kind=kind, source=source, detail=detail, observed_at=parsed_at, case_id=case_id, counterexample=counterexample))
            normalized.append({"kind": kind, "case_id": case_id, "counterexample": counterexample})

        run = LearningRun(run_id=execution.execution_id, started_at=execution.started_at, topic=topic.strip())
        if not refs:
            return execution.result(
                worker="mes_learning", status="unverified", verdict="DRAFT_NOT_VALIDATED",
                summary="No learning artifact was created because evidence is missing.",
                blockers=("evidence_required",),
                metrics={"learning_status": "draft", "approval_required": True, "promotion_allowed": False},
            )

        if observation and observation.strip():
            if confidence not in {"low", "medium", "high"}:
                raise ValueError("confidence must be low, medium, or high")
            candidate = LearningCandidate(
                topic=topic.strip(), observation=observation.strip(), confidence=confidence,
                evidence=tuple(refs), proposed_knowledge_target=proposed_knowledge_target,
            )
            run = attach_candidate(run, candidate)
            artifact = render_candidate(candidate)
        else:
            question = LearningQuestion(
                question=topic.strip(),
                why_it_matters=(why_it_matters or "Resolve an evidence or semantic gap.").strip(),
                evidence=tuple(refs),
            )
            run = attach_question(run, question)
            artifact = render_question(question)

        blockers: list[str] = []
        oracle_case_ids = {
            item["case_id"] for item in normalized
            if item["kind"] in {"oracle", "schema"} and item["case_id"]
        }
        if case_ids is None:
            requested_case_ids = None
            selected_case_ids = oracle_case_ids
        else:
            requested_case_ids = {str(value).strip() for value in case_ids if str(value).strip()}
            if not requested_case_ids:
                blockers.append("case_ids_empty_or_invalid")
            selected_case_ids = oracle_case_ids & requested_case_ids
            missing = sorted(requested_case_ids - oracle_case_ids)
            if missing:
                blockers.append("requested_case_ids_without_oracle_schema_evidence:" + ",".join(missing))

        counterexample_case_ids = {
            item["case_id"] for item in normalized
            if item["kind"] in {"oracle", "schema"} and item["case_id"] and item["counterexample"]
        }
        evidenced_counterexamples = selected_case_ids & counterexample_case_ids
        actual_counterexample = bool(evidenced_counterexamples)
        distinct_cases = len(selected_case_ids)
        generalization_supported = distinct_cases >= 3 and actual_counterexample
        generalization = "candidate_generalization_supported_pending_review" if generalization_supported else "case_specific"
        if not generalization_supported:
            blockers.append("generalization_requires_three_selected_oracle_schema_cases_and_case_linked_counterexample")
        if not any(ref.kind in {"oracle", "schema"} for ref in refs):
            blockers.append("live_or_schema_evidence_required_for_validation")
        else:
            run = validate_evidence(run, tuple(blockers))

        return execution.result(
            worker="mes_learning",
            status="completed" if run.status == "evidence_validated" else "unverified",
            verdict="CANDIDATE_PENDING_HUMAN_REVIEW" if run.status == "evidence_validated" else "DRAFT_NOT_VALIDATED",
            summary="Learning artifact prepared; approval and canonical RAG promotion remain human-controlled.",
            evidence=tuple({
                "kind": ref.kind, "source": ref.source, "detail": ref.detail,
                "observed_at": ref.observed_at.isoformat() if ref.observed_at else None,
                "case_id": ref.case_id, "counterexample": ref.counterexample,
            } for ref in refs),
            blockers=tuple(blockers),
            metrics={
                "run_id": run.run_id, "learning_status": run.status,
                "generalization_scope": generalization,
                "requested_case_ids": sorted(requested_case_ids) if requested_case_ids is not None else None,
                "evidenced_case_ids": sorted(oracle_case_ids),
                "selected_case_ids": sorted(selected_case_ids),
                "independent_case_count": distinct_cases,
                "counterexample_present": actual_counterexample,
                "counterexample_claimed_by_caller": counterexample_present,
                "counterexample_case_ids": sorted(evidenced_counterexamples),
                "approval_required": True, "promotion_allowed": False,
                "artifact_markdown": artifact,
            },
        )
