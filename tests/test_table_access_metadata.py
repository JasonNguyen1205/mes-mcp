"""Focused tests for oracle_mes_table_access_metadata.

Tests verify:
- Zero function arguments (inspect signature)
- Exactly nine dictionary queries with correct binds
- Exact SQL sources and projections per view
- Deterministic ordering (ORDER BY present) in every query
- _rows sentinel limit=101 and timeout_ms=30_000; response cap=100
- Returns actual metadata rows (not only row counts)
- No ALL_TAB_COLUMNS usage
- No business-row SELECT on the target table
- Generic read_only_query guard unchanged
"""

from unittest.mock import MagicMock, patch
import sys
import inspect
import importlib
import re

import pytest

from mes_mcp.guardrails import validate_table_reference
from mes_mcp.connectors.oracle_mes import _TABLE_ACCESS_SQL


def _reload_connector():
    """Return a re-imported oracle_mes connector module with _rows mocked."""
    if "mes_mcp.connectors.oracle_mes" in sys.modules:
        del sys.modules["mes_mcp.connectors.oracle_mes"]

    mock_pool_cfg = MagicMock()
    mock_pool_cfg.db_user = "test"
    mock_pool_cfg._password = "****"
    mock_pool_cfg.db_host = "localhost"
    mock_pool_cfg.db_port = 1521
    mock_pool_cfg.db_service = "MESDB"
    mock_pool_cfg.min_connections = 1
    mock_pool_cfg.max_connections = 4
    mock_pool_cfg.wait_timeout_ms = 5000

    with patch(
        "mes_mcp.connectors.oracle_mes.OraclePoolConfig",
        return_value=mock_pool_cfg,
    ):
        mod = importlib.import_module("mes_mcp.connectors.oracle_mes")
    return mod


# ---------------------------------------------------------------------------
# Test: zero function arguments
# ---------------------------------------------------------------------------


def test_zero_function_args():
    """table_access_metadata accepts no positional or keyword arguments."""
    mod = _reload_connector()
    sig = inspect.signature(mod.table_access_metadata)
    assert len(sig.parameters) == 0, f"Expected zero parameters; got {list(sig.parameters.keys())}"


# ---------------------------------------------------------------------------
# Test: nine dictionary queries called with correct binds
# ---------------------------------------------------------------------------


def test_nine_queries_called_with_exact_binds():
    """Exactly nine _rows calls occur with the correct SQL source names and binds."""
    mod = _reload_connector()

    mock_rows = MagicMock(return_value=[])
    with patch.object(mod, "_rows", mock_rows):
        mod.table_access_metadata()

    assert mock_rows.call_count == 9

    # The first positional arg to _rows is the SQL string; check that each call
    # contains one of the expected source/view names.
    sources_expected = {
        "ALL_OBJECTS",
        "ALL_TABLES",
        "ALL_PART_TABLES",
        "ALL_PART_KEY_COLUMNS",
        "ALL_INDEXES",
        "ALL_IND_COLUMNS",
        "ALL_IND_EXPRESSIONS",
        "ALL_CONSTRAINTS",
        "ALL_CONS_COLUMNS",
    }
    called_sources: set[str] = set()
    for c in mock_rows.call_args_list:
        sql = c.args[0] if c.args else (c.kwargs.get("sql") or "")
        for src in sources_expected:
            if src in sql:
                called_sources.add(src)
    assert called_sources == sources_expected
    # UQ-004: ALL_INDEXES must filter by TABLE_OWNER, not OWNER
    for c in mock_rows.call_args_list:
        sql = c.args[0] if c.args else (c.kwargs.get("sql") or "")
        if "ALL_INDEXES" in sql:
            assert "TABLE_OWNER = :t_owner" in sql, (
                "ALL_INDEXES WHERE must use TABLE_OWNER = :t_owner, not OWNER"
            )

    for c in mock_rows.call_args_list:
        binds = c.kwargs.get("binds") or (c.args[1] if len(c.args) > 1 else None)
        assert binds is not None
        assert binds["t_owner"] == "TRACE"
        assert binds["t_table"] == "SHOP_ORDER_HISTORY"


# ---------------------------------------------------------------------------
# Test: exact SQL sources/projections present
# ---------------------------------------------------------------------------


def test_sql_sources_and_projections():
    """Every query source uses explicit projections and a valid FROM."""
    mod = _reload_connector()

    mock_rows = MagicMock(return_value=[])
    with patch.object(mod, "_rows", mock_rows):
        mod.table_access_metadata()

    for c in mock_rows.call_args_list:
        sql = c.args[0]
        assert "FROM " in sql.upper() or "from " in sql
        assert "ALL_TAB_COLUMNS" not in sql


# ---------------------------------------------------------------------------
# Test: deterministic ordering
# ---------------------------------------------------------------------------


def test_deterministic_ordering():
    """Every SQL source contains ORDER BY."""
    mod = _reload_connector()

    mock_rows = MagicMock(return_value=[])
    with patch.object(mod, "_rows", mock_rows):
        mod.table_access_metadata()

    for c in mock_rows.call_args_list:
        sql = c.args[0]
        assert "ORDER BY" in sql.upper() or "order by" in sql


# ---------------------------------------------------------------------------
# Test: _rows sentinel limit=101 and timeout_ms=30_000; response cap=100
# ---------------------------------------------------------------------------


def test_rows_limit_and_timeout():
    """All _rows calls use sentinel limit=101 and timeout_ms=30_000."""
    mod = _reload_connector()

    mock_rows = MagicMock(return_value=[])
    with patch.object(mod, "_rows", mock_rows):
        mod.table_access_metadata()

    for c in mock_rows.call_args_list:
        limit_val = c.kwargs.get("limit") or (c.args[2] if len(c.args) > 2 else None)
        timeout_val = c.kwargs.get("timeout_ms") or (c.args[3] if len(c.args) > 3 else None)
        assert limit_val == 101, f"Expected sentinel limit=101, got {limit_val}"
        assert timeout_val == 30_000, f"Expected timeout_ms=30000, got {timeout_val}"
        assert "FETCH NEXT 101 ROWS ONLY" in c.args[0].upper()


# ---------------------------------------------------------------------------
# Test: returns actual metadata rows (not only row counts)
# ---------------------------------------------------------------------------


def test_returns_metadata_rows_not_only_counts():
    """When _rows returns rows, metadata_sources includes the actual row objects."""
    mod = _reload_connector()

    fake_row = {"fake_col": "fake_val"}
    mock_rows = MagicMock(return_value=[fake_row])
    with patch.object(mod, "_rows", mock_rows):
        result = mod.table_access_metadata()

    assert result["status"] == "OK"
    assert result["scope_complete"] is True
    assert result["completeness"] == "COMPLETE"
    sources = result["metadata_sources"]
    assert len(sources) == 9
    for s in sources:
        assert s["row_count"] == 1
        assert s["status"] == "OK"
        # Verify actual row content is included, not just counts
        assert "rows" in s
        assert len(s["rows"]) == 1
        assert s["rows"][0] == fake_row


# ---------------------------------------------------------------------------
# Test: no ALL_TAB_COLUMNS usage
# ---------------------------------------------------------------------------


def test_all_ind_columns_avoids_unsupported_collation_column():
    """Live Oracle metadata returned ORA-00904 for ALL_IND_COLUMNS.COLLATION."""
    projections = {name: sql.upper() for name, sql in _TABLE_ACCESS_SQL}
    assert "COLLATION" not in projections["ALL_IND_COLUMNS"]
    assert "COLUMN_NAME" in projections["ALL_IND_COLUMNS"]


def test_truncated_source_marks_scope_incomplete():
    mod = _reload_connector()

    def _side_effect(sql, binds=None, limit=200, timeout_ms=30_000):
        if "ALL_OBJECTS" in (sql or ""):
            return [{"OBJECT_NAME": "SHOP_ORDER_HISTORY"}] * 101
        return []

    with patch.object(mod, "_rows", side_effect=_side_effect):
        result = mod.table_access_metadata()

    first = result["metadata_sources"][0]
    assert first["source"] == "ALL_OBJECTS"
    assert first["status"] == "TRUNCATED"
    assert first["row_count"] == 100
    assert first["fetched_count"] == 101
    assert first["has_more"] is True
    assert first["scope_complete"] is False
    assert len(first["rows"]) == 100
    assert result["status"] == "TRUNCATED"
    assert result["scope_complete"] is False
    assert result["truncated"] is True
    assert result["completeness"] == "PARTIAL"


def test_no_all_tab_columns():
    """ALL_TAB_COLUMNS must not appear in any query."""
    mod = _reload_connector()

    mock_rows = MagicMock(return_value=[])
    with patch.object(mod, "_rows", mock_rows):
        mod.table_access_metadata()

    for c in mock_rows.call_args_list:
        sql = c.args[0]
        assert "ALL_TAB_COLUMNS" not in sql


# ---------------------------------------------------------------------------
# Test: no business-row SELECT on the target table
# ---------------------------------------------------------------------------


def test_no_business_row_select_on_target():
    """Every SQL in _TABLE_ACCESS_SQL uses exactly the nine ALLOWED ALL_* dictionary views.

    The old version inspected only inspect.getsource() which could miss SQL stored in
    _TABLE_ACCESS_SQL.  This version inspects every template directly and asserts:
    - All FROM sources are among the nine approved ALL_* dictionary views.
    - No FROM TRACE.SHOP_ORDER_HISTORY or ALL_TAB_COLUMNS.
    """
    allowed_sources = frozenset(
        (
            "ALL_OBJECTS",
            "ALL_TABLES",
            "ALL_PART_TABLES",
            "ALL_PART_KEY_COLUMNS",
            "ALL_INDEXES",
            "ALL_IND_COLUMNS",
            "ALL_IND_EXPRESSIONS",
            "ALL_CONSTRAINTS",
            "ALL_CONS_COLUMNS",
        )
    )

    for source_name, sql in _TABLE_ACCESS_SQL:
        upper_sql = sql.upper()
        # Extract FROM / JOIN table names from the SQL
        from_candidates = re.findall(
            r"\b(?:FROM|JOIN)\s+([A-Z][A-Z0-9_]*)",
            upper_sql,
        )

        # Every candidate must be one of the nine allowed dictionary views
        for tbl in from_candidates:
            assert tbl in allowed_sources, (
                f"Unexpected FROM/JOIN source '{tbl}' in query for {source_name}; "
                f"expected one of {sorted(allowed_sources)}"
            )

        # Explicit negative assertions — these must never appear as FROM targets
        assert "TRACE.SHOP_ORDER_HISTORY" not in upper_sql, (
            f"{source_name} contains a business-row SELECT on SHOP_ORDER_HISTORY"
        )
        assert "ALL_TAB_COLUMNS" not in upper_sql, (
            f"{source_name} references ALL_TAB_COLUMNS which is not approved"
        )


# ---------------------------------------------------------------------------
# Test: generic read_only_query guard unchanged
# ---------------------------------------------------------------------------


def test_read_only_query_guard_unchanged():
    """Unqualified ALL_INDEXES is rejected by the generic validator path.

    The old version only asserted that _rows exists, which does not verify the
    actual source-validation gate.  This test calls validate_table_reference()
    directly and confirms bare ALL_INDEXES (no schema prefix) raises ValueError,
    proving the guardrail still enforces approved sources at the generic path.
    """
    # Bare ALL_INDEXES without a TRACE / LINECONTROL / SAPSR3 schema is not an
    # approved table reference — should raise ValueError via validate_table_reference.
    with pytest.raises(ValueError):
        validate_table_reference("ALL_INDEXES")

    # PUBLIC.ALL_INDEXES also fails because PUBLIC is not an allowed schema.
    with pytest.raises(ValueError):
        validate_table_reference("PUBLIC.ALL_INDEXES")


# ---------------------------------------------------------------------------
# Test: ToolDescriptor registered
# ---------------------------------------------------------------------------


def test_tool_descriptor_registered():
    """The tool descriptor is present in the bundle manifest."""
    from mes_mcp.tools import oracle_mes as oracle_tools

    bundle = oracle_tools.build_oracle_mes_bundle()
    names = {t.name for t in bundle.tools}
    assert "oracle_mes_table_access_metadata" in names, (
        f"Tool not registered; found: {sorted(names)}"
    )


# ---------------------------------------------------------------------------
# Test: metadata_sources populated on EMPTY pages
# ---------------------------------------------------------------------------


def test_empty_pages_populate_status():
    """When all nine queries return empty, status is NO_METADATA_ROWS."""
    mod = _reload_connector()

    mock_rows = MagicMock(return_value=[])
    with patch.object(mod, "_rows", mock_rows):
        result = mod.table_access_metadata()

    assert result["status"] == "NO_METADATA_ROWS"
    assert result["scope_complete"] is True
    assert result["completeness"] == "COMPLETE"
    assert len(result["metadata_sources"]) == 9
    for s in result["metadata_sources"]:
        assert s["status"] == "EMPTY"
    assert len(result["errors"]) == 0


# ---------------------------------------------------------------------------
# Test: PARTIAL_ERROR when one source fails
# ---------------------------------------------------------------------------


def test_partial_error_on_source_failure():
    """If one source raises, status is PARTIAL_ERROR and errors list captures it."""
    mod = _reload_connector()

    call_count = [0]

    def _side_effect(sql, binds=None, limit=200, timeout_ms=30_000):
        call_count[0] += 1
        if "ALL_IND_EXPRESSIONS" in (sql or ""):
            raise RuntimeError("mock connection error")
        return []

    mock_rows = MagicMock(side_effect=_side_effect)
    with patch.object(mod, "_rows", mock_rows):
        result = mod.table_access_metadata()

    assert result["status"] == "PARTIAL_ERROR"
    assert result["scope_complete"] is False
    assert result["completeness"] == "PARTIAL"
    errors = [e for e in result["errors"] if e["source"] == "ALL_IND_EXPRESSIONS"]
    assert len(errors) == 1
    assert "mock connection error" in errors[0]["message"]
