import time

import mes_mcp.query_jobs as query_jobs


def test_query_job_persists_completed_result(monkeypatch, tmp_path):
    monkeypatch.setattr(query_jobs, "_DB_PATH", tmp_path / "jobs.sqlite3")
    store = query_jobs.QueryJobStore()
    started = store.start({"limit": 1}, lambda: {"count": 1, "rows": [{"PING": 1}], "result_status": "VERIFIED"})
    job_id = started["job_id"]

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        status = store.status(job_id)
        if status["status"] in {"COMPLETED", "COMPLETED_WITH_GAPS", "FAILED"}:
            break
        time.sleep(0.01)

    assert status["status"] == "COMPLETED"
    assert store.result(job_id)["result"]["rows"] == [{"PING": 1}]


def test_query_job_missing_id_is_not_found(monkeypatch, tmp_path):
    monkeypatch.setattr(query_jobs, "_DB_PATH", tmp_path / "jobs.sqlite3")
    store = query_jobs.QueryJobStore()
    assert store.status("missing")["status"] == "NOT_FOUND"
    assert store.result("missing")["status"] == "NOT_FOUND"
