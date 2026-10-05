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
            self.assertIn("Báo cáo sản lượng ngày — 2026-10-02", path.read_text(encoding="utf-8"))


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
        self.assertIn("Đơn vị đóng gói: 6929", text)
        self.assertIn("Tổng SMT: 2850 panel", text)
        self.assertIn("Nguồn dữ liệu live Oracle MES", text)
        self.assertIn("RAG chỉ là tài liệu kiến thức tham khảo", text)
        self.assertIn("Assembly 4", text)


if __name__ == "__main__":
    unittest.main()