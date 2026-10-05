from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.connectors.oracle_mes import (
    _json_value,
    _sanitize_blob_json,
    _stable_mask,
    connection_status,
    semantic_objects,
    semantic_sample,
    semantic_overlap,
    semantic_column_candidates,
)


class OracleMesSemanticTests(unittest.TestCase):
    def test_blob_bytes_are_parsed_as_json(self):
        self.assertEqual(_json_value(b'{"result":true,"count":2}'), {"result": True, "count": 2})

    @patch.dict("os.environ", {"MES_MCP_PSEUDONYM_KEY": "unit-test-secret"})
    def test_blob_json_redacts_sensitive_fields_and_masks_serials(self):
        result = _sanitize_blob_json({
            "SERIAL_NO": "SN-001",
            "EMPLOYEE_ID": "12345",
            "station": "ICT",
        })
        self.assertTrue(result["SERIAL_NO"].startswith("ID_"))
        self.assertEqual(result["EMPLOYEE_ID"], "[REDACTED]")
        self.assertEqual(result["station"], "ICT")

    @patch("mes_mcp.connectors.oracle_mes._rows")
    def test_semantic_objects_are_dictionary_discovered(self, rows):
        rows.return_value = [{"OWNER": "TRACE", "OBJECT_NAME": "MES_SERIAL_LINK", "OBJECT_TYPE": "TABLE"}]
        result = semantic_objects("trace", 10)
        self.assertEqual(result["objects"][0]["OBJECT_NAME"], "MES_SERIAL_LINK")
        self.assertEqual(result["evidence_status"], "object-name discovery only; not proof of relationships")
        args, kwargs = rows.call_args
        self.assertIn("all_objects", args[0])
        self.assertEqual(args[2], 10)

    @patch.dict("os.environ", {}, clear=True)
    def test_connection_status_reports_missing_keys_without_secrets(self):
        result = connection_status()
        self.assertFalse(result["connection_configured"])
        self.assertIn("DB_PASSWORD", result["missing_settings"])
        self.assertFalse(result["secrets_exposed"])
        self.assertNotIn("DB_PASSWORD", result)

    def test_semantic_object_limit_is_bounded(self):
        with self.assertRaises(ValueError):
            semantic_objects("TRACE", 251)

    @patch.dict("os.environ", {"MES_MCP_PSEUDONYM_KEY": "unit-test-secret"})
    def test_stable_mask_is_repeatable(self):
        self.assertEqual(_stable_mask("SERIAL-001"), _stable_mask("SERIAL-001"))
        self.assertNotEqual(_stable_mask("SERIAL-001"), _stable_mask("SERIAL-002"))
        self.assertTrue(_stable_mask("SERIAL-001").startswith("ID_"))

    @patch.dict("os.environ", {}, clear=True)
    def test_stable_mask_requires_secret_key(self):
        with self.assertRaises(RuntimeError):
            _stable_mask("SERIAL-001")

    @patch.dict("os.environ", {"MES_MCP_PSEUDONYM_KEY": "unit-test-secret"})
    @patch("mes_mcp.connectors.oracle_mes._rows")
    @patch("mes_mcp.connectors.oracle_mes.columns")
    @patch("mes_mcp.connectors.oracle_mes.semantic_objects")
    def test_sample_masks_identifiers_and_sanitizes_blob_json(self, objects, columns, rows):
        objects.return_value = {"objects": [{"OBJECT_NAME": "MES_SERIAL_LINK"}]}
        columns.return_value = [
            {"COLUMN_NAME": "UNIT_SERIAL", "DATA_TYPE": "VARCHAR2", "NULLABLE": "Y"},
            {"COLUMN_NAME": "STATION_ID", "DATA_TYPE": "VARCHAR2", "NULLABLE": "Y"},
            {"COLUMN_NAME": "PAYLOAD", "DATA_TYPE": "BLOB", "NULLABLE": "Y"},
            {"COLUMN_NAME": "RESULT_DATA", "DATA_TYPE": "VARCHAR2", "NULLABLE": "Y"},
            {"COLUMN_NAME": "USER_NAME", "DATA_TYPE": "VARCHAR2", "NULLABLE": "Y"},
        ]
        rows.return_value = [{
            "UNIT_SERIAL": "SN-001",
            "STATION_ID": "LINK_PANEL",
            "PAYLOAD": {"serial": "SN-001", "EMPLOYEE_ID": "12345"},
        }]
        result = semantic_sample("TRACE", "MES_SERIAL_LINK", 5)
        self.assertEqual(result["sample_count"], 1)
        self.assertNotEqual(result["rows"][0]["UNIT_SERIAL"], "SN-001")
        self.assertEqual(result["rows"][0]["STATION_ID"], "LINK_PANEL")
        self.assertTrue(result["rows"][0]["PAYLOAD"]["serial"].startswith("ID_"))
        self.assertEqual(result["rows"][0]["PAYLOAD"]["EMPLOYEE_ID"], "[REDACTED]")
        self.assertNotIn("RESULT_DATA", result["rows"][0])
        self.assertNotIn("USER_NAME", result["rows"][0])
        self.assertIn("RESULT_DATA", result["omitted_columns"])
        self.assertIn("UNIT_SERIAL", result["identifier_columns_pseudonymized"])

    @patch("mes_mcp.connectors.oracle_mes.semantic_sample")
    def test_overlap_reports_sample_evidence_without_raw_identifiers(self, sample):
        sample.side_effect = [
            {
                "table": "MES_SERIAL_A",
                "identifier_columns_pseudonymized": ["UNIT_SERIAL"],
                "rows": [{"UNIT_SERIAL": "ID_abc", "STATION_ID": "LINK_PANEL"}],
            },
            {
                "table": "MES_SERIAL_B",
                "identifier_columns_pseudonymized": ["BARCODE"],
                "rows": [{"BARCODE": "ID_abc"}],
            },
        ]
        result = semantic_overlap("TRACE", "MES_SERIAL_A", "MES_SERIAL_B", 20)
        self.assertEqual(result["matches"][0]["overlap_count"], 1)
        self.assertIn("candidate semantic relationship", result["evidence_status"])
        self.assertEqual(result["matches"][0]["matching_pseudonyms"], ["ID_abc"])

    @patch("mes_mcp.connectors.oracle_mes.columns")
    @patch("mes_mcp.connectors.oracle_mes.semantic_objects")
    def test_column_candidates_are_metadata_only(self, objects, columns):
        objects.return_value = {"objects": [
            {"OBJECT_NAME": "MES_SERIAL_A"}, {"OBJECT_NAME": "MES_SERIAL_B"}
        ]}
        columns.side_effect = [
            [{"COLUMN_NAME": "ORDER_NO", "DATA_TYPE": "VARCHAR2"}],
            [{"COLUMN_NAME": "ORDER_NO", "DATA_TYPE": "VARCHAR2"}],
        ]
        result = semantic_column_candidates("TRACE", "MES_SERIAL_A", "MES_SERIAL_B")
        self.assertEqual(result["candidate_columns"][0]["match"], "exact_name")
        self.assertTrue(result["candidate_columns"][0]["type_compatible"])
        self.assertIn("not verified relationships", result["evidence_status"])

    def test_sample_limit_is_bounded_before_database_access(self):
        with self.assertRaises(ValueError):
            semantic_sample("TRACE", "MES_SERIAL_LINK", 101)


if __name__ == "__main__":
    unittest.main()
