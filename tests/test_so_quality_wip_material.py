from __future__ import annotations

from mes_mcp.connectors import oracle_mes


def test_quality_wip_material_calls_fpy_with_station_then_order_and_part(monkeypatch):
    calls = []

    def fpy(*, station, target_order_no, part_no):
        calls.append((station, target_order_no, part_no))
        return {
            "mode": "mapped_so",
            "target_order_no": target_order_no,
            "fpy_by_order": [],
            "query_completeness": {"page_exhausted": True, "scope_complete": True},
        }

    monkeypatch.setattr(oracle_mes, "station_fpy_by_mapped_orders", fpy)
    monkeypatch.setattr(oracle_mes, "so_station_wip_by_routing", lambda *args: {"rows": []})
    monkeypatch.setattr(oracle_mes, "so_station_remaining", lambda *args, **kwargs: {"rows": []})
    monkeypatch.setattr(oracle_mes, "so_material_transfer_evidence", lambda *args: {
        "sources": {
            "MATERIAL_TRANSFER": {"status": "empty", "truncated": False},
            "MATERIAL_TRANSFER_BB": {"status": "empty", "truncated": False},
        }
    })

    result = oracle_mes.so_quality_wip_material("1030671", "01899400", ["ICT", "AOI"])
    assert calls == [
        ("ICT", "1030671", "01899400"),
        ("AOI", "1030671", "01899400"),
    ]
    assert result["status"] == "OK"
    assert set(result["quality"]["fpy_by_station"]) == {"ICT", "AOI"}


def test_quality_wip_material_keeps_successful_sources_when_one_station_fails(monkeypatch):
    def fpy(*, station, target_order_no, part_no):
        if station == "AOI":
            raise TimeoutError("AOI timeout")
        return {
            "target_order_no": target_order_no,
            "query_completeness": {"page_exhausted": True, "scope_complete": True},
        }

    monkeypatch.setattr(oracle_mes, "station_fpy_by_mapped_orders", fpy)
    monkeypatch.setattr(oracle_mes, "so_station_wip_by_routing", lambda *args: {"rows": [{"station": "A"}]})
    monkeypatch.setattr(oracle_mes, "so_station_remaining", lambda *args, **kwargs: {"rows": [{"station": "B"}]})
    monkeypatch.setattr(oracle_mes, "so_material_transfer_evidence", lambda *args: {
        "sources": {
            "MATERIAL_TRANSFER": {"status": "empty", "truncated": False},
            "MATERIAL_TRANSFER_BB": {"status": "empty", "truncated": False},
        }
    })

    result = oracle_mes.so_quality_wip_material("1030671", "01899400", ["ICT", "AOI"])
    assert result["status"] == "PARTIAL"
    assert "ICT" in result["quality"]["fpy_by_station"]
    assert result["source_errors"] == [{"source": "FPY:AOI", "error": "TimeoutError"}]
    assert result["wip"]["routing"]["rows"]
