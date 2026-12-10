"""Offline planning primitives for safe Elasticsearch snapshot retention.

This module deliberately has no Elasticsearch client and performs no deletion.
A future executor must separately obtain approval, backup/restore evidence, and
an explicit policy before translating a plan into delete-by-query operations.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence


_COMPLETED_STATUSES = frozenset({"COMPLETED_EMPTY", "COMPLETED_WITH_ROWS"})


@dataclass(frozen=True)
class SnapshotRetentionPolicy:
    """Explicit retention limits; there are no implicit production defaults."""

    max_age_days: int
    keep_latest_completed: int = 2
    max_deletions_per_run: int = 100

    def __post_init__(self) -> None:
        if not isinstance(self.max_age_days, int) or isinstance(self.max_age_days, bool) or self.max_age_days < 1:
            raise ValueError("max_age_days must be a positive integer")
        if not isinstance(self.keep_latest_completed, int) or isinstance(self.keep_latest_completed, bool) or self.keep_latest_completed < 2:
            raise ValueError("keep_latest_completed must be an integer of at least 2 for comparison history")
        if not isinstance(self.max_deletions_per_run, int) or isinstance(self.max_deletions_per_run, bool) or self.max_deletions_per_run < 1:
            raise ValueError("max_deletions_per_run must be a positive integer")


def _parse_aware_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    else:
        raise ValueError("timestamp is missing or invalid")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def plan_snapshot_retention(
    scope_status_records: Sequence[Mapping[str, Any]],
    *,
    policy: SnapshotRetentionPolicy,
    as_of: datetime,
) -> dict[str, Any]:
    """Build a deterministic, deletion-only candidate plan from completed scopes.

    Only snapshots explicitly represented by COMPLETED_EMPTY or
    COMPLETED_WITH_ROWS metadata can become candidates. The newest configured
    number of completed snapshots per (object, scope) are always retained.
    Malformed, duplicated, incomplete, and future-dated metadata fails closed.
    The function is pure and never contacts Elasticsearch or performs writes.
    """
    now = _parse_aware_datetime(as_of)
    cutoff = now - timedelta(days=policy.max_age_days)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    malformed: dict[tuple[str, str], str] = {}

    for record in scope_status_records:
        status = str(record.get("scope_status", "")).upper()
        if status not in _COMPLETED_STATUSES:
            # Incomplete/failed/unknown records are never deletion authority.
            continue
        object_name = str(record.get("source_object", "")).strip().upper()
        scope_id = str(record.get("scope_id") or record.get("_index_scope_id") or "").strip()
        snapshot_id = str(record.get("_snapshot_id") or "").strip()
        key = (object_name, scope_id)
        if not object_name or not scope_id or not snapshot_id:
            malformed[key] = "completed metadata is missing object, scope, or snapshot identity"
            continue
        try:
            indexed_at = _parse_aware_datetime(record.get("_indexed_at"))
        except (TypeError, ValueError):
            malformed[key] = "completed metadata has an invalid _indexed_at timestamp"
            continue
        if indexed_at > now:
            malformed[key] = "completed metadata is future-dated"
            continue
        grouped.setdefault(key, []).append({
            "source_object": object_name,
            "scope_id": scope_id,
            "snapshot_id": snapshot_id,
            "indexed_at": indexed_at,
            "scope_status": status,
        })

    candidates: list[dict[str, Any]] = []
    skipped_scopes: list[dict[str, str]] = []
    retained_scopes: list[dict[str, Any]] = []

    for key in sorted(set(grouped) | set(malformed)):
        object_name, scope_id = key
        if key in malformed:
            skipped_scopes.append({
                "source_object": object_name,
                "scope_id": scope_id,
                "reason": malformed[key],
            })
            continue
        snapshots = grouped[key]
        snapshot_ids = [item["snapshot_id"] for item in snapshots]
        if len(snapshot_ids) != len(set(snapshot_ids)):
            skipped_scopes.append({
                "source_object": object_name,
                "scope_id": scope_id,
                "reason": "duplicate completed snapshot metadata; scope is ambiguous",
            })
            continue

        ordered = sorted(
            snapshots,
            key=lambda item: (item["indexed_at"], item["snapshot_id"]),
            reverse=True,
        )
        retained = ordered[:policy.keep_latest_completed]
        retained_ids = {item["snapshot_id"] for item in retained}
        retained_scopes.append({
            "source_object": object_name,
            "scope_id": scope_id,
            "retained_snapshot_ids": [item["snapshot_id"] for item in retained],
        })
        for item in ordered[policy.keep_latest_completed:]:
            if item["indexed_at"] < cutoff and item["snapshot_id"] not in retained_ids:
                candidates.append({
                    "source_object": object_name,
                    "scope_id": scope_id,
                    "snapshot_id": item["snapshot_id"],
                    "indexed_at": item["indexed_at"].isoformat(),
                    "reason": "older_than_retention_and_outside_keep_latest_window",
                })

    candidates.sort(key=lambda item: (
        item["indexed_at"], item["source_object"], item["scope_id"], item["snapshot_id"],
    ))
    selected = candidates[:policy.max_deletions_per_run]
    deferred = candidates[policy.max_deletions_per_run:]

    return {
        "mode": "OFFLINE_PLAN_ONLY",
        "as_of": now.isoformat(),
        "cutoff": cutoff.isoformat(),
        "policy": {
            "max_age_days": policy.max_age_days,
            "keep_latest_completed": policy.keep_latest_completed,
            "max_deletions_per_run": policy.max_deletions_per_run,
        },
        "scope_count": len(grouped),
        "retained_scopes": retained_scopes,
        "delete_candidates": selected,
        "deferred_candidates": deferred,
        "skipped_scopes": skipped_scopes,
        "deletion_executed": False,
    }
