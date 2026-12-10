"""Focused tests for sap_warehouse_stock_category_document_link_evidence (MR 83835 §12).

Covers:
- Parameter validation / gating (material, plant, sloc, batch, limit)
- No readiness inference in return values
- Tool registration in tools/sap.py
"""

import unittest
from unittest.mock import patch


class TestWarehouseStockCategoryParameterGating(unittest.TestCase):
    """Verify input validation boundaries."""

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_missing_material_returns_unverified(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="", plant="500", storage_location="0001"
        )
        self.assertEqual(result["status"], "UNVERIFIED")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_missing_plant_returns_unverified(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="", storage_location="0001"
        )
        self.assertEqual(result["status"], "UNVERIFIED")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_missing_sloc_returns_unverified(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location=""
        )
        self.assertEqual(result["status"], "UNVERIFIED")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_invalid_plant_non_digit(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="abc", storage_location="0001"
        )
        self.assertEqual(result["status"], "UNVERIFIED")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_plant_too_long(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="12345", storage_location="0001"
        )
        self.assertEqual(result["status"], "UNVERIFIED")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_limit_zero(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001", limit=0
        )
        self.assertEqual(result["status"], "UNVERIFIED")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_limit_over_100(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001", limit=101
        )
        self.assertEqual(result["status"], "UNVERIFIED")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_limit_boundary_1(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001", limit=1
        )
        self.assertNotIn("limit must be between", result.get("error", ""))

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_limit_boundary_100(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001", limit=100
        )
        self.assertNotIn("limit must be between", result.get("error", ""))

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_batch_too_long(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001",
            batch="a" * 41,
        )
        self.assertEqual(result["status"], "UNVERIFIED")


class TestWarehouseStockCategoryEvidenceFlow(unittest.TestCase):
    """Verify the evidence chain does not infer readiness."""

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_empty_aqua_returns_no_quant(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        mock_wms.return_value = {
            "status": "VERIFIED_SCOPE_NO_QUANTS",
            "rows": [],
        }
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001"
        )
        self.assertEqual(result["status"], "VERIFIED_SCOPE_NO_QUANTS")

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_schema_unverified_aqua(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        mock_wms.return_value = {
            "status": "UNVERIFIED_SCHEMA",
            "error": "schema error",
            "rows": [],
        }
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001"
        )
        self.assertIn("AQUA seed did not complete", result.get("note", ""))

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_read_only_flag_present(self, mock_wms):
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        mock_wms.return_value = {"rows": [], "status": "VERIFIED_SCOPE_NO_QUANTS"}
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001"
        )
        self.assertTrue(result.get("read_only"))

    def test_no_readiness_keywords_in_empty_aqua_result(self):
        """The result must NOT contain readiness inference keywords."""
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001"
        )
        for keyword in ("READY", "SHORTAGE", "AVAILABLE", "ALLOCATED", "RELEASED"):
            self.assertNotIn(keyword, str(result))

    @patch("src.mes_mcp.connectors.sap_oracle.warehouse_managed_stock_evidence")
    def test_scientific_interpretation_present(self, mock_wms):
        """When AQUA returns quant rows the full path carries interpretation."""
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        # Provide rows so we exercise the non-early-return code path
        mock_wms.return_value = {
            "status": "VERIFIED_ROWS",
            "rows": [{"GUID_STOCK_HEX": "A1B2C3D4"}],
        }
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001"
        )
        self.assertIn("interpretation", result)

    def test_empty_aqua_result_has_note(self):
        """Early-return paths carry an informative note."""
        from src.mes_mcp.connectors.sap_oracle import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        result = sap_warehouse_stock_category_document_link_evidence(
            material_no="12345", plant="500", storage_location="0001"
        )
        self.assertIn("note", result)


class TestWarehouseStockCategoryToolRegistration(unittest.TestCase):
    """Verify the tool is registered in tools/sap.py."""

    def test_tool_descriptors_exists(self):
        from src.mes_mcp.tools import sap as sap_tools
        descriptor = getattr(sap_tools, "TOOL_DESCRIPTORS", None)
        if descriptor is not None:
            desc = descriptor.get(
                "sap_warehouse_stock_category_document_link_evidence"
            )
            self.assertIsNotNone(desc)
            self.assertIn("TCAT", desc)

    def test_importable_wrapper(self):
        from src.mes_mcp.tools.sap import (
            sap_warehouse_stock_category_document_link_evidence,
        )
        self.assertTrue(callable(sap_warehouse_stock_category_document_link_evidence))


if __name__ == "__main__":
    unittest.main()
