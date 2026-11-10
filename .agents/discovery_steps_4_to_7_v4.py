import os, sys
sys.path.insert(0, 'src')
from mes_mcp.connectors.oracle_mes import semantic_objects, columns as schema_columns, _ALLOWED_TABLES

os.environ['DB_USER']='ro_user'
os.environ['DB_PASSWORD']='ro_user'
os.environ['DB_HOST']='10.100.10.80'
os.environ['DB_PORT']='1521'
os.environ['DB_SERVICE']='OEE'

from mes_mcp.connectors.oracle_mes import _rows, semantic_sample

# === PIVOT: No DB link to SAP SR3 — focus on MES-only Material Readiness path ===
# MV_PP_ORDER is local Oracle view in TRACE schema (not via @S4)
# AUFNR column is the production-order identity key; AUART=order type

# Step 1: Verify if we can query MV_PP_ORDER directly (local trace, not DB link)
print('=== QUERY MV_PP_ORDER DIRECTLY (local Oracle view) ===')
try:
    result = _rows(
        'SELECT AUFNR, AUART, ERDAT, GAMNG, GMEIN, GSTRP, GLTRP, GSTRS, GLTRS FROM TRACE.MV_PP_ORDER WHERE ROWNUM <= 5',
        {}, limit=5, timeout_ms=30_000
    )
    if result:
        print(f'Got {len(result)} rows from local MV_PP_ORDER')
        for row in result[:5]:
            print(row)
    else:
        print('No results returned (empty scope or error)')
except Exception as e:
    print(f'Error querying TRACE.MV_PP_ORDER directly: {e}')

# Step 2: COMPONENT_USED allowed status & columns
comp_allowed = 'COMPONENT_USED' in _ALLOWED_TABLES.get('TRACE', set())
print(f'\n=== COMPONENT_USED allowed? {comp_allowed} ===')
comp_cols = schema_columns('COMPONENT_USED', 'TRACE')
for c in comp_cols[:10]:
    cname = str(c.get('COLUMN_NAME',''))
    ctype = str(c.get('DATA_TYPE',''))
    nullable = str(c.get('NULLABLE','?'))
    print(f'  {cname}: {ctype} null={nullable}')

# Step 3: LINECONTROL station evidence tables (semantic objects)
lc_sem = semantic_objects('LINECONTROL', 100)['objects']
print('\n=== LINECONTROL semantic objects (first 35) ===')
for row in lc_sem[:35]:
    name = str(row.get('OBJECT_NAME',''))
    dtype = str(row.get('OBJECT_TYPE',''))
    print(f'  {name:45s} ({dtype})')

# Step 4: ORDER/MATERIAL/STATION keyword tables in TRACE
print('\n=== TRACE objects with ORDER/MATERIAL/STATION keywords ===')
trace_sem = semantic_objects('TRACE', 250)['objects']
for row in trace_sem:
    name = str(row.get('OBJECT_NAME',''))
    if any(w in name.upper() for w in ['ORDER', 'MATERIAL', 'STATION', 'ISSUE', 'INBOUND', 'OUTBOUND']):
        dtype = str(row.get('OBJECT_TYPE',''))
        print(f'  {name:45s} ({dtype})')

# Step 5: Sample LINECONTROL station evidence tables (bounded)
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
