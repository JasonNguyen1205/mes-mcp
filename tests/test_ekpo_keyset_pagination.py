"""Offline tests for deterministic EKPO keyset pagination."""
from unittest.mock import patch

import pytest

from mes_mcp.connectors.sap_oracle import _keyset_paginate_ebpo_rows


BASE_SQL = (
    "SELECT EBELN, EBELP FROM SAPSR3.EKPO@S4 "
    "WHERE MANDT=:mandt AND WERKS=:plant AND MATNR=:material "
    "ORDER BY EBELN DESC, EBELP ASC"
)
BASE_BINDS = {"mandt": "500", "plant": "6730", "material": "000000000000123456"}


def test_full_page_advances_cursor_and_short_page_exhausts():
    pages = [
        [{"EBELN": "4500001003", "EBELP": "00020"}, {"EBELN": "4500001002", "EBELP": "00010"}],
        [{"EBELN": "4500001002", "EBELP": "00020"}],  # Same EBELN as last row of page 1, higher EBELP (ascending)
    ]
    calls = []

    def query(sql, binds, limit=None, timeout_ms=None):
        calls.append((sql, dict(binds), limit))
        return pages.pop(0)

    with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=query):
        rows, complete = _keyset_paginate_ebpo_rows(BASE_SQL, BASE_BINDS, page_size=2)

    assert complete is True
    assert [(r["EBELN"], r["EBELP"]) for r in rows] == [
        ("4500001003", "00020"), ("4500001002", "00010"), ("4500001002", "00020")
    ]
    assert len(calls) == 2
    assert "MANDT=:mandt AND WERKS=:plant AND MATNR=:material" in calls[1][0]
    cursor_predicate = "(EBELN < :cursor_ebeln OR (EBELN = :cursor_ebeln AND EBELP > :cursor_ebelp))"  # ASC second key uses >
    assert cursor_predicate in calls[1][0]
    assert calls[1][0].index(cursor_predicate) < calls[1][0].upper().index("ORDER BY")
    assert calls[1][0].lstrip().upper().startswith("SELECT ")
    assert "ORDER BY EBELN DESC, EBELP ASC" in calls[1][0]
    assert not any(token in calls[1][0].upper() for token in ("INSERT ", "UPDATE ", "DELETE ", "MERGE "))
    assert calls[1][1]["mandt"] == BASE_BINDS["mandt"]
    assert calls[1][1]["plant"] == BASE_BINDS["plant"]
    assert calls[1][1]["material"] == BASE_BINDS["material"]
    assert calls[1][1]["cursor_ebeln"] == "4500001002"
    assert calls[1][1]["cursor_ebelp"] == "00010"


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
