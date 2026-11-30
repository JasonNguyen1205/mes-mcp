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
    def test_timeline_uses_stable_keyset_cursor_and_detects_more_rows(self, rows):
        rows.return_value = [
            {"ID": 30, "CURSOR_START_EVENT": "2026-11-26T10:00:00", "START_EVENT": "2026-11-26T10:00:00"},
            {"ID": 29, "CURSOR_START_EVENT": "2026-11-26T09:00:00", "START_EVENT": "2026-11-26T09:00:00"},
            {"ID": 28, "CURSOR_START_EVENT": "2026-11-26T08:00:00", "START_EVENT": "2026-11-26T08:00:00"},
        ]
        result = line_timeline("FA-01", limit=2)
        self.assertEqual(result["row_count"], 2)
        self.assertFalse(result["page_exhausted"])
        self.assertTrue(result["cursor_key_unique"])
        self.assertEqual(result["next_cursor"]["after_id"], 29)
        self.assertIn("ORDER BY NVL(start_event", rows.call_args.args[0])
        self.assertEqual(rows.call_args.args[2], 3)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_timeline_applies_cursor_and_exact_overlap_window(self, rows):
        rows.return_value = []
        result = line_timeline(
            "FA-01",
            limit=250,
            date_from="2026-11-25 06:00:00",
            date_to="2026-11-26 06:00:00",
            after_start_event="2026-11-25 05:00:00",
            after_id=123,
        )
        sql, binds, limit = rows.call_args.args[:3]
        self.assertIn("after_start_event", sql)
        self.assertIn("after_id", sql)
        self.assertIn("end_event IS NULL OR end_event >", sql)
        self.assertEqual(binds["after_id"], 123)
        self.assertEqual(binds["window_start"], "2026-11-25 06:00:00.000000")
        self.assertEqual(limit, 251)
        self.assertTrue(result["page_exhausted"])

    def test_timeline_rejects_half_cursor(self):
        with self.assertRaisesRegex(ValueError, "supplied together"):
            line_timeline("FA-01", after_id=123)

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
