from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from ..connectors.oracle_mes import (
    find_orders_by_part,
    resolve_so_genealogy,
    resolve_so_routing,
    so_quality_wip_material,
    so_report,
    so_timeline,
)
from .graph import build_evidence_graph
from .models import (
    EvidencePlan,
    IntelligenceRequest,
    IntelligenceResult,
    Intent,
    ResolvedEntities,
)
from .roles.production_order import ProductionOrderRole

_ORDER_RE = re.compile(r"(?<!\d)(\d{6,12})(?!\d)")
_PART_RE = re.compile(r"(?<!\d)(\d{8})(?!\d)")

_INTENT_RULES: tuple[tuple[Intent, tuple[str, ...]], ...] = (
    ("quality_wip_material", (
        "fpy", "first pass", "first-pass", "quality", "wip", "material",
        "scrap", "rework", "nguyên vật liệu", "vật tư", "chất lượng",
    )),
    ("production_timeline", (
        "timeline", "production timeline", "history", "production evidence",
        "trace production", "lịch sử sản xuất", "dòng thời gian",
    )),
    ("genealogy", (
        "genealogy", "traceability", "trace", "linked order", "child order",
        "truy xuất", "liên kết", "nguồn gốc",
    )),
    ("routing", (
        "routing", "route", "operation", "work center", "công đoạn",
        "routing mes", "quy trình",
    )),
    ("find_orders_by_part", (
        "find orders", "orders for part", "shop orders", "so nào", "các so",
        "order nào", "tìm so", "tìm order",
    )),
    ("order_report", (
        "report", "status", "state", "summary", "production status",
        "tình trạng", "trạng thái", "báo cáo", "tổng quan",
    )),
)


def _normalize(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


def resolve_entities(request: IntelligenceRequest) -> ResolvedEntities:
    question = request.question or ""
    order_no = request.order_no.strip() if request.order_no else None
    part_no = request.part_no.strip() if request.part_no else None
    serial = request.serial.strip() if request.serial else None
    station = request.station.strip() if request.station else None

    if not part_no:
        matches = _PART_RE.findall(question)
        for candidate in matches:
            if re.search(rf"(?i)(?:part|part\s*no|partno|mã hàng)\s*[:#-]?\s*{re.escape(candidate)}", question):
                part_no = candidate
                break
        if not part_no and len(matches) == 1 and not re.search(r"(?i)\b(?:so|order|shop\s*order)\b", question):
            part_no = matches[0]
    if not order_no:
        matches = _ORDER_RE.findall(question)
        for candidate in matches:
            if candidate == part_no:
                continue
            if re.search(rf"(?i)\b(?:so|order|shop\s*order)\s*[:#-]?\s*{re.escape(candidate)}", question):
                order_no = candidate
                break

    return ResolvedEntities(
        order_no=order_no,
        part_no=part_no,
        serial=serial,
        station=station,
    )


def resolve_intent(question: str) -> Intent:
    normalized = _normalize(question)
    if not normalized:
        return "unresolved"
    scores: dict[Intent, int] = {}
    for intent, terms in _INTENT_RULES:
        score = sum(1 for term in terms if term in normalized)
        if score:
            scores[intent] = score
    if not scores:
        return "unresolved"
    max_score = max(scores.values())
    winners = [intent for intent, score in scores.items() if score == max_score]
    if len(winners) != 1:
        return "unresolved"
    return winners[0]


def build_evidence_plan(intent: Intent) -> EvidencePlan:
    plans: dict[Intent, EvidencePlan] = {
        "order_report": EvidencePlan(
            required=("identity", "planning_routing"),
            optional=("genealogy", "actual_production", "finished_packing", "quality", "material", "line_control"),
        ),
        "find_orders_by_part": EvidencePlan(
            required=("identity",),
            optional=("planning_routing", "actual_production", "genealogy", "finished_packing"),
        ),
        "routing": EvidencePlan(
            required=("identity", "planning_routing"),
            optional=("actual_production",),
        ),
        "genealogy": EvidencePlan(
            required=("identity", "genealogy"),
            optional=("actual_production",),
        ),
        "production_timeline": EvidencePlan(
            required=("identity", "planning_routing", "actual_production"),
            optional=("genealogy", "finished_packing", "line_control"),
        ),
        "quality_wip_material": EvidencePlan(
            required=("identity", "planning_routing", "quality", "material"),
            optional=("actual_production", "genealogy", "finished_packing"),
        ),
        "unresolved": EvidencePlan(required=("identity",)),
    }
    return plans[intent]


class MESIntelligenceService:
    """Deterministic semantic orchestration over existing read-only MES capabilities."""

    def __init__(
        self,
        *,
        find_orders: Callable[..., dict[str, Any]] = find_orders_by_part,
        report: Callable[..., dict[str, Any]] = so_report,
        routing: Callable[..., dict[str, Any]] = resolve_so_routing,
        genealogy: Callable[..., dict[str, Any]] = resolve_so_genealogy,
        production_timeline: Callable[..., dict[str, Any]] = so_timeline,
        quality_wip_material: Callable[..., dict[str, Any]] = so_quality_wip_material,
        production_order_role: ProductionOrderRole | None = None,
    ) -> None:
        self._find_orders = find_orders
        self._report = report
        self._routing = routing
        self._genealogy = genealogy
        self._production_timeline = production_timeline
        self._quality_wip_material = quality_wip_material
        self._production_order_role = production_order_role or ProductionOrderRole(report)

    def plan(self, request: IntelligenceRequest) -> tuple[Intent, ResolvedEntities, EvidencePlan, tuple[str, ...]]:
        intent = resolve_intent(request.question)
        entities = resolve_entities(request)
        plan = build_evidence_plan(intent)
        clarification: list[str] = []

        if intent == "unresolved":
            clarification.append("Unable to resolve a unique MES intent from the question.")
        elif intent == "find_orders_by_part" and not entities.part_no:
            clarification.append("part_no is required to find Shop Orders by part.")
        elif intent in {"order_report", "routing", "genealogy", "production_timeline", "quality_wip_material"} and not entities.order_no:
            clarification.append("order_no is required for this intent; do not infer an SO from part_no alone.")
        if intent in {"order_report", "routing", "production_timeline", "quality_wip_material"} and not entities.part_no:
            clarification.append("part_no is required by the current order-specific MES semantic implementation.")
        if intent == "quality_wip_material" and not entities.part_no:
            clarification.append("part_no is required for the quality/WIP/material evidence snapshot.")
        if entities.serial and intent not in {"genealogy", "production_timeline"}:
            clarification.append("serial is captured as a hint, but this P7 slice does not infer serial genealogy without a verified serial path.")

        return intent, entities, plan, tuple(clarification)

    def execute(self, request: IntelligenceRequest) -> IntelligenceResult:
        intent, entities, plan, clarification = self.plan(request)
        if clarification:
            return IntelligenceResult(
                status="needs_clarification",
                intent=intent,
                entities=entities,
                evidence_plan=plan,
                clarification=clarification,
                uncertainty=("No source query was executed because the entity/intent contract was not satisfied.",),
            )

        try:
            if intent == "find_orders_by_part":
                data = self._find_orders(entities.part_no)
                provenance = (
                    "TRACE.MV_PP_ORDER",
                    "TRACE.SHOP_ORDER_HISTORY",
                    "TRACE.FINISHED_GOOD_PS",
                    "TRACE.DATA_*",
                    "TRACE.LINK_ORDER_PCB",
                )
            elif intent == "order_report":
                data = self._production_order_role.invoke(entities.order_no, entities.part_no)
                provenance = self._production_order_role.provenance
            elif intent == "routing":
                data = self._routing(entities.order_no, entities.part_no or "")
                provenance = (
                    "TRACE.MV_PP_ORDER",
                    "TRACE.SHOP_ORDER_HISTORY",
                    "TRACE.SAP_OPERATION_LIST",
                    "TRACE.ROUTING",
                    "TRACE.ROUTING_STATION",
                )
            elif intent == "genealogy":
                data = self._genealogy(entities.order_no, entities.part_no)
                provenance = (
                    "TRACE.MV_PP_ORDER",
                    "TRACE.SHOP_ORDER_HISTORY",
                    "TRACE.LINK_ORDER_PCB",
                )
            elif intent == "production_timeline":
                data = self._production_timeline(entities.order_no, entities.part_no or "")
                provenance = (
                    "TRACE.MV_PP_ORDER",
                    "TRACE.SAP_OPERATION_LIST",
                    "TRACE.LINK_ORDER_PCB",
                    "TRACE.DATA_*",
                    "TRACE.FINISHED_GOOD_PS",
                    "LINECONTROL.*",
                )
            elif intent == "quality_wip_material":
                data = self._quality_wip_material(entities.order_no, entities.part_no or "")
                provenance = (
                    "TRACE.MV_PP_ORDER",
                    "TRACE.SHOP_ORDER_HISTORY",
                    "TRACE.DATA_*",
                    "TRACE.MATERIAL_TRANSFER",
                    "TRACE.MATERIAL_TRANSFER_BB",
                )
            else:
                raise RuntimeError(f"Unsupported intent: {intent}")
        except Exception as exc:
            return IntelligenceResult(
                status="source_error",
                intent=intent,
                entities=entities,
                evidence_plan=plan,
                provenance=(),
                uncertainty=(f"Live MES source call failed: {type(exc).__name__}.",),
                data={"error_type": type(exc).__name__},
            )

        uncertainty = [
            "Planning evidence does not prove execution.",
            "Zero rows mean not found in the queried source, not proof of absence.",
        ]
        if intent == "find_orders_by_part":
            uncertainty.append("PART_NO is candidate resolution evidence; it does not by itself prove production.")
        if intent == "routing":
            uncertainty.append("Routing is order-specific planning evidence; execution is not inferred.")
        if intent == "genealogy":
            uncertainty.append("Genealogy is limited to verified LINK_ORDER_PCB relationships and available serial paths.")
        if intent == "quality_wip_material":
            uncertainty.append("FPY, WIP and material transfer semantics remain source-specific and are not collapsed into one readiness claim.")

        graph = build_evidence_graph(
            intent=intent,
            evidence_plan=plan.as_dict(),
            data=data,
            provenance=provenance,
        )
        return IntelligenceResult(
            status="completed",
            intent=intent,
            entities=entities,
            evidence_plan=plan,
            data=data,
            provenance=provenance,
            uncertainty=tuple(uncertainty),
            evidence_graph=graph.as_dict(),
            contradictions=tuple(item.as_dict() for item in graph.contradictions),
            coverage=graph.coverage,
            confidence=graph.confidence,
        )
