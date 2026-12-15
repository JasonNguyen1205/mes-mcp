"""Immutable Elasticsearch persistence for the opt-in baseline/delta history prototype.

This adapter is deliberately not wired into MiningWorker or the production index path.
Callers must provide a separately isolated Elasticsearch client and complete synthetic
scope evidence. History documents use create semantics; scope heads advance last.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

from mes_mcp.mining.baseline_delta import canonical_json, row_hash


class BaselineDeltaPersistenceError(RuntimeError):
    """Base error for immutable history persistence failures."""


class ImmutableDocumentConflict(BaselineDeltaPersistenceError):
    """A deterministic document ID already exists with different content."""


class ConcurrentScopeCommit(BaselineDeltaPersistenceError):
    """A scope head changed since the caller's expected previous snapshot."""


@dataclass(frozen=True)
class HistoryWriteReceipt:
    """Evidence that immutable rows and their deterministic manifest were acknowledged."""

    source_object: str
    scope_id: str
    snapshot_id: str
    previous_snapshot_id: str | None
    schema_contract_version: str
    source_observed_at: str
    history_kind: str
    manifest_id: str
    document_count: int
    baseline_id: str | None = None


def _body(response: Any) -> Mapping[str, Any]:
    if isinstance(response, Mapping):
        return response
    body = getattr(response, "body", None)
    if isinstance(body, Mapping):
        return body
    raise BaselineDeltaPersistenceError("Elasticsearch returned an unsupported response shape")


def _status_code(exc: Exception) -> int | None:
    meta = getattr(exc, "meta", None)
    status = getattr(meta, "status", None)
    if status is None:
        status = getattr(exc, "status_code", None)
    return int(status) if status is not None else None


def _source_from_get(response: Any) -> Mapping[str, Any]:
    payload = _body(response)
    source = payload.get("_source")
    if not isinstance(source, Mapping):
        raise BaselineDeltaPersistenceError("Existing immutable document has no _source")
    return source


def _aware_timestamp(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("source_observed_at must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("source_observed_at must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("source_observed_at must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


class BaselineDeltaElasticsearchStore:
    """Persist immutable baseline/delta documents and advance scope heads with CAS.

    The client is injected; this class never creates a connection, reads environment
    variables, creates indices, changes cluster settings, or selects a production target.
    """

    def __init__(self, client: Any, *, index_prefix: str = "mining", bulk_chunk_size: int = 500):
        if client is None:
            raise ValueError("An explicitly configured Elasticsearch client is required")
        prefix = _required_text(index_prefix, "index_prefix").lower()
        if not re.fullmatch(r"[a-z0-9_-]+", prefix):
            raise ValueError("index_prefix may contain only lowercase letters, digits, '_' and '-'")
        if (
            isinstance(bulk_chunk_size, bool)
            or not isinstance(bulk_chunk_size, int)
            or bulk_chunk_size < 1
        ):
            raise ValueError("bulk_chunk_size must be a positive integer")
        self._client = client
        self._prefix = prefix
        self._chunk_size = bulk_chunk_size

    def _index(self, family: str, source_object: str | None = None) -> str:
        if source_object is None:
            return f"{self._prefix}_{family}"
        obj = _required_text(source_object, "source_object").upper()
        if not re.fullmatch(r"[A-Z0-9_]+", obj):
            raise ValueError("source_object must be a simple SAP/MES object identifier")
        return f"{self._prefix}_{family}_{obj.lower()}"

    @staticmethod
    def _document_id(prefix: str, identity: Mapping[str, Any]) -> str:
        digest = hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest()
        return f"{prefix}_{digest}"

    async def _get_existing(self, index: str, document_id: str) -> Mapping[str, Any] | None:
        try:
            return _source_from_get(await self._client.get(index=index, id=document_id))
        except Exception as exc:
            if _status_code(exc) == 404:
                return None
            raise BaselineDeltaPersistenceError(
                f"Could not verify existing immutable document {index}/{document_id}"
            ) from exc

    async def _create_immutable_batch(
        self, *, index: str, documents: Iterable[tuple[str, Mapping[str, Any]]]
    ) -> int:
        seen_ids: set[str] = set()
        pending: list[tuple[str, Mapping[str, Any]]] = []
        written = 0

        async def flush() -> None:
            nonlocal written, pending
            if not pending:
                return
            operations: list[dict[str, Any]] = []
            for document_id, source in pending:
                operations.append({"create": {"_index": index, "_id": document_id}})
                operations.append(dict(source))
            try:
                response = _body(await self._client.bulk(operations=operations, refresh=False))
            except Exception as exc:
                raise BaselineDeltaPersistenceError(f"Bulk create failed for {index}") from exc

            items = response.get("items")
            if not isinstance(items, list) or len(items) != len(pending):
                raise BaselineDeltaPersistenceError(
                    f"Incomplete bulk response for {index}: expected={len(pending)}"
                )

            for (document_id, source), item in zip(pending, items, strict=True):
                if not isinstance(item, Mapping) or len(item) != 1:
                    raise BaselineDeltaPersistenceError(f"Malformed bulk item for {index}")
                result = next(iter(item.values()))
                if not isinstance(result, Mapping):
                    raise BaselineDeltaPersistenceError(f"Malformed bulk result for {index}")
                status = int(result.get("status", 0))
                if 200 <= status < 300:
                    written += 1
                    continue
                if status == 409:
                    existing = await self._get_existing(index, document_id)
                    if existing is not None and canonical_json(existing) == canonical_json(source):
                        continue
                    raise ImmutableDocumentConflict(
                        f"Immutable ID {index}/{document_id} exists with different content"
                    )
                raise BaselineDeltaPersistenceError(
                    f"Bulk create rejected for {index}/{document_id}: "
                    f"status={status}, error={result.get('error')}"
                )
            pending = []

        for document_id, source in documents:
            doc_id = _required_text(document_id, "document_id")
            if doc_id in seen_ids:
                raise ValueError(f"Duplicate document_id in one persistence request: {doc_id}")
            seen_ids.add(doc_id)
            if not isinstance(source, Mapping):
                raise TypeError("immutable document source must be a mapping")
            pending.append((doc_id, dict(source)))
            if len(pending) >= self._chunk_size:
                await flush()
        await flush()
        return written

    async def _create_manifest(
        self,
        *,
        source_object: str,
        scope_id: str,
        snapshot_id: str,
        previous_snapshot_id: str | None,
        schema_contract_version: str,
        source_observed_at: str,
        history_kind: str,
        document_count: int,
        baseline_id: str | None,
    ) -> HistoryWriteReceipt:
        identity = {
            "source_object": source_object,
            "scope_id": scope_id,
            "snapshot_id": snapshot_id,
            "history_kind": history_kind,
        }
        manifest_id = self._document_id("history_manifest", identity)
        manifest = {
            **identity,
            "previous_snapshot_id": previous_snapshot_id,
            "schema_contract_version": schema_contract_version,
            "source_observed_at": source_observed_at,
            "document_count": document_count,
            "baseline_id": baseline_id,
            "state": "HISTORY_DURABLE",
        }
        await self._create_immutable_batch(
            index=self._index("scope_runs"),
            documents=[(manifest_id, manifest)],
        )
        return HistoryWriteReceipt(
            source_object=source_object,
            scope_id=scope_id,
            snapshot_id=snapshot_id,
            previous_snapshot_id=previous_snapshot_id,
            schema_contract_version=schema_contract_version,
            source_observed_at=source_observed_at,
            history_kind=history_kind,
            manifest_id=manifest_id,
            document_count=document_count,
            baseline_id=baseline_id,
        )

    async def persist_baseline(
        self,
        *,
        source_object: str,
        scope_id: str,
        baseline_id: str,
        snapshot_id: str,
        previous_snapshot_id: str | None,
        schema_contract_version: str,
        source_observed_at: str,
        documents: Iterable[Mapping[str, Any]],
        expected_row_count: int,
        scope_complete: bool,
    ) -> HistoryWriteReceipt:
        """Create baseline rows and manifest; never advance the committed scope head."""
        if scope_complete is not True:
            raise ValueError("Baseline persistence requires an explicitly complete scope")
        if (
            isinstance(expected_row_count, bool)
            or not isinstance(expected_row_count, int)
            or expected_row_count < 0
        ):
            raise ValueError("expected_row_count must be a non-negative integer")
        obj = _required_text(source_object, "source_object").upper()
        scope = _required_text(scope_id, "scope_id")
        baseline = _required_text(baseline_id, "baseline_id")
        snapshot = _required_text(snapshot_id, "snapshot_id")
        schema = _required_text(schema_contract_version, "schema_contract_version")
        observed = _aware_timestamp(source_observed_at)

        def prepared() -> Iterable[tuple[str, Mapping[str, Any]]]:
            count = 0
            for document in documents:
                if not isinstance(document, Mapping):
                    raise TypeError("baseline document must be a mapping")
                row = dict(document)
                document_id = row.pop("document_id", None)
                if (
                    row.get("source_object") != obj
                    or row.get("scope_id") != scope
                    or row.get("baseline_id") != baseline
                    or row.get("snapshot_id") != snapshot
                    or row.get("schema_contract_version") != schema
                    or row.get("source_observed_at") != observed
                ):
                    raise ValueError("Baseline document identity/contract does not match request")
                baseline_identity = {
                    "source_object": obj,
                    "scope_id": scope,
                    "baseline_id": baseline,
                    "business_key_hash": row.get("business_key_hash"),
                }
                expected_id = self._document_id("baseline", baseline_identity)
                if _required_text(document_id, "document_id") != expected_id:
                    raise ValueError("Baseline document ID is not deterministic for its identity")
                if not isinstance(row.get("row"), Mapping) or row.get("row_hash") != row_hash(
                    row["row"]
                ):
                    raise ValueError("Baseline row hash does not match the complete row image")
                count += 1
                yield expected_id, row
            if count != expected_row_count:
                raise ValueError(
                    f"Baseline row count mismatch: expected={expected_row_count}, actual={count}"
                )

        # Stream row images in bounded bulk chunks; the manifest/head remain absent
        # if a late count/validation error interrupts the write.
        await self._create_immutable_batch(index=self._index("baseline", obj), documents=prepared())
        return await self._create_manifest(
            source_object=obj,
            scope_id=scope,
            snapshot_id=snapshot,
            previous_snapshot_id=previous_snapshot_id,
            schema_contract_version=schema,
            source_observed_at=observed,
            history_kind="BASELINE",
            document_count=expected_row_count,
            baseline_id=baseline,
        )

    async def persist_deltas(
        self,
        *,
        source_object: str,
        scope_id: str,
        snapshot_id: str,
        previous_snapshot_id: str,
        schema_contract_version: str,
        source_observed_at: str,
        events: Iterable[Any],
        deletes_authorized: bool = False,
    ) -> HistoryWriteReceipt:
        """Create change-only event documents and a manifest; head advancement is separate."""
        obj = _required_text(source_object, "source_object").upper()
        scope = _required_text(scope_id, "scope_id")
        snapshot = _required_text(snapshot_id, "snapshot_id")
        previous = _required_text(previous_snapshot_id, "previous_snapshot_id")
        schema = _required_text(schema_contract_version, "schema_contract_version")
        observed = _aware_timestamp(source_observed_at)
        event_count = 0

        def prepared_events() -> Iterable[tuple[str, Mapping[str, Any]]]:
            nonlocal event_count
            for event in events:
                document = event.as_document() if hasattr(event, "as_document") else dict(event)
                if (
                    document.get("source_object") != obj
                    or document.get("scope_id") != scope
                    or document.get("snapshot_id") != snapshot
                    or document.get("previous_snapshot_id") != previous
                    or document.get("schema_contract_version") != schema
                    or document.get("source_observed_at") != observed
                ):
                    raise ValueError("Delta event identity/contract does not match request")
                operation = document.get("operation")
                if operation not in {"INSERT", "UPDATE", "DELETE"}:
                    raise ValueError("Delta operation must be INSERT, UPDATE or DELETE")
                if operation == "DELETE" and deletes_authorized is not True:
                    raise ValueError("DELETE events require explicit deletes_authorized=True")
                after_image = document.get("after_image")
                if operation in {"INSERT", "UPDATE"} and not isinstance(after_image, Mapping):
                    raise ValueError("INSERT/UPDATE events require a full after_image")
                if operation == "DELETE" and after_image is not None:
                    raise ValueError("DELETE events must not contain an after_image")
                business_key_hash_value = _required_text(
                    document.get("business_key_hash"), "business_key_hash"
                )
                event_identity = {
                    "source_object": obj,
                    "scope_id": scope,
                    "snapshot_id": snapshot,
                    "business_key_hash": business_key_hash_value,
                }
                expected_event_id = self._document_id("delta", event_identity)
                event_id = _required_text(document.get("event_id"), "event_id")
                if event_id != expected_event_id:
                    raise ValueError("Delta event ID is not deterministic for its identity")
                if not isinstance(document.get("business_key"), Mapping):
                    raise ValueError("Delta event requires its original business_key")
                if operation in {"INSERT", "UPDATE"}:
                    if document.get("after_hash") != row_hash(after_image):
                        raise ValueError("Delta after_hash does not match the full after_image")
                    if not document.get("after_hash"):
                        raise ValueError("INSERT/UPDATE events require after_hash")
                elif not document.get("before_hash") or document.get("after_hash") is not None:
                    raise ValueError("DELETE events require before_hash and no after_hash")
                event_count += 1
                yield event_id, document

        await self._create_immutable_batch(
            index=self._index("delta", obj), documents=prepared_events()
        )
        return await self._create_manifest(
            source_object=obj,
            scope_id=scope,
            snapshot_id=snapshot,
            previous_snapshot_id=previous,
            schema_contract_version=schema,
            source_observed_at=observed,
            history_kind="DELTA",
            document_count=event_count,
            baseline_id=None,
        )

    async def _verify_receipt_manifest(self, receipt: HistoryWriteReceipt) -> None:
        """Require the exact durable manifest before a receipt can commit a scope head."""
        identity = {
            "source_object": receipt.source_object,
            "scope_id": receipt.scope_id,
            "snapshot_id": receipt.snapshot_id,
            "history_kind": receipt.history_kind,
        }
        expected_id = self._document_id("history_manifest", identity)
        if receipt.manifest_id != expected_id:
            raise BaselineDeltaPersistenceError("History receipt manifest ID is not deterministic")
        expected = {
            **identity,
            "previous_snapshot_id": receipt.previous_snapshot_id,
            "schema_contract_version": receipt.schema_contract_version,
            "source_observed_at": receipt.source_observed_at,
            "document_count": receipt.document_count,
            "baseline_id": receipt.baseline_id,
            "state": "HISTORY_DURABLE",
        }
        existing = await self._get_existing(self._index("scope_runs"), receipt.manifest_id)
        if existing is None:
            raise BaselineDeltaPersistenceError("History receipt has no durable manifest")
        if canonical_json(existing) != canonical_json(expected):
            raise BaselineDeltaPersistenceError(
                "History receipt does not match its durable manifest"
            )

    async def commit_scope_head(
        self,
        receipt: HistoryWriteReceipt,
        *,
        expected_previous_snapshot_id: str | None,
    ) -> bool:
        """Advance one scope head after immutable rows and manifest are acknowledged.

        Returns False for an exact retry. Elasticsearch sequence/primary-term guards
        reject concurrent writers; a stale or missing predecessor fails closed.
        """
        if not isinstance(receipt, HistoryWriteReceipt):
            raise TypeError("A HistoryWriteReceipt from this persistence workflow is required")
        if receipt.previous_snapshot_id != expected_previous_snapshot_id:
            raise ValueError("Receipt predecessor does not match expected_previous_snapshot_id")
        await self._verify_receipt_manifest(receipt)
        index = self._index("scope_heads")
        identity = {"source_object": receipt.source_object, "scope_id": receipt.scope_id}
        head_id = self._document_id("scope_head", identity)
        current: Mapping[str, Any] | None
        metadata: Mapping[str, Any] = {}
        try:
            response = _body(await self._client.get(index=index, id=head_id))
            current = response.get("_source")
            metadata = response
            if not isinstance(current, Mapping):
                raise BaselineDeltaPersistenceError("Scope head has no _source")
        except Exception as exc:
            if _status_code(exc) == 404:
                current = None
            else:
                raise BaselineDeltaPersistenceError("Could not read current scope head") from exc

        if current is not None:
            if (
                current.get("snapshot_id") == receipt.snapshot_id
                and current.get("history_manifest_id") == receipt.manifest_id
            ):
                return False
            if current.get("snapshot_id") != expected_previous_snapshot_id:
                raise ConcurrentScopeCommit("Scope head no longer matches expected predecessor")
            if receipt.history_kind == "DELTA":
                if not current.get("baseline_id"):
                    raise ConcurrentScopeCommit("A delta cannot commit before a baseline anchor")
                if current.get("schema_contract_version") != receipt.schema_contract_version:
                    raise ConcurrentScopeCommit("Schema changes require a new full baseline")
            head = {
                **identity,
                "snapshot_id": receipt.snapshot_id,
                "baseline_id": (
                    receipt.baseline_id
                    if receipt.history_kind == "BASELINE"
                    else current.get("baseline_id")
                ),
                "schema_contract_version": receipt.schema_contract_version,
                "source_observed_at": receipt.source_observed_at,
                "history_manifest_id": receipt.manifest_id,
                "history_kind": receipt.history_kind,
            }
            try:
                await self._client.index(
                    index=index,
                    id=head_id,
                    document=head,
                    if_seq_no=int(metadata["_seq_no"]),
                    if_primary_term=int(metadata["_primary_term"]),
                    refresh=False,
                )
            except Exception as exc:
                if _status_code(exc) == 409:
                    raise ConcurrentScopeCommit("Concurrent scope-head update rejected") from exc
                raise BaselineDeltaPersistenceError("Could not advance scope head") from exc
            return True

        if receipt.history_kind == "DELTA":
            raise ConcurrentScopeCommit("A delta cannot establish the first scope head")
        if expected_previous_snapshot_id is not None:
            raise ConcurrentScopeCommit("Expected predecessor exists but no scope head was found")
        head = {
            **identity,
            "snapshot_id": receipt.snapshot_id,
            "baseline_id": receipt.baseline_id,
            "schema_contract_version": receipt.schema_contract_version,
            "source_observed_at": receipt.source_observed_at,
            "history_manifest_id": receipt.manifest_id,
            "history_kind": receipt.history_kind,
        }
        try:
            await self._client.index(
                index=index, id=head_id, document=head, op_type="create", refresh=False
            )
        except Exception as exc:
            if _status_code(exc) == 409:
                raise ConcurrentScopeCommit(
                    "Concurrent initial scope-head create rejected"
                ) from exc
            raise BaselineDeltaPersistenceError("Could not create initial scope head") from exc
        return True
