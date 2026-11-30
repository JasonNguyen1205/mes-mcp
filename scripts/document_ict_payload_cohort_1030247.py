import json,collections
from pathlib import Path
root=Path('/home/jason_nguyen/mes-mcp')
out=root/'outputs/mes-learning/ict-parser-samples/cohort-1030247'
rp=root/'outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json'
d=json.loads(rp.read_text()); s=json.loads((out/'ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.json').read_text())
links=collections.Counter(); headers=collections.Counter()
for u in d['units']:
 for a in u['ict_payload_attempts']:
  for f in a.get('failure_analysis',{}).get('open_failures',[]):
   headers[f.get('header_raw')]+=1
   links[(f.get('step_link') or {}).get('status','NO_STEP_LINK')]+=1
s['open_fail_header_raw_distribution']=dict(headers)
s['open_fail_step_link_status_distribution']=dict(links)
s['open_fail_step_link_note']='Counts are read from Failure Analyzer nested open_failures; UNVERIFIED_CANDIDATE is not a verified causal link.'
(out/'ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.json').write_text(json.dumps(s,ensure_ascii=False,indent=2))
lines=['# ICT cohort full RESULT_DATA analysis — SO 1030247 / Part 20003377','',
f"Generated: {s['generated_at']}",'','## Scope and completeness','',
'- FA cohort: SO 1030247 / Part 20003377',
'- Linked PCBA source: SO 1030248 / Part 20007381',
'- 353/353 exact UID barcodes resolved; 480/480 ICT event attempts parsed.',
'- All 480 payload barcodes match the requested internal UID; per-unit attempt counts match event export; ordering and source scope are complete.',
'- 228,960 test-step rows and 280 open-failure rows preserved across 353 per-UID JSON files.',
'- No SAP/S4 queries were used. All reads were exact-barcode, read-only MES MCP calls.','',
'## Raw source distributions','',
f"- Raw STATUS by attempt: {s['raw_status_attempt_distribution']}",
f"- Raw FIRST_TIME by attempt: {s['raw_first_time_distribution']}",
f"- Latest raw STATUS per UID: {s['latest_raw_status_per_unit_distribution']}",
f"- ICT attempts per UID: {s['attempts_per_unit_distribution']}",
'',
'These are source values only. STATUS is not translated to PASS/FAIL and FIRST_TIME is not interpreted.','',
'## Board/program coverage','']
for k,v in s['program_families'].items():
 lines.append(f"- {k}: {v['attempts']} attempts, {v['unit_count']} UIDs, {v['test_step_rows']:,} test-step rows, {v['open_fail_rows']} open-failure rows.")
lines += ['', '## Open-failure and raw-value handling','',
f"- Raw openFail header variants: {headers}",f"- Failure Analyzer step-link classifications: {links}",
f"- Observed raw measurement marker categories: {s['raw_measurement_marker_observations']}",
'- Raw test values, limits, labels, whitespace, unknown fields and original array order are preserved.',
'- Step/part matches are UNVERIFIED_CANDIDATE only; unresolved records remain UNRESOLVED.',
'- No unit conversion, limit normalization, Skip interpretation or global disposition mapping was applied.',
'', '## Artifacts','',
'- Full unit-level parsed payloads: outputs/mes-learning/ict-parser-samples/cohort-1030247/UID_*.json',
'- Cohort summary JSON: ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.json',
'- Full 353-unit traceability report: outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json',
'- Summary CSV: outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.csv',
'- Collection checkpoint: ICT_COHORT_COLLECTION_CHECKPOINT.json','']
(out/'ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.md').write_text('\n'.join(lines))
ledger=root/'docs/learning/MES_MOM_VALIDATION_LEDGER_2026-11-25.md'
entry=f"""
## 2026-11-25 17:05 +07 — Full 353-UID ICT RESULT_DATA cohort completed

- Completed the missing exact-barcode payload retrieval for FA SO 1030247 / Part 20003377: 353/353 linked UID barcodes now have full TRACE.DATA_ICT.RESULT_DATA attempts parsed from PCBA SO 1030248 / Part 20007381.
- Reconciled 480/480 payload attempts against the existing 480-event export. All 480 payload barcode identities match; per-UID attempt counts and attempt ordering match; 0 parse errors; 0 incomplete UIDs.
- Preserved 228,960 ordered test-step rows and 280 openFail rows in 353 per-UID JSON artifacts. The consolidated traceability JSON includes all full attempts; CSV remains a compact per-unit index.
- Raw source distributions: STATUS {s['raw_status_attempt_distribution']}; FIRST_TIME {s['raw_first_time_distribution']}; latest raw STATUS per UID {s['latest_raw_status_per_unit_distribution']}. These remain raw/unmapped and are not PASS/FAIL interpretations.
- Program coverage in this FA cohort: {s['program_families']}. openFail header variants: {headers}. Failure Analyzer links: {links}; UNVERIFIED_CANDIDATE and UNRESOLVED remain non-authoritative.
- Raw measurements/limits/markers and openFail content remain unnormalized. No final product disposition inferred from ICT alone.
- Artifacts: outputs/mes-learning/ict-parser-samples/cohort-1030247/ (353 UID JSON files, checkpoint and cohort analysis); consolidated outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json/.csv.
- Live access used only exact-barcode MES MCP read-only calls. No SAP/S4 query, production write, service restart, deployment, commit/push, RAG promotion or consumer sync.
- This completion supersedes earlier entries in this ledger/task/readme stating that 352 units remain NOT_COLLECTED. Other W0–W7 workstreams in the current execution plan remain independent.
"""
with ledger.open('a') as f: f.write('\n'+entry)
readme=root/'docs/learning/README.md'
with readme.open('a') as f: f.write("""
 
### Complete ICT RESULT_DATA cohort — SO 1030247 / Part 20003377 (2026-11-25)
- Full exact-barcode payload collection completed for 353/353 UIDs and 480/480 ICT attempts through MES MCP read-only calls.
- All 480 payload barcode identities matched; all per-unit event attempt counts and ordering were reconciled; zero parse errors.
- Full data: 228,960 test-step rows and 280 openFail records, preserved in 353 per-UID JSON files and the consolidated unit traceability JSON.
- Raw STATUS/FIRST_TIME and measurement markers remain uninterpreted; no global PASS/FAIL mapping or final disposition inference.
- See outputs/mes-learning/ict-parser-samples/cohort-1030247/ICT_COHORT_PAYLOAD_ANALYSIS_2026-11-25.md and the full report JSON/CSV.
- This supersedes earlier statements that 352 UID payloads were not collected.
""")
task=root/'.cline/task/current.md'
with task.open('a') as f: f.write(f"""
 
## 2026-11-25 17:05 +07 — ICT 353-UID full payload gap closed

- Retrieved and parsed all 352 previously missing exact UID payloads, retaining the one already parsed UID: 353/353 UIDs, 480/480 ICT attempts complete.
- Reconciled every payload attempt against event-export count and exact barcode identity. 353/353 unit scopes are complete; 480/480 attempt payloads parsed; 0 parse errors, 0 barcode mismatches, 0 ordering gaps.
- Full retained data: 228,960 ordered test-step rows and 280 openFail rows. 353 per-UID JSON files plus consolidated 353-unit JSON/CSV and analysis summary.
- FA SO 1030247 / Part 20003377 resolves to linked PCBA SO 1030248 / Part 20007381 via TRACE.MES_INTERNAL_UID.INTERNAL_UID.
- Raw STATUS: {s['raw_status_attempt_distribution']}; raw FIRST_TIME: {s['raw_first_time_distribution']}; latest raw STATUS per UID: {s['latest_raw_status_per_unit_distribution']}. Do not map to PASS/FAIL. Raw units/markers remain uninterpreted; openFail links remain {links}.
- Completion artifacts and checkpoint are listed in docs/learning/MES_MOM_VALIDATION_LEDGER_2026-11-25.md and outputs/mes-learning/ict-parser-samples/cohort-1030247/.
- This closes only the 353-UID ICT full-payload collection gap. It does not complete all MES Anything W0–W7 workstreams or infer final product disposition.
""")
print('updated docs; uid_files',len(list(out.glob('UID_*.json'))))
