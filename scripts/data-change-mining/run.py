#!/usr/bin/env python3
"""Read-only ES snapshot comparison; newest completed snapshot is compared first."""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import logging
import math
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient, _INDEX_ROW_KEY_FIELDS  # noqa: E402

LOG = logging.getLogger("data_change_miner")
DEFAULT_OBJECTS = ("RESB", "EKPO", "EKET", "EKES", "EKBE", "MATDOC", "MARD", "MCHB", "QALS", "QAMB", "QAVE", "AFKO", "AFPO")
META_FIELDS = {"_id", "_score", "_scan_id", "_object_type", "_snapshot_id", "_indexed_at", "_index_scope_id", "source_object", "source_client"}
PAGE_SIZE = 500
MAX_PAGES = 1000


def _stable(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))


def _identity(row: Mapping[str, Any], object_name: str) -> tuple[str, ...] | None:
    fields = _INDEX_ROW_KEY_FIELDS.get(object_name.upper(), ())
    if not fields or any(row.get(field) is None for field in fields):
        return None
    return tuple(str(row[field]) for field in fields)


def _delta(old: Any, new: Any) -> float | None:
    if isinstance(old, bool) or isinstance(new, bool):
        return None
    try:
        a, b = float(old), float(new)
        return b - a if math.isfinite(a) and math.isfinite(b) else None
    except (TypeError, ValueError):
        return None


def compare_scope(object_name: str, scope_id: str, snapshots: Mapping[str, list[dict[str, Any]]]) -> dict[str, Any]:
    ordered = sorted(snapshots, reverse=True)  # newest -> older
    stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"changed_pairs": 0, "compared_pairs": 0, "examples": []})
    record_changes: list[dict[str, Any]] = []
    additions = removals = compared = 0
    for newer_id, older_id in zip(ordered, ordered[1:]):
        newer = {_identity(r, object_name): r for r in snapshots[newer_id]}
        older = {_identity(r, object_name): r for r in snapshots[older_id]}
        newer = {k: v for k, v in newer.items() if k is not None}
        older = {k: v for k, v in older.items() if k is not None}
        additions += len(newer.keys() - older.keys())
        removals += len(older.keys() - newer.keys())
        for key in newer.keys() & older.keys():
            compared += 1
            old, new = older[key], newer[key]
            changed = []
            for field in (set(old) | set(new)) - META_FIELDS:
                before, after = old.get(field), new.get(field)
                s = stats[field]
                s["compared_pairs"] += 1
                if _stable(before) != _stable(after):
                    s["changed_pairs"] += 1
                    changed.append(field)
                    if len(s["examples"]) < 5:
                        s["examples"].append({
                            "key": list(key), "snapshot_newer": newer_id, "snapshot_older": older_id,
                            "old": before, "new": after, "numeric_delta": _delta(before, after),
                        })
            if changed and len(record_changes) < 100:
                record_changes.append({"key": list(key), "snapshot_newer": newer_id, "snapshot_older": older_id,
                                       "changed_fields": sorted(changed), "change_count": len(changed)})
    volatility = []
    for field, s in stats.items():
        if s["compared_pairs"]:
            volatility.append({"field": field, "changed_pairs": s["changed_pairs"],
                               "compared_pairs": s["compared_pairs"],
                               "change_rate": round(s["changed_pairs"] / s["compared_pairs"], 6),
                               "examples": s["examples"]})
    volatility.sort(key=lambda x: (x["changed_pairs"], x["change_rate"]), reverse=True)
    record_changes.sort(key=lambda x: x["change_count"], reverse=True)
    return {"object": object_name, "scope_id": scope_id, "snapshots_newest_first": ordered,
            "compared_record_pairs": compared, "new_records": additions,
            "missing_from_newer_snapshot": removals, "field_volatility": volatility[:30],
            "most_changed_records": record_changes[:30],
            "comparison_status": "COMPARED" if len(ordered) >= 2 and compared else "INSUFFICIENT_SNAPSHOTS"}


def event_volatility(object_name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank event entities by day-to-day movement volatility; newest events first."""
    if object_name != "MATDOC":
        return {"object": object_name, "status": "NOT_EVENT_ANALYZED", "groups": []}
    groups: dict[tuple[str, str, str, str], dict[str, Any]] = defaultdict(lambda: {"daily_net": defaultdict(float), "daily_gross": defaultdict(float), "events": [], "count": 0, "movement_types": defaultdict(int)})
    for row in sorted(rows, key=lambda r: str(r.get("BUDAT") or ""), reverse=True):
        day = str(row.get("BUDAT") or "")
        material, plant, order = (str(row.get(k) or "") for k in ("MATNR", "WERKS", "AUFNR"))
        if not day or not material:
            continue
        key = (material, plant, order, str(row.get("MEINS") or ""))
        raw = row.get("STOCK_QTY")
        if raw is None:
            raw = row.get("MENGE")
            if str(row.get("SHKZG") or "").upper() == "H" and raw is not None:
                try: raw = -float(raw)
                except (TypeError, ValueError): pass
        try: qty = float(raw or 0)
        except (TypeError, ValueError): continue
        groups[key]["daily_net"][day] += qty
        groups[key]["daily_gross"][day] += abs(qty)
        groups[key]["count"] += 1
        groups[key]["movement_types"][str(row.get("BWART") or "UNKNOWN")] += 1
        if len(groups[key]["events"]) < 5:
            groups[key]["events"].append({"posting_date": day, "movement_type": row.get("BWART"),
                                           "quantity": row.get("MENGE"), "signed_quantity": qty,
                                           "document": f"{row.get('MBLNR','')}/{row.get('MJAHR','')}/{row.get('ZEILE','')}",
                                           "record_type": row.get("RECORD_TYPE")})
    ranked = []
    for (material, plant, order, unit), value in groups.items():
        daily = sorted(value["daily_gross"].items(), reverse=True)
        if len(daily) < 2:
            continue
        vals = [v for _, v in daily]
        net_by_day = value["daily_net"]
        mean = sum(vals) / len(vals)
        variance = sum((v - mean) ** 2 for v in vals) / len(vals)
        ranked.append({"material": material, "plant": plant, "order_no": order or None,
                       "unit": unit, "event_count_sampled": value["count"],
                       "posting_days": len(daily), "latest_posting_date": daily[0][0],
                       "daily_gross_min": min(vals), "daily_gross_max": max(vals),
                       "daily_gross_range": max(vals)-min(vals), "daily_gross_stddev": round(variance ** 0.5, 6),
                       "daily_values_newest_first": [{"date": d, "gross_quantity": q, "net_quantity": net_by_day[d]} for d,q in daily[:30]],
                       "movement_type_counts": dict(value["movement_types"]), "latest_events": value["events"]})
    ranked.sort(key=lambda x: (x["daily_gross_stddev"], x["daily_gross_range"], x["posting_days"]), reverse=True)
    return {"object": object_name, "status": "ANALYZED" if ranked else "INSUFFICIENT_DAILY_HISTORY",
            "groups_analyzed": len(ranked), "ranking_basis": "daily gross absolute movement standard deviation, then range; BUDAT descending",
            "groups": ranked[:100]}


async def fetch_all(client: MiningElasticsearchClient, object_type: str,
                    filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cursor = None
    for _ in range(MAX_PAGES):
        page = await client.search_page(object_type=object_type, filters=filters,
                                        sort_by="_indexed_at", sort_order="desc",
                                        size=PAGE_SIZE, cursor_json=cursor)
        if page.get("status") != "OK":
            raise RuntimeError(f"ES read failed for {object_type}: {page.get('status')} {page.get('error', '')}")
        rows.extend(page.get("hits", []))
        cursor = page.get("next_cursor")
        if not cursor:
            return rows
    raise RuntimeError(f"Page safety cap reached for {object_type}; result incomplete")


async def mine_changes(objects: Iterable[str], report_dir: Path) -> dict[str, Any]:
    client = MiningElasticsearchClient()
    history_enabled = ESSettings.preserve_snapshot_history_enabled()
    await client.connect()
    try:
        statuses = await fetch_all(client, "SCOPE_STATUS")
        complete = {(str(r.get("source_object", "")).upper(),
                     str(r.get("scope_id") or r.get("_index_scope_id") or ""),
                     str(r.get("_snapshot_id") or ""))
                    for r in statuses if r.get("scope_status") in {"COMPLETED_EMPTY", "COMPLETED_WITH_ROWS"}}
        results, skipped, event_results = [], [], []
        for name in objects:
            name = name.upper()
            if name not in _INDEX_ROW_KEY_FIELDS:
                skipped.append({"object": name, "reason": "No registered deterministic business key"})
                continue
            docs = await fetch_all(client, name)
            if name in {"MATDOC"}:
                event_results.append(event_volatility(name, docs))
            grouped: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
            for row in docs:
                scope, snap = str(row.get("_index_scope_id") or ""), str(row.get("_snapshot_id") or "")
                if scope and snap and (name, scope, snap) in complete:
                    grouped[scope][snap].append(row)
            comparisons = [compare_scope(name, scope, snaps) for scope, snaps in grouped.items() if len(snaps) >= 2]
            comparisons.sort(key=lambda x: (sum(f["changed_pairs"] for f in x["field_volatility"]),
                                            x["new_records"] + x["missing_from_newer_snapshot"]), reverse=True)
            if comparisons:
                results.extend(comparisons[:100])
            else:
                skipped.append({"object": name, "reason": "No two completed snapshots for the same scope"})
        results.sort(key=lambda x: (sum(f["changed_pairs"] for f in x["field_volatility"]),
                                    x["new_records"] + x["missing_from_newer_snapshot"]), reverse=True)
        report = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                  "source": "Elasticsearch indexed snapshots only", "read_only": True,
                  "ordering": "newest snapshot first, then older snapshots",
                  "comparison_policy": "same object + same scope_id + both snapshots verified complete",
                  "objects_requested": list(objects), "compared_scope_count": len(results),
                  "snapshot_history_preservation_enabled": history_enabled,
                  "snapshot_history_retention_policy": "UNBOUNDED_UNTIL_SEPARATELY_APPROVED" if history_enabled else "HISTORY_DISABLED",
                  "scopes": results, "event_volatility": event_results, "skipped": skipped,
                  "limitations": ["_indexed_at is ingestion time, not source-update time",
                                  "missing rows count only when both scope snapshots are complete",
                                  "different scope_id values are never compared",
                                  ("snapshot history preservation is enabled; retention is unbounded and requires a separately approved policy" if history_enabled else "history preservation is disabled; same-scope stable IDs overwrite prior snapshots and completed-scope pruning removes stale rows"),
                                  "EBAN (2.78M documents) is excluded from this bounded pass; it needs dedicated partitioned mining",
                                  "objects without deterministic business keys are skipped",
                                  "no source-system reads or Elasticsearch writes are performed"]}
        report_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S")
        path = report_dir / f"data-change-mining-{stamp}.json"
        payload = json.dumps(report, ensure_ascii=False, indent=2, default=str)
        path.write_text(payload, encoding="utf-8")
        latest = report_dir / "latest.json"
        latest.write_text(payload, encoding="utf-8")
        report["report_path"], report["latest_path"] = str(path), str(latest)
        return report
    finally:
        await client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", default=",".join(DEFAULT_OBJECTS))
    parser.add_argument("--report-dir", default=os.environ.get("DATA_CHANGE_REPORT_DIR", str(ROOT / "outputs/data-change-mining")))
    args = parser.parse_args()
    objects = [x.strip().upper() for x in args.objects.split(",") if x.strip()]
    report = asyncio.run(mine_changes(objects, Path(args.report_dir)))
    print(json.dumps({"status": "COMPLETED", "compared_scope_count": report["compared_scope_count"],
                      "skipped": report["skipped"], "report_path": report["report_path"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
