from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import _rows, order_station_history, so_timeline, so_station_throughput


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

# ──────────────────────────────────────────────────────────────────────
# DATA_REWORK and deterministic bounded-pagination regression tests
# ──────────────────────────────────────────────────────────────────────

def _event(source: str, event_time: str | None, key: int | str) -> dict:
    return {
        "SOURCE_TABLE": source,
        "ORDER_NO": "1023944",
        "BARCODE": str(key),
        "PART_NO": "20003377",
        "EVENT_TIME": event_time,
        "PAGINATION_KEY": key,
    }


class OrderStationHistoryPaginationTests(unittest.TestCase):
    def test_station_throughput_stays_unverified_without_approved_plan_bridge(self) -> None:
        with patch("mes_mcp.connectors.oracle_mes._rows") as rows:
            result = so_station_throughput("1023944", "BB")
        rows.assert_not_called()
        self.assertEqual(result["status"], "UNVERIFIED_SOURCE_EXCLUDED")
        self.assertEqual(result["rows"], [])
        self.assertIn("not verified", result["interpretation"])

    def test_equal_timestamps_page_by_unique_idx_without_skips(self) -> None:
        calls: list[tuple[str, dict]] = []

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            binds = binds or {}
            calls.append((sql, dict(binds)))
            if "TRACE.DATA_ICT" in sql:
                if "last_key" not in binds:
                    return [
                        _event("DATA_ICT", "2026-10-01T08:00:00", 1),
                        _event("DATA_ICT", "2026-10-01T08:00:00", 2),
                    ]
                if binds["last_key"] == 2:
                    return [_event("DATA_ICT", "2026-10-01T08:00:00", 3)]
            if "TRACE.FINISHED_GOOD_PS" in sql:
                if "last_key" not in binds:
                    return [
                        _event("FINISHED_GOOD_PS", "2026-10-01T08:00:00", "BC-1"),
                        _event("FINISHED_GOOD_PS", "2026-10-01T08:00:00", "BC-2"),
                    ]
                if binds["last_key"] == "BC-2":
                    return [_event("FINISHED_GOOD_PS", "2026-10-01T08:00:00", "BC-3")]
            return []

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=2, part_no="20003377")

        ict_events = [e for e in result["events"] if e["SOURCE_TABLE"] == "DATA_ICT"]
        packing_events = [e for e in result["events"] if e["SOURCE_TABLE"] == "FINISHED_GOOD_PS"]
        self.assertEqual([e["BARCODE"] for e in ict_events], ["1", "2", "3"])
        self.assertEqual([e["BARCODE"] for e in packing_events], ["BC-1", "BC-2", "BC-3"])
        self.assertTrue(all("PAGINATION_KEY" not in e for e in result["events"]))
        ict_status = next(s for s in result["source_status"] if s["source_table"] == "DATA_ICT")
        self.assertEqual(ict_status["event_count"], 3)
        self.assertEqual(ict_status["pages_fetched"], 2)
        self.assertEqual(ict_status["checkpoints"][0]["last_key"], "2")
        self.assertTrue(ict_status["checkpoints"][0]["more_available"])
        self.assertTrue(ict_status["checkpoints"][1]["complete"])
        ict_second_page = next(b for sql, b in calls if "TRACE.DATA_ICT" in sql and "last_key" in b)
        ict_second_sql = next(sql for sql, b in calls if "TRACE.DATA_ICT" in sql and "last_key" in b)
        self.assertEqual(ict_second_page["last_key"], 2)
        self.assertIn("INPUT_DATE = :LAST_DATE AND IDX > :LAST_KEY", ict_second_sql.upper())
        packing_second_sql = next(sql for sql, b in calls if "TRACE.FINISHED_GOOD_PS" in sql and "last_key" in b)
        self.assertIn("DATE_OF_PACKING = :LAST_DATE AND BARCODE > :LAST_KEY", packing_second_sql.upper())
        self.assertFalse(result["truncated"])

    def test_data_rework_select_uses_only_verified_columns(self) -> None:
        captured: list[str] = []

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            if "TRACE.DATA_REWORK" in sql:
                captured.append(sql)
            return []

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=10, part_no="20003377")

        sql = captured[0]
        self.assertIn("CAST(NULL AS VARCHAR2(50)) AS MACHINE_ID", sql.upper())
        self.assertIn("CAST(NULL AS VARCHAR2(50)) AS STATUS", sql.upper())
        self.assertIn("AREA", sql.upper())
        self.assertIn("NG_CODE", sql.upper())
        self.assertIn("BLOCK_STATUS", sql.upper())
        self.assertNotIn("MACHINE_ID", sql.upper().split("FROM TRACE.DATA_REWORK", 1)[1])
        self.assertNotIn("STATUS", sql.upper().split("FROM TRACE.DATA_REWORK", 1)[1])
        self.assertFalse(result["truncated"])

    def test_partial_source_error_keeps_prior_page_and_marks_timeline_incomplete(self) -> None:
        calls = 0

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            nonlocal calls
            if "TRACE.DATA_REWORK" not in sql:
                return []
            calls += 1
            if calls == 1:
                return [_event("DATA_REWORK", "2026-10-01T08:00:00", 17)]
            raise RuntimeError('ORA-00904: "STATUS": invalid identifier')

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=1)

        rework = next(s for s in result["source_status"] if s["source_table"] == "DATA_REWORK")
        self.assertEqual(rework["status"], "partial_query_error")
        self.assertEqual(rework["event_count"], 1)
        self.assertTrue(rework["truncated"])
        self.assertIn("ORA-00904", rework["error_detail"])
        self.assertTrue(result["truncated"])
        self.assertEqual(len([e for e in result["events"] if e["SOURCE_TABLE"] == "DATA_REWORK"]), 1)
        self.assertTrue(any(cp.get("error") for cp in rework["checkpoints"]))

    def test_page_size_validation_is_bounded(self) -> None:
        with self.assertRaises(ValueError):
            order_station_history("1023944", limit=0)
        with self.assertRaises(ValueError):
            order_station_history("1023944", limit=251)
        with self.assertRaises(ValueError):
            _rows("SELECT 1", limit=0)

    def test_data_rework_empty_returns_ok_not_error(self) -> None:
        """DATA_REROW empty should report status='empty', not an error."""
        captured: list[str] = []

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            if "TRACE.DATA_REWORK" in sql:
                captured.append(sql)
            return []

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=10, part_no="20003377")

        rework = next(s for s in result["source_status"] if s["source_table"] == "DATA_REWORK")
        self.assertEqual(rework["status"], "empty")
        self.assertFalse(rework["truncated"])
        self.assertTrue(rework["complete"])
        self.assertEqual(len(result["events"]), 0)

    def test_cursor_advances_on_equal_timestamp_with_tie_break_key(self) -> None:
        """When two sources share the same event_time, pagination must advance by the key column."""
        page = [
            _event("DATA_ICT", "2026-10-01T08:00:00", 1),
            _event("DATA_ICT", "2026-10-01T08:00:00", 2),
        ]

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            if "TRACE.DATA_ICT" not in sql:
                return []
            if "last_date" not in (binds or {}):
                return page
            return [_event("DATA_ICT", "2026-10-01T08:00:00", 3)]

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=2, part_no="20003377")

        ict_status = next(s for s in result["source_status"] if s["source_table"] == "DATA_ICT")
        self.assertEqual(ict_status["event_count"], 3)
        self.assertEqual(ict_status["event_count"], 3)

    def test_terminal_completion_when_page_underflows(self) -> None:
        """When a page returns fewer rows than limit, pagination must stop."""
        call_num = [0]

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            if "TRACE.DATA_ICT" not in sql:
                return []
            call_num[0] += 1
            if call_num[0] == 1:
                return [_event("DATA_ICT", f"2026-10-01T{h:02d}:00:00", i + 1)
                        for i, h in enumerate(range(8, 8 + limit))]
            return [_event("DATA_ICT", "2026-10-01T18:00:00", limit + 1)]

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=10, part_no="20003377")

        ict_status = next(s for s in result["source_status"] if s["source_table"] == "DATA_ICT")
        self.assertTrue(ict_status["checkpoints"][1]["complete"])
        self.assertFalse(ict_status["truncated"])

    def test_source_timeout_marked_query_error(self) -> None:
        """A timeout on one source must mark query_error and truncate the timeline."""
        call_num = [0]

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            call_num[0] += 1
            if "TRACE.DATA_ICT" in sql:
                raise TimeoutError("connection timed out")
            return []

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=10, part_no="20003377")

        ict_status = next(s for s in result["source_status"] if s["source_table"] == "DATA_ICT")
        self.assertEqual(ict_status["status"], "query_error")
        self.assertTrue(ict_status["truncated"])
        self.assertTrue(result["truncated"])
        self.assertFalse(result["complete"])

    def test_deduplication_prevents_cross_page_duplicates(self) -> None:
        """Identical pagination keys across pages must not produce duplicates."""
        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            if "TRACE.DATA_ICT" not in sql:
                return []
            if "last_date" not in (binds or {}):
                return [_event("DATA_ICT", "2026-10-01T08:00:00", i) for i in range(1, 4)]
            return [
                _event("DATA_ICT", "2026-10-01T08:00:00", 3),
                _event("DATA_ICT", "2026-10-01T09:00:00", 4),
            ]

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=3, part_no="20003377")

        ict_events = [e for e in result["events"] if e.get("SOURCE_TABLE") == "DATA_ICT"]
        event_keys = [e.get("BARCODE") for e in ict_events]
        self.assertEqual(len(event_keys), len(set(event_keys)),
                         f"Duplicate source-key values found: {event_keys}")

    def test_checkpoint_metadata_carries_complete_flag(self) -> None:
        """Each checkpoint must include a complete flag indicating pagination exhaustion."""
        call_num = [0]

        def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
            if "TRACE.DATA_ICT" not in sql:
                return []
            call_num[0] += 1
            if call_num[0] == 1:
                return [_event("DATA_ICT", "2026-10-01T08:00:00", 1)]
            return []

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=fake_rows):
            result = order_station_history("1023944", limit=5, part_no="20003377")

        ict_status = next(s for s in result["source_status"] if s["source_table"] == "DATA_ICT")
        cp = ict_status["checkpoints"][0]
        self.assertTrue(cp["complete"])
        self.assertIn("more_available", cp)
