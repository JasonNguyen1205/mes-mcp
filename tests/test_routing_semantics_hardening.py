"""Focused regression tests for W1/W2 routing hardening.

Covers:
- Part-level ROUTING baseline status is never "candidate"
- Caller Part vs FG Part route distinct outputs when they differ
- Exact ORDER_NO VPP resolution without DEPARTMENT/PERCENT_DONE columns
- Empty result vs query error distinction in all routing sources
- No execution inferred from either route (part-level or SO-level)
- Five evidence dimensions preserved in tool output keys
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import resolve_so_routing


class RoutingSemanticsHardeningTests(unittest.TestCase):
    """Verify W1/W2 hardening: five-dimension separation, baseline semantics."""

    # ---- Part-level ROUTING is not "candidate" ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_part_level_status_is_baseline_not_candidate(self, rows):
        """Part-level routing status must use 'part_level_shared_route_baseline' before
        query and 'part_level_shared_route' after rows exist — never 'candidate_route'.

        Regression: the original code defaulted mes_route_status to 'candidate_route'
        which contradicted USER_CONFIRMED_RULE 1 (2026-11-25) that Part-level ROUTING
        is the definitive baseline when rows exist.
        """
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            else:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT", "REVISION": "1", "ORDER_STATION": 1,
                }]

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        self.assertEqual(
            result["finished_goods_part_routing"]["status"],
            "part_level_shared_route",
        )
        self.assertNotIn("candidate", result["finished_goods_part_routing"]["status"])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_no_route_rows_for_part_does_not_set_candidate(self, rows):
        """When PART_NO has no ROUTING rows, status must not be 'candidate_route'."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            return []

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        status = result["finished_goods_part_routing"]["status"]
        self.assertNotEqual(status, "candidate_route")
        self.assertIn("no_route_rows", status)

    # ---- Caller Part vs FG Part route distinct outputs ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_caller_fg_routes_differ_when_parts_differ(self, rows):
        """When caller part != resolved FG part, both routes must be present and
        distinguishable by part_no and meaning fields."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return [{"WERKS": "6730", "WORK_CENTER_NO": "WC-SMT"}]
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            elif call_count[0] == 3:
                return []
            else:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "PCBA-1",
                    "STATION_NAME": "PRE-PICK", "REVISION": "1",
                }]

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "PCBA-1")

        self.assertEqual(result["finished_goods_part_routing"]["part_no"], "20003377")
        self.assertEqual(result["part_level_routing"]["part_no"], "PCBA-1")
        self.assertNotEqual(
            result["finished_goods_part_routing"]["part_no"],
            result["part_level_routing"]["part_no"],
        )

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_caller_fg_routes_same_object_when_parts_equal(self, rows):
        """When caller part matches FG part, statuses must not include 'candidate'."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            else:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT", "REVISION": "1",
                }]

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        self.assertEqual(result["part_level_routing"]["part_no"], "20003377")
        self.assertEqual(
            result["finished_goods_part_routing"]["status"],
            "part_level_shared_route",
        )
        self.assertNotIn("candidate", result["part_level_routing"]["status"])

    # ---- Exact ORDER_NO VPP uses only verified columns ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_vpp_query_uses_only_verified_columns(self, rows):
        """V_PRODUCTION_PLAN SELECT must not include DEPARTMENT or PERCENT_DONE."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 3:
                self.assertNotIn("DEPARTMENT", args[0].upper())
                self.assertNotIn("PERCENT_DONE", args[0].upper())
                return []
            return []

        rows.side_effect = side_effect
        resolve_so_routing("1027474", "20003377")

    # ---- Empty result vs query error in all sources ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_empty_vpp_vs_query_error_for_so_planned_route(self, rows):
        """Empty VPP result must produce 'no_planned_route_rows_in_vpp_scope', not suppress status."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            elif call_count[0] == 3:
                return []
            elif call_count[0] == 4:
                return []  # VPP — empty result, not error
            elif call_count[0] == 5:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "PCBA-1",
                    "STATION_NAME": "PRE-PICK", "REVISION": "1",
                }]
            return []

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "PCBA-1")

        self.assertEqual(
            result["so_planned_route"]["status"],
            "no_planned_route_rows_in_vpp_scope",
        )
        self.assertIsNone(result["so_planned_route"]["query_error"])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_sap_query_error_preserves_status_without_inference(self, rows):
        """SAP query error must set production_level_classification to unverified_source_error."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise RuntimeError("table not allowlisted")
            return []

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "PCBA-1")

        self.assertEqual(
            result["production_level_classification"]["status"],
            "unverified_source_error",
        )
        self.assertEqual(result["sap_routing"]["status"], "query_error")
        self.assertIn("allowlisted", result["sap_routing"]["error"])
        self.assertNotIn("V_PRODUCTION_PLAN", rows.call_args_list[0].args[0])

    # ---- No execution inferred from either route ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_no_execution_inferred_from_part_level_route(self, rows):
        """Part-level route must never claim execution."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            else:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT", "REVISION": "1",
                }]

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        meaning = result["finished_goods_part_routing"]["meaning"]
        self.assertIn("does NOT prove", meaning)
        self.assertNotIn("PROVES execution", meaning)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_no_execution_inferred_from_so_planned_route(self, rows):
        """SO-level planned route must never claim execution."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            elif call_count[0] == 3:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT", "REVISION": "1",
                }]
            elif call_count[0] == 4:
                return [{
                    "ORDER_NO": "1027474", "OPERATION_NO": "0010",
                    "WORK_CENTER_NO": "WC-SMT", "WERKS": "6730",
                }]
            return []

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        meaning = result["so_planned_route"]["meaning"]
        self.assertIn("does NOT prove actual execution", meaning)
        self.assertEqual(
            result["so_planned_route"]["status"],
            "so_level_planned_route",
        )

    # ---- Five dimensions preserved in tool output keys ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_five_dimensions_present_in_tool_output(self, rows):
        """resolve_so_routing must return all five evidence dimensions as distinct keys."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            elif call_count[0] == 3:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT", "REVISION": "1",
                }]
            elif call_count[0] == 4:
                return []
            return []

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        self.assertIn("sap_operation_context", result)
        self.assertIn("production_level_classification", result)
        self.assertIn("part_level_routing", result)
        self.assertIn("finished_goods_part_routing", result)
        self.assertIn("so_planned_route", result)

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_no_candidate_keyword_in_any_output_status(self, rows):
        """Comprehensive: 'candidate' must never appear in any routing status field."""
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                return []
            elif call_count[0] == 2:
                return [{"PART_NO_FA": "20003377"}]
            elif call_count[0] == 3:
                return [{
                    "CONTRACT": "FVN", "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT", "REVISION": "1",
                }]
            elif call_count[0] == 4:
                return []
            return []

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        routing_keys = [
            "finished_goods_part_routing",
            "part_level_routing",
            "so_planned_route",
            "sap_operation_context",
            "production_level_classification",
        ]
        for key in routing_keys:
            status_value = result[key].get("status", "")
            self.assertNotIn(
                "candidate",
                status_value,
                f"Status for {key} must not contain 'candidate': got '{status_value}'",
            )


    # ---- Scope-validation guard for V_PRODUCTION_PLAN ORDER_NO ----

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_vpp_scope_mismatch_rejects_foreign_order(self, rows):
        """Foreign or missing ORDER_NO rows must never be exposed as this SO plan."""

        def side_effect(sql, binds, *args, **kwargs):
            if "TRACE.SAP_OPERATION_LIST" in sql:
                return []
            if "TRACE.MES_INTERNAL_UID" in sql:
                return [{"PART_NO_FA": "20003377"}]
            if "TRACE.V_PRODUCTION_PLAN" in sql:
                self.assertEqual(binds["order_no"], "1030247")
                return [
                    {"ORDER_NO": "1023944", "OPERATION_NO": "0010"},
                    {"OPERATION_NO": "0020"},
                ]
            if "FROM TRACE.ROUTING r" in sql:
                return [{
                    "CONTRACT": "FVN",
                    "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT",
                    "REVISION": "1",
                }]
            self.fail(f"Unexpected query in resolver test: {sql[:120]}")

        rows.side_effect = side_effect
        result = resolve_so_routing("1030247", "20003377")
        planned = result["so_planned_route"]

        self.assertEqual(planned["status"], "scope_mismatch")
        self.assertEqual(planned["query_error"], None)
        self.assertEqual(planned["count"], 0)
        self.assertEqual(planned["operations"], [])
        self.assertEqual(planned["scope_mismatch_count"], 2)
        self.assertEqual(
            planned["mismatched_source_orders"],
            ["1023944", "<missing ORDER_NO>"],
        )
        self.assertIn("SCOPE GUARD", planned["meaning"])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_vpp_padded_order_no_normalizes_and_accepts(self, rows):
        """A padded source ORDER_NO must normalize to the requested order."""

        def side_effect(sql, binds, *args, **kwargs):
            if "TRACE.SAP_OPERATION_LIST" in sql:
                return []
            if "TRACE.MES_INTERNAL_UID" in sql:
                return [{"PART_NO_FA": "20003377"}]
            if "TRACE.V_PRODUCTION_PLAN" in sql:
                self.assertEqual(binds["order_no"], "1030247")
                return [{"ORDER_NO": "000001030247", "OPERATION_NO": "0010"}]
            if "FROM TRACE.ROUTING r" in sql:
                return [{
                    "CONTRACT": "FVN",
                    "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT",
                    "REVISION": "1",
                }]
            self.fail(f"Unexpected query in resolver test: {sql[:120]}")

        rows.side_effect = side_effect
        result = resolve_so_routing("1030247", "20003377")
        planned = result["so_planned_route"]

        self.assertEqual(planned["status"], "so_level_planned_route")
        self.assertEqual(planned["count"], 1)
        self.assertEqual(planned["scope_mismatch_count"], 0)
        self.assertEqual(planned["operations"][0]["ORDER_NO"], "000001030247")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_vpp_query_error_remains_distinct_from_scope_mismatch(self, rows):
        """An actual VPP exception must remain query_error, not scope_mismatch."""

        def side_effect(sql, binds, *args, **kwargs):
            if "TRACE.SAP_OPERATION_LIST" in sql:
                return []
            if "TRACE.MES_INTERNAL_UID" in sql:
                return [{"PART_NO_FA": "20003377"}]
            if "TRACE.V_PRODUCTION_PLAN" in sql:
                raise RuntimeError("ORA-00942: table or view does not exist")
            if "FROM TRACE.ROUTING r" in sql:
                return [{
                    "CONTRACT": "FVN",
                    "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT",
                    "REVISION": "1",
                }]
            self.fail(f"Unexpected query in resolver test: {sql[:120]}")

        rows.side_effect = side_effect
        result = resolve_so_routing("1030247", "20003377")
        planned = result["so_planned_route"]

        self.assertEqual(planned["status"], "query_error")
        self.assertIn("ORA-00942", planned["query_error"])
        self.assertEqual(planned["scope_mismatch_count"], 0)
        self.assertEqual(planned["mismatched_source_orders"], [])

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_exact_order_no_bind_is_preserved(self, rows):
        """The VPP query must retain the exact ORDER_NO bind."""

        def side_effect(sql, binds, *args, **kwargs):
            if "TRACE.SAP_OPERATION_LIST" in sql:
                return []
            if "TRACE.MES_INTERNAL_UID" in sql:
                return [{"PART_NO_FA": "20003377"}]
            if "TRACE.V_PRODUCTION_PLAN" in sql:
                self.assertIn("WHERE order_no = :order_no", sql)
                self.assertEqual(binds["order_no"], "1030247")
                return [{"ORDER_NO": "1030247", "OPERATION_NO": "0010"}]
            if "FROM TRACE.ROUTING r" in sql:
                return [{
                    "CONTRACT": "FVN",
                    "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "STATION_NAME": "ICT",
                    "REVISION": "1",
                }]
            self.fail(f"Unexpected query in resolver test: {sql[:120]}")

        rows.side_effect = side_effect
        result = resolve_so_routing("1030247", "20003377")
        planned = result["so_planned_route"]

        self.assertEqual(planned["status"], "so_level_planned_route")
        self.assertEqual(planned["count"], 1)
        self.assertEqual(planned["scope_mismatch_count"], 0)


class RoutingCompletenessMetadataTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_all_five_routing_evidence_dimensions_expose_exhausted_scope(self, rows):
        def side_effect(sql, binds, *args, **kwargs):
            if "TRACE.SAP_OPERATION_LIST" in sql:
                return [{"ORDER_NO": "1030247", "WORK_CENTER_NO": "90006"}]
            if "TRACE.MES_INTERNAL_UID" in sql:
                return [{"PART_NO_FA": "20003377"}]
            if "FROM TRACE.ROUTING r" in sql:
                return [{"PART_NO": "20003377", "STATION_ID": 1, "IDX": 68118}]
            if "TRACE.V_PRODUCTION_PLAN" in sql:
                return [{"ORDER_NO": "1030247", "OPERATION_NO": "0010"}]
            self.fail(f"Unexpected query in routing completeness test: {sql[:120]}")

        rows.side_effect = side_effect
        result = resolve_so_routing("1030247", "20003377")

        self.assertTrue(result["page_exhausted"])
        self.assertTrue(result["scope_complete"])
        self.assertTrue(all(result["source_completeness"].values()))
        self.assertTrue(result["sap_operation_context"]["page_exhausted"])
        self.assertTrue(result["finished_goods_part_routing"]["scope_complete"])
        self.assertTrue(result["part_level_routing"]["scope_complete"])
        self.assertTrue(result["so_planned_route"]["scope_complete"])


    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_routing_station_dictionary_joins_station_id_to_dictionary_idx(self, rows):
        queries = []

        def side_effect(sql, binds, *args, **kwargs):
            queries.append(sql)
            normalized = sql.upper()
            if "TRACE.MES_INTERNAL_UID" in normalized:
                return [{"PART_NO_FA": "20003377"}]
            if "FROM TRACE.ROUTING R" in normalized:
                return [{
                    "CONTRACT": "0",
                    "MES_FINISHED_GOODS_PART_NO": "20003377",
                    "REVISION": "1",
                    "STATION_SEQUENCE": 2,
                    "IDX": 70001,
                    "STATION_ID": 41,
                    "STATION_CONTRACT": 7,
                    "STATION_IDX": 41,
                    "STATION_NAME": "PRE-POTTING",
                    "STATION_TABLE_NAME": "DATA_ATE_PRE_POTTING",
                    "RESERVE": None,
                    "COLLECT_DATA_FLAG": 1,
                    "FP_CALCULATE": 0,
                    "AREA": "POTTING",
                }]
            return []

        rows.side_effect = side_effect
        result = resolve_so_routing("1027474", "20003377")

        route_queries = [
            sql for sql in queries if "FROM TRACE.ROUTING R" in sql.upper()
        ]
        self.assertTrue(route_queries)
        for sql in route_queries:
            self.assertIn("ON RS.IDX = R.STATION_ID", sql.upper())
            self.assertNotIn("RS.CONTRACT = R.CONTRACT", sql.upper())
        self.assertEqual(
            result["part_level_routing"]["stations"][0]["STATION_NAME"],
            "PRE-POTTING",
        )
        self.assertEqual(
            result["part_level_routing"]["stations"][0]["STATION_TABLE_NAME"],
            "DATA_ATE_PRE_POTTING",
        )


if __name__ == "__main__":
    unittest.main()
