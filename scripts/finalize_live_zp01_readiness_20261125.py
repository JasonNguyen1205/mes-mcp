import json,collections
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path('/home/jason_nguyen/mes-mcp'); O=ROOT/'outputs/mes-learning'
def load(n): return json.loads((O/n).read_text())
req=load('SAP_LIVE_ZP01_COMPONENT_REQUIREMENTS_2026-11-25.json')
stock=load('SAP_LIVE_ZP01_STOCK_EVIDENCE_2026-11-25.json')
uom=load('SAP_LIVE_ZP01_MATERIAL_UOM_2026-11-25.json')
pr_live=load('SAP_LIVE_ZP01_EBAN_EXACT_87_2026-11-25.json')
pr_diag=load('SAP_LIVE_ZP01_PR_CANDIDATE_VERIFICATION_2026-11-25.json')
po=load('SAP_LIVE_ZP01_PO_GR_QM_EVIDENCE_2026-11-25.json')
qm=load('SAP_LIVE_ZP01_QM_EVIDENCE_2026-11-25.json')
ekko=load('SAP_LIVE_ZP01_EKKO_HEADERS_EXACT_2026-11-25.json')
pr_refs=load('SAP_LIVE_ZP01_EKPO_PR_REFERENCE_RECONCILIATION_2026-11-25.json')
pv=load('SAP_LIVE_ZP01_PRODUCTION_VERSION_2026-11-25.json')
bom=load('SAP_LIVE_ZP01_BOM_STRUCTURE_2026-11-25.json')
stpo=load('SAP_LIVE_ZP01_STPO_ALL_VERSIONS_2026-11-25.json')['result']['rows']
stas=load('SAP_LIVE_ZP01_STAS_ALL_VERSIONS_2026-11-25.json')['result']['rows']
# Merge corrected QALS/QAVE/QAMB reads and complete EKKO header re-query.
ev=po['evidence']
ev['EKKO_exact_PO']={'rows':ekko['rows'],'pages':ekko['pages'],'errors':ekko['errors'],'row_count':len(ekko['rows']),'page_count':len(ekko['pages']),'complete':ekko['status']=='COMPLETE'}
for target in ('QALS_exact_PO','QAVE_exact_lot','QAMB_exact_lot','MATDOC_QAMB_exact_doc'):
 v=qm['evidence'][target]
 ev[target]={'rows':v['rows'],'pages':v['pages'],'errors':v['errors'],'row_count':len(v['rows']),'page_count':len(v['pages']),'complete':v['complete']}
po['evidence']=ev
for k,v in ev.items():
 v.setdefault('row_count',len(v['rows']));v.setdefault('page_count',len(v['pages']))
 v.setdefault('complete',not v['errors'] and all(p.get('page_may_be_incomplete') is not True for p in v['pages']))
po['collection_status']='COMPLETE' if all(v['complete'] for v in ev.values()) else 'PARTIAL'
po['qm_correction_note']='QALS/QAVE/QAMB use verified client field MANDANT, not MANDT; corrected exact-key results supersede the earlier MANDT query error.'
(O/'SAP_LIVE_ZP01_PO_GR_QM_EVIDENCE_2026-11-25.json').write_text(json.dumps(po,ensure_ascii=False,indent=2))
# Demand
resb=[]; order_summary=[]
for order,x in req['orders'].items():
 q=x['result']; rows=q.get('rows',[]);resb.extend(rows)
 order_summary.append({'order_no':order,'plant':q.get('plant'),'evidence_status':q.get('evidence_status'),'active_resb_lines':len(rows),'production_order_dates':q.get('production_order_dates')})
pairs={(r['MATNR'],r['PLANT']) for r in resb}
uom_by_mat={m:v['result']['base_uom'] for m,v in uom['results'].items()}
demand=collections.defaultdict(float); issued=collections.defaultdict(float); opened=collections.defaultdict(float)
for r in resb:
 unit=r.get('UOM') or 'NULL'; demand[unit]+=float(r.get('REQUIRED_QTY') or r.get('BDMNG') or 0); issued[unit]+=float(r.get('ISSUED_QTY') or r.get('ENMNG') or 0); opened[unit]+=float(r.get('OPEN_QTY') or 0)
# Stock exact-scope analysis
stock_summary={}
for obj,fields in {'MARC':['TRAME','UMLMC','EISBE','MINBE'],'MARD':['LABST','INSME','SPEME','UMLME','EINME','RETME'],'MCHB':['CLABS','CINSM','CSPEM','CUMLM','CEINM','CRETM'],'MSKU':['KULAB','KUINS','KUSPR'],'MSLB':['LBLAB','LBINS','LBSPR']}.items():
 v=stock['objects'][obj]; rows=v['rows']; covered={(r['MATNR'],r['WERKS']) for r in rows}; nonzero=[r for r in rows if any(float(r.get(f) or 0)!=0 for f in fields)]
 stock_summary[obj]={'row_count':len(rows),'pair_count_with_rows':len(covered),'missing_pair_rows':len(pairs-covered),'nonzero_rows':len(nonzero),'complete':v['complete'],'pages':len(v['pages']),'errors':len(v['errors']),'fields_checked':fields,'nonzero_examples':nonzero[:8]}
# PR current status
prrows=pr_live['rows']; active_pr=[r for r in prrows if str(r.get('LOEKZ') or '').strip().upper() not in ('X','L')]; deleted_pr=[r for r in prrows if str(r.get('LOEKZ') or '').strip().upper() in ('X','L')]
pr_diag_rows=[r for group in pr_diag['results'] for r in group['result'].get('rows',[])]
pr_diag_match=sum(r.get('categorization')=='MATCHED_UNDER_BROAD_FILTERS' for r in pr_diag_rows)
pr_summary={'candidate_items':len(prrows),'active_items':len(active_pr),'deleted_items':len(deleted_pr),'by_plant':{},'release_flags':dict(collections.Counter(str(r.get('FRGKZ')) for r in prrows)),'release_sequence':dict(collections.Counter(str(r.get('FRGZU')) for r in prrows)),'release_strategy':dict(collections.Counter(str(r.get('FRGST')) for r in prrows)),'status':dict(collections.Counter(str(r.get('STATU')) for r in prrows)),'knttp':dict(collections.Counter(str(r.get('KNTTP')) for r in prrows)),'pstyp':dict(collections.Counter(str(r.get('PSTYP')) for r in prrows)),'converted_to_po':sum(bool(r.get('EBELN')) for r in prrows),'ordered_qty_posted':sum(float(r.get('BSMNG') or 0) for r in prrows),'ebkn_account_assignment_rows':len(ev['EBKN_exact_PR']['rows']),'active_qty_by_uom':{},'diag_matched':pr_diag_match,'diag_filtered':len(pr_diag_rows)-pr_diag_match}
for plant in ('1020','6730'):
 pp=[r for r in prrows if r['WERKS']==plant];pr_summary['by_plant'][plant]={'rows':len(pp),'active':sum(str(r.get('LOEKZ') or '').strip().upper() not in ('X','L') for r in pp),'deleted':sum(str(r.get('LOEKZ') or '').strip().upper() in ('X','L') for r in pp)}
for unit in sorted({r.get('MEINS') for r in active_pr}): pr_summary['active_qty_by_uom'][unit]=sum(float(r.get('MENGE') or 0) for r in active_pr if r.get('MEINS')==unit)
# PO current status
ekpo=ev['EKPO_exact_PO']['rows']; ekko_rows=ekko['rows']; eket=ev['EKET_exact_PO']['rows']; ekes=ev['EKES_exact_PO']['rows']; ekbe=ev['EKBE_exact_PO']['rows']; matdoc=ev['MATDOC_exact_PO']['rows']; ekkn=ev['EKKN_exact_PO']['rows']
po_active=[r for r in ekpo if str(r.get('LOEKZ') or '').strip().upper() not in ('X','L')]; po_deleted=[r for r in ekpo if str(r.get('LOEKZ') or '').strip().upper() in ('X','L')]
po_refs={(str(r['BANFN']),str(r['BNFPO'])) for r in ekpo if r.get('BANFN') and r.get('BNFPO')}
po_pair_matches=[r for r in ekpo if (r['MATNR'],r['WERKS']) in pairs]; po_pair_nonmatches=[r for r in ekpo if (r['MATNR'],r['WERKS']) not in pairs]
po_summary={'candidate_items':len(ekpo),'material_plant_matches':len(po_pair_matches),'material_plant_nonmatches':len(po_pair_nonmatches),'active_items':len(po_active),'deleted_items':len(po_deleted),'po_headers':len(ekko_rows),'header_loekz':dict(collections.Counter(str(r.get('LOEKZ')) for r in ekko_rows)),'header_frgke':dict(collections.Counter(str(r.get('FRGKE')) for r in ekko_rows)),'item_elikz':dict(collections.Counter(str(r.get('ELIKZ')) for r in ekpo)),'item_insmk':dict(collections.Counter(str(r.get('INSMK')) for r in ekpo)),'item_pstyp':dict(collections.Counter(str(r.get('PSTYP')) for r in ekpo)),'item_knttp':dict(collections.Counter(str(r.get('KNTTP')) for r in ekpo)),'po_items_with_pr_reference':sum(bool(r.get('BANFN')) for r in ekpo),'unique_pr_references':len(po_refs),'po_items_without_pr_reference':sum(not bool(r.get('BANFN')) for r in ekpo),'pr_reference_live_rows_found':len(pr_refs['rows']),'pr_reference_live_rows_missing':len(pr_refs['missing_exact_keys']),'ekkn_account_assignment_rows':len(ekkn),'ekes_confirmation_rows':len(ekes),'eket_schedule_rows':len(eket),'ekbe_history_rows':len(ekbe),'matdoc_movement_rows':len(matdoc),'qty_by_uom':{},'schedule_menge_by_uom':{},'schedule_wemng_total':sum(float(r.get('WEMNG') or 0) for r in eket),'schedule_dabmg_total':sum(float(r.get('DABMG') or 0) for r in eket),'raw_ekes_ebtyp':dict(collections.Counter(str(r.get('EBTYP')) for r in ekes)),'raw_ekes_loekz':dict(collections.Counter(str(r.get('LOEKZ')) for r in ekes)),'raw_ekbe_vgabe':dict(collections.Counter(str(r.get('VGABE')) for r in ekbe)),'raw_ekbe_bwart':dict(collections.Counter(str(r.get('BWART')) for r in ekbe)),'raw_matdoc_bwart':dict(collections.Counter(str(r.get('BWART')) for r in matdoc)),'raw_matdoc_shkzg':dict(collections.Counter(str(r.get('SHKZG')) for r in matdoc)),'raw_matdoc_cancelled':dict(collections.Counter(str(r.get('CANCELLED')) for r in matdoc)),'raw_matdoc_cancellation_type':dict(collections.Counter(str(r.get('CANCELLATION_TYPE')) for r in matdoc))}
for unit in sorted({r.get('MEINS') for r in ekpo}): po_summary['qty_by_uom'][unit]=sum(float(r.get('MENGE') or 0) for r in ekpo if r.get('MEINS')==unit)
ekpo_uom={(r['EBELN'],r['EBELP']):r.get('MEINS') for r in ekpo}
for field,key in [('MENGE','schedule_menge_by_uom'),('WEMNG','schedule_wemng_by_uom'),('DABMG','schedule_dabmg_by_uom')]:
 totals=collections.defaultdict(float)
 for r in eket: totals[ekpo_uom.get((r['EBELN'],r['EBELP']),'UNKNOWN')]+=float(r.get(field) or 0)
 po_summary[key]=dict(totals)
snapshot_pr={(str(x['BANFN']),str(x['BNFPO'])) for x in load('20261113T1505Z-material-readiness-date-scoped-pr-es.json')['open_unconverted']}
po_summary['po_pr_refs_overlap_87_candidates']=len(po_refs & snapshot_pr);po_summary['po_pr_refs_not_in_87_candidates']=len(po_refs-snapshot_pr)
# QM
qals=ev['QALS_exact_PO']['rows']; qave=ev['QAVE_exact_lot']['rows']; qamb=ev['QAMB_exact_lot']['rows']; qambmat=ev['MATDOC_QAMB_exact_doc']['rows']
qals_lots={str(r['PRUEFLOS']) for r in qals};qave_lots={str(r['PRUEFLOS']) for r in qave}
qm_summary={'qals_lots':len(qals_lots),'qave_decisions':len(qave),'qals_without_qave':sorted(qals_lots-qave_lots),'qave_raw_vcode':dict(collections.Counter(str(r.get('VCODE')) for r in qave)),'qave_raw_vbewertung':dict(collections.Counter(str(r.get('VBEWERTUNG')) for r in qave)),'qamb_links':len(qamb),'qamb_matdoc_rows':len(qambmat)}
# UOM
uom_summary={'materials_verified':len(uom['results']),'base_uom_distribution':dict(collections.Counter(v['result']['base_uom'] for v in uom['results'].values())),'alternative_uom_distribution':dict(collections.Counter(a['MEINH'] for v in uom['results'].values() for a in v['result']['alternative_uoms'])),'ST3_material_count':sum(any(a['MEINH']=='ST3' for a in v['result']['alternative_uoms']) for v in uom['results'].values()),'ST3_raw_factors':sorted({(a['UMREZ'],a['UMREN']) for v in uom['results'].values() for a in v['result']['alternative_uoms'] if a['MEINH']=='ST3'}),'RESB_uom_mismatch_lines':sum(uom_by_mat.get(r['MATNR'])!=r.get('UOM') for r in resb),'EBAN_uom_mismatch_lines':sum(uom_by_mat.get(r['MATNR'])!=r.get('MEINS') for r in prrows),'EKPO_uom_mismatch_lines':sum(uom_by_mat.get(r['MATNR'])!=r.get('MEINS') for r in ekpo)}
# BOM validation, conservative on same-date conflicting STAS deletion flags.
stpo_by=collections.defaultdict(list); stas_by=collections.defaultdict(list)
for r in stpo: stpo_by[r['STLNR']].append(r)
for r in stas: stas_by[r['STLNR']].append(r)
unique_boms={}
for order,x in req['orders'].items():
 pvx=pv['orders'][order]['result']; item=pvx['order_items'][0]; ver=pvx['production_versions'][0]['selected_version']; start=x['result']['production_order_dates']['basic_start_date']
 bkey=next(k for k in bom['orders'] if order in k.split(',')); eb=bom['orders'][bkey]['result']['bom_evidence'][0]; ass=eb['assignment']; stlnr=ass['STLNR']; unique_boms[stlnr]={'assignment':ass,'bom_evidence':eb,'stpo_rows':stpo_by[stlnr],'stas_rows':stas_by[stlnr]}
bom_orders=[]
for order,x in req['orders'].items():
 pvx=pv['orders'][order]['result']; ver=pvx['production_versions'][0]['selected_version']; start=x['result']['production_order_dates']['basic_start_date']; bkey=next(k for k in bom['orders'] if order in k.split(',')); eb=bom['orders'][bkey]['result']['bom_evidence'][0]; ass=eb['assignment']
 mkal_ok=str(ver['ADATU'])<=start<=str(ver['BDATU']); mast_ok=(ass['MATNR']==ver['MATNR'] and ass['WERKS']==ver['WERKS'] and ass['STLAN']==ver['STLAN'] and ass['STLAL']==ver['STLAL']); header_ok=bool(eb['headers']) and all(str(h['DATUV'])<=start and str(h.get('LKENZ') or '').strip() not in ('X','L') for h in eb['headers'])
 bom_orders.append({'order_no':order,'basic_start_date':start,'fg_material':ver['MATNR'],'plant':ver['WERKS'],'verid':ver['VERID'],'mkal_interval':[ver['ADATU'],ver['BDATU']],'mkal_valid_for_order_start':mkal_ok,'bom_no':ass['STLNR'],'bom_usage':ass['STLAN'],'alternative':ass['STLAL'],'mast_matches_mkal':mast_ok,'stko_header_effective_and_not_deleted':header_ok})
bom_details=[]
for stlnr,v in unique_boms.items():
 start=max(x['basic_start_date'] for x in bom_orders if x['bom_no']==stlnr); bynode=collections.defaultdict(list)
 for r in v['stas_rows']:
  if str(r['DATUV'])<=start:bynode[r['STLKN']].append(r)
 active_nodes=[];deleted_nodes=[];ambiguous=[]
 for kn,rr in bynode.items():
  mx=max(str(r['DATUV']) for r in rr);top=[r for r in rr if str(r['DATUV'])==mx]
  states={str(r.get('LKENZ') or '') for r in top};changes={str(r.get('AENNR') or '') for r in top}
  if len(states)>1 or len(changes)>1:ambiguous.append({'STLKN':kn,'DATUV':mx,'AENNR':sorted(changes),'LKENZ':sorted(states),'STASZ':[r.get('STASZ') for r in top]})
  elif next(iter(states)) in ('X','L'):deleted_nodes.append(kn)
  else:active_nodes.append(kn)
 stpo_node=collections.defaultdict(list)
 for r in v['stpo_rows']:
  if str(r['DATUV'])<=start:stpo_node[r['STLKN']].append(r)
 selected_stpo=[]
 for kn,rr in stpo_node.items():
  mx=max(str(r['DATUV']) for r in rr);top=[r for r in rr if str(r['DATUV'])==mx];selected_stpo.extend(top)
 selected_by_node={r['STLKN']:r for r in selected_stpo if r.get('LKENZ') not in ('X','L')}
 ambiguous_keys={a['STLKN'] for a in ambiguous}
 active_items=[selected_by_node[kn] for kn in active_nodes if kn in selected_by_node and kn not in ambiguous_keys]
 missing=[kn for kn in active_nodes if kn not in selected_by_node and kn not in ambiguous_keys]
 postp=collections.Counter(str(r.get('POSTP')) for r in active_items)
 bom_details.append({'bom_no':stlnr,'material':v['assignment']['MATNR'],'plant':v['assignment']['WERKS'],'usage':v['assignment']['STLAN'],'alternative':v['assignment']['STLAL'],'order_start_date_used':start,'stko_header_rows':len(v['bom_evidence']['headers']),'stas_rows':len(v['stas_rows']),'effective_selection_nodes':len(bynode),'active_selection_nodes_unambiguous':len(active_nodes),'deleted_selection_nodes':len(deleted_nodes),'ambiguous_selection_nodes':ambiguous,'stpo_rows_all_versions':len(v['stpo_rows']),'effective_stpo_nodes':len(selected_stpo),'active_stpo_items_matched_to_active_stas':len(active_items),'active_stas_nodes_missing_stpo':missing,'raw_postp_distribution_active_items':dict(postp),'raw_idnrk_null_count':sum(r.get('IDNRK') is None for r in active_items)})
summary={'generated_at':datetime.now(timezone.utc).isoformat(),'scope':{'orders':sorted(req['orders']),'plants':['1020','6730'],'candidate_snapshot':'2026-11-13 ES, all current statuses rechecked live on 2026-11-25'},'orders':order_summary,'resb':{'active_reservation_lines':len(resb),'orders_with_active_lines':sum(x['active_resb_lines']>0 for x in order_summary),'orders_with_no_active_lines':[x['order_no'] for x in order_summary if x['active_resb_lines']==0],'unique_material_plant_pairs':len(pairs),'required_qty_by_uom':dict(demand),'issued_qty_by_uom':dict(issued),'open_qty_by_uom':dict(opened),'uom_mismatch_lines':uom_summary['RESB_uom_mismatch_lines']},'stock':stock_summary,'pr':pr_summary,'po':po_summary,'qm':qm_summary,'uom':uom_summary,'bom':{'orders':bom_orders,'unique_boms':bom_details,'mkal_valid_orders':sum(x['mkal_valid_for_order_start'] for x in bom_orders),'mast_mkal_matches':sum(x['mast_matches_mkal'] for x in bom_orders),'stko_valid_orders':sum(x['stko_header_effective_and_not_deleted'] for x in bom_orders),'unique_boms_with_ambiguous_selection_nodes':sum(bool(x['ambiguous_selection_nodes']) for x in bom_details)},'evidence_files':['SAP_LIVE_ZP01_COMPONENT_REQUIREMENTS_2026-11-25.json','SAP_LIVE_ZP01_STOCK_EVIDENCE_2026-11-25.json','SAP_LIVE_ZP01_MATERIAL_UOM_2026-11-25.json','SAP_LIVE_ZP01_EBAN_EXACT_87_2026-11-25.json','SAP_LIVE_ZP01_PR_CANDIDATE_VERIFICATION_2026-11-25.json','SAP_LIVE_ZP01_PO_GR_QM_EVIDENCE_2026-11-25.json','SAP_LIVE_ZP01_EKKO_HEADERS_EXACT_2026-11-25.json','SAP_LIVE_ZP01_EKPO_PR_REFERENCE_RECONCILIATION_2026-11-25.json','SAP_LIVE_ZP01_PRODUCTION_VERSION_2026-11-25.json','SAP_LIVE_ZP01_BOM_STRUCTURE_2026-11-25.json','SAP_LIVE_ZP01_STPO_ALL_VERSIONS_2026-11-25.json','SAP_LIVE_ZP01_STAS_ALL_VERSIONS_2026-11-25.json','SAP_LIVE_ZP01_QM_EVIDENCE_2026-11-25.json']}
summary['readiness_decision']={'status':'UNVERIFIED','release_decision':'BLOCKED_NOT_READY_FOR_RELEASE','shortage_decision':'NOT_PROVEN','reason_codes':['NO_ON_HAND_STOCK_IN_EXACT_MARD_MCHB_SCOPE','ACTIVE_PR_RELEASE_AND_ORDER_ALLOCATION_NOT_VERIFIED','PO_HEADERS_RELEASE_FIELD_BLANK_AND_NO_EKKN_ORDER_ALLOCATION','ONE_PO_REFERENCED_PR_ITEM_NOT_FOUND_IN_EBAN','ONE_BOM_SELECTION_NODE_HAS_CONFLICTING_DELETION_FLAGS','ONE_QM_INSPECTION_LOT_HAS_NO_QAVE_ROW','ONE_ORDER_HAS_NO_ACTIVE_RESB_LINES'],'why_not_shortage':'Open PO/PR candidates, purchase history, confirmations, GR/blocked/QM movements and order allocation are not fully proven as eligible supply for each exact production order. Do not convert material-only matches or raw movement codes into committed/available supply.','why_not_ready':'No eligible unrestricted stock or order-allocated released supply has been demonstrated for the exact demand scope; BOM/QM ambiguities remain.'}
outj=O/'MATERIAL_READINESS_ZP01_LIVE_VALIDATION_2026-11-25.json';outm=O/'MATERIAL_READINESS_ZP01_LIVE_VALIDATION_2026-11-25.md';outj.write_text(json.dumps(summary,ensure_ascii=False,indent=2))
L=['# Material Readiness — live SAP validation for ZP01 order cohort','',f"Generated: {summary['generated_at']}",'','## Scope and source policy','',
'- Exact ten ZP01 production orders from the approved order list, plants 1020 and 6730.',
'- Live SAP S/4 evidence was read only through MES MCP oracle_mes_read_only_query and approved fixed-purpose MES MCP SAP evidence tools. No direct Oracle, SQL*Plus, HANA client or shell DB access was used.',
'- The 2026-11-13 ES snapshot supplied candidate PR/PO keys only; all reported current flags below were rechecked against live SAP on 2026-11-25.','',
'## Production demand and order dates','',
f"- Active RESB reservation lines: {len(resb)} across {len(pairs)} material/plant pairs.",
f"- Orders with active reservation rows: {summary['resb']['orders_with_active_lines']}/10; orders with none: {summary['resb']['orders_with_no_active_lines']}.",
f"- Required quantity by source UOM: {dict(demand)}; issued quantity: {dict(issued)}; open quantity: {dict(opened)}.",
'- All 125 RESB line UOM values match MARA base UOM for the exact material.','',
'## Current stock','']
for obj,v in stock_summary.items():L.append(f"- {obj}: {v['row_count']} exact-scope rows, {v['pair_count_with_rows']} material/plant pairs with rows, {v['missing_pair_rows']} pairs with no row, {v['nonzero_rows']} rows with non-zero checked fields; query scope complete={v['complete']}.")
L+=['','No non-zero MARD/MCHB/special-stock quantity was found in the exact 103 material/plant scope. MARC planning fields are kept separate from on-hand stock. No stock is promoted to eligible supply from an empty or unrelated source.','',
'## Purchase requisitions — live revalidation of 87 ES candidates','',
f"- Exact EBAN item keys checked: {len(prrows)}; active: {len(active_pr)}; deleted: {len(deleted_pr)}; raw KNTTP={pr_summary['knttp']}; PSTYP={pr_summary['pstyp']}.",
f"- Plant breakdown: {pr_summary['by_plant']}.",
f"- Active PR quantity by UOM: {pr_summary['active_qty_by_uom']}.",
f"- Raw release flag FRGKZ: {pr_summary['release_flags']}; FRGZU: {pr_summary['release_sequence']}; FRGST: {pr_summary['release_strategy']}; STATU: {pr_summary['status']}.",
f"- EBELN populated: {pr_summary['converted_to_po']}; BSMNG total: {pr_summary['ordered_qty_posted']}; exact EBKN order-account-assignment rows: {pr_summary['ebkn_account_assignment_rows']}.",
'- 69 candidates now carry LOEKZ X; the remaining 18 are in plant 1020, have blank release fields and no PO conversion. Do not treat them as released supply.','',
'## Purchase orders, confirmations, history and goods movements','',
f"- Exact EKPO candidate items: {len(ekpo)}; material/plant matches to current demand: {po_summary['material_plant_matches']}; active by raw LOEKZ: {len(po_active)}; deleted: {len(po_deleted)}.",
f"- Exact EKKO headers: {len(ekko_rows)}/50; raw header FRGKE: {po_summary['header_frgke']}; raw header LOEKZ: {po_summary['header_loekz']}.",
f"- Raw EKPO ELIKZ: {po_summary['item_elikz']}; INSMK: {po_summary['item_insmk']}; KNTTP: {po_summary['item_knttp']}.",
f"- EKPO quantity by UOM: {po_summary['qty_by_uom']}; EKET raw MENGE/WEMNG/DABMG by PO UOM: {po_summary['schedule_menge_by_uom']} / {po_summary['schedule_wemng_by_uom']} / {po_summary['schedule_dabmg_by_uom']}.",
f"- EKES confirmations: {len(ekes)} rows, raw EBTYP={po_summary['raw_ekes_ebtyp']}, LOEKZ={po_summary['raw_ekes_loekz']}.",
f"- EKBE history: {len(ekbe)} rows, raw VGABE={po_summary['raw_ekbe_vgabe']}, BWART={po_summary['raw_ekbe_bwart']}.",
f"- MATDOC movements for exact PO items in 2026-10-01..2026-11-25: {len(matdoc)} rows, raw BWART={po_summary['raw_matdoc_bwart']}, SHKZG={po_summary['raw_matdoc_shkzg']}, CANCELLED={po_summary['raw_matdoc_cancelled']}.",
f"- 26 EKPO items reference 25 unique PR items; 31 have no PR reference. Live EBAN recheck found {len(pr_refs['rows'])}/25 exact PR references; missing keys: {pr_refs['missing_exact_keys']}.",
f"- EKKN exact order-account-assignment rows: {len(ekkn)}. No PO item was proven allocated to one of the ten production orders.",
'',
'Raw movement, confirmation, release and stock-type codes are preserved. Do not net or classify 101/107/108/109 movements, confirmations or inspection stock into eligible supply without a verified source-specific movement and QM rule.','',
'## Quality inspection evidence','',
f"- QALS inspection lots for the exact PO item set: {len(qals_lots)}.",
f"- QAVE decision rows: {len(qave)}; raw VCODE={qm_summary['qave_raw_vcode']}; raw VBEWERTUNG={qm_summary['qave_raw_vbewertung']}.",
f"- QALS lots with no QAVE row: {qm_summary['qals_without_qave']}.",
f"- QAMB links: {len(qamb)}; exact QAMB material-document rows: {len(qambmat)}.",
'- Raw QAVE codes are not mapped to unrestricted/blocked/accepted/rejected disposition in this report.','',
'## UOM validation','',
f"- MARA base UOM verified for {len(uom['results'])}/100 materials: {uom_summary['base_uom_distribution']}.",
f"- MARM alternatives: {uom_summary['alternative_uom_distribution']}; 13 materials have raw ST3 factor {uom_summary['ST3_raw_factors']}.",
f"- UOM mismatch lines: RESB={uom_summary['RESB_uom_mismatch_lines']}, EBAN={uom_summary['EBAN_uom_mismatch_lines']}, EKPO={uom_summary['EKPO_uom_mismatch_lines']}.",
'- No unit conversion is performed; raw factors are retained.','',
'## Production version and BOM effectivity','',
f"- AFPO/MKAL production-version evidence: {len(bom_orders)} orders; MKAL interval valid for all basic start dates: {summary['bom']['mkal_valid_orders']}/10; MAST/MKAL usage/alternative match: {summary['bom']['mast_mkal_matches']}/10; STKO header effective and not deleted: {summary['bom']['stko_valid_orders']}/10.",
f"- Unique BOMs: {len(bom_details)}; raw STAS records: {len(stas)}; raw STPO records: {len(stpo)}.",
f"- BOMs with an unresolved same-date/same-change-number STAS deletion conflict: {summary['bom']['unique_boms_with_ambiguous_selection_nodes']}.",
'- One-level BOM evidence is preserved per exact production version and alternative. No recursive phantom/subassembly explosion or full engineering-change master semantic validation is claimed.','',
'## Decision and explicit blockers','',
'**Material Readiness status: UNVERIFIED**','',
'- Not READY_FOR_RELEASE: exact on-hand stock scope is zero; current PR release/allocation is not established; PO header release fields are blank and no EKKN order assignment was found; QM and one BOM-selection ambiguity remain.',
'- Not SHORTAGE: material-only PR/PO matches and raw GR/QM movements are not proven eligible or allocated supply. The evidence does not support a complete eligible-supply calculation.',
'- One order has no active RESB rows in the live scope; confirm whether reservations are intentionally absent or still pending.',
'- One of 25 PR references from EKPO was not found in exact EBAN scope.',
'- One QALS inspection lot has no QAVE row.',
'- One STAS node for BOM 00007350 has same DATUV/AENNR but conflicting LKENZ values; requires SAP functional confirmation before component inclusion/exclusion.',
'- Release-field semantics, stock-type/QM disposition mapping, and order-level supply allocation remain explicit external dependencies.','',
'## Evidence artifacts','']
for f in summary['evidence_files']:L.append(f'- outputs/mes-learning/{f}')
L += ['- outputs/mes-learning/MATERIAL_READINESS_ZP01_LIVE_VALIDATION_2026-11-25.json','- outputs/mes-learning/MATERIAL_READINESS_ZP01_LIVE_VALIDATION_2026-11-25.md','']
outm.write_text('\n'.join(L))
print(json.dumps({'report_json':str(outj),'report_md':str(outm),'resb':summary['resb'],'pr':pr_summary,'po':po_summary,'qm':qm_summary,'uom':uom_summary,'bom':{'orders':len(bom_orders),'unique_boms':len(bom_details),'mkal_valid':summary['bom']['mkal_valid_orders'],'mast_match':summary['bom']['mast_mkal_matches'],'stko':summary['bom']['stko_valid_orders'],'ambiguous_boms':summary['bom']['unique_boms_with_ambiguous_selection_nodes']},'readiness':summary['readiness_decision']},ensure_ascii=False,indent=2))
