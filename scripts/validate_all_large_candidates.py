from __future__ import annotations
import json,time
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
load_dotenv("/home/jason_nguyen/mes-mcp/.env")
from mes_mcp.connectors.oracle_mes import get_pool
ROOT=Path("/home/jason_nguyen/mes-mcp/rag/mes")
inv={}
for owner,fn in [("TRACE","trace_inventory_2026-10-03.json"),("LINECONTROL","linecontrol_inventory_2026-10-03.json")]:
    data=json.loads((ROOT/fn).read_text())
    for o in data["objects"]:inv[(owner,o["OBJECT_NAME"])]=o
pairs=set()
for owner,fn in [("TRACE","trace_relationship_candidates_2026-10-03.json"),("LINECONTROL","linecontrol_relationship_candidates_2026-10-03.json")]:
    for z in json.loads((ROOT/fn).read_text())["candidates"]:
        pairs.add((owner,z["table_a"],z["table_b"],z["column"]))
todo=[]
endpoints=set()
for owner,a,b,col in sorted(pairs):
    oa,ob=inv.get((owner,a)),inv.get((owner,b))
    if not oa or not ob:continue
    ra=(oa.get("table_stats") or {}).get("NUM_ROWS") or 0
    rb=(ob.get("table_stats") or {}).get("NUM_ROWS") or 0
    if ra>10000 or rb>10000:
        todo.append((owner,a,b,col,ra,rb))
        endpoints|={(owner,a,col),(owner,b,col)}
def qi(s):return '"'+s.replace('"','""')+'"'
def value_expr(col,typ):
    c=qi(col);t=typ.upper()
    if t=="DATE":return f"TO_CHAR({c}, 'YYYYMMDDHH24MISS')"
    if t.startswith("TIMESTAMP"):return f"TO_CHAR({c}, 'YYYYMMDDHH24MISSFF6')"
    if t in ("NUMBER","FLOAT","BINARY_FLOAT","BINARY_DOUBLE"):return f"TO_CHAR({c}, 'TM9', 'NLS_NUMERIC_CHARACTERS=''.,''')"
    return f"TO_CHAR({c})"
cache={};errors=[];start=time.time()
with get_pool().acquire() as conn:
    conn.call_timeout=15000
    with conn.cursor() as cur:
        cur.arraysize=2000
        for i,(owner,table,col) in enumerate(sorted(endpoints),1):
            o=inv[(owner,table)]
            cm=next((c for c in o.get("columns",[]) if c["COLUMN_NAME"]==col),None)
            if not cm:
                errors.append({"owner":owner,"table":table,"column":col,"error":"column_missing"})
                continue
            rows=(o.get("table_stats") or {}).get("NUM_ROWS") or 0
            ve=value_expr(col,cm["DATA_TYPE"])
            if rows<=10000:
                sql=f"SELECT DISTINCT RAWTOHEX(STANDARD_HASH({ve},'SHA256')) FROM {qi(owner)}.{qi(table)} WHERE {qi(col)} IS NOT NULL"
                method="full_distinct_small"
            else:
                sql=f"SELECT RAWTOHEX(STANDARD_HASH({ve},'SHA256')) FROM {qi(owner)}.{qi(table)} SAMPLE (1) SEED (20261003) WHERE {qi(col)} IS NOT NULL AND ROWNUM<=1000"
                method="1pct_sample_capped_1000_rows"
            try:
                cur.execute(sql);vals=set()
                while True:
                    batch=cur.fetchmany(5000)
                    if not batch:break
                    vals.update(str(row[0]) for row in batch if row[0] is not None)
                cache[(owner,table,col)]=vals
            except Exception as e:
                errors.append({"owner":owner,"table":table,"column":col,"error":str(e)[:250]})
            if i%100==0:print(f"ENDPOINTS {i}/{len(endpoints)} cached={len(cache)} errors={len(errors)} elapsed={time.time()-start:.1f}s",flush=True)
results=[];cats=Counter();missing=0
for owner,a,b,col,ra,rb in todo:
    sa=cache.get((owner,a,col));sb=cache.get((owner,b,col))
    if sa is None or sb is None:
        status="endpoint_error";na=len(sa) if sa is not None else None;nb=len(sb) if sb is not None else None;ov=None;missing+=1
    else:
        na,nb=len(sa),len(sb);ov=len(sa&sb)
        if not na and not nb:status="both_empty_sample"
        elif not na or not nb:status="one_empty_sample"
        elif ov==0:status="zero_overlap_sample"
        elif ov/na>=.9 and ov/nb>=.9:status="high_bidirectional_sample_overlap"
        else:status="positive_overlap_sample"
    cats[status]+=1
    results.append({"owner":owner,"table_a":a,"table_b":b,"column":col,"rows_est_a":ra,"rows_est_b":rb,"sample_method_a":"full_distinct_small" if ra<=10000 else "1pct_sample_capped_1000_rows","sample_method_b":"full_distinct_small" if rb<=10000 else "1pct_sample_capped_1000_rows","sample_distinct_a":na,"sample_distinct_b":nb,"sample_overlap":ov,"sample_ratio_a":round(ov/na,6) if ov is not None and na else None,"sample_ratio_b":round(ov/nb,6) if ov is not None and nb else None,"status":status})
out={"generated_on":"2026-10-03","scope":"Every unique metadata candidate pair with at least one endpoint table estimated above 10,000 rows; this complements the full-table small-pair validation.","method":"Cache one set per endpoint. Small endpoints use complete distinct values hashed in Oracle; large endpoints use SHA-256 hashes of a 1% Oracle row sample capped at 1,000 non-null rows. Only counts/overlaps persisted; no raw values or hashes persisted.","limits":["Large-table samples use Oracle SAMPLE(1) capped at 1,000 non-null rows; they are bounded and not guaranteed representative. Zero overlap is not proof of no relationship.","NUM_ROWS is dictionary statistics and may be stale.","Hash equality is used as practical exact comparison; SHA-256 collision risk is negligible.","Value overlap is candidate evidence, not proof of business meaning or key cardinality."],"summary":{"candidate_pairs":len(todo),"unique_endpoints":len(endpoints),"cached_endpoints":len(cache),"endpoint_errors":len(errors),"pair_errors":missing,"categories":dict(cats),"elapsed_seconds":round(time.time()-start,1)},"endpoint_errors":errors,"results":results}
p=ROOT/"trace_all_large_metadata_candidate_sample_validation_2026-10-03.json";p.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
print("COMPLETE",json.dumps(out["summary"],ensure_ascii=False),flush=True);print("OUTPUT",p,p.stat().st_size,flush=True)
