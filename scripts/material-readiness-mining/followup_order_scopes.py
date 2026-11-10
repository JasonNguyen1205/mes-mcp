"""Resume missing Material Readiness scopes for one approved order via Local Cline bridge."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "material-readiness-mining"))
import runner  # noqa: E402

ORDER_DIR = Path(
    "/home/jason_nguyen/mes-anything/outputs/knowledge-discovery/"
    "material-readiness-live-mining/sequential/20261102T045107Z/1030901"
)
SNAPSHOT_ID = "20261102T045107Z"
ORDER_NO = "1030901"
PLANT = "1020"
MANDT = "500"
PAGE_SIZE = 250

def make_builder(source: str, fields: str, where: str, binds: Mapping[str, Any], cursor: tuple[str, ...]):
    def build(after: tuple[Any, ...] | None, size: int):
        return runner._build_lexicographic_query(
            source=source, fields=fields, base_where=where,
            base_binds=binds, cursor_columns=cursor, after=after,
        )
    return build

def run_scope(*, caller, store, worker, indexer, label: str, object_name: str,
              source: str, fields: str, where: str, binds: Mapping[str, Any],
              cursor: tuple[str, ...], schema_id: str):
    result, rows = runner.run_indexed_scope(
        worker=worker, caller=caller, store=store, indexer=indexer,
        source=source, base_binds=binds, columns=cursor,
        directions=("ASC",) * len(cursor), schema_id=schema_id,
        builder=make_builder(source, fields, where, binds, cursor),
        index_object=object_name,
        index_scope=f"MR_FOLLOWUP:{ORDER_NO}:{label}:{json.dumps(dict(binds),sort_keys=True)}",
        snapshot_id=SNAPSHOT_ID,
        scan_id=int(datetime.strptime(SNAPSHOT_ID, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()),
        page_size=PAGE_SIZE,
    )
    if not result.get("scope_complete"):
        raise RuntimeError(f"{label} scope incomplete: {json.dumps(result, default=str)[:1200]}")
    if result.get("scope_status_index_status") != "OK":
        raise RuntimeError(f"{label} scope status indexing failed: {result.get('scope_status_index_error')}")
    print(json.dumps({"scope": label, "status": result.get("status"),
                      "rows": len(rows), "pages": result.get("pages_fetched"),
                      "stale_pruned": result.get("stale_documents_pruned")}, ensure_ascii=False), flush=True)
    return {"result": result, "rows": rows}

def main():
    source_artifact = json.loads((ORDER_DIR / "latest.json").read_text(encoding="utf-8"))
    materials = sorted({
        str(item.get("material_no") or "").strip().zfill(18)
        for item in source_artifact.get("open_components", [])
        if str(item.get("material_no") or "").strip()
    })
    finished_good = str(source_artifact["order_plan_summary"]["PART_NO"]).strip().zfill(18)
    if source_artifact.get("order_no") not in {ORDER_NO, ORDER_NO.zfill(12)}:
        raise RuntimeError("Order artifact identity mismatch")
    if source_artifact.get("order_plan_summary", {}).get("WERKS") != PLANT:
        raise RuntimeError("Order plant identity mismatch")
    print(json.dumps({"order": ORDER_NO, "plant": PLANT, "finished_good": finished_good,
                      "component_materials": len(materials), "snapshot": SNAPSHOT_ID}), flush=True)

    caller = runner._get_authenticated_tool_caller()
    store = runner.DurablePaginationStore(runner.STORE_PATH)
    worker = runner.MinerWorker()
    indexer = runner.SyncESIndexer()
    out: dict[str, Any] = {"order_no": ORDER_NO, "plant": PLANT, "snapshot_id": SNAPSHOT_ID,
                           "component_material_count": len(materials), "scopes": {}}

    # AFPO order output: fetch VERID explicitly, then query MKAL by the order's exact output material/version.
    afpo = run_scope(
        caller=caller, store=store, worker=worker, indexer=indexer,
        label="AFPO_ORDER_VERSION", object_name="AFPO", source="SAPSR3.AFPO@S4",
        fields="MANDT,AUFNR,POSNR,MATNR,DWERK,PWERK,VERID,PSMNG,MEINS",
        where="MANDT=:mandt AND AUFNR=:aufnr",
        binds={"mandt": MANDT, "aufnr": ORDER_NO.zfill(12)},
        cursor=("POSNR",),
        schema_id="Live DD03L verified 2026-11-02: AFPO MANDT/AUFNR/POSNR/MATNR/DWERK/PWERK/VERID/PSMNG/MEINS",
    )
    out["scopes"]["AFPO_ORDER_VERSION"] = {"rows": afpo["rows"], "scope": afpo["result"]}
    verids = sorted({str(row.get("VERID") or "").strip() for row in afpo["rows"] if row.get("VERID")})
    version_binds = {"mandt": MANDT, "matnr": finished_good, "plant": PLANT}
    version_where = "MANDT=:mandt AND MATNR=:matnr AND WERKS=:plant"
    if len(verids) == 1:
        version_where += " AND VERID=:verid"
        version_binds["verid"] = verids[0]
    mkal = run_scope(
        caller=caller, store=store, worker=worker, indexer=indexer,
        label="MKAL_FINISHED_GOOD", object_name="MKAL", source="SAPSR3.MKAL@S4",
        fields="MANDT,MATNR,WERKS,VERID,ADATU,BDATU,BSTMI,BSTMA,STLAN,STLAL,PLNTY,PLNNR,ALNAL,BESKZ,SOBSL",
        where=version_where, binds=version_binds, cursor=("VERID",),
        schema_id="Live DD03L verified 2026-11-02: MKAL MANDT/MATNR/WERKS/VERID/ADATU/BDATU/BSTMI/BSTMA/STLAN/STLAL/PLNTY/PLNNR/ALNAL",
    )
    out["scopes"]["MKAL_FINISHED_GOOD"] = {"rows": mkal["rows"], "scope": mkal["result"]}

    # Finished-good MAST assignment; expand only the exact BOMs returned by this order's product.
    mast = run_scope(
        caller=caller, store=store, worker=worker, indexer=indexer,
        label="MAST_FINISHED_GOOD", object_name="MAST", source="SAPSR3.MAST@S4",
        fields="MANDT,MATNR,WERKS,STLAN,STLNR,STLAL,LOSVN,LOSBS",
        where="MANDT=:mandt AND MATNR=:matnr AND WERKS=:plant",
        binds={"mandt": MANDT, "matnr": finished_good, "plant": PLANT},
        cursor=("STLAN","STLNR","STLAL"),
        schema_id="Live DD03L verified 2026-11-02: MAST MANDT/MATNR/WERKS/STLAN/STLNR/STLAL/LOSVN/LOSBS",
    )
    out["scopes"]["MAST_FINISHED_GOOD"] = {"rows": mast["rows"], "scope": mast["result"]}
    bom_children = []
    for assignment in mast["rows"]:
        bom = str(assignment.get("STLNR") or "").strip()
        alt = str(assignment.get("STLAL") or "").strip()
        if not bom or not alt:
            continue
        common = {"mandt": MANDT, "stlty": "M", "stlnr": bom, "stlal": alt}
        for label, obj, fields, cursor, schema in [
            ("STKO", "STKO", "MANDT,STLTY,STLNR,STLAL,STKOZ,DATUV,AENNR,LKENZ,LOEKZ,STLST,BMENG,BMEIN,VALID_TO,ECN_TO,BOM_VERSN", ("STKOZ",),
             "Live DD03L verified 2026-11-02: STKO MANDT/STLTY/STLNR/STLAL/STKOZ/DATUV/AENNR/LKENZ/LOEKZ/STLST/BMENG/BMEIN"),
            ("STAS", "STAS", "MANDT,STLTY,STLNR,STLAL,STLKN,STASZ,DATUV,TECHV,AENNR,LKENZ,STVKN,IDPOS,IDVAR,BOM_VERSN", ("STLKN","STASZ"),
             "Live DD03L verified 2026-11-02: STAS MANDT/STLTY/STLNR/STLAL/STLKN/STASZ/DATUV/TECHV/AENNR/LKENZ/STVKN"),
            ("STPO", "STPO", "MANDT,STLTY,STLNR,STLKN,STPOZ,DATUV,TECHV,AENNR,LKENZ,IDNRK,PSWRK,POSTP,POSNR,MEINS,MENGE,AUSCH,AVOAU,NETAU,STKKZ,REKRI,REKRS,ALPOS,ALPRF,ALPGR,LGORT", ("STLKN","STPOZ"),
             "Live DD03L verified 2026-11-02: STPO MANDT/STLTY/STLNR/STLKN/STPOZ/DATUV/TECHV/AENNR/LKENZ/IDNRK/POSTP/POSNR/MEINS/MENGE/AUSCH/AVOAU/NETAU (live verified fields only)"),
        ]:
            item_where = "MANDT=:mandt AND STLTY=:stlty AND STLNR=:stlnr"
            item_binds = {"mandt": MANDT, "stlty": "M", "stlnr": bom}
            if obj in {"STKO", "STAS"}:
                item_where += " AND STLAL=:stlal"
                item_binds["stlal"] = alt
            item = run_scope(
                caller=caller, store=store, worker=worker, indexer=indexer,
                label=f"{label}_BOM_{bom}_{alt}", object_name=obj, source=f"SAPSR3.{obj}@S4",
                fields=fields, where=item_where, binds=item_binds,
                cursor=cursor, schema_id=schema,
            )
            out["scopes"][f"{label}_BOM_{bom}_{alt}"] = {"rows": item["rows"], "scope": item["result"]}
            bom_children.append({"object": obj, "bom": bom, "alternative": alt, "rows": item["rows"]})
    out["bom_children"] = bom_children

    # MARM and special stock cover every distinct open component material at plant 1020.
    placeholders = ",".join(f":mat{i}" for i in range(len(materials)))
    material_binds = {f"mat{i}": material for i, material in enumerate(materials)}
    all_material_binds = {"mandt": MANDT, **material_binds}
    in_filter = f"MATNR IN ({placeholders})"
    marm = run_scope(
        caller=caller, store=store, worker=worker, indexer=indexer,
        label="MARM_ORDER_COMPONENTS", object_name="MARM", source="SAPSR3.MARM@S4",
        fields="MANDT,MATNR,MEINH,UMREZ,UMREN,EAN11,NUMTP,LAENG,BREIT,HOEHE,MEABM,VOLUM,VOLEH,BRGEW,GEWEI",
        where=f"MANDT=:mandt AND {in_filter}", binds=all_material_binds,
        cursor=("MATNR","MEINH"),
        schema_id="Live DD03L verified 2026-11-02: MARM MANDT/MATNR/MEINH/UMREZ/UMREN",
    )
    out["scopes"]["MARM_ORDER_COMPONENTS"] = {"rows": marm["rows"], "scope": marm["result"]}

    for obj, fields, cursor, supplier_key, stock_fields in [
        ("MSKU", "MANDT,MATNR,WERKS,KUNNR,CHARG,SOBKZ,LFGJA,LFMON,KULAB,KUINS,KUSPR",
         ("MATNR","KUNNR","CHARG","SOBKZ"), "KUNNR", "KULAB/KUINS/KUSPR"),
        ("MSLB", "MANDT,MATNR,WERKS,LIFNR,CHARG,SOBKZ,LFGJA,LFMON,LBLAB,LBINS,LBSPR",
         ("MATNR","LIFNR","CHARG","SOBKZ"), "LIFNR", "LBLAB/LBINS/LBSPR"),
    ]:
        stock = run_scope(
            caller=caller, store=store, worker=worker, indexer=indexer,
            label=f"{obj}_ORDER_COMPONENTS", object_name=obj, source=f"SAPSR3.{obj}@S4",
            fields=fields, where=f"MANDT=:mandt AND WERKS=:plant AND {in_filter}",
            binds={"mandt": MANDT, "plant": PLANT, **material_binds},
            cursor=cursor,
            schema_id=f"Live DD03L verified 2026-11-02: {obj} MANDT/MATNR/WERKS/{supplier_key}/CHARG/SOBKZ and {stock_fields}",
        )
        out["scopes"][f"{obj}_ORDER_COMPONENTS"] = {"rows": stock["rows"], "scope": stock["result"]}

    out["summary"] = {
        name: {"status": item["scope"].get("status"),
               "scope_complete": item["scope"].get("scope_complete"),
               "rows": len(item["rows"]),
               "pages": item["scope"].get("pages_fetched")}
        for name, item in out["scopes"].items()
    }
    out["finished_at"] = datetime.now(timezone.utc).isoformat()
    target = ORDER_DIR / "followup-scope-mining.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"artifact": str(target), "summary": out["summary"]}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()

