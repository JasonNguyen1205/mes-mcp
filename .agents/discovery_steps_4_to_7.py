import os, sys
sys.path.insert(0, 'src')

from mes_mcp.connectors.oracle_mes import (
    semantic_objects, columns as schema_columns, _ALLOWED_TABLES,
    semantic_sample, semantic_overlap, semantic_column_candidates
)

os.environ['DB_USER'] = 'ro_user'
os.environ['DB_PASSWORD'] = 'ro_user'
os.environ['DB_HOST'] = '10.100.10.80'
os.environ['DB_PORT'] = '1521'
os.environ['DB_SERVICE'] = 'OEE'

# ============================================================
# STEP 4: Physical metadata for MV_PP_ORDER (newest-first per streaming rules)
# ============================================================
print('=== PHYSICAL METADATA: MV_PP_ORDER ===')
cols = schema_columns('MV_PP_ORDER', 'TRACE')
for c in cols[:25]:
    cname = str(c.get('COLUMN_NAME',''))
    ctype = str(c.get('DATA_TYPE',''))
    nullable = str(c.get('NULLABLE','?'))
    print(f'{cname:30s} {ctype:14s} null={nullable}')

# ============================================================
# STEP 5a: Sample bounded data from MV_PP_ORDER (newest-first)
# ============================================================
print('\n=== SAMPLE: MV_PP_ORDER (newest-first, limit=5) ===')
sample = semantic_sample('TRACE', 'MV_PP_ORDER', limit=5)
rows = sample.get('samples', []) or []
if not rows:
    # Try direct via _rows with known columns
    from mes_mcp.connectors.oracle_mes import _rows
    result = _rows(
        "SELECT AUFNR, AUART, ERDAT, GAMNG, GMEIN, GSTRP, GLTRP, GSTRS, GLTRS FROM SAPSR3.MV_PP_ORDER@S4 WHERE ROWNUM <= 5",
        {}, limit=5, timeout_ms=10_000
    )
    if result:
        print(f'Got {len(result)} rows via DB link query')
        for row in result:
            print(row)

# ============================================================
# STEP 5b: Check COMPONENT_USED allowed status & columns
# ============================================================
print(f'\n=== COMPONENT_USED allowed in TRACE? {"COMPONENT_USED" in _ALLOWED_TABLES.get("TRACE", set())} ===')
comp_cols = schema_columns('COMPONENT_USED', 'TRACE')
for c in comp_cols[:10]:
    cname = str(c.get('COLUMN_NAME',''))
    ctype = str(c.get('DATA_TYPE',''))
    print(f'  {cname}: {ctype}')

# ============================================================
# STEP 6: LINECONTROL semantic objects for station evidence tables
# ============================================================
lc_sem = semantic_objects('LINECONTROL', 100)['objects']
print(f'\n=== LINECONTROL semantic objects (first 20) ===')
for row in lc_sem[:20]:
    name = str(row.get('OBJECT_NAME',''))
    dtype = str(row.get('OBJECT_TYPE',''))
    print(f'  {name:40s} ({dtype})')

# ============================================================
# STEP 7: ORDER/MATERIAL/STATION keyword tables in TRACE
# ============================================================
print('\n=== TRACE objects with ORDER/MATERIAL/STATION keywords ===')
trace_sem = semantic_objects('TRACE', 250)['objects']
for row in trace_sem:
    name = str(row.get('OBJECT_NAME',''))
    if any(w in name.upper() for w in ['ORDER', 'MATERIAL', 'STATION', 'ISSUE', 'INBOUND', 'OUTBOUND']):
        dtype = str(row.get('OBJECT_TYPE',''))
        print(f'  {name:40s} ({dtype})')
