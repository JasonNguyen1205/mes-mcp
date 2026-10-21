from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import (
    find_orders_by_part,
    resolve_so_routing,
    so_material_transfer_evidence,
)


class OrderIdentityRoutingTransferCorrectionsTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_find_orders_uses_sap_product_and_normalizes_aufnr(self, rows):
        rows.return_value = [{
            "MES_ORDER_NO": "1027474",
            "SAP_AUFNR": "000001027474",
            "SAP_PRODUCT_PART_NO": "20000712",
            "SOURCE_MES_ORDER_NO": "1027474",
            "MES_PART_NO": "20000712",
            "CONTRACT": "FVN",
            "PLANT": "6730",
            "OPERATION_COUNT": 6,
            "AUFPL": "0000012345",
        }]

        result = find_orders_by_part("20000712", limit=10)

        sql = rows.call_args.args[0].upper()
        self.assertIn("TRACE.V_PRODUCTION_PLAN", sql)
        self.assertIn("PLNBEZ = :PART_NO", sql)
        self.assertIn("AUFNR", sql)
        self.assertIn("NVL(LTRIM(TO_CHAR(AUFNR), '0'), '0')", sql)
        self.assertEqual(result["orders"][0]["MES_ORDER_NO"], "1027474")
        self.assertEqual(result["orders"][0]["SAP_AUFNR"], "000001027474")
        self.assertFalse(result["orders"][0]["production_state_inferred_from_part_only"])
        self.assertEqual(rows.call_args.args[2], 11)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_routing_separates_sap_operations_and_mes_fa_route(self, rows):
        rows.side_effect = [
            [{
                "MES_ORDER_NO": "1027474",
                "MES_PART_NO": "PCBA-1",
                "SAP_AUFNR": "000001027474",
                "SAP_AUFPL": "0000001234",
                "SAP_PRODUCT_PART_NO": "20000712",
                "OPERATION_NO": 10,
                "WORK_CENTER_NO": "WC-1",
            }],
            [{"PART_NO_FA": "20003377"}],
            [{
                "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                "REVISION": "A", "STATION_SEQUENCE": 10, "IDX": 1,
                "STATION_ID": 10, "STATION_NAME": "Final Assembly",
                "STATION_TABLE_NAME": "DATA_MI", "STATION_DESCRIPTION": "MI",
            }],
        ]

        result = resolve_so_routing("1027474", "PCBA-1")

        self.assertEqual(result["sap_routing"]["source"], "TRACE.V_PRODUCTION_PLAN")
        self.assertEqual(result["sap_routing"]["count"], 1)
        self.assertNotIn("AND PART_NO = :PART_NO", rows.call_args_list[0].args[0].upper())
        self.assertIn("ORDER_NO_PCBA = :ORDER_NO", rows.call_args_list[1].args[0].upper())
        self.assertEqual(result["mes_routing"]["part_no"], "20003377")
        self.assertEqual(result["mes_routing"]["part_resolution_source"], "TRACE.MES_INTERNAL_UID.PART_NO_FA")
        self.assertEqual(result["mes_routing"]["count"], 1)
        self.assertEqual(result["routing_source"], "separated_sap_and_mes")
        self.assertIn("TRACE.ROUTING_STATION", rows.call_args_list[2].args[0])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_routing_does_not_guess_fg_part_when_uid_has_no_fg_mapping(self, rows):
        rows.side_effect = [
            [{"MES_ORDER_NO": "1027474", "MES_PART_NO": "PCBA-1", "SAP_AUFNR": "000001027474"}],
            [],
        ]

        result = resolve_so_routing("1027474", "PCBA-1")

        self.assertEqual(result["mes_routing"]["status"], "finished_goods_part_unresolved")
        self.assertIsNone(result["mes_routing"]["part_no"])
        self.assertEqual(rows.call_count, 2)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_material_transfer_uses_table_specific_component_columns_and_newest_first(self, rows):
        rows.side_effect = [
            [{"COMPONENT_PART_NO": "C-1", "QUANTITY": 10}],
            [{"COMP_PART_NO": "C-2", "QUANTITY": 20}],
        ]

        result = so_material_transfer_evidence("1028893", "20003377")

        sql_regular = rows.call_args_list[0].args[0].upper()
        sql_bb = rows.call_args_list[1].args[0].upper()
        self.assertIn("COMPONENT_PART_NO AS COMPONENT_PART_NO", sql_regular)
        self.assertIn("ORDER BY DATE_OF_TRANSFER DESC", sql_regular)
        self.assertIn("COMP_PART_NO AS COMPONENT_PART_NO", sql_bb)
        self.assertIn("ORDER BY DATE_OF_TRANSFER DESC", sql_bb)
        self.assertEqual(result["sources"]["MATERIAL_TRANSFER"]["status"], "ok")
        self.assertEqual(result["sources"]["MATERIAL_TRANSFER_BB"]["status"], "ok")
        self.assertEqual(result["sources"]["MATERIAL_TRANSFER_BB"]["component_column"], "COMP_PART_NO")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_material_transfer_keeps_source_error_distinct_from_empty(self, rows):
        rows.side_effect = [RuntimeError("failed"), []]

        result = so_material_transfer_evidence("1028893")

        self.assertEqual(result["sources"]["MATERIAL_TRANSFER"]["status"], "error")
        self.assertEqual(result["sources"]["MATERIAL_TRANSFER_BB"]["status"], "empty")
        self.assertEqual(result["status"], "partial")


if __name__ == "__main__":
    unittest.main()
