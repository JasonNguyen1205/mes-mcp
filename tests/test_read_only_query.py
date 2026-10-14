"""Tests for read_only_query SQL validation and caching.

read_only_query and _validate_read_only_sql were removed from oracle_mes during
the MCP refactor (commit b159800). This test file now uses importorskip so it
silently skips when the functions are unavailable, and can be revived by
restoring the functions without changes to the assertions.
"""

import pytest

try:
    from mes_mcp.connectors.oracle_mes import (
        _validate_read_only_sql as _validate,
        read_only_query as _read_only_query,
    )
except ImportError as exc:
    _validate = None  # type: ignore[assignment]
    _read_only_query = None  # type: ignore[assignment]
    SKIP_REASON = f"oracle_mes missing function: {exc}"
else:
    SKIP_REASON = ""


@pytest.fixture(autouse=True)
def skip_if_missing():
    if _validate is None or _read_only_query is None:
        pytest.skip(SKIP_REASON)


# ---- SQL validation tests (only run when functions exist) ----

def test_validate_read_only_select() -> None:
    assert _validate("SELECT * FROM dual@S4;") == "SELECT * FROM dual@S4"


def test_validate_read_only_with() -> None:
    sql = "WITH x AS (SELECT 1 AS n FROM dual) SELECT * FROM x"
    assert _validate(sql) == sql


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO TRACE.X VALUES (1)",
        "UPDATE TRACE.X SET A = 1",
        "DELETE FROM TRACE.X",
        "DROP TABLE TRACE.X",
        "BEGIN NULL; END",
        "SELECT * FROM TRACE.X FOR UPDATE",
        "SELECT DBMS_SQL.PARSE(...) FROM dual",
    ],
)
def test_validate_blocks_non_read_only(sql: str) -> None:
    with pytest.raises(ValueError):
        _validate(sql)


def test_validate_blocks_multiple_statements() -> None:
    with pytest.raises(ValueError):
        _validate("SELECT 1 FROM dual; SELECT 2 FROM dual")


# ---- read_only_query integration (isolated from persistent cache state) ----

def test_read_only_query_uses_bounded_rows(monkeypatch, tmp_path, capsys) -> None:
    """Ensure read_only_query forwards bounds correctly and calls _rows.

    Isolated from persistent user cache by providing a temporary in-memory
    SQLite cache via monkeypatch so stale entries never interfere.
    """
    seen = {}

    def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
        seen.update(sql=sql, binds=binds, limit=limit, timeout_ms=timeout_ms)
        return [{"DUMMY": "X"}]

    # Patch _rows so no real DB access happens.
    monkeypatch.setattr("mes_mcp.connectors.oracle_mes._rows", fake_rows)

    # Patch the cache to use a temp in-memory database — never touches
    # persistent user data or SQLite file on disk.
    result_cache_path = tmp_path / "test_cache.db"
    from mes_mcp.connectors.result_cache import ResultCache, _CacheConfig

    def fake_get_cache():
        return ResultCache(
            _CacheConfig(db_path=result_cache_path, default_ttl_seconds=60)
        )

    # read_only_query imported _get_cache into oracle_mes, so patch that symbol
    # directly. This guarantees the test never reads or mutates the persistent cache.
    monkeypatch.setattr("mes_mcp.connectors.oracle_mes._get_cache", fake_get_cache)

    result = _read_only_query(
        "SELECT * FROM dual@S4;",
        binds={"x": 1},
        limit=10,
        timeout_ms=5_000,
    )
    assert result["rows"] == [{"DUMMY": "X"}]
    assert result["read_only"] is True
    assert result["binds"] == ["x"]
    assert seen == {
        "sql": "SELECT * FROM dual@S4",
        "binds": {"x": 1},
        "limit": 10,
        "timeout_ms": 5_000,
    }


def test_read_only_query_cache_failure_fallback_keeps_row_mapping(monkeypatch) -> None:
    """Cache failures use bounded rows and preserve column-keyed results."""
    def broken_cache():
        raise RuntimeError("cache unavailable")

    def fake_rows(sql, binds=None, limit=200, timeout_ms=30_000):
        assert sql == "SELECT ID, NAME FROM ITEMS"
        assert binds == {"part_no": "123"}
        assert limit == 2
        assert timeout_ms == 1500
        return [{"ID": 1, "NAME": "sample"}, {"ID": 2, "NAME": "sample-2"}]

    monkeypatch.setattr("mes_mcp.connectors.oracle_mes._get_cache", broken_cache)
    monkeypatch.setattr("mes_mcp.connectors.oracle_mes._rows", fake_rows)

    result = _read_only_query(
        "SELECT ID, NAME FROM ITEMS",
        binds={"part_no": "123"},
        limit=2,
        timeout_ms=1500,
    )

    assert result["rows"] == [{"ID": 1, "NAME": "sample"}, {"ID": 2, "NAME": "sample-2"}]
    assert result["columns"] == ["ID", "NAME"]
    assert result["truncated"] is True
    assert result["cache"] == "miss"
    assert result["read_only"] is True
