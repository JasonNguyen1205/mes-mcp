"""Mine only QM usage-decision customizing referenced by this order's QAVE evidence."""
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
MANDT="500"
PLANT="1020"
CATALOG="3"
GROUP="ZUDFRIWO"
SELECTIONS=("ZIQC-010","ZFSI-010")
CODES=("AUTO","AC10","RJ10")
ACTIONS=("P_EWM_A","P_EWM_R")
PAGE_SIZE=250

def run_scope(*,caller,store,worker,indexer,label,obj,fields,where,binds,cursor,schema):
    def builder(after: tuple[Any,...] | None,size: int):
        return runner._build_lexicographic_query(
            source=f"SAPSR3.{obj}@S4",fields=fields,base_where=where,
            base_binds=binds,cursor_columns=cursor,after=after)
    result,rows=runner.run_indexed_scope(
        worker=worker,caller=caller,store=store,indexer=indexer,
        source=f"SAPSR3.{obj}@S4",base_binds=binds,columns=cursor,
        directions=("ASC",)*len(cursor),schema_id=schema,builder=builder,
        index_object=obj,index_scope=f"MR_FOLLOWUP:1030901:QM_CONFIG:{label}",
        snapshot_id=SNAPSHOT,
        scan_id=int(datetime.strptime(SNAPSHOT,"%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()),
        page_size=PAGE_SIZE)
    if not result.get("scope_complete") or result.get("scope_status_index_status")!="OK":
        raise RuntimeError(f"{label} incomplete: {json.dumps(result,default=str)[:1200]}")
    print(json.dumps({"scope":label,"status":result.get("status"),"rows":len(rows),
                      "pages":result.get("pages_fetched")},ensure_ascii=False),flush=True)
    return {"rows":rows,"scope":result}

def main():
    caller=runner._get_authenticated_tool_caller()
    store=runner.DurablePaginationStore(runner.STORE_PATH)
    worker=runner.MinerWorker()
    indexer=runner.SyncESIndexer()
    out={"order_no":"1030901","snapshot_id":SNAPSHOT,"catalog_type":CATALOG,
         "plant":PLANT,"code_group":GROUP,"scopes":{}}
    selections_binds={"mandt":MANDT,"plant":PLANT,"catalog_type":CATALOG,
                      "sel0":SELECTIONS[0],"sel1":SELECTIONS[1]}
    qpac_binds={**selections_binds,"code_group":GROUP,
                "code0":CODES[0],"code1":CODES[1],"code2":CODES[2]}
    items=run_scope(caller=caller,store=store,worker=worker,indexer=indexer,
        label="QPAC_USAGE_DECISION_CODES",obj="QPAC",
        fields="MANDT,WERKS,KATALOGART,AUSWAHLMGE,CODEGRUPPE,CODE,VERSIONAM,GUELTIGAB,VERSIONCD,MASSNAHME,LTEXTMASSV,AUSWIRKUNG,LTEXTAUSWV,BEWERTUNG,FEHLKLASSE,WAEHRUNG,FKOSTEN,MUSSTEXTKZ,AENDERKZ,ERSTELLER,E_DATUM,AENDERER,A_DATUM,GELOESCHT,QKENNZAHL,FOLGEAKTI,BB_VORSCH,BB_DUNKEL,FELDNAME",
        where="MANDT=:mandt AND WERKS=:plant AND KATALOGART=:catalog_type AND CODEGRUPPE=:code_group AND AUSWAHLMGE IN (:sel0,:sel1) AND CODE IN (:code0,:code1,:code2)",
        binds=qpac_binds,cursor=("AUSWAHLMGE","CODE"),
        schema="Live DD03L verified 2026-11-02: QPAC key/decision fields including BEWERTUNG/FOLGEAKTI")
    out["scopes"]["QPAC"]={"rows":items["rows"],"scope":items["scope"]}

    headers=run_scope(caller=caller,store=store,worker=worker,indexer=indexer,
        label="QPAM_SELECTION_SET_HEADERS",obj="QPAM",
        fields="MANDT,WERKS,KATALOGART,AUSWAHLMGE,KSP01,KTX01,LTEXTV,ERSTELLER,E_DATUM,AENDERER,A_DATUM,VERWENDUNG,STATUS,DEFAULTCODEGR,DEFAULTCODE",
        where="MANDT=:mandt AND WERKS=:plant AND KATALOGART=:catalog_type AND AUSWAHLMGE IN (:sel0,:sel1)",
        binds=selections_binds,cursor=("AUSWAHLMGE",),
        schema="Live DD03L verified 2026-11-02: QPAM selection-set header/status/default-code fields")
    out["scopes"]["QPAM"]={"rows":headers["rows"],"scope":headers["scope"]}

    text_codes=run_scope(caller=caller,store=store,worker=worker,indexer=indexer,
        label="QPCT_CODE_TEXTS",obj="QPCT",
        fields="MANDT,KATALOGART,CODEGRUPPE,CODE,SPRACHE,VERSION,GUELTIGAB,KURZTEXT,LTEXTV,INAKTIV,GELOESCHT",
        where="MANDT=:mandt AND KATALOGART=:catalog_type AND CODEGRUPPE=:code_group AND CODE IN (:code0,:code1,:code2)",
        binds={"mandt":MANDT,"catalog_type":CATALOG,"code_group":GROUP,
               "code0":CODES[0],"code1":CODES[1],"code2":CODES[2]},
        cursor=("CODE","SPRACHE"),
        schema="Live DD03L verified 2026-11-02: QPCT code text/version/active fields")
    out["scopes"]["QPCT"]={"rows":text_codes["rows"],"scope":text_codes["scope"]}

    text_groups=run_scope(caller=caller,store=store,worker=worker,indexer=indexer,
        label="QPGT_CODE_GROUP_TEXT",obj="QPGT",
        fields="MANDANT,KATALOGART,CODEGRUPPE,SPRACHE,KURZTEXT,LTEXTV,INAKTIV",
        where="MANDANT=:mandt AND KATALOGART=:catalog_type AND CODEGRUPPE=:code_group",
        binds={"mandt":MANDT,"catalog_type":CATALOG,"code_group":GROUP},
        cursor=("SPRACHE",),
        schema="Live DD03L verified 2026-11-02: QPGT code-group text/active fields")
    out["scopes"]["QPGT"]={"rows":text_groups["rows"],"scope":text_groups["scope"]}

    followups=run_scope(caller=caller,store=store,worker=worker,indexer=indexer,
        label="TQ07_FOLLOWUP_ACTIONS",obj="TQ07",
        fields="MANDT,FOLGEAKTI,QFOART,FOLGEAKTI_EWM,STATUS,BASE_FOA_FOR_VH",
        where="MANDT=:mandt AND FOLGEAKTI IN (:action0,:action1)",
        binds={"mandt":MANDT,"action0":ACTIONS[0],"action1":ACTIONS[1]},
        cursor=("FOLGEAKTI",),
        schema="Live DD03L verified 2026-11-02: TQ07 follow-up action/EWM status fields")
    out["scopes"]["TQ07"]={"rows":followups["rows"],"scope":followups["scope"]}

    out["summary"]={k:{"status":v["scope"].get("status"),
        "complete":v["scope"].get("scope_complete"),"rows":len(v["rows"])}
        for k,v in out["scopes"].items()}
    out["finished_at"]=datetime.now(timezone.utc).isoformat()
    path=BASE/"qm-config-scope-mining.json"
    path.write_text(json.dumps(out,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps({"artifact":str(path),"summary":out["summary"]},ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()

