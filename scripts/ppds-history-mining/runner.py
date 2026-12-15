#!/usr/bin/env python3
"""Fail-closed batch miner for SAP ZTB_PPDS_HISTORY.

Production reads go only through LiteLLM -> authenticated Local Cline MCP ->
Unified MES MCP oracle_mes_read_only_query. A fresh approved preflight file
must prove live DDIC, the complete GSTRP cohort, and cursor uniqueness per order.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, logging, os, sqlite3, stat, sys, tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from mes_mcp.mr_pagination import LocalUnifiedMcpToolCaller, DurablePaginationStore
from mes_mcp.ppds_pagination import SOURCE, run_ppds_history_scope

LOG = logging.getLogger("ppds_history_mining")
MANDT = "500"
PAGE_SIZE = 1000
TIMEOUT_MS = 120_000
MAX_ORDERS = 1000
PREFLIGHT = ROOT / "config/ppds-history/preflight.json"
REQUIRED = {"MANDT", "ORDNO", "CREATE_DATE", "CREATE_TIME", "ITEM"}

class MiningGateError(RuntimeError):
    pass

def date_window(today: date) -> tuple[str, str]:
    return ((today + timedelta(days=1)).strftime("%Y%m%d"),
            (today + timedelta(days=7)).strftime("%Y%m%d"))

def normalize_aufnr(value: object) -> str:
    raw = str(value or "").strip()
    if not raw.isdigit() or len(raw) > 12:
        raise MiningGateError(f"invalid AUFNR in preflight: {raw!r}")
    return raw.zfill(12)

def load_preflight(path: Path = PREFLIGHT, *, now: datetime | None = None) -> dict:
    try:
        p = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MiningGateError(f"preflight missing/unreadable: {path}") from exc
    if not isinstance(p, dict) or p.get("status") != "VERIFIED":
        raise MiningGateError("preflight status must be VERIFIED")
    if p.get("source") != SOURCE or str(p.get("mandt")) != MANDT:
        raise MiningGateError("preflight source/client mismatch")
    if (p.get("cohort_source"), p.get("date_field")) != ("TRACE.MV_PP_ORDER", "GSTRP"):
        raise MiningGateError("cohort must be TRACE.MV_PP_ORDER.GSTRP")
    if p.get("selection_rule") != "all AUART values; no ZP01 filter":
        raise MiningGateError("cohort must include all AUART values; no ZP01 filter")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise MiningGateError("validation clock must be timezone-aware")
    try:
        captured = datetime.fromisoformat(str(p.get("captured_at_utc", "")).replace("Z", "+00:00"))
    except ValueError as exc:
        raise MiningGateError("invalid preflight timestamp") from exc
    if captured.tzinfo is None:
        raise MiningGateError("preflight timestamp must include timezone")
    age = (current.astimezone(timezone.utc) - captured.astimezone(timezone.utc)).total_seconds()
    if age < -300 or age > 86400:
        raise MiningGateError("preflight must be current and no older than 24 hours")
    today = current.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    expected = date_window(today)
    if (p.get("date_from"), p.get("date_to")) != expected:
        raise MiningGateError(f"preflight window must be {expected[0]}..{expected[1]}")
    schema = p.get("schema_evidence")
    if not isinstance(schema, dict) or schema.get("status") != "VERIFIED":
        raise MiningGateError("fresh live DDIC schema evidence is required")
    if schema.get("page_exhausted") is not True or schema.get("page_may_be_incomplete") is not False or schema.get("truncated") is True:
        raise MiningGateError("live DDIC evidence is incomplete")
    schema_id = str(schema.get("evidence_id") or "").strip()
    fields = {str(x).strip().upper() for x in schema.get("fields", [])}
    columns = [str(x).strip().upper() for x in p.get("selected_columns", [])]
    if not schema_id or not columns or len(columns) != len(set(columns)):
        raise MiningGateError("schema evidence ID and unique explicit projection are required")
    if not REQUIRED.issubset(fields) or not REQUIRED.issubset(set(columns)) or not set(columns).issubset(fields):
        raise MiningGateError("projection/scope/cursor fields are not all live-DDIC-verified")
    if "ORDERID" in columns:
        raise MiningGateError("ORDERID is not accepted; use ORDNO and only verified fields")
    cohort = p.get("cohort_evidence")
    if not isinstance(cohort, dict) or cohort.get("status") != "VERIFIED":
        raise MiningGateError("complete live cohort evidence is required")
    if cohort.get("result_status") not in {"VERIFIED", "VERIFIED_ROWS"} or cohort.get("page_exhausted") is not True or cohort.get("page_may_be_incomplete") is not False or cohort.get("truncated") is True:
        raise MiningGateError("GSTRP cohort evidence is partial/truncated")
    orders = p.get("orders")
    if not isinstance(orders, list) or not orders or len(orders) > MAX_ORDERS:
        raise MiningGateError(f"orders must contain 1..{MAX_ORDERS} entries")
    seen, clean = set(), []
    for item in orders:
        if not isinstance(item, dict):
            raise MiningGateError("invalid order entry")
        order = normalize_aufnr(item.get("order_no"))
        if order in seen:
            raise MiningGateError(f"duplicate AUFNR: {order}")
        seen.add(order)
        gstrp = str(item.get("gstrp") or "")
        if len(gstrp) != 8 or not gstrp.isdigit() or not expected[0] <= gstrp <= expected[1]:
            raise MiningGateError(f"AUFNR {order} is outside the GSTRP window")
        ev = item.get("cursor_evidence")
        if not isinstance(ev, dict) or ev.get("status") != "VERIFIED":
            raise MiningGateError(f"AUFNR {order} lacks cursor evidence")
        if (ev.get("result_status") not in {"VERIFIED", "VERIFIED_ROWS"}
            or ev.get("page_exhausted") is not True
            or ev.get("page_may_be_incomplete") is not False
            or ev.get("truncated") is True
            or not str(ev.get("evidence_id") or "").strip()):
            raise MiningGateError(f"AUFNR {order} cursor evidence is incomplete")
        metrics = [ev.get("row_count"), ev.get("distinct_cursor_count"), ev.get("null_cursor_rows")]
        if any(isinstance(x, bool) or not isinstance(x, int) for x in metrics):
            raise MiningGateError(f"AUFNR {order} cursor metrics are invalid")
        if metrics[0] != metrics[1] or metrics[2] != 0:
            raise MiningGateError(f"AUFNR {order} cursor is not unique/non-null")
        clean.append({"order_no": order, "gstrp": gstrp,
                      "auart": str(item.get("auart") or ""),
                      "cursor_evidence": ev})
    if cohort.get("count") != len(clean):
        raise MiningGateError("cohort evidence count differs from order list")
    p["orders"], p["selected_columns"] = clean, columns
    p["schema_evidence_id"], p["verified_columns"] = schema_id, sorted(fields)
    return p

def load_master_key() -> str:
    token = os.environ.get("LITELLM_MASTER_KEY", "").strip()
    if token:
        return token
    path = Path.home() / ".config/litellm/litellm.env"
    try:
        st = path.stat()
        if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
            raise MiningGateError("LiteLLM credential file must be owner-only mode 0600")
        for line in path.read_text().splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key == "LITELLM_MASTER_KEY":
                return value.strip().strip("'\"")
    except OSError as exc:
        raise MiningGateError("LiteLLM credential file unavailable") from exc
    raise MiningGateError("LITELLM_MASTER_KEY unavailable")

def build_caller():
    if os.environ.get("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "").lower() not in {"1", "true", "yes"}:
        raise MiningGateError("authenticated Local Cline dispatch is disabled")
    endpoint = os.environ.get("LITELLM_MCP_URL", "http://127.0.0.1:4000/mcp/")
    token = load_master_key()
    if not getattr(LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", False):
        raise MiningGateError("authenticated bridge adapter unavailable")
    if not LocalUnifiedMcpToolCaller.is_configured(endpoint=endpoint, token=token):
        raise MiningGateError("LiteLLM/Local Cline dispatch configuration invalid")
    return LocalUnifiedMcpToolCaller(endpoint=endpoint, token=token, workspace=ROOT)

def atomic_json(path: Path, payload: object):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
        f.write("\n")
        tmp = Path(f.name)
    tmp.replace(path)
    os.chmod(path, 0o600)

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def finalize_sqlite_database(path: Path) -> None:
    """Checkpoint the completed WAL database before recording its immutable file hash."""
    if not path.is_file():
        raise MiningGateError(f"SQLite capture database is missing: {path}")
    conn = sqlite3.connect(path, timeout=30.0)
    try:
        checkpoint = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if (not checkpoint or len(checkpoint) < 3 or int(checkpoint[0]) != 0
                or int(checkpoint[1]) != int(checkpoint[2])):
            raise MiningGateError("SQLite WAL checkpoint did not complete cleanly")
        journal_mode = conn.execute("PRAGMA journal_mode=DELETE").fetchone()
        if not journal_mode or str(journal_mode[0]).lower() != "delete":
            raise MiningGateError("SQLite capture database did not leave WAL journal mode")
        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or str(integrity[0]).lower() != "ok":
            raise MiningGateError("SQLite capture database integrity check failed")
    finally:
        conn.close()
    os.chmod(path, 0o600)

def execute(preflight_path: Path, validate_only: bool = False) -> int:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    p = load_preflight(preflight_path, now=now)
    if validate_only:
        print(json.dumps({"status": "PREFLIGHT_VERIFIED", "orders": len(p["orders"]),
                          "date_from": p["date_from"], "date_to": p["date_to"],
                          "schema_evidence_id": p["schema_evidence_id"], "es_indexed": False}, indent=2))
        return 0
    caller = build_caller()
    local_day = now.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%Y-%m-%d")
    snapshot = now.strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / "outputs/mes-mom-reports" / local_day / "ppds" / f"next_7_days_gstrp_{p['date_from']}_to_{p['date_to']}" / f"ppds_history_capture_{snapshot}"
    out.mkdir(parents=True, mode=0o700, exist_ok=False)
    os.chmod(out, 0o700)
    db = out / "ppds_history_pages.sqlite3"
    progress = {"status": "RUNNING", "snapshot_id": snapshot, "source": SOURCE,
                "mandt": MANDT, "date_from": p["date_from"], "date_to": p["date_to"],
                "cohort_orders": len(p["orders"]), "orders_completed": 0,
                "orders_failed": [], "rows_captured": 0, "pages_completed": 0,
                "page_size": PAGE_SIZE, "schema_evidence_id": p["schema_evidence_id"],
                "selected_columns": p["selected_columns"], "es_indexed": False, "results": {}}
    atomic_json(out / "preflight_used.json", p)
    atomic_json(out / "progress.json", progress)
    for item in p["orders"]:
        order = item["order_no"]
        try:
            result = run_ppds_history_scope(
                tool_call=caller, mandt=MANDT, order_number=order,
                selected_columns=p["selected_columns"], verified_columns=p["verified_columns"],
                schema_evidence_id=p["schema_evidence_id"],
                cursor_key_evidence_id=item["cursor_evidence"]["evidence_id"],
                checkpoint_path=str(db), scan_id=int(now.strftime("%Y%m%d")),
                page_size=PAGE_SIZE, timeout_ms=TIMEOUT_MS, es_client=None)
            if result.get("scope_complete") is not True:
                raise MiningGateError("scope did not reach verified completion")
            result.update({"gstrp": item["gstrp"], "auart": item["auart"]})
            progress["results"][order] = result
            progress["orders_completed"] += 1
            progress["rows_captured"] += int(result.get("total_rows") or 0)
            progress["pages_completed"] += int(result.get("pages_fetched") or 0)
        except Exception as exc:
            LOG.exception("PPDS mining failed for AUFNR %s", order)
            failure = {"order_no": order, "error_type": type(exc).__name__, "error": str(exc)[:500]}
            progress["orders_failed"].append(failure)
            progress["results"][order] = {"status": "FAILED", **failure}
        atomic_json(out / "progress.json", progress)
    store = DurablePaginationStore(db)
    rows = []
    for item in p["orders"]:
        order = item["order_no"]
        result = progress["results"].get(order, {})
        if result.get("status") == "FAILED":
            continue  # already recorded in orders_failed
        expected = int(result.get("total_rows") or 0)
        checkpoint = result.get("checkpoint")
        scope_id = checkpoint.get("scope_id") if isinstance(checkpoint, dict) else None
        if not scope_id:
            if expected:  # rows were reported but cannot be re-read: never drop them silently
                progress["orders_failed"].append({
                    "order_no": order, "error_type": "MissingCheckpoint",
                    "error": f"{expected} rows reported without a durable scope checkpoint"})
            continue
        scoped = store.read_rows(scope_id)
        if len(scoped) != expected:
            progress["orders_failed"].append({
                "order_no": order, "error_type": "DurableCountMismatch",
                "error": f"durable store has {len(scoped)} rows; scope reported {expected}"})
            continue
        rows.extend(scoped)
    complete = (progress["orders_completed"] == len(p["orders"])
                and not progress["orders_failed"]
                and len(rows) == progress["rows_captured"])
    jsonl = out / "ppds_history_rows.jsonl"
    with jsonl.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, default=str, separators=(",", ":")) + "\n")
    os.chmod(jsonl, 0o600)
    csv_path = out / "ppds_history_rows.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=p["selected_columns"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.chmod(csv_path, 0o600)
    # Close out the SQLite WAL before hashing the database into the final manifest.
    finalize_sqlite_database(db)
    progress.update({"status": "COMPLETE" if complete else "INCOMPLETE",
                     "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                     "rows_exported": len(rows)})
    atomic_json(out / "progress.json", progress)
    files = {}
    for path in (out / "progress.json", out / "preflight_used.json", db, jsonl, csv_path):
        files[path.name] = {"size_bytes": path.stat().st_size, "sha256": sha256(path)}
    manifest = {"status": progress["status"], "snapshot_id": snapshot,
                "source": SOURCE, "mandt": MANDT, "date_from": p["date_from"],
                "date_to": p["date_to"], "cohort_orders": len(p["orders"]),
                "completed_orders": progress["orders_completed"],
                "failed_orders": len(progress["orders_failed"]), "ppds_rows": len(rows),
                "pages": progress["pages_completed"], "page_size": PAGE_SIZE,
                "schema_evidence_id": p["schema_evidence_id"],
                "es_indexed": False, "production_writes": False,
                "files": files, "errors": progress["orders_failed"]}
    atomic_json(out / "final_manifest.json", manifest)
    LOG.info("PPDS mining %s orders=%d/%d rows=%d output=%s",
             manifest["status"], progress["orders_completed"], len(p["orders"]), len(rows), out)
    return 0 if complete else 2

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preflight", type=Path, default=PREFLIGHT)
    ap.add_argument("--validate-only", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=os.environ.get("PPDS_MINING_LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        return execute(args.preflight, args.validate_only)
    except Exception as exc:
        LOG.exception("PPDS mining blocked/fails closed: %s", exc)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
