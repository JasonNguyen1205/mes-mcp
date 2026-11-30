"""Fail-closed mining coordinator for verified unified-MES-MCP query pages.

This module deliberately has no Oracle/DB-API connection path. Live reads must
be performed by UnifiedMcpPageFetcher, which calls only
oracle_mes_read_only_query. A scan is complete only after verified keyset pages
are durably checkpointed and (when configured) successfully indexed in ES.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import inspect
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

from ..pagination import KeysetCheckpoint, PaginationContractError, run_keyset_research

logger = logging.getLogger(__name__)


class MiningActivationBlocked(RuntimeError):
    """Raised when a caller attempts to use the retired direct-Oracle worker path."""


def _run_await(coro: Any) -> Any:
    """Resolve async operations while also supporting a synchronous indexer adapter."""
    if not inspect.isawaitable(coro):
        return coro
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # Never nest event loops or hide failures through an alternate execution path.
    coro.close()
    raise RuntimeError("MinerWorker must run outside an active asyncio event loop")


class MinerWorker:
    """Coordinate injected, schema-verified MCP page fetchers and durable checkpoints."""

    def __init__(self, redis_client: Any | None = None):
        # Kept only for import/API compatibility. Mining checkpoints are durable
        # in DurablePaginationStore, not Redis-only in-memory cursors.
        self._redis = redis_client
        self._scan_counter_key = "mes_mcp:sap:mining_progress"
        self._object_scans: dict[str, list[dict[str, Any]]] = {}

    def mine_object(
        self,
        oracle_client: Any = None,
        object_name: str = "",
        days_ago: int = 180,
        date_to: dt.date | None = None,
        es_client: Any | None = None,
        scan_id: int | None = None,
    ) -> dict[str, Any]:
        """Reject the retired direct-cursor API; it must never read SAP."""
        raise MiningActivationBlocked(
            "Direct Oracle mining is disabled. Use run_scope with a verified "
            "UnifiedMcpPageFetcher wired to oracle_mes_read_only_query."
        )

    def run_scope(
        self,
        *,
        object_name: str,
        scan_id: int,
        page_fetcher: Any,
        store: Any,
        scope_id: str,
        cursor_columns: Sequence[str],
        page_size: int,
        es_client: Any | None = None,
        cursor_directions: Sequence[str] | None = None,
        index_scope_id: str | None = None,
        snapshot_id: str | None = None,
        progress_context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run one verified bounded scope and atomically persist each page/checkpoint.

        The fetcher must be the adapter from mr_pagination.py. The adapter
        enforces SELECT/WITH, binds, verified columns, a bounded page size,
        deterministic composite keyset order, and the unified MCP tool path.
        """
        from ..mr_pagination import UnifiedMcpPageFetcher

        name = object_name.strip().upper()
        if not name or not name.replace("_", "").isalnum() or len(name) > 30:
            raise ValueError("object_name must be a simple verified object name")
        if isinstance(scan_id, bool) or not isinstance(scan_id, int) or scan_id < 1:
            raise ValueError("scan_id must be a positive stable integer for idempotent indexing")
        if not isinstance(page_fetcher, UnifiedMcpPageFetcher):
            raise MiningActivationBlocked(
                "Production mining requires UnifiedMcpPageFetcher; arbitrary callbacks "
                "and database cursors are not accepted."
            )
        if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= 1000:
            raise ValueError("page_size must be in [1, 1000]")
        columns = tuple(str(column).upper() for column in cursor_columns)
        if not columns or len(set(columns)) != len(columns):
            raise ValueError("cursor_columns must be non-empty and unique")

        saved = store.load_checkpoint(scope_id)
        if saved is not None and saved.scope_complete:
            return {
                "status": "COMPLETED_ALREADY",
                "object_name": name,
                "scan_id": scan_id,
                "pages_fetched": saved.pages_completed,
                "total_rows": saved.rows_seen,
                "scope_complete": True,
                "es_indexed": es_client is not None,
                "snapshot_id": snapshot_id,
            }

        scope_started_at = time.monotonic()
        last_page_committed_at = scope_started_at
        context = {str(key): value for key, value in (progress_context or {}).items() if value is not None}
        logger.info(
            "Mining scope started: object=%s scan=%d snapshot=%s scope=%s context=%s page_size=%d "
            "cursor_columns=%s resume_pages=%d resume_rows=%d resume_cursor=%s",
            name, scan_id, snapshot_id or "<none>", scope_id[:16], context, page_size,
            list(columns), saved.pages_completed if saved else 0,
            saved.rows_seen if saved else 0, saved.after_values if saved else None,
        )

        def commit_page(rows: Sequence[Mapping[str, Any]], checkpoint: KeysetCheckpoint) -> None:
            nonlocal last_page_committed_at
            # Index first: if indexing fails, do not advance the durable checkpoint.
            # ES IDs are deterministic for (object, scan_id, source identity), so a
            # retry after an indexing-success/store-failure is idempotent.
            if es_client is not None and rows:
                enriched_rows = [
                    {**dict(row), **({"_snapshot_id": snapshot_id} if snapshot_id else {})}
                    for row in rows
                ]
                indexed = _run_await(
                    es_client.index_rows(
                        name,
                        scan_id,
                        enriched_rows,
                        idempotency_scope=index_scope_id,
                        snapshot_id=snapshot_id,
                    )
                )
                if indexed != len(rows):
                    raise RuntimeError(
                        f"Elasticsearch acknowledged {indexed} of {len(rows)} rows; checkpoint not advanced"
                    )
            store.commit_page(rows, checkpoint)
            committed_at = time.monotonic()
            logger.info(
                "Mining page checkpointed: object=%s scan=%d snapshot=%s scope=%s context=%s "
                "page=%d page_rows=%d total_rows=%d complete=%s cursor=%s "
                "retry_count=0 page_elapsed=%.2fs scope_elapsed=%.2fs",
                name, scan_id, snapshot_id or "<none>", scope_id[:16], context,
                checkpoint.pages_completed, len(rows), checkpoint.rows_seen,
                checkpoint.scope_complete, checkpoint.after_values,
                committed_at - last_page_committed_at, committed_at - scope_started_at,
            )
            last_page_committed_at = committed_at

        result = run_keyset_research(
            page_fetcher,
            scope_id=scope_id,
            cursor_columns=columns,
            page_size=page_size,
            cursor_directions=cursor_directions,
            checkpoint=saved,
            commit_page=commit_page,
        )
        logger.info(
            "Mining scope finished: object=%s scan=%d pages=%d rows=%d complete=%s",
            name, scan_id, result.pages_completed, result.rows_seen, result.scope_complete,
        )
        return {
            "status": "COMPLETED" if result.scope_complete else "INCOMPLETE",
            "object_name": name,
            "scan_id": scan_id,
            "pages_fetched": result.pages_completed,
            "total_rows": result.rows_seen,
            "scope_complete": result.scope_complete,
            "checkpoint": result.checkpoint.to_dict(),
            "es_indexed": es_client is not None,
            "snapshot_id": snapshot_id,
        }


@dataclass(frozen=True)
class MiningJob:
    object_name: str
    days_ago: int = 180
    cron_expr: str | None = None
    next_run_ms: float = 0.0


class MiningScheduler:
    """Passive schedule registry; it cannot launch legacy direct-source scans."""

    def __init__(self) -> None:
        self._jobs: list[MiningJob] = []
        self._lock = threading.Lock()

    def add_job(
        self, object_name: str, days_ago: int = 180, cron_expr: str | None = None
    ) -> MiningJob:
        job = MiningJob(
            object_name=object_name.strip().upper(),
            days_ago=days_ago,
            cron_expr=cron_expr,
            next_run_ms=(int(time.time()) + 60) * 1000.0,
        )
        with self._lock:
            self._jobs.append(job)
        return job

    def run_pending(self, worker_factory: Callable[[], MinerWorker]) -> list[dict[str, Any]]:
        """Fail closed instead of invoking the retired direct-Oracle worker API."""
        with self._lock:
            pending = [job for job in self._jobs if job.next_run_ms <= time.time() * 1000]
        outcomes = []
        for job in pending:
            outcomes.append({
                "status": "BLOCKED",
                "object_name": job.object_name,
                "reason": "No approved object-specific query builder and verified schema contract is registered.",
            })
        return outcomes

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [job.__dict__.copy() for job in self._jobs]


_scheduler = MiningScheduler()


def get_mining_scheduler() -> MiningScheduler:
    """Return the passive schedule registry."""
    return _scheduler
