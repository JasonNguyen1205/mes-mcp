from __future__ import annotations
import asyncio, csv, json, time
from pathlib import Path
from datetime import datetime
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path("/home/jason_nguyen/mes-mcp")
REPORT = ROOT / "outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json"
CSV_PATH = REPORT.with_suffix(".csv")
OUT = ROOT / "outputs/mes-learning/ict-parser-samples/cohort-1030247"
CHECKPOINT = OUT / "ICT_COHORT_COLLECTION_CHECKPOINT.json"
OUT.mkdir(parents=True, exist_ok=True)

def dump(path: Path, obj):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
    tmp.replace(path)

def already_complete(u):
    c = u.get("ict_payload_completeness") or {}
    return bool(c.get("all_event_export_attempts_parsed") and c.get("page_exhausted")
                and int(c.get("parsed_payload_attempt_count") or 0) == int(c.get("event_export_count") or -1)
                and u.get("ict_payload_attempts"))

async def main():
    report = json.loads(REPORT.read_text())
    units = report["units"]
    todo = [u for u in units if not already_complete(u)]
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    cp = {"started_at": started, "order_no":"1030247", "part_no":"20003377",
          "total_units":len(units), "initially_complete":len(units)-len(todo),
          "target_units":len(todo), "processed":0, "verified":0, "partial":0,
          "errors":[], "last_barcode":None, "status":"RUNNING"}
    dump(CHECKPOINT, cp)
    async with streamablehttp_client("http://127.0.0.1:8000/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for i, unit in enumerate(todo, 1):
                barcode = str(unit["barcode"])
                try:
                    result = await session.call_tool("oracle_mes_ict_unit_test_evidence", {
                        "order_no":"1030247", "part_no":"20003377", "barcode":barcode,
                        "limit":50, "include_test_steps":True, "include_raw_payload":False
                    })
                    if getattr(result, "isError", False):
                        raise RuntimeError("MCP tool returned isError")
                    texts = [c.text for c in result.content if getattr(c, "text", None)]
                    if len(texts) != 1:
                        raise RuntimeError(f"Expected one JSON text result, got {len(texts)}")
                    data = json.loads(texts[0])
                    expected = int(unit.get("attempt_count") or 0)
                    attempts = data.get("attempts") or []
                    parsed = [a for a in attempts if a.get("payload_parse_status") == "PARSED"]
                    mismatch = [a.get("idx") for a in parsed if a.get("payload_barcode_match") is not True]
                    event_match = len(attempts) == expected
                    complete = (data.get("status") == "VERIFIED" and data.get("scope_complete") is True
                                and data.get("page_exhausted") is True and len(parsed) == len(attempts)
                                and not data.get("parse_errors") and not mismatch
                                and data.get("attempt_ordering_complete") is True and event_match)
                    safe = {k:v for k,v in data.items() if k != "program_catalog"}
                    safe["program_catalog_ref"] = "ICT_PROGRAM_CATALOG_COHORT_1030247_2026-11-25.json"
                    file_name = f"UID_{i:03d}_{barcode.replace('/', '_')}.json"
                    dump(OUT / file_name, safe)
                    unit["payload_parse_status"] = "PARSED_FOR_ALL_ATTEMPTS" if complete else "PARTIAL_OR_UNVERIFIED"
                    unit["ict_payload_parse_status"] = unit["payload_parse_status"]
                    unit["ict_payload_attempt_count"] = len(parsed)
                    unit["ict_payload_event_attempt_count"] = len(attempts)
                    unit["ict_payload_program_keys"] = sorted({f'{a.get("board_name")}::{a.get("program_version")}' for a in parsed})
                    unit["ict_payload_open_fail_total"] = sum(int(a.get("open_fail_count") or 0) for a in parsed)
                    unit["ict_payload_fixture_files"] = [file_name]
                    unit["ict_payload_result_file"] = str((OUT / file_name).relative_to(ROOT))
                    unit["ict_payload_completeness"] = {
                        "all_event_export_attempts_parsed": len(parsed) == len(attempts) and len(attempts) == expected,
                        "event_export_count": expected,
                        "source_attempt_count": len(attempts),
                        "parsed_payload_attempt_count": len(parsed),
                        "page_exhausted": data.get("page_exhausted") is True,
                        "bridge_scope_complete": complete,
                        "identity_barcode_matches": not mismatch,
                        "attempt_ordering_complete": data.get("attempt_ordering_complete") is True,
                        "parse_errors": data.get("parse_errors") or [],
                        "status": data.get("status")
                    }
                    unit["ict_payload_attempts"] = attempts
                    unit["ict_payload_identity_resolution"] = data.get("identity_resolution")
                    unit["ict_payload_collection_status"] = "VERIFIED" if complete else "PARTIAL"
                    cp["verified" if complete else "partial"] += 1
                    if data.get("program_catalog"):
                        catalog_path = OUT / "ICT_PROGRAM_CATALOG_COHORT_1030247_2026-11-25.json"
                        if catalog_path.exists():
                            catalog = json.loads(catalog_path.read_text())
                        else:
                            catalog = {}
                        for key, value in data["program_catalog"].items():
                            if key not in catalog:
                                catalog[key] = value
                        dump(catalog_path, catalog)
                    if not complete:
                        cp["errors"].append({"barcode":barcode,"status":data.get("status"),
                            "expected_attempts":expected,"returned_attempts":len(attempts),
                            "parsed_attempts":len(parsed),"has_more":data.get("has_more"),
                            "parse_errors":data.get("parse_errors")})
                except Exception as exc:
                    cp["errors"].append({"barcode":barcode,"error_type":type(exc).__name__,"error":str(exc)[:500]})
                    unit["ict_payload_collection_status"] = "COLLECTION_ERROR"
                cp["processed"] = i
                cp["last_barcode"] = barcode
                cp["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                if i % 5 == 0 or i == len(todo):
                    report["payload_enrichment"] = {
                        "parsed_unit_count": sum(1 for x in units if x.get("ict_payload_completeness",{}).get("bridge_scope_complete")),
                        "parsed_payload_attempt_count": sum(int(x.get("ict_payload_completeness",{}).get("parsed_payload_attempt_count") or 0) for x in units),
                        "unparsed_unit_count": sum(1 for x in units if not x.get("ict_payload_completeness",{}).get("bridge_scope_complete")),
                        "cohort_unit_count":len(units),
                        "collection_scope":"Exact internal UID barcode -> TRACE.MES_INTERNAL_UID -> linked PCBA TRACE.DATA_ICT.RESULT_DATA",
                        "last_updated_at":cp["updated_at"],
                        "checkpoint_file":str(CHECKPOINT.relative_to(ROOT))
                    }
                    dump(REPORT, report)
                    cp["status"] = "RUNNING"
                    dump(CHECKPOINT, cp)
                    print(json.dumps({"processed":i,"target":len(todo),"verified":cp["verified"],
                                      "partial":cp["partial"],"errors":len(cp["errors"]),
                                      "last_barcode":barcode}), flush=True)
                await asyncio.sleep(0.15)
    # Rebuild the compact CSV from updated unit records, preserving existing columns plus payload summary.
    base_fields = ["order_no","part_no","barcode","attempt_count","latest_status","linked_fa_order_no",
                   "linked_fa_part_no","current_fg_reconciliation","payload_parse_status",
                   "ict_payload_collection_status","ict_payload_attempt_count","ict_payload_event_attempt_count",
                   "ict_payload_open_fail_total","ict_payload_program_keys","ict_payload_result_file"]
    with CSV_PATH.open("w", newline="") as f:
        w=csv.DictWriter(f, fieldnames=base_fields, extrasaction="ignore")
        w.writeheader()
        for u in units:
            row=dict(u)
            for k in ("current_fg_reconciliation","ict_payload_program_keys"):
                if isinstance(row.get(k),(dict,list)): row[k]=json.dumps(row[k],ensure_ascii=False)
            w.writerow(row)
    cp["status"] = "COMPLETED" if cp["verified"] == cp["target_units"] and not cp["errors"] else "COMPLETED_WITH_GAPS"
    cp["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    cp["total_verified_units"] = sum(1 for x in units if x.get("ict_payload_completeness",{}).get("bridge_scope_complete"))
    cp["total_unverified_units"] = len(units)-cp["total_verified_units"]
    dump(CHECKPOINT, cp)
    report["payload_enrichment"]["collection_status"] = cp["status"]
    report["payload_enrichment"]["parsed_unit_count"] = cp["total_verified_units"]
    report["payload_enrichment"]["unparsed_unit_count"] = cp["total_unverified_units"]
    report["payload_enrichment"]["collection_checkpoint"] = str(CHECKPOINT.relative_to(ROOT))
    dump(REPORT, report)
    print(json.dumps(cp,ensure_ascii=False),flush=True)

if __name__ == "__main__":
    asyncio.run(main())
