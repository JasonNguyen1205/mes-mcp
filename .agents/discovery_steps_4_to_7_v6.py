import os, sys
sys.path.insert(0, 'src')
from mes_mcp.connectors.oracle_mes import semantic_objects, columns as schema_columns, _ALLOWED_TABLES

os.environ['DB_USER']='ro_user'
os.environ['DB_PASSWORD']='ro_user'
os.environ['DB_HOST']='10.100.10.80'
os.environ['DB_PORT']='1521'
os.environ['DB_SERVICE']='OEE'

from mes_mcp.connectors.oracle_mes import _rows, semantic_sample

# === KEY FINDINGS SO FAR:
# 1. MV_PP_ORDER works locally in TRACE schema (real data) with 4 date milestones
#    AUFNR='000001027235', AUART='ZP01', GAMNG=1530, GMEIN='ST'
#    GSTRP=Basic Start, GLTRP=Basic Finish, GSTRS=Scheduled Start, GLTRS=Scheduled Finish
# 2. COMPONENT_USED is NOT in _ALLOWED_TABLES[TRACE] (allowed=False)
#    Has columns: PCB_BARCODE(VARCHAR2), COMPONENT_LIST(VARCHAR2), LAST_CHANGED_DATE(DATE)
# 3. DB link to SAP SR3 timed out from OEE PROD — not available here

# === STEP A: LINECONTROL via direct _rows query (not semantic_objects which is TRACE-scoped) ===
print('=== LINECONTROL tables accessible directly ===')
lc_tables = [
    'STATION_IDEAL_PIECES', 'STATION_STATUS_CHANGE',
    'MV_OEE_LINE_HISTOGRAM', 'MV_LINE_CONTROL_DATA'
]
for table in lc_tables:
    try:
        result = _rows(f'SELECT * FROM LINECONTROL.{table} WHERE ROWNUM <= 3', {}, limit=3, timeout_ms=15_000)
        if result:
            print(f'{table}: {len(result)} rows')
            # Show column names from cursor description
    except Exception as e:
        print(f'  {table}: ERROR - {e}')

# === STEP B: ORDER/MATERIAL/STATION keyword tables in TRACE (semantic_objects already ran) ===
print('\n=== TRACE objects with ORDER/MATERIAL/STATION keywords ===')
trace_sem = semantic_objects('TRACE', 250)['objects']
for row in trace_sem:
    name = str(row.get('OBJECT_NAME',''))
    if any(w in name.upper() for w in ['ORDER', 'MATERIAL', 'STATION', 'ISSUE', 'INBOUND', 'OUTBOUND']):
        dtype = str(row.get('OBJECT_TYPE',''))
        print(f'  {name:45s} ({dtype})')

# === STEP C: SAMPLE MV_PP_ORDER for a specific order (AUFNR='000001028257', GSTRP=20261028) ===
print('\n=== SAMPLE: MV_PP_ORDER for AUFNR=000001028257 (future dates, recent) ===')
result = _rows(
    "SELECT * FROM TRACE.MV_PP_ORDER WHERE AUFNR = '000001028257'",
    {}, limit=1, timeout_ms=30_000
)
if result:
    print(f'Found: {result}')

# === STEP D: Check SAP_SHOP_ORDERS columns (previously cancelled) ===
print('\n=== SAP_SHOP_ORDERS metadata ===')
sap_cols = schema_columns('SAP_SHOP_ORDERS', 'TRACE')
for c in sap_cols[:20]:
    cname = str(c.get('COLUMN_NAME',''))
    ctype = str(c.get('DATA_TYPE',''))
    nullable = str(c.get('NULLABLE','?'))
    print(f'  {cname:35s} {ctype:14s} null={nullable}')

# === STEP E: Check IFS tables metadata (excluded from MR evidence) ===
print('\n=== IFS_CUSTOMER_ORDER columns ===')
ifs_cols = schema_columns('IFS_CUSTOMER_ORDER', 'TRACE')
for c in ifs_cols[:15]:
    cname = str(c.get('COLUMN_NAME',''))
    ctype = str(c.get('DATA_TYPE',''))
    print(f'  {cname:35s} {ctype}')

# === STEP F: All TRACE objects — get full inventory for Material Readiness mapping ===
print('\n=== FULL TRACE OBJECT INVENTORY (production-relevant) ===')
for row in trace_sem[:80]:
    name = str(row.get('OBJECT_NAME',''))
    dtype = str(row.get('OBJECT_TYPE',''))
    print(f'  {name:45s} ({dtype})')
