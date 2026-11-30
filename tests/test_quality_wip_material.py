from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import so_material_transfer_evidence, so_quality_wip_material


class QualityWipMaterialTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_material_transfer_is_evidence_not_readiness(self, rows):
        rows.return_value = [
            {
                "COMPONENT_PART_NO": "C-001",
                "LOT_BATCH_NO": "LOT-1",
                "QUANTITY": 10,
            }
        ]
        result = so_material_transfer_evidence("1028893", "20003377")
        self.assertEqual(result["sources"]["MATERIAL_TRANSFER"]["status"], "ok")
        self.assertIn("not by themselves prove current line-side readiness", result["interpretation"])

    @patch("mes_mcp.connectors.oracle_mes.station_fpy_by_mapped_orders")
    @patch("mes_mcp.connectors.oracle_mes.so_material_transfer_evidence")
    @patch("mes_mcp.connectors.oracle_mes.so_station_remaining")
    @patch("mes_mcp.connectors.oracle_mes.so_station_wip_by_routing")
    def test_snapshot_keeps_quality_wip_material_scopes_separate(
        self,
        wip,
        remaining,
        material,
        fpy,
    ):
        wip.return_value = {"rows": [{"station": "ICT", "waiting_qty": 2}]}
        remaining.return_value = {"rows": [{"station": "ICT", "remaining_qty": 2}]}
        material.return_value = {"sources": {
            "MATERIAL_TRANSFER": {"status": "empty", "truncated": False},
            "MATERIAL_TRANSFER_BB": {"status": "empty", "truncated": False},
        }}
        fpy.return_value = {
            "mapped_orders": [],
            "target_order_no": "1028893",
            "query_completeness": {"page_exhausted": True, "scope_complete": True},
        }

        result = so_quality_wip_material("1028893", "20003377", ["ICT"])

        self.assertIn("quality", result)
        self.assertIn("wip", result)
        self.assertIn("material", result)
        self.assertTrue(result["evidence_rules"]["material_transfer_is_not_automatic_readiness"])
        self.assertEqual(result["wip"]["routing"]["rows"][0]["waiting_qty"], 2)


if __name__ == "__main__":
    unittest.main()
