"""Tests for the mining service against live Oracle @S4 DB link."""

from __future__ import annotations

import datetime as dt
import logging
import os
import time
from unittest.mock import MagicMock, patch
import unittest

logger = logging.getLogger(__name__)


# ── helpers ────────────────────────────────────────────────────────────────

def _has_live_sap() -> bool:
    """Return True if we have a usable Oracle @S4 session.

    Checks the usual MES_MCP env vars that `sap_oracle._get_sap_session` uses:
      - MES_SAP_DB_HOST, MES_SAP_DB_PORT, MES_SAP_DB_SID (or MES_SAP_DB_SERVICE)
      - MES_SAP_DB_USER / MES_SAP_DB_PASSWORD
    """
    required = ["MES_SAP_DB_HOST", "MES_SAP_DB_PORT"]
    return all(os.environ.get(v) for v in required)


# ── integration tests ─────────────────────────────────────────────────────

class TestEKBEPaginationEventDrivenGate(unittest.TestCase):
    """EKBE pagination now flows through MinerWorker.run_scope, not _mine_object."""

    def test_direct_mine_object_is_blocked(self):
        """The retired _mine_object path must never open a direct SAP/Oracle cursor."""
        from mes_mcp.mining.worker import MinerWorker, MiningActivationBlocked

        worker = MinerWorker()
        with self.assertRaises(MiningActivationBlocked):
            worker.mine_object(object_name="EKBE", days_ago=365)


class TestMSEGPaginationEventDrivenGate(unittest.TestCase):
    """MSEG pagination now flows through MinerWorker.run_scope with UnifiedMcpPageFetcher."""

    def test_unauthorized_fetcher_is_rejected(self):
        """Only UnifiedMcpPageFetcher is accepted as a production page fetcher."""
        from unittest.mock import Mock
        from mes_mcp.mining.worker import MinerWorker, MiningActivationBlocked

        worker = MinerWorker()
        fake_store = Mock()
        with self.assertRaises(MiningActivationBlocked):
            worker.run_scope(
                object_name="MSEG",
                scan_id=1,
                page_fetcher=Mock(),  # wrong type — should be UnifiedMcpPageFetcher
                store=fake_store,
                scope_id="test-scope",
                cursor_columns=("MBLNR", "MJAHR", "ZEILE"),
                page_size=500,
            )


class TestIntegrationMiningWorker:
    """The retired worker API must never open a direct SAP/Oracle connection."""

    def test_worker_mine_object_is_blocked_without_source_access(self):
        from mes_mcp.mining.worker import MinerWorker, MiningActivationBlocked

        mock_oracle = MagicMock()
        worker = MinerWorker(redis_client=MagicMock())
        try:
            worker.mine_object(mock_oracle, object_name="EKBE", days_ago=365)
        except MiningActivationBlocked:
            pass
        else:
            raise AssertionError("legacy direct-source worker must be blocked")
        mock_oracle.cursor.assert_not_called()


# ── unit tests that validate pagination correctness ───────────────────────

class TestPaginationCursorClause:
    def test_cursor_clause_with_values(self):
        from mes_mcp.mining.pagination import _build_cursor_clause
        # _build_cursor_clause receives VALUES (not column names);
        # it produces positional bind-variable placeholders for the caller to pair with cursor_cols.
        clause = _build_cursor_clause(("2026", "BEL123", "5"))
        assert ":c0 > :val0" in clause
        assert ":c1 >= :val1" in clause
        assert ":c2 >= :val2" in clause

    def test_empty_cursor_returns_blank(self):
        from mes_mcp.mining.pagination import _build_cursor_clause
        assert _build_cursor_clause(None) == ""
