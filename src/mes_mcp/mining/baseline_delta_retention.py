"""Pure, fail-closed 180-day baseline/delta lineage retention planning.

The planner is dry-run only. It does not delete documents, update aliases, create ILM
policies, or call Elasticsearch. Only committed lineage reachable from the supplied
scope head can be considered for expiry; orphaned durable and failed/incomplete runs
are protected for separate reconciliation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable


class RetentionPlanningError(ValueError):
    """History lineage is insufficient or unsafe for retention planning."""


def _text(value: object, field: str, *, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise RetentionPlanningError(f"{field} must be a non-empty string")
    return value.strip()


def _timestamp(value: object, field: str) -> datetime:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise RetentionPlanningError(f"{field} must be a valid ISO-8601 timestamp") from exc
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise RetentionPlanningError(f"{field} must be a datetime or ISO-8601 string")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RetentionPlanningError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class HistoryManifest:
    manifest_id: str
    source_object: str
    scope_id: str
    snapshot_id: str
    previous_snapshot_id: str | None
    history_kind: str
    schema_contract_version: str
    source_observed_at: datetime | str
    document_count: int
    baseline_id: str | None
    state: str = "HISTORY_DURABLE"
    legal_hold: bool = False

    def validated(self) -> "HistoryManifest":
        kind = _text(self.history_kind, "history_kind")
        if kind not in {"BASELINE", "DELTA"}:
            raise RetentionPlanningError("history_kind must be BASELINE or DELTA")
        count = self.document_count
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise RetentionPlanningError("document_count must be a non-negative integer")
        state = _text(self.state, "state")
        if not isinstance(self.legal_hold, bool):
            raise RetentionPlanningError("legal_hold must be a boolean")
        if kind == "BASELINE":
            baseline = _text(self.baseline_id, "baseline_id")
        else:
            baseline = _text(self.baseline_id, "baseline_id", optional=True)
            if baseline is not None:
                raise RetentionPlanningError("DELTA manifest must not define baseline_id")
        previous = _text(self.previous_snapshot_id, "previous_snapshot_id", optional=True)
        if kind == "DELTA" and previous is None:
            raise RetentionPlanningError("DELTA manifest requires previous_snapshot_id")
        return HistoryManifest(
            manifest_id=_text(self.manifest_id, "manifest_id"),
            source_object=_text(self.source_object, "source_object").upper(),
            scope_id=_text(self.scope_id, "scope_id"),
            snapshot_id=_text(self.snapshot_id, "snapshot_id"),
            previous_snapshot_id=previous,
            history_kind=kind,
            schema_contract_version=_text(self.schema_contract_version, "schema_contract_version"),
            source_observed_at=_timestamp(self.source_observed_at, "source_observed_at"),
            document_count=count,
            baseline_id=baseline,
            state=state,
            legal_hold=self.legal_hold,
        )


@dataclass(frozen=True)
class RetentionPlan:
    source_object: str
    scope_id: str
    cutoff: datetime
    head_snapshot_id: str
    anchor_baseline_id: str
    retain_snapshot_ids: tuple[str, ...]
    retain_manifest_ids: tuple[str, ...]
    candidate_snapshot_ids: tuple[str, ...]
    candidate_manifest_ids: tuple[str, ...]
    protected_manifest_ids: tuple[str, ...]
    dry_run_only: bool = True


def retention_cutoff(*, now: datetime, window_days: int = 180) -> datetime:
    """Return a UTC cutoff; reject naive clocks and invalid retention windows."""
    current = _timestamp(now, "now")
    if isinstance(window_days, bool) or not isinstance(window_days, int) or window_days < 1:
        raise RetentionPlanningError("window_days must be a positive integer")
    return current - timedelta(days=window_days)


def plan_retention(
    manifests: Iterable[HistoryManifest],
    *,
    source_object: str,
    scope_id: str,
    head_snapshot_id: str,
    head_baseline_id: str,
    cutoff: datetime | str,
    legal_hold: bool = False,
    excluded: bool = False,
    max_candidate_manifests: int = 1000,
) -> RetentionPlan:
    """Build a deterministic dry-run plan for one scope's committed history lineage.

    The anchor is the latest complete baseline at or before cutoff. Every committed
    manifest from that anchor through the supplied head is retained. Older committed
    lineage is only a candidate; uncommitted/orphaned records are always protected.
    """
    if not isinstance(legal_hold, bool) or not isinstance(excluded, bool):
        raise RetentionPlanningError("legal_hold and excluded must be booleans")
    if (
        isinstance(max_candidate_manifests, bool)
        or not isinstance(max_candidate_manifests, int)
        or max_candidate_manifests < 1
    ):
        raise RetentionPlanningError("max_candidate_manifests must be a positive integer")
    obj = _text(source_object, "source_object").upper()
    scope = _text(scope_id, "scope_id")
    head_id = _text(head_snapshot_id, "head_snapshot_id")
    expected_head_baseline = _text(head_baseline_id, "head_baseline_id")
    cutoff_at = _timestamp(cutoff, "cutoff")

    by_snapshot: dict[str, HistoryManifest] = {}
    by_manifest: set[str] = set()
    for item in manifests:
        if not isinstance(item, HistoryManifest):
            raise RetentionPlanningError("manifests must contain HistoryManifest records")
        record = item.validated()
        if record.source_object != obj or record.scope_id != scope:
            raise RetentionPlanningError("All manifests must belong to the requested source scope")
        if record.snapshot_id in by_snapshot:
            raise RetentionPlanningError("Duplicate snapshot_id in scope manifests")
        if record.manifest_id in by_manifest:
            raise RetentionPlanningError("Duplicate manifest_id in scope manifests")
        by_snapshot[record.snapshot_id] = record
        by_manifest.add(record.manifest_id)

    if head_id not in by_snapshot:
        raise RetentionPlanningError("Committed head manifest is missing")
    head = by_snapshot[head_id]
    if head.state != "HISTORY_DURABLE":
        raise RetentionPlanningError("Committed head must reference a HISTORY_DURABLE manifest")
    if head.baseline_id != expected_head_baseline and head.history_kind == "BASELINE":
        raise RetentionPlanningError("Head baseline identity does not match the head manifest")

    reverse_chain: list[HistoryManifest] = []
    visited: set[str] = set()
    current = head
    while True:
        if current.snapshot_id in visited:
            raise RetentionPlanningError("Snapshot lineage contains a cycle")
        visited.add(current.snapshot_id)
        if current.state != "HISTORY_DURABLE":
            raise RetentionPlanningError("Committed lineage contains a non-durable manifest")
        reverse_chain.append(current)
        previous_id = current.previous_snapshot_id
        if previous_id is None:
            if current.history_kind != "BASELINE":
                raise RetentionPlanningError("Committed lineage does not terminate at a baseline")
            break
        parent = by_snapshot.get(previous_id)
        if parent is None:
            raise RetentionPlanningError(
                f"Missing predecessor manifest for snapshot {current.snapshot_id}"
            )
        if parent.snapshot_id in visited:
            raise RetentionPlanningError("Snapshot lineage contains a cycle")
        if parent.state != "HISTORY_DURABLE":
            raise RetentionPlanningError("Committed lineage predecessor is not durable")
        if current.source_observed_at < parent.source_observed_at:
            raise RetentionPlanningError("Source observation timestamps move backwards in lineage")
        if current.history_kind == "DELTA" and (
            current.schema_contract_version != parent.schema_contract_version
        ):
            raise RetentionPlanningError(
                "Schema changed across a DELTA; a new BASELINE is required"
            )
        current = parent

    chain = list(reversed(reverse_chain))
    baselines = [record for record in chain if record.history_kind == "BASELINE"]
    if not baselines:
        raise RetentionPlanningError("Committed lineage has no baseline anchor")
    if baselines[-1].baseline_id != expected_head_baseline:
        raise RetentionPlanningError(
            "Head baseline_id does not match the latest committed baseline"
        )
    if head.source_observed_at < cutoff_at:
        raise RetentionPlanningError("Committed head is older than the requested retention cutoff")

    anchors = [record for record in baselines if record.source_observed_at <= cutoff_at]
    if not anchors:
        raise RetentionPlanningError(
            "No complete baseline exists at or before the retention cutoff"
        )
    anchor = anchors[-1]
    anchor_index = chain.index(anchor)
    retained_chain = chain[anchor_index:]
    candidate_chain = chain[:anchor_index]

    # Durable records outside the committed head lineage may be crash orphans; failed,
    # incomplete and running records are also protected until separately reconciled.
    protected = sorted(
        record.manifest_id for record in by_snapshot.values() if record.snapshot_id not in visited
    )
    if legal_hold or excluded or any(record.legal_hold for record in chain):
        return RetentionPlan(
            source_object=obj,
            scope_id=scope,
            cutoff=cutoff_at,
            head_snapshot_id=head_id,
            anchor_baseline_id=anchor.baseline_id or "",
            retain_snapshot_ids=tuple(record.snapshot_id for record in chain),
            retain_manifest_ids=tuple(record.manifest_id for record in chain),
            candidate_snapshot_ids=(),
            candidate_manifest_ids=(),
            protected_manifest_ids=tuple(sorted(set(protected) | by_manifest)),
        )

    candidates = sorted(
        candidate_chain, key=lambda record: (record.source_observed_at, record.manifest_id)
    )
    if len(candidates) > max_candidate_manifests:
        raise RetentionPlanningError("Candidate manifest batch exceeds configured bound")
    return RetentionPlan(
        source_object=obj,
        scope_id=scope,
        cutoff=cutoff_at,
        head_snapshot_id=head_id,
        anchor_baseline_id=anchor.baseline_id or "",
        retain_snapshot_ids=tuple(record.snapshot_id for record in retained_chain),
        retain_manifest_ids=tuple(record.manifest_id for record in retained_chain),
        candidate_snapshot_ids=tuple(record.snapshot_id for record in candidates),
        candidate_manifest_ids=tuple(record.manifest_id for record in candidates),
        protected_manifest_ids=tuple(protected),
    )
