from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp import orchestrator


class OrchestratorModuleTests(unittest.TestCase):
    def test_public_types_and_helpers_are_importable(self) -> None:
        self.assertTrue(callable(orchestrator.build_chain_plan))
        self.assertTrue(callable(orchestrator.advance_step))
        self.assertTrue(callable(orchestrator.fail_step))
        self.assertEqual(orchestrator.StepStatus.PENDING.value, "pending")
        self.assertEqual(orchestrator.ChainStatus.DRAFT.value, "draft")
        self.assertTrue(hasattr(orchestrator, "ChainPlan"))
        self.assertTrue(hasattr(orchestrator, "ChainStep"))
        self.assertTrue(hasattr(orchestrator, "ContextEnvelope"))

    def test_chain_plan_sorts_dependencies_before_dependents(self) -> None:
        plan = orchestrator.build_chain_plan(
            objective="verify orchestration structure",
            step_defs=(
                {"step_id": "second", "title": "Second", "tool_reference": "tool.b", "dependencies": ("first",)},
                {"step_id": "first", "title": "First", "tool_reference": "tool.a"},
            ),
        )

        self.assertEqual([step.step_id for step in plan.steps], ["first", "second"])
        self.assertEqual(plan.ready_steps[0].step_id, "first")
        self.assertEqual(plan.as_dict()["step_count"], 2)

    def test_result_summary_uses_balanced_braces(self) -> None:
        summary = orchestrator.ChainStep._summary({"rows": [], "count": 0})
        self.assertEqual(summary, "{rows=list, count=int} (keys: 2)")

    def test_empty_result_summary_is_none(self) -> None:
        self.assertIsNone(orchestrator.ChainStep._summary(None))


if __name__ == "__main__":
    unittest.main()
