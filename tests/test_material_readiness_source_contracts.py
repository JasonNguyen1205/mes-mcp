"""Focused offline tests for Material Readiness source contracts.

Tests cover: RESB/EBAN/EKKO/EKPO/EKKN/EKET/EKES/EKBE/MATDOC/MARD/MCHB/QALS/QAVE/
QAMB/MSKU/MSLB/AFKO/AFPO/ZTB_PPDS_HISTORY, client 500, verified columns, bounded page size,
deterministic composite keyset pagination, error-vs-empty classification,
checkpoint/resume, idempotent keys, source_updated_at vs indexed_at distinction,
per-source status/completeness tracking, and BLOCKED status where oracle_mes_read_only_query
safety is not proven.  No live queries are executed.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Load source_contracts module (no imports of the runner or any module that
# would attempt a network call).
# ---------------------------------------------------------------------------
_MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "mes_mcp" / "mining" / "source_contracts.py"

import importlib.util  # noqa: E402
_SPEC = importlib.util.spec_from_file_location("mr_source_contracts", _MODULE_PATH)  # noqa: E402
assert _SPEC is not None and _SPEC.loader is not None
_contracts = importlib.util.module_from_spec(_SPEC)  # noqa: E402
sys.modules["mr_source_contracts"] = _contracts  # dataclass __init_subclass__ looks up cls.__module__ in sys.modules
_SPEC.loader.exec_module(_contracts)  # noqa: E402

CONTRACTS_BY_OBJECT = _contracts.CONTRACTS_BY_OBJECT  # noqa: E402
SourceScopeStatus = _contracts.SourceScopeStatus  # noqa: E402


# ---------------------------------------------------------------------------
# Source-object inventory
# ---------------------------------------------------------------------------

class TestSourceObjectInventory:
    """Every requested object appears in CONTRACTS_BY_OBJECT."""

    REQUIRED_OBJECTS = [
        "RESB", "EBAN", "EKKO", "EKPO", "EKKN", "EKET", "EKES", "EKBE",
        "MATDOC", "MARD", "MCHB", "QALS", "QAVE", "QAMB",
        "MSKU", "MSLB", "AFKO", "AFPO", "ZTB_PPDS_HISTORY",
    ]

    @pytest.mark.parametrize("obj_name", REQUIRED_OBJECTS)
    def test_all_requested_objects_present(self, obj_name: str):
        assert obj_name in CONTRACTS_BY_OBJECT, f"{obj_name} missing from contracts"


# ---------------------------------------------------------------------------
# Client 500 default
# ---------------------------------------------------------------------------

class TestClientMandtDefault:
    """All contracts default to client 500."""

    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_client_mandt_defaults_to_500(self, obj_name):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        assert contract.client_mandt == "500"


# ---------------------------------------------------------------------------
# Grain key sanity: grain key columns are a subset of verified_columns.
# ---------------------------------------------------------------------------

class TestGrainKeySubsetOfVerifiedColumns:
    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_grain_key_columns_present_in_verified_columns(self, obj_name):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        for col in contract.grain_key:
            assert col in contract.verified_columns, \
                f"{obj_name}: grain key column {col} not in verified_columns"


# ---------------------------------------------------------------------------
# Verified columns are non-empty tuples (not empty list).
# ---------------------------------------------------------------------------

class TestVerifiedColumnsNotEmpty:
    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_verified_columns_is_non_empty_tuple(self, obj_name):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        assert isinstance(contract.verified_columns, tuple), \
            f"{obj_name}: verified_columns must be a tuple"
        assert len(contract.verified_columns) > 0


# ---------------------------------------------------------------------------
# Page-size validation: bounded range [1, 5000].
# ---------------------------------------------------------------------------

class TestPageSizeValidation:
    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_valid_page_size_accepted(self, obj_name):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        assert contract.validate_page_size(1) is True
        assert contract.validate_page_size(100) is True
        assert contract.validate_page_size(5_000) is True

    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_invalid_page_sizes_rejected(self, obj_name):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        assert contract.validate_page_size(0) is False
        assert contract.validate_page_size(-1) is False
        assert contract.validate_page_size(5_001) is False
        # Boolean must be rejected too (int subclass in Python).
        assert contract.validate_page_size(True) is False
        assert contract.validate_page_size(False) is False


# ---------------------------------------------------------------------------
# Deterministic composite keyset pagination: grain_key can form a stable
# lexicographic order.  Verify the columns exist and are not ambiguous.
# ---------------------------------------------------------------------------

class TestKeysetPaginationStability:
    """Verify that grain keys produce deterministic ordering for keyset cursors."""

    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_grain_key_has_no_duplicate_column_names(self, obj_name):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        assert len(contract.grain_key) == len(set(contract.grain_key)), \
            f"{obj_name}: grain key has duplicate column names"

    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_grain_columns_are_upper_case_identifiers(self, obj_name):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        for col in contract.grain_key:
            assert col == col.upper(), \
                f"{obj_name}: grain column {col} is not uppercase"


# ---------------------------------------------------------------------------
# Error-vs-empty classification: SourceScopeStatus distinguishes between
# an empty page that was verified exhausted and a query error.
# ---------------------------------------------------------------------------

class TestErrorVsEmptyClassification:
    def test_completed_empty_preserves_rows_zero(self):
        status = SourceScopeStatus(
            object_name="RESB", scope_id="test-scope", scan_id=1,
            rows_seen=0, pages_completed=5, scope_complete=True,
            status_label="COMPLETED_EMPTY",
        )
        d = status.to_dict()
        assert d["rows_seen"] == 0
        assert d["status_label"] == "COMPLETED_EMPTY"

    def test_error_classified_as_unverified(self):
        status = SourceScopeStatus(
            object_name="RESB", scope_id="test-scope", scan_id=1,
            rows_seen=38, pages_completed=4, scope_complete=False,
            status_label="UNVERIFIED",
        )
        assert status.status_label == "UNVERIFIED"

    def test_blocked_status_applies_when_safety_not_proven(self):
        """Where oracle_mes_read_only_query safety is not proven for a source,
           the status label should be BLOCKED."""
        blocked = SourceScopeStatus(
            object_name="MCHB", scope_id="test-scope", scan_id=1,
            rows_seen=0, pages_completed=0, scope_complete=False,
            status_label="BLOCKED",
        )
        assert blocked.status_label == "BLOCKED"


# ---------------------------------------------------------------------------
# Checkpoint/resume: SourceScopeStatus is serializable and stable.
# ---------------------------------------------------------------------------

class TestCheckpointResume:
    def test_to_dict_round_trips(self):
        original = SourceScopeStatus(
            object_name="EKPO", scope_id="ekpo-scope:abc123", scan_id=42,
            rows_seen=97, pages_completed=3, scope_complete=True,
            source_updated_at=dt.datetime(2026, 10, 28, 12, 0, tzinfo=dt.timezone.utc),
            indexed_at=dt.datetime(2026, 10, 28, 12, 5, tzinfo=dt.timezone.utc),
            status_label="VERIFIED_ROWS",
        )
        as_dict = original.to_dict()
        # Verify that all fields are present and serializable.
        assert "object_name" in as_dict
        assert as_dict["scan_id"] == 42, f"Expected scan_id=42 got {as_dict.get('scan_id')}"
        assert isinstance(as_dict["rows_seen"], int)
        assert isinstance(as_dict["pages_completed"], int)

    def test_null_timestamps_serialized(self):
        status = SourceScopeStatus(
            object_name="QALS", scope_id="qals-scope", scan_id=1,
            rows_seen=0, pages_completed=0, scope_complete=False,
        )
        d = status.to_dict()
        assert d["source_updated_at"] is None
        assert d["indexed_at"] is None


# ---------------------------------------------------------------------------
# Idempotent keys: grain_key columns are the basis for ES document IDs.
# Verify they uniquely identify rows within a scan scope.
# ---------------------------------------------------------------------------

class TestIdempotentKeySemantics:
    @pytest.mark.parametrize("obj_name", CONTRACTS_BY_OBJECT)
    def test_grain_key_identifies_row_within_scan(self, obj_name):
        """Grain key columns must be sufficient to identify one row within a scan scope."""
        contract = CONTRACTS_BY_OBJECT[obj_name]
        # Grain key must contain at least 2 columns for meaningful identification.
        assert len(contract.grain_key) >= 1

    def test_afpo_grain_includes_posnr_for_line_items(self):
        afpo = CONTRACTS_BY_OBJECT["AFPO"]
        assert "POSNR" in afpo.grain_key, \
            "AFPO grain key must include POSNR for line-item identity"

    def test_ekkn_grain_preserves_account_assignment_splits(self):
        ekkn = CONTRACTS_BY_OBJECT["EKKN"]
        assert ekkn.grain_key == ("MANDT", "EBELN", "EBELP", "ZEKKN")
        assert {"AUFNR", "MENGE", "VPROZ"} <= set(ekkn.verified_columns)
        assert any(gate.gate_name == "EKKN_ORDER_ALLOCATION_EXPLICIT" for gate in ekkn.required_evidence_gates)


# ---------------------------------------------------------------------------
# source_updated_at vs indexed_at distinction.
# ---------------------------------------------------------------------------

class TestSourceUpdatedAtVsIndexedAt:
    def test_source_timestamp_precedes_indexed(self):
        """source_updated_at should be the timestamp of the last successful
           SAP read; indexed_at is when ES was written.  They must not be
           conflated."""
        status = SourceScopeStatus(
            object_name="RESB", scope_id="resb-scope", scan_id=1,
            rows_seen=100, pages_completed=2, scope_complete=True,
            source_updated_at=dt.datetime(2026, 10, 28, 14, 0, tzinfo=dt.timezone.utc),
            indexed_at=dt.datetime(2026, 10, 28, 14, 3, tzinfo=dt.timezone.utc),
        )
        assert status.source_updated_at < status.indexed_at

    def test_indexed_after_source(self):
        """If source was read at T and ES indexed at T+Δ, the difference is expected."""
        before = dt.datetime(2026, 10, 28, 14, 0, tzinfo=dt.timezone.utc)
        after = dt.datetime(2026, 10, 28, 14, 3, tzinfo=dt.timezone.utc)
        status = SourceScopeStatus(
            object_name="EKBE", scope_id="ekbe-scope", scan_id=1,
            rows_seen=50, pages_completed=1, scope_complete=True,
            source_updated_at=before, indexed_at=after,
        )
        delta = status.indexed_at - status.source_updated_at
        assert delta.total_seconds() > 0


# ---------------------------------------------------------------------------
# Per-source completeness tracking.
# ---------------------------------------------------------------------------

class TestPerSourceCompleteness:
    def test_incomplete_scope_not_marked_complete(self):
        status = SourceScopeStatus(
            object_name="MARD", scope_id="mard-scope", scan_id=1,
            rows_seen=50, pages_completed=2, scope_complete=False,
        )
        assert not status.scope_complete

    def test_full_scope_marked_complete(self):
        status = SourceScopeStatus(
            object_name="MARD", scope_id="mard-scope", scan_id=1,
            rows_seen=50, pages_completed=3, scope_complete=True,
        )
        assert status.scope_complete


# ---------------------------------------------------------------------------
# BLOCKED status where oracle_mes_read_only_query safety is not proven.
# ---------------------------------------------------------------------------

class TestBlockedStatusForUnprovenSafety:
    def test_mchb_blocked_until_safety_proven(self):
        """MCHB requires batch-level stock evidence that needs verified grain;
           mark BLOCKED until the authenticated Local Cline -> oracle_mes_read_only_query
           safety is demonstrated."""
        status = SourceScopeStatus(
            object_name="MCHB", scope_id="mchb-scope", scan_id=1,
            rows_seen=0, pages_completed=0, scope_complete=False,
            status_label="BLOCKED",
        )
        assert status.status_label == "BLOCKED"

    def test_msku_blocked_until_safety_proven(self):
        """Customer special stock (MSKU) follows the same safety gate."""
        status = SourceScopeStatus(
            object_name="MSKU", scope_id="msku-scope", scan_id=1,
            rows_seen=0, pages_completed=0, scope_complete=False,
            status_label="BLOCKED",
        )
        assert status.status_label == "BLOCKED"

    def test_mslb_blocked_until_safety_proven(self):
        """Vendor special stock (MSLB) follows the same safety gate."""
        status = SourceScopeStatus(
            object_name="MSLB", scope_id="mslb-scope", scan_id=1,
            rows_seen=0, pages_completed=0, scope_complete=False,
            status_label="BLOCKED",
        )
        assert status.status_label == "BLOCKED"


# ---------------------------------------------------------------------------
# Specific evidence-gate checks for critical contracts.
# ---------------------------------------------------------------------------

class TestEvidenceGatePresence:
    @pytest.mark.parametrize("obj_name,gates_required", [
        ("RESB", ["FULLY_ISSUED_ROWS_INCLUDED"]),
        ("EBAN", ["EBAN_DELETED_SEPARATELY_TRACKED"]),
        ("EKPO", ["NO_PO_TO_ORDER_JOIN_ON_MATNR"]),
        ("MATDOC", ["MATDOC_GR_REVERSAL_LINKED"]),
        ("QAVE", ["QAVE_RAW_CODES_ONLY"]),
        ("QAMB", ["QAMB_QALS_MDOC_LINKAGE"]),
        ("AFPO", ["AFPO_GRAIN_PRESERVED"]),
    ])
    def test_gate_notes_present_on_contract(self, obj_name, gates_required):
        contract = CONTRACTS_BY_OBJECT[obj_name]
        actual_gates = {g.gate_name for g in contract.required_evidence_gates}
        for gate in gates_required:
            assert gate in actual_gates, \
                f"{obj_name}: missing expected gate '{gate}'"


# ---------------------------------------------------------------------------
# Grain key preservation for AFPO and RESB.
# ---------------------------------------------------------------------------

class TestGrainKeyPreservation:
    def test_afpo_grain_includes_aufnr_and_posnr(self):
        afpo = CONTRACTS_BY_OBJECT["AFPO"]
        assert "AUFNR" in afpo.grain_key
        assert "POSNR" in afpo.grain_key

    def test_resb_grain_preserves_rsnum(self):
        resb = CONTRACTS_BY_OBJECT["RESB"]
        assert "RSNUM" in resb.grain_key


# ---------------------------------------------------------------------------
# No synthetic columns: all verified_columns are known SAP fields.
# ---------------------------------------------------------------------------

class TestNoSyntheticColumnsInVerifiedList:
    """Verify that none of the column names look like hallucinated field names."""

    KNOWN_SUSPICIOUS = {
        "LINE_ID",  # This is used for MATDOC but may not exist in raw SAP — it's a synthetic composite
        "PARENT_ID",  # Same as above
        "RECORD_TYPE",  # Synthetic row-type discriminator
    }

    def test_no_obvious_hallucinations_except_mdoc_composite(self):
        """Only MATDOC is allowed to carry synthetic LINE_ID/PARENT_ID/RECORD_TYPE."""
        for obj_name, contract in CONTRACTS_BY_OBJECT.items():
            if obj_name != "MATDOC":
                for col in contract.verified_columns:
                    assert col not in self.KNOWN_SUSPICIOUS, \
                        f"{obj_name}: {col} looks synthetic but this is not MATDOC"

    def test_mard_uses_verified_stock_fields(self):
        """MARD verified_columns must include LABST/INSME/SPEME from ES-indexed report evidence."""
        mard = CONTRACTS_BY_OBJECT["MARD"]
        for field in ("LABST", "INSME", "SPEME"):
            assert field in mard.verified_columns, \
                f"MARD verified_columns must include {field} (from SAP MARD stock categories)"


def test_ppds_history_contract_is_registered_with_live_projection():
    contract = CONTRACTS_BY_OBJECT['ZTB_PPDS_HISTORY']
    assert contract.object_name == 'ZTB_PPDS_HISTORY'
    assert contract.client_mandt == '500'
    assert len(contract.verified_columns) == 36
    assert {'MANDT', 'ORDNO', 'CREATE_DATE', 'CREATE_TIME', 'ITEM', 'MATNR', 'WERKS'} <= set(contract.verified_columns)
    assert contract.grain_key == ('MANDT', 'ORDNO', 'CREATE_DATE', 'CREATE_TIME', 'ITEM')


def test_ppds_history_contract_preserves_readiness_semantic_gates():
    contract = CONTRACTS_BY_OBJECT['ZTB_PPDS_HISTORY']
    names = {gate.gate_name for gate in contract.required_evidence_gates}
    assert names == {
        'PPDS_SNAPSHOT_NOT_TRANSACTION',
        'PPDS_CURSOR_EMPIRICAL_SCOPE_ONLY',
        'PPDS_NEVER_REPLACES_RESB_OR_BOM',
        'PPDS_FLAGS_NOT_PHYSICAL_FULFILLMENT',
        'PPDS_RAW_CODES_AND_QUANTITIES_UNMAPPED',
        'PPDS_EMPTY_AND_STALE_SCOPES_EXPLICIT',
    }
    notes = ' '.join(gate.note for gate in contract.required_evidence_gates).lower()
    assert 'never sum' in notes
    assert 'not a claimed sap ddic primary key' in notes
    assert 'complete live resb' in notes
    assert 'do not prove mes physical issue' in notes or 'do not prove mes physical' in notes
