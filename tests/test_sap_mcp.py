from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import (
    _identifier, SAP_OBJECTS, sap_link_health, order_component_requirements,
    material_procurement_evidence, material_readiness_evidence,
    order_material_staging_readiness, _sap_matnr_lookup, _sap_rows,
)
from sap_mcp import oracle as legacy_sap_oracle

class SapLinkHealthTests(unittest.TestCase):
    def test_health_uses_exact_dual_query(self):
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"DUMMY": "X"}]) as rows:
            result = sap_link_health()
        self.assertEqual(rows.call_args.args[0], 'SELECT * FROM DUAL@"S4"')
        self.assertEqual(result["status"], "healthy")
        self.assertTrue(result["reachable"])
        self.assertEqual(result["link"], "S4")
        self.assertEqual(result["mode"], "read_only")

    def test_health_reports_remote_error_without_credentials(self):
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=RuntimeError("ORA-12541: TNS:no listener")):
            result = sap_link_health()
        self.assertEqual(result["status"], "unhealthy")
        self.assertFalse(result["reachable"])
        self.assertEqual(result["error_type"], "RuntimeError")
        self.assertNotIn("password", result["error_message"].lower())


class SapMcpAllowlistTests(unittest.TestCase):
    def test_known_standard_and_custom_objects(self):
        self.assertEqual(_identifier("resb"), "RESB")
        self.assertEqual(_identifier("zfwvn_po_sched"), "ZFWVN_PO_SCHED")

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

    def test_inventory_rejects_empty_explicit_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory([])

    def test_inventory_rejects_oversized_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory(sorted(SAP_OBJECTS)[:11])

    def test_component_query_uses_bound_mes_dataset_order(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[{"ORDER_NO": "MES-1", "QTY_ISSUED": 2.5}]) as rows:
            result = order_component_requirements("MES-1")
        self.assertEqual(result["rows"][0]["ORDER_NO"], "MES-1")
        self.assertEqual(result["rows"][0]["QTY_ISSUED"], 2.5)
        self.assertEqual(result["rows"][0]["MES_LOADED_QTY_ISSUED"], 2.5)
        self.assertEqual(result["rows"][0]["mes_loaded_qty_issued"], 2.5)
        self.assertEqual(result["rows"][0]["ifs_issued_qty"], 2.5)
        self.assertEqual(rows.call_args.args[1], {"order_no": "MES-1"})
        self.assertIn("material dataset loaded into MES", result["order_no_semantics"])
        self.assertEqual(result["display_label"], "Thông tin nguyên vật liệu đã được load xuống MES")
        self.assertIn("legacy physical table", result["source_semantics"])

    def test_legacy_sap_module_exposes_canonical_issued_quantity_aliases(self):
        with patch("sap_mcp.oracle._rows", return_value=[{"ORDER_NO": "MES-1", "QTY_ISSUED": 3}]) as rows:
            result = legacy_sap_oracle.order_component_requirements("MES-1")
        component = result["rows"][0]
        self.assertEqual(component["QTY_ISSUED"], 3)
        self.assertEqual(component["MES_LOADED_QTY_ISSUED"], 3.0)
        self.assertEqual(component["mes_loaded_qty_issued"], 3.0)
        self.assertEqual(component["ifs_issued_qty"], 3.0)
        self.assertEqual(rows.call_args.args[1], {"order_no": "MES-1"})

    def test_procurement_does_not_claim_eta_or_allocation(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]):
            result = material_procurement_evidence("MAT-1")
        self.assertEqual(result["allocation_status"], "NOT_PROVEN_TO_PRODUCTION_ORDER")
        self.assertIn("do not label as ETD/ETA", result["date_semantics"])

    def test_readiness_stays_unverified(self):
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements",
                   return_value={"rows": [{"COMP_PART_NO": "MAT-1"}], "order_no": "MES-1"}), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]), \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "NOT_FOUND"}):
            result = material_readiness_evidence("MES-1")
        self.assertEqual(result["procurement_readiness"], "UNVERIFIED")
        self.assertEqual(result["mes_line_staging"]["staging_status"], "NOT_FOUND")
        self.assertIn("no PO-to-order allocation by material number alone", result["excluded_claims"])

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
                   return_value={"rows": demand_rows, "order_no": "1029957"}), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[po_row]) as rows, \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "NOT_READY"}):
            result = material_readiness_evidence("1029957")
        binds = rows.call_args.args[1]
        self.assertIn("000000000001825591", binds.values())
        self.assertIn("000000000001847650", binds.values())
        self.assertIn("MAT-1", binds.values())
        self.assertEqual(result["candidate_procurement"]["rows"][0]["component_material_codes_original"], ["01825591"])
        self.assertEqual(result["candidate_procurement"]["rows"][0]["material_key_normalized"], "000000000001825591")
        mapping = result["candidate_procurement"]["material_key_mapping"]
        self.assertIn({"component_material_code_original": "01825591", "sap_matnr_normalized": "000000000001825591"}, mapping)
        self.assertEqual(result["overall_material_readiness"], "UNVERIFIED")

    def test_staging_readiness_uses_final_destination_receipt(self):
        mocked = [
            [{"ORDER_NO": "MES-1", "AUFNR": "0001", "PART_NO": "FG", "DEPARTMENT_NO": "V3500",
              "NEED_DATE": None, "REVISED_START_DATE": None, "OBJSTATE": "Released",
              "AUFNR_VARIANTS": 1, "PART_VARIANTS": 1, "DEPARTMENT_VARIANTS": 1}],
            [{"ORDER_NO": "MES-1", "PART_NO": "FG", "COMP_PART_NO": "MAT-1", "COMP_PART_DESCR": "Part",
              "UOM": "ST", "OPTIONAL_PART": 0, "REQUIRED_QTY": 10, "MES_LOADED_QTY_ISSUED": 0,
              "SOURCE_ROWS": 1, "COMPONENT_DUE_DATE": None}],
            [{"ORDER_NO": "MES-1", "PART_NO": "FG", "COMPONENT_PART_NO": "MAT-1",
              "BB_RECEIVED_QTY": 6, "MI_RECEIVED_QTY": 0, "WHS_PICKING_QTY": 10,
              "IC_RECEIVED_QTY": 0, "MARKET_TRANSFERRED_QTY": 0, "TRANSFER_COUNT": 2,
              "LAST_TRANSFER_AT": None, "LAST_RECEIVE_AT": None}],
        ]
        with patch("mes_mcp.connectors.sap_oracle._rows", side_effect=mocked):
            result = order_material_staging_readiness("MES-1")
        self.assertEqual(result["staging_status"], "NOT_READY")
        self.assertEqual(result["component_summary"]["in_progress"], 1)
        self.assertEqual(result["components"][0]["gap_to_destination_qty"], 4)

class SapRowsHelperTests(unittest.TestCase):
    """Deterministic tests proving _sap_rows routing and behaviour with a fake pool."""

    def test_uses_fake_pool_acquire_path(self):
        fake_pool = unittest.mock.MagicMock()
        fake_conn = unittest.mock.MagicMock()
        fake_pool.acquire.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_conn)
        fake_pool.acquire.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)

        with patch("mes_mcp.connectors.sap_oracle._sap_s4_pool", return_value=fake_pool):
            _sap_rows("SELECT 1 FROM DUAL@S4", limit=5, timeout_ms=5000)

        fake_pool.acquire.assert_called_once()

    def test_passes_sql_and_binds_to_cursor(self):
        fake_pool = unittest.mock.MagicMock()
        fake_conn = unittest.mock.MagicMock()
        fake_cur = unittest.mock.MagicMock()
        fake_cur.description = [("C1", None), ("C2", None)]
        fake_cur.fetchmany.return_value = [(1, "a"), (2, "b")]
        fake_cursor_ctx = unittest.mock.MagicMock()
        fake_cursor_ctx.__enter__ = unittest.mock.MagicMock(return_value=fake_cur)
        fake_cursor_ctx.__exit__ = unittest.mock.MagicMock(return_value=False)
        fake_conn.cursor.return_value = fake_cursor_ctx
        fake_pool.acquire.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_conn)
        fake_pool.acquire.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)

        with patch("mes_mcp.connectors.sap_oracle._sap_s4_pool", return_value=fake_pool):
            result = _sap_rows("SELECT :b1, :b2 FROM DUAL@S4", {"b1": 10, "b2": 20}, limit=5)

        fake_conn.cursor.assert_called_once()
        fake_cur.execute.assert_called_once_with("SELECT :b1, :b2 FROM DUAL@S4", {"b1": 10, "b2": 20})
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0], {"C1": 1, "C2": "a"})

    def test_validates_limit_bounds(self):
        with patch("mes_mcp.connectors.sap_oracle._sap_s4_pool"):
            with self.assertRaises(ValueError):
                _sap_rows("SELECT 1", limit=0)
            with self.assertRaises(ValueError):
                _sap_rows("SELECT 1", limit=501)

    def test_valid_limit_range_passes(self):
        fake_pool = unittest.mock.MagicMock()
        fake_conn = unittest.mock.MagicMock()
        fake_cur = unittest.mock.MagicMock()
        fake_cur.description = [("X", None)]
        fake_cur.fetchmany.return_value = []
        fake_conn.cursor.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_cur)
        fake_conn.cursor.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)
        fake_pool.acquire.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_conn)
        fake_pool.acquire.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)

        with patch("mes_mcp.connectors.sap_oracle._sap_s4_pool", return_value=fake_pool):
            _sap_rows("SELECT 1", limit=1)
            _sap_rows("SELECT 1", limit=500)

    def test_applies_call_timeout(self):
        fake_pool = unittest.mock.MagicMock()
        fake_conn = unittest.mock.MagicMock()
        fake_cur = unittest.mock.MagicMock()
        fake_cur.description = [("X", None)]
        fake_cur.fetchmany.return_value = []
        fake_conn.cursor.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_cur)
        fake_conn.cursor.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)
        fake_pool.acquire.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_conn)
        fake_pool.acquire.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)

        with patch("mes_mcp.connectors.sap_oracle._sap_s4_pool", return_value=fake_pool):
            _sap_rows("SELECT 1", timeout_ms=9999)

        self.assertEqual(fake_conn.call_timeout, 9999)

    def test_maps_columns_and_respects_limit(self):
        fake_pool = unittest.mock.MagicMock()
        fake_conn = unittest.mock.MagicMock()
        fake_cur = unittest.mock.MagicMock()
        fake_cur.description = [("COL_A", None), ("COL_B", None)]
        fake_cur.fetchmany.side_effect = [
            [(1, "x"), (2, "y"), (3, "z")],
            [],
        ]
        fake_conn.cursor.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_cur)
        fake_conn.cursor.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)
        fake_pool.acquire.return_value.__enter__ = unittest.mock.MagicMock(return_value=fake_conn)
        fake_pool.acquire.return_value.__exit__ = unittest.mock.MagicMock(return_value=False)

        with patch("mes_mcp.connectors.sap_oracle._sap_s4_pool", return_value=fake_pool):
            result = _sap_rows("SELECT COL_A, COL_B FROM T", limit=2)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["COL_A"], 1)
        self.assertEqual(result[1]["COL_B"], "y")

    def test_descriptive_error_on_bad_limit(self):
        fake_pool = unittest.mock.MagicMock()
        with patch("mes_mcp.connectors.sap_oracle._sap_s4_pool", return_value=fake_pool):
            with self.assertRaisesRegex(ValueError, "between 1 and 500"):
                _sap_rows("SELECT 1", limit=0)


if __name__ == "__main__":
    unittest.main()
