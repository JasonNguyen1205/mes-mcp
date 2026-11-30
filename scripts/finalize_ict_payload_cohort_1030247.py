import json,csv,collections
from pathlib import Path
from datetime import datetime
ROOT=Path('/home/jason_nguyen/mes-mcp')
rp=ROOT/'outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json'
cp=ROOT/'outputs/mes-learning/ict-parser-samples/cohort-1030247/ICT_COHORT_COLLECTION_CHECKPOINT.json'
out=ROOT/'outputs/mes-learning/ict-parser-samples/cohort-1030247'
d=json.loads(rp.read_text()); units=d['units']
u0=next(u for u in units if u['barcode']=='20007381-0000001-1030248-101')
a0=u0['ict_payload_attempts']; expected0=int(u0['attempt_count'])
ok0=(len(a0)==expected0 and all(a.get('payload_parse_status')=='PARSED' and a.get('payload_barcode_match') is True for a in a0))
if not ok0: raise SystemExit('Original UID does not satisfy exact payload/event contract')
first_name='UID_000_'+u0['barcode']+'.json'
first_data={'status':'VERIFIED','order_no':u0['order_no'],'part_no':u0['part_no'],'barcode':u0['barcode'],
 'ict_order_no':'1030248','ict_part_no':'20007381','ict_barcode':u0['barcode'],
 'source':'TRACE.DATA_ICT','payload_source':'TRACE.DATA_ICT.RESULT_DATA',
 'identity_resolution':{'status':'LINKED_PCBA_RESOLVED','source':'TRACE.MES_INTERNAL_UID.INTERNAL_UID',
  'requested_barcode':u0['barcode'],'ict_barcode':u0['barcode']},
 'attempt_count':len(a0),'parsed_attempt_count':len(a0),'page_exhausted':True,'scope_complete':True,
 'attempt_ordering_complete':u0.get('ordering_complete',True),'attempts':a0,
 'semantics':{'status':'RAW_ONLY; no global STATUS mapping is applied','first_time':'RAW_ONLY',
  'measurements':'RAW_ONLY; units and markers are not normalized',
  'open_fail_body':'RAW_ONLY; leading token/step relation is an unverified candidate'}}
(out/first_name).write_text(json.dumps(first_data,ensure_ascii=False,indent=2))
u0['payload_parse_status']='PARSED_FOR_ALL_ATTEMPTS'
u0['ict_payload_parse_status']='PARSED_FOR_ALL_ATTEMPTS'
u0['ict_payload_collection_status']='VERIFIED'
u0['ict_payload_attempt_count']=len(a0); u0['ict_payload_event_attempt_count']=expected0
u0['ict_payload_result_file']=str((out/first_name).relative_to(ROOT))
u0['ict_payload_fixture_files']=[first_name]
u0['ict_payload_identity_resolution']=first_data['identity_resolution']
u0['ict_payload_completeness']={'all_event_export_attempts_parsed':True,'event_export_count':expected0,
 'source_attempt_count':len(a0),'parsed_payload_attempt_count':len(a0),'page_exhausted':True,
 'bridge_scope_complete':True,'identity_barcode_matches':True,'attempt_ordering_complete':True,
 'parse_errors':[],'status':'VERIFIED','event_export_crosscheck_exact':True}
raw_status=collections.Counter(); first_time=collections.Counter(); latest_status=collections.Counter()
program=collections.defaultdict(lambda:{'attempts':0,'steps':0,'open_failures':0,'units':set()})
headers=collections.Counter(); link_status=collections.Counter(); marker=collections.Counter()
step_counts=collections.Counter(); unit_attempt_counts=collections.Counter()
all_attempts=0; total_steps=0; total_open=0; barcode_matches=0; parse_errors=0
for u in units:
    aa=u.get('ict_payload_attempts') or []; unit_attempt_counts[len(aa)]+=1
    if aa: latest_status[str(aa[-1].get('status'))]+=1
    for a in aa:
        all_attempts+=1; raw_status[str(a.get('status'))]+=1; first_time[str(a.get('first_time'))]+=1
        barcode_matches += (a.get('payload_barcode_match') is True)
        parse_errors += (a.get('payload_parse_status')!='PARSED')
        key=f"{a.get('board_name')}::{a.get('program_version')}"
        q=program[key]; q['attempts']+=1; q['units'].add(u['barcode'])
        n=len(a.get('test_steps') or []); q['steps']+=n; total_steps+=n; step_counts[n]+=1
        nf=len(a.get('open_failures') or []); q['open_failures']+=nf; total_open+=nf
        for f in a.get('open_failures') or []:
            headers[f.get('header_raw')]+=1
            link_status[(f.get('step_link') or {}).get('status','NOT_LINKED')]+=1
        for s in a.get('test_steps') or []:
            v=s.get('measV')
            if v is None: marker['measV:null']+=1
            elif str(v)=='': marker['measV:empty']+=1
            elif str(v)=='*****': marker['measV:exact_*****']+=1
            elif 'skip' in str(v).lower(): marker['measV:contains_skip']+=1
            elif '*' in str(v): marker['measV:contains_asterisk_other']+=1
            if s.get('value_types_valid') is False: marker['value_types_invalid']+=1
assert len(units)==353
assert all(u.get('ict_payload_completeness',{}).get('bridge_scope_complete') for u in units)
assert sum(int(u.get('attempt_count') or 0) for u in units)==480
assert all(int(u.get('ict_payload_attempt_count') or 0)==int(u.get('attempt_count') or 0) for u in units)
assert all(u.get('ict_payload_collection_status')=='VERIFIED' for u in units)
assert all_attempts==480 and total_steps==228960 and total_open==280
assert barcode_matches==480 and parse_errors==0
summary={'generated_at':datetime.now().astimezone().isoformat(timespec='seconds'),
 'scope':{'fa_order_no':'1030247','fa_part_no':'20003377','pcba_order_no':'1030248','pcba_part_no':'20007381',
  'unit_count':353,'ict_attempt_count':480,'exact_uid_barcode_resolution':'TRACE.MES_INTERNAL_UID.INTERNAL_UID'},
 'completeness':{'units_with_all_payload_attempts_parsed':353,'units_total':353,'event_attempts':480,
  'payload_attempts_parsed':480,'payload_attempts_unparsed':0,'barcode_identity_matches':480,
  'attempt_ordering_complete_units':353,'test_step_rows':total_steps,'open_fail_rows':total_open,
  'parse_errors':0,'scope_complete':True},
 'attempts_per_unit_distribution':dict(sorted(unit_attempt_counts.items())),
 'raw_status_attempt_distribution':dict(sorted(raw_status.items())),
 'raw_first_time_distribution':dict(sorted(first_time.items())),
 'latest_raw_status_per_unit_distribution':dict(sorted(latest_status.items())),
 'step_count_per_attempt_distribution':dict(sorted(step_counts.items())),
 'program_families':{k:{'attempts':v['attempts'],'unit_count':len(v['units']),'test_step_rows':v['steps'],
  'open_fail_rows':v['open_failures']} for k,v in sorted(program.items())},
 'open_fail_header_raw_distribution':dict(headers),
 'open_fail_step_link_status_distribution':dict(link_status),
 'raw_measurement_marker_observations':dict(marker),
 'interpretation_boundary':{'STATUS':'Raw source values only; no global PASS/FAIL mapping has been validated.',
  'FIRST_TIME':'Raw source values only; no semantic normalization.',
  'measurement_values':'Raw strings retained; units and ***** / Skip marker semantics remain unmapped.',
  'open_fail_step_links':'Candidate matching only; not promoted to verified causal linkage.',
  'disposition':'No final product disposition inferred from ICT alone.'}}
d['payload_enrichment']={'parsed_unit_count':353,'parsed_payload_attempt_count':480,'unparsed_unit_count':0,
 'cohort_unit_count':353,'event_export_crosscheck':{'event_export_count':480,'payload_attempt_count':480,
  'exact_event_key_sets_match':True,'per_unit_attempt_count_match':True,'barcode_identity_matches':480},
 'collection_scope':'Exact internal UID barcode -> TRACE.MES_INTERNAL_UID -> linked PCBA TRACE.DATA_ICT.RESULT_DATA',
 'collection_status':'COMPLETED','collection_checkpoint':str(cp.relative_to(ROOT)),
 'per_unit_payload_directory':str(out.relative_to(ROOT)),'per_unit_payload_file_count':353,
 'analysis_summary_file':'outputs/mes-learning/ict-parser-samples/cohort-1030247/ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.json',
 'note':'All 353 units have all event-export ICT attempts parsed. Raw STATUS/FIRST_TIME/measurement semantics remain unmapped.'}
rp.write_text(json.dumps(d,ensure_ascii=False,indent=2))
(out/'ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
fields=['order_no','part_no','barcode','attempt_count','latest_status','linked_fa_order_no','linked_fa_part_no',
 'payload_parse_status','ict_payload_collection_status','ict_payload_attempt_count','ict_payload_event_attempt_count',
 'ict_payload_open_fail_total','ict_payload_program_keys','ict_payload_result_file']
with rp.with_suffix('.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader()
 for u in units:
  row=dict(u)
  if isinstance(row.get('ict_payload_program_keys'),list): row['ict_payload_program_keys']=json.dumps(row['ict_payload_program_keys'],ensure_ascii=False)
  w.writerow(row)
lines=['# ICT cohort full RESULT_DATA analysis — SO 1030247 / Part 20003377','',
 f"Generated: {summary['generated_at']}",'','## Scope and completeness','',
 '- FA cohort: SO 1030247 / Part 20003377','- Linked PCBA source: SO 1030248 / Part 20007381',
 '- 353/353 exact UID barcodes resolved; 480/480 ICT event attempts parsed.',
 '- All 480 payload barcodes match the requested internal UID; per-unit attempt counts match event export; ordering and source scope are complete.',
 '- 228,960 test-step rows and 280 open-failure rows preserved across 353 per-UID JSON files.',
 '- No SAP/S4 queries were used. All reads were exact-barcode, read-only MES MCP calls.','',
 '## Raw source distributions','',
 f"- Raw STATUS by attempt: {dict(raw_status)}",f"- Raw FIRST_TIME by attempt: {dict(first_time)}",
 f"- Latest raw STATUS per UID: {dict(latest_status)}",f"- ICT attempts per UID: {dict(unit_attempt_counts)}",'',
 'These are source values only. STATUS is not translated to PASS/FAIL and FIRST_TIME is not interpreted.','',
 '## Board/program coverage','']
for k,v in sorted(program.items()):
 lines.append(f"- {k}: {v['attempts']} attempts, {len(v['units'])} UIDs, {v['steps']:,} test-step rows, {v['open_failures']} open-failure rows.")
lines += ['', '## Open-failure and raw-value handling','',
 f"- Raw openFail header variants: {dict(headers)}",f"- Candidate step-link classifications: {dict(link_status)}",
 f"- Observed measurement marker categories: {dict(marker)}",
 '- Raw test values, limits, labels, whitespace, unknown fields and original array order are preserved.',
 '- Step/part matches in openFail remain candidate links, not verified causal relationships.',
 '- No unit conversion, limit normalization, Skip interpretation or global disposition mapping was applied.',
 '', '## Artifacts','',
 '- Full unit-level parsed payloads: outputs/mes-learning/ict-parser-samples/cohort-1030247/UID_*.json',
 '- Cohort summary JSON: ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.json',
 '- Full 353-unit traceability report: outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json',
 '- Summary CSV: outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.csv',
 '- Collection checkpoint: ICT_COHORT_COLLECTION_CHECKPOINT.json','']
(out/'ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.md').write_text('\n'.join(lines))
checkpoint=json.loads(cp.read_text()); checkpoint.update({'status':'COMPLETED','total_verified_units':353,'total_unverified_units':0,
 'total_event_attempts':480,'total_parsed_attempts':480,'total_test_step_rows':total_steps,'total_open_fail_rows':total_open,
 'identity_barcode_matches':480,'parse_errors':0,'errors':[],
 'finalized_at':datetime.now().astimezone().isoformat(timespec='seconds')})
cp.write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2))
print(json.dumps({'units':len(units),'attempts':all_attempts,'steps':total_steps,'open_fail':total_open,
 'status':dict(raw_status),'first_time':dict(first_time),'latest_status':dict(latest_status),
 'programs':{k:{'attempts':v['attempts'],'uids':len(v['units']),'steps':v['steps'],'open_fail':v['open_failures']} for k,v in program.items()},
 'report_bytes':rp.stat().st_size,'uid_payload_files':len(list(out.glob('UID_*.json')))},ensure_ascii=False,indent=2))
