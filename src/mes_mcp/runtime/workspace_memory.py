from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..models.memory import (
    WorkspaceMemoryCacheEntry,
    WorkspaceMemoryContext,
    WorkspaceMemorySummary,
)
from ..models.providers import ModelInvocationResult


def _now() -> datetime:
    return datetime.now(tz=UTC)


def _workspace_root(path: str | None = None) -> Path:
    root = Path(path or Path.cwd()).resolve()
    return root


def _state_dir(root: Path) -> Path:
    path = root / ".mes_mcp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _memory_path(root: Path) -> Path:
    return _state_dir(root) / "workspace_memory.json"


def _sha256_json(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(slots=True)
class WorkspaceMemoryStore:
    workspace_root: Path

    def __post_init__(self) -> None:
        self.workspace_root = self.workspace_root.resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    @property
    def path(self) -> Path:
        return _memory_path(self.workspace_root)

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {
                "workspace_root": str(self.workspace_root),
                "context": None,
                "entries": [],
                "cache_hit_count": 0,
                "cache_miss_count": 0,
                "last_cache_key": None,
                "last_updated_at": _now().isoformat(),
            }
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {
                "workspace_root": str(self.workspace_root),
                "context": None,
                "entries": [],
                "cache_hit_count": 0,
                "cache_miss_count": 0,
                "last_cache_key": None,
                "last_updated_at": _now().isoformat(),
            }
        if not isinstance(payload, dict):
            return {
                "workspace_root": str(self.workspace_root),
                "context": None,
                "entries": [],
                "cache_hit_count": 0,
                "cache_miss_count": 0,
                "last_cache_key": None,
                "last_updated_at": _now().isoformat(),
            }
        payload.setdefault("workspace_root", str(self.workspace_root))
        payload.setdefault("entries", [])
        payload.setdefault("cache_hit_count", 0)
        payload.setdefault("cache_miss_count", 0)
        payload.setdefault("last_cache_key", None)
        payload.setdefault("last_updated_at", _now().isoformat())
        return payload

    def save(self, payload: dict[str, Any]) -> None:
        self.path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    def _state(self) -> dict[str, Any]:
        return self.load()

    def remember_context(
        self,
        *,
        manifest_hash: str | None = None,
        snapshot_hash: str | None = None,
        plan_hash: str | None = None,
        source: str = "agent",
        notes: list[str] | None = None,
    ) -> WorkspaceMemoryContext:
        state = self._state()
        context = WorkspaceMemoryContext(
            workspace_root=str(self.workspace_root),
            manifest_hash=manifest_hash or (state.get("context") or {}).get("manifest_hash"),
            snapshot_hash=snapshot_hash or (state.get("context") or {}).get("snapshot_hash"),
            plan_hash=plan_hash or (state.get("context") or {}).get("plan_hash"),
            updated_at=_now(),
            source=source,
            notes=notes or [],
        )
        state["context"] = context.model_dump(mode="json")
        state["last_updated_at"] = context.updated_at.isoformat()
        self.save(state)
        return context

    def context(self) -> WorkspaceMemoryContext | None:
        state = self._state()
        payload = state.get("context")
        if not isinstance(payload, dict):
            return None
        try:
            return WorkspaceMemoryContext.model_validate(payload)
        except Exception:
            return None

    def fingerprint(self, payload: Any) -> str:
        return _sha256_json(payload)

    def model_cache_key(
        self,
        *,
        provider_id: str,
        task_kind: str,
        complexity: str,
        routing_mode: str,
        prompt: str,
        system_prompt: str | None = None,
        manifest_hash: str | None = None,
        snapshot_hash: str | None = None,
        plan_hash: str | None = None,
        workspace_root: str | None = None,
    ) -> str:
        return _sha256_json(
            {
                "workspace_root": workspace_root or str(self.workspace_root),
                "provider_id": provider_id,
                "task_kind": task_kind,
                "complexity": complexity,
                "routing_mode": routing_mode,
                "prompt": prompt,
                "system_prompt": system_prompt,
                "manifest_hash": manifest_hash,
                "snapshot_hash": snapshot_hash,
                "plan_hash": plan_hash,
            }
        )

    def get_cached_invocation(self, key: str) -> ModelInvocationResult | None:
        state = self._state()
        for raw_entry in state.get("entries", []):
            if not isinstance(raw_entry, dict):
                continue
            if raw_entry.get("key") != key:
                continue
            payload = raw_entry.get("result")
            if not isinstance(payload, dict):
                continue
            try:
                state["cache_hit_count"] = int(state.get("cache_hit_count", 0)) + 1
                state["last_cache_key"] = key
                state["last_updated_at"] = _now().isoformat()
                self.save(state)
                return ModelInvocationResult.model_validate(payload)
            except Exception:
                return None
        state["cache_miss_count"] = int(state.get("cache_miss_count", 0)) + 1
        state["last_cache_key"] = key
        state["last_updated_at"] = _now().isoformat()
        self.save(state)
        return None

    def store_invocation(
        self,
        *,
        key: str,
        kind: str,
        provider_id: str,
        task_kind: str,
        result: ModelInvocationResult,
        manifest_hash: str | None = None,
        snapshot_hash: str | None = None,
        plan_hash: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ModelInvocationResult:
        state = self._state()
        entries = [entry for entry in state.get("entries", []) if not (isinstance(entry, dict) and entry.get("key") == key)]
        cache_entry = WorkspaceMemoryCacheEntry(
            key=key,
            kind=kind,  # type: ignore[arg-type]
            workspace_root=str(self.workspace_root),
            created_at=_now(),
            updated_at=_now(),
            manifest_hash=manifest_hash,
            snapshot_hash=snapshot_hash,
            plan_hash=plan_hash,
            provider_id=provider_id,
            task_kind=task_kind,
            result=result,
            metadata=metadata or {},
        )
        entries.append(cache_entry.model_dump(mode="json"))
        state["entries"] = entries
        state["last_cache_key"] = key
        state["last_updated_at"] = cache_entry.updated_at.isoformat()
        self.save(state)
        return result

    def summary(self) -> WorkspaceMemorySummary:
        state = self._state()
        entries = []
        for raw_entry in state.get("entries", []):
            if not isinstance(raw_entry, dict):
                continue
            try:
                entries.append(WorkspaceMemoryCacheEntry.model_validate(raw_entry))
            except Exception:
                continue
        context = None
        if isinstance(state.get("context"), dict):
            try:
                context = WorkspaceMemoryContext.model_validate(state["context"])
            except Exception:
                context = None
        return WorkspaceMemorySummary(
            workspace_root=str(self.workspace_root),
            context=context,
            cache_entry_count=len(entries),
            cache_hit_count=int(state.get("cache_hit_count", 0)),
            cache_miss_count=int(state.get("cache_miss_count", 0)),
            last_cache_key=state.get("last_cache_key"),
            last_updated_at=datetime.fromisoformat(state["last_updated_at"]),
            entries=entries,
        )


def memory_store(workspace_root: str | None = None) -> WorkspaceMemoryStore:
    return WorkspaceMemoryStore(_workspace_root(workspace_root))
