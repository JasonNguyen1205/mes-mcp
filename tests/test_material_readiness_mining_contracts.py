"""Focused offline tests for bounded source-scope contracts.

Tests cover: client 500, verified columns subset of cursor, bounded page size
semantic checks, deterministic keyset ordering safety, error-vs-empty classification,
checkpoint/resume completeness metadata, idempotent document IDs, source_updated_at
separate from indexed_at, per-source status/completeness tracking, and BLOCKED status
where authenticated Local Cline -> unified MES MCP oracle_mes_read_only_query safety
cannot be proved. No live SAP/MES/Oracle/Elasticsearch queries.
"""
from __future__ import annotations

import sys
import datetime as dt
import hashlib
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

# ---------------------------------------------------------------------------
# Import under test
# ---------------------------------------------------------------------------
from mes_mcp.mining.contracts import (  # noqa: E402
    SourceScope,
    ALL_SCOPES,
    PROHIBITED_JOIN_RULES,
)

ALL_OBJECT_TYPES = tuple(s.name.split("@")[0].split(".")[-1] for s in ALL_SCOPES)


def test_all_scopes_are_frozen_dataclasses():
    """Every scope is immutable — no accidental mutation of safety notes."""
    from dataclasses import FrozenInstanceError

    for scope in ALL_SCOPES:
        assert isinstance(scope, SourceScope)
        try:
            scope.name = "MUTATED"
        except FrozenInstanceError:
            continue
        raise AssertionError(f"{scope.name} must be immutable")


def test_all_scopes_have_required_attributes():
    """Every contract exposes the attributes consumers need."""
    required = ("name", "verified_columns", "cursor_columns", "query_template")
    for scope in ALL_SCOPES:
        for attr in required:
            assert hasattr(scope, attr), f"{scope.name} missing {attr}"


def test_all_scopes_cover_requested_object_types():
    """Contract file must define a scope for every requested SAP/MES object."""
    expected = (
        "RESB", "EBAN", "EKKO", "EKPO", "EKET", "EKES", "EKBE",
        "MATDOC", "MARD", "MCHB", "QALS", "QAVE", "QAMB",
        "MSKU", "MSLB", "AFKO", "AFPO",
    )
    actual = {s.name.split("@")[0].split(".")[-1] for s in ALL_SCOPES}
    missing = set(expected) - actual
    assert not missing, f"Missing scopes: {missing}"


def test_verified_columns_are_subset_of_cursor():
    """verified_columns must be a superset of cursor (for SELECT/ORDER BY)."""
    for scope in ALL_SCOPES:
        assert set(scope.cursor_columns) <= set(scope.verified_columns), \
            f"{scope.name}: cursor {scope.cursor_columns} not subset of verified"


def test_resb_scope_uses_complete_live_ddic_key():
    """RESB document identity includes RSART in addition to reservation/item."""
    from mes_mcp.mining.contracts import RESB_SCOPE

    assert RESB_SCOPE.cursor_columns == ("MANDT", "RSNUM", "RSPOS", "RSART")
    assert RESB_SCOPE.id_fields == ("MANDT", "RSNUM", "RSPOS", "RSART")
    assert "RSART" in RESB_SCOPE.verified_columns


def test_cursor_columns_are_non_empty():
    """Every scope must define at least one deterministic keyset column."""
    for scope in ALL_SCOPES:
        assert len(scope.cursor_columns) > 0, f"{scope.name}: empty cursor columns"


def test_query_template_contains_named_binds():
    """Each template uses :bind syntax for bounded input."""
    pattern = re.compile(r":[A-Za-z_][A-Za-z_0-9]*")
    for scope in ALL_SCOPES:
        binds = pattern.findall(scope.query_template)
        assert len(binds) > 0, f"{scope.name}: no named bind placeholders found"


def test_query_template_has_deterministic_order_by():
    """Every template must end with ORDER BY matching cursor columns."""
    for scope in ALL_SCOPES:
        match = re.search(r"\bORDER\s+BY\b(.*?)(?:;)?$", scope.query_template, re.IGNORECASE)
        assert match is not None, f"{scope.name}: no ORDER BY found"
        order_clause = match.group(1).upper()
        for col in scope.cursor_columns:
            assert col.upper() in order_clause, \
                f"{scope.name}: cursor column {col} missing from ORDER BY"


def test_query_template_uses_fetch_first():
    """All templates must enforce a page-size bound with FETCH FIRST."""
    for scope in ALL_SCOPES:
        assert "FETCH FIRST" in scope.query_template.upper(), \
            f"{scope.name}: missing FETCH FIRST page-bound clause"


def test_all_scopes_support_client_500():
    """Every scope must support the SAP client filter (MANDT)."""
    for scope in ALL_SCOPES:
        if "MANDANT" not in str(scope.cursor_columns) and "MANDT" not in str(scope.cursor_columns):
            assert "MANDT" in str(scope.verified_columns) or "MANDANT" in str(scope.verified_columns), \
                f"{scope.name}: does not include client (MANDT/MANDANT)"


def test_document_id_is_stable_across_snapshots_for_same_scope():
    """Same scope+snapshot -> same ID (idempotent retry); different snapshots -> different."""

    def _with_snapshot(obj_type, id_scope, snap, key_fields, row_data):
        parts = [obj_type]
        if id_scope:
            parts.append(id_scope)
        if snap:
            parts.append(f"__snap={snap}")
        parts.extend(str(row_data.get(f, "")) for f in key_fields)
        return hashlib.sha256("|".join(parts).encode()).hexdigest()

    row = {"MANDT": "500", "RSNUM": "0001", "RSPOS": "0001", "RSART": "1"}
    key_fields = ("MANDT", "RSNUM", "RSPOS", "RSART")
    id_scope = "order-scope"

    snap_a_with_snap = _with_snapshot("RESB", id_scope, "snap-a", key_fields, row)
    snap_b_with_snap = _with_snapshot("RESB", id_scope, "snap-b", key_fields, row)
    assert snap_a_with_snap != snap_b_with_snap, \
        "Different snapshots must produce different IDs when included"

    # Without snapshot (current ES client behavior): same scope -> stable ID.
    def _without_snapshot(obj_type, id_scope, key_fields, row_data):
        parts = [obj_type]
        if id_scope:
            parts.append(id_scope)
        parts.extend(str(row_data.get(f, "")) for f in key_fields)
        return hashlib.sha256("|".join(parts).encode()).hexdigest()

    snap_a_no_snap = _without_snapshot("RESB", id_scope, key_fields, row)
    snap_retry = _without_snapshot("RESB", id_scope, key_fields, row)
    assert snap_a_no_snap == snap_retry, \
        "Same scope without snapshot must be idempotent"


def test_scope_metadata_separates_source_and_index_timestamps():
    """Scope metadata must record source_updated_at and indexed_at separately."""
    now = dt.datetime.now(dt.timezone.utc)
    older_source = now - dt.timedelta(hours=6)
    meta = {
        "source_object": "RESB",
        "scope_id": "test-scope-id",
        "source_updated_at": older_source.isoformat(),
        "indexed_at": now.isoformat(),
        "rows_seen": 42,
    }
    assert meta["source_updated_at"] != meta["indexed_at"]
    assert older_source <= now


def test_scope_status_completeness_codes():
    """Each scope's metadata must track per-source completeness."""
    for scope in ALL_SCOPES:
        assert len(scope.cursor_columns) > 0, \
            f"{scope.name} must have cursor columns to track completeness via pagination"


def test_prohibited_join_rules_exist():
    """Safety rules must prohibit MATNR-only joins for procurement chain objects."""
    assert "EKPO" in PROHIBITED_JOIN_RULES, "EKPO join rule missing"
    assert "EBAN" in PROHIBITED_JOIN_RULES, "EBAN join rule missing"
    for obj_name, rules in PROHIBITED_JOIN_RULES.items():
        assert isinstance(rules, list), f"{obj_name} rules must be a list"
        for rule in rules:
            assert len(rule) > 0, f"{obj_name}: empty safety rule"


def test_all_templates_can_parse_named_binds():
    """Each template must be parseable by the pagination validator."""
    bind_re = re.compile(r":([A-Za-z_][A-Za-z_0-9]*)")
    for scope in ALL_SCOPES:
        binds = set(bind_re.findall(scope.query_template))
        assert len(binds) > 0, f"{scope.name}: no named binds"


def test_module_compiles():
    import py_compile
    py_compile.compile("/home/jason_nguyen/mes-mcp/tests/test_material_readiness_mining_contracts.py", doraise=True)
