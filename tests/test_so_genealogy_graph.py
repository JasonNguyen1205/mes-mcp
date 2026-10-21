from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import resolve_so_genealogy


class SoGenealogyGraphTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_resolves_verified_multi_hop_order_graph(self, rows):
        rows.side_effect = [
            [{"ORDER_NO_FA": "1001", "PART_NO_FA": "FG-1",
              "ORDER_NO_PCBA": "2001", "PART_NO_PCBA": "PCBA-1"}],
            [{"ORDER_NO_FA": "3001", "PART_NO_FA": "FG-2",
              "ORDER_NO_PCBA": "2001", "PART_NO_PCBA": "PCBA-1"}],
            [],
        ]

        result = resolve_so_genealogy("1001", max_depth=5, max_nodes=10)

        self.assertTrue(result["verified"])
        self.assertEqual(result["linked_orders"], ["2001", "3001"])
        self.assertEqual(result["node_depth"]["3001"], 2)
        self.assertEqual(result["edges"][0]["evidence_type"], "direct_genealogy")
        self.assertEqual(result["edges"][1]["evidence_type"], "transitive_genealogy")
        self.assertEqual(result["edges"][0]["source_table"], "TRACE.MES_INTERNAL_UID")
        self.assertEqual(result["fallback_serial_evidence"]["TRACE.LINK_BARCODE_HOUSING"]["status"],
                         "not_needed_primary_source_resolved")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_graph_respects_node_limit_without_inventing_nodes(self, rows):
        rows.return_value = [
            {"ORDER_NO_FA": "1001", "PART_NO_FA": "FG-1",
             "ORDER_NO_PCBA": "2001", "PART_NO_PCBA": "P1"},
            {"ORDER_NO_FA": "1001", "PART_NO_FA": "FG-1",
             "ORDER_NO_PCBA": "2002", "PART_NO_PCBA": "P2"},
        ]

        result = resolve_so_genealogy("1001", max_depth=2, max_nodes=2)

        self.assertEqual(result["linked_orders"], ["2001"])
        self.assertTrue(result["truncated"])
        self.assertEqual(result["source_status"]["TRACE.MES_INTERNAL_UID"]["status"], "rows")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_housing_and_panel_are_fallback_evidence_not_guessed_order_edges(self, rows):
        rows.side_effect = [
            [],
            [{"ORDER_NO": "1001", "PART_NO": "FG-1", "FRIWO_BARCODE": "INTERNAL-X",
              "CUSTOMER_BARCODE": "CUSTOMER-X", "DATE_OF_LINK": "2026-10-01"}],
            [{"ORDER_NO": "1001", "PART_NO": "PCBA-1", "PANEL_BARCODE": "PANEL-X",
              "PANEL_BARCODE2": None, "PCB_BARCODE": "PCB-X", "DATE_OF_LINK": "2026-10-01"}],
        ]

        result = resolve_so_genealogy("1001")

        self.assertFalse(result["verified"])
        self.assertEqual(result["linked_orders"], [])
        self.assertEqual(result["fallback_serial_evidence"]["TRACE.LINK_BARCODE_HOUSING"]["count"], 1)
        self.assertEqual(result["fallback_serial_evidence"]["TRACE.LINK_BARCODE_PANEL"]["count"], 1)
        self.assertEqual(result["edges"], [])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_source_error_is_not_reported_as_empty(self, rows):
        rows.side_effect = [RuntimeError("connection failed"), [], []]

        result = resolve_so_genealogy("1001")

        self.assertEqual(result["source_status"]["TRACE.MES_INTERNAL_UID"]["status"], "error")
        self.assertFalse(result["verified"])
        self.assertEqual(result["linked_orders"], [])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_node_limit_is_bounded(self, rows):
        rows.side_effect = [
            [{"ORDER_NO_FA": "1001", "PART_NO_FA": "FG-1",
              "ORDER_NO_PCBA": "2001", "PART_NO_PCBA": "P1"}],
        ]

        result = resolve_so_genealogy("1001", max_nodes=2)

        self.assertEqual(result["linked_orders"], ["2001"])
        self.assertFalse(result["truncated"])


if __name__ == "__main__":
    unittest.main()
