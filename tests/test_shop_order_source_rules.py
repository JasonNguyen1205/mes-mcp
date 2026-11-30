from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.connectors.oracle_mes import _shop_order_identity, order_research


class ShopOrderSourceRulesTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_shop_order_uses_mv_pp_order_master_and_mes_history_part_mapping(self, rows):
        rows.return_value = [{
            "CONTRACT": "7", "ORDER_NO": "100", "PART_NO": "P1",
            "RELEASE_NO": "*", "SEQUENCE_NO": "*", "AUFNR": "000000000100",
            "AUART": "ZP01", "GSTRP": "20261101",
        }]

        identity, source, fallback_reason = _shop_order_identity("100", "P1")

        self.assertEqual(source, "TRACE.MV_PP_ORDER + TRACE.SHOP_ORDER_HISTORY")
        self.assertIsNone(fallback_reason)
        self.assertEqual(identity[0]["ORDER_NO"], "100")
        self.assertEqual(identity[0]["AUFNR"], "000000000100")
        sql = rows.call_args.args[0].upper()
        self.assertIn("FROM TRACE.MV_PP_ORDER", sql)
        self.assertIn("JOIN TRACE.SHOP_ORDER_HISTORY", sql)
        self.assertNotIn("V_PRODUCTION_PLAN", sql)
        self.assertEqual(rows.call_args.args[1], {"aufnr": "000000000100", "part_no": "P1"})
        self.assertEqual(rows.call_count, 1)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_shop_order_does_not_treat_mes_history_without_mvpp_as_production_order(self, rows):
        rows.return_value = []

        identity, source, reason = _shop_order_identity("100", "P1")

        self.assertEqual(identity, [])
        self.assertEqual(source, "TRACE.MV_PP_ORDER")
        self.assertEqual(reason, "no_matching_production_order_and_mes_part_mapping")
        self.assertIn("TRACE.MV_PP_ORDER", rows.call_args.args[0])
        self.assertIn("TRACE.SHOP_ORDER_HISTORY", rows.call_args.args[0])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_shop_order_does_not_fallback_when_mvpp_query_errors(self, rows):
        rows.side_effect = RuntimeError("view unavailable")

        with self.assertRaisesRegex(RuntimeError, "view unavailable"):
            _shop_order_identity("100", "P1")

        self.assertEqual(rows.call_count, 1)
        self.assertIn("TRACE.MV_PP_ORDER", rows.call_args.args[0])
        self.assertNotIn("V_PRODUCTION_PLAN", rows.call_args.args[0])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_order_research_keeps_packing_separate_from_order_master(self, rows):
        def fake_rows(sql, binds=None, limit=100, **kwargs):
            statement = str(sql).upper()
            if "FROM TRACE.MV_PP_ORDER" in statement:
                return [{
                    "CONTRACT": "7", "ORDER_NO": "100", "PART_NO": "P1",
                    "AUFNR": "000000000100", "AUART": "ZP01",
                }]
            if "FROM TRACE.FINISHED_GOOD_PS" in statement:
                return [{
                    "SOURCE": "TRACE.FINISHED_GOOD_PS",
                    "PACKED_ROWS": 0,
                    "DISTINCT_UNITS": 0,
                    "BOXES": 0,
                    "PALLETS": 0,
                    "FIRST_PACKING": None,
                    "LAST_PACKING": None,
                }]
            return []

        rows.side_effect = fake_rows

        result = order_research("100", "P1")

        sql_statements = [str(call.args[0]).upper() for call in rows.call_args_list]
        packing_queries = [sql for sql in sql_statements if "FINISHED_GOOD_PS" in sql]
        self.assertTrue(packing_queries)
        self.assertTrue(all("FINISHED_GOOD_PS_HISTORY" not in sql for sql in packing_queries))
        self.assertEqual(result["packing"][0]["SOURCE"], "TRACE.FINISHED_GOOD_PS")
        self.assertEqual(result["identity_source"], "TRACE.MV_PP_ORDER + TRACE.SHOP_ORDER_HISTORY")
        self.assertIsNone(result["identity_fallback_reason"])


if __name__ == "__main__":
    unittest.main()
