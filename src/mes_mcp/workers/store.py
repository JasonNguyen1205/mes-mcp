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

DEFAULT_DB_PATH = Path(os.getenv(
    "MES_MCP_WORKER_DB_PATH",
    str(Path.home() / ".local" / "share" / "mes-mcp" / "worker_runs.sqlite3"),
))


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
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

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
                        raise WorkerRunConflict("request_id was already used with a different worker payload")
                    state = {"COMPLETED": "REPLAY", "RUNNING": "IN_PROGRESS"}.get(row["status"], "BLOCKED")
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
            return {"state": "NEW", "run_id": run_id, "status": "RUNNING", "result": None}
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def checkpoint(self, run_id: str, ordinal: int, checkpoint_key: str, payload: dict[str, Any]) -> None:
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
            if run is None or run["status"] != "RUNNING":
                raise ValueError("checkpoint requires an existing RUNNING worker execution")
            existing = db.execute(
                "SELECT checkpoint_key,payload_hash FROM worker_checkpoints WHERE run_id=? AND ordinal=?",
                (run_id, ordinal),
            ).fetchone()
            if existing is not None:
                if existing["checkpoint_key"] != checkpoint_key or existing["payload_hash"] != payload_hash:
                    raise WorkerRunConflict("checkpoint ordinal already contains different evidence")
                db.commit()
                return
            last = db.execute(
                "SELECT COALESCE(MAX(ordinal), -1) AS last_ordinal FROM worker_checkpoints WHERE run_id=?",
                (run_id,),
            ).fetchone()["last_ordinal"]
            if ordinal != last + 1:
                raise ValueError("checkpoint ordinals must be committed contiguously")
            db.execute(
                "INSERT INTO worker_checkpoints(run_id,ordinal,checkpoint_key,payload_json,payload_hash,committed_at) "
                "VALUES(?,?,?,?,?,?)",
                (run_id, ordinal, checkpoint_key, payload_json, payload_hash, time.time()),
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
                "WHERE run_id=? ORDER BY ordinal", (run_id,),
            ).fetchall()
        return [
            {"ordinal": row["ordinal"], "checkpoint_key": row["checkpoint_key"],
             "payload": json.loads(row["payload_json"]), "committed_at": row["committed_at"]}
            for row in rows
        ]

    def complete(self, run_id: str, result: dict[str, Any]) -> None:
        encoded = self._encode(result)
        with closing(self._connect()) as db:
            cursor = db.execute(
                "UPDATE worker_runs SET status='COMPLETED',updated_at=?,result_json=?,error=NULL "
                "WHERE run_id=? AND status='RUNNING'",
                (time.time(), encoded, run_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("worker execution is not RUNNING; refusing terminal-state overwrite")

    def fail(self, run_id: str, error: str) -> None:
        with closing(self._connect()) as db:
            db.execute(
                "UPDATE worker_runs SET status='FAILED',updated_at=?,error=? "
                "WHERE run_id=? AND status='RUNNING'",
                (time.time(), str(error)[:2000], run_id),
            )


def execute_persisted(
    store: WorkerRunStore,
    *,
    worker: str,
    request_id: str | None,
    request: dict[str, Any],
    execute: Callable[[], dict[str, Any]],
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
            "verdict": "EXECUTION_ALREADY_IN_PROGRESS" if in_progress else "EXECUTION_TERMINAL_FAILURE",
            "summary": (
                "A matching request is already running; it was not executed again."
                if in_progress else "A matching request previously failed; it was not executed again."
            ),
            "blockers": [
                "matching_request_id_has_nonterminal_execution"
                if in_progress else "matching_request_id_has_terminal_failure"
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
            run_id, 0, "execution_started",
            {"event": "execution_started", "worker": worker},
        )
        result = dict(execute())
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
