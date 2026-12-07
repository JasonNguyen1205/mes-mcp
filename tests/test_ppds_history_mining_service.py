from __future__ import annotations
from datetime import date, datetime, timezone
import importlib.util, json
from pathlib import Path
import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts/ppds-history-mining/runner.py"
def load():
    spec = importlib.util.spec_from_file_location("ppds_mining_test_module", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def payload():
    m = load()
    start, end = m.date_window(date(2026, 12, 6))
    columns = sorted(m.REQUIRED | {"CATEGORY", "QUANTITY", "MATNR"})
    cursor = {"status":"VERIFIED","evidence_id":"cursor-1","row_count":9,
              "distinct_cursor_count":9,"null_cursor_rows":0,
              "result_status":"VERIFIED_ROWS","page_exhausted":True,
              "page_may_be_incomplete":False,"truncated":False}
    return {"status":"VERIFIED","captured_at_utc":"2026-12-06T09:00:00+00:00",
            "source":m.SOURCE,"mandt":"500","cohort_source":"TRACE.MV_PP_ORDER",
            "date_field":"GSTRP","date_from":start,"date_to":end,
            "selection_rule":"all AUART values; no ZP01 filter",
            "schema_evidence":{"status":"VERIFIED","evidence_id":"ddic-live-1",
                "fields":columns,"page_exhausted":True,"page_may_be_incomplete":False,"truncated":False},
            "cohort_evidence":{"status":"VERIFIED","result_status":"VERIFIED_ROWS","count":2,
                "page_exhausted":True,"page_may_be_incomplete":False,"truncated":False},
            "selected_columns":columns,
            "orders":[{"order_no":"1030247","gstrp":start,"auart":"ZP01","cursor_evidence":cursor},
                      {"order_no":"1030248","gstrp":end,"auart":"ZP04",
                       "cursor_evidence":{**cursor,"evidence_id":"cursor-2","row_count":0,"distinct_cursor_count":0}}]}

def test_next_seven_day_window():
    assert load().date_window(date(2026,12,6)) == ("20261207","20261213")

def test_valid_preflight_keeps_all_auart_values(tmp_path):
    m=load(); p=tmp_path/"preflight.json"; p.write_text(json.dumps(payload()))
    result=m.load_preflight(p, now=datetime(2026,12,6,10,tzinfo=timezone.utc))
    assert len(result["orders"]) == 2
    assert {x["auart"] for x in result["orders"]} == {"ZP01","ZP04"}
    assert result["orders"][0]["order_no"] == "000001030247"

@pytest.mark.parametrize("change,match",[
    (lambda x:x.update(status="INCOMPLETE"),"status must be VERIFIED"),
    (lambda x:x.update(selection_rule="ZP01 only"),"all AUART"),
    (lambda x:x.update(date_from="20261130"),"preflight window must"),
    (lambda x:x["schema_evidence"].update(page_exhausted=False),"DDIC evidence is incomplete"),
    (lambda x:x["schema_evidence"].update(fields=["MANDT","ORDNO"]),"not all live-DDIC-verified"),
    (lambda x:x["orders"][0]["cursor_evidence"].update(distinct_cursor_count=8),"not unique"),
    (lambda x:x["orders"][0]["cursor_evidence"].update(null_cursor_rows=1),"not unique"),
    (lambda x:x["orders"][1].update(order_no="1030247"),"duplicate AUFNR"),
])
def test_preflight_fails_closed(tmp_path,change,match):
    m=load(); data=payload(); change(data); p=tmp_path/"preflight.json"; p.write_text(json.dumps(data))
    with pytest.raises(m.MiningGateError,match=match):
        m.load_preflight(p,now=datetime(2026,12,6,10,tzinfo=timezone.utc))

def test_stale_preflight_rejected(tmp_path):
    m=load(); data=payload(); data["captured_at_utc"]="2026-12-04T09:00:00+00:00"
    p=tmp_path/"preflight.json"; p.write_text(json.dumps(data))
    with pytest.raises(m.MiningGateError,match="no older than 24 hours"):
        m.load_preflight(p,now=datetime(2026,12,6,10,tzinfo=timezone.utc))

def test_validate_only_needs_no_dispatch_credentials(tmp_path, capsys, monkeypatch):
    m = load()

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 6, 10, tzinfo=timezone.utc)

    monkeypatch.setattr(m, "datetime", FixedDateTime)
    p = tmp_path / "preflight.json"
    p.write_text(json.dumps(payload()))
    assert m.execute(p, True) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "PREFLIGHT_VERIFIED"

def test_missing_preflight_blocks(tmp_path):
    m=load()
    with pytest.raises(m.MiningGateError,match="preflight missing"):
        m.load_preflight(tmp_path/"missing.json")
