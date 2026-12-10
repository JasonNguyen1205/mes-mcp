#!/usr/bin/env python3
"""Reproducible, read-only metrics for a completed PPDS history capture.

Reads final_manifest.json, preflight_used.json and ppds_history_rows.jsonl from a
capture directory. No network, SAP or MES access, and no writes unless --json or
--per-order-csv is given. PPDS rows are planning snapshots, so quantity fields
are never summed or interpreted here.

"Latest snapshot" of an order = the rows sharing that order's maximum
(CREATE_DATE, CREATE_TIME). This is a reporting convention, not an SAP semantic.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path


def _s(value: object) -> str:
    return "" if value is None else str(value)


def _fmt_ts(date: str, time: str) -> str:
    if len(date) == 8 and len(time) == 6:
        return f"{date[:4]}-{date[4:6]}-{date[6:]} {time[:2]}:{time[2:4]}:{time[4:]}"
    return f"{date} {time}".strip()


def summarize(capture: Path, stale_before: str | None = None) -> dict:
    manifest = json.loads((capture / "final_manifest.json").read_text(encoding="utf-8"))
    preflight = json.loads((capture / "preflight_used.json").read_text(encoding="utf-8"))
    cohort = {str(o["order_no"]): o for o in preflight["orders"]}
    if stale_before is None:
        snapshot = datetime.strptime(manifest["snapshot_id"], "%Y%m%dT%H%M%SZ")
        stale_before = (snapshot - timedelta(days=1)).strftime("%Y%m%d")

    per: dict[str, dict] = {}
    category_all: Counter = Counter()
    werks: Counter = Counter()
    matnr_all: set[str] = set()
    unexpected: set[str] = set()
    rows_read = 0
    with (capture / "ppds_history_rows.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            rows_read += 1
            order = _s(row.get("ORDNO"))
            if order not in cohort:
                unexpected.add(order)
            ts = (_s(row.get("CREATE_DATE")).zfill(8), _s(row.get("CREATE_TIME")).zfill(6))
            category, matnr = _s(row.get("CATEGORY")), _s(row.get("MATNR"))
            category_all[category] += 1
            werks[_s(row.get("WERKS"))] += 1
            matnr_all.add(matnr)
            meta = per.setdefault(order, {"rows": 0, "mats": set(), "max": ("", ""),
                                          "cat": Counter(), "latest_mats": set(), "latest_rows": 0})
            meta["rows"] += 1
            meta["mats"].add(matnr)
            if ts > meta["max"]:
                meta.update(max=ts, cat=Counter(), latest_mats=set(), latest_rows=0)
            if ts == meta["max"]:
                meta["cat"][category] += 1
                meta["latest_mats"].add(matnr)
                meta["latest_rows"] += 1

    category_latest: Counter = Counter()
    matnr_latest: set[str] = set()
    without_history, stale, table = [], [], []
    for order in sorted(cohort):
        info, meta = cohort[order], per.get(order)
        record = {"order_no": order, "gstrp": _s(info.get("gstrp")), "auart": _s(info.get("auart")),
                  "rows": 0, "distinct_matnr": 0, "latest_snapshot": "", "latest_rows": 0}
        if meta is None:
            without_history.append(order)
        else:
            category_latest.update(meta["cat"])
            matnr_latest |= meta["latest_mats"]
            if meta["max"][0] < stale_before:
                stale.append(order)
            record.update(rows=meta["rows"], distinct_matnr=len(meta["mats"]),
                          latest_snapshot=_fmt_ts(*meta["max"]), latest_rows=meta["latest_rows"])
        table.append(record)

    return {
        "source": manifest["source"], "mandt": manifest["mandt"],
        "snapshot_id": manifest["snapshot_id"],
        "date_from": manifest["date_from"], "date_to": manifest["date_to"],
        "cohort_orders": len(cohort), "manifest_completed_orders": manifest["completed_orders"],
        "manifest_failed_orders": manifest["failed_orders"],
        "manifest_rows": manifest["ppds_rows"], "manifest_pages": manifest["pages"],
        "rows_read": rows_read, "rows_match_manifest": rows_read == manifest["ppds_rows"],
        "unexpected_orders": sorted(unexpected),
        "orders_with_history": len(cohort) - len(without_history),
        "orders_without_history": without_history,
        "distinct_matnr_all": len(matnr_all), "distinct_matnr_latest": len(matnr_latest),
        "stale_before": stale_before, "orders_latest_before_stale": stale,
        "category_all": dict(category_all.most_common()),
        "category_latest": dict(category_latest.most_common()),
        "werks": dict(werks.most_common()),
        "per_order": table,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--capture", type=Path, required=True, help="ppds_history_capture_<snapshot> directory")
    ap.add_argument("--stale-before", help="YYYYMMDD; default = snapshot date minus one day")
    ap.add_argument("--json", type=Path, help="write the full result (incl. per-order table) here")
    ap.add_argument("--per-order-csv", type=Path, help="write the per-order table here")
    args = ap.parse_args()
    result = summarize(args.capture, args.stale_before)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.per_order_csv:
        with args.per_order_csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(result["per_order"][0]))
            writer.writeheader()
            writer.writerows(result["per_order"])
    print(json.dumps({k: v for k, v in result.items() if k != "per_order"}, indent=2, ensure_ascii=False))
    return 0 if result["rows_match_manifest"] and not result["unexpected_orders"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
