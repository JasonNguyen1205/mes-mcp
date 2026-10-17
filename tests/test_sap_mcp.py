from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import (
    _identifier, _metadata_identifier, SAP_OBJECTS, SAP_REFERENCE_OBJECTS,
    SAP_COMPATIBILITY_OBJECTS,
    sap_link_health, query_sap_link, order_component_requirements,
    material_procurement_evidence, material_readiness_evidence,
    order_material_staging_readiness, _sap_matnr_lookup, _sap_rows, _rows, sample_sap_row,
)
from mes_mcp.tools.sap import _sap_knowledge_search

class SapLinkHealthTests(unittest.TestCase):
    def test_health_uses_exact_dual_query(self):
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"PING": 1}]) as rows:
            result = sap_link_health()
        self.assertEqual(rows.call_args.args[0], "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL")
        self.assertIn("probe_nonce", rows.call_args.args[1])
        self.assertEqual(result["status"], "HEALTHY")
        self.assertTrue(result["reachable"])
        self.assertEqual(result["link"], "S4")
        self.assertEqual(result["mode"], "read_only")
        self.assertTrue(result["checked_at"].endswith("+00:00"))

    def test_health_reports_remote_error_without_credentials(self):
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=RuntimeError("ORA-12541: TNS:no listener")):
            result = sap_link_health()
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertFalse(result["reachable"])
        self.assertEqual(result["error_type"], "RuntimeError")
        self.assertTrue(result["checked_at"].endswith("+00:00"))
        self.assertNotIn("password", result["error_message"].lower())

    def test_query_sap_link_wraps_existing_where_and_order_by(self):
        query = "SELECT AUFNR FROM SAPSR3.AUFK@S4 WHERE MANDT = '500' ORDER BY AUFNR"
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"AUFNR": "000001234567"}]) as rows:
            result = query_sap_link("AUFK", query, limit=1)

        executed_sql, executed_binds = rows.call_args.args[:2]
        self.assertIn("SELECT * FROM (SELECT AUFNR FROM SAPSR3.AUFK@S4 WHERE", executed_sql)
        self.assertIn("ORDER BY AUFNR) SAP_QUERY_PAGE WHERE ROWNUM <= :b_limit", executed_sql)
        self.assertEqual(executed_binds, {"b_limit": 1})
        self.assertEqual(result["rows_returned"], 1)
        self.assertEqual(rows.call_args.kwargs["timeout_ms"], 60000)

    def test_sample_sap_row_uses_required_star_rownum_query(self):
        with patch(
            "mes_mcp.connectors.sap_oracle._sap_rows",
            return_value=[{"MATNR": "000000000001962170"}],
        ) as rows:
            result = sample_sap_row("MARA", timeout_ms=60000)
        sql, binds = rows.call_args.args[:2]
        self.assertEqual(
            sql,
            "SELECT * FROM (SELECT * FROM SAPSR3.MARA@S4 WHERE ROWNUM <= 1) SAP_QUERY_PAGE WHERE ROWNUM <= :b_limit",
        )
        self.assertEqual(binds, {"b_limit": 1})
        self.assertEqual(result["status"], "VERIFIED_ROW")
        self.assertEqual(result["rows_returned"], 1)

    def test_query_sap_link_rejects_mismatched_remote_source(self):
        with self.assertRaisesRegex(ValueError, "does not match allowlisted object"):
            query_sap_link("AUFK", "SELECT USERNAME FROM SAPSR3.USR02@S4", limit=1)

    def test_connection_status_uses_currently_verified_dual_probe(self):
        from mes_mcp.connectors.sap_oracle import connection_status
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"REACHABLE": 1}]) as rows:
            result = connection_status()
        self.assertEqual(rows.call_args.args[0], "SELECT 1 AS REACHABLE FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL")
        self.assertIn("probe_nonce", rows.call_args.args[1])
        self.assertTrue(result["reachable"])
        self.assertTrue(result["checked_at"].endswith("+00:00"))


class SapMcpAllowlistTests(unittest.TestCase):
    def test_known_standard_and_custom_objects(self):
        self.assertEqual(_identifier("resb"), "RESB")
        self.assertEqual(_identifier("zfwvn_po_sched"), "ZFWVN_PO_SCHED")

    def test_sap_tool_descriptors_explain_metadata_vs_business_row_access(self):
        from mes_mcp.tools.sap import build_sap_bundle
        descriptions = {tool.name: tool.description for tool in build_sap_bundle().tools}
        self.assertIn("metadata-only", descriptions["sap_allowed_objects"])
        self.assertIn("COLUMN_ID", descriptions["sap_object_columns"])
        self.assertIn("UNVERIFIED", descriptions["sap_order_component_requirements"])

    def test_sql_corrections_are_searchable_from_mes_sap_knowledge_tool(self):
        result = _sap_knowledge_search("VBEP EDATU Basic Start Date GSTRP", limit=20)
        sources = {item["source"] for item in result["results"]}
        self.assertIn("SAP_SQL_QUERY_CORRECTIONS.md", sources)
        self.assertTrue(any("VBEP.EDATU" in item["text"] for item in result["results"]))

    def test_user_provided_bom_stock_reference_is_searchable(self):
        from mes_mcp.tools.sap import _sap_knowledge_search
        result = _sap_knowledge_search("BOM phantom MAST STKO STAS STPO MARD stock", limit=20)
        sources = {item["source"] for item in result["results"]}
        self.assertIn("SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md", sources)
        hit = next(item for item in result["results"] if item["source"] == "SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md")
        self.assertIn("reference", hit["text"].lower())

    def test_rejects_unapproved_object(self):
        with self.assertRaises(ValueError):
            _identifier("USR02")

    def test_rejects_injection(self):
        with self.assertRaises(ValueError):
            _identifier("RESB WHERE 1=1")

    def test_allowlist_is_not_empty(self):
        self.assertIn("EKBE", SAP_OBJECTS)
        self.assertIn("MARD", SAP_OBJECTS)
        self.assertIn("MCHB", SAP_OBJECTS)
        self.assertIn("VBAK", SAP_REFERENCE_OBJECTS)
        self.assertNotIn("VBAK", SAP_OBJECTS)
        self.assertEqual(_metadata_identifier("vbep"), "VBEP")
        self.assertIn("MKPF", SAP_COMPATIBILITY_OBJECTS)
        self.assertIn("MSEG", SAP_COMPATIBILITY_OBJECTS)
        with self.assertRaises(ValueError):
            _identifier("VBAK")  # metadata candidate is not business-row approved
        with self.assertRaises(ValueError):
            _identifier("MSEG")  # S/4 predecessor is metadata-only

    def test_catalog_metadata_uses_select_star_and_bounded_pagination(self):
        from mes_mcp.connectors.sap_oracle import object_columns
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[
            {"OWNER": "SAPSR3", "TABLE_NAME": "MARA", "COLUMN_ID": 1, "COLUMN_NAME": "MANDT"},
        ]) as rows:
            result = object_columns("MARA", after_column_id=0, page_size=10, metadata_source="catalog")
        sql = rows.call_args.args[0]
        self.assertIn("SELECT *", sql)
        self.assertIn("FROM ALL_TAB_COLUMNS@S4", sql)
        self.assertEqual(rows.call_args.args[1], {"name": "MARA", "after_column_id": 0})
        self.assertEqual(rows.call_args.kwargs["limit"], 10)
        self.assertEqual(result[0]["COLUMN_NAME"], "MANDT")

    def test_reference_object_metadata_is_discovery_only_and_paginated(self):
        from mes_mcp.connectors.sap_oracle import object_columns, object_inventory
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[
            {"OWNER": "SAPSR3", "TABLE_NAME": "VBAK", "COLUMN_ID": 1, "COLUMN_NAME": "MANDT"},
            {"OWNER": "SAPSR3", "TABLE_NAME": "VBAK", "COLUMN_ID": 2, "COLUMN_NAME": "VBELN"},
        ]) as rows:
            columns = object_columns("VBAK", after_column_id=1, page_size=2)
        self.assertEqual([item["COLUMN_ID"] for item in columns], [1, 2])
        self.assertEqual(rows.call_args.args[1], {"name": "VBAK", "after_column_id": 1})
        self.assertEqual(rows.call_args.kwargs["limit"], 2)
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as rows:
            inventory = object_inventory(["VBAK"])
        self.assertEqual(rows.call_args.args[1], {"name": "VBAK"})
        self.assertEqual(inventory["results"][0]["status"], "not_returned")

    def test_inventory_default_batch_is_bounded_to_ten(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[] ) as rows:
            result = object_inventory()
        self.assertEqual(result["requested"], 10)
        self.assertEqual(rows.call_count, 10)

    def test_inventory_rejects_empty_explicit_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory([])

    def test_inventory_rejects_oversized_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory(sorted(SAP_OBJECTS)[:11])

    def test_component_requirements_uses_verified_shop_order_bridge_and_resb(self):
        bridge = [{"ORDER_NO": "1027475", "AUFNR": "000001027475", "WERKS": "6730"}]
        resb = [{"AUFNR": "000001027475", "MATNR": "000000000020000712",
                 "COMP_PART_NO": "20000712", "REQUIRED_QTY": 38400,
                 "WITHDRAWN_QTY": 0, "OPEN_QTY": 38400, "UOM": "ST",
                 "DELETION_FLAG": None}]
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=bridge) as local_rows, \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=resb) as sap_rows:
            result = order_component_requirements("1027475")
        self.assertEqual(local_rows.call_count, 1)
        self.assertIn("TRACE.SAP_SHOP_ORDERS", local_rows.call_args.args[0])
        self.assertIn("SAPSR3.RESB@S4", sap_rows.call_args.args[0])
        self.assertEqual(sap_rows.call_args.args[1]["aufnr_0"], "000001027475")
        self.assertEqual(result["evidence_status"], "VERIFIED_LIVE_RESB_ROWS")
        self.assertEqual(result["rows"][0]["COMP_PART_NO"], "20000712")
        self.assertEqual(result["so_no"], "1027475")
        self.assertEqual(result["mapped_production_order_count"], 1)
        self.assertEqual(result["component_demand_summary"][0]["open_qty"], 38400)

    def test_component_requirements_aggregates_multiple_production_orders_at_so_grain(self):
        bridge = [
            {"ORDER_NO": "MES-1", "AUFNR": "0001", "WERKS": "6730"},
            {"ORDER_NO": "MES-1", "AUFNR": "0002", "WERKS": "6730"},
        ]
        resb = [
            {"AUFNR": "0001", "COMP_PART_NO": "MAT-1", "PLANT": "6730", "REQUIRED_QTY": 10,
             "WITHDRAWN_QTY": 2, "OPEN_QTY": 8, "UOM": "ST", "DELETION_FLAG": None},
            {"AUFNR": "0002", "COMP_PART_NO": "MAT-1", "PLANT": "6730", "REQUIRED_QTY": 15,
             "WITHDRAWN_QTY": 5, "OPEN_QTY": 10, "UOM": "ST", "DELETION_FLAG": None},
            {"AUFNR": "0002", "COMP_PART_NO": "MAT-2", "PLANT": "6730", "REQUIRED_QTY": 2,
             "WITHDRAWN_QTY": 0, "OPEN_QTY": 2, "UOM": "KG", "DELETION_FLAG": None},
        ]
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=bridge), \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=resb) as sap_rows:
            result = order_component_requirements("MES-1")
        self.assertIn("AUFNR IN", sap_rows.call_args.args[0])
        self.assertEqual(sap_rows.call_args.args[1]["aufnr_0"], "0001")
        self.assertEqual(sap_rows.call_args.args[1]["aufnr_1"], "0002")
        self.assertEqual(result["mapped_production_order_count"], 2)
        mat1 = next(row for row in result["component_demand_summary"] if row["component_material"] == "MAT-1")
        self.assertEqual(mat1["required_qty"], 25)
        self.assertEqual(mat1["withdrawn_qty"], 7)
        self.assertEqual(mat1["open_qty"], 18)
        self.assertEqual(result["demand_totals_by_uom"], [
            {"uom": "KG", "required_qty": 2.0, "withdrawn_qty": 0.0, "open_qty": 2.0},
            {"uom": "ST", "required_qty": 25.0, "withdrawn_qty": 7.0, "open_qty": 18.0},
        ])

    def test_component_requirements_does_not_query_resb_without_bridge(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]), \
             patch("mes_mcp.connectors.sap_oracle._sap_rows") as sap_rows:
            result = order_component_requirements("MES-1")
        sap_rows.assert_not_called()
        self.assertEqual(result["evidence_status"], "UNVERIFIED_SOURCE_EXCLUDED")

    def test_procurement_does_not_claim_eta_or_allocation(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]):
            result = material_procurement_evidence("MAT-1")
        self.assertEqual(result["allocation_status"], "NOT_PROVEN_TO_PRODUCTION_ORDER")
        self.assertIn("do not label as ETD/ETA", result["date_semantics"])

    def test_readiness_stays_unverified(self):
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements",
                   return_value={"rows": [{"COMP_PART_NO": "MAT-1"}], "order_no": "MES-1"}), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]) as rows, \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "NOT_FOUND"}) as staging:
            result = material_readiness_evidence("MES-1")
        self.assertEqual(rows.call_count, 0)
        staging.assert_not_called()
        self.assertEqual(result["procurement_readiness"], "UNVERIFIED")
        self.assertNotIn("mes_line_staging", result)
        self.assertNotIn("mes_actual_issue", result)
        self.assertIn("no MES material-issue, staging, fulfillment or MI source used for Material Readiness", result["excluded_claims"])
        self.assertIn("no PO-to-order allocation by material number alone", result["excluded_claims"])

    def test_readiness_uses_production_order_plant_when_caller_plant_mismatches(self):
        demand = {"rows": [{"COMP_PART_NO": "MAT-1"}], "order_no": "MES-1",
                  "bridge": {"WERKS": "6710", "AUFNR": "000001000001"}}
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=demand), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]) as rows, \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "UNVERIFIED"}):
            result = material_readiness_evidence("MES-1", plant="6730")
        po_call = next(call for call in rows.call_args_list if "TRACE.MV_PURCHASE_ORDERS" in call.args[0])
        self.assertEqual(po_call.args[1]["plant"], "6710")
        procurement = result["candidate_procurement"]
        self.assertEqual(procurement["plant"], "6710")
        self.assertEqual(procurement["plant_resolution"], "SAP_SHOP_ORDERS.WERKS")
        self.assertEqual(procurement["requested_plant"], "6730")
        self.assertTrue(procurement["requested_plant_differs_from_order"])

    def test_sap_matnr_normalization_preserves_non_numeric_keys(self):
        self.assertEqual(_sap_matnr_lookup("01825591"), "000000000001825591")
        self.assertEqual(_sap_matnr_lookup("000000000001825591"), "000000000001825591")
        self.assertEqual(_sap_matnr_lookup("MAT-1"), "MAT-1")

    def test_readiness_uses_normalized_keys_and_retains_original_material_code(self):
        demand_rows = [
            {"COMP_PART_NO": "01825591"},
            {"COMP_PART_NO": "01847650"},
            {"COMP_PART_NO": "MAT-1"},
        ]
        po_row = {"MATERIALNO": "000000000001825591", "PURCHASENO": "4500094400", "ITEM": "00010"}
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements",
                   return_value={"rows": demand_rows, "order_no": "1029957",
                          "bridge": {"WERKS": "6730", "AUFNR": "000001029957"}}), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[po_row]) as rows, \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "NOT_READY"}):
            result = material_readiness_evidence("1029957")
        po_call = next(call for call in rows.call_args_list
                       if "TRACE.MV_PURCHASE_ORDERS" in call.args[0])
        binds = po_call.args[1]
        self.assertIn("000000000001825591", binds.values())
        self.assertIn("000000000001847650", binds.values())
        self.assertIn("MAT-1", binds.values())
        self.assertEqual(result["candidate_procurement"]["rows"][0]["component_material_codes_original"], ["01825591"])
        self.assertEqual(result["candidate_procurement"]["rows"][0]["material_key_normalized"], "000000000001825591")
        mapping = result["candidate_procurement"]["material_key_mapping"]
        self.assertIn({"component_material_code_original": "01825591", "sap_matnr_normalized": "000000000001825591"}, mapping)
        self.assertEqual(result["overall_material_readiness"], "UNVERIFIED")

    def test_staging_readiness_reads_custom_fulfillment_views_but_stays_unverified(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[
            {"ORDER_NO": "MES-1", "BB_RECEIVED": 0}
        ]) as rows:
            result = order_material_staging_readiness("MES-1")
        self.assertEqual(rows.call_count, 2)
        self.assertIn("TRACE.V_MATERIAL_FULFILL_FG_STATUS", rows.call_args_list[0].args[0])
        self.assertIn("TRACE.V_MATERIAL_FULFILL_MI_STATUS", rows.call_args_list[1].args[0])
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["staging_status"], "UNVERIFIED")
        self.assertEqual(result["evidence"]["fg_fulfillment"]["status"], "VERIFIED_ROWS")

class SapRowsHelperTests(unittest.TestCase):
    """SAP helper queries must use the unified MES read-only query function."""

    def test_delegates_to_unified_mes_query_with_binds_and_limits(self):
        with patch(
            "mes_mcp.connectors.oracle_mes.read_only_query",
            return_value={"rows": [{"REACHABLE": 1}], "result_status": "VERIFIED"},
        ) as query:
            result = _sap_rows("SELECT 1 AS REACHABLE FROM DUAL@S4", {"p": 1}, limit=5, timeout_ms=999999)
        query.assert_called_once_with(
            sql="SELECT 1 AS REACHABLE FROM DUAL@S4",
            binds={"p": 1},
            limit=5,
            timeout_ms=60000,
        )
        self.assertEqual(result, [{"REACHABLE": 1}])

    def test_local_projection_reads_use_the_unified_mes_query_path(self):
        with patch(
            "mes_mcp.connectors.oracle_mes.read_only_query",
            return_value={"rows": [{"COUNT": 2}], "result_status": "VERIFIED"},
        ) as query:
            result = _rows("SELECT COUNT(*) AS COUNT FROM TRACE.MV_PURCHASE_ORDERS", limit=1)
        query.assert_called_once_with(
            sql="SELECT COUNT(*) AS COUNT FROM TRACE.MV_PURCHASE_ORDERS",
            binds={},
            limit=1,
            timeout_ms=15000,
        )
        self.assertEqual(result, [{"COUNT": 2}])

    def test_empty_success_is_empty_not_an_error(self):
        with patch(
            "mes_mcp.connectors.oracle_mes.read_only_query",
            return_value={"rows": [], "result_status": "NOT_FOUND"},
        ):
            self.assertEqual(_sap_rows("SELECT 1 FROM DUAL@S4", limit=1), [])

    def test_unverified_result_raises_and_is_not_converted_to_empty(self):
        with patch(
            "mes_mcp.connectors.oracle_mes.read_only_query",
            return_value={"rows": [], "result_status": "UNVERIFIED", "error": "DPY-4011 timeout"},
        ):
            with self.assertRaisesRegex(RuntimeError, "DPY-4011"):
                _sap_rows("SELECT 1 FROM DUAL@S4", limit=1)

    def test_validates_limit_bounds_before_query(self):
        with patch("mes_mcp.connectors.oracle_mes.read_only_query") as query:
            with self.assertRaises(ValueError):
                _sap_rows("SELECT 1 FROM DUAL@S4", limit=0)
            with self.assertRaises(ValueError):
                _sap_rows("SELECT 1 FROM DUAL@S4", limit=501)
        query.assert_not_called()


if __name__ == "__main__":
    unittest.main()
