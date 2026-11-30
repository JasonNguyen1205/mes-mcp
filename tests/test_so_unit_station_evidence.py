from datetime import datetime
from unittest.mock import patch

import pytest

from mes_mcp.connectors import oracle_mes


def _event(uid: str, idx: int, minute: int) -> dict:
    return {
        "SOURCE_TABLE": "DATA_ICT",
        "ORDER_NO": "PCBA-1",
        "PART_NO": "PCBA-PART",
        "BARCODE": uid,
        "EVENT_TIME": datetime(2026, 10, 22, 10, minute),
        "MACHINE_ID": "ICT-01",
        "STATUS": 1,
        "PAGINATION_KEY": idx,
    }


def test_bulk_station_evidence_paginates_each_source_and_groups_exact_uids() -> None:
    first_page = [_event("UID-1", 10, 1), _event("UID-2", 11, 2)]
    second_page = [_event("UID-2", 11, 2), _event("UID-1", 12, 3)]
    terminal_page = [_event("UID-1", 12, 3)]
    with patch.object(
        oracle_mes,
        "_rows",
        side_effect=[first_page, second_page, terminal_page, *([[]] * 8)],
    ) as rows:
        result = oracle_mes.so_unit_station_evidence(
            fa_order_no="FA-1",
            fa_part_no="FA-PART",
            pcba_order_no="PCBA-1",
            pcba_part_no="PCBA-PART",
            internal_barcodes=["UID-1", "UID-2"],
            page_size=1,
        )

    first_sql, first_binds = rows.call_args_list[0].args[:2]
    second_sql, second_binds = rows.call_args_list[1].args[:2]
    assert "barcode IN (:barcode_1, :barcode_2)" in first_sql
    assert "order_no = :fa_order_no AND part_no = :fa_part_no" in first_sql
    assert "order_no = :pcba_order_no AND part_no = :pcba_part_no" in first_sql
    assert first_binds["barcode_1"] == "UID-1"
    assert first_binds["barcode_2"] == "UID-2"
    assert "input_date > :last_date" not in first_sql
    assert "input_date > :last_date" in second_sql
    assert second_binds["last_idx"] == 10

    assert result["status"] == "QUERY_COMPLETE"
    assert result["uid_count"] == 2
    assert result["event_count"] == 3
    assert result["unit_events"][0]["internal_uid"] == "UID-1"
    assert result["unit_events"][0]["event_count"] == 2
    assert result["unit_events"][1]["internal_uid"] == "UID-2"
    assert result["unit_events"][1]["event_count"] == 1
    assert len(result["source_status"]) == 9
    assert result["source_status"][0]["pages_fetched"] == 3


def test_bulk_station_evidence_preserves_source_error_as_partial() -> None:
    with patch.object(
        oracle_mes,
        "_rows",
        side_effect=[RuntimeError("ORA-00942: table or view does not exist"), *([[]] * 8)],
    ):
        result = oracle_mes.so_unit_station_evidence(
            fa_order_no="FA-1",
            fa_part_no="FA-PART",
            pcba_order_no="PCBA-1",
            pcba_part_no="PCBA-PART",
            internal_barcodes=["UID-1"],
        )

    assert result["status"] == "PARTIAL"
    assert result["complete"] is False
    assert result["source_status"][0]["status"] == "query_error"
    assert result["source_status"][0]["error"] == "RuntimeError"
    assert result["source_status"][0]["complete"] is False


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"internal_barcodes": []}, "between 1 and 500"),
        ({"internal_barcodes": ["UID-1", "UID-1"]}, "must not contain duplicates"),
        ({"internal_barcodes": [""]}, "non-empty"),
        ({"internal_barcodes": ["UID-1"], "page_size": 0}, "page_size"),
    ],
)
def test_bulk_station_evidence_validates_scope(kwargs: dict, message: str) -> None:
    args = {
        "fa_order_no": "FA-1",
        "fa_part_no": "FA-PART",
        "pcba_order_no": "PCBA-1",
        "pcba_part_no": "PCBA-PART",
        "internal_barcodes": ["UID-1"],
        "page_size": 200,
    }
    args.update(kwargs)
    with pytest.raises(ValueError, match=message):
        oracle_mes.so_unit_station_evidence(**args)


def test_oracle_mes_bundle_advertises_bulk_station_evidence() -> None:
    from mes_mcp.tools.oracle_mes import build_oracle_mes_bundle

    bundle = build_oracle_mes_bundle()
    assert any(
        getattr(tool, "name", None) == "oracle_mes_so_unit_station_evidence"
        for tool in bundle.tools
    )
