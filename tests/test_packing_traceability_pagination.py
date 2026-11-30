from __future__ import annotations

import pytest

from mes_mcp.connectors import oracle_mes


@pytest.mark.parametrize(
    "function,identifier_name,identifier_value",
    [
        (oracle_mes.box_traceability, "box_barcode", "10000002120617"),
        (oracle_mes.pallet_traceability, "pallet_barcode", "00000020000000098254"),
    ],
)
def test_packing_page_uses_verified_barcode_keyset_and_preserves_cursor(
    monkeypatch, function, identifier_name, identifier_value,
):
    calls = []

    def fake_rows(sql, binds, limit, timeout_ms):
        calls.append((sql, binds, limit, timeout_ms))
        if "COUNT(*) AS total_count" in sql:
            return [{
                "TOTAL_COUNT": 3,
                "DISTINCT_BARCODE_COUNT": 3,
                "DISTINCT_INT_BARCODE_COUNT": 3,
                "TOTAL_BOX_COUNT": 2,
            }]
        return [
            {"CUSTOMER_BARCODE": "9675954026294012341", "INTERNAL_BARCODE": "UID-1", "BARCODE_BOX": "BOX-1"},
            {"CUSTOMER_BARCODE": "9675954026294012342", "INTERNAL_BARCODE": "UID-2", "BARCODE_BOX": "BOX-1"},
            {"CUSTOMER_BARCODE": "9675954026294012343", "INTERNAL_BARCODE": "UID-3", "BARCODE_BOX": "BOX-2"},
        ]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = function(
        **{identifier_name: identifier_value},
        limit=2,
        after_barcode="9675954026294012300",
    )

    assert len(calls) == 2
    assert calls[0][1] == {identifier_name: identifier_value}
    assert calls[1][1] == {
        identifier_name: identifier_value,
        "after_barcode": "9675954026294012300",
        "row_limit": 3,
    }
    assert "barcode > :after_barcode" in calls[1][0]
    assert "ORDER BY barcode" in calls[1][0]
    count_sql = calls[0][0].lower()
    assert "distinct_int_barcode_count" in count_sql
    assert "distinct_internal_barcode_count" not in count_sql
    assert len("distinct_int_barcode_count") <= 30
    assert calls[1][2] == 3
    assert result["reported_total_count"] == 3
    assert result["reported_distinct_barcode_count"] == 3
    assert result["cursor_key_unique"] is True
    assert result["row_count"] == 2
    assert result["has_more"] is True
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert result["next_after_barcode"] == "9675954026294012342"
    assert result["pagination_status"] == "CONTINUE_WITH_AFTER_BARCODE"


def test_packing_page_refuses_cursor_when_barcode_is_not_unique(monkeypatch):
    responses = iter([
        [{
            "TOTAL_COUNT": 3,
            "DISTINCT_BARCODE_COUNT": 2,
            "DISTINCT_INT_BARCODE_COUNT": 3,
            "TOTAL_BOX_COUNT": 1,
        }],
        [
            {"CUSTOMER_BARCODE": "DUPLICATE", "INTERNAL_BARCODE": "UID-1", "BARCODE_BOX": "BOX-1"},
            {"CUSTOMER_BARCODE": "DUPLICATE", "INTERNAL_BARCODE": "UID-2", "BARCODE_BOX": "BOX-1"},
            {"CUSTOMER_BARCODE": "NEXT", "INTERNAL_BARCODE": "UID-3", "BARCODE_BOX": "BOX-1"},
        ],
    ])
    monkeypatch.setattr(oracle_mes, "_rows", lambda *args, **kwargs: next(responses))

    result = oracle_mes.pallet_traceability("PALLET-1", limit=2)

    assert result["cursor_key_unique"] is False
    assert result["has_more"] is True
    assert result["next_after_barcode"] is None
    assert result["page_exhausted"] is False
    assert result["scope_complete"] is False
    assert result["pagination_status"] == "UNSAFE_CURSOR_KEY"


def test_packing_page_can_complete_without_continuation(monkeypatch):
    responses = iter([
        [{
            "TOTAL_COUNT": 1,
            "DISTINCT_BARCODE_COUNT": 1,
            "DISTINCT_INT_BARCODE_COUNT": 1,
            "TOTAL_BOX_COUNT": 1,
        }],
        [{"CUSTOMER_BARCODE": "9675954026294012577", "INTERNAL_BARCODE": "UID-817", "BARCODE_BOX": "10000002120617"}],
    ])
    monkeypatch.setattr(oracle_mes, "_rows", lambda *args, **kwargs: next(responses))

    result = oracle_mes.box_traceability("10000002120617", limit=250)

    assert result["reported_total_count"] == 1
    assert result["row_count"] == 1
    assert result["page_exhausted"] is True
    assert result["scope_complete"] is True
    assert result["has_more"] is False
    assert result["next_after_barcode"] is None


def test_packing_page_keeps_rows_partial_when_cursor_count_query_fails(monkeypatch):
    def fake_rows(sql, binds, limit, timeout_ms):
        if "COUNT(*) AS total_count" in sql:
            raise RuntimeError("count query unavailable")
        return [
            {"CUSTOMER_BARCODE": "C1", "INTERNAL_BARCODE": "I1", "BARCODE_BOX": "B1"},
            {"CUSTOMER_BARCODE": "C2", "INTERNAL_BARCODE": "I2", "BARCODE_BOX": "B1"},
        ]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.pallet_traceability("PALLET-1", limit=1)

    assert result["row_count"] == 1
    assert result["count_error"] == "RuntimeError"
    assert result["pagination_status"] == "CURSOR_VALIDATION_ERROR"
    assert result["next_after_barcode"] is None
    assert result["scope_complete"] is False
