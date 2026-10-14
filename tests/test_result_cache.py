"""Tests for ResultCache (SQLite-backed result caching) — deterministic & bounded.

These tests verify single-flight deduplication, TTL eviction, truncation handling,
and cache isolation without depending on persistent user data or flaky timeouts.
"""

from __future__ import annotations

import decimal
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from mes_mcp.connectors.result_cache import _CacheConfig, ResultCache


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def fake_rows(rows: list[dict[str, Any]]) -> callable:
    """Return a compute_fn that yields *rows* and tracks invocation count."""
    call_count = [0]

    def _compute(sql: str, binds: dict[str, Any] | None, limit: int, timeout_ms: int):
        call_count[0] += 1
        return rows

    _compute.call_count = call_count
    return _compute


# ---------------------------------------------------------------------------
# single-flight deduplication (bounded concurrency)
# ---------------------------------------------------------------------------

def test_single_flight_deduplicates_rows_calls() -> None:
    """Concurrent callers with the same key must invoke compute_fn exactly once."""
    cfg = _CacheConfig(db_path=":memory:", default_ttl_seconds=60, matdoc_ttl_seconds=60)
    cache = ResultCache(cfg)

    rows = [{"DUMMY": 1}]
    cfn = fake_rows(rows)

    results: list[tuple[bool, Any]] = []
    barrier = threading.Barrier(4)

    def worker():
        barrier.wait()
        hit, result = cache.get_or_compute(
            sql="SELECT 1;",
            binds=None,
            limit=10,
            timeout_ms=30_000,
            compute_fn=cfn,
        )
        results.append((hit, result))

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert cfn.call_count[0] == 1, f"Expected exactly 1 _rows call, got {cfn.call_count[0]}"

    assert len(results) == 4
    for hit, result in results:
        assert result is not None
        if hit:
            assert "rows" in result or "truncated" in result
        else:
            assert "rows" in result


# ---------------------------------------------------------------------------
# distinct keys compute independently (bounded concurrency)
# ---------------------------------------------------------------------------

def test_distinct_keys_compute_independently() -> None:
    """Different cache keys should each trigger their own compute call."""
    cfg = _CacheConfig(db_path=":memory:", default_ttl_seconds=60, matdoc_ttl_seconds=60)
    cache = ResultCache(cfg)

    cfn1_calls = [0]
    cfn2_calls = [0]

    def cfn1(sql, binds, limit, timeout_ms):
        cfn1_calls[0] += 1
        return [{"key": "A"}]

    def cfn2(sql, binds, limit, timeout_ms):
        cfn2_calls[0] += 1
        return [{"key": "B"}]

    results: list[tuple] = []
    barrier = threading.Barrier(4)

    def worker_a():
        barrier.wait()
        hit, result = cache.get_or_compute("SELECT A;", None, 5, 30_000, cfn1)
        results.append(("A", hit, result))

    def worker_b():
        barrier.wait()
        hit, result = cache.get_or_compute("SELECT B;", None, 5, 30_000, cfn2)
        results.append(("B", hit, result))

    threading.Thread(target=worker_a).start()
    threading.Thread(target=worker_b).start()
    threading.Thread(target=worker_a).start()
    threading.Thread(target=worker_b).start()

    for t in threading.enumerate():
        if t is not threading.current_thread():
            t.join(timeout=10)

    assert cfn1_calls[0] == 1, f"Expected cfn1 to be called once, got {cfn1_calls[0]}"
    assert cfn2_calls[0] == 1, f"Expected cfn2 to be called once, got {cfn2_calls[0]}"


# ---------------------------------------------------------------------------
# truncated rows returned but not persisted to SQLite
# ---------------------------------------------------------------------------

def test_truncated_rows_returned_not_cached(tmp_path: Path) -> None:
    """Truncated results go to all callers but should NOT be stored in SQLite."""
    db_path = str(tmp_path / "cache.db")
    cfg = _CacheConfig(
        db_path=db_path,
        default_ttl_seconds=60,
        max_size_bytes=1024 * 1024,
        matdoc_ttl_seconds=60,
    )
    cache = ResultCache(cfg)

    # compute_fn returns exactly `limit` rows so the truncation flag (len(rows)==limit) is True.
    cfn = fake_rows([{"i": i} for i in range(10)])  # 10 rows == limit below

    # First call: miss + truncated (10 rows with limit=10 → truncated=True).
    hit1, result1 = cache.get_or_compute("SELECT BIG;", None, 10, 30_000, cfn)

    assert not hit1
    assert result1 is not None
    assert result1.get("truncated") is True
    assert len(result1["rows"]) == 10

    # Second call: should be a cache MISS (truncated was NOT persisted).
    cfn.call_count[0] = 0
    hit2, result2 = cache.get_or_compute("SELECT BIG;", None, 10, 30_000, cfn)

    assert not hit2, "Expected miss (truncated should not be cached)"
    assert cfn.call_count[0] == 1, f"compute_fn called again: {cfn.call_count[0]}"


# ---------------------------------------------------------------------------
# exception propagated to waiters and NOT cached
# ---------------------------------------------------------------------------

def test_exception_shared_not_cached() -> None:
    """A compute_fn exception must propagate to all waiters and never be cached."""
    cfg = _CacheConfig(db_path=":memory:", default_ttl_seconds=60, matdoc_ttl_seconds=60)
    cache = ResultCache(cfg)

    cfn_call_count = [0]
    compute_started = threading.Event()
    release_compute = threading.Event()

    class CountingRegistry(dict):
        """Make all concurrent callers register before the failing compute is released."""

        def __init__(self):
            super().__init__()
            self._count_lock = threading.Lock()
            self.lookup_count = 0
            self.all_callers_registered = threading.Event()

        def get(self, key, default=None):
            with self._count_lock:
                self.lookup_count += 1
                if self.lookup_count >= 4:
                    self.all_callers_registered.set()
            return super().get(key, default)

    registry = CountingRegistry()
    cache._single_flight_futures = registry

    def failing_cfn(sql, binds, limit, timeout_ms):
        cfn_call_count[0] += 1
        compute_started.set()
        if not release_compute.wait(timeout=5):
            raise TimeoutError("test did not release failing compute")
        raise RuntimeError("boom")

    results: list[tuple] = []
    barrier = threading.Barrier(4)

    def worker():
        barrier.wait(timeout=5)
        hit, result = cache.get_or_compute(
            "SELECT FAIL;", None, 5, 30_000, failing_cfn
        )
        results.append((hit, result))

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()

    assert compute_started.wait(timeout=2), "winner never started compute"
    assert registry.all_callers_registered.wait(timeout=2), "waiters did not register"
    release_compute.set()

    for t in threads:
        t.join(timeout=10)
        assert not t.is_alive(), "worker thread did not finish"

    # Only the winner calls compute_fn; all registered waiters receive its error.
    assert cfn_call_count[0] == 1, f"Expected 1 compute call, got {cfn_call_count[0]}"
    assert len(results) == 4
    for hit, result in results:
        assert hit is False
        assert isinstance(result, dict)
        assert "error" in result or "cache_status" in result

    # The error was not cached: a later independent call can recover successfully.
    hit, recovered = cache.get_or_compute(
        "SELECT FAIL;", None, 5, 30_000, lambda *args: [{"recovered": True}]
    )
    assert hit is False
    assert recovered["rows"] == [{"recovered": True}]


# ---------------------------------------------------------------------------
# successful write → second call must be a cache HIT (not recomputation)
# ---------------------------------------------------------------------------

def test_no_double_compute_on_write_failure(tmp_path: Path) -> None:
    """When SQLite write succeeds, second call for the same key must be a fast-path hit."""
    db_path = str(tmp_path / "nocache.db")
    cfg = _CacheConfig(
        db_path=db_path,
        default_ttl_seconds=60,
        max_size_bytes=1024 * 1024,
        matdoc_ttl_seconds=60,
    )
    cache = ResultCache(cfg)

    cfn_calls = [0]
    rows = [{"a": 1}]

    def cfn(sql, binds, limit, timeout_ms):
        cfn_calls[0] += 1
        return rows

    hit1, r1 = cache.get_or_compute("SELECT A;", None, 5, 30_000, cfn)
    assert not hit1
    assert cfn_calls[0] == 1

    cfn_calls[0] = 0
    hit2, r2 = cache.get_or_compute("SELECT A;", None, 5, 30_000, cfn)

    assert (hit2 is True or (isinstance(r2, dict) and "rows" in r2)), (
        f"Expected cached rows on second call; got hit={hit2}, result keys: {r2.keys() if isinstance(r2, dict) else type(r2)}"
    )
    assert cfn_calls[0] == 0


def test_sqlite_write_failure_returns_rows_without_recompute() -> None:
    """A failed SQLite insert must not cause the connector to repeat the query."""
    cfg = _CacheConfig(db_path=":memory:", default_ttl_seconds=60, matdoc_ttl_seconds=60)
    cache = ResultCache(cfg)
    assert cache._conn is not None
    cache._conn.execute(
        "CREATE TRIGGER reject_cache_insert BEFORE INSERT ON cache_entry "
        "BEGIN SELECT RAISE(ABORT, 'simulated cache write failure'); END"
    )
    cache._conn.commit()

    calls = [0]
    rows = [{"computed": True}]

    def compute(sql, binds, limit, timeout_ms):
        calls[0] += 1
        return rows

    hit, result = cache.get_or_compute("SELECT WRITE_FAIL", None, 5, 1000, compute)
    assert hit is False
    assert result["rows"] == rows
    assert result["cache_status"] == "miss"
    assert calls[0] == 1


# ---------------------------------------------------------------------------
# TTL eviction
# ---------------------------------------------------------------------------

def test_ttl_eviction(tmp_path: Path) -> None:
    """Entries older than the configured TTL must be evicted on next access."""
    db_path = str(tmp_path / "cache.db")
    cfg = _CacheConfig(
        db_path=db_path,
        default_ttl_seconds=0,  # immediate expiry.
        matdoc_ttl_seconds=60,
    )
    cache = ResultCache(cfg)

    cfn_calls = [0]

    def cfn(sql, binds, limit, timeout_ms):
        cfn_calls[0] += 1
        return [{"x": 1}]

    # First call: miss → compute.
    hit1, r1 = cache.get_or_compute("SELECT T;", None, 5, 30_000, cfn)
    assert not hit1
    assert cfn_calls[0] == 1

    # Wait long enough for TTL=0 to expire (any sleep > 0).
    time.sleep(0.05)

    # Second call: must be another miss + compute.
    cfn_calls[0] = 0
    hit2, r2 = cache.get_or_compute("SELECT T;", None, 5, 30_000, cfn)
    assert not hit2
    assert cfn_calls[0] == 1


# ---------------------------------------------------------------------------
# cache hit path returns metadata
# ---------------------------------------------------------------------------

def test_cache_hit_returns_metadata(tmp_path: Path) -> None:
    """A cache hit must return rows along with TTL and status."""
    db_path = str(tmp_path / "cache.db")
    cfg = _CacheConfig(db_path=db_path, default_ttl_seconds=3600, matdoc_ttl_seconds=60)
    cache = ResultCache(cfg)

    cfn_calls = [0]

    def cfn(sql, binds, limit, timeout_ms):
        cfn_calls[0] += 1
        return [{"n": 42}]

    hit1, r1 = cache.get_or_compute("SELECT HIT;", None, 5, 30_000, cfn)
    assert not hit1
    assert cfn_calls[0] == 1

    cfn_calls[0] = 0
    hit2, r2 = cache.get_or_compute("SELECT HIT;", None, 5, 30_000, cfn)
    assert hit2 is True
    assert "rows" in r2 and r2["rows"] == [{"n": 42}]
    assert r2["cache_status"] == "hit"
    assert cfn_calls[0] == 0


# ---------------------------------------------------------------------------
# close() / persistence
# ---------------------------------------------------------------------------

def test_close_and_reopen(tmp_path: Path) -> None:
    """Data written by one instance must be visible after close + reopen."""
    db_path = str(tmp_path / "cache.db")
    cfg = _CacheConfig(db_path=db_path, default_ttl_seconds=3600, matdoc_ttl_seconds=60)
    cache_a = ResultCache(cfg)

    cfn = fake_rows([{"persisted": True}])
    hit1, r1 = cache_a.get_or_compute("SELECT PERSIST;", None, 5, 30_000, cfn)
    assert not hit1

    cache_a.close()

    cfg2 = _CacheConfig(db_path=db_path, default_ttl_seconds=3600, matdoc_ttl_seconds=60)
    cache_b = ResultCache(cfg2)

    # This is a cache HIT (data was written to disk).
    hit2, r2 = cache_b.get_or_compute("SELECT PERSIST;", None, 5, 30_000, fake_rows([{"recomputed": True}]))
    assert hit2 is True
    assert "rows" in r2
    cache_b.close()


# ---------------------------------------------------------------------------
# unsupported binds bypass via _rows (not get_or_compute directly)
# ---------------------------------------------------------------------------

def test_unsupported_binds_via_rows(tmp_path: Path) -> None:
    """Binds with unsupported types must be caught by cache.get(), not get_or_compute()."""
    db_path = str(tmp_path / "cache.db")
    cfg = _CacheConfig(db_path=db_path, default_ttl_seconds=3600, matdoc_ttl_seconds=60)
    cache = ResultCache(cfg)

    import decimal as dec
    # _has_unsupported_binds detects Decimal as unsupported.
    hit, result = cache.get(sql="SELECT X;", binds={"amount": dec.Decimal("10.5")}, limit=5, timeout_ms=30_000)
    assert hit is False
    assert result == {"cache_status": "bypass:unsupported_binds"}


# ---------------------------------------------------------------------------
# connectionless bypass (no SQLite pool)
# ---------------------------------------------------------------------------

def test_connectionless_bypass() -> None:
    """When _conn is None, compute_fn must run directly without caching."""
    cfg = _CacheConfig(db_path=":memory:", default_ttl_seconds=60, matdoc_ttl_seconds=60)
    cache = ResultCache(cfg)
    cache.close()  # Simulate disabled cache.

    cfn_calls = [0]

    def cfn(sql, binds, limit, timeout_ms):
        cfn_calls[0] += 1
        return [{"raw": True}]

    hit, result = cache.get_or_compute("SELECT RAW;", None, 5, 30_000, cfn)
    assert hit is False
    assert result == [{"raw": True}]
    assert cfn_calls[0] == 1
