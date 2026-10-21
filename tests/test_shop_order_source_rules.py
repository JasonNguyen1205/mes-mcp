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
    def test_shop_order_uses_production_plan_first(self, rows):
        rows.return_value = [{
            "CONTRACT": "FRIWO", "ORDER_NO": "100", "PART_NO": "P1",
            "RELEASE_NO": 1, "SEQUENCE_NO": 1,
        }]

        identity, source, fallback_reason = _shop_order_identity("100", "P1")

        self.assertEqual(source, "TRACE.V_PRODUCTION_PLAN")
        self.assertIsNone(fallback_reason)
        self.assertEqual(identity[0]["ORDER_NO"], "100")
        self.assertIn("V_PRODUCTION_PLAN", rows.call_args.args[0])
        self.assertEqual(rows.call_count, 1)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_shop_order_falls_back_to_history_when_plan_is_empty(self, rows):
        rows.side_effect = [
            [],
            [{"CONTRACT": "FRIWO", "ORDER_NO": "100", "PART_NO": "P1", "IFS_VERSION": 2}],
        ]

        identity, source, fallback_reason = _shop_order_identity("100", "P1")

        self.assertEqual(source, "TRACE.SHOP_ORDER_HISTORY")
        self.assertEqual(fallback_reason, "no_matching_record_in_v_production_plan")
        self.assertEqual(identity[0]["IFS_VERSION"], 2)
        self.assertIn("V_PRODUCTION_PLAN", rows.call_args_list[0].args[0])
        self.assertIn("SHOP_ORDER_HISTORY", rows.call_args_list[1].args[0])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_shop_order_does_not_fallback_when_primary_query_errors(self, rows):
        rows.side_effect = RuntimeError("view unavailable")

        with self.assertRaisesRegex(RuntimeError, "view unavailable"):
            _shop_order_identity("100", "P1")

        self.assertEqual(rows.call_count, 1)
        self.assertIn("TRACE.V_PRODUCTION_PLAN", rows.call_args.args[0])
        self.assertNotIn("V_PPRODUCTION_PLAN", rows.call_args.args[0])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_order_research_does_not_use_packing_history(self, rows):
        def fake_rows(sql, binds=None, limit=100, **kwargs):
            statement = str(sql).upper()
            if "V_PRODUCTION_PLAN" in statement:
                return []
            if "SHOP_ORDER_HISTORY" in statement:
                return [{"CONTRACT": "FRIWO", "ORDER_NO": "100", "PART_NO": "P1", "IFS_VERSION": 2}]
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
        self.assertEqual(result["identity_source"], "TRACE.SHOP_ORDER_HISTORY")
        self.assertEqual(result["identity_fallback_reason"], "no_matching_record_in_v_production_plan")


if __name__ == "__main__":
    unittest.main()
