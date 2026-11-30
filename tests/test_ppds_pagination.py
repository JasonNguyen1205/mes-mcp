from __future__ import annotations

import pytest

from mes_mcp.mr_pagination import UnifiedMcpPageFetcher
from mes_mcp.ppds_pagination import (
    CURSOR_COLUMNS,
    build_ppds_history_page_query,
    create_ppds_history_fetcher,
    normalize_order_number,
)

COLUMNS = ("MANDT", "ORDNO", "CREATE_DATE", "CREATE_TIME", "ITEM", "ORDID", "MATNR")


def test_normalize_order_number_preserves_sap_char12():
    assert normalize_order_number("1030247") == "000001030247"
    assert normalize_order_number("000001030247") == "000001030247"


@pytest.mark.parametrize("value", ["", "abc", "1234567890123", "10 247"])
def test_normalize_order_number_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        normalize_order_number(value)


def test_first_page_query_is_explicitly_projected_and_bounded_by_scope():
    sql, binds = build_ppds_history_page_query(
        selected_columns=COLUMNS, mandt="500", order_number="1030247"
    )
    assert sql.startswith("SELECT MANDT, ORDNO, CREATE_DATE, CREATE_TIME, ITEM, ORDID, MATNR FROM SAPSR3.ZTB_PPDS_HISTORY@S4")
    assert "WHERE MANDT = :mandt AND ORDNO = :ordno" in sql
    assert "ORDER BY CREATE_DATE ASC, CREATE_TIME ASC, ITEM ASC" in sql
    assert "OFFSET" not in sql.upper() and "ROWNUM" not in sql.upper() and "SELECT *" not in sql.upper()
    assert binds == {"mandt": "500", "ordno": "000001030247"}


def test_next_page_query_uses_strict_lexicographic_keyset_binds():
    cursor = ("20261129", "235346", 114281)
    sql, binds = build_ppds_history_page_query(
        selected_columns=COLUMNS, mandt="500", order_number="1030247", after_values=cursor
    )
    assert "CREATE_DATE > :after_create_date" in sql
    assert "CREATE_DATE = :after_create_date AND CREATE_TIME > :after_create_time" in sql
    assert "CREATE_TIME = :after_create_time AND ITEM > :after_item" in sql
    assert binds == {
        "mandt": "500", "ordno": "000001030247",
        "after_create_date": "20261129", "after_create_time": "235346", "after_item": 114281,
    }


def test_query_rejects_missing_scope_or_cursor_columns():
    with pytest.raises(ValueError, match="scope/cursor"):
        build_ppds_history_page_query(
            selected_columns=("MANDT", "ORDNO", "MATNR"), mandt="500", order_number="1030247"
        )


def test_query_rejects_workbook_only_orderid_alias():
    with pytest.raises(ValueError, match="ORDERID"):
        build_ppds_history_page_query(
            selected_columns=(*COLUMNS, "ORDERID"), mandt="500", order_number="1030247"
        )


def test_fetcher_requires_live_schema_and_scoped_key_evidence():
    def caller(_name, _args):
        raise AssertionError("fetcher construction must not execute a query")

    with pytest.raises(ValueError, match="live DDIC"):
        create_ppds_history_fetcher(
            tool_call=caller, mandt="500", order_number="1030247",
            selected_columns=COLUMNS, verified_columns=("MANDT", "ORDNO"),
            schema_evidence_id="ddic-scan", cursor_key_evidence_id="scope-check",
        )


def test_fetcher_is_existing_unified_mcp_adapter_with_evidence_scoped_cursor():
    def caller(_name, _args):
        raise AssertionError("fetcher construction must not execute a query")

    fetcher, scope_id = create_ppds_history_fetcher(
        tool_call=caller, mandt="500", order_number="1030247",
        selected_columns=COLUMNS, verified_columns=COLUMNS,
        schema_evidence_id="live-ddic-135-column-scan",
        cursor_key_evidence_id="empirical-unique-1030247-20261130",
    )
    assert isinstance(fetcher, UnifiedMcpPageFetcher)
    assert fetcher._cursor_columns == CURSOR_COLUMNS
    assert fetcher._page_size == 25
    assert len(scope_id) == 64


def test_run_ppds_history_scope_uses_durable_worker_and_exact_scope(tmp_path):
    from mes_mcp.ppds_pagination import run_ppds_history_scope

    calls = []

    def caller(name, args):
        calls.append((name, args))
        assert name == "oracle_mes_read_only_query"
        assert args["limit"] == 25
        assert "SAPSR3.ZTB_PPDS_HISTORY@S4" in args["sql"]
        assert args["binds"]["mandt"] == "500"
        assert args["binds"]["ordno"] == "000001030247"
        rows = [
            {"MANDT": "500", "ORDNO": "000001030247", "CREATE_DATE": "20261129", "CREATE_TIME": "235346", "ITEM": 114281, "MATNR": "000000000020003377"},
            {"MANDT": "500", "ORDNO": "000001030247", "CREATE_DATE": "20261129", "CREATE_TIME": "235346", "ITEM": 114317, "MATNR": "000000000020003396"},
        ]
        return {
            "rows": rows,
            "count": len(rows),
            "result_status": "VERIFIED_ROWS",
            "page_limit": 25,
            "page_may_be_incomplete": False,
            "page_exhausted": True,
            "truncated": False,
        }

    result = run_ppds_history_scope(
        tool_call=caller,
        mandt="500",
        order_number="1030247",
        selected_columns=COLUMNS,
        verified_columns=COLUMNS,
        schema_evidence_id="live-ddic-test-evidence",
        cursor_key_evidence_id="scoped-key-test-evidence",
        checkpoint_path=str(tmp_path / "ppds-checkpoint.sqlite3"),
        scan_id=1,
    )
    assert result["status"] == "COMPLETED"
    assert result["scope_complete"] is True
    assert result["total_rows"] == 2
    assert result["pages_fetched"] == 1
    assert len(calls) == 1
