from __future__ import annotations
import json
import time
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
load_dotenv("/home/jason_nguyen/mes-mcp/.env")
from mes_mcp.connectors.oracle_mes import get_pool

ROOT = Path("/home/jason_nguyen/mes-mcp/rag/mes")
owners = {
    "TRACE": json.loads((ROOT / "trace_inventory_2026-10-03.json").read_text()),
    "LINECONTROL": json.loads((ROOT / "linecontrol_inventory_2026-10-03.json").read_text()),
}
obj = {(owner, o["OBJECT_NAME"]): o for owner, inv in owners.items() for o in inv["objects"]}
candidates = set()
for filename, owner in [
    ("trace_relationship_candidates_2026-10-03.json", "TRACE"),
    ("linecontrol_relationship_candidates_2026-10-03.json", "LINECONTROL"),
]:
    payload = json.loads((ROOT / filename).read_text())
    for c in payload["candidates"]:
        candidates.add((owner, c["table_a"], c["table_b"], c["column"]))

small_pairs = []
endpoints = set()
for owner, a, b, col in sorted(candidates):
    oa, ob = obj.get((owner, a)), obj.get((owner, b))
    if not oa or not ob:
        continue
    ra = (oa.get("table_stats") or {}).get("NUM_ROWS") or 0
    rb = (ob.get("table_stats") or {}).get("NUM_ROWS") or 0
    if ra <= 10000 and rb <= 10000:
        small_pairs.append((owner, a, b, col, ra, rb))
        endpoints.add((owner, a, col))
        endpoints.add((owner, b, col))

def qident(s: str) -> str:
    return '"' + s.replace('"', '""') + '"'

def expr(col: str, typ: str) -> str:
    c = qident(col)
    t = typ.upper()
    if t == "DATE":
        return f"TO_CHAR({c}, 'YYYYMMDDHH24MISS')"
    if t.startswith("TIMESTAMP"):
        return f"TO_CHAR({c}, 'YYYYMMDDHH24MISSFF6')"
    if t in ("NUMBER", "FLOAT", "BINARY_FLOAT", "BINARY_DOUBLE"):
        return f"TO_CHAR({c}, 'TM9', 'NLS_NUMERIC_CHARACTERS=''.,''')"
    return f"TO_CHAR({c})"

cache = {}
errors = []
started = time.time()
with get_pool().acquire() as conn:
    conn.call_timeout = 60000
    with conn.cursor() as cur:
        cur.arraysize = 2000
        for i, (owner, table, col) in enumerate(sorted(endpoints), 1):
            meta = obj[(owner, table)]
            colmeta = next((x for x in meta.get("columns", []) if x["COLUMN_NAME"] == col), None)
            if not colmeta:
                errors.append({"owner": owner, "table": table, "column": col, "error": "column_missing_from_inventory"})
                continue
            sql = (
                f"SELECT DISTINCT RAWTOHEX(STANDARD_HASH({expr(col, colmeta['DATA_TYPE'])}, 'SHA256')) "
                f"FROM {qident(owner)}.{qident(table)} WHERE {qident(col)} IS NOT NULL"
            )
            try:
                cur.execute(sql)
                vals = set()
                while True:
                    batch = cur.fetchmany(5000)
                    if not batch:
                        break
                    vals.update(str(row[0]) for row in batch if row[0] is not None)
                cache[(owner, table, col)] = vals
            except Exception as exc:
                errors.append({"owner": owner, "table": table, "column": col, "error": str(exc)[:300]})
            if i % 50 == 0:
                print(f"ENDPOINTS {i}/{len(endpoints)} cached={len(cache)} errors={len(errors)} elapsed={time.time()-started:.1f}s", flush=True)

results = []
cats = Counter()
unavailable = 0
for owner, a, b, col, ra, rb in small_pairs:
    sa = cache.get((owner, a, col))
    sb = cache.get((owner, b, col))
    if sa is None or sb is None:
        unavailable += 1
        status = "endpoint_error"
        na = len(sa) if sa is not None else None
        nb = len(sb) if sb is not None else None
        ov = None
    else:
        na, nb = len(sa), len(sb)
        ov = len(sa & sb)
        if na == 0 and nb == 0:
            status = "both_empty"
        elif na == 0 or nb == 0:
            status = "one_empty"
        elif ov == na and ov == nb:
            status = "exact_value_set_equality"
        elif ov == na:
            status = "a_subset_of_b"
        elif ov == nb:
            status = "b_subset_of_a"
        elif ov / na >= 0.9 and ov / nb >= 0.9:
            status = "high_bidirectional_overlap"
        elif ov:
            status = "partial_overlap"
        else:
            status = "zero_overlap"
    cats[status] += 1
    results.append({
        "owner": owner, "table_a": a, "table_b": b, "column": col,
        "rows_est_a": ra, "rows_est_b": rb,
        "distinct_a": na, "distinct_b": nb, "overlap_distinct": ov,
        "ratio_a": round(ov / na, 6) if ov is not None and na else None,
        "ratio_b": round(ov / nb, 6) if ov is not None and nb else None,
        "status": status,
    })

out = {
    "generated_on": "2026-10-03",
    "scope": "All unique TRACE and LINECONTROL same-name/type metadata candidate pairs where both endpoint tables had NUM_ROWS <= 10000 in the inventory snapshot.",
    "method": "Each distinct endpoint column was queried once; non-null values were SHA-256 hashed in Oracle, held in process memory only, and compared exactly by hash set. Only aggregate distinct counts and overlap counts were persisted; no raw values or hashes were persisted.",
    "limits": ["NUM_ROWS is dictionary statistics and may be stale; this is the small-table scope as estimated in the inventory.", "Hash equality is used as a practical exact-value comparison; SHA-256 collision risk is negligible.", "Shared values are candidate evidence, not proof of business semantics, key direction, or row cardinality."],
    "summary": {
        "candidate_pairs": len(small_pairs),
        "unique_endpoints": len(endpoints),
        "cached_endpoints": len(cache),
        "endpoint_errors": len(errors),
        "pair_errors": unavailable,
        "categories": dict(cats),
        "elapsed_seconds": round(time.time()-started, 1),
    },
    "endpoint_errors": errors,
    "results": results,
}
path = ROOT / "trace_all_small_metadata_candidate_validation_2026-10-03.json"
path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
print("COMPLETE", json.dumps(out["summary"], ensure_ascii=False), flush=True)
print("OUTPUT", path, path.stat().st_size, flush=True)
