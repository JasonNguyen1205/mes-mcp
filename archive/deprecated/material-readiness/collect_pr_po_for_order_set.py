import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

REPORT = Path("/home/jason_nguyen/mes-mcp/outputs/mes-learning/20261030T-zp01-production-query-outside-cline.json")
base = json.loads(REPORT.read_text(encoding="utf-8"))
raw = base["resb_query"]["result"]["structuredContent"]["rows"]
demand = [
    r for r in raw
    if r.get("XLOEK") in (None, "", " ")
    and r.get("KZEAR") != "X"
    and float(r.get("BDMNG") or 0) - float(r.get("ENMNG") or 0) > 0
]
pairs = sorted({(r["WERKS"], r["MATNR"]) for r in demand})
binds = {"mandt": "500"}
ors = []
for i, (plant, material) in enumerate(pairs, 1):
    binds[f"w{i}"] = plant
    binds[f"m{i}"] = material
    ors.append(f"(WERKS=:w{i} AND MATNR=:m{i})")
scope = " OR ".join(ors)
queries = {
    "eban": (
        "SELECT MANDT,BANFN,BNFPO,BSART,BSTYP,LOEKZ,STATU,FRGKZ,FRGZU,FRGST,"
        "MATNR,WERKS,LGORT,MENGE,MEINS,BADAT,LFDAT,FRGDT,WEBAZ,WEPOS,WEUNB,"
        "REPOS,LIFNR,FLIEF,EBELN,EBELP,BSMNG,EBAKZ,RESWK,SOBKZ,PLIFZ,DISPO,ERDAT,AFNAM "
        f"FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND ({scope}) ORDER BY BANFN,BNFPO"
    ),
    "ekpo": (
        "SELECT MANDT,EBELN,EBELP,LOEKZ,AEDAT,MATNR,WERKS,LGORT,MENGE,MEINS,"
        "ELIKZ,EREKZ,INSMK,WEPOS,WEUNB,REPOS,WEBRE,BANFN,BNFPO,NETPR,PEINH,"
        "PLIFZ,RESWK,RETPO "
        f"FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt AND ({scope}) ORDER BY EBELN,EBELP"
    ),
}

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

async def main():
    results = {}
    async with streamablehttp_client("http://127.0.0.1:8000/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for name, sql in queries.items():
                pages, all_rows, cursor = [], [], None
                while True:
                    page_sql, page_binds = sql, dict(binds)
                    if cursor:
                        if name == "eban":
                            predicate = "(BANFN>:cb1 OR (BANFN=:cb1 AND BNFPO>:cb2))"
                        else:
                            predicate = "(EBELN>:cb1 OR (EBELN=:cb1 AND EBELP>:cb2))"
                        page_sql = page_sql.replace(" ORDER BY ", f" AND {predicate} ORDER BY ")
                        page_binds.update({"cb1": cursor[0], "cb2": cursor[1]})
                    result = await session.call_tool(
                        "oracle_mes_read_only_query",
                        {"sql": page_sql, "binds": page_binds, "limit": 1000, "timeout_ms": 600000},
                    )
                    envelope = unpack(result)
                    data = envelope.get("structuredContent") or {}
                    pages.append(data)
                    rows = data.get("rows") or []
                    if data.get("error") or data.get("result_status") != "VERIFIED":
                        raise RuntimeError(f"{name}: {data.get('error') or data.get('result_status')}")
                    all_rows.extend(rows)
                    if data.get("page_may_be_incomplete") is not True:
                        break
                    if not rows:
                        raise RuntimeError(f"{name}: incomplete page without rows")
                    last = rows[-1]
                    next_cursor = (last["BANFN"], last["BNFPO"]) if name == "eban" else (last["EBELN"], last["EBELP"])
                    if cursor is not None and next_cursor <= cursor:
                        raise RuntimeError(f"{name}: non-advancing keyset cursor")
                    cursor = next_cursor
                results[name] = {
                    "sql": sql,
                    "binds": binds,
                    "limit": 1000,
                    "pages": pages,
                    "all_rows": all_rows,
                    "pagination_summary": {
                        "pages": len(pages),
                        "rows_total": len(all_rows),
                        "exhausted": pages[-1].get("page_may_be_incomplete") is False,
                        "last_page_count": pages[-1].get("count"),
                    },
                }
    base["procurement_scope"] = {
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "All PR/PO items matching exact active/open RESB material+plant pairs for ten orders; SAP client 500",
        "pairs": len(pairs),
        "queries": results,
    }
    REPORT.write_text(json.dumps(base, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    for name, item in results.items():
        print(name, item["pagination_summary"])
        print(name + "_page_status", [
            (page.get("result_status"), page.get("error"), page.get("page_may_be_incomplete"))
            for page in item["pages"]
        ])
    print("material_plant_pairs", len(pairs))

if __name__ == "__main__":
    asyncio.run(main())
