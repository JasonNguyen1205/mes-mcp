from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "data-change-mining" / "run.py"
SPEC = importlib.util.spec_from_file_location("data_change_miner", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_newest_snapshot_is_compared_to_older_and_field_changes_ranked():
    snapshots = {
        "20261116T120000Z": [
            {"MANDT": "500", "RSNUM": "1", "RSPOS": "10", "RSART": "1", "BDMNG": 120, "ENMNG": 40, "XLOEK": None},
            {"MANDT": "500", "RSNUM": "1", "RSPOS": "20", "RSART": "1", "BDMNG": 50, "ENMNG": 0, "XLOEK": None},
        ],
        "20261115T120000Z": [
            {"MANDT": "500", "RSNUM": "1", "RSPOS": "10", "RSART": "1", "BDMNG": 100, "ENMNG": 0, "XLOEK": None},
            {"MANDT": "500", "RSNUM": "1", "RSPOS": "20", "RSART": "1", "BDMNG": 50, "ENMNG": 0, "XLOEK": None},
        ],
    }
    result = MODULE.compare_scope("RESB", "scope", snapshots)
    assert result["snapshots_newest_first"] == ["20261116T120000Z", "20261115T120000Z"]
    assert result["compared_record_pairs"] == 2
    assert result["field_volatility"][0]["field"] in {"BDMNG", "ENMNG"}
    assert result["field_volatility"][0]["changed_pairs"] == 1
    assert result["most_changed_records"][0]["key"] == ["500", "1", "10", "1"]


def test_additions_and_removals_are_counted_only_within_compared_complete_scope():
    snapshots = {
        "20261116": [{"MANDT": "500", "RSNUM": "1", "RSPOS": "1", "RSART": "1"}],
        "20261115": [{"MANDT": "500", "RSNUM": "1", "RSPOS": "1", "RSART": "1"},
                     {"MANDT": "500", "RSNUM": "1", "RSPOS": "2", "RSART": "1"}],
    }
    result = MODULE.compare_scope("RESB", "scope", snapshots)
    assert result["new_records"] == 0
    assert result["missing_from_newer_snapshot"] == 1

def test_matdoc_event_volatility_uses_latest_posting_date_and_ranks_spread():
    rows = [
        {"MATNR": "M1", "WERKS": "6730", "AUFNR": "O1", "MEINS": "ST", "BUDAT": "20261116", "MENGE": 10, "STOCK_QTY": 10, "BWART": "101"},
        {"MATNR": "M1", "WERKS": "6730", "AUFNR": "O1", "MEINS": "ST", "BUDAT": "20261115", "MENGE": 100, "STOCK_QTY": -100, "BWART": "261"},
        {"MATNR": "M2", "WERKS": "6730", "AUFNR": "O2", "MEINS": "ST", "BUDAT": "20261116", "MENGE": 1, "STOCK_QTY": 1, "BWART": "101"},
        {"MATNR": "M2", "WERKS": "6730", "AUFNR": "O2", "MEINS": "ST", "BUDAT": "20261115", "MENGE": 1, "STOCK_QTY": 1, "BWART": "101"},
    ]
    result = MODULE.event_volatility("MATDOC", rows)
    assert result["status"] == "ANALYZED"
    assert result["groups"][0]["material"] == "M1"
    assert result["groups"][0]["latest_posting_date"] == "20261116"
    assert result["groups"][0]["daily_gross_range"] == 90
