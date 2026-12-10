"""Regression tests for the event-driven mining-runner architecture.

Covers: route enforcement, event/task lifecycle, restart-safe checkpoints,
idempotency, retry/cancellation, concurrency limits, and every migrated
runner component (events, store, chain/runner).

Idempotency marker: mes-anything-all-mining-runners-event-architecture-20261208-v1
"""
from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _ephemeral_db():
    fd, path = tempfile.mkstemp(suffix=".sqlite3", prefix="runner_test_")
    os.close(fd)
    return path


# ===== async helpers using asyncio.run (no pytest-asyncio needed) =====

def _run_async(coro):
    """Run an async function synchronously for pytest compat."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestDurableEventStore:
    def test_ephemeral_creates_file(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        assert es.db_path.exists()

    def test_create_chain_returns_id(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        result = es.create_chain("test_chain")
        assert "chain_id" in result
        assert result["status"] == "pending"

    def test_chain_status_after_creation(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("label_x")["chain_id"]
        status = es.get_chain_status(cid)
        assert status["status"] == "pending"

    def test_update_chain_status(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("label_y")["chain_id"]
        changed = es.update_chain_status(cid, "running")
        assert changed is True
        status = es.get_chain_status(cid)
        assert status["status"] == "running"

    def test_insert_and_get_event(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.events import RunnerEvent
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("label_z")["chain_id"]
        ev = RunnerEvent.create(chain_id=cid, label="step_1", worker="mine")
        es.insert_event(ev)
        got = es.get_event(ev.event_id)
        assert got is not None
        assert got["label"] == "step_1"

    def test_update_event_status(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.events import RunnerEvent
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("l1")["chain_id"]
        ev = RunnerEvent.create(chain_id=cid, label="s1", worker="w1")
        es.insert_event(ev)
        changed = es.update_event_status(ev.event_id, "running")
        assert changed is True

    def test_json_roundtrip_request(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.events import RunnerEvent
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("json_test")["chain_id"]
        req = {"key": "val_with_special_ chars"}
        ev = RunnerEvent.create(chain_id=cid, label="j1", worker="w_j", request=req)
        es.insert_event(ev)
        got = es.get_event(ev.event_id)
        assert got["request"]["key"] == req["key"]

    def test_child_ids_json_roundtrip(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.events import RunnerEvent
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("cids_test")["chain_id"]
        ev = RunnerEvent.create(chain_id=cid, label="x1", worker="wx", child_ids=["a", "b"])
        es.insert_event(ev)
        got = es.get_event(ev.event_id)
        assert got["child_ids"] == ["a", "b"]

    def test_get_chain_events_empty(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("empty_chain")["chain_id"]
        assert es.get_chain_events(cid) == []

    def test_get_nonexistent_event(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        assert es.get_event("nonexistent_id") is None

    def test_durable_persists_to_disk(self):
        from src.mes_mcp.runner.store import DurableEventStore
        path = _ephemeral_db()
        try:
            es = DurableEventStore(db_path=path)
            es.create_chain("disk_test")
            assert os.path.getsize(path) > 0
        finally:
            os.unlink(path)

    def test_store_conflict_duplicate(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        db_path = str(es.db_path)
        con = sqlite3.connect(db_path)
        cid = "dup_test_id"
        now = time.time()
        con.execute("BEGIN IMMEDIATE")
        con.execute("INSERT INTO chains VALUES(?,?,?,?,?)", (cid, "lbl1", "pending", now, now))
        con.commit()
        with pytest.raises(Exception):
            con.execute("INSERT INTO chains VALUES(?,?,?,?,?)", (cid, "lbl2", "pending", now, now))
        con.close()

    def test_get_chain_label_fallback(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        label = es.get_chain_label("no_such_chain")
        assert label == "no_such_chain"


class TestRunnerEvents:
    def test_event_create(self):
        from src.mes_mcp.runner.events import RunnerEvent, EventStatus
        ev = RunnerEvent.create("chain1", "step_a", "worker_x")
        assert ev.status == EventStatus.PENDING

    def test_to_dict_and_from_dict(self):
        from src.mes_mcp.runner.events import RunnerEvent
        req = {"order_no": "61001"}
        ev = RunnerEvent.create("c1", "s1", "w1", request=req)
        d = ev.to_dict()
        recovered = RunnerEvent.from_dict(d)
        assert recovered.event_id == ev.event_id
        assert recovered.request["order_no"] == req["order_no"]

    def test_transition_to_status(self):
        from src.mes_mcp.runner.events import EventStatus, RunnerEvent
        ev = RunnerEvent.create("c1", "s1", "w1")
        ev2 = ev.transition_to(EventStatus.RUNNING)
        assert ev2.status == EventStatus.RUNNING
        assert ev2.started_at is not None

    def test_event_status_enum_values(self):
        from src.mes_mcp.runner.events import EventStatus
        assert EventStatus.PENDING.value == "pending"
        assert EventStatus.COMPLETED.value == "completed"
        assert EventStatus.FAILED.value == "failed"
        assert EventStatus.CANCELLED.value == "cancelled"

    def test_chain_status_empty(self):
        from src.mes_mcp.runner.events import chain_status
        assert chain_status([]).name == "PENDING"

    def test_chain_status_all_completed(self):
        from src.mes_mcp.runner.events import chain_status, EventStatus, RunnerEvent
        evs = [
            RunnerEvent.create("c", "s1", "w1").transition_to(EventStatus.COMPLETED),
            RunnerEvent.create("c", "s2", "w2").transition_to(EventStatus.COMPLETED),
        ]
        assert chain_status(evs).name == "COMPLETED"

    def test_chain_status_with_failure(self):
        from src.mes_mcp.runner.events import chain_status, EventStatus, RunnerEvent
        ev1 = RunnerEvent.create("c", "s1", "w1").transition_to(EventStatus.COMPLETED)
        ev2 = RunnerEvent.create("c", "s2", "w2").transition_to(EventStatus.FAILED)
        assert chain_status([ev1, ev2]).name == "FAILED"

    def test_chain_status_with_running(self):
        from src.mes_mcp.runner.events import chain_status, EventStatus, RunnerEvent
        ev = RunnerEvent.create("c", "s1", "w1").transition_to(EventStatus.RUNNING)
        assert chain_status([ev]).name == "RUNNING"

    def test_outcome_to_dict(self):
        from src.mes_mcp.runner.events import ChainStatus, RunnerOutcome
        out = RunnerOutcome("c1", "test_chain", ChainStatus.COMPLETED, [], {"elapsed": 0.5})
        d = out.to_dict()
        assert d["chain_id"] == "c1"


class TestChainBuilder:
    def test_build_single_step(self):
        from src.mes_mcp.runner.chain import ChainBuilder
        defn = ChainBuilder("single").add_step("s1", "mine_object").build()
        assert len(defn.steps) == 1

    def test_build_multi_step(self):
        from src.mes_mcp.runner.chain import ChainBuilder
        defn = ChainBuilder("multi").add_step("s1", "mine_ekbe").add_step("s2", "mine_mseg", children=["s1"]).build()
        assert len(defn.steps) == 2

    def test_builder_chaining(self):
        from src.mes_mcp.runner.chain import ChainBuilder
        b = ChainBuilder("chain")
        result = b.add_step("s", "w")
        assert result is b

    def test_default_retry_config(self):
        from src.mes_mcp.runner.chain import ChainStep
        step = ChainStep(label="l", worker="w", request={})
        assert step.retry.max_retries == 3
        assert step.retry.initial_delay_seconds == 0.5

    def test_children_labels_are_tuple(self):
        from src.mes_mcp.runner.chain import ChainBuilder
        defn = ChainBuilder("ch").add_step("a", "w1", children=["b"]).add_step("b", "w2").build()
        assert isinstance(defn.steps[0].children_labels, tuple)


class TestEventDrivenRunnerLifecycle:
    def _make_runner(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner
        store = DurableEventStore(ephemeral=True)
        return EventDrivenRunner(store=store)

    def test_start_chain(self):
        runner = self._make_runner()
        cid = runner.start_chain("tc_1")
        assert len(cid) > 0
        assert runner.is_cancelled(cid) is False

    def test_cancel_marks_stored_status(self):
        runner = self._make_runner()
        cid = runner.start_chain("tc_2")
        runner.cancel(cid)
        assert runner.is_cancelled(cid) is True
        status = runner._store.get_chain_status(cid)
        assert status["status"] == "cancelled"

    def test_is_cancelled_unknown(self):
        runner = self._make_runner()
        assert runner.is_cancelled("fake_id") is False

    def test_requeue_stale_marks_pending(self):
        from src.mes_mcp.runner.events import RunnerEvent
        runner = self._make_runner()
        cid = runner.start_chain("tc_3")
        ev = RunnerEvent.create(chain_id=cid, label="e1", worker="w1")
        runner._store.insert_event(ev)
        runner._store.update_event_status(
            ev.event_id, "running", started_at="2000-01-01T00:00:00+00:00"
        )
        runner.requeue_stale(ev.event_id)
        got = runner._store.get_event(ev.event_id)
        assert got["status"] == "pending"

    def test_requeue_noop_if_not_running(self):
        from src.mes_mcp.runner.events import RunnerEvent
        runner = self._make_runner()
        cid = runner.start_chain("tc_4")
        ev = RunnerEvent.create(chain_id=cid, label="e1", worker="w1")
        runner._store.insert_event(ev)
        runner.requeue_stale(ev.event_id)
        got = runner._store.get_event(ev.event_id)
        assert got["status"] == "pending"

    def test_list_stale_running(self):
        runner = self._make_runner()
        runner.start_chain("tc_5")
        stale = runner.list_stale_running()
        assert isinstance(stale, list)


class TestEventDrivenRunnerExecute:
    def _make_runner(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner
        store = DurableEventStore(ephemeral=True)
        return EventDrivenRunner(store=store, default_retry=None)

    def _deploy_events(self, runner):
        from src.mes_mcp.runner.events import RunnerEvent
        cid = runner.start_chain("exec_ok")
        for i in range(3):
            ev = RunnerEvent.create(chain_id=cid, label=f"step_{i}", worker=f"w{i}")
            runner._store.insert_event(ev)
        return cid

    def test_execute_all_completed(self):
        runner = self._make_runner()
        cid = self._deploy_events(runner)

        async def fn(eid, req, evt):
            return {"status": "completed", "rows": 10}
        result = _run_async(runner.execute(cid, fn))
        assert result["status"] == "COMPLETED"

    def test_execute_empty_chain_raises(self):
        runner = self._make_runner()
        cid = runner.start_chain("exec_empty")

        async def _fn(eid, req, evt):
            return {}
        with pytest.raises(ValueError, match="no persisted events"):
            _run_async(runner.execute(cid, _fn))

    def test_execute_with_at_risk_status(self):
        runner = self._make_runner()
        cid = runner.start_chain("exec_risk")
        from src.mes_mcp.runner.events import RunnerEvent
        ev = RunnerEvent.create(chain_id=cid, label="s1", worker="w1")
        runner._store.insert_event(ev)
        runner._store.update_event_status(ev.event_id, "running")

        async def fn(eid, req, evt):
            return {"status": "at_risk"}
        result = _run_async(runner.execute(cid, fn))
        assert result["status"] == "PARTIAL"


class TestDeployDefinition:
    def test_deploy_single_step(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        defn = ChainBuilder("deploy_test").add_step("s1", "mine_ekbe").build()
        cid = runner.deploy_definition(defn)
        events = store.get_chain_events(cid)
        assert len(events) == 1
        assert events[0]["label"] == "s1"

    def test_deploy_creates_chain_pending(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        defn = ChainBuilder("deploy_tc").add_step("s1", "w1").build()
        cid = runner.deploy_definition(defn)
        status = store.get_chain_status(cid)
        assert status["status"] == "pending"

    def test_deploy_multi_preserves_order(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        defn = (ChainBuilder("deploy_multi")
                  .add_step("step_a", "mine_ekbe")
                  .add_step("step_b", "mine_mseg").build())
        cid = runner.deploy_definition(defn)
        events = store.get_chain_events(cid)
        labels = [e["label"] for e in events]
        assert labels == ["step_a", "step_b"]

    def test_deploy_wires_children(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        defn = (ChainBuilder("wire_test")
                  .add_step("first", "mine_ekbe")
                  .add_step("second", "mine_mseg", children=["first"]).build())
        cid = runner.deploy_definition(defn)
        events = store.get_chain_events(cid)
        second = next(e for e in events if e["label"] == "second")
        assert len(second["child_ids"]) > 0


class TestExecuteCancellation:
    def _make_runner(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner
        store = DurableEventStore(ephemeral=True)
        return EventDrivenRunner(store=store)

    def test_cancel_before_execute(self):
        from src.mes_mcp.runner.events import RunnerEvent
        runner = self._make_runner()
        cid = runner.start_chain("cancel_tc")
        ev1 = RunnerEvent.create(chain_id=cid, label="s1", worker="w1")
        ev2 = RunnerEvent.create(chain_id=cid, label="s2", worker="w2")
        runner._store.insert_event(ev1)
        runner._store.insert_event(ev2)
        runner._store.update_event_status(ev1.event_id, "running")
        runner._store.update_event_status(ev2.event_id, "running")
        runner.cancel(cid)

        async def fn(eid, req, evt):
            return {"status": "completed"}
        result = _run_async(runner.execute(cid, fn))
        assert result["status"] == "CANCELLED"

    def test_cancel_mid_execute(self):
        from src.mes_mcp.runner.events import RunnerEvent
        runner = self._make_runner()
        cid = runner.start_chain("cancel_mid")
        for i in range(5):
            ev = RunnerEvent.create(chain_id=cid, label=f"s{i}", worker=f"w{i}")
            runner._store.insert_event(ev)
            runner._store.update_event_status(ev.event_id, "running")

        cancel_at = 0

        async def fn(eid, req, evt):
            nonlocal cancel_at
            cancel_at += 1
            if cancel_at == 3:
                runner.cancel(cid)
            return {"status": "completed"}
        result = _run_async(runner.execute(cid, fn))
        assert result["status"] == "CANCELLED"


class TestConcurrencyLimits:
    def test_semaphore_bounds(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store, max_concurrent_chains=1)
        assert runner._semaphore is not None

    def test_semaphore_zero_disables(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store, max_concurrent_chains=0)
        assert runner._semaphore is None


class TestIdempotency:
    def test_execute_skips_completed_events(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        defn = (ChainBuilder("idem_test")
                  .add_step("ok1", "mine_ekbe")
                  .add_step("ok2", "mine_mseg").build())
        cid = runner.deploy_definition(defn)
        # Mark ok1 as completed — should be skipped
        events = store.get_chain_events(cid)
        ok1_id = next(e["event_id"] for e in events if e["label"] == "ok1")
        store.update_event_status(ok1_id, "completed")

        call_count = 0
        async def fn(eid, req, evt):
            nonlocal call_count
            call_count += 1
            return {"status": "completed"}
        result = _run_async(runner.execute(cid, fn))
        assert result["status"] == "COMPLETED"
        assert call_count == 1

    def test_redeploy_returns_new_id(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        defn = ChainBuilder("redeploy_tc").add_step("s1", "mine_ekbe").build()
        cid1 = runner.deploy_definition(defn)
        cid2 = runner.deploy_definition(defn)
        assert cid1 != cid2


class TestGetRunner:
    def test_different_stores(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import get_runner
        store1 = DurableEventStore(ephemeral=True)
        store2 = DurableEventStore(ephemeral=True)
        r1 = get_runner(store=store1, ephemeral=True)
        r2 = get_runner(store=store2, ephemeral=True)
        assert id(r1) != id(r2)

    def test_singleton_no_store(self):
        from src.mes_mcp.runner.chain import get_runner
        import src.mes_mcp.runner.chain as chain_mod
        original = chain_mod._runner_instance
        chain_mod._runner_instance = None
        try:
            r1 = get_runner(ephemeral=True)
            r2 = get_runner(ephemeral=True)
            assert id(r1) == id(r2)
        finally:
            chain_mod._runner_instance = original


class TestMiningWorkerRunScope:
    def test_miner_worker_rejects_direct_oracle(self):
        from src.mes_mcp.mining.worker import MinerWorker, MiningActivationBlocked
        worker = MinerWorker()
        with pytest.raises(MiningActivationBlocked):
            worker.mine_object(object_name="EKBE", days_ago=180)

    def test_run_scope_validates_object_name(self):
        from src.mes_mcp.mining.worker import MinerWorker
        worker = MinerWorker()
        with pytest.raises(ValueError):
            worker.run_scope(
                object_name="", scan_id=1, page_fetcher=None,
                store=None, scope_id="s", cursor_columns=["col"], page_size=100,
            )

    def test_run_scope_validates_scan_id(self):
        from src.mes_mcp.mining.worker import MinerWorker
        worker = MinerWorker()
        with pytest.raises(ValueError):
            worker.run_scope(
                object_name="MARC", scan_id=0, page_fetcher=None,
                store=None, scope_id="s", cursor_columns=["col"], page_size=100,
            )

    def test_run_scope_validates_length(self):
        from src.mes_mcp.mining.worker import MinerWorker
        worker = MinerWorker()
        with pytest.raises(ValueError):
            worker.run_scope(
                object_name="A" * 31, scan_id=1, page_fetcher=None,
                store=None, scope_id="s", cursor_columns=["col"], page_size=100,
            )

    def test_run_scope_validates_special_chars(self):
        from src.mes_mcp.mining.worker import MinerWorker
        worker = MinerWorker()
        with pytest.raises(ValueError):
            worker.run_scope(
                object_name="M.A.R.C", scan_id=1, page_fetcher=None,
                store=None, scope_id="s", cursor_columns=["col"], page_size=100,
            )


class TestMiningScheduler:
    def test_add_job_and_list(self):
        from src.mes_mcp.mining.worker import get_mining_scheduler
        sched = get_mining_scheduler()
        job = sched.add_job("TEST_OBJ", days_ago=90)
        assert job.object_name == "TEST_OBJ"

    def test_run_pending_always_blocked(self):
        from src.mes_mcp.mining.worker import get_mining_scheduler, MinerWorker
        sched = get_mining_scheduler()
        # Add a pending job; the guarded worker path keeps it blocked.
        sched.add_job("BLOCKED_OBJ", days_ago=180)
        outcomes = sched.run_pending(lambda: MinerWorker())
        assert all(o["status"] == "BLOCKED" for o in outcomes)


class TestFullChainRetryIntegration:
    def test_retry_until_success(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder, _RetryConfig
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store, default_retry=_RetryConfig(max_retries=3))
        defn = ChainBuilder("retry_test").add_step("s1", "mine_ekbe").build()
        cid = runner.deploy_definition(defn)
        ev_data = store.get_chain_events(cid)[0]
        runner._store.update_event_status(ev_data["event_id"], "running")

        attempt = 0
        async def fn(eid, req, evt):
            nonlocal attempt
            attempt += 1
            if attempt < 3:
                raise ConnectionError("transient failure")
            return {"status": "completed"}
        result = _run_async(runner.execute(cid, fn))
        assert result["status"] == "COMPLETED"
        assert attempt == 3

    def test_exhausted_retries_mark_failed(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder, _RetryConfig
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store, default_retry=_RetryConfig(max_retries=1))
        defn = ChainBuilder("fail_test").add_step("s1", "mine_ekbe").build()
        cid = runner.deploy_definition(defn)
        ev_data = store.get_chain_events(cid)[0]
        runner._store.update_event_status(ev_data["event_id"], "running")

        async def fn(eid, req, evt):
            raise ValueError("fatal error")
        result = _run_async(runner.execute(cid, fn))
        assert result["status"] == "FAILED"


class TestMiningRouteEnforcement:
    def test_mining_es_client_disabled(self):
        from src.mes_mcp.mining.es import ESSettings
        settings = ESSettings()
        assert settings.enabled is False

    def test_source_contracts_have_object_keys(self):
        from src.mes_mcp.mining.source_contracts import CONTRACTS_BY_OBJECT
        assert len(CONTRACTS_BY_OBJECT) > 0


class TestStoreSQLSafety:
    def test_chain_status_parameterized(self):
        from src.mes_mcp.runner.store import DurableEventStore
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("safe_test")["chain_id"]
        result = es.get_chain_status(cid + "'; DROP TABLE chains;--")
        assert result is None

    def test_event_query_parameterized(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.events import RunnerEvent
        es = DurableEventStore(ephemeral=True)
        cid = es.create_chain("safe_ev")["chain_id"]
        ev = RunnerEvent.create(chain_id=cid, label="inject", worker="w")
        es.insert_event(ev)
        result = es.get_event(ev.event_id + "'; DROP TABLE events;--")
        assert result is None


class TestAllRunnersImportable:
    def test_runner_module(self):
        from src.mes_mcp.runner import (EventDrivenRunner, ChainBuilder, ChainDefinition,
                                        ChainStep, DurableEventStore, RunnerEvent,
                                        RunnerOutcome, ChainStatus, EventStatus, get_runner)
        assert all((EventDrivenRunner, ChainBuilder, ChainDefinition, ChainStep,
                    DurableEventStore, RunnerEvent, RunnerOutcome, ChainStatus,
                    EventStatus, get_runner))

    def test_mining_module(self):
        from src.mes_mcp.mining.worker import MinerWorker
        assert MinerWorker is not None

    def test_mining_es_client_importable(self):
        from src.mes_mcp.mining.es import MiningElasticsearchClient
        assert MiningElasticsearchClient is not None


class TestThreadingSafety:
    def test_concurrent_start_chain(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        ids = []

        def _start():
            cid = runner.start_chain("concurrent_tc")
            ids.append(cid)

        threads = [threading.Thread(target=_start) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(ids) == 10
        assert len(set(ids)) == 10


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])


class TestRunnerDurabilityHardening:
    def _store_event(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.events import RunnerEvent
        store = DurableEventStore(ephemeral=True)
        chain_id = store.create_chain("durability")["chain_id"]
        event = RunnerEvent.create(chain_id, "step", "worker", request={"k": "v"})
        return store, event

    def test_event_sequence_is_insertion_order_not_uuid_order(self):
        store, first = self._store_event()
        from src.mes_mcp.runner.events import RunnerEvent
        second = RunnerEvent.create(first.chain_id, "second", "worker")
        third = RunnerEvent.create(first.chain_id, "third", "worker")
        for event in (first, second, third):
            store.insert_event(event)
        assert [e["label"] for e in store.get_chain_events(first.chain_id)] == ["step", "second", "third"]

    def test_duplicate_delivery_preserves_terminal_result(self):
        store, event = self._store_event()
        store.insert_event(event)
        store.update_event_status(event.event_id, "completed", result_summary={"rows": 7})
        assert store.insert_event(event) is False
        current = store.get_event(event.event_id)
        assert current["status"] == "completed"
        assert current["result_summary"] == {"rows": 7}

    def test_duplicate_event_id_with_conflicting_payload_is_rejected(self):
        from dataclasses import replace
        from src.mes_mcp.runner.store import RunnerStoreConflict
        store, event = self._store_event()
        store.insert_event(event)
        with pytest.raises(RunnerStoreConflict):
            store.insert_event(replace(event, request={"k": "different"}))

    def test_claim_is_exclusive_and_returns_fencing_token(self):
        store, event = self._store_event()
        store.insert_event(event)
        first = store.claim_event(event.event_id, "worker-a", lease_seconds=30)
        second = store.claim_event(event.event_id, "worker-b", lease_seconds=30)
        assert first is not None
        assert second is None
        assert first["fencing_token"] == 1
        assert first["started_at"] is not None

    def test_expired_lease_reclaim_fences_previous_owner(self):
        store, event = self._store_event()
        store.insert_event(event)
        first = store.claim_event(event.event_id, "worker-a", lease_seconds=1)
        with sqlite3.connect(store.db_path) as db:
            db.execute("UPDATE events SET lease_expires_at=? WHERE event_id=?", (time.time() - 1, event.event_id))
        second = store.claim_event(event.event_id, "worker-b", lease_seconds=30)
        assert second["fencing_token"] == first["fencing_token"] + 1
        assert store.update_event_status(event.event_id, "completed", fencing_token=first["fencing_token"]) is False
        assert store.update_event_status(event.event_id, "completed", fencing_token=second["fencing_token"]) is True

    def test_legacy_running_without_started_at_is_stale(self):
        store, event = self._store_event()
        store.insert_event(event)
        store.update_event_status(event.event_id, "running", started_at="2000-01-01T00:00:00+00:00")
        assert [item["event_id"] for item in store.stale_running_events(1)] == [event.event_id]

    def test_persisted_cancellation_survives_runner_restart(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner
        from src.mes_mcp.runner.events import RunnerEvent
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        chain_id = runner.start_chain("cancel_restart")
        event = RunnerEvent.create(chain_id, "pending", "worker")
        store.insert_event(event)
        runner.cancel(chain_id)
        restarted = EventDrivenRunner(store=store)
        calls = 0
        async def fn(*_args):
            nonlocal calls
            calls += 1
            return {"status": "completed"}
        result = _run_async(restarted.execute(chain_id, fn))
        assert result["status"] == "CANCELLED"
        assert calls == 0
        assert store.get_event(event.event_id)["status"] == "pending"

    def test_per_step_retry_configuration_is_persisted_and_used(self):
        from src.mes_mcp.runner.store import DurableEventStore
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder, _RetryConfig
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store, default_retry=_RetryConfig(max_retries=0))
        definition = ChainBuilder("step_retry").add_step(
            "step", "worker", retry=_RetryConfig(max_retries=1, initial_delay_seconds=0)
        ).build()
        chain_id = runner.deploy_definition(definition)
        assert store.get_chain_events(chain_id)[0]["retry_config"]["max_retries"] == 1
        attempts = 0
        async def fn(*_args):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ConnectionError("retry me")
            return {"status": "completed"}
        result = _run_async(runner.execute(chain_id, fn))
        assert result["status"] == "COMPLETED"
        assert attempts == 2

    def test_chain_status_values_are_stable_strings(self):
        from src.mes_mcp.runner.events import ChainStatus
        assert ChainStatus.COMPLETED.value == "completed"


    def test_existing_database_schema_migrates_additively(self):
        from src.mes_mcp.runner.store import DurableEventStore
        path = _ephemeral_db()
        try:
            with sqlite3.connect(path) as db:
                now = time.time()
                db.execute("CREATE TABLE chains (chain_id TEXT PRIMARY KEY, label TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at REAL NOT NULL, updated_at REAL NOT NULL)")
                db.execute("CREATE TABLE events (event_id TEXT PRIMARY KEY, chain_id TEXT REFERENCES chains(chain_id), parent_id TEXT, label TEXT NOT NULL, worker TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', request_json TEXT, started_at TEXT, completed_at TEXT, result_summary_json TEXT, error TEXT, child_ids_json TEXT)")
                db.execute("INSERT INTO chains VALUES ('c', 'legacy', 'pending', ?, ?)", (now, now))
                db.execute("INSERT INTO events VALUES ('e1', 'c', NULL, 'one', 'w', 'pending', '{}', NULL, NULL, '{}', NULL, '[]')")
            store = DurableEventStore(db_path=path)
            event = store.get_event("e1")
            assert event["sequence_no"] == 0
            assert event["retry_config"] == {}
            assert {"lease_owner", "lease_token", "lease_expires_at"}.issubset(
                {row[1] for row in sqlite3.connect(path).execute("PRAGMA table_info(events)")}
            )
        finally:
            os.unlink(path)

    def test_stale_requeue_is_atomic_and_fences_previous_claim(self):
        store, event = self._store_event()
        store.insert_event(event)
        claim = store.claim_event(event.event_id, "worker-a", lease_seconds=30)
        with sqlite3.connect(store.db_path) as db:
            db.execute("UPDATE events SET lease_expires_at=? WHERE event_id=?", (time.time() - 1, event.event_id))
        assert store.requeue_stale_event(event.event_id, max_seconds=1) is True
        assert store.update_event_status(event.event_id, "completed", fencing_token=claim["fencing_token"]) is False
        assert store.get_event(event.event_id)["status"] == "pending"


    def test_concurrent_claim_has_single_winner(self):
        store, event = self._store_event()
        store.insert_event(event)
        barrier = threading.Barrier(3)
        claims = []
        def claim(owner):
            barrier.wait()
            claims.append(store.claim_event(event.event_id, owner, lease_seconds=30))
        threads = [threading.Thread(target=claim, args=(f"worker-{i}",)) for i in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join()
        assert sum(item is not None for item in claims) == 1

    def test_lease_heartbeat_keeps_long_worker_claim_alive(self):
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        from src.mes_mcp.runner.store import DurableEventStore
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        runner._lease_seconds = 1.2
        chain_id = runner.deploy_definition(ChainBuilder("heartbeat").add_step("long", "worker").build())
        async def fn(*_args):
            await asyncio.sleep(1.6)
            return {"status": "completed"}
        result = _run_async(runner.execute(chain_id, fn))
        assert result["status"] == "COMPLETED"
        assert store.get_chain_events(chain_id)[0]["status"] == "completed"

    def test_failed_parent_blocks_child(self):
        from src.mes_mcp.runner.chain import EventDrivenRunner, ChainBuilder
        from src.mes_mcp.runner.store import DurableEventStore
        store = DurableEventStore(ephemeral=True)
        runner = EventDrivenRunner(store=store)
        definition = (ChainBuilder("parent_gate").add_step("parent", "w1")
                      .add_step("child", "w2").build())
        chain_id = runner.deploy_definition(definition)
        calls = []
        async def fn(event_id, _request, event):
            calls.append(event.label)
            return {"status": "failed"}
        result = _run_async(runner.execute(chain_id, fn))
        events = store.get_chain_events(chain_id)
        assert result["status"] == "FAILED"
        assert calls == ["parent"]
        assert events[1]["status"] == "blocked"
