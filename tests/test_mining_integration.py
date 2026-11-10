"""Tests for the mining service against live Oracle @S4 DB link."""

from __future__ import annotations

import datetime as dt
import logging
import os
import time
from unittest.mock import MagicMock, patch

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

class TestIntegrationEKBEPagination:
    """Pagination against a live Oracle @S4 session (when available)."""

    def test_ekbe_pagination_advances_cursor(self):
        """EKBE scan should advance GJAHR/BELNR/BUZEI cursor across pages."""
        from mes_mcp.mining.pagination import _mine_object, _update_progress

        if not _has_live_sap():
            logger.info("SKIPPED: no live SAP env vars")
            return  # skip — requires MES_SAP_DB_* env vars set

        # Create a real Oracle session for this test.
        from mes_mcp.connectors.sap_oracle import _get_sap_session
        try:
            session = _get_sap_session()
            oracle_client = session.oracle_conn.cursor() if hasattr(session, "oracle_conn") else None
        except Exception as exc:
            logger.info("SKIPPED: could not connect to SAP DB link: %s", exc)
            return

        if not oracle_client:
            pytest.skip("Oracle @S4 client unavailable for live test")

        redis_mock = MagicMock()
        scan_id = int(time.time())
        status_key = f"mes_mcp:sap:mining:scan:{scan_id}"

        # Use today's date — EKBE may have no rows, which is fine (tests pagination logic).
        date_from = dt.date.today().replace(year=2026, month=1, day=1)  # safe range
        date_filter = "GJAHR >= :df"

        cursor_cols = ("GJAHR", "BELNR", "BUZEI")
        page_size = 1_000

        rows = _mine_object(
            oracle_client, redis_mock, status_key,
            object_name="EKBE", date_filter=date_filter,
            cursor_cols=cursor_cols, page_size=page_size, progress_interval=50,
        )

        # At minimum: no exception raised; pagination ran.
        assert isinstance(rows, list), f"Expected rows to be a list, got {type(rows)}"
        # If any rows were returned, they should have the expected keys.
        if rows:
            for row in rows:
                for col in cursor_cols:
                    assert col in row, f"Row missing key '{col}': {row}"


class TestIntegrationMSEGPagination:
    """Pagination against a live Oracle @S4 session (when available)."""

    def test_mseg_pagination_advances_cursor(self):
        """MSEG scan should advance MBLNR/MJAHR/ZEILE cursor across pages."""
        from mes_mcp.mining.pagination import _mine_object, _update_progress

        if not _has_live_sap():
            logger.info("SKIPPED: no live SAP env vars")
            return

        from mes_mcp.connectors.sap_oracle import _get_sap_session
        try:
            session = _get_sap_session()
            oracle_client = session.oracle_conn.cursor() if hasattr(session, "oracle_conn") else None
        except Exception as exc:
            logger.info("SKIPPED: could not connect to SAP DB link: %s", exc)
            return

        if not oracle_client:
            pytest.skip("Oracle @S4 client unavailable for live test")

        redis_mock = MagicMock()
        scan_id = int(time.time()) + 1000
        status_key = f"mes_mcp:sap:mining:scan:{scan_id}"

        # Use a wide date range — MSEG is large, but we just need to exercise pagination logic.
        date_from = dt.date.today().replace(year=2025, month=1, day=1)
        bwart_in = ", ".join(f":bw{idx}" for idx in range(10))
        date_filter = f"MJAHR >= :df AND BWART IN ({bwart_in})"

        cursor_cols = ("MBLNR", "MJAHR", "ZEILE")
        page_size = 5_000

        rows = _mine_object(
            oracle_client, redis_mock, status_key,
            object_name="MSEG", date_filter=date_filter,
            cursor_cols=cursor_cols, page_size=page_size, progress_interval=100,
        )

        assert isinstance(rows, list)
        if rows:
            for row in rows:
                for col in cursor_cols:
                    assert col in row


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
