from __future__ import annotations

import json
import hashlib
from contextlib import closing
import os
import sqlite3
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

DEFAULT_DB_PATH = Path(
    os.getenv(
        "MES_MCP_WORKER_DB_PATH",
        str(Path.home() / ".local" / "share" / "mes-mcp" / "worker_runs.sqlite3"),
    )
)


class WorkerRunConflict(ValueError):
    """An idempotency key was reused for a different worker request."""


class WorkerRunStore:
    """Durable invocation ledger with idempotent replay and ordered checkpoints.

    Request bodies are hashed, not stored. Results and explicit checkpoints are
    stored locally in a private SQLite database. A RUNNING claim is never
    automatically re-executed after a caller retry.
    """

    def __init__(self, db_path: str | Path | None = None, *, ephemeral: bool = False) -> None:
        self._temporary_directory = (
            tempfile.TemporaryDirectory(prefix="mes-mcp-worker-runs-")
            if ephemeral and db_path is None
            else None
        )
        if db_path is not None:
            self.db_path = Path(db_path)
        elif self._temporary_directory is not None:
            self.db_path = Path(self._temporary_directory.name) / "worker_runs.sqlite3"
        else:
            self.db_path = Path(os.getenv("MES_MCP_WORKER_DB_PATH", str(DEFAULT_DB_PATH)))
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS worker_runs (
                    run_id TEXT PRIMARY KEY,
                    worker TEXT NOT NULL,
                    request_id TEXT,
                    request_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    result_json TEXT,
                    error TEXT
                );
                CREATE UNIQUE INDEX IF NOT EXISTS ux_worker_runs_request
                    ON worker_runs(worker, request_id) WHERE request_id IS NOT NULL;
                CREATE TABLE IF NOT EXISTS worker_checkpoints (
                    run_id TEXT NOT NULL REFERENCES worker_runs(run_id),
                    ordinal INTEGER NOT NULL,
                    checkpoint_key TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    committed_at REAL NOT NULL,
                    PRIMARY KEY(run_id, ordinal),
                    UNIQUE(run_id, checkpoint_key)
                );
            """)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=5000")
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=5000")
        return db

    @staticmethod
    def _encode(value: Any) -> str:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )

    def begin(self, worker: str, request_id: str | None, request: dict[str, Any]) -> dict[str, Any]:
        if not worker or not worker.strip():
            raise ValueError("worker name must not be blank")
        if request_id is not None and (
            not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128
        ):
            raise ValueError("request_id must contain 1..128 non-whitespace characters")
        request_hash = hashlib.sha256(self._encode(request).encode("utf-8")).hexdigest()
        now = time.time()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            if request_id is not None:
                row = db.execute(
                    "SELECT * FROM worker_runs WHERE worker=? AND request_id=?",
                    (worker, request_id),
                ).fetchone()
                if row is not None:
                    if row["request_hash"] != request_hash:
                        raise WorkerRunConflict(
                            "request_id was already used with a different worker payload"
                        )
                    state = {
                        "COMPLETED": "REPLAY",
                        "RUNNING": "IN_PROGRESS",
                        "RESUMING": "IN_PROGRESS",
                    }.get(row["status"], "BLOCKED")
                    db.commit()
                    return {
                        "state": state,
                        "run_id": row["run_id"],
                        "status": row["status"],
                        "result": json.loads(row["result_json"]) if row["result_json"] else None,
                    }
            run_id = uuid.uuid4().hex
            db.execute(
                "INSERT INTO worker_runs(run_id,worker,request_id,request_hash,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (run_id, worker, request_id, request_hash, "RUNNING", now, now),
            )
            db.commit()
            return {
                "state": "NEW",
                "run_id": run_id,
                "status": "RUNNING",
                "result": None,
            }
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def checkpoint(
        self, run_id: str, ordinal: int, checkpoint_key: str, payload: dict[str, Any]
    ) -> None:
        if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 0:
            raise ValueError("checkpoint ordinal must be a non-negative integer")
        if not checkpoint_key or not checkpoint_key.strip():
            raise ValueError("checkpoint_key must not be blank")
        payload_json = self._encode(payload)
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            run = db.execute("SELECT status FROM worker_runs WHERE run_id=?", (run_id,)).fetchone()
            if run is None or run["status"] not in {"RUNNING", "RESUMING"}:
                raise ValueError("checkpoint requires an active RUNNING or RESUMING execution")
            existing = db.execute(
                "SELECT checkpoint_key,payload_hash FROM worker_checkpoints WHERE run_id=? AND ordinal=?",
                (run_id, ordinal),
            ).fetchone()
            if existing is not None:
                if (
                    existing["checkpoint_key"] != checkpoint_key
                    or existing["payload_hash"] != payload_hash
                ):
                    raise WorkerRunConflict(
                        "checkpoint ordinal already contains different evidence"
                    )
                db.commit()
                return
            last = db.execute(
                "SELECT COALESCE(MAX(ordinal), -1) AS last_ordinal FROM worker_checkpoints WHERE run_id=?",
                (run_id,),
            ).fetchone()["last_ordinal"]
            if ordinal != last + 1:
                raise ValueError("checkpoint ordinals must be committed contiguously")
            committed_at = time.time()
            db.execute(
                "INSERT INTO worker_checkpoints(run_id,ordinal,checkpoint_key,payload_json,payload_hash,committed_at) "
                "VALUES(?,?,?,?,?,?)",
                (
                    run_id,
                    ordinal,
                    checkpoint_key,
                    payload_json,
                    payload_hash,
                    committed_at,
                ),
            )
            db.execute(
                "UPDATE worker_runs SET updated_at=? WHERE run_id=? AND status='RUNNING'",
                (committed_at, run_id),
            )
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def checkpoints(self, run_id: str) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT ordinal,checkpoint_key,payload_json,committed_at FROM worker_checkpoints "
                "WHERE run_id=? ORDER BY ordinal",
                (run_id,),
            ).fetchall()
        return [
            {
                "ordinal": row["ordinal"],
                "checkpoint_key": row["checkpoint_key"],
                "payload": json.loads(row["payload_json"]),
                "committed_at": row["committed_at"],
            }
            for row in rows
        ]

    def stale_runs(
        self, stale_after_seconds: float, *, now: float | None = None
    ) -> list[dict[str, Any]]:
        """List stale RUNNING candidates without changing their durable state."""
        if isinstance(stale_after_seconds, bool) or stale_after_seconds <= 0:
            raise ValueError("stale_after_seconds must be positive")
        observed_at = time.time() if now is None else now
        cutoff = observed_at - stale_after_seconds
        with closing(self._connect()) as db:
            rows = db.execute(
                """
                SELECT r.run_id, r.worker, r.request_id, r.status, r.created_at, r.updated_at,
                       COUNT(c.ordinal) AS checkpoint_count, MAX(c.committed_at) AS last_checkpoint_at
                FROM worker_runs AS r
                LEFT JOIN worker_checkpoints AS c ON c.run_id = r.run_id
                WHERE r.status IN ('RUNNING', 'RESUMING') AND r.updated_at <= ?
                GROUP BY r.run_id
                ORDER BY r.created_at
                """,
                (cutoff,),
            ).fetchall()
        return [
            {
                "run_id": row["run_id"],
                "worker": row["worker"],
                "request_id": row["request_id"],
                "status": row["status"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "age_seconds": max(0.0, observed_at - row["updated_at"]),
                "checkpoint_count": row["checkpoint_count"],
                "last_checkpoint_at": row["last_checkpoint_at"],
                "recovery_action": "OPERATOR_REVIEW_REQUIRED",
            }
            for row in rows
        ]

    def reconcile_orphaned_run(
        self,
        run_id: str,
        *,
        confirmed_orphaned: bool,
        reason: str,
        stale_after_seconds: float,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Mark a verified orphan as ABANDONED; never auto-retry or auto-reconcile."""
        if confirmed_orphaned is not True:
            raise ValueError("explicit operator confirmation is required")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("a non-empty reconciliation reason is required")
        if isinstance(stale_after_seconds, bool) or stale_after_seconds <= 0:
            raise ValueError("stale_after_seconds must be positive")
        observed_at = time.time() if now is None else now
        cutoff = observed_at - stale_after_seconds
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT run_id, worker, status, updated_at FROM worker_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None:
                raise ValueError("worker execution does not exist")
            if row["status"] not in {"RUNNING", "RESUMING"}:
                raise ValueError("only active or resuming executions can be reconciled")
            if row["updated_at"] > cutoff:
                raise ValueError("worker execution has not exceeded the stale threshold")
            error = f"ABANDONED after operator review: {reason.strip()}"[:2000]
            cursor = db.execute(
                "UPDATE worker_runs SET status='ABANDONED', updated_at=?, error=? "
                "WHERE run_id=? AND status IN ('RUNNING', 'RESUMING') AND updated_at=?",
                (observed_at, error, run_id, row["updated_at"]),
            )
            if cursor.rowcount != 1:
                raise ValueError("worker execution changed during reconciliation")
            db.commit()
            return {
                "run_id": row["run_id"],
                "worker": row["worker"],
                "previous_status": "RUNNING",
                "status": "ABANDONED",
                "reason": reason.strip(),
            }
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def checkpoint_page(
        self,
        run_id: str,
        *,
        source: str,
        scope_id: str,
        page_number: int,
        cursor_before: list[Any] | tuple[Any, ...] | None,
        cursor_after: list[Any] | tuple[Any, ...] | None,
        rows: list[dict[str, Any]],
        scope_complete: bool,
    ) -> None:
        """Persist one validated, complete page and its continuation state."""
        if not isinstance(source, str) or not source.strip():
            raise ValueError("page source must be a non-empty string")
        if not isinstance(scope_id, str) or not scope_id.strip():
            raise ValueError("page scope_id must be a non-empty string")
        if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
            raise ValueError("page_number must be a positive integer")
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("page rows must be a list of mappings")
        if not isinstance(scope_complete, bool):
            raise ValueError("scope_complete must be boolean")
        before = list(cursor_before) if cursor_before is not None else None
        after = list(cursor_after) if cursor_after is not None else None
        if not scope_complete and rows and after == before:
            raise ValueError("non-terminal page must advance its cursor")
        existing_pages = [
            item
            for item in self.checkpoints(run_id)
            if item["payload"].get("event") == "page_committed"
            and item["payload"].get("source") == source
            and item["payload"].get("scope_id") == scope_id
        ]
        expected_page = len(existing_pages) + 1
        if page_number != expected_page:
            raise ValueError("page numbers must be committed contiguously")
        if existing_pages:
            previous = existing_pages[-1]["payload"]
            if previous.get("scope_complete") is True:
                raise ValueError("cannot append a page after scope completion")
            if before != previous.get("cursor_after"):
                raise ValueError("page cursor does not continue from the previous committed page")
        elif before is not None:
            raise ValueError("first page must start without a cursor")
        payload = {
            "event": "page_committed",
            "source": source,
            "scope_id": scope_id,
            "page_number": page_number,
            "cursor_before": before,
            "cursor_after": after,
            "row_count": len(rows),
            "rows": rows,
            "scope_complete": scope_complete,
        }
        self.checkpoint(
            run_id,
            len(self.checkpoints(run_id)),
            f"page:{source}:{scope_id}:{page_number}",
            payload,
        )

    def resume_pages(self, run_id: str, *, source: str, scope_id: str) -> dict[str, Any]:
        """Rehydrate only committed pages for an exact source and scope."""
        pages = [
            item["payload"]
            for item in self.checkpoints(run_id)
            if item["payload"].get("event") == "page_committed"
            and item["payload"].get("source") == source
            and item["payload"].get("scope_id") == scope_id
        ]
        pages.sort(key=lambda item: item["page_number"])
        rows: list[dict[str, Any]] = []
        previous_cursor = None
        for expected, page in enumerate(pages, start=1):
            if page.get("page_number") != expected:
                raise WorkerRunConflict("persisted page sequence is not contiguous")
            if page.get("cursor_before") != previous_cursor:
                raise WorkerRunConflict("persisted page cursor chain is inconsistent")
            page_rows = page.get("rows")
            if not isinstance(page_rows, list) or len(page_rows) != page.get("row_count"):
                raise WorkerRunConflict("persisted page row payload is incomplete")
            rows.extend(page_rows)
            previous_cursor = page.get("cursor_after")
        complete = bool(pages and pages[-1].get("scope_complete") is True)
        return {
            "source": source,
            "scope_id": scope_id,
            "pages_completed": len(pages),
            "rows_seen": len(rows),
            "rows": rows,
            "after_values": previous_cursor,
            "scope_complete": complete,
        }

    def claim_resume(
        self,
        run_id: str,
        *,
        confirmed_orphaned: bool,
        stale_after_seconds: float,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Acquire an explicit operator-approved resume claim for an orphaned run."""
        if confirmed_orphaned is not True:
            raise ValueError("explicit operator confirmation is required before resume")
        if isinstance(stale_after_seconds, bool) or stale_after_seconds <= 0:
            raise ValueError("stale_after_seconds must be positive")
        observed_at = time.time() if now is None else now
        cutoff = observed_at - stale_after_seconds
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT run_id, worker, status, updated_at FROM worker_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if row is None:
                raise ValueError("worker execution does not exist")
            if row["status"] not in {"RUNNING", "RESUMING"}:
                raise ValueError("only active orphaned executions can be resumed")
            if row["updated_at"] > cutoff:
                raise ValueError("worker execution has not exceeded the stale threshold")
            cursor = db.execute(
                "UPDATE worker_runs SET status='RESUMING', updated_at=? "
                "WHERE run_id=? AND status IN ('RUNNING', 'RESUMING') AND updated_at=?",
                (observed_at, run_id, row["updated_at"]),
            )
            if cursor.rowcount != 1:
                raise ValueError("worker execution changed during resume claim")
            db.commit()
            return {
                "run_id": row["run_id"],
                "worker": row["worker"],
                "previous_status": row["status"],
                "status": "RESUMING",
                "resume_confirmed": True,
            }
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def complete(self, run_id: str, result: dict[str, Any]) -> None:
        encoded = self._encode(result)
        with closing(self._connect()) as db:
            cursor = db.execute(
                "UPDATE worker_runs SET status='COMPLETED',updated_at=?,result_json=?,error=NULL "
                "WHERE run_id=? AND status IN ('RUNNING', 'RESUMING')",
                (time.time(), encoded, run_id),
            )
            if cursor.rowcount != 1:
                raise ValueError(
                    "worker execution is not RUNNING; refusing terminal-state overwrite"
                )

    def fail(self, run_id: str, error: str) -> None:
        with closing(self._connect()) as db:
            db.execute(
                "UPDATE worker_runs SET status='FAILED',updated_at=?,error=? "
                "WHERE run_id=? AND status IN ('RUNNING', 'RESUMING')",
                (time.time(), str(error)[:2000], run_id),
            )


def execute_persisted(
    store: WorkerRunStore,
    *,
    worker: str,
    request_id: str | None,
    request: dict[str, Any],
    execute: Callable[[], dict[str, Any]],
    execute_checkpointed: Callable[[Callable[[str, dict[str, Any]], None]], dict[str, Any]]
    | None = None,
) -> dict[str, Any]:
    """Run once per request id; replay terminal results and reject in-flight retries."""
    claim = store.begin(worker, request_id, request)
    if claim["state"] == "REPLAY":
        replay = dict(claim["result"] or {})
        replay["replayed"] = True
        replay["durable_run_id"] = claim["run_id"]
        return replay
    if claim["state"] in {"IN_PROGRESS", "BLOCKED"}:
        in_progress = claim["state"] == "IN_PROGRESS"
        return {
            "worker": worker,
            "status": "unverified",
            "verdict": "EXECUTION_ALREADY_IN_PROGRESS"
            if in_progress
            else "EXECUTION_TERMINAL_FAILURE",
            "summary": (
                "A matching request is already running; it was not executed again."
                if in_progress
                else "A matching request previously failed; it was not executed again."
            ),
            "blockers": [
                "matching_request_id_has_nonterminal_execution"
                if in_progress
                else "matching_request_id_has_terminal_failure"
            ],
            "execution_id": claim["run_id"],
            "durable_run_id": claim["run_id"],
            "durable_run_status": claim["status"],
            "read_only": True,
            "side_effects": False,
        }
    run_id = claim["run_id"]
    try:
        store.checkpoint(
            run_id,
            0,
            "execution_started",
            {"event": "execution_started", "worker": worker},
        )

        def record_stage(checkpoint_key: str, payload: dict[str, Any]) -> None:
            if not isinstance(checkpoint_key, str) or not checkpoint_key.startswith("stage:"):
                raise ValueError("collector checkpoints must use a stage: key")
            if not isinstance(payload, dict):
                raise ValueError("stage checkpoint payload must be a mapping")
            store.checkpoint(
                run_id,
                len(store.checkpoints(run_id)),
                checkpoint_key,
                payload,
            )

        result = dict(
            execute_checkpointed(record_stage) if execute_checkpointed is not None else execute()
        )
        result["execution_id"] = run_id
        result["durable_run_id"] = run_id
        result["durable_run_status"] = "COMPLETED"
        result["replayed"] = False
        store.checkpoint(
            run_id,
            len(store.checkpoints(run_id)),
            "execution_result_ready",
            {
                "event": "execution_result_ready",
                "worker": worker,
                "status": result.get("status"),
                "verdict": result.get("verdict"),
                "duration_ms": result.get("duration_ms"),
                "evidence_count": len(result.get("evidence") or []),
                "blocker_count": len(result.get("blockers") or []),
                "read_only": result.get("read_only"),
                "side_effects": result.get("side_effects"),
            },
        )
        store.complete(run_id, result)
        return result
    except BaseException as exc:
        try:
            store.checkpoint(
                run_id,
                len(store.checkpoints(run_id)),
                "execution_failed",
                {"event": "execution_failed", "error_type": type(exc).__name__},
            )
        except Exception:
            pass
        store.fail(run_id, f"{type(exc).__name__}: {exc}")
        raise
