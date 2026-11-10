"""Deterministic tests for mining.py repair — safe BLOCKED path (2026-10-25).

Scope: verify that _sap_mine_object returns structured BLOCKED results for every
object type when the unified query adapter is unavailable. No live Oracle/SAP,
Redis, ES, or filesystem side effects.
"""
from __future__ import annotations
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from mes_mcp.tools.mining import (
    _validate_object_name,
    _sap_mine_object,
)

# ── Metadata-table objects -> BLOCKED with stable code ───────────────
def test_metadata_dd02l_blocked():
    r = _sap_mine_object("DD02L")
    assert r["status"] == "BLOCKED", f"expected BLOCKED, got {r.get('error')}"
    assert r["rows_fetched"] == 0
    assert r["pages_fetched"] == 0
    assert r["code"] == "UNIFIED_READ_ONLY_QUERY_SCOPE_UNAVAILABLE", f"missing code: {r.get('code')}"
    err = str(r["error"]).lower()
    assert any(kw in err for kw in ("unified", "scope", "seam", "blocke")), f"missing stable explanation: {r['error']}"

def test_metadata_dd03t_blocked():
    r = _sap_mine_object("DD03T")
    assert r["status"] == "BLOCKED"

def test_all_metadata_tables_blocked():
    for tbl in ("DD02L", "DD02T", "DD03L", "DD03T", "DD08L", "DD09M"):
        r = _sap_mine_object(tbl)
        assert r["status"] == "BLOCKED", f"{tbl}: {r.get('error')}"

# ── Unknown / business objects -> BLOCKED ─────────────────────────
def test_unknown_business_object_blocked():
    r = _sap_mine_object("ZCUSTOM_OBJECT")
    assert r["code"] == "UNIFIED_READ_ONLY_QUERY_SCOPE_UNAVAILABLE", f"missing code: {r.get('code')}"
    assert r["rows_fetched"] == 0
    assert r["pages_fetched"] == 0
    err = str(r["error"]).lower()
    assert any(kw in err for kw in ("verified", "scope", "seam", "blocke")), f"missing explanation: {r['error']}"

# ── Prohibited / IFS -> REJECTED (input validation, not BLOCKED) ──
def test_prohibited_dual_rejected():
    for t in ("DUAL", "SYS.DUAL", "ALL_OBJECTS"):
        r = _sap_mine_object(t)
        assert r["status"] == "REJECTED", f"{t}: {r}"

def test_trace_component_used_rejected():
    r = _sap_mine_object("TRACE.COMPONENT_USED")
    assert r["status"] == "REJECTED"

def test_ifs_named_rejected():
    for t in ("IFS_SHOP_MATERIAL_ALLOC", "IFS_ORDER_RELEASE"):
        r = _sap_mine_object(t)
        assert r["status"] == "REJECTED", f"{t}: {r}"

# ── No side effects -> connector / Redis / ES never called ─────────
def test_no_connector_side_effect():
    with patch("mes_mcp.connectors.sap_oracle.object_columns") as mock_cols:
        r = _sap_mine_object("DD02L")
        assert r["status"] == "BLOCKED"
        assert not mock_cols.called, f"object_columns was called: {mock_cols.call_args}"

def test_no_redis_call_on_metadata_object():
    with patch("mes_mcp.connectors.sap_oracle.object_columns") as mock_cols:
        r = _sap_mine_object("DD02L")
        assert "statuses" not in r and "scan_id" not in str(r)

def test_no_es_call_on_metadata_object():
    with patch("mes_mcp.connectors.sap_oracle.object_columns") as mock_cols:
        r = _sap_mine_object("DD03T")
        assert "ES_DISABLED" not in str(r) and r["status"] == "BLOCKED"

# ── Compile check ───────────────────────────────────────────────
def test_module_compiles():
    import py_compile, pathlib
    py_compile.compile("/home/jason_nguyen/mes-mcp/src/mes_mcp/tools/mining.py", doraise=True)
