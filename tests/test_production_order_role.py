from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.intelligence.models import IntelligenceRequest
from mes_mcp.intelligence.roles.production_order import ProductionOrderRole


class RoleAttributeTests(unittest.TestCase):
    """Verify the role contract identifiers and provenance tuple."""

    def test_role_id(self) -> None:
        self.assertEqual(ProductionOrderRole.role_id, "production_order")

    def test_supports_intent(self) -> None:
        self.assertEqual(ProductionOrderRole.supports_intent, "order_report")

    def test_provenance_includes_order_master_mes_mapping_and_execution_sources(self) -> None:
        expected = (
            "TRACE.MV_PP_ORDER",
            "TRACE.SHOP_ORDER_HISTORY",
            "TRACE.SAP_OPERATION_LIST",
            "TRACE.ROUTING",
            "TRACE.ROUTING_STATION",
            "TRACE.LINK_ORDER_PCB",
            "TRACE.DATA_*",
            "TRACE.FINISHED_GOOD_PS",
        )
        role = ProductionOrderRole(report=lambda o, p: {})
        self.assertEqual(role.provenance, expected)
        self.assertIsInstance(role.provenance, tuple)


class InvokeTests(unittest.TestCase):
    """Verify the invoke adapter forwards args and passes through data."""

    def test_invoke_forwards_exact_args_and_returns_data_unchanged(self) -> None:
        captured: list[tuple[str, str | None]] = []

        def report(order_no: str, part_no: str | None) -> dict:
            captured.append((order_no, part_no))
            return {"status": "completed", "order_no": order_no}

        role = ProductionOrderRole(report=report)
        result = role.invoke("1028893", "20003377")

        self.assertEqual(captured, [("1028893", "20003377")])
        self.assertEqual(result, {"status": "completed", "order_no": "1028893"})

    def test_exception_from_report_propagates_unchanged(self) -> None:
        def report(_o: str, _p: str | None) -> dict:
            raise ValueError("simulated DB timeout")

        role = ProductionOrderRole(report=report)
        with self.assertRaises(ValueError) as ctx:
            result = role.invoke("1028893", "20003377")
        self.assertIsInstance(ctx.exception, ValueError)


class ServiceDelegationTests(unittest.TestCase):
    """Verify MESIntelligenceService delegates order_report to the injected production_order role."""

    def test_service_delegates_and_preserves_read_only_with_uncertainty(self) -> None:
        from mes_mcp.intelligence.service import MESIntelligenceService

        expected_data = {"status": "completed", "summary": "so-123"}
        provenance_items = (
            "TRACE.MV_PP_ORDER",
            "TRACE.SHOP_ORDER_HISTORY",
            "TRACE.SAP_OPERATION_LIST",
            "TRACE.ROUTING",
            "TRACE.ROUTING_STATION",
            "TRACE.LINK_ORDER_PCB",
            "TRACE.DATA_*",
            "TRACE.FINISHED_GOOD_PS",
        )

        def stub_report(order_no: str, part_no: str | None) -> dict:
            self.assertEqual(order_no, "1028893")
            self.assertEqual(part_no, "20003377")
            return expected_data

        role = ProductionOrderRole(report=stub_report)
        service = MESIntelligenceService(production_order_role=role)
        result = service.execute(
            IntelligenceRequest(
                question="What is the status for SO 1028893 part 20003377?",
                order_no="1028893",
                part_no="20003377",
            )
        )

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.data, expected_data)
        self.assertEqual(result.provenance, provenance_items)
        self.assertTrue(result.read_only)
        self.assertTrue(any("does not prove execution" in u for u in result.uncertainty))


class ServiceErrorHandlingTests(unittest.TestCase):
    """Verify that exceptions from the production_order role propagate as source_error."""

    def test_service_returns_source_error_when_wrapped_report_raises_value_error(self) -> None:
        from mes_mcp.intelligence.service import MESIntelligenceService

        def failing_report(_o: str, _p: str | None) -> dict:
            raise ValueError("simulated DB timeout")

        role = ProductionOrderRole(report=failing_report)
        service = MESIntelligenceService(production_order_role=role)
        result = service.execute(
            IntelligenceRequest(
                question="Show status for SO 1028893 part 20003377?",
                order_no="1028893",
                part_no="20003377",
            )
        )

        self.assertEqual(result.status, "source_error")
        self.assertEqual(result.data.get("error_type"), ValueError.__name__)


if __name__ == "__main__":
    unittest.main()
