from __future__ import annotations

from dataclasses import replace

import pytest

from mes_mcp.mining.baseline_delta import DeltaContext, iter_baseline_documents, iter_delta_events
from mes_mcp.mining.baseline_delta_replay import HistoryReplayError, replay_history
from mes_mcp.mining.baseline_delta_retention import HistoryManifest, plan_retention


def _baseline(rows, *, snapshot, baseline, observed, schema="v1"):
    return list(
        iter_baseline_documents(
            rows,
            key_fields=("ID",),
            source_object="AFPO",
            scope_id="scope-replay",
            baseline_id=baseline,
            snapshot_id=snapshot,
            schema_contract_version=schema,
            source_observed_at=observed,
            scope_complete=True,
        )
    )


def _delta(previous, current, *, snapshot, previous_snapshot, observed, schema="v1", deletes=False):
    context = DeltaContext(
        source_object="AFPO",
        scope_id="scope-replay",
        previous_scope_id="scope-replay",
        snapshot_id=snapshot,
        previous_snapshot_id=previous_snapshot,
        schema_contract_version=schema,
        previous_schema_contract_version=schema,
        source_observed_at=observed,
        previous_scope_complete=True,
        current_scope_complete=True,
        deletes_authorized=deletes,
    )
    return list(iter_delta_events(previous, current, key_fields=("ID",), context=context))


def _manifest(snapshot, previous, kind, observed, count, *, baseline=None, schema="v1"):
    return HistoryManifest(
        manifest_id=f"manifest-{snapshot}",
        source_object="AFPO",
        scope_id="scope-replay",
        snapshot_id=snapshot,
        previous_snapshot_id=previous,
        history_kind=kind,
        schema_contract_version=schema,
        source_observed_at=observed,
        document_count=count,
        baseline_id=baseline,
    )


def _multi_baseline_lineage():
    rows1 = [
        {"ID": "A", "QTY": 1, "STATUS": "OPEN"},
        {"ID": "C", "QTY": 3, "STATUS": "OPEN"},
    ]
    baseline1 = _baseline(
        rows1,
        snapshot="snap-1",
        baseline="base-1",
        observed="2026-06-15T00:00:00+00:00",
    )
    rows2 = [
        {"ID": "A", "QTY": 2, "STATUS": "OPEN"},
        {"ID": "B", "QTY": 2, "STATUS": "NEW"},
        {"ID": "C", "QTY": 3, "STATUS": "OPEN"},
    ]
    events2 = _delta(
        rows1,
        rows2,
        snapshot="snap-2",
        previous_snapshot="snap-1",
        observed="2026-06-20T00:00:00+00:00",
    )
    baseline3 = _baseline(
        rows2,
        snapshot="snap-3",
        baseline="base-2",
        observed="2026-07-01T00:00:00+00:00",
        schema="v2",
    )
    rows4 = [
        {"ID": "A", "QTY": 2, "STATUS": "OPEN"},
        {"ID": "B", "QTY": 2, "STATUS": "NEW"},
        {"ID": "C", "QTY": 4, "STATUS": "OPEN"},
    ]
    events4 = _delta(
        rows2,
        rows4,
        snapshot="snap-4",
        previous_snapshot="snap-3",
        observed="2026-12-01T00:00:00+00:00",
        schema="v2",
    )
    manifests = [
        _manifest("snap-0", None, "BASELINE", "2025-12-01T00:00:00+00:00", 2, baseline="base-0"),
        _manifest("snap-pre", "snap-0", "DELTA", "2026-01-01T00:00:00+00:00", 0),
        _manifest(
            "snap-1",
            "snap-pre",
            "BASELINE",
            "2026-06-15T00:00:00+00:00",
            2,
            baseline="base-1",
        ),
        _manifest("snap-2", "snap-1", "DELTA", "2026-06-20T00:00:00+00:00", len(events2)),
        _manifest(
            "snap-3",
            "snap-2",
            "BASELINE",
            "2026-07-01T00:00:00+00:00",
            3,
            baseline="base-2",
            schema="v2",
        ),
        _manifest(
            "snap-4", "snap-3", "DELTA", "2026-12-01T00:00:00+00:00", len(events4), schema="v2"
        ),
    ]
    return manifests, {"snap-1": baseline1, "snap-3": baseline3}, events2 + events4, rows4


def test_retention_anchor_lineage_replays_exactly_to_committed_head():
    manifests, baselines, events, expected_rows = _multi_baseline_lineage()
    retention = plan_retention(
        manifests,
        source_object="AFPO",
        scope_id="scope-replay",
        head_snapshot_id="snap-4",
        head_baseline_id="base-2",
        cutoff="2026-06-15T00:00:00+00:00",
    )
    retained = [m for m in manifests if m.snapshot_id in retention.retain_snapshot_ids]
    result = replay_history(
        retained,
        baseline_documents=baselines,
        delta_events=events,
        source_object="AFPO",
        scope_id="scope-replay",
        target_snapshot_id="snap-4",
    )
    assert result.baseline_id == "base-2"
    assert result.schema_contract_version == "v2"
    assert result.applied_event_count == 3
    assert result.row_count == 3
    assert list(result.rows) == expected_rows


def test_replay_rejects_before_hash_mismatch_and_event_count_mismatch():
    manifests, baselines, events, _ = _multi_baseline_lineage()
    corrupted = [event.as_document() for event in events]
    corrupted[0]["before_hash"] = "0" * 64
    with pytest.raises(HistoryReplayError, match="before_hash"):
        replay_history(
            manifests[2:],
            baseline_documents=baselines,
            delta_events=corrupted,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )
    bad_manifest = list(manifests[2:])
    bad_manifest[1] = replace(bad_manifest[1], document_count=99)
    with pytest.raises(HistoryReplayError, match="event count mismatch"):
        replay_history(
            bad_manifest,
            baseline_documents=baselines,
            delta_events=events,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )


def test_replay_rejects_bad_event_id_and_baseline_row_hash():
    manifests, baselines, events, _ = _multi_baseline_lineage()
    bad_events = [event.as_document() for event in events]
    bad_events[0]["event_id"] = "delta_bad"
    with pytest.raises(HistoryReplayError, match="event ID"):
        replay_history(
            manifests[2:],
            baseline_documents=baselines,
            delta_events=bad_events,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )
    bad_baselines = {key: [dict(doc) for doc in value] for key, value in baselines.items()}
    bad_baselines["snap-1"][0]["row"]["QTY"] = 999
    with pytest.raises(HistoryReplayError, match="row_hash"):
        replay_history(
            manifests[2:],
            baseline_documents=bad_baselines,
            delta_events=events,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )


def test_replay_rejects_broken_lineage_and_missing_baseline_documents():
    manifests, baselines, events, _ = _multi_baseline_lineage()
    broken = list(manifests)
    broken[2] = replace(broken[2], previous_snapshot_id="wrong-predecessor")
    with pytest.raises(HistoryReplayError, match="broken or out of order"):
        replay_history(
            broken,
            baseline_documents=baselines,
            delta_events=events,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )
    with pytest.raises(HistoryReplayError, match="exactly the lineage baseline snapshots"):
        replay_history(
            manifests[2:],
            baseline_documents={"snap-1": baselines["snap-1"]},
            delta_events=events,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )


def test_delete_replay_requires_explicit_authorization():
    rows = [{"ID": "A", "QTY": 1}]
    baseline = _baseline(
        rows,
        snapshot="delete-base",
        baseline="delete-baseline",
        observed="2026-06-15T00:00:00+00:00",
    )
    events = _delta(
        rows,
        [],
        snapshot="delete-snap",
        previous_snapshot="delete-base",
        observed="2026-06-20T00:00:00+00:00",
        deletes=True,
    )
    manifests = [
        _manifest(
            "delete-base",
            None,
            "BASELINE",
            "2026-06-15T00:00:00+00:00",
            1,
            baseline="delete-baseline",
        ),
        _manifest("delete-snap", "delete-base", "DELTA", "2026-06-20T00:00:00+00:00", 1),
    ]
    args = {
        "manifests": manifests,
        "baseline_documents": {"delete-base": baseline},
        "delta_events": events,
        "source_object": "AFPO",
        "scope_id": "scope-replay",
        "target_snapshot_id": "delete-snap",
    }
    with pytest.raises(HistoryReplayError, match="explicit deletes_authorized"):
        replay_history(**args)
    result = replay_history(**args, deletes_authorized=True)
    assert result.rows == ()
    assert result.applied_event_count == 1


def test_replay_rejects_schema_change_inside_delta_and_non_durable_manifest():
    manifests, baselines, events, _ = _multi_baseline_lineage()
    bad = list(manifests)
    bad[1] = replace(bad[1], schema_contract_version="v2")
    with pytest.raises(HistoryReplayError, match="Schema changed across a DELTA"):
        replay_history(
            bad,
            baseline_documents=baselines,
            delta_events=events,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )
    bad = list(manifests)
    bad[-1] = replace(bad[-1], state="INCOMPLETE")
    with pytest.raises(HistoryReplayError, match="HISTORY_DURABLE"):
        replay_history(
            bad,
            baseline_documents=baselines,
            delta_events=events,
            source_object="AFPO",
            scope_id="scope-replay",
            target_snapshot_id="snap-4",
        )
