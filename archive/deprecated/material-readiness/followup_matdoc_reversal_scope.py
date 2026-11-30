"""Mine MATDOC reversal references to the QAMB-linked original material documents."""
from __future__ import annotations
import json,sys
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"src"))
sys.path.insert(0,str(ROOT/"scripts"/"material-readiness-mining"))
import runner
BASE=Path("/home/jason_nguyen/mes-anything/outputs/knowledge-discovery/material-readiness-live-mining/sequential/20261102T045107Z/1030901")
SNAPSHOT="20261102T045107Z"
MANDT="500"
PAGE_SIZE=1000
CURSOR=("BUDAT","MBLNR","MJAHR","ZEILE","LINE_ID","PARENT_ID","RECORD_TYPE")
FIELDS=("MANDT,MATNR,WERKS,LGORT,CHARG,BUDAT,MBLNR,MJAHR,ZEILE,LINE_ID,PARENT_ID,RECORD_TYPE,"
        "BWART,SHKZG,MENGE,STOCK_QTY,MEINS,SJAHR,SMBLN,SMBLP,XSTOR,CANCELLED,CANCELLATION_TYPE,"
        "REVERSAL_MOVEMENT,INSMK,BESTQ,SOBKZ,QINSPST,EBELN,EBELP,AUFNR,RSNUM,RSPOS")
def main():
    check=json.loads((BASE/"qamb-matdoc-live-check.json").read_text(encoding="utf-8"))
    docs=sorted({(str(x["MBLNR"]).strip(),str(x["MJAHR"]).strip()) for x in check["documents"]})
    binds={"mandt":MANDT};terms=[]
    for i,(doc,year) in enumerate(docs):
        terms.append(f"(SMBLN=:doc{i} AND SJAHR=:year{i})")
        binds[f"doc{i}"]=doc;binds[f"year{i}"]=year
    where="MANDT=:mandt AND ("+" OR ".join(terms)+")"
    schema=("SAPSR3.MATDOC DDIC verified 2026-10-29 and live query 2026-11-02: "
            "SMBLN/SJAHR reversal references and full MATDOC item identity/movement fields")
    def builder(after: tuple[Any,...] | None,size: int):
        return runner._build_lexicographic_query(source="SAPSR3.MATDOC@S4",fields=FIELDS,
            base_where=where,base_binds=binds,cursor_columns=CURSOR,after=after)
    result,rows=runner.run_indexed_scope(
        worker=runner.MinerWorker(),caller=runner._get_authenticated_tool_caller(),
        store=runner.DurablePaginationStore(runner.STORE_PATH),indexer=runner.SyncESIndexer(),
        source="SAPSR3.MATDOC@S4",base_binds=binds,columns=CURSOR,
        directions=("ASC",)*len(CURSOR),schema_id=schema,builder=builder,
        index_object="MATDOC",
        index_scope=f"MR_FOLLOWUP:1030901:QAMB_LINKED_REVERSALS:{len(docs)}_DOCS",
        snapshot_id=SNAPSHOT,
        scan_id=int(datetime.strptime(SNAPSHOT,"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()),
        page_size=PAGE_SIZE)
    if not result.get("scope_complete") or result.get("scope_status_index_status")!="OK":
        raise RuntimeError(f"reversal scope incomplete: {json.dumps(result,default=str)[:1200]}")
    path=BASE/"matdoc-qamb-reversal-scope.json"
    path.write_text(json.dumps({"order_no":"1030901","snapshot_id":SNAPSHOT,
        "original_documents":len(docs),"scope":result,"rows":rows,
        "finished_at":datetime.now(timezone.utc).isoformat()},ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps({"artifact":str(path),"status":result.get("status"),
        "complete":result.get("scope_complete"),"pages":result.get("pages_fetched"),
        "reversal_rows":len(rows),"original_docs":len(docs)},ensure_ascii=False),flush=True)
if __name__=="__main__":main()

