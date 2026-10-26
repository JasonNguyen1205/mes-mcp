"""Offline tests for deterministic EKPO keyset pagination."""
import sqlite3
from unittest.mock import patch

import pytest

from mes_mcp.connectors.sap_oracle import _keyset_paginate_ebpo_rows


BASE_SQL = (
    "SELECT EBELN, EBELP FROM SAPSR3.EKPO@S4 "
    "WHERE MANDT=:mandt AND WERKS=:plant AND MATNR=:material "
    "ORDER BY EBELN DESC, EBELP ASC"
)
BASE_BINDS = {"mandt": "500", "plant": "6730", "material": "000000000000123456"}


def test_pagination_returns_every_row_across_mixed_direction_cursor_boundary():
    """Execute generated page SQL against independent data, not canned page mocks."""
    all_rows = [
        ("500", "6730", "000000000000123456", "4500001003", "00020"),
        ("500", "6730", "000000000000123456", "4500001002", "00010"),
        ("500", "6730", "000000000000123456", "4500001002", "00020"),
        ("500", "6730", "000000000000123456", "4500001002", "00030"),
        ("500", "6730", "000000000000123456", "4500001001", "00010"),
    ]
    expected = [
        {"EBELN": row[3], "EBELP": row[4]}
        for row in sorted(all_rows, key=lambda row: (-int(row[3]), int(row[4])))
    ]

    with sqlite3.connect(":memory:") as connection:
        connection.row_factory = sqlite3.Row
        connection.execute(
            "CREATE TABLE EKPO (MANDT TEXT, WERKS TEXT, MATNR TEXT, EBELN TEXT, EBELP TEXT)"
        )
        connection.executemany("INSERT INTO EKPO VALUES (?, ?, ?, ?, ?)", all_rows)

        def execute_page(sql, binds, limit=None, timeout_ms=None):
            # Execute the actual generated predicate/order against independent rows.
            sqlite_sql = sql.replace("SAPSR3.EKPO@S4", "EKPO")
            cursor = connection.execute(sqlite_sql, binds)
            return [dict(row) for row in cursor.fetchmany(limit)]

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=execute_page) as query:
            rows, complete = _keyset_paginate_ebpo_rows(BASE_SQL, BASE_BINDS, page_size=2)

    assert complete is True
    assert rows == expected
    assert len(rows) == len(all_rows)
    assert len({(row["EBELN"], row["EBELP"]) for row in rows}) == len(all_rows)
    assert query.call_count == 3
    # Caller-provided filters must survive every page and caller binds must not mutate.
    assert BASE_BINDS == {"mandt": "500", "plant": "6730", "material": "000000000000123456"}


def test_empty_first_page_is_complete_zero_result():
    with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as query:
        rows, complete = _keyset_paginate_ebpo_rows(BASE_SQL, BASE_BINDS, page_size=2)
    assert rows == []
    assert complete is True
    query.assert_called_once()


def test_missing_cursor_column_marks_page_incomplete():
    page = [{"EBELN": "4500001003", "EBELP": ""}]
    with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=page):
        rows, complete = _keyset_paginate_ebpo_rows(BASE_SQL, BASE_BINDS, page_size=1)
    assert rows == page
    assert complete is False


def test_repeated_cursor_marks_scope_incomplete():
    pages = [
        [{"EBELN": "4500001003", "EBELP": "00010"}, {"EBELN": "4500001002", "EBELP": "00010"}],
        [{"EBELN": "4500001002", "EBELP": "00010"}],
    ]
    with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=pages):
        rows, complete = _keyset_paginate_ebpo_rows(BASE_SQL, BASE_BINDS, page_size=2)
    assert len(rows) == 2
    assert complete is False


def test_query_error_does_not_claim_exhaustion():
    with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=RuntimeError("query timeout")):
        with pytest.raises(RuntimeError, match="query timeout"):
            _keyset_paginate_ebpo_rows(BASE_SQL, BASE_BINDS, page_size=2)


def test_cursor_pagination_requires_order_by_before_attempting_next_page():
    pages = [[{"EBELN": "4500001003", "EBELP": "00010"}]]
    with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=pages) as query:
        with pytest.raises(ValueError, match="trailing ORDER BY"):
            _keyset_paginate_ebpo_rows(
                "SELECT EBELN, EBELP FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt",
                {"mandt": "500"},
                page_size=1,
            )
    assert query.call_count == 1
