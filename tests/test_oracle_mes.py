from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.connectors.oracle_mes import OraclePoolConfig, _schema, _table, database_link_status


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
        self.assertEqual(_table("TRACE", "MASTER_PRODUCTION_SCHEDULE"), "MASTER_PRODUCTION_SCHEDULE")
        self.assertEqual(_table("TRACE", "ARBITRARY_TABLE"), "ARBITRARY_TABLE")

    def test_linecontrol_object_allowlist(self) -> None:
        self.assertEqual(_table("LINECONTROL", "V_TIMELINE"), "V_TIMELINE")
        self.assertEqual(_table("LINECONTROL", "ARBITRARY_VIEW"), "ARBITRARY_VIEW")

    def test_rejects_identifier_injection(self) -> None:
        with self.assertRaises(ValueError):
            _table("SAPSR3", "AUFK@S4 WHERE 1=1")

    def test_database_link_status_timestamps_success_and_failure(self) -> None:
        from unittest.mock import patch

        with patch("mes_mcp.connectors.oracle_mes._rows", return_value=[{"REACHABLE": 1}]):
            success = database_link_status()
        self.assertTrue(success["reachable"])
        self.assertTrue(success["checked_at"].endswith("+00:00"))

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=RuntimeError("probe failed")):
            failure = database_link_status()
        self.assertFalse(failure["reachable"])
        self.assertEqual(failure["error"], "RuntimeError")
        self.assertTrue(failure["checked_at"].endswith("+00:00"))


    def test_pool_config_validates_bounds_and_hides_password_from_repr(self) -> None:
        values = {
            "DB_USER": "mes_ro",
            "DB_PASSWORD": "super-secret",
            "DB_HOST": "oracle.example",
            "DB_PORT": "1521",
            "DB_SERVICE": "MES",
            "ORACLE_POOL_MIN": "2",
            "ORACLE_POOL_MAX": "8",
            "ORACLE_POOL_WAIT_TIMEOUT_MS": "7000",
        }
        from unittest.mock import patch

        with patch.dict("os.environ", values, clear=True):
            config = OraclePoolConfig.from_environment()

        self.assertEqual(config.dsn, "oracle.example:1521/MES")
        self.assertEqual(config.min_connections, 2)
        self.assertEqual(config.max_connections, 8)
        self.assertEqual(config.wait_timeout_ms, 7000)
        self.assertNotIn("super-secret", repr(config))

    def test_pool_config_rejects_inverted_pool_bounds(self) -> None:
        from unittest.mock import patch

        values = {
            "DB_USER": "mes_ro",
            "DB_PASSWORD": "secret",
            "DB_HOST": "oracle.example",
            "DB_SERVICE": "MES",
            "ORACLE_POOL_MIN": "9",
            "ORACLE_POOL_MAX": "8",
        }
        with patch.dict("os.environ", values, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ORACLE_POOL_MIN"):
                OraclePoolConfig.from_environment()


if __name__ == "__main__":
    unittest.main()
