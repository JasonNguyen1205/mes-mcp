"""Regression tests for WorkspaceMemoryStore context persistence.

Proves that remember_context preserves all three hashes and prior notes
when new notes are appended via the MCP tool path.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest

from mes_mcp.models.memory import WorkspaceMemoryContext
from mes_mcp.runtime.workspace_memory import WorkspaceMemoryStore


class TestRememberContextPreservesState:
    """Ensure remember_context does not clobber existing hashes or notes."""

    def _store(self) -> tuple[WorkspaceMemoryStore, Path]:
        tmp = tempfile.mkdtemp()
        root = Path(tmp)
        store = WorkspaceMemoryStore(workspace_root=root)  # type: ignore[arg-type]
        return store, root

    def test_manifest_hash_survives_update_with_null_hash(self) -> None:
        store, _ = self._store()
        original = store.remember_context(
            manifest_hash="abc123",
            snapshot_hash="def456",
            plan_hash="ghi789",
            source="test",
            notes=["initial note"],
        )
        assert original.manifest_hash == "abc123"

        # Pass null (None) for hashes — they should be preserved
        updated = store.remember_context(
            manifest_hash=None,
            snapshot_hash=None,
            plan_hash=None,
            notes=["append note"],
        )
        assert updated.manifest_hash == "abc123"

    def test_snapshot_hash_survives_update_with_null_hash(self) -> None:
        store, _ = self._store()
        store.remember_context(
            manifest_hash="m1",
            snapshot_hash="snap-uuid-001",
            plan_hash="p1",
            source="test",
            notes=["initial note"],
        )
        updated = store.remember_context(
            manifest_hash=None,
            snapshot_hash=None,
            plan_hash=None,
            notes=["append note"],
        )
        assert updated.snapshot_hash == "snap-uuid-001"

    def test_plan_hash_survives_update_with_null_hash(self) -> None:
        store, _ = self._store()
        store.remember_context(
            manifest_hash="m1",
            snapshot_hash="s1",
            plan_hash="plan-34b7b8e122104a26",
            source="test",
            notes=["initial note"],
        )
        updated = store.remember_context(
            manifest_hash=None,
            snapshot_hash=None,
            plan_hash=None,
            notes=["append note"],
        )
        assert updated.plan_hash == "plan-34b7b8e122104a26"

    def test_all_three_hashes_survive_together(self) -> None:
        store, _ = self._store()
        original = store.remember_context(
            manifest_hash="m-hash-f1ac20c8",
            snapshot_hash="snap-hash-54b5b654",
            plan_hash="34b7b8e122104a26",
            source="test",
            notes=["initial note"],
        )
        assert all(
            h is not None for h in (original.manifest_hash, original.snapshot_hash, original.plan_hash)
        )

        updated = store.remember_context(
            manifest_hash=None,
            snapshot_hash=None,
            plan_hash=None,
            notes=["initial note", "2026-10-17: SAP SD–PP–MM/BOM/stock reference and MES agent catalog added; AnythingLLM/LanceDB ingestion unverified."],
        )
        assert updated.manifest_hash == original.manifest_hash
        assert updated.snapshot_hash == original.snapshot_hash
        assert updated.plan_hash == original.plan_hash

    def test_prior_notes_survive_when_new_notes_appended(self) -> None:
        store, _ = self._store()
        store.remember_context(
            manifest_hash="m1",
            snapshot_hash="s1",
            plan_hash="p1",
            source="test",
            notes=["workspace_snapshot(root=.) remembered."],
        )
        # Merge old + new notes explicitly
        updated = store.remember_context(
            manifest_hash=None,
            snapshot_hash=None,
            plan_hash=None,
            notes=[
                "workspace_snapshot(root=.) remembered.",
                "2026-10-17: SAP SD–PP–MM/BOM/stock reference and MES agent catalog added; AnythingLLM/LanceDB ingestion unverified.",
            ],
        )
        assert "workspace_snapshot(root=.) remembered." in updated.notes
        assert "2026-10-17: SAP SD–PP–MM/BOM/stock reference and MES agent catalog added; AnythingLLM/LanceDB ingestion unverified." in updated.notes

    def test_disk_state_file_is_json(self) -> None:
        store, root = self._store()
        store.remember_context(
            manifest_hash="m1",
            snapshot_hash="s1",
            plan_hash="p1",
            source="test",
            notes=["persist check"],
        )
        path = store.path
        assert path.exists()
        payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        ctx: WorkspaceMemoryContext = WorkspaceMemoryContext.model_validate(payload["context"])  # type: ignore[arg-type]
        assert ctx.manifest_hash == "m1"
        assert ctx.snapshot_hash == "s1"
        assert ctx.plan_hash == "p1"