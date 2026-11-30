import asyncio,json
from datetime import datetime,timezone
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
ROOT=Path('/home/jason_nguyen/mes-mcp'); BASE=ROOT/'outputs/mes-learning'
pr=json.loads((BASE/'20261113T1505Z-material-readiness-date-scoped-pr-es.json').read_text())['open_unconverted']
po_files=['20261113T1415Z-material-readiness-po-gr-qm-es.json','20261113T1420Z-material-readiness-po-gr-qm-1020-es.json','20261113T1425Z-material-readiness-po-gr-qm-1020-es.json']
po_items={}
for fn in po_files:
 d=json.loads((BASE/fn).read_text())
 for k,v in d.get('po_items',{}).items(): po_items[k]=v
pr_keys=[{'BANFN':x['BANFN'],'BNFPO':x['BNFPO']} for x in pr]
po_keys=[{'EBELN':k.split('/')[0],'EBELP':k.split('/')[1]} for k in sorted(po_items)]
po_numbers=sorted({x['EBELN'] for x in po_keys})
OUT=BASE/'SAP_LIVE_ZP01_PO_GR_QM_EVIDENCE_2026-11-25.json'
OBJECTS={
 'EKPO':('MANDT,EBELN,EBELP,MATNR,WERKS,LGORT,MENGE,MEINS,LOEKZ,ELIKZ,RETPO,PSTYP,BANFN,BNFPO,KNTTP,INSMK','SAPSR3.EKPO@S4','EBELN','EBELP'),
 'EKET':('MANDT,EBELN,EBELP,ETENR,EINDT,MENGE,WEMNG,DABMG','SAPSR3.EKET@S4','EBELN','EBELP'),
 'EKES':('MANDT,EBELN,EBELP,ETENS,EBTYP,EINDT,MENGE,DABMG,ERDAT,EZEIT,LOEKZ,KZDIS,XBLNR,VBELN,VBELP','SAPSR3.EKES@S4','EBELN','EBELP'),
 'EKBE':('MANDT,EBELN,EBELP,ZEKKN,VGABE,GJAHR,BELNR,BUZEI,BUDAT,MENGE,SHKZG,BWART','SAPSR3.EKBE@S4','EBELN','EBELP'),
 'EKKN':('MANDT,EBELN,EBELP,ZEKKN,AUFNR,PS_PSP_PNR,KOSTL,SAKTO,MENGE,VPROZ','SAPSR3.EKKN@S4','EBELN','EBELP'),
 'MATDOC':('MANDT,MBLNR,MJAHR,ZEILE,MATNR,WERKS,LGORT,CHARG,BWART,MENGE,MEINS,BUDAT,EBELN,EBELP,SHKZG,INSMK,BESTQ,SOBKZ,CANCELLED,CANCELLATION_TYPE,REVERSAL_MOVEMENT,SMBLN,SJAHR,SMBLP,AUFNR','SAPSR3.MATDOC@S4','EBELN','EBELP'),
 'QALS':('MANDT,PRUEFLOS,MATNR,WERK,CHARG,EBELN,EBELP,HERKUNFT','SAPSR3.QALS@S4','EBELN','EBELP'),
}
async def main():
 result={'generated_at':datetime.now(timezone.utc).isoformat(),'source':'SAPSR3 via MES MCP oracle_mes_read_only_query','date_scope_for_MATDOC':['20261001','20261125'],'input_snapshot_files':po_files,'pr_candidate_count':len(pr_keys),'po_candidate_item_count':len(po_keys),'po_number_count':len(po_numbers),'evidence':{},'errors':[]}
 async with streamablehttp_client('http://127.0.0.1:8000/mcp') as (read,write,_):
  async with ClientSession(read,write) as s:
   await s.initialize()
   async def run_query(label,sql,binds,limit=500):
    try:
     x=await s.call_tool('oracle_mes_read_only_query',{'sql':sql,'binds':binds,'limit':limit,'timeout_ms':60000})
     txt='\n'.join(c.text for c in x.content if getattr(c,'text',None)); d=json.loads(txt); rows=d.get('rows') or []
     page={'label':label,'count':len(rows),'page_may_be_incomplete':d.get('page_may_be_incomplete'),'page_exhausted':d.get('page_exhausted'),'is_error':x.isError,'read_only':d.get('read_only',True)}
     entry=result['evidence'].setdefault(label.split('_chunk_')[0],{'rows':[],'pages':[],'errors':[]})
     entry['rows'].extend(rows); entry['pages'].append(page)
     if x.isError or d.get('page_may_be_incomplete') is True:
      err={'page':page,'error':d.get('error') or 'tool_error_or_page_limit'};entry['errors'].append(err);result['errors'].append(err)
     print(json.dumps(page),flush=True)
    except Exception as exc:
     err={'label':label,'error_type':type(exc).__name__,'error':str(exc)[:500]};result['errors'].append(err)
     entry=result['evidence'].setdefault(label.split('_chunk_')[0],{'rows':[],'pages':[],'errors':[]});entry['errors'].append(err);print('ERROR',json.dumps(err),flush=True)
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2))
   # Exact PR account assignments
   for start in range(0,len(pr_keys),10):
    chunk=pr_keys[start:start+10]; b={'mandt':'500'};pred=[]
    for i,k in enumerate(chunk):b[f'b{i}']=k['BANFN'];b[f'p{i}']=k['BNFPO'];pred.append(f'(BANFN=:b{i} AND BNFPO=:p{i})')
    sql='SELECT MANDT,BANFN,BNFPO,ZEBKN,AUFNR,PS_PSP_PNR,KOSTL,SAKTO FROM SAPSR3.EBKN@S4 WHERE MANDT=:mandt AND ('+' OR '.join(pred)+') ORDER BY BANFN,BNFPO,ZEBKN'
    await run_query(f'EBKN_exact_PR_chunk_{start}',sql,b,100)
   # Exact PO item evidence for each source object
   for obj,(fields,table,k1,k2) in OBJECTS.items():
    for start in range(0,len(po_keys),10):
     chunk=po_keys[start:start+10];b={'mandt':'500'};pred=[]
     for i,k in enumerate(chunk):b[f'e{i}']=k[k1];b[f'p{i}']=k[k2];pred.append(f'({k1}=:e{i} AND {k2}=:p{i})')
     sql=f'SELECT {fields} FROM {table} WHERE MANDT=:mandt AND ('+' OR '.join(pred)+')'
     if obj=='MATDOC': sql+=' AND BUDAT >= :date_from AND BUDAT <= :date_to';b.update({'date_from':'20261001','date_to':'20261125'})
     sql+=' ORDER BY '+(k1+','+k2 if obj!='MATDOC' else 'EBELN,EBELP,BUDAT,MBLNR,MJAHR,ZEILE')
     await run_query(f'{obj}_exact_PO_chunk_{start}',sql,b,500)
   # Exact PO headers
   for start in range(0,len(po_numbers),10):
    chunk=po_numbers[start:start+10];b={'mandt':'500'};ph=[]
    for i,n in enumerate(chunk):b[f'e{i}']=n;ph.append(f':e{i}')
    sql='SELECT MANDT,EBELN,BSART,BSTYP,LOEKZ,FRGKE,AEDAT,LIFNR FROM SAPSR3.EKKO@S4 WHERE MANDT=:mandt AND EBELN IN ('+', '.join(ph)+') ORDER BY EBELN'
    await run_query(f'EKKO_exact_PO_chunk_{start}',sql,b,100)
   # Quality usage decisions by exact inspection lot keys returned from live QALS
   qals=result['evidence'].get('QALS',{}).get('rows',[])
   lots=sorted({str(x['PRUEFLOS']) for x in qals if x.get('PRUEFLOS')})
   result['inspection_lot_count']=len(lots)
   for start in range(0,len(lots),10):
    chunk=lots[start:start+10];b={'mandt':'500'};ph=[]
    for i,n in enumerate(chunk):b[f'l{i}']=n;ph.append(f':l{i}')
    sql='SELECT MANDT,PRUEFLOS,VCODE,VBEWERTUNG,VDATUM,VEZEITERF FROM SAPSR3.QAVE@S4 WHERE MANDT=:mandt AND PRUEFLOS IN ('+', '.join(ph)+') ORDER BY PRUEFLOS,VDATUM'
    await run_query(f'QAVE_exact_lot_chunk_{start}',sql,b,100)
   for start in range(0,len(lots),10):
    chunk=lots[start:start+10];b={'mandt':'500'};ph=[]
    for i,n in enumerate(chunk):b[f'l{i}']=n;ph.append(f':l{i}')
    sql='SELECT MANDT,PRUEFLOS,MBLNR,MJAHR,ZEILE FROM SAPSR3.QAMB@S4 WHERE MANDT=:mandt AND PRUEFLOS IN ('+', '.join(ph)+') ORDER BY PRUEFLOS,MBLNR,MJAHR,ZEILE'
    await run_query(f'QAMB_exact_lot_chunk_{start}',sql,b,100)
 # finalize completeness
 for name,v in result['evidence'].items():
  v['row_count']=len(v['rows']);v['page_count']=len(v['pages']);v['complete']=not v['errors'] and all(p.get('page_may_be_incomplete') is not True for p in v['pages'])
 result['collection_status']='COMPLETE' if not result['errors'] and all(v['complete'] for v in result['evidence'].values()) else 'PARTIAL'
 result['finished_at']=datetime.now(timezone.utc).isoformat();OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2))
 print('FINAL',json.dumps({'status':result['collection_status'],'errors':len(result['errors']),'evidence':{k:{'rows':v['row_count'],'pages':v['page_count'],'complete':v['complete']} for k,v in result['evidence'].items()},'inspection_lots':len(lots)},ensure_ascii=False),flush=True)
asyncio.run(main())
