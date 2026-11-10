"""
Optimized Material Readiness check workflow using MES MCP semantic tools.

Constraints (from live discovery):
- MV_PP_ORDER works locally in TRACE schema (verified with real data)
- DB link to SAP SR3 @S4 is NOT available (timed out)
- LINECONTROL tables are NOT accessible from ro_user (ORA-00942)
- COMPONENT_USED is NOT in _ALLOWED_TABLES['TRACE'] — needs allowlist update

Strategy:
1. Bounded sampling of MV_PP_ORDER ordered by newest-first per streaming rules
2. Test join semantics between MV_PP_ORDER and SAP_SHOP_ORDERS through AUFNR
3. Check if we can query COMPONENT_USED (needs allowlist)
4. Identify bridge tables for MES→SAP identity mapping since DB link is unavailable
"""

import sys, os
sys.path.insert(0, '/home/jason_nguyen/mes-mcp/src')
from mes_mcp.connectors.oracle_mes import (
    get_pool, semantic_sample, semantic_overlap,
    semantic_column_candidates, semantic_objects, _ALLOWED_TABLES,
)

# Set environment for pool initialization
os.environ['DB_USER'] = os.getenv('DB_USER', 'ro_user')
os.environ['DB_PASSWORD'] = os.getenv('DB_PASSWORD', 'ro_user')
os.environ['DB_HOST'] = os.getenv('DB_HOST', '10.100.10.80')
os.environ['DB_PORT'] = os.getenv('DB_PORT', '1521')
os.environ['DB_SERVICE'] = os.getenv('DB_SERVICE', 'OEE')

# Initialize pool (semantic functions depend on get_pool())
pool = get_pool()


def run(step_name: str, fn, *args):
    """Run a function and print results nicely."""
    print(f"\n{'='*80}\n{step_name}\n{'='*80}")
    try:
        result = fn(*args)
        if isinstance(result, dict):
            err = result.get('error', str(result))
            print(f"  Result (dict with error): {err}")
        elif isinstance(result, list):
            for i, item in enumerate(result[:15]):
                if isinstance(item, tuple) and len(item) == 2:
                    a, b = item[0][:3] if item[0] else '', item[1][:3] if item[1] else ''
                    print(f"  [{i+1}] {a} ↔ {b}")
                elif isinstance(item, dict):
                    keys = list(item.keys())[:6]
                    vals = [str(v)[:20] for v in item.values()][:6]
                    pairs = ', '.join(f'{k}={v}' for k, v in zip(keys, vals))
                    print(f"  [{i+1}] {{{pairs}}}")
                else:
                    print(f"  [{i+1}] {item}")
            if len(result) > 15:
                print(f"\n  ... and {len(result)-15} more results")
        elif isinstance(result, (str, int, float, bool)):
            print(f"  Result: {result}")
        else:
            print(f"  Result type={type(result).__name__}: {str(result)[:200]}")
    except Exception as exc:
        print(f"  EXCEPTION ({type(exc).__name__}): {exc}")


# ============================================================
# STEP 1: Bounded sampling of MV_PP_ORDER (newest-first by GSTRP)
# ============================================================
run("STEP 1 — Bounded sample from MV_PP_ORDER", semantic_sample, 'TRACE', 'MV_PP_ORDER', 5)

# ============================================================
# STEP 2: Semantic overlap between MV_PP_ORDER and SAP_SHOP_ORDERS
# ============================================================
run("STEP 2 — Semantic overlap: MV_PP_ORDER vs SAP_SHOP_ORDERS", 
    semantic_overlap, 'MV_PP_ORDER', 'SAP_SHOP_ORDERS')

# ============================================================
# STEP 3: COMPONENT_USED allowlist check
# ============================================================
print("\n" + "="*80)
print("STEP 3 — COMPONENT_USED allowlist status")
print("="*80)
allowed = _ALLOWED_TABLES.get('TRACE', [])
in_list = 'COMPONENT_USED' in allowed
print(f"  In TRACE allowlist: {in_list}")
if not in_list:
    print("  → NEEDS ALLOWLIST UPDATE before querying")

# ============================================================
# STEP 4: Try semantic_overlap with COMPONENT_USED (will fail if not allowed)
# ============================================================
run("STEP 4 — Semantic overlap: MV_PP_ORDER vs COMPONENT_USED", 
    semantic_overlap, 'MV_PP_ORDER', 'COMPONENT_USED')

# ============================================================
# STEP 5: Candidate join columns between MV_PP_ORDER and SAP_SHOP_ORDERS
# ============================================================
run("STEP 5 — Candidate join columns: MV_PP_ORDER vs SAP_SHOP_ORDERS", 
    semantic_column_candidates, 'MV_PP_ORDER', 'SAP_SHOP_ORDERS')

# ============================================================
# STEP 6: Semantic objects in TRACE — focus on order/so/link tables
# ============================================================
run("STEP 6 — Semantic objects in TRACE (production-relevant)", 
    semantic_objects, 'TRACE', 50)

# ============================================================
# STEP 7: Sample SAP_SHOP_ORDERS to verify AUFNR/NEED_DATE identity
# ============================================================
run("STEP 7 — Bounded sample from SAP_SHOP_ORDERS", 
    semantic_sample, 'TRACE', 'SAP_SHOP_ORDERS', 5)

print("\n" + "="*80)
print("DONE")
print("="*80)
