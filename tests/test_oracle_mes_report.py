from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.connectors.oracle_mes import (
    _mes_shift_window,
    _report_markdown,
    _route_test_sources_by_part,
    daily_production_report,
    deliver_daily_production_report,
    write_daily_production_report,
)

_FG_ROWS = [
    {"LINE_ID": 8, "LINE_NAME": "Assembly 4", "ORDER_NO": "1030176", "PART_NO": "20007771", "UNITS": 3414, "BOXES": 29},
    {"LINE_ID": 8, "LINE_NAME": "Assembly 4", "ORDER_NO": "1030000", "PART_NO": "x", "UNITS": 396, "BOXES": 9},
    {"LINE_ID": 7, "LINE_NAME": "Assembly 3", "ORDER_NO": "1030654", "PART_NO": "01960037", "UNITS": 3119, "BOXES": 20},
]
_SMD_ROWS = [
    {"LINE_ID": 163, "LINE_NAME": "Line 4", "PANELS": 1450, "ORDERS": 2},
    {"LINE_ID": 161, "LINE_NAME": "Line 2", "PANELS": 1400, "ORDERS": 1},
]


class ShiftWindowTests(unittest.TestCase):
    def test_window_is_06_to_06(self) -> None:
        w_from, w_to = _mes_shift_window("2026-10-02")
        self.assertEqual(w_from.isoformat(sep=" "), "2026-10-02 06:00:00")
        self.assertEqual(w_to.isoformat(sep=" "), "2026-10-03 06:00:00")

    def test_window_rejects_bad_date(self) -> None:
        with self.assertRaises(ValueError):
            _mes_shift_window("02-10-2026")


class DailyReportTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_report_aggregates_fg_and_smt(self, rows) -> None:
        rows.side_effect = [_FG_ROWS, _SMD_ROWS]
        report = daily_production_report("2026-10-02")
        fg = report["finished_good"]
        self.assertEqual(fg["units"], 6929)
        self.assertEqual(fg["boxes"], 58)
        self.assertEqual(fg["orders"], 3)
        top_line = fg["by_line"][0]
        self.assertEqual(top_line["LINE_ID"], 8)
        self.assertEqual(top_line["units"], 3810)
        self.assertEqual(report["smt"]["panels"], 2850)
        self.assertEqual(report["window_start"], "2026-10-02 06:00:00")
        self.assertTrue(report["source_authority"]["live_query"])
        self.assertFalse(report["source_authority"]["rag_used_for_figures"])
        self.assertEqual(rows.call_args_list[0].args[1]["w_from"].isoformat(sep=" "), "2026-10-02 06:00:00")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_report_defaults_to_yesterday(self, rows) -> None:
        rows.side_effect = [[{"TODAY": "2026-10-03"}], _FG_ROWS, _SMD_ROWS]
        report = daily_production_report()
        self.assertEqual(report["report_date"], "2026-10-02")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_report_records_source_failure_as_lower_bound(self, rows) -> None:
        rows.side_effect = [RuntimeError("boom"), _SMD_ROWS]
        report = daily_production_report("2026-10-02")
        self.assertEqual(report["data_source_status"]["finished_good"], "RuntimeError")
        self.assertTrue(any("lower bound" in note for note in report["notes"]))

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_write_report_creates_markdown(self, rows) -> None:
        rows.side_effect = [_FG_ROWS, _SMD_ROWS]
        with tempfile.TemporaryDirectory() as tmp:
            result = write_daily_production_report("2026-10-02", output_dir=tmp)
            path = Path(result["written_to"])
            self.assertTrue(path.is_file())
            self.assertEqual(path.name, "daily_production_2026-10-02.md")
            self.assertIn("Daily Production Report — 2026-10-02", path.read_text(encoding="utf-8"))


    def test_report_uses_route_flags_to_separate_ate_fpy_from_prepotting_collection(self) -> None:
        fg_rows = [
            {
                "LINE_ID": 2, "LINE_NAME": "Assembly 2",
                "ORDER_NO": "1001", "PART_NO": "P-ATE",
                "UNITS": 10, "BOXES": 1,
            },
            {
                "LINE_ID": 2, "LINE_NAME": "Assembly 2",
                "ORDER_NO": "1002", "PART_NO": "P-PRE",
                "UNITS": 8, "BOXES": 1,
            },
        ]
        route_rows = [
            {
                "PART_NO": "P-ATE", "REVISION": "1",
                "STATION_ID": 20, "STATION_IDX": 20,
                "STATION_CONTRACT": 7, "STATION_NAME": "ATE",
                "STATION_TABLE_NAME": "DATA_ATE",
                "FP_CALCULATE": 1, "COLLECT_DATA_FLAG": 1,
            },
            {
                "PART_NO": "P-PRE", "REVISION": "1",
                "STATION_ID": 41, "STATION_IDX": 41,
                "STATION_CONTRACT": 7, "STATION_NAME": "PRE-POTTING",
                "STATION_TABLE_NAME": "DATA_ATE_PRE_POTTING",
                "FP_CALCULATE": 0, "COLLECT_DATA_FLAG": 1,
            },
        ]

        def rows(sql, binds=None, limit=None, timeout_ms=None):
            normalized = sql.upper()
            if "FROM TRACE.FINISHED_GOOD_PS" in normalized:
                return fg_rows
            if "FROM TRACE.SEMI_GOOD_SMD" in normalized:
                return []
            if "FROM TRACE.ROUTING R" in normalized:
                self.assertIn("ON RS.IDX = R.STATION_ID", normalized)
                return route_rows
            if "FROM TRACE.LINK_ORDER_PCB" in normalized:
                return []
            if "FROM TRACE.DATA_ATE_PRE_POTTING" in normalized:
                return [{
                    "ORDER_NO": "1002", "PART_NO": "P-PRE",
                    "EVENT_ROWS": 12, "DISTINCT_UNITS": 10,
                    "MACHINE_COUNT": 1,
                    "FIRST_INPUT": "2026-10-02 07:00:00",
                    "LAST_INPUT": "2026-10-02 09:00:00",
                }]
            self.fail(f"Unexpected query in route-aware report test: {sql[:160]}")

        fpy_result = {
            "fpy_by_order": [{
                "order_no": "1001",
                "is_target_order": True,
                "source_status": "rows",
                "station_results": [{
                    "units_tested": 10,
                    "first_pass_units": 10,
                    "first_fail_units": 0,
                }],
            }],
            "query_completeness": {
                "page_exhausted": True,
                "scope_complete": True,
                "source_errors": [],
            },
        }
        with (
            patch("mes_mcp.connectors.oracle_mes._rows", side_effect=rows),
            patch(
                "mes_mcp.connectors.oracle_mes.station_fpy_by_mapped_orders",
                return_value=fpy_result,
            ) as station_fpy,
        ):
            report = daily_production_report("2026-10-02")

        population = report["fpy_population"]
        self.assertEqual(population["status"], "complete")
        self.assertEqual(population["orders_checked"], 2)
        self.assertEqual(population["orders_applicable_to_ate_fpy"], 1)
        self.assertEqual(population["orders_with_ate_data"], 1)
        self.assertEqual(population["orders_without_ate_data"], [])
        self.assertEqual(len(population["orders_not_applicable_to_ate_fpy"]), 1)
        self.assertEqual(population["orders_not_applicable_to_ate_fpy"][0]["order_no"], "1002")
        self.assertEqual(population["orders_with_pre_potting_data"], 1)
        self.assertEqual(population["orders_without_pre_potting_data"], [])
        self.assertTrue(population["query_completeness"]["route_mapping"]["scope_complete"])
        self.assertTrue(report["scope_complete"])
        station_fpy.assert_called_once_with("ATE", "1001", "P-ATE")


    def test_route_source_probe_respects_oracle_rows_limit(self) -> None:
        with patch("mes_mcp.connectors.oracle_mes._rows", return_value=[]) as rows:
            result = _route_test_sources_by_part(["P-TEST"])
        self.assertEqual(rows.call_args.args[2], 1000)
        self.assertEqual(result["row_limit"], 999)
        self.assertTrue(result["page_exhausted"])


class DeliveryTests(unittest.TestCase):
    @patch.dict("os.environ", {}, clear=True)
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_slack_requires_webhook(self, rows) -> None:
        rows.side_effect = [_FG_ROWS, _SMD_ROWS]
        with self.assertRaises(ValueError):
            deliver_daily_production_report("slack", report_date="2026-10-02")

    @patch.dict("os.environ", {}, clear=True)
    @patch("mes_mcp.connectors.oracle_mes.urllib.request.urlopen")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_slack_delivery_posts_markdown(self, rows, urlopen) -> None:
        rows.side_effect = [_FG_ROWS, _SMD_ROWS]
        response = MagicMock()
        response.status = 200
        urlopen.return_value.__enter__.return_value = response
        result = deliver_daily_production_report(
            "slack", target="https://hooks.slack.example/x", report_date="2026-10-02"
        )
        self.assertTrue(result["delivered"])
        self.assertEqual(result["status"], 200)
        sent = urlopen.call_args.args[0]
        self.assertEqual(sent.method, "POST")

    @patch.dict("os.environ", {}, clear=True)
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_unknown_channel_is_rejected(self, rows) -> None:
        rows.side_effect = [_FG_ROWS, _SMD_ROWS]
        with self.assertRaises(ValueError):
            deliver_daily_production_report("carrier-pigeon", report_date="2026-10-02")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_markdown_contains_totals(self, rows) -> None:
        rows.side_effect = [_FG_ROWS, _SMD_ROWS]
        text = _report_markdown(daily_production_report("2026-10-02"))
        self.assertIn("Packed units: 6929", text)
        self.assertIn("Total SMT: 2850 panels", text)
        self.assertIn("Live Oracle MES sources", text)
        self.assertIn("RAG is reference knowledge only", text)
        self.assertIn("Assembly 4", text)


if __name__ == "__main__":
    unittest.main()