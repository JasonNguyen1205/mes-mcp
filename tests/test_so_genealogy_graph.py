from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import resolve_so_genealogy


class SoGenealogyGraphTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_resolves_verified_multi_hop_order_graph(self, rows):
        rows.side_effect = [
            [
                {
                    "ORDER_NO": "1001",
                    "CHILD_ORDER_NO": "2001",
                    "LINK_SOURCE": "LINK_ORDER_PCB",
                }
            ],
            [
                {
                    "ORDER_NO": "2001",
                    "CHILD_ORDER_NO": "3001",
                    "LINK_SOURCE": "LINK_ORDER_PCB",
                }
            ],
            [],
        ]

        result = resolve_so_genealogy("1001", max_depth=5, max_nodes=10)

        self.assertTrue(result["verified"])
        self.assertEqual(result["linked_orders"], ["2001", "3001"])
        self.assertEqual(result["node_depth"]["3001"], 2)
        self.assertEqual(result["edges"][0]["evidence_type"], "direct_genealogy")
        self.assertEqual(result["edges"][1]["evidence_type"], "transitive_genealogy")
        self.assertEqual(result["unit_serial_path"], "not_resolved")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_graph_respects_node_limit_without_inventing_edges(self, rows):
        rows.return_value = [
            {
                "ORDER_NO": "1001",
                "CHILD_ORDER_NO": "2001",
                "LINK_SOURCE": "LINK_ORDER_PCB",
            },
            {
                "ORDER_NO": "1001",
                "CHILD_ORDER_NO": "2002",
                "LINK_SOURCE": "LINK_ORDER_PCB",
            },
        ]

        result = resolve_so_genealogy("1001", max_depth=2, max_nodes=2)

        self.assertEqual(result["linked_orders"], ["2001"])
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["edges"]), 2)
        self.assertEqual(result["genealogy_source"], "TRACE.LINK_ORDER_PCB")


if __name__ == "__main__":
    unittest.main()
