from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.connectors.oracle_mes import _schema, _table


class OracleMesScopeTests(unittest.TestCase):
    def test_supported_schemas(self) -> None:
        self.assertEqual(_schema("TRACE"), "TRACE")
        self.assertEqual(_schema("linecontrol"), "LINECONTROL")
        self.assertEqual(_schema("sapsr3"), "SAPSR3")

    def test_rejects_unapproved_schema(self) -> None:
        with self.assertRaises(ValueError):
            _schema("OTHER_SCHEMA")

    def test_trace_object_allowlist(self) -> None:
        self.assertEqual(_table("TRACE", "DATA_ICT"), "DATA_ICT")
        with self.assertRaises(ValueError):
            _table("TRACE", "USERS")

    def test_linecontrol_object_allowlist(self) -> None:
        self.assertEqual(_table("LINECONTROL", "V_TIMELINE"), "V_TIMELINE")
        with self.assertRaises(ValueError):
            _table("LINECONTROL", "USERS")

    def test_rejects_identifier_injection(self) -> None:
        with self.assertRaises(ValueError):
            _table("SAPSR3", "AUFK@S4 WHERE 1=1")


if __name__ == "__main__":
    unittest.main()
