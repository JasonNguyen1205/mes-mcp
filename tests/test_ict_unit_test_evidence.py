from __future__ import annotations

import pytest

from mes_mcp.connectors import oracle_mes


def _payload(barcode: str) -> dict:
    return {
        "ictName": "", "userID": "", "boardName": "15.5743-02-01",
        "ver": "1.0.0", "date": "10/21 12:01:14", "sn": "1",
        "panel": 1, "barcode": barcode, "revision": None,
        "openFail": [],
        "ictResultDetail": [
            {"step": "1", "partsN": "R1", "limitLow": "1 O", "measV": "2 O", "limitHigh": "3 O"}
        ],
    }


def _event_row(order: str, part: str, barcode: str, idx: int = 1) -> dict:
    return {
        "ORDER_NO": order, "PART_NO": part, "BARCODE": barcode,
        "INPUT_DATE": "2026-10-21T12:01:14", "MACHINE_ID": "2A",
        "IDX": idx, "STATUS": 1, "FIRST_TIME": 1,
        "RESULT_DATA": _payload(barcode),
    }


def test_ict_unit_test_evidence_requires_exact_keys() -> None:
    with pytest.raises(ValueError, match="barcode"):
        oracle_mes.ict_unit_test_evidence("1030247", "20003377", "")


@pytest.mark.parametrize("limit", [0, -1, 51, True, "10"])
def test_ict_unit_test_evidence_validates_limit(limit: object) -> None:
    with pytest.raises(ValueError, match="limit"):
        oracle_mes.ict_unit_test_evidence(
            "1030247", "20003377", "20007381-0000001-1030248-101",
            limit=limit,  # type: ignore[arg-type]
        )


def test_ict_unit_test_evidence_resolves_fa_uid_to_linked_pcba_and_parses_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    barcode = "20007381-0000001-1030248-101"
    calls = []

    def fake_rows(sql: str, binds: dict, limit: int, timeout_ms: int = 30_000) -> list[dict]:
        calls.append((sql, binds, limit, timeout_ms))
        if "TRACE.MES_INTERNAL_UID" in sql:
            return [{
                "ORDER_NO_FA": "1030247", "PART_NO_FA": "20003377",
                "ORDER_NO_PCBA": "1030248", "PART_NO_PCBA": "20007381",
            }]
        return [_event_row("1030248", "20007381", barcode)]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.ict_unit_test_evidence("1030247", "20003377", barcode)

    assert result["status"] == "VERIFIED"
    assert result["identity_resolution"]["status"] == "LINKED_PCBA_RESOLVED"
    assert result["ict_order_no"] == "1030248"
    assert result["ict_part_no"] == "20007381"
    assert result["attempt_count"] == 1
    assert result["parsed_attempt_count"] == 1
    assert result["attempts"][0]["payload_parse_status"] == "PARSED"
    assert result["attempts"][0]["test_steps"][0]["measV"] == "2 O"
    assert result["attempts"][0]["failure_analysis"]["interpreted_status"] == "UNMAPPED"
    assert "raw_payload" not in result["attempts"][0]
    assert calls[1][1]["order_no"] == "1030248"
    assert calls[1][1]["part_no"] == "20007381"
    assert calls[1][1]["barcode"] == barcode


def test_ict_unit_test_evidence_uses_direct_scope_when_no_uid_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    barcode = "20007381-0000001-1030248-101"
    calls = []

    def fake_rows(sql: str, binds: dict, limit: int, timeout_ms: int = 30_000) -> list[dict]:
        calls.append((sql, binds, limit, timeout_ms))
        if "TRACE.MES_INTERNAL_UID" in sql:
            return []
        return [_event_row("1030248", "20007381", barcode)]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.ict_unit_test_evidence("1030248", "20007381", barcode)
    assert result["identity_resolution"]["status"] == "DIRECT_EXACT_SCOPE"
    assert result["attempts"][0]["payload_barcode_match"] is True
    assert calls[2][1]["order_no"] == "1030248"


def test_ict_unit_test_evidence_fails_closed_on_ambiguous_pcba_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_rows(sql: str, binds: dict, limit: int, timeout_ms: int = 30_000) -> list[dict]:
        return [
            {"ORDER_NO_PCBA": "PCBA1", "PART_NO_PCBA": "P1"},
            {"ORDER_NO_PCBA": "PCBA2", "PART_NO_PCBA": "P2"},
        ]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.ict_unit_test_evidence(
        "FA1", "FA-PART", "UID-1",
    )
    assert result["status"] == "AMBIGUOUS_IDENTITY"
    assert len(result["identity_resolution"]["candidate_pcba_pairs"]) == 2


def test_ict_unit_test_evidence_uses_lookahead_to_mark_incomplete_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    barcode = "20007381-0000001-1030248-101"

    def fake_rows(sql: str, binds: dict, limit: int, timeout_ms: int = 30_000) -> list[dict]:
        if "TRACE.MES_INTERNAL_UID" in sql:
            return []
        return [
            _event_row("1030248", "20007381", barcode, 1),
            _event_row("1030248", "20007381", barcode, 2),
        ]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.ict_unit_test_evidence(
        "1030248", "20007381", barcode, limit=1,
    )
    assert result["status"] == "PARTIAL"
    assert result["has_more"] is True
    assert result["page_exhausted"] is False
    assert result["attempt_count"] == 1


def test_ict_unit_test_evidence_resolves_customer_barcode_to_internal_uid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    internal_uid = "20007381-0000001-1030248-101"
    customer_barcode = "9675954026294012396"
    calls = []

    def fake_rows(sql: str, binds: dict, limit: int, timeout_ms: int = 30_000) -> list[dict]:
        calls.append((sql, binds, limit, timeout_ms))
        if "TRACE.MES_INTERNAL_UID" in sql and "external_uid = :barcode" in sql:
            assert binds["barcode"] == customer_barcode
            return [{
                "INTERNAL_UID": internal_uid, "EXTERNAL_UID": customer_barcode,
                "ORDER_NO_FA": "1030247", "PART_NO_FA": "20003377",
                "ORDER_NO_PCBA": "1030248", "PART_NO_PCBA": "20007381",
            }]
        if "TRACE.MES_INTERNAL_UID" in sql:
            return []
        return [_event_row("1030248", "20007381", internal_uid)]

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.ict_unit_test_evidence("1030247", "20003377", customer_barcode)
    assert result["identity_resolution"]["requested_barcode"] == customer_barcode
    assert result["identity_resolution"]["resolved_internal_uid"] == internal_uid
    assert result["ict_barcode"] == internal_uid
    assert calls[2][1]["barcode"] == internal_uid
