from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.intelligence.graph import build_evidence_graph, detect_contradictions


class EvidenceGraphTests(unittest.TestCase):
    def test_missing_sources_are_not_contradictions(self) -> None:
        graph = build_evidence_graph(
            intent="order_report",
            evidence_plan={"required": ["identity", "planning_routing"], "optional": []},
            data={"evidence_matrix": {"identity": True, "planning": False, "actual_production": False}},
            provenance=("TRACE.SHOP_ORDER_HISTORY",),
        )
        self.assertEqual(graph.contradictions, ())
        self.assertEqual(graph.coverage["required_missing"], ["planning_routing"])

    def test_planning_and_production_can_coexist_without_contradiction(self) -> None:
        graph = build_evidence_graph(
            intent="order_report",
            evidence_plan={"required": ["identity", "planning_routing"], "optional": []},
            data={"evidence_matrix": {"identity": True, "planning": True, "actual_production": True}},
            provenance=("TRACE.SHOP_ORDER_HISTORY", "TRACE.V_PRODUCTION_PLAN", "TRACE.DATA_ICT"),
        )
        self.assertEqual(graph.contradictions, ())
        self.assertEqual(graph.confidence, "direct_order_evidence")

    def test_explicit_packing_conflict_is_reported(self) -> None:
        graph = build_evidence_graph(
            intent="order_report",
            evidence_plan={"required": ["identity"], "optional": []},
            data={
                "evidence_matrix": {"identity": True, "finished_packing": True},
                "state": "failed",
                "packed": True,
            },
            provenance=("TRACE.SHOP_ORDER_HISTORY", "TRACE.FINISHED_GOOD_PS"),
        )
        self.assertEqual([item.code for item in graph.contradictions], ["PACKING_STATE_CONFLICT"])
        self.assertEqual(graph.confidence, "conflicted")

    def test_genealogy_conflict_requires_explicit_fact(self) -> None:
        nodes = []
        graph = build_evidence_graph(
            intent="genealogy",
            evidence_plan={"required": ["identity", "genealogy"], "optional": []},
            data={
                "evidence_matrix": {"identity": True, "genealogy": True},
                "genealogy_conflict": True,
            },
            provenance=("TRACE.SHOP_ORDER_HISTORY", "TRACE.LINK_ORDER_PCB"),
        )
        self.assertEqual([item.code for item in graph.contradictions], ["GENEALOGY_CONFLICT"])


class ContradictionContractTests(unittest.TestCase):
    def test_empty_evidence_has_no_false_positive(self) -> None:
        nodes = build_evidence_graph(
            intent="order_report",
            evidence_plan={"required": ["identity"], "optional": []},
            data={},
            provenance=(),
        ).nodes
        self.assertEqual(detect_contradictions(nodes, {}), [])


if __name__ == "__main__":
    unittest.main()
