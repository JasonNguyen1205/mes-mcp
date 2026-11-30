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
        self.assertIn("FROM TRACE.MV_PP_ORDER", sql)
        self.assertIn("JOIN TRACE.SHOP_ORDER_HISTORY", sql)
        self.assertIn("H.PART_NO = :PART_NO", sql)
        self.assertNotIn("V_PRODUCTION_PLAN", sql)
        self.assertEqual(rows.call_args.args[1]["part_no"], "20000712")
        self.assertEqual(result["part_no"], "20000712")
        self.assertEqual(result["part_no_lookup"], "20000712")
        self.assertEqual(result["part_no_normalization"], "exact_mes_part_no")
        self.assertEqual(result["orders"][0]["MES_ORDER_NO"], "1027474")
        self.assertEqual(result["orders"][0]["SAP_AUFNR"], "000001027474")
        self.assertFalse(result["orders"][0]["production_state_inferred_from_part_only"])
        self.assertEqual(result["source"], "TRACE.MV_PP_ORDER")
        self.assertEqual(result["part_mapping_source"], "TRACE.SHOP_ORDER_HISTORY")
        self.assertEqual(rows.call_args.args[2], 11)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_find_orders_preserves_leading_zeroes_in_mes_part_key(self, rows):
        rows.return_value = []

        result = find_orders_by_part("01960823", limit=10)

        self.assertEqual(rows.call_args.args[1]["part_no"], "01960823")
        self.assertEqual(result["part_no_lookup"], "01960823")
        self.assertEqual(result["part_no_normalization"], "exact_mes_part_no")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_find_orders_preserves_non_numeric_material_key(self, rows):
        rows.return_value = []

        result = find_orders_by_part("ABC-123", limit=10)

        self.assertEqual(rows.call_args.args[1]["part_no"], "ABC-123")
        self.assertEqual(result["part_no"], "ABC-123")
        self.assertEqual(result["part_no_lookup"], "ABC-123")
        self.assertEqual(result["part_no_normalization"], "exact_mes_part_no")

    # ---- resolve_so_routing tests ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_routing_separates_work_center_classification_from_mes_route(self, rows):
        """Caller PCBA-1 differs from FG 20003377; needs mocks for SAP + FG + FG routing + caller-routing + VPP."""
        rows.side_effect = [
            # Call 1: SAP_OPERATION_LIST
            [
                {
                    "WERKS": "6730", "AUFNR": "000001027474", "VORNR": "0010",
                    "AUFPL": "0000001234", "WORK_CENTER_NO": "WC-SMT",
                    "ARBPL": "SMT-01", "ARBID": "1001", "KTEXT": "SMT line 1",
                },
                {
                    "WERKS": "6730", "AUFNR": "000001027474", "VORNR": "0020",
                    "AUFPL": "0000001234", "WORK_CENTER_NO": "WC-MI",
                    "ARBPL": "MI-01", "ARBID": "1002", "KTEXT": "MI line 1",
                },
            ],
            # Call 2: MES_INTERNAL_UID (FG part)
            [{"PART_NO_FA": "20003377"}],
            # Call 3: ROUTING for FG part
            [{
                "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                "REVISION": "A", "STATION_SEQUENCE": 10, "IDX": 1,
                "STATION_ID": 10, "STATION_NAME": "Final Assembly",
                "STATION_TABLE_NAME": "DATA_MI", "STATION_DESCRIPTION": "MI",
            }],
            # Call 4: ROUTING for caller part (PCBA-1) — no rows
            [],
            # Call 5: V_PRODUCTION_PLAN — no rows
            [],
        ]

        result = resolve_so_routing("1027474", "PCBA-1")

        sap_sql = rows.call_args_list[0].args[0].upper()
        self.assertIn("TRACE.SAP_OPERATION_LIST", sap_sql)
        self.assertNotIn("V_PRODUCTION_PLAN", sap_sql)
        self.assertEqual(rows.call_args_list[0].args[1]["normalized_order_no"], "1027474")
        self.assertEqual(result["sap_operation_context"]["source"], "TRACE.SAP_OPERATION_LIST")
        self.assertEqual(result["sap_operation_context"]["count"], 2)
        self.assertIs(result["sap_routing"], result["sap_operation_context"])
        self.assertEqual(result["production_level_classification"]["status"], "unverified_work_center_mapping")
        self.assertIsNone(result["production_level_classification"]["production_level"])
        self.assertEqual(
            [item["WORK_CENTER_NO"] for item in result["production_level_classification"]["work_centers"]],
            ["WC-SMT", "WC-MI"],
        )
        self.assertIn("ORDER_NO_PCBA = :ORDER_NO", rows.call_args_list[1].args[0].upper())
        # Distinct FG routing output
        self.assertEqual(result["finished_goods_part_routing"]["part_no"], "20003377")
        self.assertEqual(
            result["finished_goods_part_routing"]["part_resolution_source"],
            "TRACE.MES_INTERNAL_UID.PART_NO_FA",
        )
        self.assertEqual(result["finished_goods_part_routing"]["count"], 1)
        # Backward-compatibility: mes_routing == finished_goods_part_routing (same object)
        self.assertIs(result["mes_routing"], result["finished_goods_part_routing"])
        self.assertIn("TRACE.ROUTING_STATION", rows.call_args_list[2].args[0])
        # Call 4: caller-part routing for PCBA-1
        self.assertEqual(result["part_level_routing"]["part_no"], "PCBA-1")
        self.assertEqual(
            result["part_level_routing"]["part_resolution_status"],
            "caller_supplied_not_found",
        )

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_part_level_reused_by_two_sos(self, rows):
        """Caller-part == FG-part (20003377); caller_route reuses fg_route_result."""
        rows.side_effect = [
            [{"WERKS": "6730", "AUFNR": "123", "WORK_CENTER_NO": "WC-FG"}],
            [{"PART_NO_FA": "20003377"}],
            [{"CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377", "REVISION": "A",
              "ORDER_STATION": 1, "IDX": 1}],
            # VPP empty (same part so no caller-part routing query)
            [],
        ]

        result = resolve_so_routing("123", "20003377")

        self.assertEqual(result["part_level_routing"]["part_no"], "20003377")
        self.assertEqual(result["part_level_routing"]["status"], "part_level_shared_route")
        self.assertEqual(
            result["finished_goods_part_routing"]["part_resolution_source"],
            "TRACE.MES_INTERNAL_UID.PART_NO_FA",
        )
        # When parts match, part_level and fg routing have same status
        self.assertEqual(result["part_level_routing"]["status"], result["finished_goods_part_routing"]["status"])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_caller_part_vs_fg_part_both_present(self, rows):
        """Caller PCBA-1 differs from FG 20009999; both routes distinct."""
        rows.side_effect = [
            # Call 1: SAP
            [{"WERKS": "6730", "AUFNR": "123", "WORK_CENTER_NO": "WC-SMT"}],
            # Call 2: FG lookup
            [{"PART_NO_FA": "20009999"}],
            # Call 3: ROUTING for FG part
            [{"CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20009999", "REVISION": "B",
              "ORDER_STATION": 5, "IDX": 1}],
            # Call 4: ROUTING for caller PCBA-1 — no rows
            [],
            # Call 5: VPP
            [],
        ]

        result = resolve_so_routing("123", "PCBA-1")

        self.assertEqual(result["finished_goods_part_routing"]["part_no"], "20009999")
        self.assertEqual(result["part_level_routing"]["part_no"], "PCBA-1")
        self.assertEqual(
            result["part_level_routing"]["part_resolution_status"],
            "caller_supplied_not_found",
        )

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_exact_order_vpp_query_used(self, rows):
        """V_PRODUCTION_PLAN uses exact ORDER_NO with only verified columns."""
        rows.side_effect = [
            # Call 1: SAP
            [{"WERKS": "6730", "AUFNR": "456", "WORK_CENTER_NO": "WC-FG"}],
            # Call 2: FG lookup
            [{"PART_NO_FA": "20003377"}],
            # Call 3: ROUTING for FG part (same as caller)
            [{"CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377", "REVISION": "A",
              "ORDER_STATION": 1, "IDX": 1}],
            # Call 4: VPP empty (same part so no caller routing)
            [],
        ]

        result = resolve_so_routing("456", "20003377")

        vpp_sql = rows.call_args_list[3].args[0].upper()
        self.assertIn("TRACE.V_PRODUCTION_PLAN", vpp_sql)
        self.assertIn("WHERE ORDER_NO = :ORDER_NO", vpp_sql)
        # Removed: DEPARTMENT, PERCENT_DONE
        self.assertNotIn("DEPARTMENT", vpp_sql)
        self.assertNotIn("PERCENT_DONE", vpp_sql)
        # Verified columns must be present
        for col in ("ORDER_NO", "PART_NO", "CONTRACT", "RELEASE_NO", "SEQUENCE_NO",
                     "OPERATION_NO", "WORK_CENTER_NO", "PLAN_START_TIME",
                     "PLAN_FINISHED_TIME", "PROD_ORDER", "AUFNR", "AUFPL",
                     "WERKS", "PLNBEZ"):
            self.assertIn(col, vpp_sql)
        self.assertEqual(result["so_planned_route"]["status"], "no_planned_route_rows_in_vpp_scope")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_part_level_not_equal_to_so_plan(self, rows):
        """Part-level route and SO planned route are different sources."""
        fg_row = {"CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                  "REVISION": "A", "ORDER_STATION": 1, "IDX": 1}
        vpp_row = {"ORDER_NO": "789", "PART_NO": "20003377", "CONTRACT": "FVN",
                    "RELEASE_NO": 1, "SEQUENCE_NO": 1, "OPERATION_NO": 10,
                    "WORK_CENTER_DESCRIPTION": "Planned FG", "WORK_CENTER_NO": "WC-PLANNED",
                    "PLAN_START_TIME": "2026-11-01T00:00:00", "PROD_ORDER": "PO-789",
                    "AUFNR": "0000000789", "AUFPL": "0000005678", "WERKS": "6730",
                    "PLNBEZ": "PLAN"}

        rows.side_effect = [
            [{"WERKS": "6730", "AUFNR": "789", "WORK_CENTER_NO": "WC-FG-LOCAL"}],
            [{"PART_NO_FA": "20003377"}],
            [fg_row],
            [vpp_row],
        ]

        result = resolve_so_routing("789", "20003377")

        self.assertEqual(result["part_level_routing"]["status"], "part_level_shared_route")
        self.assertEqual(result["so_planned_route"]["status"], "so_level_planned_route")
        # Neither implies execution
        self.assertNotEqual(
            result["production_level_classification"]["status"],
            "execution_verified_for_scope",
        )

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_vpp_empty_vs_query_error(self, rows):
        """Distinguish VPP empty scope from a query error."""
        call_count = [0]
        base_effects = [
            [{"WERKS": "6730", "AUFNR": "999", "WORK_CENTER_NO": "WC-FG"}],
            [{"PART_NO_FA": "20003377"}],
            [{"CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377", "REVISION": "A",
              "ORDER_STATION": 1, "IDX": 1}],
        ]

        def vpp_empty_side_effect(*args, **kwargs):
            call_count[0] += 1
            idx = call_count[0] - 1
            if idx < len(base_effects):
                return base_effects[idx]
            return []  # VPP empty

        rows.side_effect = vpp_empty_side_effect

        result = resolve_so_routing("999", "20003377")
        self.assertEqual(
            result["so_planned_route"]["status"],
            "no_planned_route_rows_in_vpp_scope",
        )

        # Test VPP query_error by raising on the 4th call
        def vpp_error_side_effect(*args, **kwargs):
            call_count2[0] += 1
            idx = call_count2[0] - 1
            if idx < len(base_effects):
                return base_effects[idx]
            raise RuntimeError("VPP connection refused")

        call_count2 = [0]
        rows.side_effect = vpp_error_side_effect

        result2 = resolve_so_routing("999", "20003377")
        self.assertEqual(result2["so_planned_route"]["status"], "query_error")
        self.assertIsNotNone(result2["so_planned_route"]["query_error"])
        self.assertIn("RuntimeError", result2["so_planned_route"]["query_error"])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_no_execution_inferred_from_either_route(self, rows):
        """Neither part-level nor SO-level route implies actual station execution."""
        rows.side_effect = [
            [{"WERKS": "6730", "AUFNR": "100", "WORK_CENTER_NO": "WC-SMT"}],
            [{"PART_NO_FA": "20003377"}],
            [{"CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377", "REVISION": "A",
              "ORDER_STATION": 1, "IDX": 1}],
            [{"ORDER_NO": "100", "OPERATION_NO": 10, "WORK_CENTER_DESCRIPTION": "Plan"}],
        ]

        result = resolve_so_routing("100", "20003377")

        self.assertEqual(result["part_level_routing"]["status"], "part_level_shared_route")
        self.assertEqual(result["so_planned_route"]["status"], "so_level_planned_route")
        # Neither implies execution_verified_for_scope
        self.assertNotEqual(
            result["production_level_classification"]["status"],
            "execution_verified_for_scope",
        )

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_caller_route_when_fg_resolution_missing(self, rows):
        """FG resolution fails; still return caller Part route when available.

        Calls flow: 1) SAP, 2) MES_INTERNAL_UID (raises), 3) ROUTING on caller PCBA-1
        """
        call_count = [0]

        base_effects = [
            [{"WERKS": "6730", "AUFNR": "111", "WORK_CENTER_NO": "WC-SMT"}],
        ]

        def fg_error_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return base_effects[0]  # SAP call succeeds
            elif call_count[0] == 2:
                raise RuntimeError("MES_INTERNAL_UID unavailable")  # FG lookup raises
            return []  # caller-part ROUTING returns empty

        rows.side_effect = fg_error_side_effect

        result = resolve_so_routing("111", "PCBA-1")

        self.assertEqual(
            result["finished_goods_part_routing"]["part_resolution_status"],
            "lookup_error:RuntimeError",
        )
        # When caller part has no ROUTING rows, status is caller_supplied_not_found
        self.assertEqual(
            result["part_level_routing"]["part_resolution_status"],
            "caller_supplied_not_found",
        )

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_routing_preserves_sap_query_error_without_fallback(self, rows):
        """SAP_OPERATION_LIST failure returns query_error without falling back."""
        call_count = [0]

        def sap_error_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise RuntimeError("table not allowlisted")
            return []

        rows.side_effect = sap_error_side_effect

        result = resolve_so_routing("1027474", "PCBA-1")

        self.assertEqual(result["sap_routing"]["status"], "query_error")
        self.assertIn("table not allowlisted", result["sap_routing"]["error"])
        self.assertEqual(
            result["production_level_classification"]["status"],
            "unverified_source_error",
        )
        self.assertIn("TRACE.SAP_OPERATION_LIST", rows.call_args_list[0].args[0])
        self.assertNotIn("V_PRODUCTION_PLAN", rows.call_args_list[0].args[0])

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


class OrderResearchPartLevelRoutingTests(unittest.TestCase):
    """Verify order_research() contract: part_level_routing object, legacy alias, evidence_rules."""

    @patch("mes_mcp.connectors.oracle_mes._shop_order_identity")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_part_level_routing_object_when_route_rows_exist(self, rows, identity):
        """When ROUTING has rows for the part, part_level_routing must report
        status='part_level_shared_route_baseline' with source TRACE.ROUTING and count."""
        from mes_mcp.connectors.oracle_mes import order_research
        rows.return_value = [
            {"CONTRACT": "FVN", "PART_NO": "20003377", "ORDER_STATION": 1, "REVISION": "1"},
            {"CONTRACT": "FVN", "PART_NO": "20003377", "ORDER_STATION": 2, "REVISION": "1"},
        ]
        identity.return_value = ("MES_ORDER_ROWS", "shop_order_history", None)

        result = order_research("1027474", "20003377")

        plr = result["part_level_routing"]
        self.assertEqual(plr["source"], "TRACE.ROUTING")
        self.assertEqual(plr["part_no"], "20003377")
        self.assertEqual(plr["status"], "part_level_shared_route_baseline")
        self.assertIn("not an SO-specific plan", plr["meaning"])
        self.assertEqual(len(plr["rows"]), 2)
        self.assertEqual(plr["count"], 2)
        self.assertEqual(plr["row_limit"], 100)
        self.assertFalse(plr["truncation_possible"])
        self.assertIs(result["mes_route_candidates"], plr["rows"])
        route_call = next(
            call for call in rows.call_args_list
            if "FROM TRACE.ROUTING r" in call.args[0]
        )
        self.assertIn("WHERE r.part_no = :part_no", route_call.args[0])
        self.assertEqual(route_call.args[1], {"part_no": "20003377"})

    @patch("mes_mcp.connectors.oracle_mes._shop_order_identity")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_part_level_routing_status_when_no_route_rows(self, rows, identity):
        """When ROUTING returns no rows for the part, status must be 'no_route_rows'."""
        from mes_mcp.connectors.oracle_mes import order_research
        rows.return_value = []
        identity.return_value = ("MES_ORDER_ROWS", "shop_order_history", None)

        result = order_research("1027474", "20003377")

        self.assertEqual(result["part_level_routing"]["status"], "no_route_rows")
        self.assertEqual(result["part_level_routing"]["count"], 0)
        self.assertEqual(len(result["part_level_routing"]["rows"]), 0)

    @patch("mes_mcp.connectors.oracle_mes._shop_order_identity")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_legacy_mes_route_candidates_key_preserved(self, rows, identity):
        """mes_route_candidates must still be present and equal to the raw routing rows for backward compatibility."""
        from mes_mcp.connectors.oracle_mes import order_research
        rows.return_value = [{"CONTRACT": "FVN", "PART_NO": "20003377"}]
        identity.return_value = ("MES_ORDER_ROWS", "shop_order_history", None)

        result = order_research("1027474", "20003377")

        self.assertIn("mes_route_candidates", result)
        self.assertEqual(result["mes_route_candidates"][0]["PART_NO"], "20003377")

    @patch("mes_mcp.connectors.oracle_mes._shop_order_identity")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_evidence_rules_no_candidate_wording(self, rows, identity):
        """evidence_rules must reference the Part-level baseline semantics and not use 'candidate' terminology."""
        from mes_mcp.connectors.oracle_mes import order_research
        rows.return_value = []
        identity.return_value = ("MES_ORDER_ROWS", "shop_order_history", None)

        result = order_research("1027474", "20003377")

        rules = result["evidence_rules"]
        self.assertGreater(len(rules), 0)
        self.assertIn("Part-level shared/standard baseline", rules[0])
        for rule in rules:
            self.assertNotIn("candidates", rule.lower())

    @patch("mes_mcp.connectors.oracle_mes._shop_order_identity")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_part_level_routing_not_candidate_semantics(self, rows, identity):
        """part_level_routing status must never contain 'candidate' substring."""
        from mes_mcp.connectors.oracle_mes import order_research
        rows.return_value = []
        identity.return_value = ("MES_ORDER_ROWS", "shop_order_history", None)

        result = order_research("1027474", "20003377")

        self.assertNotIn(
            "candidate",
            result["part_level_routing"]["status"].lower(),
        )

    @patch("mes_mcp.connectors.oracle_mes._shop_order_identity")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_empty_part_no_raises_value_error(self, rows, identity):
        """Empty or missing part_no should raise ValueError per the guard at line 710."""
        from mes_mcp.connectors.oracle_mes import order_research
        with self.assertRaises(ValueError):
            order_research("1027474", "")

        with self.assertRaises(ValueError):
            order_research("", "20003377")

    @patch("mes_mcp.connectors.oracle_mes._shop_order_identity")
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_route_query_error_is_not_reported_as_empty(self, rows, identity):
        """A TRACE.ROUTING query error must propagate, not become no_route_rows."""
        from mes_mcp.connectors.oracle_mes import order_research

        identity.return_value = ("MES_ORDER_ROWS", "shop_order_history", None)
        rows.side_effect = [[], RuntimeError("TRACE.ROUTING unavailable")]

        with self.assertRaisesRegex(RuntimeError, "TRACE.ROUTING unavailable"):
            order_research("1027474", "20003377")


if __name__ == "__main__":
    unittest.main()
