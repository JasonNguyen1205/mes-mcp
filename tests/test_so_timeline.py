from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import so_timeline


class SoTimelineTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    @patch("mes_mcp.connectors.oracle_mes.line_current_state")
    @patch("mes_mcp.connectors.oracle_mes.order_station_history")
    @patch("mes_mcp.connectors.oracle_mes.resolve_so_genealogy")
    @patch("mes_mcp.connectors.oracle_mes.resolve_so_routing")
    def test_unified_timeline_preserves_evidence_types(
        self,
        routing,
        genealogy,
        station_history,
        line_state,
        rows,
    ):
        routing.return_value = {
            "operations": [
                {
                    "OPERATION_NO": 10,
                    "PLAN_START_TIME": "2026-10-01 08:00:00",
                    "PLAN_FINISHED_TIME": "2026-10-01 09:00:00",
                }
            ]
        }
        genealogy.return_value = {"verified": True, "linked_orders": ["2001"]}
        station_history.return_value = {
            "events": [
                {
                    "SOURCE_TABLE": "DATA_ICT",
                    "EVENT_TIME": "2026-10-01 08:30:00",
                },
                {
                    "SOURCE_TABLE": "FINISHED_GOOD_PS",
                    "EVENT_TIME": "2026-10-01 10:00:00",
                },
            ],
            "source_status": [],
            "event_count_fetched": 2,
            "truncated": False,
        }
        line_state.return_value = {
            "rows": [
                {
                    "ORDER_NO": "1028893",
                    "OPERATION_NO": 10,
                    "LAST_UPDATE": "2026-10-01 08:45:00",
                }
            ]
        }
        rows.return_value = [
            {
                "SOURCE": "CURRENT",
                "DATE_OF_PACKING": "2026-10-01 10:00:00",
                "BARCODE": "SN",
            }
        ]

        result = so_timeline("1028893", "20003377")

        self.assertEqual(result["event_count"], 5)
        self.assertEqual(
            [event["event_type"] for event in result["events"]],
            [
                "routing_planned_start",
                "station_actual",
                "line_current_state",
                "routing_planned_finish",
                "finished_packing",
            ],
        )
        self.assertEqual(
            result["events"][1]["evidence_type"],
            "actual_production",
        )
        self.assertTrue(result["evidence_rules"]["planning_is_not_execution"])


if __name__ == "__main__":
    unittest.main()
