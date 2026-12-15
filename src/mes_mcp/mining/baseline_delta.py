"""Offline primitives for deterministic baseline and change-only delta generation.

This module is deliberately pure Python: it has no Elasticsearch client, source
connector, filesystem access, persistence, or deletion behavior. Input row streams
must be sorted by the canonical business-key token so comparisons remain bounded
by one look-ahead row per stream.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any


class BaselineDeltaError(ValueError):
    """Raised when a baseline/delta input cannot be compared safely."""


def _normalize(value: Any, *, path: str = "row") -> Any:
    """Convert supported source values to deterministic JSON-compatible values."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise BaselineDeltaError(f"Non-finite float is not supported at {path}")
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise BaselineDeltaError(f"Non-finite Decimal is not supported at {path}")
        normalized = value.normalize()
        rendered = format(normalized, "f")
        if rendered in {"-0", ""}:
            rendered = "0"
        return {"$type": "decimal", "value": rendered}
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise BaselineDeltaError(f"Naive datetime is not supported at {path}")
        return {
            "$type": "datetime",
            "value": value.astimezone(timezone.utc).isoformat(timespec="microseconds"),
        }
    if isinstance(value, date):
        return {"$type": "date", "value": value.isoformat()}
    if isinstance(value, bytes):
        return {"$type": "bytes", "value": base64.b64encode(value).decode("ascii")}
    if isinstance(value, Mapping):
        normalized: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise BaselineDeltaError(f"Mapping keys must be strings at {path}")
            normalized[key] = _normalize(item, path=f"{path}.{key}")
        return {key: normalized[key] for key in sorted(normalized)}
    if isinstance(value, (list, tuple)):
        return [_normalize(item, path=f"{path}[{index}]") for index, item in enumerate(value)]
    raise BaselineDeltaError(f"Unsupported value type {type(value).__name__} at {path}")


def _canonical_node(value: Any, *, path: str = "value") -> Any:
    """Encode values with explicit type tags to prevent cross-type hash collisions."""
    if value is None:
        return ["null"]
    if isinstance(value, bool):
        return ["bool", value]
    if isinstance(value, str):
        return ["str", value]
    if isinstance(value, int):
        return ["int", str(value)]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise BaselineDeltaError(f"Non-finite float is not supported at {path}")
        return ["float", value.hex()]
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise BaselineDeltaError(f"Non-finite Decimal is not supported at {path}")
        normalized = value.normalize()
        rendered = format(normalized, "f")
        return ["decimal", "0" if rendered in {"-0", ""} else rendered]
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise BaselineDeltaError(f"Naive datetime is not supported at {path}")
        return [
            "datetime",
            value.astimezone(timezone.utc).isoformat(timespec="microseconds"),
        ]
    if isinstance(value, date):
        return ["date", value.isoformat()]
    if isinstance(value, bytes):
        return ["bytes", base64.b64encode(value).decode("ascii")]
    if isinstance(value, Mapping):
        pairs: list[list[Any]] = []
        if any(not isinstance(key, str) for key in value):
            raise BaselineDeltaError(f"Mapping keys must be strings at {path}")
        for key in sorted(value):
            pairs.append([key, _canonical_node(value[key], path=f"{path}.{key}")])
        return ["mapping", pairs]
    if isinstance(value, (list, tuple)):
        return [
            "sequence",
            [_canonical_node(item, path=f"{path}[{index}]") for index, item in enumerate(value)],
        ]
    raise BaselineDeltaError(f"Unsupported value type {type(value).__name__} at {path}")


def canonical_json(value: Any) -> str:
    """Return stable, type-preserving JSON; mapping order is insignificant."""
    return json.dumps(
        _canonical_node(value),
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def canonical_row(row: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(row, Mapping):
        raise BaselineDeltaError("Each source row must be a mapping")
    normalized = _normalize(row)
    if not isinstance(normalized, dict):  # Defensive: _normalize preserves mapping shape.
        raise BaselineDeltaError("Each source row must normalize to an object")
    return normalized


def row_hash(row: Mapping[str, Any]) -> str:
    if not isinstance(row, Mapping):
        raise BaselineDeltaError("Each source row must be a mapping")
    return hashlib.sha256(canonical_json(row).encode("utf-8")).hexdigest()


def _validate_key_fields(key_fields: Sequence[str]) -> tuple[str, ...]:
    if isinstance(key_fields, (str, bytes)) or not key_fields:
        raise BaselineDeltaError("key_fields must be a non-empty sequence of field names")
    fields = tuple(key_fields)
    if any(not isinstance(field, str) or not field.strip() for field in fields):
        raise BaselineDeltaError("key_fields must contain non-empty strings")
    if len(fields) != len(set(fields)):
        raise BaselineDeltaError("key_fields must not contain duplicates")
    return fields


def _raw_business_key(row: Mapping[str, Any], key_fields: Sequence[str]) -> dict[str, Any]:
    if not isinstance(row, Mapping):
        raise BaselineDeltaError("Each source row must be a mapping")
    fields = _validate_key_fields(key_fields)
    key: dict[str, Any] = {}
    for field in fields:
        if field not in row:
            raise BaselineDeltaError(f"Business key field {field!r} is missing")
        if row[field] is None:
            raise BaselineDeltaError(f"Business key field {field!r} is null")
        key[field] = row[field]
    return key


def business_key(row: Mapping[str, Any], key_fields: Sequence[str]) -> dict[str, Any]:
    return _normalize(_raw_business_key(row, key_fields))


def business_key_hash(row: Mapping[str, Any], key_fields: Sequence[str]) -> str:
    raw_key = _raw_business_key(row, key_fields)
    return hashlib.sha256(canonical_json(raw_key).encode("utf-8")).hexdigest()


def _key_token(
    row: Mapping[str, Any], key_fields: Sequence[str]
) -> tuple[str, dict[str, Any], str]:
    raw_key = _raw_business_key(row, key_fields)
    token = canonical_json(raw_key)
    key_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return token, _normalize(raw_key), key_hash


def _aware_timestamp(value: datetime | str) -> str:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise BaselineDeltaError(
                "source_observed_at must be a valid ISO-8601 timestamp"
            ) from exc
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise BaselineDeltaError("source_observed_at must be a datetime or ISO-8601 string")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BaselineDeltaError("source_observed_at must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _required_text(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BaselineDeltaError(f"{field} must be a non-empty string")
    return value.strip()


def _iter_prepared_rows(
    rows: Iterable[Mapping[str, Any]], key_fields: Sequence[str]
) -> Iterator[tuple[str, dict[str, Any], str, dict[str, Any]]]:
    previous_token: str | None = None
    for row in rows:
        normalized = canonical_row(row)
        token, key, key_digest = _key_token(row, key_fields)
        if previous_token is not None and token <= previous_token:
            reason = (
                "duplicate business key"
                if token == previous_token
                else "rows are not sorted by canonical business key"
            )
            raise BaselineDeltaError(reason)
        previous_token = token
        yield token, normalized, row_hash(row), key, key_digest


@dataclass(frozen=True)
class DeltaContext:
    source_object: str
    scope_id: str
    previous_scope_id: str
    snapshot_id: str
    previous_snapshot_id: str
    schema_contract_version: str
    previous_schema_contract_version: str
    source_observed_at: datetime | str
    previous_scope_complete: bool = False
    current_scope_complete: bool = False
    deletes_authorized: bool = False

    def validated(self) -> "DeltaContext":
        source_object = _required_text(self.source_object, "source_object").upper()
        scope_id = _required_text(self.scope_id, "scope_id")
        previous_scope_id = _required_text(self.previous_scope_id, "previous_scope_id")
        if scope_id != previous_scope_id:
            raise BaselineDeltaError("previous and current scope identities must match exactly")
        snapshot_id = _required_text(self.snapshot_id, "snapshot_id")
        previous_snapshot_id = _required_text(self.previous_snapshot_id, "previous_snapshot_id")
        schema = _required_text(self.schema_contract_version, "schema_contract_version")
        previous_schema = _required_text(
            self.previous_schema_contract_version, "previous_schema_contract_version"
        )
        if schema != previous_schema:
            raise BaselineDeltaError("previous and current schema contracts must match")
        if snapshot_id == previous_snapshot_id:
            raise BaselineDeltaError("snapshot_id and previous_snapshot_id must differ")
        if self.previous_scope_complete is not True or self.current_scope_complete is not True:
            raise BaselineDeltaError("Both compared scopes must be explicitly complete")
        if not isinstance(self.deletes_authorized, bool):
            raise BaselineDeltaError("deletes_authorized must be a boolean")
        observed_at = _aware_timestamp(self.source_observed_at)
        return DeltaContext(
            source_object=source_object,
            scope_id=scope_id,
            previous_scope_id=previous_scope_id,
            snapshot_id=snapshot_id,
            previous_snapshot_id=previous_snapshot_id,
            schema_contract_version=schema,
            previous_schema_contract_version=previous_schema,
            source_observed_at=observed_at,
            previous_scope_complete=True,
            current_scope_complete=True,
            deletes_authorized=self.deletes_authorized,
        )


@dataclass(frozen=True)
class DeltaEvent:
    event_id: str
    source_object: str
    scope_id: str
    snapshot_id: str
    previous_snapshot_id: str
    business_key_hash: str
    business_key: Mapping[str, Any]
    operation: str
    before_hash: str | None
    after_hash: str | None
    changed_fields: tuple[str, ...]
    after_image: Mapping[str, Any] | None
    source_observed_at: str
    schema_contract_version: str

    def as_document(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "source_object": self.source_object,
            "scope_id": self.scope_id,
            "snapshot_id": self.snapshot_id,
            "previous_snapshot_id": self.previous_snapshot_id,
            "business_key_hash": self.business_key_hash,
            "business_key": dict(self.business_key),
            "operation": self.operation,
            "before_hash": self.before_hash,
            "after_hash": self.after_hash,
            "changed_fields": list(self.changed_fields),
            "after_image": dict(self.after_image) if self.after_image is not None else None,
            "source_observed_at": self.source_observed_at,
            "schema_contract_version": self.schema_contract_version,
        }


def _event_id(context: DeltaContext, key_hash: str) -> str:
    identity = {
        "source_object": context.source_object,
        "scope_id": context.scope_id,
        "snapshot_id": context.snapshot_id,
        "business_key_hash": key_hash,
    }
    digest = hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest()
    return f"delta_{digest}"


def _make_event(
    *,
    context: DeltaContext,
    key: Mapping[str, Any],
    operation: str,
    before_hash: str | None,
    after_hash: str | None,
    changed_fields: Sequence[str],
    after_image: Mapping[str, Any] | None,
    key_hash: str,
) -> DeltaEvent:
    return DeltaEvent(
        event_id=_event_id(context, key_hash),
        source_object=context.source_object,
        scope_id=context.scope_id,
        snapshot_id=context.snapshot_id,
        previous_snapshot_id=context.previous_snapshot_id,
        business_key_hash=key_hash,
        business_key=dict(key),
        operation=operation,
        before_hash=before_hash,
        after_hash=after_hash,
        changed_fields=tuple(sorted(changed_fields)),
        after_image=dict(after_image) if after_image is not None else None,
        source_observed_at=str(context.source_observed_at),
        schema_contract_version=context.schema_contract_version,
    )


def iter_delta_events(
    previous_rows: Iterable[Mapping[str, Any]],
    current_rows: Iterable[Mapping[str, Any]],
    *,
    key_fields: Sequence[str],
    context: DeltaContext,
) -> Iterator[DeltaEvent]:
    """Merge two complete, sorted scope streams and emit change-only events.

    Memory use is O(1) with respect to row count (one look-ahead per input plus
    the current event). Rows must be sorted by the canonical JSON business-key
    token. Previous-only keys are ignored unless deletes_authorized is explicit;
    their absence is otherwise OUT_OF_SCOPE, never an inferred DELETE.
    """
    fields = _validate_key_fields(key_fields)
    ctx = context.validated()
    previous = iter(_iter_prepared_rows(previous_rows, fields))
    current = iter(_iter_prepared_rows(current_rows, fields))
    old = next(previous, None)
    new = next(current, None)

    while old is not None or new is not None:
        if old is None:
            assert new is not None
            _, new_row, new_hash, new_key, new_key_hash = new
            yield _make_event(
                context=ctx,
                key=new_key,
                operation="INSERT",
                before_hash=None,
                after_hash=new_hash,
                changed_fields=tuple(new_row),
                after_image=new_row,
                key_hash=new_key_hash,
            )
            new = next(current, None)
            continue
        if new is None:
            _, old_row, old_hash, old_key, old_key_hash = old
            if ctx.deletes_authorized:
                yield _make_event(
                    context=ctx,
                    key=old_key,
                    operation="DELETE",
                    before_hash=old_hash,
                    after_hash=None,
                    changed_fields=(),
                    after_image=None,
                    key_hash=old_key_hash,
                )
            old = next(previous, None)
            continue

        old_token, old_row, old_hash, old_key, old_key_hash = old
        new_token, new_row, new_hash, new_key, new_key_hash = new
        if old_token < new_token:
            if ctx.deletes_authorized:
                yield _make_event(
                    context=ctx,
                    key=old_key,
                    operation="DELETE",
                    before_hash=old_hash,
                    after_hash=None,
                    changed_fields=(),
                    after_image=None,
                    key_hash=old_key_hash,
                )
            old = next(previous, None)
        elif new_token < old_token:
            yield _make_event(
                context=ctx,
                key=new_key,
                operation="INSERT",
                before_hash=None,
                after_hash=new_hash,
                changed_fields=tuple(new_row),
                after_image=new_row,
                key_hash=new_key_hash,
            )
            new = next(current, None)
        else:
            if old_hash != new_hash:
                changed = tuple(
                    field
                    for field in set(old_row) | set(new_row)
                    if old_row.get(field, _MISSING) != new_row.get(field, _MISSING)
                )
                yield _make_event(
                    context=ctx,
                    key=new_key,
                    operation="UPDATE",
                    before_hash=old_hash,
                    after_hash=new_hash,
                    changed_fields=changed,
                    after_image=new_row,
                    key_hash=new_key_hash,
                )
            old = next(previous, None)
            new = next(current, None)


_MISSING = object()


def iter_baseline_documents(
    rows: Iterable[Mapping[str, Any]],
    *,
    key_fields: Sequence[str],
    source_object: str,
    scope_id: str,
    baseline_id: str,
    snapshot_id: str,
    schema_contract_version: str,
    source_observed_at: datetime | str,
    scope_complete: bool,
) -> Iterator[dict[str, Any]]:
    """Yield immutable baseline row documents from a complete sorted scope."""
    if scope_complete is not True:
        raise BaselineDeltaError("A baseline requires an explicitly complete scope")
    fields = _validate_key_fields(key_fields)
    obj = _required_text(source_object, "source_object").upper()
    scope = _required_text(scope_id, "scope_id")
    baseline = _required_text(baseline_id, "baseline_id")
    snapshot = _required_text(snapshot_id, "snapshot_id")
    schema = _required_text(schema_contract_version, "schema_contract_version")
    observed = _aware_timestamp(source_observed_at)
    for _, normalized, digest, key, key_digest in _iter_prepared_rows(rows, fields):
        identity = {
            "source_object": obj,
            "scope_id": scope,
            "baseline_id": baseline,
            "business_key_hash": key_digest,
        }
        document_id = (
            "baseline_" + hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest()
        )
        yield {
            "document_id": document_id,
            "source_object": obj,
            "scope_id": scope,
            "baseline_id": baseline,
            "snapshot_id": snapshot,
            "business_key_hash": key_digest,
            "business_key": key,
            "row_hash": digest,
            "row": normalized,
            "source_observed_at": observed,
            "schema_contract_version": schema,
        }
