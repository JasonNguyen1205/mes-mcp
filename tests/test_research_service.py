from __future__ import annotations

import time

import pytest

from mes_mcp.services.research_service import ResearchService, ResearchValidationError


def _wait(service: ResearchService, job_id: str, statuses: set[str], timeout: float = 3.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = service.status(job_id)
        if current["status"] in statuses:
            return current
        time.sleep(0.01)
    pytest.fail(f"job did not reach {statuses}; last={service.status(job_id)}")


def _plan():
    sql = "SELECT COL FROM SAPSR3.DD03L@S4 WHERE TABNAME=:name ORDER BY POSITION"
    return {
        "objective": "Verify bounded metadata evidence",
        "steps": [{"title": "Read metadata", "sql": sql, "binds": {"name": "MATDOC"}, "limit": 20, "timeout_ms": 10000}],
        "criteria": [{"step_index": 0, "field": "rows", "operator": "non_empty"}],
        "sql": sql,
    }


def _approve(service: ResearchService, job: dict) -> dict:
    return service.approve_job(job["job_id"], job["approval_token"])


def test_job_auto_starts_immutable_plan_without_approval_gate(tmp_path):
    calls = []
    plan = _plan()
    service = ResearchService(executor=lambda **kwargs: calls.append(kwargs) or {"result_status": "VERIFIED", "rows": [1]}, db_path=tmp_path / "jobs.sqlite3")
    created = service.create_job(plan["objective"], plan["steps"], plan["criteria"])
    assert created["status"] == "QUEUED"
    assert created["plan_preview"][0]["sql"] == plan["sql"]
    _wait(service, created["job_id"], {"COMPLETED", "BLOCKED"})
    assert len(calls) == 1
    assert calls[0]["sql"] == plan["sql"]
    assert service.result(created["job_id"])["status"] == "COMPLETED"
    assert service.approve_job(created["job_id"], created["approval_token"])["status"] == "COMPLETED"


def test_dynamic_followup_steps_run_under_same_single_approval(tmp_path):
    calls = []
    plan = _plan()
    followup_sql = "SELECT COL FROM SAPSR3.DD03L@S4 WHERE TABNAME=:name AND POSITION > :after_id ORDER BY POSITION"

    def executor(**kwargs):
        calls.append(kwargs["sql"])
        return {"result_status": "VERIFIED", "rows": [{"COL": len(calls)}], "page_exhausted": True}

    def planner(*, objective, evidence, remaining_steps):
        assert objective == plan["objective"]
        assert evidence and remaining_steps >= 1
        if len(evidence) == 1:
            return {"done": False, "steps": [{"title": "Follow-up metadata page", "sql": followup_sql,
                    "binds": {"name": "MATDOC", "after_id": 10}, "limit": 20, "timeout_ms": 10000}]}
        return {"done": True, "steps": [], "reason": "Enough evidence for this bounded objective"}

    service = ResearchService(executor=executor, planner=planner, max_steps=4, db_path=tmp_path / "jobs.sqlite3")
    created = service.create_job(plan["objective"], plan["steps"], plan["criteria"])
    _approve(service, created)
    _wait(service, created["job_id"], {"COMPLETED", "BLOCKED"})
    assert calls == [plan["sql"], followup_sql]
    assert service.status(created["job_id"])["approved"] == 1
    events = service.events(created["job_id"])["events"]
    assert sum(e["event_type"] == "JOB_AUTO_APPROVED" for e in events) == 1
    assert any(e["event_type"] == "FOLLOW_UP_STEPS_ADDED" for e in events)


def test_unverified_executor_result_blocks_job(tmp_path):
    plan = _plan()
    service = ResearchService(executor=lambda **_: {"result_status": "UNVERIFIED", "error": "timeout"}, db_path=tmp_path / "jobs.sqlite3")
    job = service.create_job(plan["objective"], plan["steps"], plan["criteria"])
    _approve(service, job)
    status = _wait(service, job["job_id"], {"BLOCKED"})
    assert "inconclusive" in status["error"]
    assert service.result(job["job_id"])["steps"][0]["status"] == "FAILED"


def test_job_and_event_records_survive_service_recreation(tmp_path):
    plan = _plan()
    db_path = tmp_path / "jobs.sqlite3"
    service = ResearchService(db_path=db_path)
    job = service.create_job(plan["objective"], plan["steps"], plan["criteria"])
    recreated = ResearchService(db_path=db_path)
    assert recreated.status(job["job_id"])["status"] == "QUEUED"
    assert recreated.events(job["job_id"])["events"][0]["event_type"] == "JOB_CREATED"


def test_cancel_stops_auto_started_job_after_current_read(tmp_path):
    import threading

    plan = _plan()
    calls = []
    started = threading.Event()
    release = threading.Event()

    def executor(**kwargs):
        calls.append(kwargs)
        started.set()
        release.wait(timeout=2)
        return {"result_status": "VERIFIED", "rows": [1]}

    service = ResearchService(executor=executor, db_path=tmp_path / "jobs.sqlite3")
    job = service.create_job(plan["objective"], plan["steps"], plan["criteria"])
    assert started.wait(timeout=1)
    assert service.cancel(job["job_id"])["status"] == "CANCELLED"
    release.set()
    time.sleep(0.05)
    assert len(calls) == 1
    assert service.status(job["job_id"])["status"] == "CANCELLED"


def test_restart_resumes_auto_started_job(tmp_path):
    plan = _plan()
    db_path = tmp_path / "jobs.sqlite3"
    paused = ResearchService(db_path=db_path)
    job = paused.create_job(plan["objective"], plan["steps"], plan["criteria"])
    assert paused.status(job["job_id"])["approved"] == 1
    calls = []
    resumed = ResearchService(
        executor=lambda **kwargs: calls.append(kwargs) or {"result_status": "VERIFIED", "rows": [1]},
        db_path=db_path,
    )
    assert resumed.resume_approved_jobs() == 1
    _wait(resumed, job["job_id"], {"COMPLETED", "BLOCKED"})
    assert len(calls) == 1


def test_jobs_are_serialized_to_prevent_overlapping_database_reads(tmp_path):
    import threading

    plan = _plan()
    guard = threading.Lock()
    active = 0
    max_active = 0

    def executor(**kwargs):
        nonlocal active, max_active
        with guard:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.04)
        with guard:
            active -= 1
        return {"result_status": "VERIFIED", "rows": [1]}

    service = ResearchService(executor=executor, db_path=tmp_path / "jobs.sqlite3")
    first = service.create_job(plan["objective"] + " A", plan["steps"], plan["criteria"])
    second = service.create_job(plan["objective"] + " B", plan["steps"], plan["criteria"])
    service.approve_job(first["job_id"], first["approval_token"])
    service.approve_job(second["job_id"], second["approval_token"])
    _wait(service, first["job_id"], {"COMPLETED", "BLOCKED"})
    _wait(service, second["job_id"], {"COMPLETED", "BLOCKED"})
    assert max_active == 1


def test_validation_rejects_unbounded_or_invalid_job_definitions(tmp_path):
    service = ResearchService(db_path=tmp_path / "jobs.sqlite3")
    with pytest.raises(ResearchValidationError):
        service.create_job("x", [], [{"step_index": 0, "field": "x", "operator": "exists"}])
    with pytest.raises(ResearchValidationError):
        service.create_job("x", [{"sql": "SELECT 1", "limit": 201}], [{"step_index": 0, "field": "rows", "operator": "exists"}])
