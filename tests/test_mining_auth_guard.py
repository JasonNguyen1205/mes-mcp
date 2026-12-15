"""Offline regression tests for fail-closed authenticated Local Cline dispatch."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "material-readiness-mining" / "runner.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("mr_mining_runner", MODULE_PATH)
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    return runner


def test_check_auth_enabled_env_true(monkeypatch):
    """The environment flag alone is not evidence of an authenticated adapter."""
    runner = load_runner()
    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "true")
    monkeypatch.delattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", raising=False)
    assert runner._check_auth_enabled() is False


def test_auth_preflight_reports_missing_key_without_exposing_secret(monkeypatch):
    runner = load_runner()
    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "1")
    monkeypatch.setattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", True, raising=False)
    monkeypatch.setattr(runner, "_load_litellm_master_key", lambda: "")

    reason = runner._auth_preflight_failure_reason()

    assert reason is not None
    assert "LITELLM_MASTER_KEY is unavailable" in reason
    assert "offline-test-token" not in reason
    assert runner._check_auth_enabled() is False


def test_main_logs_actual_missing_key_reason_before_filesystem_effects(monkeypatch, tmp_path, caplog):
    runner = load_runner()
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "1")
    monkeypatch.setattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", True, raising=False)
    monkeypatch.setattr(runner, "_load_litellm_master_key", lambda: "")
    monkeypatch.setattr(runner, "CACHE_DIR", cache_dir)

    assert runner.main() == 2
    assert "LITELLM_MASTER_KEY is unavailable" in caplog.text
    assert not cache_dir.exists()


def test_check_auth_enabled_fallback_denied(monkeypatch):
    runner = load_runner()
    monkeypatch.delenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", raising=False)
    monkeypatch.setattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", True, raising=False)
    assert runner._check_auth_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "yes"])
def test_check_auth_enabled_truthy_requires_registered_adapter(monkeypatch, value):
    runner = load_runner()
    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", value)
    monkeypatch.setenv("CLINE_MCP_TOKEN", "offline-test-token")
    monkeypatch.setattr(runner, "RUNNER_UNIFIED_QUERY_ONLY", True)
    monkeypatch.setattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", True, raising=False)
    assert runner._check_auth_enabled() is True


@pytest.mark.parametrize("value", ["0", "false", "False", "FALSE", "no", "No", "NO", "", "enabled"])
def test_check_auth_enabled_falsy(monkeypatch, value):
    runner = load_runner()
    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", value)
    monkeypatch.setattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", True, raising=False)
    assert runner._check_auth_enabled() is False


def test_main_returns_2_before_filesystem_effects_when_adapter_missing(monkeypatch, tmp_path):
    runner = load_runner()
    cache_dir = tmp_path / "cache"
    lock_path = tmp_path / "runner.lock"
    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "true")
    monkeypatch.delattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", raising=False)
    monkeypatch.setattr(runner, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(runner, "LOCK_PATH", lock_path)

    assert runner.main() == 2
    assert not cache_dir.exists()
    assert not lock_path.exists()


def test_call_tool_rejects_before_touching_client(monkeypatch):
    runner = load_runner()

    class FakeClient:
        called = False

        async def call_tool(self, name, arguments):
            self.called = True
            return object()

    client = FakeClient()
    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "true")
    monkeypatch.delattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", raising=False)

    with pytest.raises(runner.AuthenticatedDispatchUnavailable):
        asyncio.run(runner.call_tool(client, "oracle_mes_read_only_query", {"sql": "SELECT 1 FROM DUAL"}))
    assert client.called is False


def test_order_discovery_rejects_before_opening_adapter(monkeypatch):
    runner = load_runner()
    opened = False

    def forbidden_adapter(**kwargs):
        nonlocal opened
        opened = True
        raise AssertionError("adapter must not be opened")

    monkeypatch.setenv("MR_MINING_AUTHENTICATED_CLINE_DISPATCH", "true")
    monkeypatch.delattr(runner.LocalUnifiedMcpToolCaller, "authenticated_dispatch_ready", raising=False)
    monkeypatch.setattr(runner, "_authenticated_mcp_client", forbidden_adapter)

    with pytest.raises(runner.AuthenticatedDispatchUnavailable):
        asyncio.run(runner._discover_verified_order_candidates())
    assert opened is False


def test_module_compiles():
    import py_compile

    py_compile.compile(str(MODULE_PATH), doraise=True)
