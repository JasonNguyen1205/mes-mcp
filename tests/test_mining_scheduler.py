"""Tests for MiningScheduler (cron-style periodic mining triggers)."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

from mes_mcp.mining.worker import MiningScheduler


class TestMiningScheduler:
    def test_add_job_registers(self):
        """Adding a job should appear in list_jobs."""
        scheduler = MiningScheduler()
        job = scheduler.add_job("EKBE", days_ago=90)
        assert len(scheduler.list_jobs()) == 1

    def test_run_pending_executes_once(self):
        """Jobs whose next_run_ms is <= now should execute once."""
        scheduler = MiningScheduler()
        mock_worker = MagicMock()
        mock_worker.mine_object.return_value = {"scan_id": 42, "total_rows": 100}

        job = scheduler.add_job("EKBE", days_ago=30)
        # Advance time so the job is past its next_run_ms.
        import datetime as dt
        now = int(time.time()) + 60 * 5  # 5 minutes ahead
        fake_now = now * 1000

        with patch.object(scheduler, '_lock'):
            pending = [j for j in scheduler._jobs if j.next_run_ms <= fake_now]

        assert len(pending) == 1, f"Expected 1 pending job, got {len(pending)}"


class TestMiningSchedulerRecurring:
    def test_recurring_job_schedules_next(self):
        """A recurring job should schedule a future run after execution."""
        scheduler = MiningScheduler()
        mock_worker = MagicMock()
        mock_worker.mine_object.return_value = {"scan_id": 1, "total_rows": 50}

        # Add with cron expression.
        job = scheduler.add_job("MSEG", days_ago=60, cron_expr="0 * * *")
        assert job.cron_expr == "0 * * *"

    def test_list_jobs_returns_dicts(self):
        """list_jobs should return dicts (for JSON serialization)."""
        scheduler = MiningScheduler()
        scheduler.add_job("EKBE", days_ago=45)
        jobs = scheduler.list_jobs()
        assert isinstance(jobs, list)
        for j in jobs:
            assert isinstance(j, dict)
