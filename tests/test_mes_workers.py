from __future__ import annotations

from datetime import UTC, datetime

from mes_mcp.workers import KanbanEvidenceWorker, MESIntelligenceWorker, MESLearningWorker, MaterialReadinessWorker
from mes_mcp.workers.material_readiness import REQUIRED_GATES


def _verified_gates():
    proof_flags = {
        "demand": {"demand_reconciled": True},
        "order_component_allocation": {"allocation_confirmed": True},
        "eligible_stock": {"stock_eligibility_verified": True},
        "goods_receipt_reversal": {"net_of_reversals": True},
        "issue_reconciliation": {"issued_qty_reconciled": True},
        "supply_reconciliation": {"deduplicated": True, "order_allocated": True},
        "qm_release": {"qm_release_verified": True},
        "uom": {"conversion_verified": True},
        "need_date": {"covered_by_need_date": True},
        "scope_completeness": {"scope_closed": True},
    }
    return {
        name: {
            "status": "VERIFIED",
            "scope_complete": True,
            "read_only": True,
            "source": f"verified:{name}",
            "observed_at": datetime.now(UTC).isoformat(),
            "scope_id": "test-scope",
            "row_count": 1,
            "order_no": "1027591",
            "material_no": "MAT-1",
            **proof_flags[name],
        }
        for name in REQUIRED_GATES
    }


def test_intelligence_worker_wraps_existing_semantic_service():
    class FakeResult:
        status = "needs_clarification"
        intent = "order_report"
        clarification = ("order_no required",)
        uncertainty = ()
        evidence_graph = {"nodes": []}
        coverage = {}
        confidence = "unknown"
        contradictions = ()
        entities = type("Entities", (), {"as_dict": lambda self: {"order_no": None}})()
        def as_dict(self):
            return {"status": self.status}

    class FakeService:
        def execute(self, request):
            assert request.question == "status please"
            return FakeResult()

    result = MESIntelligenceWorker(FakeService()).run(question="status please")
    assert result["status"] == "blocked"
    assert result["verdict"] == "NEEDS_CLARIFICATION"
    assert result["read_only"] is True


def test_intelligence_worker_hides_internal_order_fields_recursively():
    class FakeResult:
        status = "completed"
        intent = "order_report"
        clarification = ()
        uncertainty = ()
        evidence_graph = {
            "nodes": [{
                "kind": "identity",
                "status": "supported",
                "source": "TRACE.MV_PP_ORDER",
                "metadata": {"RELEASE_NO": "1", "Sequence_No": "2"},
            }]
        }
        coverage = {
            "order": {
                "status": "complete",
                "release_no": "1",
                "sequence_no": "2",
            }
        }
        confidence = "high"
        contradictions = ()
        provenance = ("TRACE.MV_PP_ORDER",)
        entities = type(
            "Entities",
            (),
            {"as_dict": lambda self: {
                "order_no": "1027591",
                "release_no": "1",
                "sequence_no": "2",
            }},
        )()

        def as_dict(self):
            return {
                "status": self.status,
                "data": {
                    "order": {
                        "order_no": "1027591",
                        "RELEASE_NO": "1",
                        "sequence_no": "2",
                    }
                },
                "evidence_graph": self.evidence_graph,
            }

    class FakeService:
        def execute(self, request):
            return FakeResult()

    result = MESIntelligenceWorker(FakeService()).run(question="show order status")

    def assert_no_internal_order_fields(value):
        if isinstance(value, dict):
            keys = {str(key).strip().casefold() for key in value}
            assert not keys.intersection({"release_no", "sequence_no"})
            for item in value.values():
                assert_no_internal_order_fields(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                assert_no_internal_order_fields(item)

    assert_no_internal_order_fields(result)
    assert result["metrics"]["entities"]["order_no"] == "1027591"
    assert result["metrics"]["result"]["data"]["order"]["order_no"] == "1027591"


def test_kanban_worker_requires_complete_sources_and_never_generates_cards():
    result = KanbanEvidenceWorker().run(
        order_identity={
            "contract": "7",
            "order_no": "1027591",
            "release_no": "1",
            "sequence_no": "2",
            "part_no": "20007413",
        },
        source_evidence={
            "component_demand": {
                "status": "OK",
                "scope_complete": True,
                "read_only": True,
                "source": "TRACE.RESB",
                "observed_at": datetime.now(UTC).isoformat(),
                "scope_id": "resb:1027591",
                "row_count": 1,
            },
            "line_layout": {
                "status": "OK",
                "scope_complete": True,
                "read_only": True,
                "source": "LINECONTROL.KANBAN_LAYOUT",
                "observed_at": datetime.now(UTC).isoformat(),
                "scope_id": "layout:1027591:20007413",
                "row_count": 1,
            },
        },
        material_requirements=[{
            "material_no": "MAT-1", "required_qty": 10, "uom": "PCS",
            "destination_evidence": {
                "mapping_status": "RESOLVED",
                "scope_complete": True,
                "read_only": True,
                "source": "LINECONTROL.PROD_LINE_LAYOUT",
                "observed_at": datetime.now(UTC).isoformat(),
                "scope_id": "mapping:1027591:MAT-1",
                "row_count": 1,
            },
            "source_ref": {"source": "demand", "row": 1},
        }],
    )
    assert result["status"] == "completed"
    candidate = result["metrics"]["candidates"][0]
    assert candidate["status"] == "DRAFT_READY_FOR_REVIEW"
    assert candidate["generation_allowed"] is False
    assert candidate["side_effects"] is False
    assert "release_no" not in candidate["order_identity"]
    assert result["metrics"]["live_kanban_cards_created"] == 0


def test_kanban_worker_rejects_resolved_destination_without_provenance():
    observed_at = datetime.now(UTC).isoformat()
    source_evidence = {
        "component_demand": {
            "status": "VERIFIED",
            "scope_complete": True,
            "read_only": True,
            "source": "SAPSR3.RESB@S4",
            "observed_at": observed_at,
            "scope_id": "resb:1027591",
            "row_count": 1,
        },
        "line_layout": {
            "status": "VERIFIED_SCOPE",
            "scope_complete": True,
            "read_only": True,
            "source": "LINECONTROL.PROD_LINE_LAYOUT",
            "observed_at": observed_at,
            "scope_id": "layout:1027591:20007413",
            "row_count": 1,
        },
    }
    result = KanbanEvidenceWorker().run(
        order_identity={
            "contract": "7",
            "order_no": "1027591",
            "part_no": "20007413",
        },
        source_evidence=source_evidence,
        material_requirements=[{
            "material_no": "MAT-1",
            "required_qty": 1,
            "uom": "PCS",
            "destination_evidence": {
                "mapping_status": "RESOLVED",
                "scope_complete": True,
                "read_only": True,
                "source": "LINECONTROL.PROD_LINE_LAYOUT",
            },
            "source_ref": {"source": "TRACE.RESB", "key": "1027591:100:1"},
        }],
    )
    candidate = result["metrics"]["candidates"][0]
    assert result["verdict"] == "KANBAN_EVIDENCE_UNVERIFIED"
    assert candidate["status"] == "BLOCKED"
    assert "destination_mapping_provenance_incomplete" in candidate["blockers"]


def test_kanban_worker_does_not_treat_empty_or_incomplete_source_as_complete():
    result = KanbanEvidenceWorker().run(
        order_identity={"contract": "7", "order_no": "1027591", "part_no": "20007413"},
        source_evidence={"component_demand": {"status": "OK", "rows": []}},
        material_requirements=[],
    )
    assert result["status"] == "unverified"
    assert any("source_not_complete_read_only" in item for item in result["blockers"])


def test_complete_read_only_source_requires_timestamp_scope_and_row_count():
    from mes_mcp.workers.contracts import is_complete_read_only_source

    evidence = {
        "status": "VERIFIED",
        "scope_complete": True,
        "read_only": True,
        "source": "TRACE.RESB",
        "observed_at": datetime.now(UTC).isoformat(),
        "scope_id": "resb:1027591",
        "row_count": 1,
    }
    assert is_complete_read_only_source(evidence)
    for field in ("observed_at", "scope_id", "row_count"):
        incomplete = dict(evidence)
        incomplete.pop(field)
        assert not is_complete_read_only_source(incomplete)

    naive_timestamp = dict(evidence, observed_at=datetime.now().replace(tzinfo=None).isoformat())
    boolean_row_count = dict(evidence, row_count=True)
    assert not is_complete_read_only_source(naive_timestamp)
    assert not is_complete_read_only_source(boolean_row_count)


def test_learning_worker_requires_live_or_schema_evidence_and_human_approval():
    result = MESLearningWorker().run(
        topic="routing mapping",
        observation="Observed a possible routing rule.",
        evidence=[{"kind": "rag", "source": "MES_RAG.md", "detail": "existing note"}],
        case_ids=["A", "B", "C"],
        counterexample_present=True,
    )
    assert result["status"] == "unverified"
    assert result["metrics"]["approval_required"] is True
    assert result["metrics"]["promotion_allowed"] is False


def test_learning_worker_marks_generalization_only_with_three_cases_and_counterexample():
    result = MESLearningWorker().run(
        topic="routing mapping",
        observation="Observed a possible routing rule.",
        evidence=[
            {
                "kind": "oracle",
                "source": "TRACE.ROUTING",
                "detail": "case A",
                "case_id": "A",
                "observed_at": datetime.now(UTC).isoformat(),
            },
            {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case B", "case_id": "B"},
            {
                "kind": "oracle",
                "source": "TRACE.ROUTING",
                "detail": "counterexample",
                "case_id": "C",
                "counterexample": True,
            },
        ],
        case_ids=["A", "B", "C"],
        counterexample_present=True,
    )
    assert result["status"] == "completed"
    assert result["metrics"]["generalization_scope"] == "candidate_generalization_supported_pending_review"
    assert result["metrics"]["promotion_allowed"] is False


def test_material_readiness_is_unverified_when_any_gate_is_incomplete():
    gates = _verified_gates()
    gates["supply_reconciliation"]["scope_complete"] = False
    result = MaterialReadinessWorker().run(
        order_no="1027591", material_no="MAT-1", demand_qty=10, eligible_supply_qty=0,
        uom="PCS", available_qty=0, allocated_qty=0, issued_qty=0, need_date_covered=True, gates=gates,
    )
    assert result["verdict"] == "UNVERIFIED"
    assert result["metrics"]["shortage_qty"] is None


def test_material_readiness_requires_timestamp_scope_and_row_count_for_each_gate():
    gates = _verified_gates()
    gates["qm_release"].pop("scope_id")
    result = MaterialReadinessWorker().run(
        order_no="1027591",
        material_no="MAT-1",
        demand_qty=10,
        eligible_supply_qty=4,
        uom="PCS",
        available_qty=4,
        allocated_qty=4,
        issued_qty=0,
        need_date_covered=True,
        gates=gates,
    )
    assert result["verdict"] == "UNVERIFIED"
    assert "gate_provenance_incomplete:qm_release" in result["blockers"]
    assert result["metrics"]["shortage_qty"] is None


def test_material_readiness_rejects_gate_evidence_for_another_order_or_material():
    for field in ("order_no", "material_no"):
        gates = _verified_gates()
        gates["qm_release"][field] = "OTHER-SCOPE"
        result = MaterialReadinessWorker().run(
            order_no="1027591",
            material_no="MAT-1",
            demand_qty=10,
            eligible_supply_qty=10,
            uom="PCS",
            available_qty=10,
            allocated_qty=10,
            issued_qty=0,
            need_date_covered=True,
            gates=gates,
        )
        assert result["verdict"] == "UNVERIFIED"
        assert "gate_scope_identity_mismatch:qm_release" in result["blockers"]
        assert result["metrics"]["shortage_qty"] is None


def test_material_readiness_shortage_requires_all_gates_verified():
    result = MaterialReadinessWorker().run(
        order_no="1027591", material_no="MAT-1", demand_qty=10, eligible_supply_qty=4,
        uom="PCS", available_qty=4, allocated_qty=4, issued_qty=0, need_date_covered=True, gates=_verified_gates(),
    )
    assert result["status"] == "completed"
    assert result["verdict"] == "SHORTAGE"
    assert result["metrics"]["shortage_qty"] == 6.0


def test_material_readiness_ready_requires_supply_coverage_and_all_gates():
    result = MaterialReadinessWorker().run(
        order_no="1027591", material_no="MAT-1", demand_qty=10, eligible_supply_qty=10,
        uom="PCS", available_qty=10, allocated_qty=10, issued_qty=0, need_date_covered=True, gates=_verified_gates(),
    )
    assert result["verdict"] == "READY_FOR_RELEASE"
    assert result["metrics"]["sap_live_access_used"] is False
    assert result["metrics"]["production_writes"] is False


def test_kanban_worker_requires_source_provenance():
    result = KanbanEvidenceWorker().run(
        order_identity={
            "contract": "7",
            "order_no": "1027591",
            "part_no": "20007413",
        },
        source_evidence={
            "component_demand": {
                "status": "OK",
                "scope_complete": True,
                "read_only": True,
            },
            "line_layout": {
                "status": "OK",
                "scope_complete": True,
                "read_only": True,
                "source": "LINECONTROL.KANBAN_LAYOUT",
            },
        },
        material_requirements=[
            {
                "material_no": "MAT-1",
                "required_qty": 1,
                "uom": "PCS",
                "destination_evidence": {
                    "mapping_status": "RESOLVED",
                    "scope_complete": True,
                    "read_only": True,
                    "source": "LINECONTROL.PROD_LINE_LAYOUT",
                },
                "source_ref": {"source": "TRACE.RESB", "row": 1},
            }
        ],
    )
    assert result["status"] == "unverified"
    assert "source_not_complete_read_only:component_demand" in result["blockers"]


def test_learning_worker_uses_only_requested_case_ids_backed_by_oracle_or_schema_evidence():
    evidence = [
        {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case A", "case_id": "A"},
        {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case B", "case_id": "B"},
        {
            "kind": "oracle",
            "source": "TRACE.ROUTING",
            "detail": "counterexample",
            "case_id": "C",
            "counterexample": True,
        },
        {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "unselected case D", "case_id": "D"},
    ]
    result = MESLearningWorker().run(
        topic="routing mapping",
        observation="Candidate routing rule",
        evidence=evidence,
        case_ids=["A", "B", "C"],
        counterexample_present=True,
    )
    assert result["metrics"]["selected_case_ids"] == ["A", "B", "C"]
    assert result["metrics"]["independent_case_count"] == 3
    assert result["metrics"]["counterexample_present"] is True
    assert result["metrics"]["generalization_scope"] == "candidate_generalization_supported_pending_review"


def test_learning_worker_does_not_count_unbacked_or_rag_only_case_ids():
    result = MESLearningWorker().run(
        topic="routing mapping", observation="Candidate routing rule",
        evidence=[
            {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case A", "case_id": "A"},
            {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case B", "case_id": "B"},
            {"kind": "rag", "source": "MES_RAG.md", "detail": "case C", "case_id": "C", "counterexample": True},
        ],
        case_ids=["A", "B", "C"], counterexample_present=True,
    )
    assert result["metrics"]["independent_case_count"] == 2
    assert result["metrics"]["counterexample_present"] is False
    assert result["metrics"]["generalization_scope"] == "case_specific"
    assert any(item.startswith("requested_case_ids_without_oracle_schema_evidence:C") for item in result["blockers"])


def test_learning_worker_does_not_trust_counterexample_boolean_without_case_evidence():
    result = MESLearningWorker().run(
        topic="routing mapping", observation="Candidate routing rule",
        evidence=[
            {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case A", "case_id": "A"},
            {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case B", "case_id": "B"},
            {"kind": "oracle", "source": "TRACE.ROUTING", "detail": "case C", "case_id": "C"},
        ],
        case_ids=["A", "B", "C"], counterexample_present=True,
    )
    assert result["metrics"]["counterexample_present"] is False
    assert result["metrics"]["generalization_scope"] == "case_specific"


def test_material_readiness_rejects_boolean_quantities_and_does_not_report_zero_shortage_when_unverified():
    result = MaterialReadinessWorker().run(
        order_no="1027591", material_no="MAT-1", demand_qty=True, eligible_supply_qty=0,
        uom="PCS", available_qty=0, allocated_qty=0, issued_qty=0, need_date_covered=True, gates=_verified_gates(),
    )
    assert result["verdict"] == "UNVERIFIED"
    assert result["metrics"]["demand_qty"] is None
    assert result["metrics"]["shortage_qty"] is None


def test_worker_results_include_execution_identity_and_timestamps():
    result = MaterialReadinessWorker().run(
        order_no="1027591", material_no="MAT-1", demand_qty=10, eligible_supply_qty=10,
        uom="PCS", available_qty=10, allocated_qty=10, issued_qty=0, need_date_covered=True, gates=_verified_gates(),
    )
    assert result["execution_id"]
    assert result["started_at"]
    assert result["completed_at"]
    assert result["duration_ms"] >= 0


def test_worker_run_store_replays_completed_idempotent_request(tmp_path):
    from mes_mcp.workers.store import WorkerRunStore, execute_persisted

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    calls = 0

    def execute():
        nonlocal calls
        calls += 1
        return {"worker": "test_worker", "status": "completed", "verdict": "OK", "metrics": {"count": 2}}

    first = execute_persisted(
        store, worker="test_worker", request_id="request-1", request={"scope": "A"}, execute=execute
    )
    second = execute_persisted(
        store, worker="test_worker", request_id="request-1", request={"scope": "A"}, execute=execute
    )

    assert calls == 1
    assert first["durable_run_id"] == second["durable_run_id"]
    assert first["replayed"] is False
    assert second["replayed"] is True
    assert second["metrics"] == {"count": 2}
    events = store.checkpoints(first["durable_run_id"])
    assert [item["checkpoint_key"] for item in events] == [
        "execution_started", "execution_result_ready"
    ]
    assert events[0]["payload"] == {
        "event": "execution_started", "worker": "test_worker"
    }
    assert events[1]["payload"]["verdict"] == "OK"
    assert events[1]["payload"]["evidence_count"] == 0


def test_worker_run_store_records_failure_checkpoint_without_request_body(tmp_path):
    import pytest

    from mes_mcp.workers.store import WorkerRunStore, execute_persisted

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")

    def execute():
        raise RuntimeError("synthetic worker failure")

    with pytest.raises(RuntimeError, match="synthetic worker failure"):
        execute_persisted(
            store,
            worker="test_worker",
            request_id="failure-1",
            request={"private_input": "not-in-event-log"},
            execute=execute,
        )

    with store._connect() as db:
        row = db.execute(
            "SELECT run_id,status FROM worker_runs WHERE worker=? AND request_id=?",
            ("test_worker", "failure-1"),
        ).fetchone()
    assert row["status"] == "FAILED"
    events = store.checkpoints(row["run_id"])
    assert [item["checkpoint_key"] for item in events] == [
        "execution_started", "execution_failed"
    ]
    assert events[1]["payload"] == {
        "event": "execution_failed", "error_type": "RuntimeError"
    }
    assert "not-in-event-log" not in str(events)


def test_worker_run_store_rejects_idempotency_key_payload_conflict(tmp_path):
    import pytest

    from mes_mcp.workers.store import WorkerRunConflict, WorkerRunStore

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    store.begin("test_worker", "request-1", {"scope": "A"})
    with pytest.raises(WorkerRunConflict):
        store.begin("test_worker", "request-1", {"scope": "B"})


def test_worker_run_store_never_reexecutes_an_in_progress_request(tmp_path):
    from mes_mcp.workers.store import WorkerRunStore, execute_persisted

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    claim = store.begin("test_worker", "request-1", {"scope": "A"})
    called = False

    def execute():
        nonlocal called
        called = True
        return {"worker": "test_worker", "status": "completed"}

    result = execute_persisted(
        store, worker="test_worker", request_id="request-1", request={"scope": "A"}, execute=execute
    )
    assert called is False
    assert result["verdict"] == "EXECUTION_ALREADY_IN_PROGRESS"
    assert result["durable_run_id"] == claim["run_id"]


def test_worker_run_store_checkpoints_are_atomic_ordered_and_idempotent(tmp_path):
    import pytest

    from mes_mcp.workers.store import WorkerRunStore, WorkerRunConflict

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    claim = store.begin("test_worker", None, {"scope": "A"})
    run_id = claim["run_id"]
    store.checkpoint(run_id, 0, "source-page-1", {"cursor": "A", "rows": 10})
    store.checkpoint(run_id, 0, "source-page-1", {"cursor": "A", "rows": 10})
    with pytest.raises(ValueError, match="contiguously"):
        store.checkpoint(run_id, 2, "source-page-3", {"cursor": "C"})
    with pytest.raises(WorkerRunConflict):
        store.checkpoint(run_id, 0, "source-page-1", {"cursor": "B", "rows": 10})
    store.checkpoint(run_id, 1, "source-page-2", {"cursor": "B", "rows": 20})

    saved = store.checkpoints(run_id)
    assert [item["ordinal"] for item in saved] == [0, 1]
    assert saved[1]["payload"] == {"cursor": "B", "rows": 20}


def test_worker_run_store_does_not_store_raw_request_payload(tmp_path):
    import sqlite3

    from mes_mcp.workers.store import WorkerRunStore

    db_path = tmp_path / "worker-runs.sqlite3"
    store = WorkerRunStore(db_path)
    store.begin("test_worker", "request-1", {"sensitive_value": "do-not-persist-this"})
    with sqlite3.connect(db_path) as db:
        rows = db.execute("SELECT request_hash FROM worker_runs").fetchall()
        table_names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "worker_checkpoints" in table_names
    assert len(rows) == 1
    assert "do-not-persist-this" not in str(rows)


def test_worker_run_store_does_not_reexecute_terminal_failure(tmp_path):
    from mes_mcp.workers.store import WorkerRunStore, execute_persisted

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    claim = store.begin("test_worker", "request-1", {"scope": "A"})
    store.fail(claim["run_id"], "simulated failure")
    called = False

    def execute():
        nonlocal called
        called = True
        return {"worker": "test_worker", "status": "completed"}

    result = execute_persisted(
        store, worker="test_worker", request_id="request-1", request={"scope": "A"}, execute=execute
    )
    assert called is False
    assert result["verdict"] == "EXECUTION_TERMINAL_FAILURE"
    assert result["durable_run_status"] == "FAILED"


def test_material_readiness_collector_preserves_evidence_without_claiming_readiness():
    from mes_mcp.workers.collectors import MaterialReadinessEvidenceCollector

    calls = []
    source_result = {
        "workflow_checklist": {"demand_coverage": "VERIFIED"},
        "component_demand": {
            "source": "SAPSR3.RESB@S4",
            "evidence_status": "VERIFIED_LIVE_RESB_ROWS",
            "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
            "pagination_complete": True,
            "truncated_or_limited": False,
            "rows": [{"AUFNR": "1027591", "MATNR": "00000000000020003377"}],
        },
        "so_calculation": {"complete": True},
        "candidate_procurement": {
            "source": "TRACE.MV_PURCHASE_ORDERS",
            "coverage_complete": True,
        },
    }

    def caller(tool_name, arguments):
        calls.append((tool_name, arguments))
        return {
            "schema_version": "1.0",
            "result_type": "sap_material_readiness_evidence",
            "source_tool": "sap_material_readiness_evidence",
            "result": source_result,
        }

    result = MaterialReadinessEvidenceCollector(caller).collect(
        order_no="1027591", plant="6730", limit=150
    )

    assert calls == [
        (
            "sap_material_readiness_evidence",
            {"order_no": "1027591", "plant": "6730", "limit": 150},
        )
    ]
    assert result["verdict"] == "UNVERIFIED"
    assert result["readiness_decision_permitted"] is False
    assert all(
        gate["status"] == "UNVERIFIED"
        for gate in result["gate_evidence"].values()
    )
    assert (
        result["source_evidence"]["component_demand"]["source_coverage_status"]
        == "VERIFIED"
    )
    component_demand = result["source_evidence"]["component_demand"]
    assert component_demand["rows_returned"] == 1
    assert component_demand["observed_at"]
    assert "PLANT=6730" in component_demand["scope_id"]
    assert component_demand["row_count"] == 1


def test_material_readiness_collector_rejects_wrong_source_provenance():
    import pytest

    from mes_mcp.workers.collectors import MaterialReadinessEvidenceCollector

    def caller(tool_name, arguments):
        return {
            "schema_version": "1.0",
            "result_type": "some_other_tool",
            "source_tool": "some_other_tool",
            "result": {},
        }

    with pytest.raises(ValueError, match="provenance"):
        MaterialReadinessEvidenceCollector(caller).collect(order_no="1027591")


def test_kanban_layout_collector_preserves_raw_evidence_without_mapping():
    from mes_mcp.workers.collectors import KanbanLayoutEvidenceCollector

    calls = []
    payload = {
        "status": "VERIFIED_QUERY",
        "source": "LINECONTROL.PROD_LINE_LAYOUT + TRACE.SI_EQUIPMENT_PLAN",
        "read_only": True,
        "layout": {
            "count": 1,
            "limit": 500,
            "read_only": True,
            "rows": [{"ID": 10, "COMPONENT_PART": "20003377", "STATION_NAME": "ASSEMBLY"}],
        },
        "equipment_plan": {
            "count": 1,
            "limit": 500,
            "read_only": True,
            "rows": [{"ORDER_NO": "1027591", "PRODUCTION_LINE": "LINE-1"}],
        },
    }

    def caller(tool_name, arguments):
        calls.append((tool_name, arguments))
        return {
            "schema_version": "1.0",
            "result_type": "oracle_mes_kanban_layout_evidence",
            "source_tool": "oracle_mes_kanban_layout_evidence",
            "result": payload,
        }

    result = KanbanLayoutEvidenceCollector(caller).collect(
        order_no="1027591", part_no="20003377", limit=500
    )

    assert calls == [
        (
            "oracle_mes_kanban_layout_evidence",
            {"order_no": "1027591", "part_no": "20003377", "limit": 500},
        )
    ]
    assert result["status"] == "verified"
    line_layout = result["source_evidence"]["line_layout"]
    assert line_layout["scope_complete"] is True
    assert line_layout["observed_at"]
    assert line_layout["scope_id"]
    assert line_layout["row_count"] == 1
    assert result["source_evidence"]["equipment_plan"]["scope_complete"] is True
    assert result["destination_mapping"]["resolved"] is False
    assert result["kanban_cards_created"] == 0


def test_kanban_layout_collector_marks_full_page_as_incomplete():
    from mes_mcp.workers.collectors import KanbanLayoutEvidenceCollector

    def caller(tool_name, arguments):
        return {
            "schema_version": "1.0",
            "result_type": "oracle_mes_kanban_layout_evidence",
            "source_tool": "oracle_mes_kanban_layout_evidence",
            "result": {
                "status": "VERIFIED_QUERY",
                "source": "LINECONTROL.PROD_LINE_LAYOUT + TRACE.SI_EQUIPMENT_PLAN",
                "read_only": True,
                "layout": {
                    "count": 2,
                    "limit": 2,
                    "read_only": True,
                    "rows": [{"ID": 1}, {"ID": 2}],
                },
                "equipment_plan": {
                    "count": 0,
                    "limit": 2,
                    "read_only": True,
                    "rows": [],
                },
            },
        }

    result = KanbanLayoutEvidenceCollector(caller).collect(
        order_no="1027591", part_no="20003377", limit=2
    )
    assert result["status"] == "unverified"
    assert result["source_evidence"]["line_layout"]["scope_complete"] is False
    assert result["source_evidence"]["equipment_plan"]["scope_complete"] is True


def test_kanban_layout_collector_rejects_wrong_source_provenance():
    import pytest

    from mes_mcp.workers.collectors import KanbanLayoutEvidenceCollector

    def caller(tool_name, arguments):
        return {
            "schema_version": "1.0",
            "result_type": "some_other_tool",
            "source_tool": "some_other_tool",
            "result": {},
        }

    with pytest.raises(ValueError, match="provenance"):
        KanbanLayoutEvidenceCollector(caller).collect(
            order_no="1027591", part_no="20003377"
        )


def test_kanban_evidence_collector_combines_resb_and_layout_without_resolving_mapping():
    from mes_mcp.workers import KanbanEvidenceWorker
    from mes_mcp.workers.collectors import KanbanEvidenceCollector
    from mes_mcp.workers.contracts import is_complete_read_only_source

    calls = []

    def caller(tool_name, arguments):
        calls.append((tool_name, arguments))
        if tool_name == "sap_material_readiness_evidence":
            return {
                "schema_version": "1.0",
                "result_type": "sap_material_readiness_evidence",
                "source_tool": "sap_material_readiness_evidence",
                "result": {
                    "workflow_checklist": {"demand_coverage": "VERIFIED"},
                    "so_calculation": {"complete": True},
                    "component_demand": {
                        "source": "SAPSR3.RESB@S4",
                        "evidence_status": "VERIFIED_LIVE_RESB_ROWS",
                        "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
                        "pagination_complete": True,
                        "truncated_or_limited": False,
                        "rows": [
                            {
                                "AUFNR": "1027591",
                                "RSNUM": "0000000100",
                                "RSPOS": "0001",
                                "MATNR": "00000000000020003377",
                                "COMP_PART_NO": "20003377",
                                "REQUIRED_QTY": 5,
                                "WITHDRAWN_QTY": 1,
                                "OPEN_QTY": 4,
                                "UOM": "PCS",
                            }
                        ],
                    },
                    "candidate_procurement": {"source": "TRACE.MV_PURCHASE_ORDERS"},
                },
            }
        if tool_name == "oracle_mes_kanban_layout_evidence":
            return {
                "schema_version": "1.0",
                "result_type": "oracle_mes_kanban_layout_evidence",
                "source_tool": "oracle_mes_kanban_layout_evidence",
                "result": {
                    "status": "VERIFIED_QUERY",
                    "source": "LINECONTROL.PROD_LINE_LAYOUT + TRACE.SI_EQUIPMENT_PLAN",
                    "read_only": True,
                    "layout": {
                        "count": 1,
                        "limit": 500,
                        "read_only": True,
                        "rows": [
                            {
                                "ID": 10,
                                "COMPONENT_PART": "20003377",
                                "STATION_NAME": "ASSEMBLY",
                            }
                        ],
                    },
                    "equipment_plan": {
                        "count": 1,
                        "limit": 500,
                        "read_only": True,
                        "rows": [{"ORDER_NO": "1027591", "PRODUCTION_LINE": "LINE-1"}],
                    },
                },
            }
        raise AssertionError(f"unexpected fixed-purpose tool: {tool_name}")

    result = KanbanEvidenceCollector(caller).collect(
        contract="7",
        order_no="1027591",
        part_no="20007413",
        plant="6730",
    )

    assert [name for name, _ in calls] == [
        "sap_material_readiness_evidence",
        "oracle_mes_kanban_layout_evidence",
    ]
    worker_input = result["worker_input"]
    assert is_complete_read_only_source(worker_input["source_evidence"]["component_demand"])
    assert is_complete_read_only_source(worker_input["source_evidence"]["line_layout"])
    requirement = worker_input["material_requirements"][0]
    assert requirement["source_ref"]["key"] == "1027591:0000000100:0001"
    assert requirement["required_qty"] == 5
    assert requirement["quantity_basis"] == "RAW_RESB_REQUIRED_QTY_NOT_NETTED_WITHDRAWALS"
    assert requirement["destination_evidence"]["mapping_status"] == "UNVERIFIED"
    assert requirement["destination_evidence"]["candidate_match_count"] == 1

    worker_result = KanbanEvidenceWorker().run(**worker_input)
    assert worker_result["status"] == "unverified"
    candidate = worker_result["metrics"]["candidates"][0]
    assert candidate["status"] == "BLOCKED"
    assert "destination_mapping:UNVERIFIED" in candidate["blockers"]
    assert candidate["generation_allowed"] is False


def test_kanban_evidence_collector_keeps_incomplete_resb_scope_unverified():
    from mes_mcp.workers.collectors import KanbanEvidenceCollector

    def caller(tool_name, arguments):
        if tool_name == "sap_material_readiness_evidence":
            return {
                "schema_version": "1.0",
                "result_type": "sap_material_readiness_evidence",
                "source_tool": "sap_material_readiness_evidence",
                "result": {
                    "workflow_checklist": {"demand_coverage": "UNVERIFIED"},
                    "so_calculation": {"complete": False},
                    "component_demand": {
                        "source": "SAPSR3.RESB@S4",
                        "evidence_status": "UNVERIFIED_INCOMPLETE_PAGINATION",
                        "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
                        "pagination_complete": False,
                        "truncated_or_limited": True,
                        "rows": [],
                    },
                },
            }
        return {
            "schema_version": "1.0",
            "result_type": "oracle_mes_kanban_layout_evidence",
            "source_tool": "oracle_mes_kanban_layout_evidence",
            "result": {
                "status": "VERIFIED_QUERY",
                "source": "LINECONTROL.PROD_LINE_LAYOUT + TRACE.SI_EQUIPMENT_PLAN",
                "read_only": True,
                "layout": {"count": 0, "limit": 500, "read_only": True, "rows": []},
                "equipment_plan": {"count": 0, "limit": 500, "read_only": True, "rows": []},
            },
        }

    result = KanbanEvidenceCollector(caller).collect(
        contract="7", order_no="1027591", part_no="20007413"
    )
    assert result["status"] == "unverified"
    assert result["worker_input"]["source_evidence"]["component_demand"]["scope_complete"] is False

def test_worker_run_store_lists_stale_runs_without_mutating_them(tmp_path):
    from mes_mcp.workers.store import WorkerRunStore

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    claim = store.begin("material_readiness", None, {"order_no": "TEST-1"})
    store.checkpoint(claim["run_id"], 0, "stage_started", {"stage": "collect"})
    now = 10_000.0
    with store._connect() as db:
        db.execute(
            "UPDATE worker_runs SET updated_at=? WHERE run_id=?",
            (now - 900, claim["run_id"]),
        )

    stale = store.stale_runs(300, now=now)
    assert len(stale) == 1
    assert stale[0]["run_id"] == claim["run_id"]
    assert stale[0]["checkpoint_count"] == 1
    assert stale[0]["age_seconds"] == 900
    assert stale[0]["recovery_action"] == "OPERATOR_REVIEW_REQUIRED"
    with store._connect() as db:
        row = db.execute(
            "SELECT status FROM worker_runs WHERE run_id=?", (claim["run_id"],)
        ).fetchone()
    assert row["status"] == "RUNNING"


def test_worker_run_store_requires_operator_confirmation_to_abandon_stale_run(tmp_path):
    import pytest

    from mes_mcp.workers.store import WorkerRunStore

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    claim = store.begin("material_readiness", "stale-1", {"order_no": "TEST-1"})
    now = 20_000.0
    with store._connect() as db:
        db.execute(
            "UPDATE worker_runs SET updated_at=? WHERE run_id=?",
            (now - 900, claim["run_id"]),
        )

    with pytest.raises(ValueError, match="operator confirmation"):
        store.reconcile_orphaned_run(
            claim["run_id"], confirmed_orphaned=False, reason="service restarted",
            stale_after_seconds=300, now=now,
        )
    with pytest.raises(ValueError, match="stale threshold"):
        store.reconcile_orphaned_run(
            claim["run_id"], confirmed_orphaned=True, reason="service restarted",
            stale_after_seconds=1200, now=now,
        )

    result = store.reconcile_orphaned_run(
        claim["run_id"], confirmed_orphaned=True, reason="verified prior service process exited",
        stale_after_seconds=300, now=now,
    )
    assert result["previous_status"] == "RUNNING"
    assert result["status"] == "ABANDONED"
    with store._connect() as db:
        row = db.execute(
            "SELECT status, error FROM worker_runs WHERE run_id=?", (claim["run_id"],)
        ).fetchone()
    assert row["status"] == "ABANDONED"
    assert "verified prior service process exited" in row["error"]

def test_worker_run_store_resumes_keyset_pages_without_gaps_or_duplicates(tmp_path):
    import time
    import pytest

    from mes_mcp.pagination import KeysetCheckpoint, run_keyset_research
    from mes_mcp.workers.store import WorkerRunStore

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    claim = store.begin("test_collector", "page-resume-1", {"scope": "scope-A"})
    run_id = claim["run_id"]
    source = "SYNTHETIC_FIXED_SCOPE"
    scope_id = "order=TEST-1|plant=6730"
    cursor_before = None

    def commit_page(rows, state):
        nonlocal cursor_before
        store.checkpoint_page(
            run_id,
            source=source,
            scope_id=scope_id,
            page_number=state.pages_completed,
            cursor_before=cursor_before,
            cursor_after=state.after_values,
            rows=[dict(row) for row in rows],
            scope_complete=state.scope_complete,
        )
        cursor_before = state.after_values

    calls = 0

    def interrupted_fetch(cursor, page_size):
        nonlocal calls
        calls += 1
        if calls == 1:
            return {
                "rows": [{"ID": 1}, {"ID": 2}],
                "count": 2,
                "page_may_be_incomplete": True,
                "page_exhausted": False,
            }
        raise RuntimeError("simulated interruption after first committed page")

    with pytest.raises(RuntimeError, match="simulated interruption"):
        run_keyset_research(
            interrupted_fetch,
            scope_id=scope_id,
            cursor_columns=("ID",),
            page_size=2,
            commit_page=commit_page,
        )

    now = time.time() + 1000
    with store._connect() as db:
        db.execute(
            "UPDATE worker_runs SET updated_at=? WHERE run_id=?",
            (now - 900, run_id),
        )
    resume_claim = store.claim_resume(
        run_id,
        confirmed_orphaned=True,
        stale_after_seconds=300,
        now=now,
    )
    assert resume_claim["status"] == "RESUMING"

    saved = store.resume_pages(run_id, source=source, scope_id=scope_id)
    assert saved["pages_completed"] == 1
    assert saved["rows"] == [{"ID": 1}, {"ID": 2}]
    checkpoint = KeysetCheckpoint(
        cursor_columns=("ID",),
        scope_id=scope_id,
        cursor_directions=("ASC",),
        after_values=tuple(saved["after_values"]),
        pages_completed=saved["pages_completed"],
        rows_seen=saved["rows_seen"],
        scope_complete=saved["scope_complete"],
    )
    cursor_before = checkpoint.after_values

    def resumed_fetch(cursor, page_size):
        if cursor == (2,):
            return {
                "rows": [{"ID": 3}, {"ID": 4}],
                "count": 2,
                "page_may_be_incomplete": True,
                "page_exhausted": False,
            }
        if cursor == (4,):
            return {
                "rows": [{"ID": 5}],
                "count": 1,
                "page_may_be_incomplete": False,
                "page_exhausted": True,
            }
        raise AssertionError(f"unexpected resume cursor: {cursor!r}")

    result = run_keyset_research(
        resumed_fetch,
        scope_id=scope_id,
        cursor_columns=("ID",),
        page_size=2,
        cursor_directions=("ASC",),
        checkpoint=checkpoint,
        commit_page=commit_page,
    )
    saved_after = store.resume_pages(run_id, source=source, scope_id=scope_id)
    assert result.scope_complete is True
    assert saved_after["pages_completed"] == 3
    assert saved_after["rows_seen"] == 5
    assert [row["ID"] for row in saved_after["rows"]] == [1, 2, 3, 4, 5]
    store.complete(run_id, {"scope_complete": True, "rows_seen": 5})


def test_worker_run_store_page_checkpoints_reject_cursor_gaps_and_incomplete_pages(tmp_path):
    import pytest

    from mes_mcp.workers.store import WorkerRunStore

    store = WorkerRunStore(tmp_path / "worker-runs.sqlite3")
    claim = store.begin("test_collector", None, {"scope": "scope-A"})
    run_id = claim["run_id"]
    store.checkpoint_page(
        run_id,
        source="SYNTHETIC",
        scope_id="scope-A",
        page_number=1,
        cursor_before=None,
        cursor_after=[2],
        rows=[{"ID": 1}, {"ID": 2}],
        scope_complete=False,
    )
    with pytest.raises(ValueError, match="cursor does not continue"):
        store.checkpoint_page(
            run_id,
            source="SYNTHETIC",
            scope_id="scope-A",
            page_number=2,
            cursor_before=[1],
            cursor_after=[3],
            rows=[{"ID": 3}],
            scope_complete=True,
        )
    with pytest.raises(ValueError, match="advance its cursor"):
        store.checkpoint_page(
            run_id,
            source="SYNTHETIC",
            scope_id="scope-A",
            page_number=2,
            cursor_before=[2],
            cursor_after=[2],
            rows=[{"ID": 3}],
            scope_complete=False,
        )

def test_material_readiness_collector_rejects_cross_order_demand_rows():
    from mes_mcp.workers.collectors import MaterialReadinessEvidenceCollector

    def caller(tool_name, arguments):
        return {
            "schema_version": "1.0",
            "result_type": "sap_material_readiness_evidence",
            "source_tool": "sap_material_readiness_evidence",
            "result": {
                "workflow_checklist": {"demand_coverage": "VERIFIED"},
                "so_calculation": {"complete": True},
                "component_demand": {
                    "source": "SAPSR3.RESB@S4",
                    "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
                    "pagination_complete": True,
                    "truncated_or_limited": False,
                    "rows": [{"AUFNR": "1027592", "MATNR": "00000000000020003377"}],
                },
                "candidate_procurement": {"source": "SAPSR3.RESB@S4"},
            },
        }

    result = MaterialReadinessEvidenceCollector(caller).collect(order_no="1027591")
    demand = result["source_evidence"]["component_demand"]
    assert demand["order_identity_matches"] is False
    assert demand["identity_mismatch_count"] == 1
    assert demand["scope_complete"] is False
    assert "component_demand_order_identity_mismatch" in result["blockers"]


def test_material_readiness_collector_accepts_zero_padded_exact_order_identity():
    from mes_mcp.workers.collectors import MaterialReadinessEvidenceCollector

    def caller(tool_name, arguments):
        return {
            "schema_version": "1.0",
            "result_type": "sap_material_readiness_evidence",
            "source_tool": "sap_material_readiness_evidence",
            "result": {
                "workflow_checklist": {"demand_coverage": "VERIFIED"},
                "so_calculation": {"complete": True},
                "component_demand": {
                    "source": "SAPSR3.RESB@S4",
                    "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
                    "pagination_complete": True,
                    "truncated_or_limited": False,
                    "rows": [{"AUFNR": "000001027591", "MATNR": "00000000000020003377"}],
                },
                "candidate_procurement": {"source": "SAPSR3.RESB@S4"},
            },
        }

    result = MaterialReadinessEvidenceCollector(caller).collect(order_no="1027591")
    demand = result["source_evidence"]["component_demand"]
    assert demand["order_identity_matches"] is True
    assert demand["identity_mismatch_count"] == 0
    assert demand["scope_complete"] is True


def test_combined_kanban_collector_checkpoints_demand_before_layout_timeout():
    import pytest

    from mes_mcp.workers.collectors import KanbanEvidenceCollector

    checkpoint_keys = []

    def checkpoint(key, payload):
        checkpoint_keys.append((key, payload))

    def caller(tool_name, arguments):
        if tool_name == "sap_material_readiness_evidence":
            return {
                "schema_version": "1.0",
                "result_type": "sap_material_readiness_evidence",
                "source_tool": "sap_material_readiness_evidence",
                "result": {
                    "workflow_checklist": {"demand_coverage": "VERIFIED"},
                    "so_calculation": {"complete": True},
                    "component_demand": {
                        "source": "SAPSR3.RESB@S4",
                        "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
                        "pagination_complete": True,
                        "truncated_or_limited": False,
                        "rows": [{"AUFNR": "1027591", "RSNUM": "100", "RSPOS": "1"}],
                    },
                    "candidate_procurement": {},
                },
            }
        raise TimeoutError("synthetic layout bridge timeout")

    with pytest.raises(TimeoutError, match="layout bridge timeout"):
        KanbanEvidenceCollector(caller).collect(
            contract="7",
            order_no="1027591",
            part_no="20007413",
            checkpoint=checkpoint,
        )

    assert [key for key, _ in checkpoint_keys] == [
        "stage:material_readiness_source_complete"
    ]
    assert checkpoint_keys[0][1]["scope_complete"] is True
    assert checkpoint_keys[0][1]["row_count"] == 1


def test_material_readiness_collector_timeout_does_not_return_empty_evidence():
    import pytest

    from mes_mcp.workers.collectors import MaterialReadinessEvidenceCollector

    def caller(tool_name, arguments):
        raise TimeoutError("synthetic source timeout")

    with pytest.raises(TimeoutError, match="source timeout"):
        MaterialReadinessEvidenceCollector(caller).collect(order_no="1027591")

