from __future__ import annotations

import asyncio
from dataclasses import replace
from collections import defaultdict
from typing import Any

import pytest

from mes_mcp.mining.baseline_delta_persistence import (
    BaselineDeltaElasticsearchStore,
    BaselineDeltaPersistenceError,
    ConcurrentScopeCommit,
    ImmutableDocumentConflict,
)
from mes_mcp.mining.baseline_delta import (
    DeltaContext,
    iter_delta_events,
    iter_baseline_documents,
    row_hash,
)


class FakeApiError(RuntimeError):
    def __init__(self, status: int):
        super().__init__(f"HTTP {status}")
        self.status_code = status


class FakeIndicesClient:
    pass


class FakeElasticsearch:
    def __init__(self):
        self.docs: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
        self.seq_nos: dict[str, dict[str, int]] = defaultdict(dict)
        self.bulk_calls: list[dict[str, Any]] = []
        self.fail_bulk = False
        self.fail_bulk_item_number: int | None = None
        self.force_head_conflict = False

    async def bulk(self, *, operations, refresh):
        self.bulk_calls.append({"operations": operations, "refresh": refresh})
        if self.fail_bulk:
            raise ConnectionError("synthetic bulk failure")
        items = []
        for item_number, offset in enumerate(range(0, len(operations), 2)):
            metadata = operations[offset]["create"]
            source = operations[offset + 1]
            index = metadata["_index"]
            document_id = metadata["_id"]
            if self.fail_bulk_item_number == item_number:
                items.append({"create": {"status": 503, "error": {"type": "unavailable"}}})
                continue
            if document_id in self.docs[index]:
                items.append({"create": {"status": 409, "error": {"type": "version_conflict"}}})
            else:
                self.docs[index][document_id] = dict(source)
                self.seq_nos[index][document_id] = 0
                items.append({"create": {"status": 201}})
        return {"items": items}

    async def get(self, *, index, id):
        if id not in self.docs[index]:
            raise FakeApiError(404)
        return {
            "_source": dict(self.docs[index][id]),
            "_seq_no": self.seq_nos[index].get(id, 0),
            "_primary_term": 1,
        }

    async def index(
        self,
        *,
        index,
        id,
        document,
        op_type=None,
        if_seq_no=None,
        if_primary_term=None,
        refresh=None,
    ):
        existing = self.docs[index].get(id)
        if self.force_head_conflict and if_seq_no is not None:
            self.force_head_conflict = False
            raise FakeApiError(409)
        if op_type == "create" and existing is not None:
            raise FakeApiError(409)
        if if_seq_no is not None and (
            existing is None or self.seq_nos[index].get(id, 0) != if_seq_no
        ):
            raise FakeApiError(409)
        self.docs[index][id] = dict(document)
        self.seq_nos[index][id] = self.seq_nos[index].get(id, -1) + 1
        return {"result": "created" if existing is None else "updated"}


def _baseline_rows(snapshot: str = "snap-1"):
    rows = [
        {"MANDT": "500", "AUFNR": "0001", "POSNR": "0001", "MATNR": "A"},
        {"MANDT": "500", "AUFNR": "0002", "POSNR": "0001", "MATNR": "B"},
    ]
    return list(
        iter_baseline_documents(
            rows,
            key_fields=("MANDT", "AUFNR", "POSNR"),
            source_object="AFPO",
            scope_id="scope-a",
            baseline_id="base-1",
            snapshot_id=snapshot,
            schema_contract_version="v1",
            source_observed_at="2026-12-12T10:00:00+00:00",
            scope_complete=True,
        )
    )


def _delta_events():
    previous = [
        {"MANDT": "500", "AUFNR": "0001", "POSNR": "0001", "MATNR": "A"},
        {"MANDT": "500", "AUFNR": "0002", "POSNR": "0001", "MATNR": "B"},
    ]
    current = [
        {"MANDT": "500", "AUFNR": "0001", "POSNR": "0001", "MATNR": "A2"},
        {"MANDT": "500", "AUFNR": "0002", "POSNR": "0001", "MATNR": "B"},
    ]
    context = DeltaContext(
        source_object="AFPO",
        scope_id="scope-a",
        previous_scope_id="scope-a",
        snapshot_id="snap-2",
        previous_snapshot_id="snap-1",
        schema_contract_version="v1",
        previous_schema_contract_version="v1",
        source_observed_at="2026-12-12T11:00:00+00:00",
        previous_scope_complete=True,
        current_scope_complete=True,
    )
    return list(
        iter_delta_events(
            previous, current, key_fields=("MANDT", "AUFNR", "POSNR"), context=context
        )
    )


def _persist_baseline(store: BaselineDeltaElasticsearchStore):
    return asyncio.run(
        store.persist_baseline(
            source_object="AFPO",
            scope_id="scope-a",
            baseline_id="base-1",
            snapshot_id="snap-1",
            previous_snapshot_id=None,
            schema_contract_version="v1",
            source_observed_at="2026-12-12T10:00:00+00:00",
            documents=_baseline_rows(),
            expected_row_count=2,
            scope_complete=True,
        )
    )


def test_baseline_rows_and_manifest_are_created_before_head():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    receipt = _persist_baseline(store)

    assert receipt.document_count == 2
    assert receipt.history_kind == "BASELINE"
    assert len(fake.docs["mining_baseline_afpo"]) == 2
    assert fake.docs["mining_scope_runs"][receipt.manifest_id]["state"] == "HISTORY_DURABLE"
    assert fake.docs["mining_scope_heads"] == {}


def test_baseline_requires_complete_scope_and_exact_count_before_writes():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    with pytest.raises(ValueError, match="complete scope"):
        asyncio.run(
            store.persist_baseline(
                source_object="AFPO",
                scope_id="scope-a",
                baseline_id="base-1",
                snapshot_id="snap-1",
                previous_snapshot_id=None,
                schema_contract_version="v1",
                source_observed_at="2026-12-12T10:00:00+00:00",
                documents=_baseline_rows(),
                expected_row_count=2,
                scope_complete=False,
            )
        )
    with pytest.raises(ValueError, match="row count mismatch"):
        asyncio.run(
            store.persist_baseline(
                source_object="AFPO",
                scope_id="scope-a",
                baseline_id="base-1",
                snapshot_id="snap-1",
                previous_snapshot_id=None,
                schema_contract_version="v1",
                source_observed_at="2026-12-12T10:00:00+00:00",
                documents=_baseline_rows(),
                expected_row_count=3,
                scope_complete=True,
            )
        )
    assert not fake.docs


def test_exact_immutable_retry_is_idempotent():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    first = _persist_baseline(store)
    second = _persist_baseline(store)
    assert first == second
    assert len(fake.docs["mining_baseline_afpo"]) == 2


def test_conflicting_reuse_of_immutable_id_fails_closed():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    _persist_baseline(store)
    changed = _baseline_rows()
    changed[0]["row"]["MATNR"] = "CONFLICT"
    changed[0]["row_hash"] = row_hash(changed[0]["row"])
    with pytest.raises(ImmutableDocumentConflict):
        asyncio.run(
            store.persist_baseline(
                source_object="AFPO",
                scope_id="scope-a",
                baseline_id="base-1",
                snapshot_id="snap-1",
                previous_snapshot_id=None,
                schema_contract_version="v1",
                source_observed_at="2026-12-12T10:00:00+00:00",
                documents=changed,
                expected_row_count=2,
                scope_complete=True,
            )
        )


def test_bulk_failure_does_not_create_manifest_or_head():
    fake = FakeElasticsearch()
    fake.fail_bulk = True
    store = BaselineDeltaElasticsearchStore(fake)
    with pytest.raises(BaselineDeltaPersistenceError, match="Bulk create failed"):
        _persist_baseline(store)
    assert not fake.docs["mining_scope_runs"]
    assert not fake.docs["mining_scope_heads"]


def test_bulk_chunks_are_bounded():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake, bulk_chunk_size=1)
    _persist_baseline(store)
    assert len(fake.bulk_calls) == 3  # two row chunks plus one manifest
    assert all(len(call["operations"]) <= 2 for call in fake.bulk_calls)


def test_delta_persistence_records_only_changed_events():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    events = _delta_events()
    receipt = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=events,
        )
    )
    assert receipt.document_count == 1
    stored = list(fake.docs["mining_delta_afpo"].values())
    assert stored[0]["operation"] == "UPDATE"
    assert stored[0]["after_image"]["MATNR"] == "A2"


def test_empty_delta_is_valid_and_writes_zero_count_manifest():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    receipt = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=[],
        )
    )
    assert receipt.document_count == 0
    assert fake.docs["mining_scope_runs"][receipt.manifest_id]["document_count"] == 0


def test_delta_rejects_mismatched_scope_snapshot_or_schema():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    event = _delta_events()[0].as_document()
    event["scope_id"] = "other-scope"
    with pytest.raises(ValueError, match="identity/contract"):
        asyncio.run(
            store.persist_deltas(
                source_object="AFPO",
                scope_id="scope-a",
                snapshot_id="snap-2",
                previous_snapshot_id="snap-1",
                schema_contract_version="v1",
                source_observed_at="2026-12-12T11:00:00+00:00",
                events=[event],
            )
        )
    assert not fake.docs


def test_scope_head_is_created_only_after_baseline_receipt():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    receipt = _persist_baseline(store)
    assert asyncio.run(store.commit_scope_head(receipt, expected_previous_snapshot_id=None))
    assert len(fake.docs["mining_scope_heads"]) == 1
    head = next(iter(fake.docs["mining_scope_heads"].values()))
    assert head["snapshot_id"] == "snap-1"
    assert head["baseline_id"] == "base-1"


def test_delta_requires_existing_baseline_and_advances_head():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    baseline = _persist_baseline(store)
    asyncio.run(store.commit_scope_head(baseline, expected_previous_snapshot_id=None))
    delta = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=_delta_events(),
        )
    )
    assert asyncio.run(store.commit_scope_head(delta, expected_previous_snapshot_id="snap-1"))
    head = next(iter(fake.docs["mining_scope_heads"].values()))
    assert head["snapshot_id"] == "snap-2"
    assert head["baseline_id"] == "base-1"


def test_delta_cannot_create_first_head_or_skip_predecessor():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    delta = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=_delta_events(),
        )
    )
    with pytest.raises(ConcurrentScopeCommit, match="first scope head"):
        asyncio.run(store.commit_scope_head(delta, expected_previous_snapshot_id="snap-1"))
    baseline = _persist_baseline(store)
    with pytest.raises(ValueError, match="Receipt predecessor"):
        asyncio.run(store.commit_scope_head(baseline, expected_previous_snapshot_id="stale"))


def test_scope_head_exact_retry_is_idempotent():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    receipt = _persist_baseline(store)
    assert asyncio.run(store.commit_scope_head(receipt, expected_previous_snapshot_id=None))
    assert not asyncio.run(store.commit_scope_head(receipt, expected_previous_snapshot_id=None))


def test_stale_writer_is_rejected():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    first = _persist_baseline(store)
    asyncio.run(store.commit_scope_head(first, expected_previous_snapshot_id=None))
    delta = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=_delta_events(),
        )
    )
    # Simulate another writer moving the head before this caller's CAS.
    head_id, head = next(iter(fake.docs["mining_scope_heads"].items()))
    head["snapshot_id"] = "snap-3"
    with pytest.raises(ConcurrentScopeCommit, match="predecessor"):
        asyncio.run(store.commit_scope_head(delta, expected_previous_snapshot_id="snap-1"))


def test_delta_requires_same_schema_as_committed_head():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    baseline = _persist_baseline(store)
    asyncio.run(store.commit_scope_head(baseline, expected_previous_snapshot_id=None))
    delta = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v2",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=[],
        )
    )
    with pytest.raises(ConcurrentScopeCommit, match="Schema changes"):
        asyncio.run(store.commit_scope_head(delta, expected_previous_snapshot_id="snap-1"))


def test_constructor_rejects_invalid_client_prefix_and_chunk_size():
    with pytest.raises(ValueError, match="client"):
        BaselineDeltaElasticsearchStore(None)
    with pytest.raises(ValueError, match="index_prefix"):
        BaselineDeltaElasticsearchStore(FakeElasticsearch(), index_prefix="Prod*")
    with pytest.raises(ValueError, match="bulk_chunk_size"):
        BaselineDeltaElasticsearchStore(FakeElasticsearch(), bulk_chunk_size=0)


def test_delete_events_require_explicit_authorization():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    event = _delta_events()[0].as_document()
    event.update({"operation": "DELETE", "after_image": None, "after_hash": None})
    with pytest.raises(ValueError, match="explicit deletes_authorized"):
        asyncio.run(
            store.persist_deltas(
                source_object="AFPO",
                scope_id="scope-a",
                snapshot_id="snap-2",
                previous_snapshot_id="snap-1",
                schema_contract_version="v1",
                source_observed_at="2026-12-12T11:00:00+00:00",
                events=[event],
            )
        )
    receipt = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=[event],
            deletes_authorized=True,
        )
    )
    assert receipt.document_count == 1


def test_elasticsearch_sequence_conflict_rejects_racing_scope_head_writer():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    baseline = _persist_baseline(store)
    asyncio.run(store.commit_scope_head(baseline, expected_previous_snapshot_id=None))
    delta = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=_delta_events(),
        )
    )
    fake.force_head_conflict = True  # simulate another writer winning between GET and CAS
    with pytest.raises(ConcurrentScopeCommit, match="Concurrent scope-head update"):
        asyncio.run(store.commit_scope_head(delta, expected_previous_snapshot_id="snap-1"))


def test_delta_after_hash_must_match_after_image():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    event = _delta_events()[0].as_document()
    event["after_image"]["MATNR"] = "TAMPERED"
    with pytest.raises(ValueError, match="after_hash does not match"):
        asyncio.run(
            store.persist_deltas(
                source_object="AFPO",
                scope_id="scope-a",
                snapshot_id="snap-2",
                previous_snapshot_id="snap-1",
                schema_contract_version="v1",
                source_observed_at="2026-12-12T11:00:00+00:00",
                events=[event],
            )
        )
    assert not fake.docs


def test_delta_bulk_writes_are_chunked_and_manifest_follows_rows():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake, bulk_chunk_size=1)
    events = _delta_events()
    receipt = asyncio.run(
        store.persist_deltas(
            source_object="AFPO",
            scope_id="scope-a",
            snapshot_id="snap-2",
            previous_snapshot_id="snap-1",
            schema_contract_version="v1",
            source_observed_at="2026-12-12T11:00:00+00:00",
            events=events,
        )
    )
    assert receipt.document_count == 1
    assert len(fake.bulk_calls) == 2  # one event chunk, then its manifest
    assert len(fake.docs["mining_delta_afpo"]) == 1


def test_scope_head_commit_requires_the_exact_durable_manifest():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    receipt = _persist_baseline(store)
    forged = replace(receipt, document_count=receipt.document_count + 1)

    with pytest.raises(BaselineDeltaPersistenceError, match="does not match"):
        asyncio.run(store.commit_scope_head(forged, expected_previous_snapshot_id=None))
    assert not fake.docs["mining_scope_heads"]


def test_scope_head_commit_rejects_missing_manifest_after_crash_or_loss():
    fake = FakeElasticsearch()
    store = BaselineDeltaElasticsearchStore(fake)
    receipt = _persist_baseline(store)
    del fake.docs["mining_scope_runs"][receipt.manifest_id]

    with pytest.raises(BaselineDeltaPersistenceError, match="no durable manifest"):
        asyncio.run(store.commit_scope_head(receipt, expected_previous_snapshot_id=None))
    assert not fake.docs["mining_scope_heads"]


def test_partial_bulk_failure_can_be_retried_without_duplicate_history_rows():
    fake = FakeElasticsearch()
    fake.fail_bulk_item_number = 1
    store = BaselineDeltaElasticsearchStore(fake, bulk_chunk_size=2)

    with pytest.raises(BaselineDeltaPersistenceError, match="status=503"):
        _persist_baseline(store)
    assert len(fake.docs["mining_baseline_afpo"]) == 1
    assert not fake.docs["mining_scope_runs"]
    assert not fake.docs["mining_scope_heads"]

    fake.fail_bulk_item_number = None
    receipt = _persist_baseline(store)
    assert receipt.document_count == 2
    assert len(fake.docs["mining_baseline_afpo"]) == 2
    assert len(fake.docs["mining_scope_runs"]) == 1
    assert asyncio.run(store.commit_scope_head(receipt, expected_previous_snapshot_id=None))
    assert len(fake.docs["mining_scope_heads"]) == 1
