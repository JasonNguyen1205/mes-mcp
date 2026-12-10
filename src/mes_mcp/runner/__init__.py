"""Shared durable event-driven runner/task contract for ALL MES-MCP mining workers.

Idempotency marker: mes-anything-all-mining-runners-event-architecture-20261208-v1

Public API
----------
Runner lifecycle   – start_chain, cancel, is_cancelled, requeue_stale
Chain execution    – execute(Async), deploy_definition(Sync DSL)
Durable storage    – DurableEventStore (separate SQLite from WorkerRunStore)
Event models       – RunnerEvent, RunnerOutcome, ChainStatus, EventStatus

Pattern for workers
-------------------
1. Worker calls ``WorkerRunStore.begin(worker, request_id, request)``
   for idempotent worker invocation as before.
2. When a worker's result gates downstream work, the parent invokes
   ``runner.start_chain(label)`` or ``deploy_definition(ChainDefinition(...))``.
3. Downstream events fire after upstream completion via the same chain_id.

Architecture
------------
- Event models (events.py): immutable event payload with parent/child lineage,
  status enum and aggregate chain-status helper.
- Durable store (store.py): SQLite-backed CRUD for chains + events, independent of
  WorkerRunStore so both coexist without schema collisions.
- Chain runner (chain.py): EventDrivenRunner with bounded retries, exponential backoff,
  cancellation via threading.Event, concurrency limits via asyncio.Semaphore, and a
  lightweight ChainBuilder DSL.

No duplicate scheduler loops — the runner is event-triggered by callers, not polled.
"""
from .events import (
    RunnerEvent,
    RunnerOutcome,
    ChainStatus,
    EventStatus,
    chain_status,
)
from .store import (
    DurableEventStore,
    DEFAULT_DB_PATH,
    RunnerStoreConflict,
    _default_path,
)
from .chain import (
    EventDrivenRunner,
    ChainBuilder,
    ChainDefinition,
    ChainStep,
    _RetryConfig,
    get_runner,
)

__all__ = [
    # event models
    "RunnerEvent",
    "RunnerOutcome",
    "ChainStatus",
    "EventStatus",
    "chain_status",
    # store
    "DurableEventStore",
    "DEFAULT_DB_PATH",
    "RunnerStoreConflict",
    "_default_path",
    # runner / DSL
    "EventDrivenRunner",
    "ChainBuilder",
    "ChainDefinition",
    "ChainStep",
    "_RetryConfig",
    "get_runner",
]
