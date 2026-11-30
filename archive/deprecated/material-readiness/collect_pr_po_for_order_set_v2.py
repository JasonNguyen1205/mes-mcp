import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

REPORT = Path("/home/jason_nguyen/mes-mcp/outputs/mes-learning/20261030T-zp01-production-query-outside-cline.json")
PAGE_SIZE = 1000
TIMEOUT_MS = 300000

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

def save(base):
    base["procurement_scope"]["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    REPORT.write_text(json.dumps(base, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

async def collect(session, name, plant, materials, columns, table, key_fields, base):
    bind = {"mandt": "500", "plant": plant}
    placeholders = []
    for i, material in enumerate(sorted(materials), 1):
        key = f"m{i}"
        placeholders.append(f":{key}")
        bind[key] = material
    sql = (
        f"SELECT {columns} FROM SAPSR3.{table}@S4 "
        f"WHERE MANDT=:mandt AND WERKS=:plant AND MATNR IN ({','.join(placeholders)}) "
        f"ORDER BY {','.join(key_fields)}"
    )
    pages, all_rows, cursor = [], [], None
    while True:
        page_sql, page_bind = sql, dict(bind)
        if cursor:
            disjuncts = []
            for i, key in enumerate(key_fields):
                prefix = " AND ".join(f"{key_fields[j]}=:c{j}" for j in range(i))
                disjuncts.append(f"({(prefix + ' AND ') if prefix else ''}{key}>:c{i})")
            predicate = "(" + " OR ".join(disjuncts) + ")"
            page_sql = page_sql.replace(" ORDER BY ", f" AND {predicate} ORDER BY ")
            for i, value in enumerate(cursor):
                page_bind[f"c{i}"] = value
        result = await session.call_tool(
            "oracle_mes_read_only_query",
            {"sql": page_sql, "binds": page_bind, "limit": PAGE_SIZE, "timeout_ms": TIMEOUT_MS},
        )
        envelope = unpack(result)
        data = envelope.get("structuredContent") or {}
        rows = data.get("rows") or []
        if data.get("error") or data.get("result_status") != "VERIFIED":
            raise RuntimeError(f"{name}/{plant}: {data.get('error') or data.get('result_status')}")
        pages.append(data)
        all_rows.extend(rows)
        base["procurement_scope"]["queries"][name][plant] = {
            "sql": sql,
            "binds": bind,
            "page_size": PAGE_SIZE,
            "timeout_ms": TIMEOUT_MS,
            "pages": pages,
            "all_rows": all_rows,
            "pagination_summary": {
                "pages": len(pages),
                "rows_total": len(all_rows),
                "exhausted": data.get("page_may_be_incomplete") is False,
                "last_page_count": data.get("count"),
            },
        }
        save(base)
        print(name, plant, "page", len(pages), "rows_total", len(all_rows), "page_count", data.get("count"), "may_be_incomplete", data.get("page_may_be_incomplete"), flush=True)
        if data.get("page_may_be_incomplete") is not True:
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
    active_open = [
        row for row in raw
        if row.get("XLOEK") in (None, "", " ")
        and row.get("KZEAR") != "X"
        and float(row.get("BDMNG") or 0) - float(row.get("ENMNG") or 0) > 0
    ]
    by_plant = {}
    for row in active_open:
        by_plant.setdefault(row["WERKS"], set()).add(row["MATNR"])
    base["procurement_scope"] = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "All PR and PO items for exact active/open RESB material/plant pairs from the ten selected ZP01 orders; client 500",
        "material_plant_pairs": sum(len(v) for v in by_plant.values()),
        "materials_by_plant": {k: sorted(v) for k, v in by_plant.items()},
        "queries": {"eban": {}, "ekpo": {}},
        "prior_broad_or_query": "Cancelled client-side after 596.65 seconds with no response; server-side query cancellation is unconfirmed.",
    }
    save(base)
    definitions = {
        "eban": (
            "MANDT,BANFN,BNFPO,BSART,BSTYP,LOEKZ,STATU,FRGKZ,FRGZU,FRGST,MATNR,WERKS,LGORT,MENGE,MEINS,BADAT,LFDAT,FRGDT,WEBAZ,WEPOS,WEUNB,REPOS,LIFNR,FLIEF,EBELN,EBELP,BSMNG,EBAKZ,RESWK,SOBKZ,PLIFZ,DISPO,ERDAT,AFNAM",
            "EBAN", ("BANFN", "BNFPO"),
        ),
        "ekpo": (
            "MANDT,EBELN,EBELP,LOEKZ,AEDAT,MATNR,WERKS,LGORT,MENGE,MEINS,ELIKZ,EREKZ,INSMK,WEPOS,WEUNB,REPOS,WEBRE,BANFN,BNFPO,NETPR,PEINH,PLIFZ,RESWK,RETPO",
            "EKPO", ("EBELN", "EBELP"),
        ),
    }
    async with streamablehttp_client("http://127.0.0.1:8000/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for name, (columns, table, keys) in definitions.items():
                for plant, materials in sorted(by_plant.items()):
                    await collect(session, name, plant, materials, columns, table, keys, base)
    base["procurement_scope"]["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    save(base)
    print("PROCUREMENT_COMPLETE", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
