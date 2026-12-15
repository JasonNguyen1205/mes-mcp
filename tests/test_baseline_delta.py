from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from mes_mcp.mining.baseline_delta import (
    BaselineDeltaError,
    DeltaContext,
    business_key_hash,
    canonical_json,
    iter_baseline_documents,
    iter_delta_events,
    row_hash,
)


OBSERVED_AT = datetime(2026, 12, 12, 1, 0, tzinfo=timezone.utc)


def _context(**overrides):
    values = {
        "source_object": "RESB",
        "scope_id": "scope-a",
        "previous_scope_id": "scope-a",
        "snapshot_id": "snap-002",
        "previous_snapshot_id": "snap-001",
        "schema_contract_version": "v1",
        "previous_schema_contract_version": "v1",
        "source_observed_at": OBSERVED_AT,
        "previous_scope_complete": True,
        "current_scope_complete": True,
    }
    values.update(overrides)
    return DeltaContext(**values)


def _sorted(*rows):
    return sorted(rows, key=lambda row: canonical_json({"ID": row["ID"]}))


def _events(previous, current, **context):
    return list(
        iter_delta_events(previous, current, key_fields=("ID",), context=_context(**context))
    )


def test_canonical_hash_is_independent_of_mapping_order():
    assert canonical_json({"b": 2, "a": 1}) == canonical_json({"a": 1, "b": 2})
    assert row_hash({"b": 2, "a": 1}) == row_hash({"a": 1, "b": 2})


def test_canonical_values_support_decimal_and_timezone_aware_datetime():
    left = {"amount": Decimal("12.3400"), "at": datetime(2026, 1, 1, tzinfo=timezone.utc)}
    right = {"at": datetime(2026, 1, 1, tzinfo=timezone.utc), "amount": Decimal("12.34")}
    assert row_hash(left) == row_hash(right)


def test_type_tagged_hashes_do_not_collide_with_user_mapping_values():
    assert row_hash({"VALUE": Decimal("1")}) != row_hash(
        {"VALUE": {"$type": "decimal", "value": "1"}}
    )


def test_non_finite_and_naive_datetime_values_are_rejected():
    with pytest.raises(BaselineDeltaError, match="Non-finite"):
        row_hash({"value": float("nan")})
    with pytest.raises(BaselineDeltaError, match="Naive datetime"):
        row_hash({"value": datetime(2026, 1, 1)})


def test_business_key_hash_uses_declared_key_fields_only():
    first = {"ID": "001", "VALUE": 1}
    second = {"ID": "001", "VALUE": 99}
    assert business_key_hash(first, ("ID",)) == business_key_hash(second, ("ID",))
    assert business_key_hash({"ID": Decimal("1")}, ("ID",)) != business_key_hash(
        {"ID": {"$type": "decimal", "value": "1"}}, ("ID",)
    )


def test_insert_emits_one_full_after_image_event():
    events = _events([], _sorted({"ID": "A", "QTY": 4}))
    assert len(events) == 1
    event = events[0]
    assert event.operation == "INSERT"
    assert event.before_hash is None
    assert event.after_hash == row_hash({"ID": "A", "QTY": 4})
    assert event.after_image == {"ID": "A", "QTY": 4}
    assert event.changed_fields == ("ID", "QTY")


def test_update_emits_only_changed_key_and_full_after_image():
    events = _events(
        _sorted({"ID": "A", "QTY": 4, "STATUS": "OPEN"}),
        _sorted({"ID": "A", "QTY": 5, "STATUS": "OPEN"}),
    )
    assert len(events) == 1
    assert events[0].operation == "UPDATE"
    assert events[0].changed_fields == ("QTY",)
    assert events[0].after_image == {"ID": "A", "QTY": 5, "STATUS": "OPEN"}


def test_unchanged_rows_emit_no_delta():
    rows = _sorted({"ID": "A", "QTY": 4}, {"ID": "B", "QTY": 9})
    assert _events(rows, rows) == []


def test_insert_update_and_unchanged_are_merged_in_key_order():
    previous = _sorted({"ID": "A", "QTY": 1}, {"ID": "C", "QTY": 3})
    current = _sorted({"ID": "A", "QTY": 2}, {"ID": "B", "QTY": 2}, {"ID": "C", "QTY": 3})
    events = _events(previous, current)
    assert [(event.business_key["ID"], event.operation) for event in events] == [
        ("A", "UPDATE"),
        ("B", "INSERT"),
    ]


def test_previous_only_keys_do_not_become_deletes_without_authorization():
    events = _events(_sorted({"ID": "A", "QTY": 1}), [])
    assert events == []


def test_delete_requires_explicit_authorization_and_complete_scopes():
    events = _events(_sorted({"ID": "A", "QTY": 1}), [], deletes_authorized=True)
    assert len(events) == 1
    assert events[0].operation == "DELETE"
    assert events[0].before_hash == row_hash({"ID": "A", "QTY": 1})
    assert events[0].after_hash is None
    assert events[0].after_image is None


@pytest.mark.parametrize(
    "context",
    [
        {"current_scope_complete": False},
        {"previous_scope_complete": False},
        {"previous_scope_id": "different-scope"},
        {"snapshot_id": "snap-001"},
        {"source_observed_at": "2026-12-12T01:00:00"},
    ],
)
def test_incomplete_or_invalid_comparison_context_fails_closed(context):
    with pytest.raises(BaselineDeltaError):
        _events([], [], **context)


def test_scope_completeness_must_be_explicit():
    context = DeltaContext(
        source_object="RESB",
        scope_id="scope-a",
        previous_scope_id="scope-a",
        snapshot_id="snap-002",
        previous_snapshot_id="snap-001",
        schema_contract_version="v1",
        previous_schema_contract_version="v1",
        source_observed_at=OBSERVED_AT,
    )
    with pytest.raises(BaselineDeltaError, match="explicitly complete"):
        list(iter_delta_events([], [], key_fields=("ID",), context=context))


def test_schema_contract_mismatch_is_not_silently_compared():
    with pytest.raises(BaselineDeltaError, match="schema"):
        _events([], [], previous_schema_contract_version="v0")


def test_duplicate_business_keys_are_rejected():
    rows = _sorted({"ID": "A", "QTY": 1}, {"ID": "A", "QTY": 2})
    with pytest.raises(BaselineDeltaError, match="duplicate"):
        _events(rows, [])


@pytest.mark.parametrize("row", [{"QTY": 1}, {"ID": None, "QTY": 1}])
def test_missing_or_null_business_key_is_rejected(row):
    with pytest.raises(BaselineDeltaError, match="Business key"):
        _events([row], [])


def test_unsorted_input_stream_is_rejected():
    rows = [{"ID": "B"}, {"ID": "A"}]
    with pytest.raises(BaselineDeltaError, match="not sorted"):
        _events(rows, [])


def test_event_id_is_deterministic_for_retries():
    previous = _sorted({"ID": "A", "QTY": 1})
    current = _sorted({"ID": "A", "QTY": 2})
    first = _events(previous, current)[0]
    second = _events(previous, current)[0]
    assert first.event_id == second.event_id
    assert first.as_document() == second.as_document()


def test_event_identity_changes_when_scope_or_snapshot_changes():
    previous = _sorted({"ID": "A", "QTY": 1})
    current = _sorted({"ID": "A", "QTY": 2})
    baseline_id = _events(previous, current)[0].event_id
    changed_scope = _events(previous, current, scope_id="scope-b", previous_scope_id="scope-b")[
        0
    ].event_id
    changed_snapshot = _events(previous, current, snapshot_id="snap-003")[0].event_id
    assert len({baseline_id, changed_scope, changed_snapshot}) == 3


def test_baseline_documents_are_deterministic_and_keep_full_rows():
    kwargs = {
        "key_fields": ("ID",),
        "source_object": "resb",
        "scope_id": "scope-a",
        "baseline_id": "base-001",
        "snapshot_id": "snap-001",
        "schema_contract_version": "v1",
        "source_observed_at": OBSERVED_AT,
        "scope_complete": True,
    }
    rows = _sorted({"ID": "A", "QTY": 4}, {"ID": "B", "QTY": 9})
    first = list(iter_baseline_documents(rows, **kwargs))
    second = list(iter_baseline_documents(rows, **kwargs))
    assert first == second
    assert [item["source_object"] for item in first] == ["RESB", "RESB"]
    assert [item["row"]["QTY"] for item in first] == [4, 9]


def test_empty_complete_scope_produces_empty_baseline_and_no_delta():
    baseline = list(
        iter_baseline_documents(
            [],
            key_fields=("ID",),
            source_object="RESB",
            scope_id="scope-a",
            baseline_id="base-empty",
            snapshot_id="snap-empty",
            schema_contract_version="v1",
            source_observed_at=OBSERVED_AT,
            scope_complete=True,
        )
    )
    assert baseline == []
    assert _events([], []) == []


def test_baseline_rejects_incomplete_scope_and_duplicate_keys():
    kwargs = {
        "key_fields": ("ID",),
        "source_object": "RESB",
        "scope_id": "scope-a",
        "baseline_id": "base-001",
        "snapshot_id": "snap-001",
        "schema_contract_version": "v1",
        "source_observed_at": OBSERVED_AT,
        "scope_complete": False,
    }
    with pytest.raises(BaselineDeltaError, match="complete"):
        list(iter_baseline_documents([], **kwargs))
    kwargs["scope_complete"] = True
    duplicate = _sorted({"ID": "A"}, {"ID": "A"})
    with pytest.raises(BaselineDeltaError, match="duplicate"):
        list(iter_baseline_documents(duplicate, **kwargs))
