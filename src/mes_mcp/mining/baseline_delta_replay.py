"""Deterministic, fail-closed replay of committed baseline/delta history.

The replay engine is pure Python. Callers provide the already-selected retained
manifest lineage, baseline row documents and delta event documents. It performs no
Elasticsearch or source-system I/O.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from mes_mcp.mining.baseline_delta import canonical_json, row_hash
from mes_mcp.mining.baseline_delta_retention import HistoryManifest, RetentionPlanningError


class HistoryReplayError(ValueError):
    """Committed history cannot be safely replayed to the requested snapshot."""


@dataclass(frozen=True)
class ReplayResult:
    source_object: str
    scope_id: str
    target_snapshot_id: str
    baseline_id: str
    schema_contract_version: str
    rows: tuple[Mapping[str, Any], ...]
    applied_event_count: int

    @property
    def row_count(self) -> int:
        return len(self.rows)


def _timestamp(value: Any, field: str) -> datetime:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise HistoryReplayError(f"{field} must be a valid ISO-8601 timestamp") from exc
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise HistoryReplayError(f"{field} must be a datetime or ISO-8601 string")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise HistoryReplayError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise HistoryReplayError(f"{field} must be a non-empty string")
    return value.strip()


def _event_document(event: Any) -> Mapping[str, Any]:
    document = event.as_document() if hasattr(event, "as_document") else event
    if not isinstance(document, Mapping):
        raise HistoryReplayError("Delta events must be mappings or DeltaEvent records")
    return dict(document)


def _expected_event_id(document: Mapping[str, Any]) -> str:
    identity = {
        "source_object": document["source_object"],
        "scope_id": document["scope_id"],
        "snapshot_id": document["snapshot_id"],
        "business_key_hash": document["business_key_hash"],
    }
    digest = hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest()
    return f"delta_{digest}"


def _expected_baseline_id(document: Mapping[str, Any]) -> str:
    identity = {
        "source_object": document["source_object"],
        "scope_id": document["scope_id"],
        "baseline_id": document["baseline_id"],
        "business_key_hash": document["business_key_hash"],
    }
    digest = hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest()
    return f"baseline_{digest}"


def _validate_key_image(
    business_key: Mapping[str, Any], row: Mapping[str, Any], *, field: str
) -> None:
    if not business_key:
        raise HistoryReplayError(f"{field} business_key must not be empty")
    for key, value in business_key.items():
        if key not in row or row[key] != value:
            raise HistoryReplayError(f"{field} business_key does not match the row image")


def replay_history(
    manifests: Sequence[HistoryManifest],
    *,
    baseline_documents: Mapping[str, Iterable[Mapping[str, Any]]],
    delta_events: Iterable[Any],
    source_object: str,
    scope_id: str,
    target_snapshot_id: str,
    deletes_authorized: bool = False,
) -> ReplayResult:
    """Replay one ordered, durable lineage from its first supplied baseline to head.

    The first baseline may itself point to an older snapshot outside the retained
    window: a complete baseline is a valid replay anchor. Every later manifest must
    link exactly to the previous supplied snapshot. A later BASELINE resets state and
    permits a schema-contract change; DELTA never does.
    """
    if not isinstance(deletes_authorized, bool):
        raise HistoryReplayError("deletes_authorized must be a boolean")
    if not isinstance(manifests, Sequence) or not manifests:
        raise HistoryReplayError("At least one committed manifest is required")
    obj = _required_text(source_object, "source_object").upper()
    scope = _required_text(scope_id, "scope_id")
    target = _required_text(target_snapshot_id, "target_snapshot_id")

    validated: list[HistoryManifest] = []
    seen_snapshots: set[str] = set()
    seen_manifests: set[str] = set()
    previous: HistoryManifest | None = None
    for item in manifests:
        if not isinstance(item, HistoryManifest):
            raise HistoryReplayError("manifests must contain HistoryManifest records")
        try:
            record = item.validated()
        except RetentionPlanningError as exc:
            raise HistoryReplayError(str(exc)) from exc
        if record.state != "HISTORY_DURABLE":
            raise HistoryReplayError("Replay lineage must contain only HISTORY_DURABLE manifests")
        if record.source_object != obj or record.scope_id != scope:
            raise HistoryReplayError("Manifest source/scope does not match replay request")
        if record.snapshot_id in seen_snapshots or record.manifest_id in seen_manifests:
            raise HistoryReplayError("Duplicate snapshot or manifest ID in replay lineage")
        if previous is None:
            if record.history_kind != "BASELINE":
                raise HistoryReplayError("Replay lineage must start with a BASELINE anchor")
        else:
            if record.previous_snapshot_id != previous.snapshot_id:
                raise HistoryReplayError("Manifest lineage is broken or out of order")
            if record.source_observed_at < previous.source_observed_at:
                raise HistoryReplayError("Source observation timestamps move backwards")
            if record.history_kind == "DELTA" and (
                record.schema_contract_version != previous.schema_contract_version
            ):
                raise HistoryReplayError("Schema changed across a DELTA; a BASELINE is required")
        seen_snapshots.add(record.snapshot_id)
        seen_manifests.add(record.manifest_id)
        validated.append(record)
        previous = record

    if validated[-1].snapshot_id != target:
        raise HistoryReplayError("target_snapshot_id must be the final supplied manifest")
    baseline_snapshots = {
        record.snapshot_id for record in validated if record.history_kind == "BASELINE"
    }
    delta_snapshots = {record.snapshot_id for record in validated if record.history_kind == "DELTA"}
    if set(baseline_documents) != baseline_snapshots:
        raise HistoryReplayError(
            "baseline_documents must contain exactly the lineage baseline snapshots"
        )

    events_by_snapshot: dict[str, list[Mapping[str, Any]]] = {
        snapshot_id: [] for snapshot_id in delta_snapshots
    }
    for raw_event in delta_events:
        event = _event_document(raw_event)
        snapshot = _required_text(event.get("snapshot_id"), "event.snapshot_id")
        if snapshot not in events_by_snapshot:
            raise HistoryReplayError(
                "Delta event references a snapshot outside the supplied DELTA lineage"
            )
        events_by_snapshot[snapshot].append(event)

    state: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    applied_events = 0
    active_baseline_id = ""
    active_schema = ""

    for record in validated:
        observed = record.source_observed_at
        if record.history_kind == "BASELINE":
            documents = list(baseline_documents[record.snapshot_id])
            if len(documents) != record.document_count:
                raise HistoryReplayError(
                    f"Baseline document count mismatch for {record.snapshot_id}: "
                    f"expected={record.document_count}, actual={len(documents)}"
                )
            next_state: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
            for raw_document in documents:
                if not isinstance(raw_document, Mapping):
                    raise HistoryReplayError("Baseline documents must be mappings")
                document = dict(raw_document)
                document.pop("document_id", None)
                if (
                    document.get("source_object") != obj
                    or document.get("scope_id") != scope
                    or document.get("baseline_id") != record.baseline_id
                    or document.get("snapshot_id") != record.snapshot_id
                    or document.get("schema_contract_version") != record.schema_contract_version
                    or _timestamp(document.get("source_observed_at"), "baseline.source_observed_at")
                    != observed
                ):
                    raise HistoryReplayError("Baseline document identity/contract mismatch")
                key_hash = _required_text(document.get("business_key_hash"), "business_key_hash")
                if not re.fullmatch(r"[0-9a-f]{64}", key_hash):
                    raise HistoryReplayError(
                        "Baseline business_key_hash must be a SHA-256 hex digest"
                    )
                business_key = document.get("business_key")
                row = document.get("row")
                if not isinstance(business_key, Mapping) or not isinstance(row, Mapping):
                    raise HistoryReplayError(
                        "Baseline document requires business_key and row mappings"
                    )
                if document.get("row_hash") != row_hash(row):
                    raise HistoryReplayError("Baseline row_hash does not match its row image")
                _validate_key_image(business_key, row, field="Baseline")
                expected_id = _expected_baseline_id(document)
                if (
                    raw_document.get("document_id") is not None
                    and raw_document["document_id"] != expected_id
                ):
                    raise HistoryReplayError("Baseline document ID is not deterministic")
                if key_hash in next_state:
                    raise HistoryReplayError("Duplicate business key in baseline snapshot")
                next_state[key_hash] = (dict(business_key), dict(row))
            state = next_state
            active_baseline_id = record.baseline_id or ""
            active_schema = record.schema_contract_version
            continue

        events = events_by_snapshot[record.snapshot_id]
        if len(events) != record.document_count:
            raise HistoryReplayError(
                f"Delta event count mismatch for {record.snapshot_id}: "
                f"expected={record.document_count}, actual={len(events)}"
            )
        seen_keys: set[str] = set()
        for event in sorted(events, key=lambda item: str(item.get("event_id", ""))):
            if (
                event.get("source_object") != obj
                or event.get("scope_id") != scope
                or event.get("snapshot_id") != record.snapshot_id
                or event.get("previous_snapshot_id") != record.previous_snapshot_id
                or event.get("schema_contract_version") != record.schema_contract_version
                or _timestamp(event.get("source_observed_at"), "event.source_observed_at")
                != observed
            ):
                raise HistoryReplayError("Delta event identity/contract mismatch")
            key_hash = _required_text(event.get("business_key_hash"), "business_key_hash")
            if not re.fullmatch(r"[0-9a-f]{64}", key_hash):
                raise HistoryReplayError("Delta business_key_hash must be a SHA-256 hex digest")
            if key_hash in seen_keys:
                raise HistoryReplayError("More than one event for a business key in one snapshot")
            seen_keys.add(key_hash)
            business_key = event.get("business_key")
            if not isinstance(business_key, Mapping):
                raise HistoryReplayError("Delta event requires its original business_key")
            event_id = _required_text(event.get("event_id"), "event_id")
            if event_id != _expected_event_id(event):
                raise HistoryReplayError("Delta event ID is not deterministic")
            operation = event.get("operation")
            current = state.get(key_hash)
            before_hash = event.get("before_hash")
            after_hash = event.get("after_hash")
            after_image = event.get("after_image")
            changed_fields = event.get("changed_fields")
            if not isinstance(changed_fields, (list, tuple)) or any(
                not isinstance(field, str) or not field for field in changed_fields
            ):
                raise HistoryReplayError("changed_fields must be a sequence of non-empty strings")
            if list(changed_fields) != sorted(set(changed_fields)):
                raise HistoryReplayError("changed_fields must be unique and sorted")

            if operation == "INSERT":
                if (
                    current is not None
                    or before_hash is not None
                    or not isinstance(after_image, Mapping)
                ):
                    raise HistoryReplayError(
                        "INSERT requires a missing key, no before_hash and an after_image"
                    )
                if after_hash != row_hash(after_image):
                    raise HistoryReplayError("INSERT after_hash does not match after_image")
                _validate_key_image(business_key, after_image, field="INSERT")
                if list(changed_fields) != sorted(after_image):
                    raise HistoryReplayError(
                        "INSERT changed_fields must list every after-image field"
                    )
                state[key_hash] = (dict(business_key), dict(after_image))
            elif operation == "UPDATE":
                if current is None or not isinstance(after_image, Mapping):
                    raise HistoryReplayError(
                        "UPDATE requires an existing key and a full after_image"
                    )
                old_row = current[1]
                if before_hash != row_hash(old_row):
                    raise HistoryReplayError(
                        "UPDATE before_hash does not match current replay state"
                    )
                if after_hash != row_hash(after_image):
                    raise HistoryReplayError("UPDATE after_hash does not match after_image")
                _validate_key_image(business_key, after_image, field="UPDATE")
                expected_changed = sorted(
                    field
                    for field in set(old_row) | set(after_image)
                    if old_row.get(field, object()) != after_image.get(field, object())
                )
                if list(changed_fields) != expected_changed or not expected_changed:
                    raise HistoryReplayError(
                        "UPDATE changed_fields do not match the row difference"
                    )
                state[key_hash] = (dict(business_key), dict(after_image))
            elif operation == "DELETE":
                if deletes_authorized is not True:
                    raise HistoryReplayError(
                        "DELETE replay requires explicit deletes_authorized=True"
                    )
                if current is None or after_image is not None or after_hash is not None:
                    raise HistoryReplayError("DELETE requires an existing key and no after_image")
                if before_hash != row_hash(current[1]):
                    raise HistoryReplayError(
                        "DELETE before_hash does not match current replay state"
                    )
                if changed_fields:
                    raise HistoryReplayError("DELETE changed_fields must be empty")
                del state[key_hash]
            else:
                raise HistoryReplayError("Delta operation must be INSERT, UPDATE or DELETE")
            applied_events += 1
        active_schema = record.schema_contract_version

    rows = tuple(
        dict(row) for _, row in sorted(state.values(), key=lambda item: canonical_json(item[0]))
    )
    return ReplayResult(
        source_object=obj,
        scope_id=scope,
        target_snapshot_id=target,
        baseline_id=active_baseline_id,
        schema_contract_version=active_schema,
        rows=rows,
        applied_event_count=applied_events,
    )
