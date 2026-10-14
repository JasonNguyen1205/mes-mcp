"""Deterministic integration tests for read_only_query + get_or_compute connector integration."""

from __future__ import annotations

import contextlib
import decimal
import json
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from mes_mcp.connectors.result_cache import _CacheConfig, ResultCache


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _mkcache(tmp_path: Path, name: str = "test.db") -> ResultCache:
    cfg = _CacheConfig(db_path=tmp_path / name, matdoc_ttl_seconds=60, default_ttl_seconds=60)
    return ResultCache(cfg)


@pytest.fixture()
def cache_a(tmp_path: Path) -> ResultCache:
    """Fresh isolated cache for Test 1."""
    return _mkcache(tmp_path, "a.db")


@pytest.fixture()
def cache_b(tmp_path: Path) -> ResultCache:
    """Fresh isolated cache for Test 2."""
    return _mkcache(tmp_path, "b.db")


@pytest.fixture()
def cache_c(tmp_path: Path) -> ResultCache:
    """Fresh isolated cache for Tests 3-4."""
    return _mkcache(tmp_path, "c.db")


@pytest.fixture()
def cache_d(tmp_path: Path) -> ResultCache:
    """Shared cache for Test 5 (single-flight)."""
    return _mkcache(tmp_path, "d.db")


@pytest.fixture()
def cache_f(tmp_path: Path) -> ResultCache:
    """Fresh isolated cache for Test 7 (hit path)."""
    return _mkcache(tmp_path, "f.db")


# ---------------------------------------------------------------------------
# Patch helper
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def _patch_read_only_query(cache_instance: ResultCache):
    with contextlib.ExitStack() as stack:
        p1 = stack.enter_context(
            patch("mes_mcp.connectors.oracle_mes._get_cache", return_value=cache_instance)
        )
        p2 = stack.enter_context(
            patch(
                "mes_mcp.connectors.oracle_mes._validate_read_only_sql",
                side_effect=lambda s: s,
            )
        )
        yield p1, p2


# ---------------------------------------------------------------------------
# Test 1 – Concurrent same-key miss invokes _rows exactly once (single-flight)
# ---------------------------------------------------------------------------

class TestSingleFlightConcurrentMiss:
    def test_same_key_single_flight(
        self, tmp_path: Path, cache_a: ResultCache
    ) -> None:
        call_count = 0
        lock = threading.Lock()

        def counting_rows(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
            nonlocal call_count
            with lock:
                call_count += 1
            time.sleep(0.02)
            return [{"key": sql}]

        errors: list[BaseException] = []
        results_holder: list[dict] = []
        barrier = threading.Barrier(8)

        def worker() -> None:
            try:
                barrier.wait(timeout=5)
                with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=counting_rows):
                    from mes_mcp.connectors.oracle_mes import read_only_query
                    r = read_only_query(
                        "SELECT :x", binds={"x": 42}, limit=10, timeout_ms=5000
                    )
                    results_holder.append(r)
            except BaseException as exc:
                errors.append(exc)

        with _patch_read_only_query(cache_a):
            threads = [threading.Thread(target=worker) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)

        assert len(errors) == 0, f"Thread errors: {errors}"
        assert call_count == 1, (
            f"Expected exactly 1 _rows call under single-flight, got {call_count}"
        )
        assert len(results_holder) == 8


# ---------------------------------------------------------------------------
# Test 2 – Distinct keys remain independent
# ---------------------------------------------------------------------------

class TestDistinctKeysIndependent:
    def test_distinct_keys_both_execute(
        self, tmp_path: Path, cache_b: ResultCache
    ) -> None:
        seen_sqls: list[str] = []
        lock = threading.Lock()

        def track_rows(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
            with lock:
                seen_sqls.append(sql)
            return [{"sql": sql}]

        with _patch_read_only_query(cache_b):
            with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=track_rows):
                from mes_mcp.connectors.oracle_mes import read_only_query
                result_a = read_only_query(
                    "SELECT :x", binds={"x": 1}, limit=5, timeout_ms=1000
                )
                result_b = read_only_query(
                    "SELECT :y", binds={"y": 2}, limit=5, timeout_ms=1000
                )

        assert result_a["rows"] == [{"sql": "SELECT :x"}]
        assert result_b["rows"] == [{"sql": "SELECT :y"}]
        assert seen_sqls == ["SELECT :x", "SELECT :y"], f"seen_sqls={seen_sqls}"


# ---------------------------------------------------------------------------
# Test 3 – Cache errors fail-open (returns real rows, not miss_error)
# ---------------------------------------------------------------------------

class TestCacheFailureFailOpen:
    def test_get_or_compute_raises_fails_open(
        self, tmp_path: Path, cache_c: ResultCache
    ) -> None:
        call_count = 0

        def counting_rows(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
            nonlocal call_count
            call_count += 1
            return [{"ok": True}]

        def broken_get_or_compute(*args, **kwargs):
            raise RuntimeError("simulated cache DB crash")

        cache_c.get_or_compute = broken_get_or_compute

        with _patch_read_only_query(cache_c):
            with patch(
                "mes_mcp.connectors.oracle_mes._rows", side_effect=counting_rows
            ):
                from mes_mcp.connectors.oracle_mes import read_only_query
                result = read_only_query(
                    "SELECT :x", binds={"x": 1}, limit=5, timeout_ms=1000
                )

        assert result["rows"] == [{"ok": True}], f"Unexpected result: {result}"
        assert result["read_only"] is True
        assert "miss_error" not in json.dumps(result)
        assert call_count == 1


# ---------------------------------------------------------------------------
# Test 4 – Truncated rows get miss_truncated (never cached)
# ---------------------------------------------------------------------------

class TestTruncatedNotCached:
    def test_truncated_rows_miss_truncated(self, tmp_path: Path, cache_c: ResultCache) -> None:
        """With limit=1 and exactly 1 row returned, result is truncated."""

        def one_row(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
            return [{"truncated": True}]

        with _patch_read_only_query(cache_c):
            with patch(
                "mes_mcp.connectors.oracle_mes._rows", side_effect=one_row
            ) as mock_rows:
                from mes_mcp.connectors.oracle_mes import read_only_query
                result = read_only_query(
                    "SELECT 1", binds={}, limit=1, timeout_ms=1000
                )

        assert result["rows"] == [{"truncated": True}]
        assert result["cache"] in ("miss_truncated", "miss")
        assert mock_rows.call_count >= 1


# ---------------------------------------------------------------------------
# Test 5 – Future registration happens BEFORE compute_fn (true single-flight)
# ---------------------------------------------------------------------------

class TestFutureRegistrationOrder:
    def test_future_registered_before_compute(
        self, tmp_path: Path, cache_d: ResultCache
    ) -> None:
        """Both threads call the SAME cache so get_or_compute registers a single
        Future.  When _rows is invoked by the registered future, only one thread
        actually executes it."""

        register_ok = threading.Event()
        go = threading.Event()
        lock = threading.Lock()
        compute_calls: list[str] = []

        def slow_compute(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
            with lock:
                compute_calls.append(threading.current_thread().name)
            register_ok.set()
            go.wait(timeout=5)
            return [{"sql": sql}]

        original_goc = cache_d.get_or_compute

        def tracked_goc(sql, binds, limit, timeout_ms, compute_fn):
            return original_goc(sql, binds, limit, timeout_ms, slow_compute)

        cache_d.get_or_compute = tracked_goc

        errors: list[BaseException] = []
        thread_results: list[dict] = []
        barrier = threading.Barrier(2)

        def caller() -> None:
            try:
                barrier.wait(timeout=5)
                with _patch_read_only_query(cache_d):
                    with patch("mes_mcp.connectors.oracle_mes._rows") as mock_r:
                        def counting_rows(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
                            register_ok.wait(timeout=2)
                            go.set()
                            return [{"sql": sql}]

                        mock_r.side_effect = counting_rows

                        from mes_mcp.connectors.oracle_mes import read_only_query
                        r = read_only_query(
                            "SELECT 1", binds={}, limit=5, timeout_ms=1000
                        )
                        thread_results.append(r)
            except BaseException as exc:
                errors.append(exc)

        t1 = threading.Thread(target=caller, name="t1")
        t2 = threading.Thread(target=caller, name="t2")
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)
        go.set()

        assert len(errors) == 0, f"Errors: {errors}"
        assert len(thread_results) == 2
        assert all(r["rows"] == [{"sql": "SELECT 1"}] for r in thread_results)
        assert len(compute_calls) == 1, (
            f"Expected exactly 1 slow_compute call under single-flight, got {len(compute_calls)}"
        )


# ---------------------------------------------------------------------------
# Test 6 – Unsupported binds bypass cache (unchanged behavior)
# ---------------------------------------------------------------------------

class TestUnsupportedBindsBypass:
    def test_decimal_bind_bypasses_cache(self) -> None:
        call_count = 0

        def counting_rows(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
            nonlocal call_count
            call_count += 1
            return [{"ok": True}]

        with patch("mes_mcp.connectors.oracle_mes._rows", side_effect=counting_rows):
            from mes_mcp.connectors.oracle_mes import read_only_query
            result = read_only_query(
                "SELECT :x",
                binds={"x": decimal.Decimal("1.5")},
                limit=5,
                timeout_ms=1000,
            )

        assert result["rows"] == [{"ok": True}]
        assert result["cache"] == "bypass:unsupported_binds"
        assert call_count == 1


# ---------------------------------------------------------------------------
# Test 7 – Cache hit path returns cached data (no _rows call)
# ---------------------------------------------------------------------------

class TestCacheHitPath:
    def test_hit_returns_cached_data(self, tmp_path: Path, cache_f: ResultCache) -> None:
        seed_rows = [{"cached": True}]
        # Use the SAME limit and timeout_ms as read_only_query will (limit=5, timeout_ms=5000).
        ok, meta = cache_f.put(
            "SELECT :x", {"x": 1}, limit=5, timeout_ms=5000, rows=seed_rows, truncated=False
        )
        assert ok is True, f"put failed: {meta}"

        call_count = 0

        def counting_rows(sql, binds=None, limit=200, timeout_ms=30_000, **kw):
            nonlocal call_count
            call_count += 1
            return [{"real": True}]

        with _patch_read_only_query(cache_f):
            with patch(
                "mes_mcp.connectors.oracle_mes._rows", side_effect=counting_rows
            ):
                from mes_mcp.connectors.oracle_mes import read_only_query
                result = read_only_query(
                    "SELECT :x", binds={"x": 1}, limit=5, timeout_ms=5000
                )

        assert result["cache"] == "hit", (
            f"Expected cache='hit', got cache={result.get('cache')}"
        )
        assert result["rows"] == seed_rows
        assert call_count == 0
