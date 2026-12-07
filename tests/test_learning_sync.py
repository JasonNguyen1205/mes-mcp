from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from mes_mcp.learning.sync import trigger_approved_sync


def _allow_approved_dispatch(monkeypatch, sync) -> None:
    monkeypatch.setattr(sync, "_AUTO_PUBLISH_ENABLED", True)
    monkeypatch.setattr(
        sync,
        "validate_approval_before_dispatch",
        lambda run_id, target: {"allowed": True, "ledger_verified": True},
    )


def test_noncanonical_rag_root_does_not_dispatch(tmp_path: Path) -> None:
    target = tmp_path / "mes" / "rule.md"
    target.parent.mkdir()
    target.write_text("approved rule", encoding="utf-8")

    result = trigger_approved_sync(
        run_id="test-run", promoted_target=target, rag_root=tmp_path,
    )

    assert result["status"] == "BLOCKED"
    assert "promoted target is outside canonical RAG" in result["reason"]




def test_auto_publish_stays_disabled_without_explicit_test_override(tmp_path: Path, monkeypatch) -> None:
    import mes_mcp.learning.sync as sync

    repo = tmp_path / "mes-mcp"
    rag_root = repo / "rag"
    target = rag_root / "mes" / "approved-rule.md"
    target.parent.mkdir(parents=True)
    target.write_text("approved and evidence-backed", encoding="utf-8")
    publisher = tmp_path / "sync.py"
    publisher.write_text("# publisher", encoding="utf-8")
    monkeypatch.setattr(sync, "MES_MCP_ROOT", repo)
    monkeypatch.setattr(sync, "MES_ANYTHING_ROOT", tmp_path / "mes-anything")
    monkeypatch.setattr(sync, "PUBLISHER_RUNNER", publisher)
    monkeypatch.setattr(sync, "SYNC_SCRIPT", publisher)
    monkeypatch.setattr(
        sync,
        "validate_approval_before_dispatch",
        lambda run_id, target: {"allowed": True, "ledger_verified": True},
    )
    calls = []
    monkeypatch.setattr(
        sync.subprocess,
        "Popen",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    result = trigger_approved_sync(
        run_id="approved-but-auto-publish-disabled",
        promoted_target=target,
        rag_root=rag_root,
    )

    assert result["status"] == "BLOCKED"
    assert result["reason"] == "auto_publish_disabled"
    assert result["auto_publish_enabled"] is False
    assert result["approved_evidence"] is True
    assert calls == []


def test_canonical_promotion_dispatches_once_and_is_idempotent(tmp_path: Path, monkeypatch) -> None:
    import mes_mcp.learning.sync as sync
    _allow_approved_dispatch(monkeypatch, sync)

    repo = tmp_path / "mes-mcp"
    rag_root = repo / "rag"
    target = rag_root / "mes" / "approved-rule.md"
    target.parent.mkdir(parents=True)
    target.write_text("approved and evidence-backed", encoding="utf-8")
    publisher = tmp_path / "sync.py"
    publisher.write_text("# publisher", encoding="utf-8")
    event_root = tmp_path / "events"
    monkeypatch.setattr(sync, "MES_MCP_ROOT", repo)
    monkeypatch.setattr(sync, "MES_ANYTHING_ROOT", tmp_path / "mes-anything")
    monkeypatch.setattr(sync, "PUBLISHER_RUNNER", publisher)
    monkeypatch.setattr(sync, "SYNC_SCRIPT", publisher)
    monkeypatch.setattr(sync, "EVENT_ROOT", event_root)

    calls = []

    def fake_popen(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(pid=12345)

    monkeypatch.setattr(sync.subprocess, "Popen", fake_popen)
    first = trigger_approved_sync(
        run_id="approved-1", promoted_target=target, rag_root=rag_root,
    )
    second = trigger_approved_sync(
        run_id="approved-1", promoted_target=target, rag_root=rag_root,
    )

    assert first["status"] == "DISPATCHED"
    assert second["idempotent"] is True
    assert len(calls) == 1
    event = json.loads((event_root / f"{first['trigger_id']}.json").read_text())
    assert event["sha256"]
    assert event["pid"] == 12345
    assert "approved and evidence-backed" not in json.dumps(event)


def test_changed_promoted_content_gets_a_new_trigger_id(tmp_path: Path, monkeypatch) -> None:
    import mes_mcp.learning.sync as sync
    _allow_approved_dispatch(monkeypatch, sync)

    repo = tmp_path / "mes-mcp"
    rag_root = repo / "rag"
    target = rag_root / "mes" / "approved-rule.md"
    target.parent.mkdir(parents=True)
    target.write_text("approved version one", encoding="utf-8")
    publisher = tmp_path / "sync.py"
    publisher.write_text("# publisher", encoding="utf-8")
    event_root = tmp_path / "events"
    monkeypatch.setattr(sync, "MES_MCP_ROOT", repo)
    monkeypatch.setattr(sync, "MES_ANYTHING_ROOT", tmp_path / "mes-anything")
    monkeypatch.setattr(sync, "PUBLISHER_RUNNER", publisher)
    monkeypatch.setattr(sync, "SYNC_SCRIPT", publisher)
    monkeypatch.setattr(sync, "EVENT_ROOT", event_root)

    calls = []
    monkeypatch.setattr(
        sync.subprocess,
        "Popen",
        lambda args, **kwargs: calls.append((args, kwargs)) or SimpleNamespace(pid=100 + len(calls)),
    )

    first = sync.trigger_approved_sync(run_id="run-1", promoted_target=target, rag_root=rag_root)
    target.write_text("approved version two", encoding="utf-8")
    second = sync.trigger_approved_sync(run_id="run-2", promoted_target=target, rag_root=rag_root)

    assert first["trigger_id"] != second["trigger_id"]
    assert len(calls) == 2
    assert (event_root / f"{first['trigger_id']}.json").is_file()
    assert (event_root / f"{second['trigger_id']}.json").is_file()


def test_publisher_launch_failure_records_blocked_without_exception_details(
    tmp_path: Path, monkeypatch,
) -> None:
    import mes_mcp.learning.sync as sync
    _allow_approved_dispatch(monkeypatch, sync)

    repo = tmp_path / "mes-mcp"
    rag_root = repo / "rag"
    target = rag_root / "mes" / "approved-rule.md"
    target.parent.mkdir(parents=True)
    target.write_text("approved rule content", encoding="utf-8")
    publisher = tmp_path / "sync.py"
    publisher.write_text("# publisher", encoding="utf-8")
    event_root = tmp_path / "events"
    monkeypatch.setattr(sync, "MES_MCP_ROOT", repo)
    monkeypatch.setattr(sync, "MES_ANYTHING_ROOT", tmp_path / "mes-anything")
    monkeypatch.setattr(sync, "PUBLISHER_RUNNER", publisher)
    monkeypatch.setattr(sync, "SYNC_SCRIPT", publisher)
    monkeypatch.setattr(sync, "EVENT_ROOT", event_root)

    def fail_to_launch(*args, **kwargs):
        raise OSError("sensitive process launch detail")

    monkeypatch.setattr(sync.subprocess, "Popen", fail_to_launch)
    result = sync.trigger_approved_sync(run_id="run-failed", promoted_target=target, rag_root=rag_root)

    assert result["status"] == "BLOCKED"
    event = json.loads((event_root / f"{result['trigger_id']}.json").read_text(encoding="utf-8"))
    assert event["status"] == "BLOCKED"
    assert event["reason"] == "publisher launch failed: OSError"
    assert "sensitive process launch detail" not in json.dumps(event)


def test_sync_event_updates_only_scalar_details(tmp_path: Path, monkeypatch) -> None:
    import mes_mcp.learning.sync as sync

    trigger_id = "a" * 24
    event_root = tmp_path / "events"
    event_root.mkdir()
    event_path = event_root / f"{trigger_id}.json"
    event_path.write_text(json.dumps({"trigger_id": trigger_id, "status": "DISPATCHED"}), encoding="utf-8")
    monkeypatch.setattr(sync, "EVENT_ROOT", event_root)

    sync.update_sync_event(trigger_id, "FAILED", error_type="RuntimeError", payload={"secret": "must-not-persist"})
    event = json.loads(event_path.read_text(encoding="utf-8"))

    assert event["status"] == "FAILED"
    assert event["error_type"] == "RuntimeError"
    assert "payload" not in event
    assert "must-not-persist" not in json.dumps(event)
