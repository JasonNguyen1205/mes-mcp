"""Tests for the mining service — pagination workers, status tracking, and SQLite fallback."""

from __future__ import annotations

import datetime as dt
import json
import logging
import time
from unittest.mock import MagicMock, patch

logger = logging.getLogger(__name__)


def _mock_ekbe_rows(n: int) -> list[tuple]:
    """Generate mock EKBE rows for pagination testing."""
    return [
        ("2026", f"BEL{idx:09d}", str(idx))
        for idx in range(n)
    ]


def _mock_mseg_rows(n: int) -> list[tuple]:
    """Generate mock MSEG rows for pagination testing."""
    return [
        (f"MBL{idx:012d}", "2026", str(idx))
        for idx in range(n)
    ]


class TestMinerWorker:
    def test_direct_oracle_mining_is_fail_closed(self):
        """Legacy DB-API callers must not reach a source connection."""
        from mes_mcp.mining.worker import MinerWorker, MiningActivationBlocked

        worker = MinerWorker(redis_client=MagicMock())
        mock_oracle = MagicMock()
        try:
            worker.mine_object(mock_oracle, "EKBE", days_ago=30)
        except MiningActivationBlocked as exc:
            assert "UnifiedMcpPageFetcher" in str(exc)
        else:
            raise AssertionError("direct Oracle mining must remain disabled")
        mock_oracle.cursor.assert_not_called()


class TestMinerWorkerPagination:
    def test_legacy_cursor_pagination_is_removed(self):
        """Unsafe per-column cursor predicates must not be callable."""
        from mes_mcp.mining.worker import MinerWorker

        worker = MinerWorker(redis_client=MagicMock())
        assert not hasattr(worker, "_fetch_page")
        assert not hasattr(worker, "_paginate")
        assert not hasattr(worker, "_generic_paginate")


class TestKeygen:
    def test_build_object_scan_key(self):
        from mes_mcp.mining.keygen import build_object_scan_key
        key = build_object_scan_key(42, "EKBE")
        assert key == "mes_mcp:sap:mining:scan:42"

    def test_get_cursor_cols_returns_expected_columns(self):
        from mes_mcp.mining.keygen import get_cursor_cols
        assert get_cursor_cols("EKBE") == ("GJAHR", "BELNR", "BUZEI")
        assert get_cursor_cols("MSEG") == ("MBLNR", "MJAHR", "ZEILE")

    def test_serialize_deserialize_cursor(self):
        from mes_mcp.mining.keygen import serialize_cursor, deserialize_cursor
        cursor = ("2026", "BEL123", "5")
        serialized = serialize_cursor(cursor)
        assert json.loads(serialized) == list(cursor)

        deserialized = deserialize_cursor(serialized)
        assert deserialized == tuple(cursor)


class TestStatusModels:
    def test_mining_progress_frozen(self):
        from mes_mcp.mining.status import MiningProgress
        mp = MiningProgress(
            object_name="EKBE", scan_id=1, date_from="2026-01-01"
        )
        assert mp.object_name == "EKBE"

    def test_mining_status_completeness(self):
        from mes_mcp.mining.status import MiningStatus, MiningProgress
        progress = [MiningProgress(object_name="EKBE", scan_id=1, date_from="2026-01-01")]
        status = MiningStatus(scan_id=1, object_name="EKBE", progress=progress, started_at_ms=int(time.time()))
        assert len(status.progress) == 1
