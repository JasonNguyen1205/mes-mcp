import os, sys
sys.path.insert(0, 'src')
from mes_mcp.connectors.oracle_mes import semantic_objects, columns as schema_columns, _ALLOWED_TABLES

os.environ['DB_USER']='ro_user'
os.environ['DB_PASSWORD']='ro_user'
os.environ['DB_HOST']='10.100.10.80'
os.environ['DB_PORT']='1521'
os.environ['DB_SERVICE']='OEE'

from mes_mcp.connectors.oracle_mes import _rows, semantic_sample

# Step 4a: DB link connectivity probe (DUAL@S4)
print('=== DUAL@S4 CONNECTIVITY PROBE ===')
result = _rows('SELECT SYSDATE FROM DUAL@S4', {}, limit=1, timeout_ms=60_000)
if result:
    print(f'Connected! Sysdate: {result}')
else:
    print('DB link probe failed or timed out')

# Step 5a: COMPONENT_USED allowed status & columns
comp_allowed = 'COMPONENT_USED' in _ALLOWED_TABLES.get('TRACE', set())
print(f'\n=== COMPONENT_USED allowed? {comp_allowed} ===')
comp_cols = schema_columns('COMPONENT_USED', 'TRACE')
for c in comp_cols[:10]:
    cname = str(c.get('COLUMN_NAME',''))
    ctype = str(c.get('DATA_TYPE',''))
    nullable = str(c.get('NULLABLE','?'))
    print(f'  {cname}: {ctype} null={nullable}')

# Step 5b: LINECONTROL station evidence tables
lc_sem = semantic_objects('LINECONTROL', 100)['objects']
print('\n=== LINECONTROL semantic objects (first 30) ===')
for row in lc_sem[:30]:
    name = str(row.get('OBJECT_NAME',''))
    dtype = str(row.get('OBJECT_TYPE',''))
    print(f'  {name:45s} ({dtype})')

# Step 6: ORDER/MATERIAL/STATION keyword tables in TRACE
print('\n=== TRACE objects with ORDER/MATERIAL/STATION keywords ===')
trace_sem = semantic_objects('TRACE', 250)['objects']
for row in trace_sem:
    name = str(row.get('OBJECT_NAME',''))
    if any(w in name.upper() for w in ['ORDER', 'MATERIAL', 'STATION', 'ISSUE', 'INBOUND', 'OUTBOUND']):
        dtype = str(row.get('OBJECT_TYPE',''))
        print(f'  {name:45s} ({dtype})')

# Step 7: Sample from LINECONTROL station evidence tables (bounded)
print('\n=== SAMPLE: LINECONTROL.STATION_IDEAL_PIECES (limit=3) ===')
try:
    sample = semantic_sample('LINECONTROL', 'STATION_IDEAL_PIECES', limit=3)
    rows = sample.get('samples', []) or []
    cols = sample.get('columns', []) or []
    if rows:
        col_names = [str(c['COLUMN_NAME']) for c in cols[:10]]
        print(f'  columns: {col_names}')
        for row in rows:
            print(f'  {row}')
except Exception as e:
    print(f'  Error: {e}')

print('\n=== SAMPLE: LINECONTROL.STATION_STATUS_CHANGE (limit=3) ===')
try:
    sample = semantic_sample('LINECONTROL', 'STATION_STATUS_CHANGE', limit=3)
    rows = sample.get('samples', []) or []
    cols = sample.get('columns', []) or []
    if rows:
        col_names = [str(c['COLUMN_NAME']) for c in cols[:10]]
        print(f'  columns: {col_names}')
        for row in rows:
            print(f'  {row}')
except Exception as e:
    print(f'  Error: {e}')
