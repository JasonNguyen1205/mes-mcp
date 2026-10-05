from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import (
    _identifier, SAP_OBJECTS, order_component_requirements,
    material_procurement_evidence, material_readiness_evidence,
    order_material_staging_readiness,
)

class SapMcpAllowlistTests(unittest.TestCase):
    def test_known_standard_and_custom_objects(self):
        self.assertEqual(_identifier("resb"), "RESB")
        self.assertEqual(_identifier("zfwvn_po_sched"), "ZFWVN_PO_SCHED")

    def test_rejects_unapproved_object(self):
        with self.assertRaises(ValueError):
            _identifier("USR02")

    def test_rejects_injection(self):
        with self.assertRaises(ValueError):
            _identifier("RESB WHERE 1=1")

    def test_allowlist_is_not_empty(self):
        self.assertIn("EKBE", SAP_OBJECTS)
        self.assertIn("MARD", SAP_OBJECTS)
        self.assertIn("MCHB", SAP_OBJECTS)

    def test_inventory_rejects_empty_explicit_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory([])

    def test_inventory_rejects_oversized_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory(sorted(SAP_OBJECTS)[:11])

    def test_component_query_uses_bound_ifs_order(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[{"ORDER_NO": "IFS-1"}]) as rows:
            result = order_component_requirements("IFS-1")
        self.assertEqual(result["rows"], [{"ORDER_NO": "IFS-1"}])
        self.assertEqual(rows.call_args.args[1], {"order_no": "IFS-1"})
        self.assertIn("IFS ORDER_NO", result["order_no_semantics"])

    def test_procurement_does_not_claim_eta_or_allocation(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]):
            result = material_procurement_evidence("MAT-1")
        self.assertEqual(result["allocation_status"], "NOT_PROVEN_TO_PRODUCTION_ORDER")
        self.assertIn("do not label as ETD/ETA", result["date_semantics"])

    def test_readiness_stays_unverified(self):
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements",
                   return_value={"rows": [{"COMP_PART_NO": "MAT-1"}], "order_no": "IFS-1"}), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]), \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "NOT_FOUND"}):
            result = material_readiness_evidence("IFS-1")
        self.assertEqual(result["procurement_readiness"], "UNVERIFIED")
        self.assertEqual(result["mes_line_staging"]["staging_status"], "NOT_FOUND")
        self.assertIn("no PO-to-order allocation by material number alone", result["excluded_claims"])

    def test_staging_readiness_uses_final_destination_receipt(self):
        mocked = [
            [{"ORDER_NO": "IFS-1", "AUFNR": "0001", "PART_NO": "FG", "DEPARTMENT_NO": "V3500",
              "NEED_DATE": None, "REVISED_START_DATE": None, "OBJSTATE": "Released",
              "AUFNR_VARIANTS": 1, "PART_VARIANTS": 1, "DEPARTMENT_VARIANTS": 1}],
            [{"ORDER_NO": "IFS-1", "PART_NO": "FG", "COMP_PART_NO": "MAT-1", "COMP_PART_DESCR": "Part",
              "UOM": "ST", "OPTIONAL_PART": 0, "REQUIRED_QTY": 10, "IFS_ISSUED_QTY": 0,
              "SOURCE_ROWS": 1, "COMPONENT_DUE_DATE": None}],
            [{"ORDER_NO": "IFS-1", "PART_NO": "FG", "COMPONENT_PART_NO": "MAT-1",
              "BB_RECEIVED_QTY": 6, "MI_RECEIVED_QTY": 0, "WHS_PICKING_QTY": 10,
              "IC_RECEIVED_QTY": 0, "MARKET_TRANSFERRED_QTY": 0, "TRANSFER_COUNT": 2,
              "LAST_TRANSFER_AT": None, "LAST_RECEIVE_AT": None}],
        ]
        with patch("mes_mcp.connectors.sap_oracle._rows", side_effect=mocked):
            result = order_material_staging_readiness("IFS-1")
        self.assertEqual(result["staging_status"], "NOT_READY")
        self.assertEqual(result["component_summary"]["in_progress"], 1)
        self.assertEqual(result["components"][0]["gap_to_destination_qty"], 4)

if __name__ == "__main__":
    unittest.main()
