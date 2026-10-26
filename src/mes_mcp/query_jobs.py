from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

_DB_PATH = Path.home() / ".local" / "share" / "mes-mcp" / "query_jobs.sqlite3"
_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
_LOCK = threading.Lock()


class QueryJobStore:
    """Persist bounded read-only query jobs so callers can poll after transport failures."""

    def __init__(self) -> None:
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS query_jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    request_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT
                )
            """)
            # A process restart cannot safely resume an in-flight DB cursor.
            # Mark stale jobs explicitly rather than leaving them RUNNING forever.
            db.execute(
                "UPDATE query_jobs SET status='INTERRUPTED', updated_at=?, error=? WHERE status IN ('QUEUED','RUNNING')",
                (time.time(), "MCP process restarted before job completion; rerun only after checking prior evidence."),
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(_DB_PATH, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def start(self, request: dict[str, Any], worker: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        job_id = uuid.uuid4().hex
        now = time.time()
        with _LOCK, self._connect() as db:
            db.execute(
                "INSERT INTO query_jobs VALUES (?, ?, ?, ?, ?, NULL, NULL)",
                (job_id, "QUEUED", now, now, json.dumps(request, default=str)),
            )
        thread = threading.Thread(target=self._run, args=(job_id, worker), daemon=True, name=f"mes-query-{job_id[:8]}")
        thread.start()
        return {"job_id": job_id, "status": "QUEUED", "poll_tool": "sap_query_job_status", "result_tool": "sap_query_job_result"}

    def _run(self, job_id: str, worker: Callable[[], dict[str, Any]]) -> None:
        with _LOCK, self._connect() as db:
            db.execute("UPDATE query_jobs SET status='RUNNING', updated_at=? WHERE job_id=?", (time.time(), job_id))
        try:
            result = worker()
            status = "COMPLETED" if not result.get("error") and result.get("result_status") not in {"ERROR", "UNVERIFIED"} else "COMPLETED_WITH_GAPS"
            with _LOCK, self._connect() as db:
                db.execute("UPDATE query_jobs SET status=?, updated_at=?, result_json=? WHERE job_id=?",
                           (status, time.time(), json.dumps(result, default=str), job_id))
        except BaseException as exc:
            with _LOCK, self._connect() as db:
                db.execute("UPDATE query_jobs SET status='FAILED', updated_at=?, error=? WHERE job_id=?",
                           (time.time(), f"{type(exc).__name__}: {exc}"[:2000], job_id))

    def status(self, job_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT job_id,status,created_at,updated_at,error FROM query_jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            return {"status": "NOT_FOUND", "job_id": job_id, "note": "Unknown job id; do not infer query result."}
        return dict(row)

    def result(self, job_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT status,result_json,error FROM query_jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            return {"status": "NOT_FOUND", "job_id": job_id}
        if row["result_json"] is None:
            return {"status": row["status"], "job_id": job_id, "error": row["error"], "note": "Result is not available yet; poll sap_query_job_status."}
        return {"job_id": job_id, "job_status": row["status"], "result": json.loads(row["result_json"])}
