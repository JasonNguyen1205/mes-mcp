from __future__ import annotations

from typing import Any

from ..intelligence.models import IntelligenceRequest
from ..intelligence.service import MESIntelligenceService
from .contracts import WorkerExecution

_HIDDEN_ORDER_FIELDS = frozenset({"release_no", "sequence_no"})


def _user_visible_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _user_visible_payload(item)
            for key, item in value.items()
            if str(key).strip().casefold() not in _HIDDEN_ORDER_FIELDS
        }
    if isinstance(value, list):
        return [_user_visible_payload(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_user_visible_payload(item) for item in value)
    return value


class MESIntelligenceWorker:
    """Execute existing semantic MES intelligence without adding a data path."""

    def __init__(self, service: MESIntelligenceService | None = None) -> None:
        self._service = service or MESIntelligenceService()

    def run(
        self, *, question: str, order_no: str | None = None,
        part_no: str | None = None, serial: str | None = None,
        station: str | None = None,
    ) -> dict[str, Any]:
        execution = WorkerExecution.start()
        result = self._service.execute(
            IntelligenceRequest(question=question, order_no=order_no, part_no=part_no, serial=serial, station=station)
        )
        blockers = tuple(result.clarification) + tuple(result.uncertainty)
        result_read_only = getattr(result, "read_only", True)
        if not result_read_only:
            status, verdict = "unverified", "READ_ONLY_CONTRACT_VIOLATION"
            blockers += ("underlying_intelligence_result_not_marked_read_only",)
        elif result.status == "completed":
            status, verdict = "completed", "EVIDENCE_COLLECTED"
        elif result.status == "needs_clarification":
            status, verdict = "blocked", "NEEDS_CLARIFICATION"
        elif result.status == "source_error":
            status, verdict = "unverified", "SOURCE_UNVERIFIED"
        else:
            status, verdict = "partial", "PARTIAL_EVIDENCE"
        return execution.result(
            worker="mes_intelligence", status=status, verdict=verdict,
            summary=f"MES Intelligence completed with status {result.status}.",
            evidence=tuple(
                {"kind": node.get("kind"), "status": node.get("status"), "source": node.get("source"), "direct": node.get("direct")}
                for node in (result.evidence_graph.get("nodes") or [])
            ),
            blockers=blockers,
            metrics={
                "intent": result.intent,
                "entities": _user_visible_payload(result.entities.as_dict()),
                "coverage": _user_visible_payload(result.coverage),
                "confidence": result.confidence,
                "contradiction_count": len(result.contradictions),
                "source_provenance": list(getattr(result, "provenance", ())),
                "result": _user_visible_payload(result.as_dict()),
            },
            read_only=result_read_only,
        )
