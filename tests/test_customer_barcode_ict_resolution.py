from __future__ import annotations

from mes_mcp.connectors import oracle_mes


CUSTOMER_BARCODE = "9675954026294012396"
FRIWO_BARCODE = "20007381-0000001-1030248-101"


def test_customer_barcode_ict_uses_exact_linked_pcba_order_and_part(monkeypatch):
    calls = []

    def fake_rows(sql, binds, limit, timeout_ms):
        calls.append((sql, binds, limit))
        if "TRACE.LINK_BARCODE_HOUSING" in sql:
            return [{
                "ORDER_NO": "1030247",
                "PART_NO": "20003377",
                "FRIWO_BARCODE": FRIWO_BARCODE,
                "CUSTOMER_BARCODE": CUSTOMER_BARCODE,
            }]
        if "TRACE.MES_INTERNAL_UID" in sql:
            return [{
                "INTERNAL_UID": FRIWO_BARCODE,
                "ORDER_NO_FA": "1030247",
                "PART_NO_FA": "20003377",
                "ORDER_NO_PCBA": "1030248",
                "PART_NO_PCBA": "20007381",
                "EXTERNAL_UID": CUSTOMER_BARCODE,
            }]
        if "TRACE.DATA_ICT" in sql:
            return [{
                "ORDER_NO": "1030248",
                "PART_NO": "20007381",
                "INTERNAL_BARCODE": FRIWO_BARCODE,
                "STATUS": 0,
                "FIRST_TIME": 1,
                "IDX": 1001,
            }]
        raise AssertionError(sql)

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.customer_barcode_ict_failures(CUSTOMER_BARCODE)

    assert len(calls) == 3
    assert calls[0][1] == {"customer_barcode": CUSTOMER_BARCODE}
    assert calls[1][1] == {"internal_barcode": FRIWO_BARCODE}
    assert calls[2][1] == {
        "order_no": "1030248",
        "part_no": "20007381",
        "friwo_barcode": FRIWO_BARCODE,
    }
    assert "order_no_pcba" in calls[1][0]
    assert "first_time = 1" in calls[2][0]
    ict_select = calls[2][0].split("FROM TRACE.DATA_ICT", 1)[0].lower()
    assert ", ft" not in ict_select
    assert result["status"] == "mapped_with_ict_failures"
    assert result["scope_complete"] is True
    assert result["identity_resolutions"][0]["pcba_order_no"] == "1030248"
    assert result["identity_resolutions"][0]["pcba_part_no"] == "20007381"
    assert result["failure_count"] == 1
    assert result["ict_failures"][0]["CUSTOMER_BARCODE"] == CUSTOMER_BARCODE


def test_customer_barcode_refuses_ict_lookup_without_unique_pcba_pair(monkeypatch):
    calls = []

    def fake_rows(sql, binds, limit, timeout_ms):
        calls.append((sql, binds))
        if "TRACE.LINK_BARCODE_HOUSING" in sql:
            return [{"ORDER_NO": "1030247", "PART_NO": "20003377", "FRIWO_BARCODE": FRIWO_BARCODE}]
        if "TRACE.MES_INTERNAL_UID" in sql:
            return [
                {"ORDER_NO_PCBA": "1030248", "PART_NO_PCBA": "20007381"},
                {"ORDER_NO_PCBA": "1030999", "PART_NO_PCBA": "20009999"},
            ]
        raise AssertionError("ICT must not run for ambiguous PCBA identity")

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.customer_barcode_ict_failures(CUSTOMER_BARCODE)

    assert len(calls) == 2
    assert result["status"] == "partial"
    assert result["scope_complete"] is False
    assert result["identity_resolutions"][0]["status"] == "AMBIGUOUS"
    assert result["failure_count"] == 0


def test_customer_barcode_preserves_database_error_detail(monkeypatch):
    def fake_rows(sql, binds, limit, timeout_ms):
        if "TRACE.LINK_BARCODE_HOUSING" in sql:
            return [{"ORDER_NO": "1030247", "PART_NO": "20003377", "FRIWO_BARCODE": FRIWO_BARCODE}]
        if "TRACE.MES_INTERNAL_UID" in sql:
            return [{"ORDER_NO_PCBA": "1030248", "PART_NO_PCBA": "20007381"}]
        if "TRACE.DATA_ICT" in sql:
            raise RuntimeError("ORA-00904: invalid identifier")
        raise AssertionError(sql)

    monkeypatch.setattr(oracle_mes, "_rows", fake_rows)
    result = oracle_mes.customer_barcode_ict_failures(CUSTOMER_BARCODE)

    assert result["status"] == "partial"
    assert result["scope_complete"] is False
    assert result["source_errors"] == [{
        "source": "TRACE.DATA_ICT",
        "friwo_barcode": FRIWO_BARCODE,
        "pcba_order_no": "1030248",
        "pcba_part_no": "20007381",
        "error": "RuntimeError",
        "error_detail": "ORA-00904: invalid identifier",
    }]
