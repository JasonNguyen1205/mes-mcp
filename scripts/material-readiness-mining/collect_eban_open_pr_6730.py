import asyncio, json, time
from datetime import datetime, timezone
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

REPORT=Path("/home/jason_nguyen/mes-mcp/outputs/mes-learning/20261030T-zp01-production-query-outside-cline.json")
PAGE_SIZE=1000
TIMEOUT_MS=300000

async def unpack(result):
    data=getattr(result,"structuredContent",None)
    if data is not None: return data
    for item in getattr(result,"content",[]) or []:
        if getattr(item,"type",None)=="text":
            try: return json.loads(item.text)
            except Exception: pass
    return {}

async def main():
    base=json.loads(REPORT.read_text())
    rows=base["resb_query"]["result"]["structuredContent"]["rows"]
    mats=sorted({r["MATNR"] for r in rows if r["WERKS"]=="6730" and r.get("XLOEK") in (None,""," ") and r.get("KZEAR")!="X" and float(r.get("BDMNG") or 0)-float(r.get("ENMNG") or 0)>0})
    binds={"mandt":"500","plant":"6730"}
    ph=[]
    for i,m in enumerate(mats,1):
        k=f"m{i}"; ph.append(":"+k); binds[k]=m
    sql=("SELECT MANDT,BANFN,BNFPO,BSART,BSTYP,LOEKZ,STATU,FRGKZ,FRGZU,FRGST,MATNR,WERKS,LGORT,MENGE,MEINS,BADAT,LFDAT,FRGDT,WEBAZ,WEPOS,WEUNB,REPOS,LIFNR,FLIEF,EBELN,EBELP,BSMNG,EBAKZ,RESWK,SOBKZ,PLIFZ,DISPO,ERDAT,AFNAM "
         "FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND WERKS=:plant AND MATNR IN ("+",".join(ph)+") "
         "AND NVL(LOEKZ,' ')=' ' AND NVL(EBAKZ,' ')=' ' AND MENGE>NVL(BSMNG,0) ORDER BY BANFN,BNFPO")
    async with streamablehttp_client("http://127.0.0.1:8000/mcp") as (rd,wr,_):
      async with ClientSession(rd,wr) as s:
        await s.initialize()
        started=await asyncio.wait_for(s.call_tool("sap_query_job_start",{"sql":sql,"binds":binds,"limit":PAGE_SIZE,"timeout_ms":TIMEOUT_MS}),timeout=30)
        start=await unpack(started)
        job_id=start.get("job_id")
        if not job_id: raise RuntimeError(f"no job id: {start}")
        print("JOB_STARTED",job_id,"materials",len(mats),flush=True)
        deadline=time.monotonic()+300
        status={}
        while time.monotonic()<deadline:
          r=await asyncio.wait_for(s.call_tool("sap_query_job_status",{"job_id":job_id}),timeout=20)
          status=await unpack(r)
          print("JOB_STATUS",job_id,status.get("status"),flush=True)
          if status.get("status") in {"COMPLETED","COMPLETED_WITH_GAPS","FAILED","CANCELLED","TIMED_OUT"}: break
          await asyncio.sleep(3)
        result=None
        if status.get("status") in {"COMPLETED","COMPLETED_WITH_GAPS"}:
          r=await asyncio.wait_for(s.call_tool("sap_query_job_result",{"job_id":job_id}),timeout=30)
          result=await unpack(r)
        out={"captured_at_utc":datetime.now(timezone.utc).isoformat(),"job_id":job_id,"status":status,"sql":sql,"binds":binds,"result":result}
        base.setdefault("open_pr_po_jobs",{}).setdefault("queries",{}).setdefault("eban",{})["6730"] = out
        base["open_pr_po_jobs"]["updated_at_utc"]=datetime.now(timezone.utc).isoformat()
        REPORT.write_text(json.dumps(base,ensure_ascii=False,indent=2,default=str))
        print("RESULT",json.dumps(out,ensure_ascii=False,default=str)[:10000],flush=True)
asyncio.run(main())
