from __future__ import annotations

import base64

import pytest

from mes_mcp.connectors import oracle_mes


def test_result_data_blob_sample_requires_all_exact_filters() -> None:
    with pytest.raises(ValueError, match="barcode"):
        oracle_mes.result_data_blob_sample(order_no="1031151", part_no="01858230")


@pytest.mark.parametrize("max_bytes", [0, -1, 16_385, True, "1024"])
def test_result_data_blob_sample_rejects_invalid_max_bytes(max_bytes: object) -> None:
    with pytest.raises(ValueError, match="max_bytes"):
        oracle_mes.result_data_blob_sample(
            order_no="1031151",
            part_no="01858230",
            barcode="01858230-0000278-1031151-101",
            max_bytes=max_bytes,  # type: ignore[arg-type]
        )


def test_result_data_blob_sample_uses_exact_filters_and_returns_bounded_base64(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = b'{"ictResultDetail":[]}'
    captured: dict[str, object] = {}

    def fake_rows(
        sql: str,
        binds: dict[str, object],
        limit: int,
        timeout_ms: int,
    ) -> list[dict[str, object]]:
        captured.update(sql=sql, binds=binds, limit=limit, timeout_ms=timeout_ms)
        return [
            {
                "ORDER_NO": "1031151",
                "PART_NO": "01858230",
                "BARCODE": "01858230-0000278-1031151-101",
                "INPUT_DATE": "2026-11-20 10:42:35",
                "MACHINE_ID": "3A",
                "IDX": 67_158_661,
                "STATUS": 0,
                "FIRST_TIME": 1,
                "BOARD_NAME": "15.0310-01-01",
                "PROGRAM_VERSION": "4.0.0",
                "SIZE_BYTES": len(raw),
                "RAW_HEX_0": raw.hex().upper(),
            }
        ]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)

    result = oracle_mes.result_data_blob_sample(
        order_no="1031151",
        part_no="01858230",
        barcode="01858230-0000278-1031151-101",
        max_bytes=128,
    )

    assert result["found"] is True
    assert result["raw_base64"] == base64.b64encode(raw).decode("ascii")
    assert result["utf8_preview"] == raw.decode("utf-8")
    assert result["utf8_valid"] is True
    assert result["size_bytes"] == len(raw)
    assert result["returned_bytes"] == len(raw)
    assert result["truncated"] is False
    assert result["idx"] == 67_158_661
    assert result["status"] == 0
    assert result["first_time"] == 1
    assert result["board_name"] == "15.0310-01-01"
    assert result["program_version"] == "4.0.0"
    assert captured["limit"] == 1
    assert captured["timeout_ms"] == 30_000
    assert captured["binds"] == {
        "order_no": "1031151",
        "part_no": "01858230",
        "barcode": "01858230-0000278-1031151-101",
        "chunk_length_0": 128,
        "chunk_offset_0": 1,
    }
    sql = str(captured["sql"])
    assert "FROM TRACE.DATA_ICT" in sql
    assert "order_no = :order_no" in sql
    assert "part_no = :part_no" in sql
    assert "barcode = :barcode" in sql
    assert "DBMS_LOB.SUBSTR(result_data, :chunk_length_0, :chunk_offset_0)" in sql
    assert "ORDER BY input_date DESC NULLS LAST, idx DESC" in sql


def test_result_data_blob_sample_reports_truncation_and_invalid_utf8(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_prefix = b"\xff{"

    monkeypatch.setattr(
        oracle_mes,
        "_rows",
        lambda *_args, **_kwargs: [
            {
                "ORDER_NO": "1031151",
                "PART_NO": "01858230",
                "BARCODE": "01858230-0000278-1031151-101",
                "SIZE_BYTES": 32,
                "RAW_HEX_0": raw_prefix.hex(),
            }
        ],
    )

    result = oracle_mes.result_data_blob_sample(
        order_no="1031151",
        part_no="01858230",
        barcode="01858230-0000278-1031151-101",
        max_bytes=2,
    )

    assert result["truncated"] is True
    assert result["returned_bytes"] == 2
    assert result["size_bytes"] == 32
    assert result["utf8_valid"] is False
    assert result["utf8_preview"] == "�{"


def test_result_data_blob_sample_returns_scoped_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(oracle_mes, "_rows", lambda *_args, **_kwargs: [])

    result = oracle_mes.result_data_blob_sample(
        order_no="1031151",
        part_no="01858230",
        barcode="NOT-FOUND",
    )

    assert result["found"] is False
    assert result["source"] == "TRACE.DATA_ICT.RESULT_DATA"
    assert result["raw_base64"] == ""
    assert result["utf8_preview"] == ""
    assert result["truncated"] is False


def test_result_data_blob_sample_rejects_invalid_hex(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        oracle_mes,
        "_rows",
        lambda *_args, **_kwargs: [{"RAW_HEX_0": "not-hex", "SIZE_BYTES": 4}],
    )

    with pytest.raises(RuntimeError, match="invalid RAWTOHEX"):
        oracle_mes.result_data_blob_sample(
            order_no="1031151",
            part_no="01858230",
            barcode="01858230-0000278-1031151-101",
        )


def test_result_data_blob_sample_reassembles_multiple_raw_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = bytes(range(256)) * 10
    captured: dict[str, object] = {}

    def fake_rows(
        sql: str,
        binds: dict[str, object],
        limit: int,
        timeout_ms: int,
    ) -> list[dict[str, object]]:
        captured.update(sql=sql, binds=binds, limit=limit, timeout_ms=timeout_ms)
        return [
            {
                "ORDER_NO": "1031151",
                "PART_NO": "01858230",
                "BARCODE": "01858230-0000278-1031151-101",
                "SIZE_BYTES": len(raw),
                "RAW_HEX_0": raw[:1800].hex(),
                "RAW_HEX_1": raw[1800:2048].hex(),
            }
        ]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)

    result = oracle_mes.result_data_blob_sample(
        order_no="1031151",
        part_no="01858230",
        barcode="01858230-0000278-1031151-101",
        max_bytes=2_048,
    )

    assert result["raw_base64"] == base64.b64encode(raw[:2_048]).decode("ascii")
    assert result["returned_bytes"] == 2_048
    assert result["size_bytes"] == len(raw)
    assert result["truncated"] is True
    assert captured["binds"] == {
        "order_no": "1031151",
        "part_no": "01858230",
        "barcode": "01858230-0000278-1031151-101",
        "chunk_length_0": 1_800,
        "chunk_offset_0": 1,
        "chunk_length_1": 248,
        "chunk_offset_1": 1_801,
    }
    assert "raw_hex_0" in str(captured["sql"])
    assert "raw_hex_1" in str(captured["sql"])
