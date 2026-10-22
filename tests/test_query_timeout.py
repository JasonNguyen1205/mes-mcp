from __future__ import annotations

import pytest

from mes_mcp.connectors import oracle_mes as _oracle_mes
_ORIGINAL_ORACLE_ROWS = _oracle_mes._rows

from mes_mcp.query_timeout import (
    DEFAULT_QUERY_TIMEOUT_MS,
    MAX_SAP_DB_LINK_TIMEOUT_MS,
    MAX_STANDARD_QUERY_TIMEOUT_MS,
    MIN_QUERY_TIMEOUT_MS,
    is_sap_s4_db_link_query,
    max_query_timeout_ms,
    validate_query_timeout_ms,
)


SAP_SQL = "SELECT MATNR FROM SAPSR3.MATDOC@S4 WHERE MANDT=:mandt ORDER BY MATNR"
MES_SQL = "SELECT ORDER_NO FROM TRACE.V_PRODUCTION_PLAN WHERE ORDER_NO=:order_no ORDER BY ORDER_NO"
DUAL_SQL = "SELECT 1 FROM DUAL@S4"


def test_sap_db_link_query_gets_extended_timeout_only_for_schema_qualified_source():
    assert is_sap_s4_db_link_query(SAP_SQL)
    assert not is_sap_s4_db_link_query(MES_SQL)
    assert not is_sap_s4_db_link_query(DUAL_SQL)
    assert max_query_timeout_ms(SAP_SQL) == MAX_SAP_DB_LINK_TIMEOUT_MS
    assert max_query_timeout_ms(MES_SQL) == MAX_STANDARD_QUERY_TIMEOUT_MS
    assert max_query_timeout_ms(DUAL_SQL) == MAX_STANDARD_QUERY_TIMEOUT_MS


@pytest.mark.parametrize("sql", [SAP_SQL, MES_SQL])
def test_minimum_and_default_timeout_are_valid(sql):
    assert validate_query_timeout_ms(sql, MIN_QUERY_TIMEOUT_MS) == MIN_QUERY_TIMEOUT_MS
    assert validate_query_timeout_ms(sql, DEFAULT_QUERY_TIMEOUT_MS) == DEFAULT_QUERY_TIMEOUT_MS


def test_60_minute_timeout_is_accepted_for_mes_and_sap():
    assert validate_query_timeout_ms(SAP_SQL, 60_000) == 60_000
    assert validate_query_timeout_ms(MES_SQL, 60_000) == 60_000
    assert validate_query_timeout_ms(MES_SQL, MAX_STANDARD_QUERY_TIMEOUT_MS) == 3_600_000
    assert validate_query_timeout_ms(SAP_SQL, MAX_SAP_DB_LINK_TIMEOUT_MS) == 3_600_000
    with pytest.raises(ValueError, match="3600000"):
        validate_query_timeout_ms(MES_SQL, MAX_STANDARD_QUERY_TIMEOUT_MS + 1)
    with pytest.raises(ValueError, match="3600000"):
        validate_query_timeout_ms(SAP_SQL, MAX_SAP_DB_LINK_TIMEOUT_MS + 1)


@pytest.mark.parametrize("value", [True, False, 5000.0, "30000", None])
def test_timeout_must_be_an_integer_not_bool(value):
    with pytest.raises(ValueError, match="integer"):
        validate_query_timeout_ms(SAP_SQL, value)  # type: ignore[arg-type]


def test_oracle_execution_receives_full_60_minute_sap_timeout(monkeypatch):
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
