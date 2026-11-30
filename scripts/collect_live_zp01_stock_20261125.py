import asyncio, json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT=Path('/home/jason_nguyen/mes-mcp')
BASE=ROOT/'outputs/mes-learning'
REQ=json.loads((BASE/'SAP_LIVE_ZP01_COMPONENT_REQUIREMENTS_2026-11-25.json').read_text())
pairs=set()
for v in REQ['orders'].values():
    for row in v['result'].get('rows',[]):
        pairs.add((row['MATNR'],row['PLANT']))
by_plant=defaultdict(list)
for mat,plant in sorted(pairs):
    by_plant[plant].append(mat)
out=BASE/'SAP_LIVE_ZP01_STOCK_EVIDENCE_2026-11-25.json'
objects={
 'MARC':('SELECT MATNR, WERKS, TRAME, UMLMC, DISMM, BESKZ, SOBSL, XCHPF, EISBE, MINBE, PLIFZ, DISPO, FEVOR, QMATV, INSMK, MMSTA, LVORM FROM SAPSR3.MARC@S4 WHERE MANDT=:mandt AND WERKS=:werks AND MATNR IN ({inlist}) ORDER BY MATNR',
         ['MATNR','WERKS']),
 'MARD':('SELECT MATNR, WERKS, LGORT, LABST, INSME, SPEME, UMLME, EINME, RETME, LVORM FROM SAPSR3.MARD@S4 WHERE MANDT=:mandt AND WERKS=:werks AND MATNR IN ({inlist}) ORDER BY MATNR, LGORT',
         ['MATNR','WERKS','LGORT']),
 'MCHB':('SELECT MATNR, WERKS, LGORT, CHARG, CLABS, CINSM, CSPEM, CUMLM, CEINM, CRETM, LVORM FROM SAPSR3.MCHB@S4 WHERE MANDT=:mandt AND WERKS=:werks AND MATNR IN ({inlist}) ORDER BY MATNR, LGORT, CHARG',
         ['MATNR','WERKS','LGORT','CHARG']),
 'MSKU':('SELECT MATNR, WERKS, KUNNR, CHARG, SOBKZ, KULAB, KUINS, KUSPR FROM SAPSR3.MSKU@S4 WHERE MANDT=:mandt AND WERKS=:werks AND MATNR IN ({inlist}) ORDER BY MATNR, KUNNR, CHARG',
         ['MATNR','WERKS','KUNNR','CHARG']),
 'MSLB':('SELECT MATNR, WERKS, LIFNR, CHARG, SOBKZ, LBLAB, LBINS, LBSPR FROM SAPSR3.MSLB@S4 WHERE MANDT=:mandt AND WERKS=:werks AND MATNR IN ({inlist}) ORDER BY MATNR, LIFNR, CHARG',
         ['MATNR','WERKS','LIFNR','CHARG']),
}
async def main():
    result={'generated_at':datetime.now(timezone.utc).isoformat(),'source':'SAPSR3 via MES MCP oracle_mes_read_only_query','material_plant_pairs':len(pairs),'by_plant':{},'objects':{},'errors':[]}
    async with streamablehttp_client('http://127.0.0.1:8000/mcp') as (read,write,_):
      async with ClientSession(read,write) as session:
        await session.initialize()
        for plant,materials in sorted(by_plant.items()):
          result['by_plant'][plant]={'materials':len(materials)}
          for obj,(template,order) in objects.items():
            result['objects'].setdefault(obj,{'rows':[],'pages':[],'errors':[]})
            for start in range(0,len(materials),20):
              chunk=materials[start:start+20]
              binds={'mandt':'500','werks':plant}
              placeholders=[]
              for i,mat in enumerate(chunk):
                key=f'm{i}'; placeholders.append(':'+key); binds[key]=mat
              sql=template.format(inlist=', '.join(placeholders))
              try:
                call=await session.call_tool('oracle_mes_read_only_query',{'sql':sql,'binds':binds,'limit':1000,'timeout_ms':120000})
                text='\n'.join(c.text for c in call.content if getattr(c,'text',None))
                data=json.loads(text)
                page={'object':obj,'plant':plant,'chunk_start':start,'chunk_size':len(chunk),
                      'count':data.get('count'),'status':data.get('status'),
                      'page_may_be_incomplete':data.get('page_may_be_incomplete'),
                      'page_exhausted':data.get('page_exhausted'),
                      'read_only':data.get('read_only',True)}
                result['objects'][obj]['pages'].append(page)
                rows=data.get('rows') or []
                result['objects'][obj]['rows'].extend(rows)
                if call.isError or data.get('page_may_be_incomplete') is True:
                    err={'page':page,'error':data.get('error') or 'tool_error_or_page_limit'}
                    result['objects'][obj]['errors'].append(err); result['errors'].append(err)
                print(json.dumps({'object':obj,'plant':plant,'chunk_start':start,'count':len(rows),'page_incomplete':data.get('page_may_be_incomplete')},ensure_ascii=False),flush=True)
              except Exception as exc:
                err={'object':obj,'plant':plant,'chunk_start':start,'error_type':type(exc).__name__,'error':str(exc)[:400]}
                result['objects'][obj]['errors'].append(err); result['errors'].append(err)
                print('ERROR',json.dumps(err),flush=True)
              out.write_text(json.dumps(result,ensure_ascii=False,indent=2))
              await asyncio.sleep(0.15)
    for obj,v in result['objects'].items():
      v['row_count']=len(v['rows']); v['page_count']=len(v['pages'])
      v['complete']=not v['errors'] and all(p.get('page_may_be_incomplete') is not True for p in v['pages'])
    result['collection_status']='COMPLETE' if all(v['complete'] for v in result['objects'].values()) else 'PARTIAL'
    result['finished_at']=datetime.now(timezone.utc).isoformat()
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print('FINAL',json.dumps({k:{'rows':v['row_count'],'pages':v['page_count'],'complete':v['complete'],'errors':len(v['errors'])} for k,v in result['objects'].items()},ensure_ascii=False),flush=True)
asyncio.run(main())
