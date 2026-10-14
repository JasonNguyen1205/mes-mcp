from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import (
    line_current_state,
    line_events,
    line_output,
    line_timeline,
)


class LineControlTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_current_state_preserves_order_no_wip(self, rows):
        rows.return_value = [
            {
                "ORDER_NO": "1028893",
                "ORDER_NO_WIP": "1029001",
                "LINE": "L01",
                "STATE": "Productive",
            }
        ]
        result = line_current_state(order_no="1028893")
        self.assertEqual(result["source"], "LINECONTROL.LINE_LAST_STATE")
        self.assertEqual(result["rows"][0]["ORDER_NO_WIP"], "1029001")
        self.assertIn("not collapsed", result["note"])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_events_mark_order_id_as_line_control_bridge(self, rows):
        rows.return_value = [{"ORDER_ID": 123, "LINE_ID": 7, "STATE_ID": 2}]
        result = line_events(order_id=123)
        self.assertEqual(result["rows"][0]["ORDER_ID"], 123)
        self.assertIn("numeric ORDER_ID", result["order_id_semantics"])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_timeline_uses_line_timeline_by_line(self, rows):
        rows.return_value = [{"LINE_DESCRIPTION": "FA-01", "START_EVENT": "2026-10-05"}]
        result = line_timeline("FA-01")
        self.assertEqual(result["source"], "LINECONTROL.V_TIMELINE_BY_LINE")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_output_exposes_actual_and_target_pph(self, rows):
        rows.return_value = [
            {
                "LINE_ID": 7,
                "ACTUAL_PCS_PER_HOUR": 100,
                "TARGET_PCS_PER_HOUR": 120,
            }
        ]
        result = line_output(line_id=7)
        self.assertEqual(result["rows"][0]["ACTUAL_PCS_PER_HOUR"], 100)
        self.assertEqual(result["rows"][0]["TARGET_PCS_PER_HOUR"], 120)


if __name__ == "__main__":
    unittest.main()
