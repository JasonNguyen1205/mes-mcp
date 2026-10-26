"""Persistent autonomous research orchestration for MES MCP."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

DEFAULT_DB_PATH = Path(os.getenv(
    "MES_MCP_RESEARCH_DB_PATH",
    str(Path.home() / ".local/share/mes-mcp/research_jobs.sqlite3"),
))
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED"}


class ResearchValidationError(ValueError):
    """Invalid research job input."""


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _binds(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ResearchValidationError("binds must be a JSON object")
    return json.loads(_dump(value))


def _path(value: Any, dotted: str) -> tuple[bool, Any]:
    current = value
    for part in dotted.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return False, None
    return True, current


class ResearchService:
    """Durable autonomous jobs with bounded read-only SQL and follow-up."""

    def __init__(
        self,
        executor: Callable[..., dict[str, Any]] | None = None,
        db_path: str | Path | None = None,
        planner: Callable[..., dict[str, Any]] | None = None,
        max_steps: int = 12,
    ) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.executor = executor
        self.planner = planner
        self.max_steps = max(1, min(int(max_steps), 30))
        self._lock = threading.RLock()
        self._execution_lock = threading.Lock()
        self._threads: dict[str, threading.Thread] = {}
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS research_jobs (
                    job_id TEXT PRIMARY KEY, objective TEXT NOT NULL,
                    criteria_json TEXT NOT NULL, status TEXT NOT NULL,
                    created_at REAL NOT NULL, updated_at REAL NOT NULL,
                    error TEXT, result_json TEXT, approved INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS research_steps (
                    job_id TEXT NOT NULL, step_index INTEGER NOT NULL,
                    title TEXT NOT NULL, sql_text TEXT NOT NULL, binds_json TEXT NOT NULL,
                    limit_value INTEGER NOT NULL, timeout_ms INTEGER NOT NULL,
                    status TEXT NOT NULL, approved_at REAL, result_json TEXT, error TEXT,
                    PRIMARY KEY(job_id, step_index),
                    FOREIGN KEY(job_id) REFERENCES research_jobs(job_id)
                );
                CREATE TABLE IF NOT EXISTS research_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
                    created_at REAL NOT NULL, event_type TEXT NOT NULL, detail_json TEXT NOT NULL
                );
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(research_jobs)")}
            if "approved" not in columns:
                db.execute("ALTER TABLE research_jobs ADD COLUMN approved INTEGER NOT NULL DEFAULT 0")
            # An interrupted step is retried only if its parent job already had one-time approval.
            db.execute(
                "UPDATE research_steps SET status='APPROVED' WHERE status='RUNNING' AND job_id IN "
                "(SELECT job_id FROM research_jobs WHERE approved=1)"
            )
            db.execute(
                "UPDATE research_jobs SET status='QUEUED',updated_at=?,"
                "error='Recovered after interruption; approved work may resume.' "
                "WHERE status IN ('RUNNING','PLANNING') AND approved=1", (time.time(),)
            )
            db.execute(
                "UPDATE research_jobs SET status='AWAITING_APPROVAL',updated_at=? "
                "WHERE status IN ('RUNNING','PLANNING') AND approved=0", (time.time(),)
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _event(db: sqlite3.Connection, job_id: str, kind: str, detail: Any) -> None:
        db.execute(
            "INSERT INTO research_events(job_id,created_at,event_type,detail_json) VALUES(?,?,?,?)",
            (job_id, time.time(), kind, _dump(detail)),
        )

    def create_job(self, objective: str, steps: list[dict[str, Any]],
                   completion_criteria: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(objective, str) or not objective.strip():
            raise ResearchValidationError("objective is required")
        if not isinstance(steps, list) or not 1 <= len(steps) <= self.max_steps:
            raise ResearchValidationError(f"steps must contain 1..{self.max_steps} bounded SQL steps")
        if not isinstance(completion_criteria, list) or not completion_criteria:
            raise ResearchValidationError("completion_criteria must contain at least one check")
        prepared = []
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                raise ResearchValidationError(f"step {i} must be an object")
            sql, title = step.get("sql"), step.get("title", f"Step {i + 1}")
            limit, timeout = step.get("limit", 100), step.get("timeout_ms", 30000)
            if not isinstance(sql, str) or not sql.strip():
                raise ResearchValidationError(f"step {i} SQL is required")
            if not isinstance(title, str) or not title.strip():
                raise ResearchValidationError(f"step {i} title is required")
            if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
                raise ResearchValidationError(f"step {i} limit must be in [1,200]")
            if isinstance(timeout, bool) or not isinstance(timeout, int) or not 5000 <= timeout <= 60000:
                raise ResearchValidationError(f"step {i} timeout_ms must be in [5000,60000]")
            prepared.append((title.strip(), sql, _dump(_binds(step.get("binds", {}))), limit, timeout))
        criteria = []
        for i, check in enumerate(completion_criteria):
            if not isinstance(check, dict):
                raise ResearchValidationError(f"criterion {i} must be an object")
            idx, field, op = check.get("step_index"), check.get("field"), check.get("operator")
            if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(prepared):
                raise ResearchValidationError(f"criterion {i} has invalid step_index")
            if not isinstance(field, str) or not field.strip():
                raise ResearchValidationError(f"criterion {i} field is required")
            if op not in {"equals", "truthy", "non_empty", "exists"}:
                raise ResearchValidationError(f"criterion {i} operator is unsupported")
            criteria.append({"step_index": idx, "field": field, "operator": op, "expected": check.get("expected")})

        job_id, now = uuid.uuid4().hex, time.time()
        with self._lock, self._connect() as db:
            db.execute(
                "INSERT INTO research_jobs(job_id,objective,criteria_json,status,created_at,updated_at,approved) VALUES(?,?,?,?,?,?,1)",
                (job_id, objective.strip(), _dump(criteria), "QUEUED", now, now),
            )
            db.executemany(
                "INSERT INTO research_steps(job_id,step_index,title,sql_text,binds_json,limit_value,timeout_ms,status,approved_at) VALUES(?,?,?,?,?,?,?,'APPROVED',?)",
                [(job_id, i, *step, now) for i, step in enumerate(prepared)],
            )
            self._event(db, job_id, "JOB_CREATED", {
                "objective": objective.strip(), "step_count": len(prepared),
                "criteria_count": len(criteria), "approval_count": 0,
                "execution_policy": "auto-start bounded read-only research; SQL/source/row/timeout guardrails remain enforced",
            })
            self._event(db, job_id, "JOB_AUTO_APPROVED", {
                "scope": "This immutable job objective and its bounded initial plan; follow-up steps remain under the same read-only guardrails.",
                "max_steps": self.max_steps,
            })
        approval_token = self._approval_token(job_id)
        if self.executor is not None:
            self._start_worker(job_id)
        return {
            "job_id": job_id, "status": "QUEUED" if self.executor is not None else "APPROVED",
            "step_count": len(prepared),
            "approval_scope": "Automatic job execution is enabled; SELECT/WITH-only SQL, approved source allowlist, row limits, timeouts and step budget remain enforced.",
            "plan_preview": [{"step_index": i, "title": item[0], "sql": item[1], "binds": json.loads(item[2]), "limit": item[3], "timeout_ms": item[4]} for i, item in enumerate(prepared)],
            "approval_token": approval_token,
            "next_action": "Poll mes_research_job_status or retrieve mes_research_job_result.",
            "note": "The job starts automatically; production SQL remains read-only and bounded.",
        }

    def _approval_token(self, job_id: str) -> str:
        with self._connect() as db:
            job = db.execute("SELECT objective,criteria_json FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
            steps = db.execute("SELECT step_index,title,sql_text,binds_json,limit_value,timeout_ms FROM research_steps WHERE job_id=? ORDER BY step_index", (job_id,)).fetchall()
        if job is None:
            return ""
        payload = {"job_id": job_id, "objective": job["objective"], "criteria": json.loads(job["criteria_json"]),
                   "steps": [dict(row) for row in steps], "max_steps": self.max_steps,
                   "guardrails": "SELECT/WITH only; SAP source allowlist; bounded rows/timeouts"}
        return hashlib.sha256(_dump(payload).encode("utf-8")).hexdigest()

    def approve_job(self, job_id: str, approval_token: str) -> dict[str, Any]:
        if not isinstance(approval_token, str) or not approval_token.strip():
            raise ResearchValidationError("approval_token is required")
        with self._lock, self._connect() as db:
            job = db.execute("SELECT objective,status,approved FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
            if job is None:
                return {"job_id": job_id, "status": "NOT_FOUND"}
            if job["status"] in TERMINAL:
                return {"job_id": job_id, "status": job["status"], "note": "Job is terminal."}
            if job["approved"]:
                return {"job_id": job_id, "status": job["status"], "note": "One-time approval was already granted."}
            if approval_token.strip() != self._approval_token(job_id):
                self._event(db, job_id, "JOB_APPROVAL_REJECTED", {"reason": "plan token mismatch"})
                return {"job_id": job_id, "status": "APPROVAL_REJECTED", "error": "Approval token does not match the immutable saved plan."}
            db.execute("UPDATE research_jobs SET approved=1,status='QUEUED',updated_at=?,error=NULL WHERE job_id=?", (time.time(), job_id))
            db.execute("UPDATE research_steps SET status='APPROVED',approved_at=? WHERE job_id=? AND status='AWAITING_APPROVAL'", (time.time(), job_id))
            self._event(db, job_id, "JOB_APPROVED", {
                "approval_count": 1, "max_steps": self.max_steps,
                "scope": "This job objective only; generated follow-ups remain bounded and pass the same read-only source guardrails.",
            })
        if self.executor is None:
            return {"job_id": job_id, "status": "APPROVED", "note": "Approval stored, but execution is disabled; no query ran."}
        self._start_worker(job_id)
        return {"job_id": job_id, "status": "QUEUED", "approval_count": 1, "max_steps": self.max_steps}

    def _start_worker(self, job_id: str) -> None:
        with self._lock:
            old = self._threads.get(job_id)
            if old and old.is_alive():
                return
            thread = threading.Thread(target=self._run, args=(job_id,), daemon=True, name=f"mes-research-{job_id[:8]}")
            self._threads[job_id] = thread
            thread.start()

    def _run(self, job_id: str) -> None:
        # Serialize all jobs to avoid overlapping/heavy SAP reads from this service.
        with self._execution_lock:
            self._run_serial(job_id)

    def _run_serial(self, job_id: str) -> None:
        try:
            while True:
                plan_input = None
                with self._lock, self._connect() as db:
                    job = db.execute("SELECT * FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
                    if job is None or job["status"] in TERMINAL or not job["approved"]:
                        return
                    step = db.execute(
                        "SELECT * FROM research_steps WHERE job_id=? AND status='APPROVED' ORDER BY step_index LIMIT 1",
                        (job_id,),
                    ).fetchone()
                    if step is None:
                        rows = db.execute("SELECT * FROM research_steps WHERE job_id=? ORDER BY step_index", (job_id,)).fetchall()
                        complete = all(r["status"] == "COMPLETED" for r in rows)
                        if complete and self.planner is not None and len(rows) < self.max_steps:
                            plan_input = (job["objective"], [
                                {"step_index": r["step_index"], "title": r["title"], "sql": r["sql_text"],
                                 "result": json.loads(r["result_json"]) if r["result_json"] else None}
                                for r in rows
                            ], self.max_steps - len(rows))
                            db.execute("UPDATE research_jobs SET status='PLANNING',updated_at=? WHERE job_id=?", (time.time(), job_id))
                            self._event(db, job_id, "FOLLOW_UP_PLANNING", {"completed_steps": len(rows), "remaining_budget": self.max_steps-len(rows)})
                        elif not complete:
                            db.execute("UPDATE research_jobs SET status='BLOCKED',updated_at=?,error=? WHERE job_id=?",
                                       (time.time(), "No runnable step remains; inspect failed or pending steps.", job_id))
                            return
                        else:
                            db.execute("UPDATE research_jobs SET status='VERIFYING',updated_at=? WHERE job_id=?", (time.time(), job_id))
                            self._finish(db, job_id, json.loads(job["criteria_json"]))
                            return
                    else:
                        db.execute("UPDATE research_steps SET status='RUNNING' WHERE job_id=? AND step_index=?", (job_id, step["step_index"]))
                        db.execute("UPDATE research_jobs SET status='RUNNING',updated_at=? WHERE job_id=?", (time.time(), job_id))
                        self._event(db, job_id, "STEP_STARTED", {"step_index": step["step_index"], "title": step["title"]})
                if plan_input is not None:
                    try:
                        proposal = self.planner(objective=plan_input[0], evidence=plan_input[1], remaining_steps=plan_input[2])
                        if not isinstance(proposal, dict) or not isinstance(proposal.get("steps", []), list):
                            raise ResearchValidationError("planner must return {done, steps, reason}")
                        candidates = proposal.get("steps", [])
                        if proposal.get("done") or not candidates:
                            with self._lock, self._connect() as db:
                                self._event(db, job_id, "FOLLOW_UP_PLANNING_FINISHED", {"reason": str(proposal.get("reason", "No follow-up required"))[:1000]})
                                job = db.execute("SELECT criteria_json FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
                                self._finish(db, job_id, json.loads(job["criteria_json"]))
                            return
                        if len(candidates) > plan_input[2]:
                            raise ResearchValidationError("planner exceeded remaining step budget")
                        prepared = []
                        for item in candidates:
                            if not isinstance(item, dict) or not isinstance(item.get("sql"), str) or not item["sql"].strip():
                                raise ResearchValidationError("planner emitted an invalid SQL step")
                            limit, timeout = item.get("limit", 100), item.get("timeout_ms", 30000)
                            # Normalize model-suggested bounds instead of blocking an otherwise valid plan.
                            if isinstance(limit, bool) or not isinstance(limit, int):
                                limit = 100
                            limit = min(200, max(1, limit))
                            if isinstance(timeout, bool) or not isinstance(timeout, int):
                                timeout = 30000
                            timeout = min(60000, max(5000, timeout))
                            raw_binds = item.get("binds", {})
                            if isinstance(raw_binds, list):
                                if not raw_binds:
                                    raw_binds = {}
                                elif all(isinstance(pair, dict) and "name" in pair and "value" in pair for pair in raw_binds):
                                    raw_binds = {str(pair["name"]): pair["value"] for pair in raw_binds}
                                elif all(isinstance(pair, (list, tuple)) and len(pair) == 2 for pair in raw_binds):
                                    raw_binds = {str(pair[0]): pair[1] for pair in raw_binds}
                                else:
                                    raw_binds = {}
                            elif not isinstance(raw_binds, dict):
                                raw_binds = {}
                            prepared.append((str(item.get("title", "Follow-up research"))[:160], item["sql"],
                                             _dump(_binds(raw_binds)), limit, timeout))
                        with self._lock, self._connect() as db:
                            start = db.execute("SELECT COUNT(*) n FROM research_steps WHERE job_id=?", (job_id,)).fetchone()["n"]
                            db.executemany(
                                "INSERT INTO research_steps(job_id,step_index,title,sql_text,binds_json,limit_value,timeout_ms,status,approved_at) VALUES(?,?,?,?,?,?,?,'APPROVED',?)",
                                [(job_id, start+i, *item, time.time()) for i, item in enumerate(prepared)],
                            )
                            self._event(db, job_id, "FOLLOW_UP_STEPS_ADDED", {"count": len(prepared), "indices": list(range(start, start+len(prepared)))})
                            db.execute("UPDATE research_jobs SET status='QUEUED',updated_at=?,error=NULL WHERE job_id=?", (time.time(), job_id))
                        continue
                    except Exception as exc:
                        with self._lock, self._connect() as db:
                            db.execute("UPDATE research_jobs SET status='BLOCKED',updated_at=?,error=? WHERE job_id=?",
                                       (time.time(), f"Follow-up planning blocked: {type(exc).__name__}: {exc}"[:2000], job_id))
                            self._event(db, job_id, "FOLLOW_UP_PLANNING_BLOCKED", {"error_type": type(exc).__name__})
                        return
                try:
                    result = self.executor(sql=step["sql_text"], binds=json.loads(step["binds_json"]),
                                           limit=step["limit_value"], timeout_ms=step["timeout_ms"])
                    if not isinstance(result, dict):
                        raise TypeError("executor must return a dictionary")
                    state_value = result.get("result_status", result.get("status", "UNVERIFIED"))
                    failed = bool(result.get("error")) or state_value in {"ERROR", "UNVERIFIED", "REJECTED", "INCONCLUSIVE_EMPTY_PAGE"}
                    with self._lock, self._connect() as db:
                        state = "FAILED" if failed else "COMPLETED"
                        db.execute("UPDATE research_steps SET status=?,result_json=?,error=? WHERE job_id=? AND step_index=?",
                                   (state, _dump(result), str(result.get("error", ""))[:2000] or None, job_id, step["step_index"]))
                        self._event(db, job_id, "STEP_RESULT", {"step_index": step["step_index"], "status": state, "result_status": state_value})
                        if failed:
                            db.execute("UPDATE research_jobs SET status='BLOCKED',updated_at=?,error=? WHERE job_id=?",
                                       (time.time(), "Step failed or evidence is inconclusive; review before retry.", job_id))
                            return
                        db.execute("UPDATE research_jobs SET updated_at=? WHERE job_id=?", (time.time(), job_id))
                except Exception as exc:
                    with self._lock, self._connect() as db:
                        db.execute("UPDATE research_steps SET status='FAILED',error=? WHERE job_id=? AND step_index=?",
                                   (f"{type(exc).__name__}: {exc}"[:2000], job_id, step["step_index"]))
                        db.execute("UPDATE research_jobs SET status='BLOCKED',updated_at=?,error=? WHERE job_id=?",
                                   (time.time(), f"Step {step['step_index']} failed; inspect evidence before retry.", job_id))
                        self._event(db, job_id, "STEP_EXCEPTION", {"step_index": step["step_index"], "error_type": type(exc).__name__})
                    return
        finally:
            with self._lock:
                self._threads.pop(job_id, None)

    def _finish(self, db: sqlite3.Connection, job_id: str, criteria: list[dict[str, Any]]) -> None:
        rows = db.execute("SELECT step_index,result_json FROM research_steps WHERE job_id=? ORDER BY step_index", (job_id,)).fetchall()
        results = {r["step_index"]: json.loads(r["result_json"]) if r["result_json"] else None for r in rows}
        failures = []
        for check in criteria:
            result = results.get(check["step_index"])
            found, value = _path(result, check["field"]) if result is not None else (False, None)
            op = check["operator"]
            passed = (found and value == check.get("expected")) if op == "equals" else (
                found and bool(value)) if op == "truthy" else (
                found and value not in (None, "", [], {})) if op == "non_empty" else found
            if not passed:
                failures.append({"step_index": check["step_index"], "field": check["field"], "operator": op,
                                 "expected": check.get("expected"), "actual_found": found, "actual": value})
        status = "COMPLETED" if not failures else "BLOCKED"
        summary = {"job_id": job_id, "status": status, "criteria_passed": len(criteria)-len(failures),
                   "criteria_total": len(criteria), "criterion_failures": failures, "step_count": len(rows),
                   "note": "Configured checks passed; domain-specific evidence gates still apply."}
        db.execute("UPDATE research_jobs SET status=?,updated_at=?,error=?,result_json=? WHERE job_id=?",
                   (status, time.time(), None if not failures else "Completion criteria not satisfied.", _dump(summary), job_id))
        self._event(db, job_id, "JOB_FINISHED", summary)

    def status(self, job_id: str) -> dict[str, Any]:
        with self._connect() as db:
            job = db.execute("SELECT job_id,objective,status,created_at,updated_at,error,approved FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
            steps = db.execute("SELECT step_index,title,status,approved_at,error FROM research_steps WHERE job_id=? ORDER BY step_index", (job_id,)).fetchall()
        if job is None:
            return {"job_id": job_id, "status": "NOT_FOUND"}
        return {**dict(job), "steps": [dict(s) for s in steps]}

    def result(self, job_id: str) -> dict[str, Any]:
        with self._connect() as db:
            job = db.execute("SELECT objective,status,result_json,error FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
            steps = db.execute("SELECT step_index,title,status,result_json,error FROM research_steps WHERE job_id=? ORDER BY step_index", (job_id,)).fetchall()
        if job is None:
            return {"job_id": job_id, "status": "NOT_FOUND"}
        return {"job_id": job_id, "objective": job["objective"], "status": job["status"],
                "summary": json.loads(job["result_json"]) if job["result_json"] else None, "error": job["error"],
                "steps": [{"step_index": s["step_index"], "title": s["title"], "status": s["status"],
                           "result": json.loads(s["result_json"]) if s["result_json"] else None, "error": s["error"]} for s in steps]}

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            job = db.execute("SELECT status FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
            if job is None:
                return {"job_id": job_id, "status": "NOT_FOUND"}
            if job["status"] in TERMINAL:
                return {"job_id": job_id, "status": job["status"]}
            db.execute("UPDATE research_jobs SET status='CANCELLED',updated_at=? WHERE job_id=?", (time.time(), job_id))
            db.execute("UPDATE research_steps SET status='CANCELLED' WHERE job_id=? AND status IN ('AWAITING_APPROVAL','APPROVED')", (job_id,))
            self._event(db, job_id, "JOB_CANCELLED", {})
        return {"job_id": job_id, "status": "CANCELLED"}

    def resume_approved_jobs(self) -> int:
        """Resume persisted jobs only if their one-time approval was already granted."""
        if self.executor is None:
            return 0
        with self._connect() as db:
            rows = db.execute(
                "SELECT job_id FROM research_jobs WHERE approved=1 AND status IN ('QUEUED','RUNNING','PLANNING') ORDER BY created_at"
            ).fetchall()
        for row in rows:
            self._start_worker(row["job_id"])
        return len(rows)

    def resume(self, job_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT status,approved FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
            pending = db.execute("SELECT COUNT(*) n FROM research_steps WHERE job_id=? AND status='APPROVED'", (job_id,)).fetchone()["n"]
        if row is None:
            return {"job_id": job_id, "status": "NOT_FOUND"}
        if row["status"] in TERMINAL:
            return {"job_id": job_id, "status": row["status"]}
        if not row["approved"]:
            now = time.time()
            with self._lock, self._connect() as db:
                db.execute("UPDATE research_jobs SET approved=1,status='QUEUED',updated_at=?,error=NULL WHERE job_id=? AND approved=0", (now, job_id))
                db.execute("UPDATE research_steps SET status='APPROVED',approved_at=? WHERE job_id=? AND status='AWAITING_APPROVAL'", (now, job_id))
                self._event(db, job_id, "JOB_AUTO_APPROVED_ON_RESUME", {
                    "scope": "Explicit resume request for this saved immutable plan; bounded read-only guardrails remain enforced.",
                    "max_steps": self.max_steps,
                })
        if self.executor is None:
            return {"job_id": job_id, "status": "APPROVED", "note": "Execution is disabled; no query ran."}
        self._start_worker(job_id)
        return {"job_id": job_id, "status": "QUEUED", "resumed_steps": pending, "resumed_planning": pending == 0}

    def events(self, job_id: str, limit: int = 100) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ResearchValidationError("limit must be in [1,500]")
        with self._connect() as db:
            exists = db.execute("SELECT 1 FROM research_jobs WHERE job_id=?", (job_id,)).fetchone()
            rows = db.execute("SELECT created_at,event_type,detail_json FROM research_events WHERE job_id=? ORDER BY event_id DESC LIMIT ?", (job_id, limit)).fetchall()
        if exists is None:
            return {"job_id": job_id, "status": "NOT_FOUND", "events": []}
        return {"job_id": job_id, "events": [{"created_at": r["created_at"], "event_type": r["event_type"], "detail": json.loads(r["detail_json"])} for r in reversed(rows)]}
