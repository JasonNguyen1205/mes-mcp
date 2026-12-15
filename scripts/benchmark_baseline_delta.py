#!/usr/bin/env python3
"""Synthetic, offline benchmark for baseline + change-only delta primitives."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone

from mes_mcp.mining.baseline_delta import (
    DeltaContext,
    iter_baseline_documents,
    iter_delta_events,
    row_hash,
)


def _json_bytes(value: object) -> int:
    return len(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )


def run_benchmark(*, row_count: int, change_every: int) -> dict[str, object]:
    previous_rows = [
        {
            "ID": f"{index:09d}",
            "MATERIAL": f"MAT-{index % 250:04d}",
            "PLANT": f"{index % 5:04d}",
            "QUANTITY": index % 1000,
            "UOM": "EA",
            "STATUS": "OPEN",
        }
        for index in range(row_count)
    ]
    current_rows = [
        {**row, "QUANTITY": row["QUANTITY"] + 1} if index % change_every == 0 else row.copy()
        for index, row in enumerate(previous_rows)
    ]
    observed_at = datetime(2026, 12, 12, 1, 0, tzinfo=timezone.utc)
    common = {
        "key_fields": ("ID",),
        "source_object": "SYNTHETIC",
        "scope_id": "synthetic-scope-v1",
        "schema_contract_version": "synthetic-schema-v1",
        "source_observed_at": observed_at,
    }

    started = time.perf_counter()
    baseline_documents = list(
        iter_baseline_documents(
            previous_rows,
            baseline_id="synthetic-baseline-001",
            snapshot_id="synthetic-snapshot-001",
            scope_complete=True,
            **common,
        )
    )
    baseline_seconds = time.perf_counter() - started
    current_full_snapshot_documents = list(
        iter_baseline_documents(
            current_rows,
            baseline_id="synthetic-full-snapshot-002",
            snapshot_id="synthetic-snapshot-002",
            scope_complete=True,
            **common,
        )
    )

    context = DeltaContext(
        source_object="SYNTHETIC",
        scope_id="synthetic-scope-v1",
        previous_scope_id="synthetic-scope-v1",
        snapshot_id="synthetic-snapshot-002",
        previous_snapshot_id="synthetic-snapshot-001",
        schema_contract_version="synthetic-schema-v1",
        previous_schema_contract_version="synthetic-schema-v1",
        source_observed_at=observed_at,
        previous_scope_complete=True,
        current_scope_complete=True,
    )
    started = time.perf_counter()
    delta_events = list(
        iter_delta_events(previous_rows, current_rows, key_fields=("ID",), context=context)
    )
    diff_seconds = time.perf_counter() - started

    started = time.perf_counter()
    reconstructed = {row["ID"]: dict(row) for row in previous_rows}
    for event in delta_events:
        key = event.business_key["ID"]
        if event.operation == "DELETE":
            reconstructed.pop(key, None)
        else:
            reconstructed[key] = dict(event.after_image or {})
    reconstructed_rows = [reconstructed[key] for key in sorted(reconstructed)]
    replay_seconds = time.perf_counter() - started

    if [row_hash(row) for row in reconstructed_rows] != [row_hash(row) for row in current_rows]:
        raise RuntimeError(
            "Synthetic replay did not reconstruct the independently generated current snapshot"
        )

    baseline_bytes = _json_bytes(baseline_documents)
    delta_documents = [event.as_document() for event in delta_events]
    delta_bytes = _json_bytes(delta_documents)
    patch_documents = []
    for event, document in zip(delta_events, delta_documents, strict=True):
        patch_document = {key: value for key, value in document.items() if key != "after_image"}
        patch_document["after_patch"] = (
            {field: event.after_image[field] for field in event.changed_fields}
            if event.after_image is not None
            else None
        )
        patch_documents.append(patch_document)
    patch_delta_bytes = _json_bytes(patch_documents)
    full_two_snapshot_bytes = baseline_bytes + _json_bytes(current_full_snapshot_documents)
    hybrid_bytes = baseline_bytes + delta_bytes
    return {
        "profile": "SYNTHETIC_OFFLINE_ONLY",
        "row_count": row_count,
        "change_every_n_rows": change_every,
        "changed_rows": len(delta_events),
        "unchanged_rows": row_count - len(delta_events),
        "baseline_generation_seconds": round(baseline_seconds, 6),
        "diff_generation_seconds": round(diff_seconds, 6),
        "replay_seconds": round(replay_seconds, 6),
        "baseline_json_bytes": baseline_bytes,
        "delta_json_bytes": delta_bytes,
        "patch_delta_json_bytes": patch_delta_bytes,
        "patch_to_after_image_delta_ratio": round(patch_delta_bytes / delta_bytes, 6)
        if delta_bytes
        else 0,
        "hybrid_json_bytes": hybrid_bytes,
        "two_full_snapshots_json_bytes": full_two_snapshot_bytes,
        "comparison_note": "Both alternatives include equivalent per-row identity and provenance metadata; synthetic JSON bytes are not an Elasticsearch capacity forecast.",
        "hybrid_to_two_full_snapshot_ratio": round(hybrid_bytes / full_two_snapshot_bytes, 6)
        if full_two_snapshot_bytes
        else 0,
        "replay_matches_independent_current_snapshot": True,
        "production_data_used": False,
        "persistence_used": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=10_000)
    parser.add_argument("--change-every", type=int, default=100)
    args = parser.parse_args()
    if args.rows < 1 or args.change_every < 1:
        parser.error("--rows and --change-every must be positive integers")
    print(json.dumps(run_benchmark(row_count=args.rows, change_every=args.change_every), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
