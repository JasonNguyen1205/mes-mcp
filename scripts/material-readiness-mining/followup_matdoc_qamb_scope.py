"""Mine MATDOC rows referenced by the order's indexed QAMB inspection-lot links."""
from __future__ import annotations
import json, sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"src"))
sys.path.insert(0,str(ROOT/"scripts"/"material-readiness-mining"))
import runner

BASE=Path("/home/jason_nguyen/mes-anything/outputs/knowledge-discovery/material-readiness-live-mining/sequential/20261102T045107Z/1030901")
SNAPSHOT="20261102T045107Z"
ORDER="1030901"
MANDT="500"
PAGE_SIZE=1000
CURSOR=("BUDAT","MBLNR","MJAHR","ZEILE","LINE_ID","PARENT_ID","RECORD_TYPE")
FIELDS=("MANDT,MATNR,WERKS,LGORT,CHARG,BUDAT,MBLNR,MJAHR,ZEILE,LINE_ID,PARENT_ID,RECORD_TYPE,"
        "BWART,SHKZG,MENGE,STOCK_QTY,MEINS,SJAHR,SMBLN,SMBLP,XSTOR,CANCELLED,CANCELLATION_TYPE,"
        "REVERSAL_MOVEMENT,INSMK,BESTQ,SOBKZ,QINSPST,EBELN,EBELP,AUFNR,RSNUM,RSPOS")

def main():
    check=json.loads((BASE/"qamb-matdoc-live-check.json").read_text(encoding="utf-8"))
    docs=sorted({(str(x["MBLNR"]).strip(),str(x["MJAHR"]).strip()) for x in check["documents"]})
    if not docs:
        raise RuntimeError("No QAMB-linked material documents in order scope")
    binds={"mandt":MANDT}
    terms=[]
    for i,(doc,year) in enumerate(docs):
        terms.append(f"(MBLNR=:doc{i} AND MJAHR=:year{i})")
        binds[f"doc{i}"]=doc
        binds[f"year{i}"]=year
    where="MANDT=:mandt AND ("+" OR ".join(terms)+")"
    schema=("SAPSR3.MATDOC DDIC verified 2026-10-29 and live query 2026-11-02: "
            "MANDT/MATNR/WERKS/BUDAT/MBLNR/MJAHR/ZEILE/LINE_ID/PARENT_ID/RECORD_TYPE "
            "plus movement, reversal, stock, order and reservation fields")
    def builder(after: tuple[Any,...] | None, size: int):
        return runner._build_lexicographic_query(
            source="SAPSR3.MATDOC@S4", fields=FIELDS, base_where=where,
            base_binds=binds, cursor_columns=CURSOR, after=after,
        )
    caller=runner._get_authenticated_tool_caller()
    store=runner.DurablePaginationStore(runner.STORE_PATH)
    worker=runner.MinerWorker()
    indexer=runner.SyncESIndexer()
    result,rows=runner.run_indexed_scope(
        worker=worker,caller=caller,store=store,indexer=indexer,
        source="SAPSR3.MATDOC@S4",base_binds=binds,columns=CURSOR,
        directions=("ASC",)*len(CURSOR),schema_id=schema,builder=builder,
        index_object="MATDOC",
        index_scope=f"MR_FOLLOWUP:{ORDER}:QAMB_LINKED_MATDOC:{len(docs)}_DOCS",
        snapshot_id=SNAPSHOT,
        scan_id=int(datetime.strptime(SNAPSHOT,"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()),
        page_size=PAGE_SIZE,
    )
    if not result.get("scope_complete") or result.get("scope_status_index_status")!="OK":
        raise RuntimeError(f"MATDOC QAMB-linked scope incomplete: {json.dumps(result,default=str)[:1500]}")
    qamb_rows=check["qamb_rows"]
    qamb_keys={(str(x["MBLNR"]).strip(),str(x["MJAHR"]).strip(),str(x["ZEILE"]).strip()) for x in qamb_rows}
    grouped={}
    for row in rows:
        k=(str(row.get("MBLNR") or "").strip(),str(row.get("MJAHR") or "").strip(),str(row.get("ZEILE") or "").strip())
        grouped.setdefault(k,[]).append(row)
    matched={k:v for k,v in grouped.items() if k in qamb_keys}
    unmatched=sorted(qamb_keys-set(matched))
    output={
      "order_no":ORDER,"snapshot_id":SNAPSHOT,"qamb_document_count":len(docs),
      "qamb_reference_rows":len(qamb_rows),"qamb_unique_items":len(qamb_keys),
      "matdoc_scope":result,"matdoc_rows":rows,
      "qamb_item_reconciliation":{
        "matched_unique_items":len(matched),"unmatched_unique_items":unmatched,
        "matched_record_types":{"/".join(k):sum(1 for r in v if r.get("RECORD_TYPE")=="MDOC") for k,v in matched.items()},
        "matched_item_details":[{"MBLNR":k[0],"MJAHR":k[1],"ZEILE":k[2],"rows":v} for k,v in sorted(matched.items())],
      },
      "finished_at":datetime.now(timezone.utc).isoformat(),
    }
    path=BASE/"matdoc-qamb-link-scope.json"
    path.write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps({"artifact":str(path),"status":result.get("status"),
      "scope_complete":result.get("scope_complete"),"pages":result.get("pages_fetched"),
      "rows":len(rows),"qamb_unique_items":len(qamb_keys),
      "matched_unique_items":len(matched),"unmatched_unique_items":len(unmatched)},ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()

