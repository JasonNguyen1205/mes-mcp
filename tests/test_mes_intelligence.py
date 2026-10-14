from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.intelligence.models import IntelligenceRequest
from mes_mcp.intelligence.service import (
    MESIntelligenceService,
    build_evidence_plan,
    resolve_entities,
    resolve_intent,
)


class IntentResolutionTests(unittest.TestCase):
    def test_order_report_intent_and_entities(self) -> None:
        question = "Show production status for SO 1028893 part 20003377"
        self.assertEqual(resolve_intent(question), "order_report")
        entities = resolve_entities(IntelligenceRequest(question=question))
        self.assertEqual(entities.order_no, "1028893")
        self.assertEqual(entities.part_no, "20003377")

    def test_routing_intent(self) -> None:
        self.assertEqual(resolve_intent("What is the MES routing for SO 1028893?"), "routing")

    def test_genealogy_intent(self) -> None:
        self.assertEqual(resolve_intent("Trace genealogy for SO 1028893"), "genealogy")

    def test_quality_intent(self) -> None:
        self.assertEqual(resolve_intent("Check FPY, WIP and material for SO 1028893 part 20003377"), "quality_wip_material")

    def test_ambiguous_question_is_unresolved(self) -> None:
        self.assertEqual(resolve_intent("Tell me about this"), "unresolved")


class EvidencePlanTests(unittest.TestCase):
    def test_timeline_requires_actual_production(self) -> None:
        plan = build_evidence_plan("production_timeline")
        self.assertIn("actual_production", plan.required)
        self.assertIn("genealogy", plan.optional)

    def test_quality_plan_keeps_material_separate(self) -> None:
        plan = build_evidence_plan("quality_wip_material")
        self.assertIn("quality", plan.required)
        self.assertIn("material", plan.required)


class OrchestrationTests(unittest.TestCase):
    def test_missing_order_does_not_guess_from_part(self) -> None:
        service = MESIntelligenceService()
        result = service.execute(
            IntelligenceRequest(
                question="Show production status for part 20003377",
                part_no="20003377",
            )
        )
        self.assertEqual(result.status, "needs_clarification")
        self.assertIn("order_no", " ".join(result.clarification))

    def test_part_search_calls_only_part_resolver(self) -> None:
        calls: list[tuple[str, str]] = []

        def find_orders(part_no: str) -> dict:
            calls.append(("find", part_no))
            return {"candidate_count": 1, "candidates": []}

        service = MESIntelligenceService(find_orders=find_orders)
        result = service.execute(
            IntelligenceRequest(
                question="Find orders for part 20003377",
                part_no="20003377",
            )
        )
        self.assertEqual(result.status, "completed")
        self.assertEqual(calls, [("find", "20003377")])
        self.assertIn("TRACE.SHOP_ORDER_HISTORY", result.provenance)

    def test_routing_is_read_only_and_preserves_planning_uncertainty(self) -> None:
        def routing(order_no: str, part_no: str) -> dict:
            return {"order_no": order_no, "part_no": part_no, "operations": [{"OPERATION_NO": 10}]}

        service = MESIntelligenceService(routing=routing)
        result = service.execute(
            IntelligenceRequest(
                question="What is the routing for SO 1028893 part 20003377?",
                order_no="1028893",
                part_no="20003377",
            )
        )
        self.assertEqual(result.status, "completed")
        self.assertTrue(result.read_only)
        self.assertTrue(any("does not prove execution" in item for item in result.uncertainty))


if __name__ == "__main__":
    unittest.main()
