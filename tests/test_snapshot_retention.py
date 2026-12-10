from __future__ import annotations

from datetime import datetime, timezone

import pytest

from mes_mcp.mining.snapshot_retention import (
    SnapshotRetentionPolicy,
    plan_snapshot_retention,
)


AS_OF = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)


def _status(snapshot_id: str, indexed_at: str, *, scope: str = "scope-a",
            status: str = "COMPLETED_WITH_ROWS") -> dict[str, str]:
    return {
        "source_object": "RESB",
        "scope_id": scope,
        "_snapshot_id": snapshot_id,
        "_indexed_at": indexed_at,
        "scope_status": status,
    }


def test_retention_keeps_two_latest_completed_snapshots_even_when_old():
    records = [
        _status("oldest", "2026-10-01T00:00:00Z"),
        _status("middle", "2026-10-15T00:00:00Z"),
        _status("latest", "2026-11-01T00:00:00Z"),
    ]

    plan = plan_snapshot_retention(
        records,
        policy=SnapshotRetentionPolicy(max_age_days=30),
        as_of=AS_OF,
    )

    assert [item["snapshot_id"] for item in plan["delete_candidates"]] == ["oldest"]
    assert plan["retained_scopes"][0]["retained_snapshot_ids"] == ["latest", "middle"]
    assert plan["deletion_executed"] is False
    assert plan["mode"] == "OFFLINE_PLAN_ONLY"


def test_completed_empty_snapshot_is_valid_retention_evidence():
    records = [
        _status("old-empty", "2026-09-01T00:00:00Z", status="COMPLETED_EMPTY"),
        _status("new-a", "2026-11-01T00:00:00Z"),
        _status("new-b", "2026-11-02T00:00:00Z"),
    ]

    plan = plan_snapshot_retention(
        records,
        policy=SnapshotRetentionPolicy(max_age_days=30),
        as_of=AS_OF,
    )

    assert [item["snapshot_id"] for item in plan["delete_candidates"]] == ["old-empty"]


def test_incomplete_and_unknown_snapshots_are_never_deletion_authority():
    records = [
        _status("old-complete", "2026-09-01T00:00:00Z"),
        _status("failed", "2026-09-02T00:00:00Z", status="FAILED"),
        _status("running", "2026-09-03T00:00:00Z", status="RUNNING"),
        _status("unknown", "2026-09-04T00:00:00Z", status="UNKNOWN"),
        _status("newer-a", "2026-11-01T00:00:00Z"),
        _status("newer-b", "2026-11-02T00:00:00Z"),
    ]

    plan = plan_snapshot_retention(
        records,
        policy=SnapshotRetentionPolicy(max_age_days=30),
        as_of=AS_OF,
    )

    assert [item["snapshot_id"] for item in plan["delete_candidates"]] == ["old-complete"]


def test_malformed_completed_metadata_fails_closed_for_its_scope():
    records = [
        _status("old", "2026-09-01T00:00:00Z"),
        _status("bad-time", "not-a-date"),
        _status("new-a", "2026-11-01T00:00:00Z"),
        _status("new-b", "2026-11-02T00:00:00Z"),
    ]

    plan = plan_snapshot_retention(
        records,
        policy=SnapshotRetentionPolicy(max_age_days=30),
        as_of=AS_OF,
    )

    assert plan["delete_candidates"] == []
    assert plan["skipped_scopes"][0]["scope_id"] == "scope-a"


def test_duplicate_completed_snapshot_metadata_fails_closed():
    records = [
        _status("duplicate", "2026-09-01T00:00:00Z"),
        _status("duplicate", "2026-09-01T00:00:00Z"),
        _status("new-a", "2026-11-01T00:00:00Z"),
        _status("new-b", "2026-11-02T00:00:00Z"),
    ]

    plan = plan_snapshot_retention(
        records,
        policy=SnapshotRetentionPolicy(max_age_days=30),
        as_of=AS_OF,
    )

    assert plan["delete_candidates"] == []
    assert "duplicate" in plan["skipped_scopes"][0]["reason"]


def test_future_dated_completed_metadata_fails_closed():
    records = [
        _status("future", "2026-12-12T00:00:00Z"),
        _status("new-a", "2026-11-01T00:00:00Z"),
        _status("new-b", "2026-11-02T00:00:00Z"),
    ]

    plan = plan_snapshot_retention(
        records,
        policy=SnapshotRetentionPolicy(max_age_days=30),
        as_of=AS_OF,
    )

    assert plan["delete_candidates"] == []
    assert "future-dated" in plan["skipped_scopes"][0]["reason"]


def test_retention_is_scoped_by_object_and_scope():
    records = [
        _status("resb-old", "2026-09-01T00:00:00Z", scope="resb-a"),
        _status("resb-new-a", "2026-11-01T00:00:00Z", scope="resb-a"),
        _status("resb-new-b", "2026-11-02T00:00:00Z", scope="resb-a"),
        _status("ekpo-old", "2026-09-01T00:00:00Z", scope="ekpo-a"),
        _status("ekpo-new-a", "2026-11-01T00:00:00Z", scope="ekpo-a"),
        _status("ekpo-new-b", "2026-11-02T00:00:00Z", scope="ekpo-a"),
    ]
    records[-3:] = [{**item, "source_object": "EKPO"} for item in records[-3:]]

    plan = plan_snapshot_retention(
        records,
        policy=SnapshotRetentionPolicy(max_age_days=30),
        as_of=AS_OF,
    )

    assert {
        (item["source_object"], item["scope_id"], item["snapshot_id"])
        for item in plan["delete_candidates"]
    } == {
        ("RESB", "resb-a", "resb-old"),
        ("EKPO", "ekpo-a", "ekpo-old"),
    }


def test_deletion_batch_is_bounded_and_deterministic():
    records = []
    for index in range(4):
        records.extend([
            _status(f"old-{index}", f"2026-08-{index + 1:02d}T00:00:00Z", scope=f"scope-{index}"),
            _status(f"new-a-{index}", "2026-11-01T00:00:00Z", scope=f"scope-{index}"),
            _status(f"new-b-{index}", "2026-11-02T00:00:00Z", scope=f"scope-{index}"),
        ])

    policy = SnapshotRetentionPolicy(max_age_days=30, max_deletions_per_run=2)
    first = plan_snapshot_retention(records, policy=policy, as_of=AS_OF)
    second = plan_snapshot_retention(records, policy=policy, as_of=AS_OF)

    assert len(first["delete_candidates"]) == 2
    assert len(first["deferred_candidates"]) == 2
    assert first == second


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_age_days": 0},
        {"max_age_days": -1},
        {"max_age_days": 30, "keep_latest_completed": 1},
        {"max_age_days": 30, "max_deletions_per_run": 0},
        {"max_age_days": True},
        {"max_age_days": 30, "keep_latest_completed": 2.5},
    ],
)
def test_invalid_retention_policy_is_rejected(kwargs):
    with pytest.raises(ValueError):
        SnapshotRetentionPolicy(**kwargs)


def test_as_of_must_be_timezone_aware():
    with pytest.raises(ValueError, match="timezone"):
        plan_snapshot_retention(
            [],
            policy=SnapshotRetentionPolicy(max_age_days=30),
            as_of=datetime(2026, 12, 11),
        )
