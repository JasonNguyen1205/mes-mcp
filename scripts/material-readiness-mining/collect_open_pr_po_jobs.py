import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

REPORT = Path("/home/jason_nguyen/mes-mcp/outputs/mes-learning/20261030T-zp01-production-query-outside-cline.json")
PAGE_SIZE = 1000
QUERY_TIMEOUT_MS = 1800000
JOB_WAIT_SECONDS = 1860

def unpack(result):
    out = {"isError": getattr(result, "isError", False), "content": []}
    for item in getattr(result, "content", []) or []:
        if getattr(item, "type", None) == "text":
            text = getattr(item, "text", "")
            try:
                out["content"].append(json.loads(text))
            except Exception:
                out["content"].append(text)
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        out["structuredContent"] = structured
    return out

def persist(base):
    base["open_pr_po_jobs"]["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    REPORT.write_text(json.dumps(base, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

async def run_page(session, sql, binds):
    started = await session.call_tool(
        "sap_query_job_start",
        {"sql": sql, "binds": binds, "limit": PAGE_SIZE, "timeout_ms": QUERY_TIMEOUT_MS},
    )
    start_env = unpack(started)
    start_data = start_env.get("structuredContent") or {}
    job_id = start_data.get("job_id")
    if not job_id:
        for item in start_env.get("content", []):
            if isinstance(item, dict) and item.get("job_id"):
                job_id = item["job_id"]
                break
    if not job_id:
        raise RuntimeError(f"job start failed: {start_env}")
    deadline = time.monotonic() + JOB_WAIT_SECONDS
    while True:
        status_result = await session.call_tool("sap_query_job_status", {"job_id": job_id})
        status_env = unpack(status_result)
        status = status_env.get("structuredContent") or {}
        if not status:
            for item in status_env.get("content", []):
                if isinstance(item, dict) and item.get("status"):
                    status = item
                    break
        state = status.get("status")
        if state in {"COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT"}:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError(f"job {job_id} exceeded {JOB_WAIT_SECONDS}s polling window")
        await asyncio.sleep(1)
    if state != "COMPLETED":
        raise RuntimeError(f"job {job_id} ended with {state}: {status}")
    result = await session.call_tool("sap_query_job_result", {"job_id": job_id})
    result_env = unpack(result)
    data = result_env.get("structuredContent") or {}
    return {"job_id": job_id, "start": start_env, "status": status, "result_envelope": result_env, "result": data.get("result", data)}

async def collect_scope(session, name, plant, materials, sql, key_fields, base):
    bind = {"mandt": "500", "plant": plant}
    placeholders = []
    for i, material in enumerate(sorted(materials), 1):
        key = f"m{i}"
        placeholders.append(f":{key}")
        bind[key] = material
    full_sql = sql.format(material_list=",".join(placeholders))
    pages, all_rows, cursor = [], [], None
    while True:
        page_sql, page_bind = full_sql, dict(bind)
        if cursor:
            disjuncts = []
            for i, key in enumerate(key_fields):
                prefix = " AND ".join(f"{key_fields[j]}=:c{j}" for j in range(i))
                disjuncts.append(f"({(prefix + ' AND ') if prefix else ''}{key}>:c{i})")
            predicate = "(" + " OR ".join(disjuncts) + ")"
            page_sql = page_sql.replace(" ORDER BY ", f" AND {predicate} ORDER BY ")
            for i, value in enumerate(cursor):
                page_bind[f"c{i}"] = value
        job = await run_page(session, page_sql, page_bind)
        data = job["result"]
        rows = data.get("rows") or []
        status = data.get("result_status")
        if status not in {"VERIFIED", "NOT_FOUND"}:
            raise RuntimeError(f"{name}/{plant} page failed: {status}: {data.get('error')}")
        page = {
            "job_id": job["job_id"],
            "job_status": job["status"],
            "result_status": status,
            "count": data.get("count"),
            "page_may_be_incomplete": data.get("page_may_be_incomplete"),
            "next_cursor": data.get("next_cursor"),
            "rows": rows,
            "error": data.get("error"),
        }
        pages.append(page)
        all_rows.extend(rows)
        base["open_pr_po_jobs"]["queries"][name][plant] = {
            "sql": full_sql,
            "base_binds": bind,
            "page_size": PAGE_SIZE,
            "timeout_ms": QUERY_TIMEOUT_MS,
            "pages": pages,
            "all_rows": all_rows,
            "pagination_summary": {
                "pages": len(pages),
                "rows_total": len(all_rows),
                "exhausted": data.get("page_may_be_incomplete") is False or status == "NOT_FOUND",
            },
        }
        persist(base)
        print(name, plant, "page", len(pages), "status", status, "count", data.get("count"), "rows_total", len(all_rows), "may_be_incomplete", data.get("page_may_be_incomplete"), "job", job["job_id"], flush=True)
        if status == "NOT_FOUND" or data.get("page_may_be_incomplete") is not True:
            return
        if not rows:
            raise RuntimeError(f"{name}/{plant}: incomplete page without rows")
        next_cursor = tuple(rows[-1][key] for key in key_fields)
        if cursor is not None and next_cursor <= cursor:
            raise RuntimeError(f"{name}/{plant}: non-advancing cursor")
        cursor = next_cursor

async def main():
    base = json.loads(REPORT.read_text(encoding="utf-8"))
    raw = base["resb_query"]["result"]["structuredContent"]["rows"]
    demand = [
        row for row in raw
        if row.get("XLOEK") in (None, "", " ")
        and row.get("KZEAR") != "X"
        and float(row.get("BDMNG") or 0) - float(row.get("ENMNG") or 0) > 0
    ]
    by_plant = {}
    for row in demand:
        by_plant.setdefault(row["WERKS"], set()).add(row["MATNR"])
    base["open_pr_po_jobs"] = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "All exact active/open RESB material+plant pairs from the ten ZP01 orders; client 500. EBAN open balance only; EKPO active not-final-delivery items. Includes overdue/missing-date open PRs.",
        "material_plant_pairs": sum(len(v) for v in by_plant.values()),
        "materials_by_plant": {k: sorted(v) for k, v in by_plant.items()},
        "queries": {"eban": {}, "ekpo": {}},
    }
    persist(base)
    definitions = {
        "eban": (
            "SELECT MANDT,BANFN,BNFPO,BSART,BSTYP,LOEKZ,STATU,FRGKZ,FRGZU,FRGST,MATNR,WERKS,LGORT,MENGE,MEINS,BADAT,LFDAT,FRGDT,WEBAZ,WEPOS,WEUNB,REPOS,LIFNR,FLIEF,EBELN,EBELP,BSMNG,EBAKZ,RESWK,SOBKZ,PLIFZ,DISPO,ERDAT,AFNAM "
            "FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND WERKS=:plant AND MATNR IN ({material_list}) "
            "AND NVL(LOEKZ,' ')=' ' AND NVL(EBAKZ,' ')=' ' AND MENGE>NVL(BSMNG,0) ORDER BY BANFN,BNFPO",
            ("BANFN", "BNFPO"),
        ),
        "ekpo": (
            "SELECT MANDT,EBELN,EBELP,LOEKZ,AEDAT,MATNR,WERKS,LGORT,MENGE,MEINS,ELIKZ,EREKZ,INSMK,WEPOS,WEUNB,REPOS,WEBRE,BANFN,BNFPO,NETPR,PEINH,PLIFZ,RESWK,RETPO "
            "FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt AND WERKS=:plant AND MATNR IN ({material_list}) "
            "AND NVL(LOEKZ,' ')=' ' AND NVL(ELIKZ,' ')=' ' ORDER BY EBELN,EBELP",
            ("EBELN", "EBELP"),
        ),
    }
    async with streamablehttp_client("http://127.0.0.1:8000/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for name, (sql, keys) in definitions.items():
                for plant, materials in sorted(by_plant.items()):
                    await collect_scope(session, name, plant, materials, sql, keys, base)
    base["open_pr_po_jobs"]["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    persist(base)
    print("OPEN_PR_PO_JOBS_COMPLETE", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
