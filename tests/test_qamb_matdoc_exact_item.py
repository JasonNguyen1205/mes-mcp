"""Regression tests for exact QAMB-to-MATDOC item matching."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import qm_material_document_link_evidence


def _verified_schema(*, objects, expected_fields, **kwargs):
    return {
        "results": [
            {"object": name, "status": "VERIFIED_FIELDS", "fields": expected_fields[name]}
            for name in objects
        ]
    }


class TestQAMBExactMaterialDocumentKey(unittest.TestCase):
    def test_matdoc_lookup_filters_client_document_year_and_item(self):
        qamb_link = {
            "MANDANT": "500",
            "PRUEFLOS": "170000105036",
            "ZAEHLER": "1",
            "TYP": "1",
            "MBLNR": "5000149962",
            "MJAHR": "2026",
            "ZEILE": "0013",
            "CPUDT": "20260513",
            "CPUTM": "101010",
        }
        matdoc_row = {
            "MANDT": "500",
            "MBLNR": "5000149962",
            "MJAHR": "2026",
            "ZEILE": "0013",
            "MATNR": "000000000003317739",
            "WERKS": "6730",
            "LGORT": "673D",
            "CHARG": "0000149935",
            "BWART": "109",
            "STOCK_QTY": 10000,
            "RECORD_TYPE": "MDOC",
            "QINSPST": "8",
            "INSMK": "X",
            "CANCELLATION_TYPE": None,
            "SMBLN": None,
            "SJAHR": None,
            "SMBLP": None,
        }
        calls = []

        def fake_sap_rows(sql, binds, **kwargs):
            calls.append((sql, binds, kwargs))
            if "FROM SAPSR3.QAMB@S4" in sql:
                return [qamb_link]
            if "FROM SAPSR3.MATDOC@S4" in sql:
                return [matdoc_row]
            raise AssertionError(f"Unexpected SQL: {sql}")

        with (
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=fake_sap_rows),
        ):
            result = qm_material_document_link_evidence("170000105036")

        self.assertEqual(result["status"], "VERIFIED_ROWS")
        self.assertEqual(result["documents"][0]["status"], "MATDOC_MATCHED")
        self.assertEqual(result["documents"][0]["matdoc_rows"], [matdoc_row])

        matdoc_sql, matdoc_binds, _ = next(
            (sql, binds, kwargs)
            for sql, binds, kwargs in calls
            if "FROM SAPSR3.MATDOC@S4" in sql
        )
        normalized_sql = " ".join(matdoc_sql.split()).upper()
        self.assertIn("MANDT = :MANDT", normalized_sql)
        self.assertIn("MBLNR = :MBLNR", normalized_sql)
        self.assertIn("MJAHR = :MJAHR", normalized_sql)
        self.assertIn("ZEILE = :ZEILE", normalized_sql)
        self.assertEqual(matdoc_binds, {
            "mandt": "500",
            "mblnr": "5000149962",
            "mjahr": "2026",
            "zeile": "0013",
        })

    def test_wrong_item_is_not_used_as_qamb_match(self):
        qamb_link = {
            "MANDANT": "500",
            "PRUEFLOS": "170000105036",
            "ZAEHLER": "1",
            "TYP": "1",
            "MBLNR": "5000149962",
            "MJAHR": "2026",
            "ZEILE": "0013",
            "CPUDT": "20260513",
            "CPUTM": "101010",
        }
        calls = []

        def fake_sap_rows(sql, binds, **kwargs):
            calls.append((sql, binds))
            if "FROM SAPSR3.QAMB@S4" in sql:
                return [qamb_link]
            if "FROM SAPSR3.MATDOC@S4" in sql:
                # Simulate no row for the linked item; unrelated document items must not be fetched.
                self.assertEqual(binds["zeile"], "0013")
                return []
            raise AssertionError(f"Unexpected SQL: {sql}")

        with (
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=fake_sap_rows),
        ):
            result = qm_material_document_link_evidence("170000105036")

        self.assertEqual(result["documents"][0]["status"], "NO_MATDOC_ROW_FOR_QAMB_KEY")
        self.assertEqual(result["documents"][0]["matdoc_rows"], [])


if __name__ == "__main__":
    unittest.main()
