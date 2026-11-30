from __future__ import annotations

from unittest.mock import patch

from mes_mcp.reports.runtime import _envelope, _ict_failures_envelope, _line_timeline_envelope


def test_line_timeline_envelope_exhausts_keyset_pages_and_aggregates_rows():
    calls = []

    def fake_timeline(**kwargs):
        calls.append(kwargs)
        if kwargs.get("after_id") is None:
            return {
                "line_description": "Assembly 2",
                "rows": [
                    {"ID": 3, "CURSOR_START_EVENT": "2026-11-26T10:00:00"},
                    {"ID": 2, "CURSOR_START_EVENT": "2026-11-26T09:00:00"},
                ],
                "row_count": 2,
                "page_exhausted": False,
                "scope_complete": False,
                "cursor_key_unique": True,
                "next_cursor": {
                    "after_start_event": "2026-11-26T09:00:00",
                    "after_id": 2,
                },
            }
        return {
            "line_description": "Assembly 2",
            "rows": [{"ID": 1, "CURSOR_START_EVENT": "2026-11-26T08:00:00"}],
            "row_count": 1,
            "page_exhausted": True,
            "scope_complete": True,
            "cursor_key_unique": True,
            "next_cursor": None,
        }

    with patch("mes_mcp.reports.runtime.oracle_mes.line_timeline", side_effect=fake_timeline):
        result = _line_timeline_envelope(
            line_description="Assembly 2",
            limit=2,
            date_from="2026-11-25 06:00:00",
            date_to="2026-11-26 06:00:00",
        )

    assert len(calls) == 2
    assert calls[1]["after_id"] == 2
    assert calls[1]["date_from"] == "2026-11-25 06:00:00"
    assert result["row_count"] == 3
    assert result["pages_checked"] == 2
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True
    assert result["pagination_status"] == "EXHAUSTED"


def test_line_timeline_envelope_rejects_duplicate_cursor_keys():
    def fake_timeline(**kwargs):
        if kwargs.get("after_id") is None:
            return {
                "rows": [{"ID": 2, "CURSOR_START_EVENT": "2026-11-26T09:00:00"}],
                "row_count": 1,
                "page_exhausted": False,
                "scope_complete": False,
                "cursor_key_unique": True,
                "next_cursor": {
                    "after_start_event": "2026-11-26T09:00:00",
                    "after_id": 2,
                },
            }
        return {
            "rows": [{"ID": 2, "CURSOR_START_EVENT": "2026-11-26T09:00:00"}],
            "row_count": 1,
            "page_exhausted": True,
            "scope_complete": True,
            "cursor_key_unique": True,
            "next_cursor": None,
        }

    with patch("mes_mcp.reports.runtime.oracle_mes.line_timeline", side_effect=fake_timeline):
        result = _line_timeline_envelope(line_description="Assembly 2", limit=1)

    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert result["pagination_status"] == "CONTINUATION_ERROR"
    assert "duplicate timeline cursor key" in result["pagination_errors"][0].lower()


def test_indexed_sap_hits_are_counted_and_complete_es_envelope_is_verified():
    result = _envelope(
        "sap_query_mined_data",
        {
            "status": "OK",
            "hits": [
                {"source_object": "AUFK", "source_row": {"AUFNR": "000001030247"}}
                for _ in range(6)
            ],
            "hits_count": 6,
            "total_hits": 6,
            "total_relation": "eq",
            "has_more": False,
            "next_cursor": None,
            "completeness": "COMPLETE",
        },
    )

    assert result["row_count"] == 6
    assert len(result["raw_rows"]) == 6
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True


def test_indexed_sap_hits_with_more_pages_remain_partial():
    result = _envelope(
        "sap_query_mined_data",
        {
            "status": "OK",
            "hits": [{"source_object": "AUFK"}],
            "hits_count": 1,
            "total_hits": 8,
            "total_relation": "eq",
            "has_more": True,
            "next_cursor": {"search_after": ["x"]},
            "completeness": "PARTIAL",
        },
    )

    assert result["row_count"] == 1
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False


def test_ict_failure_adapter_marks_exhausted_empty_scope_as_valid_zero_failures():
    with patch("mes_mcp.reports.runtime.oracle_mes.ict_failures", return_value=[]) as query:
        result = _ict_failures_envelope(
            order_no="1030247",
            part_no="20003377",
            limit=100,
        )

    query.assert_called_once_with(
        order_no="1030247",
        part_no="20003377",
        barcode=None,
        limit=101,
    )
    assert result["row_count"] == 0
    assert result["failure_count"] == 0
    assert result["empty_result_is_valid"] is True
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True
