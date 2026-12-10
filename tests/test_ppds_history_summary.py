"""summarize_capture.py: metrics must be derivable from a capture directory alone."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "scripts/ppds-history-mining/summarize_capture.py"


def load():
    spec = importlib.util.spec_from_file_location("ppds_summary_test_module", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(order, date, time, category, matnr, werks="6730"):
    return {"ORDNO": order, "CREATE_DATE": date, "CREATE_TIME": time, "CATEGORY": category,
            "MATNR": matnr, "WERKS": werks, "QUANTITY": "9"}


def _capture(tmp_path, rows_in_manifest=5):
    rows = [  # A: two snapshots; B: one old snapshot; C: no history
        _row("A", "20261205", "100000", "AU", "M1"), _row("A", "20261205", "100000", "AV", "M2"),
        _row("A", "20261207", "090000", "AU", "M1"), _row("A", "20261207", "090000", "AD", "M3"),
        _row("B", "20261201", "010203", "AC", "M9"),
    ]
    (tmp_path / "ppds_history_rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (tmp_path / "preflight_used.json").write_text(json.dumps({"orders": [
        {"order_no": "A", "gstrp": "20261209", "auart": "ZP01"},
        {"order_no": "B", "gstrp": "20261210", "auart": "ZP04"},
        {"order_no": "C", "gstrp": "20261211", "auart": "ZP01"}]}))
    (tmp_path / "final_manifest.json").write_text(json.dumps({
        "source": "SAPSR3.ZTB_PPDS_HISTORY@S4", "mandt": "500", "snapshot_id": "20261207T182217Z",
        "date_from": "20261209", "date_to": "20261215", "completed_orders": 3, "failed_orders": 0,
        "ppds_rows": rows_in_manifest, "pages": 1}))
    return tmp_path


def test_metrics_for_all_history_and_latest_snapshot(tmp_path):
    r = load().summarize(_capture(tmp_path))
    assert r["rows_read"] == 5 and r["rows_match_manifest"] is True
    assert (r["orders_with_history"], r["orders_without_history"]) == (2, ["C"])
    assert (r["distinct_matnr_all"], r["distinct_matnr_latest"]) == (4, 3)
    assert r["category_all"] == {"AU": 2, "AV": 1, "AD": 1, "AC": 1}
    assert r["category_latest"] == {"AU": 1, "AD": 1, "AC": 1}
    assert r["stale_before"] == "20261206" and r["orders_latest_before_stale"] == ["B"]
    by_order = {x["order_no"]: x for x in r["per_order"]}
    assert by_order["A"]["latest_snapshot"] == "2026-12-07 09:00:00" and by_order["A"]["latest_rows"] == 2
    assert by_order["C"]["rows"] == 0 and by_order["C"]["latest_snapshot"] == ""


def test_manifest_row_mismatch_is_detected(tmp_path):
    assert load().summarize(_capture(tmp_path, rows_in_manifest=6))["rows_match_manifest"] is False


def test_rows_outside_the_cohort_are_reported(tmp_path):
    cap = _capture(tmp_path)
    with (cap / "ppds_history_rows.jsonl").open("a") as f:
        f.write(json.dumps(_row("Z", "20261207", "090000", "AU", "M1")) + "\n")
    assert load().summarize(cap)["unexpected_orders"] == ["Z"]
