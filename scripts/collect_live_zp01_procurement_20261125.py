import asyncio,json
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
ROOT=Path('/home/jason_nguyen/mes-mcp')
BASE=ROOT/'outputs/mes-learning'
req=json.loads((BASE/'SAP_LIVE_ZP01_COMPONENT_REQUIREMENTS_2026-11-25.json').read_text())
pairs={(r['MATNR'],r['PLANT']) for x in req['orders'].values() for r in x['result'].get('rows',[])}
byplant=defaultdict(list)
for mat,plant in sorted(pairs): byplant[plant].append(mat)
all_mats=sorted({m for m,p in pairs})
orders=sorted(req['orders'])
OUT=BASE/'SAP_LIVE_ZP01_PROCUREMENT_EVIDENCE_2026-11-25.json'
async def main():
 result={'generated_at':datetime.now(timezone.utc).isoformat(),'source':'SAPSR3 via MES MCP oracle_mes_read_only_query','date_floor':'20261001','material_plant_pairs':len(pairs),'orders':orders,'materials':all_mats,'evidence':{},'errors':[]}
 async with streamablehttp_client('http://127.0.0.1:8000/mcp') as (read,write,_):
  async with ClientSession(read,write) as s:
   await s.initialize()
   async def query(label,sql,binds,limit=1000):
    try:
     x=await s.call_tool('oracle_mes_read_only_query',{'sql':sql,'binds':binds,'limit':limit,'timeout_ms':120000})
     txt='\n'.join(c.text for c in x.content if getattr(c,'text',None))
     d=json.loads(txt)
     page={'label':label,'count':d.get('count'),'page_may_be_incomplete':d.get('page_may_be_incomplete'),'page_exhausted':d.get('page_exhausted'),'read_only':d.get('read_only',True)}
     rows=d.get('rows') or []
     result['evidence'].setdefault(label,{'rows':[],'pages':[],'errors':[]})
     result['evidence'][label]['rows'].extend(rows); result['evidence'][label]['pages'].append(page)
     if x.isError or d.get('page_may_be_incomplete') is True:
      err={'label':label,'page':page,'error':d.get('error') or 'tool_error_or_page_limit'}; result['errors'].append(err); result['evidence'][label]['errors'].append(err)
     print(json.dumps(page),flush=True)
    except Exception as e:
     err={'label':label,'error_type':type(e).__name__,'error':str(e)[:500]}; result['errors'].append(err); result['evidence'].setdefault(label,{'rows':[],'pages':[],'errors':[]})['errors'].append(err); print('ERROR',json.dumps(err),flush=True)
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2))
   # PR items: exact materials; plant/date/deletion applied only after retrieval to avoid the known combined-predicate blind spot.
   for start in range(0,len(all_mats),10):
    chunk=all_mats[start:start+10]; b={'mandt':'500'}
    for i,m in enumerate(chunk): b[f'm{i}']=m
    ph=', '.join(f':m{i}' for i in range(len(chunk)))
    sql=f'SELECT MANDT,BANFN,BNFPO,MATNR,WERKS,LGORT,MENGE,MEINS,LFDAT,FRGKZ,LOEKZ,EBELN,EBELP,STATU,BANPR FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND MATNR IN ({ph}) ORDER BY MATNR,LFDAT DESC NULLS LAST,BANFN DESC,BNFPO DESC'
    await query(f'EBAN_material_chunk_{start}',sql,b)
   # PO items: exact material + plant scopes.
   for plant,mats in sorted(byplant.items()):
    for start in range(0,len(mats),10):
     chunk=mats[start:start+10]; b={'mandt':'500','werks':plant}
     for i,m in enumerate(chunk): b[f'm{i}']=m
     ph=', '.join(f':m{i}' for i in range(len(chunk)))
     sql=f'SELECT MANDT,EBELN,EBELP,MATNR,WERKS,LGORT,MENGE,MEINS,LOEKZ,ELIKZ,RETPO,PSTYP,BANFN,BNFPO,KNTTP,INSMK FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt AND WERKS=:werks AND MATNR IN ({ph}) ORDER BY MATNR,EBELN DESC,EBELP'
     await query(f'EKPO_{plant}_chunk_{start}',sql,b)
   # Direct PR/PO account assignments to exact orders.
   b={'mandt':'500'}
   for i,o in enumerate(orders): b[f'o{i}']=o.zfill(12)
   ph=', '.join(f':o{i}' for i in range(len(orders)))
   sql=f'SELECT MANDT,BANFN,BNFPO,ZEBKN,AUFNR,PS_PSP_PNR,KOSTL,SAKTO FROM SAPSR3.EBKN@S4 WHERE MANDT=:mandt AND AUFNR IN ({ph}) ORDER BY AUFNR,BANFN,BNFPO,ZEBKN'
   await query('EBKN_exact_order_account_assignment',sql,b)
   sql=f'SELECT MANDT,EBELN,EBELP,ZEKKN,AUFNR,PS_PSP_PNR,KOSTL,SAKTO,MENGE,VPROZ FROM SAPSR3.EKKN@S4 WHERE MANDT=:mandt AND AUFNR IN ({ph}) ORDER BY AUFNR,EBELN,EBELP,ZEKKN'
   await query('EKKN_exact_order_account_assignment',sql,b)
 # summarize counts and page integrity
 for k,v in result['evidence'].items():
  v['row_count']=len(v['rows']); v['page_count']=len(v['pages']); v['complete']=not v['errors'] and all(p.get('page_may_be_incomplete') is not True for p in v['pages'])
 result['collection_status']='COMPLETE' if all(v['complete'] for v in result['evidence'].values()) else 'PARTIAL'
 result['finished_at']=datetime.now(timezone.utc).isoformat()
 OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2))
 print('FINAL',json.dumps({k:{'rows':v['row_count'],'pages':v['page_count'],'complete':v['complete'],'errors':len(v['errors'])} for k,v in result['evidence'].items()},ensure_ascii=False),flush=True)
asyncio.run(main())
