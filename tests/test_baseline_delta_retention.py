from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from mes_mcp.mining.baseline_delta_retention import (
    HistoryManifest,
    RetentionPlanningError,
    plan_retention,
    retention_cutoff,
)

UTC = timezone.utc
CUTOFF = datetime(2026, 6, 15, tzinfo=UTC)


def _manifest(
    snapshot: str,
    observed: str,
    *,
    kind: str = "DELTA",
    previous: str | None,
    baseline: str | None = None,
    schema: str = "v1",
    state: str = "HISTORY_DURABLE",
    manifest_id: str | None = None,
) -> HistoryManifest:
    return HistoryManifest(
        manifest_id=manifest_id or f"manifest-{snapshot}",
        source_object="AFPO",
        scope_id="scope-a",
        snapshot_id=snapshot,
        previous_snapshot_id=previous,
        history_kind=kind,
        schema_contract_version=schema,
        source_observed_at=observed,
        document_count=0 if kind == "DELTA" else 10,
        baseline_id=baseline,
        state=state,
    )


def _lineage():
    return [
        _manifest(
            "base-0",
            "2025-12-01T00:00:00+00:00",
            kind="BASELINE",
            previous=None,
            baseline="baseline-0",
        ),
        _manifest("delta-0", "2026-01-01T00:00:00+00:00", previous="base-0"),
        _manifest(
            "base-1",
            "2026-05-15T00:00:00+00:00",
            kind="BASELINE",
            previous="delta-0",
            baseline="baseline-1",
        ),
        _manifest("delta-1", "2026-06-20T00:00:00+00:00", previous="base-1"),
        _manifest(
            "base-2",
            "2026-07-01T00:00:00+00:00",
            kind="BASELINE",
            previous="delta-1",
            baseline="baseline-2",
            schema="v2",
        ),
        _manifest("delta-2", "2026-12-01T00:00:00+00:00", previous="base-2", schema="v2"),
    ]


def _plan(manifests=None, **overrides):
    args = {
        "source_object": "AFPO",
        "scope_id": "scope-a",
        "head_snapshot_id": "delta-2",
        "head_baseline_id": "baseline-2",
        "cutoff": CUTOFF,
    }
    args.update(overrides)
    return plan_retention(_lineage() if manifests is None else manifests, **args)


def test_retention_keeps_latest_baseline_at_or_before_cutoff_and_all_dependents():
    plan = _plan()
    assert plan.anchor_baseline_id == "baseline-1"
    assert plan.retain_snapshot_ids == ("base-1", "delta-1", "base-2", "delta-2")
    assert plan.candidate_snapshot_ids == ("base-0", "delta-0")
    assert plan.candidate_manifest_ids == ("manifest-base-0", "manifest-delta-0")
    assert plan.dry_run_only is True


def test_orphan_durable_and_incomplete_runs_are_protected_not_delete_candidates():
    records = _lineage() + [
        _manifest("orphan", "2026-06-25T00:00:00+00:00", previous="base-1"),
        _manifest("partial", "2026-06-26T00:00:00+00:00", previous="base-1", state="INCOMPLETE"),
    ]
    plan = _plan(records)
    assert plan.protected_manifest_ids == ("manifest-orphan", "manifest-partial")
    assert "orphan" not in plan.candidate_snapshot_ids
    assert "partial" not in plan.candidate_snapshot_ids


def test_legal_hold_and_scope_exclusion_disable_all_delete_candidates():
    held = _plan(legal_hold=True)
    excluded = _plan(excluded=True)
    assert held.candidate_manifest_ids == ()
    assert held.protected_manifest_ids == tuple(sorted(record.manifest_id for record in _lineage()))
    assert excluded.candidate_snapshot_ids == ()


def test_latest_baseline_before_cutoff_is_required():
    records = [
        _manifest(
            "base-new",
            "2026-07-01T00:00:00+00:00",
            kind="BASELINE",
            previous=None,
            baseline="b-new",
        )
    ]
    with pytest.raises(RetentionPlanningError, match="at or before"):
        _plan(records, head_snapshot_id="base-new", head_baseline_id="b-new")


def test_missing_head_or_predecessor_fails_closed():
    with pytest.raises(RetentionPlanningError, match="head manifest is missing"):
        _plan(_lineage()[:-1])
    records = _lineage()
    records[-1] = _manifest("delta-2", "2026-12-01T00:00:00+00:00", previous="missing", schema="v2")
    with pytest.raises(RetentionPlanningError, match="Missing predecessor"):
        _plan(records)


def test_delta_schema_change_without_new_baseline_fails_closed():
    records = _lineage()
    records[-1] = _manifest("delta-2", "2026-12-01T00:00:00+00:00", previous="base-2", schema="v3")
    with pytest.raises(RetentionPlanningError, match="Schema changed"):
        _plan(records)


def test_duplicate_snapshot_and_manifest_ids_fail_closed():
    records = _lineage() + [
        _manifest(
            "delta-2",
            "2026-12-02T00:00:00+00:00",
            previous="base-2",
            schema="v2",
            manifest_id="manifest-duplicate",
        )
    ]
    with pytest.raises(RetentionPlanningError, match="Duplicate snapshot_id"):
        _plan(records)
    records = _lineage()
    records[-1] = _manifest(
        "delta-3",
        "2026-12-02T00:00:00+00:00",
        previous="delta-2",
        schema="v2",
        manifest_id="manifest-delta-1",
    )
    with pytest.raises(RetentionPlanningError, match="Duplicate manifest_id"):
        _plan(records, head_snapshot_id="delta-3")


def test_backwards_timestamps_and_wrong_head_baseline_fail_closed():
    records = _lineage()
    records[-1] = _manifest("delta-2", "2026-05-01T00:00:00+00:00", previous="base-2", schema="v2")
    with pytest.raises(RetentionPlanningError, match="move backwards"):
        _plan(records)
    with pytest.raises(RetentionPlanningError, match="latest committed baseline"):
        _plan(head_baseline_id="wrong-baseline")


def test_head_older_than_cutoff_and_uncommitted_head_are_rejected():
    records = [
        _manifest(
            "base-old",
            "2026-01-01T00:00:00+00:00",
            kind="BASELINE",
            previous=None,
            baseline="b-old",
        )
    ]
    with pytest.raises(RetentionPlanningError, match="older than"):
        _plan(records, head_snapshot_id="base-old", head_baseline_id="b-old")
    records = [
        _manifest(
            "base-new",
            "2026-12-01T00:00:00+00:00",
            kind="BASELINE",
            previous=None,
            baseline="b-new",
            state="INCOMPLETE",
        )
    ]
    with pytest.raises(RetentionPlanningError, match="HISTORY_DURABLE"):
        _plan(records, head_snapshot_id="base-new", head_baseline_id="b-new")


def test_candidate_batch_is_bounded_and_cutoff_requires_timezone():
    with pytest.raises(RetentionPlanningError, match="batch exceeds"):
        _plan(max_candidate_manifests=1)
    with pytest.raises(RetentionPlanningError, match="timezone"):
        _plan(cutoff=datetime(2026, 6, 15))


def test_retention_cutoff_uses_utc_and_validates_window():
    now = datetime(2026, 12, 12, 7, 0, tzinfo=timezone(timedelta(hours=7)))
    assert retention_cutoff(now=now, window_days=180) == datetime(2026, 6, 15, 0, 0, tzinfo=UTC)
    with pytest.raises(RetentionPlanningError, match="positive integer"):
        retention_cutoff(now=now, window_days=0)


def test_manifest_level_legal_hold_protects_the_entire_dependency_chain():
    records = _lineage()
    records[2] = replace(records[2], legal_hold=True)
    plan = _plan(records)
    assert plan.candidate_snapshot_ids == ()
    assert plan.retain_snapshot_ids == tuple(record.snapshot_id for record in records)
    assert set(plan.protected_manifest_ids) == {record.manifest_id for record in records}


def test_cyclic_lineage_fails_closed():
    records = [
        _manifest(
            "base-cycle",
            "2026-05-15T00:00:00+00:00",
            kind="BASELINE",
            previous="delta-cycle",
            baseline="b-cycle",
        ),
        _manifest("delta-cycle", "2026-06-20T00:00:00+00:00", previous="base-cycle"),
    ]
    with pytest.raises(RetentionPlanningError, match="cycle"):
        _plan(records, head_snapshot_id="delta-cycle", head_baseline_id="b-cycle")
