from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.connectors.oracle_mes import (  # noqa: E402
    OraclePoolConfig,
    _pool_metrics,
    _schema,
    _table,
    database_link_status,
    so_station_wip_by_routing,
    _pool,
)


class OracleMesScopeTests(unittest.TestCase):
    def test_oracle_pool_metrics_reports_bounded_capacity_without_secrets(self) -> None:
        from types import SimpleNamespace
        import oracledb

        metrics = _pool_metrics(SimpleNamespace(
            opened=5, busy=3, max=20, min=1, wait_timeout=5000,
            getmode=oracledb.POOL_GETMODE_TIMEDWAIT,
        ))

        self.assertEqual(metrics, {
            "state": "available",
            "sample_phase": "after_acquire",
            "opened": 5,
            "busy": 3,
            "idle": 2,
            "minimum": 1,
            "maximum": 20,
            "capacity_remaining": 15,
            "getmode": "TIMEDWAIT",
            "wait_timeout_ms": 5000,
        })
        self.assertNotIn("password", metrics)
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

    def test_pool_factory_applies_configured_min_max_and_wait_timeout(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch

        values = {
            "DB_USER": "mes_ro",
            "DB_PASSWORD": "offline-secret",
            "DB_HOST": "oracle.example",
            "DB_PORT": "1521",
            "DB_SERVICE": "MES",
            "ORACLE_POOL_MIN": "2",
            "ORACLE_POOL_MAX": "8",
            "ORACLE_POOL_WAIT_TIMEOUT_MS": "7000",
        }
        captured = {}

        def create_pool(**kwargs):
            captured.update(kwargs)
            return object()

        fake_oracledb = SimpleNamespace(
            create_pool=create_pool,
            POOL_GETMODE_TIMEDWAIT=42,
        )
        with (
            patch.dict("os.environ", values, clear=True),
            patch.dict(sys.modules, {"oracledb": fake_oracledb}),
        ):
            pool = _pool()

        self.assertIsNotNone(pool)
        self.assertEqual(captured["min"], 2)
        self.assertEqual(captured["max"], 8)
        self.assertEqual(captured["wait_timeout"], 7000)
        self.assertEqual(captured["getmode"], 42)
        self.assertEqual(captured["dsn"], "oracle.example:1521/MES")
        self.assertEqual(captured["user"], "mes_ro")
        self.assertEqual(captured["password"], "offline-secret")

    def test_routing_wip_classifies_exact_order_no_data_as_not_found(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch

        class FakeDatabaseError(Exception):
            pass

        class FakeCursor:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def var(self, _data_type):
                return SimpleNamespace(getvalue=lambda: None)

            def callproc(self, _name, _params):
                raise FakeDatabaseError("ORA-01403: no data found")

        class FakeConnection:
            call_timeout = None

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def cursor(self):
                return FakeCursor()

        class FakePool:
            def acquire(self):
                return FakeConnection()

        fake_oracledb = SimpleNamespace(
            DB_TYPE_NUMBER=object(),
            CURSOR=object(),
            DatabaseError=FakeDatabaseError,
        )
        with (
            patch.dict(sys.modules, {"oracledb": fake_oracledb}),
            patch("mes_mcp.connectors.oracle_mes.get_pool", return_value=FakePool()),
        ):
            result = so_station_wip_by_routing("1030901", "5500157")

        self.assertEqual(result["status"], "NOT_FOUND_IN_SCOPE")
        self.assertTrue(result["scope_complete"])
        self.assertTrue(result["page_exhausted"])
        self.assertEqual(result["not_found_at"], "GET_CURRENT_ORDER_NO_REV_PRC")
        self.assertEqual(result["rows"], [])
        self.assertTrue(result["read_only"])

    def test_routing_wip_marks_missing_station_counter_as_partial(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch

        class FakeDatabaseError(Exception):
            pass

        class FakeRefCursor:
            def __init__(self, rows):
                self.rows = list(rows)

            def fetchall(self):
                return list(self.rows)

            def fetchone(self):
                return self.rows.pop(0) if self.rows else None

            def close(self):
                return None

        class FakeVar:
            def __init__(self):
                self.value = None

            def getvalue(self):
                return self.value

        class FakeCursor:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def var(self, _data_type):
                return FakeVar()

            def callproc(self, name, params):
                if name.endswith("GET_CURRENT_ORDER_NO_REV_PRC"):
                    params[1].value = 3
                elif name.endswith("GET_STATION_PRC"):
                    params[3].value = FakeRefCursor([("ICT", 1)])
                elif name.endswith("COUNT_BY_ORDER_NO_PRC"):
                    params[2].value = FakeRefCursor([])
                else:
                    raise AssertionError(f"Unexpected procedure: {name}")

        class FakeConnection:
            call_timeout = None

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def cursor(self):
                return FakeCursor()

        class FakePool:
            def acquire(self):
                return FakeConnection()

        fake_oracledb = SimpleNamespace(
            DB_TYPE_NUMBER=object(),
            CURSOR=object(),
            DatabaseError=FakeDatabaseError,
        )
        with (
            patch.dict(sys.modules, {"oracledb": fake_oracledb}),
            patch("mes_mcp.connectors.oracle_mes.get_pool", return_value=FakePool()),
        ):
            result = so_station_wip_by_routing("1030901", "5500157")

        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["scope_complete"])
        self.assertFalse(result["page_exhausted"])
        self.assertEqual(result["failed_station"], "ICT")
        self.assertEqual(result["rows"], [])
        self.assertIn("unknown, not zero", result["reason"])

    def test_routing_wip_does_not_hide_non_no_data_database_errors(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch

        class FakeDatabaseError(Exception):
            pass

        class FakeCursor:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def var(self, _data_type):
                return SimpleNamespace(getvalue=lambda: None)

            def callproc(self, _name, _params):
                raise FakeDatabaseError("ORA-00942: table or view does not exist")

        class FakeConnection:
            call_timeout = None

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def cursor(self):
                return FakeCursor()

        class FakePool:
            def acquire(self):
                return FakeConnection()

        fake_oracledb = SimpleNamespace(
            DB_TYPE_NUMBER=object(),
            CURSOR=object(),
            DatabaseError=FakeDatabaseError,
        )
        with (
            patch.dict(sys.modules, {"oracledb": fake_oracledb}),
            patch("mes_mcp.connectors.oracle_mes.get_pool", return_value=FakePool()),
        ):
            with self.assertRaisesRegex(FakeDatabaseError, "ORA-00942"):
                so_station_wip_by_routing("1030901", "5500157")


if __name__ == "__main__":
    unittest.main()
