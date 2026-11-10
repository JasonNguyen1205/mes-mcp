from __future__ import annotations

import pytest

from mes_mcp.connectors import oracle_mes as _oracle_mes
_ORIGINAL_ORACLE_ROWS = _oracle_mes._rows

from mes_mcp.query_timeout import (
    DUAL_S4_CAP_MS,
    DEFAULT_QUERY_TIMEOUT_MS,
    MAX_SAP_DB_LINK_TIMEOUT_MS,
    MAX_STANDARD_QUERY_TIMEOUT_MS,
    MIN_QUERY_TIMEOUT_MS,
    is_dual_s4_query,
    is_sap_s4_db_link_query,
    max_query_timeout_ms,
    validate_query_timeout_ms,
)


SAP_SQL = "SELECT MATNR FROM SAPSR3.MATDOC@S4 WHERE MANDT=:mandt ORDER BY MATNR"
MES_SQL = "SELECT ORDER_NO FROM TRACE.V_PRODUCTION_PLAN WHERE ORDER_NO=:order_no ORDER BY ORDER_NO"
DUAL_SQL = "SELECT 1 FROM DUAL@S4"


def test_timeout_ceiling_matches_query_source_policy():
    assert is_sap_s4_db_link_query(SAP_SQL)
    assert not is_sap_s4_db_link_query(MES_SQL)
    assert not is_sap_s4_db_link_query(DUAL_SQL)
    assert is_dual_s4_query(DUAL_SQL)
    assert max_query_timeout_ms(SAP_SQL) == 1_800_000
    assert max_query_timeout_ms(SAP_SQL) == MAX_SAP_DB_LINK_TIMEOUT_MS
    assert max_query_timeout_ms(MES_SQL) == MAX_STANDARD_QUERY_TIMEOUT_MS
    assert max_query_timeout_ms(DUAL_SQL) == DUAL_S4_CAP_MS


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1 FROM DUAL@S4",
        "SELECT 1 FROM DUAL @ S4",
        "SELECT 1 FROM DUAL@'S4'",
        'SELECT 1 FROM DUAL@"S4"',
    ],
)
def test_dual_s4_probe_syntax_is_recognized(sql):
    assert is_dual_s4_query(sql)
    assert max_query_timeout_ms(sql) == DUAL_S4_CAP_MS


@pytest.mark.parametrize("sql", [SAP_SQL, MES_SQL])
def test_minimum_and_default_timeout_are_valid(sql):
    assert validate_query_timeout_ms(sql, MIN_QUERY_TIMEOUT_MS) == MIN_QUERY_TIMEOUT_MS
    assert validate_query_timeout_ms(sql, DEFAULT_QUERY_TIMEOUT_MS) == DEFAULT_QUERY_TIMEOUT_MS


def test_source_specific_timeout_ceilings_are_enforced():
    assert validate_query_timeout_ms(MES_SQL, MAX_STANDARD_QUERY_TIMEOUT_MS) == 3_600_000
    assert validate_query_timeout_ms(SAP_SQL, MAX_SAP_DB_LINK_TIMEOUT_MS) == 1_800_000
    assert validate_query_timeout_ms(DUAL_SQL, DUAL_S4_CAP_MS) == DUAL_S4_CAP_MS
    with pytest.raises(ValueError, match="3600000"):
        validate_query_timeout_ms(MES_SQL, MAX_STANDARD_QUERY_TIMEOUT_MS + 1)
    with pytest.raises(ValueError, match="1800000"):
        validate_query_timeout_ms(SAP_SQL, MAX_SAP_DB_LINK_TIMEOUT_MS + 1)
    with pytest.raises(ValueError, match="3960000"):
        validate_query_timeout_ms(DUAL_SQL, DUAL_S4_CAP_MS + 1)


def test_timeout_minimum_is_enforced():
    with pytest.raises(ValueError, match="5000"):
        validate_query_timeout_ms(MES_SQL, MIN_QUERY_TIMEOUT_MS - 1)
    assert validate_query_timeout_ms(MES_SQL, MIN_QUERY_TIMEOUT_MS) == MIN_QUERY_TIMEOUT_MS


@pytest.mark.parametrize("value", [True, False, 5000.0, "30000", None])
def test_timeout_must_be_an_integer_not_bool(value):
    with pytest.raises(ValueError, match="integer"):
        validate_query_timeout_ms(SAP_SQL, value)  # type: ignore[arg-type]


def test_oracle_execution_receives_full_30_minute_sap_timeout(monkeypatch):
    from mes_mcp.connectors import oracle_mes
    # Restore the real function explicitly: legacy cache integration tests patch
    # this module-level symbol, and this test needs to exercise Oracle call_timeout.
    monkeypatch.setattr(oracle_mes, "_rows", _ORIGINAL_ORACLE_ROWS)

    class Cursor:
        description = [("MATNR",)]
        arraysize = 0

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, sql, binds):
            self.sql = sql
            self.binds = binds

        def fetchmany(self, limit):
            return [("000000000001234567",)]

    class Connection:
        call_timeout = 0

        def __init__(self):
            self.cursor_instance = Cursor()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def cursor(self):
            return self.cursor_instance

    class Acquire:
        def __init__(self, connection):
            self.connection = connection

        def __enter__(self):
            return self.connection

        def __exit__(self, *_args):
            return False

    class Pool:
        def __init__(self, connection):
            self.connection = connection

        def acquire(self):
            return Acquire(self.connection)

    connection = Connection()
    monkeypatch.setattr(oracle_mes, "get_pool", lambda: Pool(connection))
    rows = oracle_mes._rows(SAP_SQL, {"mandt": "500"}, limit=1, timeout_ms=MAX_SAP_DB_LINK_TIMEOUT_MS)
    assert rows == [{"MATNR": "000000000001234567"}]
    assert connection.call_timeout == MAX_SAP_DB_LINK_TIMEOUT_MS


def test_result_cache_key_preserves_timeout_semantics():
    from mes_mcp.connectors.result_cache import make_cache_key

    key_60s = make_cache_key(SAP_SQL, {"mandt": "500"}, 100, 60_000)
    key_30m = make_cache_key(SAP_SQL, {"mandt": "500"}, 100, MAX_SAP_DB_LINK_TIMEOUT_MS)
    assert key_60s != key_30m


def test_read_only_query_rejects_timeout_below_policy_minimum(monkeypatch):
    from mes_mcp.connectors import oracle_mes

    monkeypatch.setattr(
        oracle_mes,
        "_rows",
        lambda *args, **kwargs: pytest.fail("Oracle query must not run"),
    )
    result = oracle_mes.read_only_query(
        DUAL_SQL, limit=1, timeout_ms=MIN_QUERY_TIMEOUT_MS - 1
    )

    assert result["result_status"] == "UNVERIFIED"
    assert result["rows"] == []
    assert "5000" in result["error"]


def test_oracle_connection_is_dropped_after_dpy_4011(monkeypatch):
    from mes_mcp.connectors import oracle_mes

    monkeypatch.setattr(oracle_mes, "_rows", _ORIGINAL_ORACLE_ROWS)

    class DriverError(Exception):
        full_code = "DPY-4011"

    class Cursor:
        arraysize = 0
        description = [("PING",)]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, _sql, _binds):
            raise DriverError("DPY-4011: the database or network closed the connection")

    class Connection:
        call_timeout = 0

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def cursor(self):
            return Cursor()

    class Acquire:
        def __init__(self, connection):
            self.connection = connection

        def __enter__(self):
            return self.connection

        def __exit__(self, *_args):
            return False

    class Pool:
        def __init__(self):
            self.connection = Connection()
            self.dropped = []
            self.released = []

        def acquire(self):
            pool = self

            class Acquire:
                def __enter__(self):
                    return pool.connection

                def __exit__(self, *_args):
                    if pool.connection not in pool.dropped:
                        pool.released.append(pool.connection)
                    return False

            return Acquire()

        def drop(self, connection):
            self.dropped.append(connection)

    pool = Pool()
    monkeypatch.setattr(oracle_mes, "get_pool", lambda: pool)
    with pytest.raises(DriverError, match="DPY-4011"):
        oracle_mes._rows(DUAL_SQL, limit=1, timeout_ms=60_000)
    assert pool.dropped == [pool.connection]
    assert pool.released == []



def test_oracle_connection_is_dropped_if_setting_call_timeout_fails(monkeypatch):
    from mes_mcp.connectors import oracle_mes

    monkeypatch.setattr(oracle_mes, "_rows", _ORIGINAL_ORACLE_ROWS)

    class DriverError(Exception):
        full_code = "DPY-1001"

    class Connection:
        @property
        def call_timeout(self):
            return 0

        @call_timeout.setter
        def call_timeout(self, _value):
            raise DriverError("DPY-1001: connection is closed")

    class Pool:
        def __init__(self):
            self.connection = Connection()
            self.dropped = []

        def acquire(self):
            pool = self

            class Acquire:
                def __enter__(self):
                    return pool.connection

                def __exit__(self, *_args):
                    return False

            return Acquire()

        def drop(self, connection):
            self.dropped.append(connection)

    pool = Pool()
    monkeypatch.setattr(oracle_mes, "get_pool", lambda: pool)
    with pytest.raises(DriverError, match="DPY-1001"):
        oracle_mes._rows(DUAL_SQL, limit=1, timeout_ms=60_000)
    assert pool.dropped == [pool.connection]


def test_oracle_connection_is_not_dropped_for_regular_sql_error(monkeypatch):
    from mes_mcp.connectors import oracle_mes

    monkeypatch.setattr(oracle_mes, "_rows", _ORIGINAL_ORACLE_ROWS)

    class Cursor:
        arraysize = 0
        description = []

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, _sql, _binds):
            raise RuntimeError("ORA-00904: invalid identifier")

    class Connection:
        call_timeout = 0

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def cursor(self):
            return Cursor()

    class Acquire:
        def __init__(self, connection):
            self.connection = connection

        def __enter__(self):
            return self.connection

        def __exit__(self, *_args):
            return False

    class Pool:
        def __init__(self):
            self.connection = Connection()
            self.dropped = []

        def acquire(self):
            return Acquire(self.connection)

        def drop(self, connection):
            self.dropped.append(connection)

    pool = Pool()
    monkeypatch.setattr(oracle_mes, "get_pool", lambda: pool)
    with pytest.raises(RuntimeError, match="ORA-00904"):
        oracle_mes._rows(DUAL_SQL, limit=1, timeout_ms=60_000)
    assert pool.dropped == []


def test_unusable_connection_error_classification_supports_driver_code_and_message():
    from mes_mcp.connectors.oracle_mes import _is_unusable_connection_error

    class DriverError(Exception):
        full_code = "DPY-4011"

    assert _is_unusable_connection_error(DriverError("connection closed"))
    assert _is_unusable_connection_error(RuntimeError("DPY-1001: connection is closed"))
    assert not _is_unusable_connection_error(RuntimeError("ORA-00904: invalid identifier"))
    assert not _is_unusable_connection_error(RuntimeError("network operation was slow"))


def test_oracle_drop_failure_does_not_mask_original_connection_error(monkeypatch):
    from mes_mcp.connectors import oracle_mes

    monkeypatch.setattr(oracle_mes, "_rows", _ORIGINAL_ORACLE_ROWS)

    class DriverError(Exception):
        full_code = "DPY-4011"

    class Cursor:
        arraysize = 0
        description = []

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, _sql, _binds):
            raise DriverError("DPY-4011: original connection failure")

    class Connection:
        call_timeout = 0

        def cursor(self):
            return Cursor()

    class Acquire:
        def __init__(self, connection):
            self.connection = connection

        def __enter__(self):
            return self.connection

        def __exit__(self, *_args):
            return False

    class Pool:
        def __init__(self):
            self.connection = Connection()

        def acquire(self):
            return Acquire(self.connection)

        def drop(self, _connection):
            raise RuntimeError("cleanup failure")

    pool = Pool()
    monkeypatch.setattr(oracle_mes, "get_pool", lambda: pool)
    with pytest.raises(DriverError, match="original connection failure"):
        oracle_mes._rows(DUAL_SQL, limit=1, timeout_ms=60_000)
