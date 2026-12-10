"""Event-driven chain runner with bounded retries, backoff, cancellation and concurrency.

Reuses WorkerRunStore for worker invocations and DurableEventStore for chain/event durability.
Does NOT replace the existing mining scheduler or individual workers — it orchestrates them
into durable chains with full lineage.
"""
from __future__ import annotations

import asyncio
import threading
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Callable, Awaitable

from .events import RunnerEvent, ChainStatus, EventStatus
from .store import DurableEventStore

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Chain definition builder (lightweight DSL)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _RetryConfig:
    max_retries: int = 3
    initial_delay_seconds: float = 0.5
    max_delay_seconds: float = 16.0
    backoff_multiplier: float = 2.0


@dataclass(frozen=True)
class ChainStep:
    label: str
    worker: str
    request: dict[str, Any]
    children_labels: tuple[str, ...] = ()
    retry: _RetryConfig = _RetryConfig()


@dataclass(frozen=True)
class ChainDefinition:
    label: str
    steps: tuple[ChainStep, ...]


class ChainBuilder:
    """Lightweight builder to define a durable event chain before execution."""

    def __init__(self, label: str):
        self._label = label
        self._steps: list[dict[str, Any]] = []

    @property
    def label(self) -> str:
        return self._label

    def add_step(
        self,
        label: str,
        worker: str,
        request: dict[str, Any] | None = None,
        children: list[str] | None = None,
        retry: _RetryConfig | None = None,
    ) -> "ChainBuilder":
        """Add a step. ``children`` are labels of steps that fire after this step."""
        self._steps.append({
            "label": label,
            "worker": worker,
            "request": request or {},
            "children_labels": tuple(children) if children else (),
            "retry": retry or _RetryConfig(),
        })
        return self

    def build(self) -> ChainDefinition:
        steps = []
        for s in self._steps:
            steps.append(ChainStep(
                label=s["label"], worker=s["worker"], request=s["request"],
                children_labels=s["children_labels"], retry=s["retry"],
            ))
        return ChainDefinition(self._label, tuple(steps))


# ---------------------------------------------------------------------------
# Runner state holder (per-chain)
# ---------------------------------------------------------------------------

class _LeaseLostError(RuntimeError):
    """Raised when an event's lease expires or is fenced by another worker."""


class _ChainContext:
    __slots__ = ("chain_id", "cancelled")

    def __init__(self, chain_id: str):
        self.chain_id = chain_id
        self.cancelled = threading.Event()


# ---------------------------------------------------------------------------
# The event-driven runner
# ---------------------------------------------------------------------------

class EventDrivenRunner:
    """Orchestrates durable event chains with idempotency, retries, backoff,
    cancellation and concurrency limits. Thread-safe; asyncio-ready.
    """

    def __init__(
        self,
        store: DurableEventStore | None = None,
        *,
        default_retry: _RetryConfig | None = None,
        max_concurrent_chains: int = 4,
    ):
        self._store = store or DurableEventStore()
        self._default_retry = default_retry or _RetryConfig()
        self._semaphore = (
            asyncio.Semaphore(max_concurrent_chains) if max_concurrent_chains > 0 else None
        )
        # Thread-safe per-chain context dict (no duplicate scheduler loops)
        self._contexts: dict[str, _ChainContext] = {}
        self._ctx_lock = threading.Lock()
        self._worker_id = f"runner-{uuid.uuid4().hex}"
        self._lease_seconds = 300.0

    # ---- chain lifecycle ----

    def start_chain(self, label: str) -> str:
        """Create a new chain and return its id. Thread-safe."""
        result = self._store.create_chain(label)
        cid = result["chain_id"]
        with self._ctx_lock:
            self._contexts[cid] = _ChainContext(cid)
        return cid

    def cancel(self, chain_id: str) -> None:
        """Mark a chain for cancellation. Active events finish; new ones are rejected."""
        ctx = self._contexts.get(chain_id)
        if ctx:
            ctx.cancelled.set()
        self._store.update_chain_status(chain_id, "cancelled")

    def is_cancelled(self, chain_id: str) -> bool:
        ctx = self._contexts.get(chain_id)
        if ctx and ctx.cancelled.is_set():
            return True
        status = self._store.get_chain_status(chain_id)
        return bool(status and status["status"] == ChainStatus.CANCELLED.value)

    def requeue_stale(self, stale_event_id: str) -> None:
        """Mark a stuck-running event back to PENDING so it can be retried."""
        ev = self._store.get_event(stale_event_id)
        if ev and ev["status"] == "running":
            self._store.requeue_stale_event(stale_event_id, max_seconds=300)

    def list_stale_running(self) -> list[dict[str, Any]]:
        return self._store.stale_running_events(max_seconds=300)

    # ---- execute ----

    async def execute(
        self,
        chain_id: str,
        runner_fn: Callable[[str, dict[str, Any], RunnerEvent], Awaitable[dict[str, Any]]],
    ) -> dict[str, Any]:
        """Walk all events in the chain, execute each, then compute aggregate status.

        Args:
            chain_id: ID of a previously created chain (from start_chain or ChainBuilder).
            runner_fn: Called as ``runner_fn(event_id, request, event)`` for each PENDING event.
                       Must return a result dict with at least a 'status' key.
        """
        if self._semaphore:
            async with self._semaphore:
                return await self._run_chain(chain_id, runner_fn)
        return await self._run_chain(chain_id, runner_fn)

    # ---- internal chain execution (bounded retries + backoff + cancellation) ----

    async def _run_chain(self, chain_id: str, runner_fn):
        """Execute events in durable sequence order with leases and restart-safe cancellation."""
        chain = self._store.get_chain_status(chain_id)
        if not chain:
            raise ValueError(f"unknown chain {chain_id}")
        if chain["status"] == ChainStatus.CANCELLED.value:
            return {"chain_id": chain_id, "status": ChainStatus.CANCELLED.name, "events": len(self._store.get_chain_events(chain_id)), "outcomes": {}}
        events = self._store.get_chain_events(chain_id)
        if not events:
            raise ValueError(f"chain {chain_id} has no persisted events")
        outcomes: dict[str, dict[str, Any]] = {}
        first_failure_status = None
        terminal = {item.value for item in (EventStatus.COMPLETED, EventStatus.FAILED, EventStatus.CANCELLED, EventStatus.BLOCKED, EventStatus.PARTIAL)}
        for raw_ev in events:
            eid = raw_ev["event_id"]
            if self.is_cancelled(chain_id):
                current = self._store.get_event(eid)
                if current and current["status"] not in terminal:
                    self._store.update_event_status(eid, EventStatus.CANCELLED.value)
                outcomes[eid] = {"status": EventStatus.CANCELLED.value}
                first_failure_status = EventStatus.CANCELLED
                break
            ev_data = self._store.get_event(eid)
            if not ev_data:
                continue
            if ev_data["status"] in terminal:
                outcomes[eid] = {"status": ev_data["status"]}
                continue
            parent_id = ev_data.get("parent_id")
            if parent_id:
                parent = self._store.get_event(parent_id)
                if parent and parent["status"] != EventStatus.COMPLETED.value:
                    # A child cannot run until its parent succeeds.
                    if parent["status"] in terminal:
                        self._store.update_event_status(eid, EventStatus.BLOCKED.value, error="parent event did not complete")
                        outcomes[eid] = {"status": EventStatus.BLOCKED.value}
                    continue
            claimed = self._store.claim_event(eid, self._worker_id, self._lease_seconds)
            if not claimed:
                latest = self._store.get_event(eid)
                outcomes[eid] = {"status": latest["status"] if latest else "pending"}
                continue
            fencing_token = claimed["fencing_token"]
            ev_data = claimed
            cfg_data = ev_data.get("retry_config") or {}
            cfg = _RetryConfig(
                max_retries=int(cfg_data.get("max_retries", self._default_retry.max_retries)),
                initial_delay_seconds=float(cfg_data.get("initial_delay_seconds", self._default_retry.initial_delay_seconds)),
                max_delay_seconds=float(cfg_data.get("max_delay_seconds", self._default_retry.max_delay_seconds)),
                backoff_multiplier=float(cfg_data.get("backoff_multiplier", self._default_retry.backoff_multiplier)),
            )
            attempts = 0
            delay = cfg.initial_delay_seconds
            while True:
                if self.is_cancelled(chain_id):
                    self._store.update_event_status(eid, EventStatus.CANCELLED.value, fencing_token=fencing_token)
                    outcomes[eid] = {"status": EventStatus.CANCELLED.value}
                    first_failure_status = EventStatus.CANCELLED
                    break
                try:
                    if attempts > 0 and delay > 0:
                        await asyncio.sleep(min(delay, cfg.max_delay_seconds))
                    if not self._store.renew_lease(eid, self._worker_id, fencing_token, self._lease_seconds):
                        outcomes[eid] = {"status": "lease_lost"}
                        break
                    raw_result = await self._invoke_with_lease(
                        runner_fn, eid, ev_data.get("request", {}), RunnerEvent.from_dict(ev_data), fencing_token
                    )
                    if self.is_cancelled(chain_id):
                        self._store.update_event_status(eid, EventStatus.CANCELLED.value, fencing_token=fencing_token)
                        outcomes[eid] = {"status": EventStatus.CANCELLED.value}
                        first_failure_status = EventStatus.CANCELLED
                        break
                    status_val = str(raw_result.get("status", "completed")).lower()
                    if status_val in ("failed", "failure"):
                        status_val = EventStatus.FAILED.value
                    elif status_val in ("partial", "at_risk"):
                        status_val = EventStatus.PARTIAL.value
                    else:
                        status_val = EventStatus.COMPLETED.value
                    result_summary = {k: v for k, v in raw_result.items() if k != "status"}
                    changed = self._store.update_event_status(
                        eid, status_val, result_summary=result_summary,
                        completed_at=datetime.now(UTC).isoformat(), fencing_token=fencing_token,
                    )
                    outcomes[eid] = {"status": status_val if changed else "lease_lost"}
                    if not changed:
                        break
                    if status_val == EventStatus.FAILED.value:
                        first_failure_status = EventStatus.FAILED
                    break
                except _LeaseLostError:
                    outcomes[eid] = {"status": "lease_lost"}
                    break
                except asyncio.CancelledError:
                    self._store.update_event_status(eid, EventStatus.CANCELLED.value, fencing_token=fencing_token)
                    outcomes[eid] = {"status": EventStatus.CANCELLED.value}
                    first_failure_status = EventStatus.CANCELLED
                    break
                except Exception as exc:
                    attempts += 1
                    if attempts > cfg.max_retries:
                        changed = self._store.update_event_status(
                            eid, EventStatus.FAILED.value, error=str(exc),
                            completed_at=datetime.now(UTC).isoformat(), fencing_token=fencing_token,
                        )
                        outcomes[eid] = {"status": EventStatus.FAILED.value if changed else "lease_lost"}
                        first_failure_status = EventStatus.FAILED
                        break
                    delay = min(max(delay, cfg.initial_delay_seconds) * cfg.backoff_multiplier, cfg.max_delay_seconds)
            if first_failure_status == EventStatus.CANCELLED:
                break
        persisted = self._store.get_chain_events(chain_id)
        statuses = {event["status"] for event in persisted}
        if statuses and statuses <= {EventStatus.CANCELLED.value}:
            agg_status = ChainStatus.CANCELLED
        elif EventStatus.FAILED.value in statuses:
            agg_status = ChainStatus.FAILED
        elif EventStatus.BLOCKED.value in statuses:
            agg_status = ChainStatus.BLOCKED
        elif statuses and statuses <= {EventStatus.COMPLETED.value}:
            agg_status = ChainStatus.COMPLETED
        elif EventStatus.RUNNING.value in statuses:
            agg_status = ChainStatus.RUNNING
        elif EventStatus.CANCELLED.value in statuses:
            agg_status = ChainStatus.CANCELLED
        elif EventStatus.PARTIAL.value in statuses:
            agg_status = ChainStatus.PARTIAL
        else:
            agg_status = ChainStatus.PENDING
        # Cancellation is monotonic and must survive process restart.
        current_chain = self._store.get_chain_status(chain_id)
        if current_chain and current_chain["status"] == ChainStatus.CANCELLED.value:
            agg_status = ChainStatus.CANCELLED
        self._store.update_chain_status(chain_id, agg_status.value)
        return {"chain_id": chain_id, "status": agg_status.name, "events": len(events), "outcomes": outcomes}

    async def _invoke_with_lease(self, runner_fn, event_id, request, event, fencing_token):
        """Keep the lease alive while an async worker runs; fence results after lease loss."""
        task = asyncio.create_task(runner_fn(event_id, request, event))
        interval = max(0.1, self._lease_seconds / 3)
        while not task.done():
            done, _ = await asyncio.wait({task}, timeout=interval)
            if done:
                break
            renewed = self._store.renew_lease(
                event_id, self._worker_id, fencing_token, self._lease_seconds
            )
            if not renewed:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                raise _LeaseLostError(f"lease lost for event {event_id}")
        return await task

    # ---- chain def deployment ----

    def deploy_definition(self, definition: ChainDefinition) -> str:
        """Persist a ChainDefinition into a RunnerStore-backed chain. Returns chain_id."""
        cid = self.start_chain(definition.label)
        event_map: dict[str, str] = {}  # label -> event_id for wiring children

        for i, step in enumerate(definition.steps):
            ev = RunnerEvent.create(
                chain_id=cid,
                label=step.label,
                worker=step.worker,
                request=step.request,
                parent_id=event_map[definition.steps[i - 1].label] if i > 0 else None,
                child_ids=[],
                retry_config={
                    "max_retries": step.retry.max_retries,
                    "initial_delay_seconds": step.retry.initial_delay_seconds,
                    "max_delay_seconds": step.retry.max_delay_seconds,
                    "backoff_multiplier": step.retry.backoff_multiplier,
                },
            )
            self._store.insert_event(ev)
            event_map[step.label] = ev.event_id

        # Wire children using resolved event IDs via a custom store call
        for i, step in enumerate(definition.steps):
            if not step.children_labels:
                continue
            child_ids = [event_map[cl] for cl in step.children_labels if cl in event_map]
            self._store.update_event_children(event_map[step.label], child_ids)

        return cid


# ---------------------------------------------------------------------------
# Module-level convenience singleton (optional)
# ---------------------------------------------------------------------------

_runner_instance: EventDrivenRunner | None = None


def get_runner(
    store=None, *, default_retry=None, max_concurrent_chains=4, ephemeral=False,
) -> EventDrivenRunner:
    global _runner_instance
    if _runner_instance is None or store is not None:
        effective_store = store or DurableEventStore(ephemeral=ephemeral)
        _runner_instance = EventDrivenRunner(
            store=effective_store,
            default_retry=default_retry,
            max_concurrent_chains=max_concurrent_chains,
        )
    return _runner_instance
