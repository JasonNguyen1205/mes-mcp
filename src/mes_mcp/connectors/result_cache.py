"""Safe, hardened local result cache for MES MCP read-only queries.

Stores serialized SELECT results in a SQLite WAL database with:
* Deterministic, type-safe cache key from whitespace-normalised SQL,
  deterministic type-preserving bind serialisation, limit and timeout_ms.
* Unsupported bind-value types (Decimal, datetime, numpy, custom objects)
  bypass the cache entirely -- no raw SQL or bind values are ever stored.
* Aggregate payload cap of ``max_size_bytes`` (256 MiB by default) enforced
  via LRU eviction on last-access; also evicts oldest entries when entry
  count exceeds ``max_rows`` (10 000).
* Per-entry TTL: MATDOC-heavy queries expire after ``matdoc_ttl_seconds``,
  all others after ``default_ttl_seconds``.
* On cache-init / read / write / corruption failures: fail-open (miss).
* Connector-level single-flight keyed by cache key so that concurrent misses
  issue only one underlying ``_rows`` call; all waiters are served from the
  same result once it is fetched and stored.
* Only successful, non-truncated rows are cached.

.. note::
   *total_bytes* bounds **aggregate serialized-result payload** in bytes;
   it does NOT bound SQLite physical file size on disk (WAL/Journal pages,
   index bloat, etc. are not counted).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Any

_logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants / helpers
# ---------------------------------------------------------------------------

_CACHE_DIR_DEFAULT = Path.home() / ".cache" / "mes-mcp"
_DB_FILE_NAME = "readonly_cache.db"

# Types that are safe to serialise for cache-key construction.
_SUPPORTED_BIND_TYPES = (
    type(None), str, int, float, bool,
    bytes, list, dict, tuple,
)


def _normalise_sql(sql: str) -> str:
    """Collapse whitespace sequences in *sql* but preserve string-literal semantics.

    Walks character-by-character inside single-quoted literals (preserving them
    verbatim); outside literals every run of ``\\s+`` is replaced by a single
    space.  Leading/trailing whitespace is stripped afterwards.
    """
    result: list[str] = []
    in_literal: bool = False
    i = 0
    length = len(sql)
    while i < length:
        ch = sql[i]
        if ch == "'" and not in_literal:
            in_literal = True
            result.append(ch)
        elif ch == "'" and in_literal:
            # Check for SQL escape ''
            if i + 1 < length and sql[i + 1] == "'":
                result.append("''")
                i += 2
                continue
            in_literal = False
            result.append(ch)
        elif in_literal:
            result.append(ch)
        else:
            # Outside literal -- collapse whitespace runs to a single space.
            if ch.isspace():
                # Only emit the space if we didn't just emit one.
                if not result or result[-1] != " ":
                    result.append(" ")
            else:
                result.append(ch)
        i += 1
    return "".join(result).strip()


def _deterministic_bind_value(val: Any) -> Any:
    """Return a JSON-serialisable representation preserving type semantics."""
    if val is None:
        return {"__type": "NoneType", "__value": None}
    typ = type(val)
    if typ is str:
        return {"__type": "str", "__value": val}
    if typ is int:
        return {"__type": "int", "__value": val}
    if typ is float:
        return {"__type": "float", "__value": val}
    if typ is bool:
        # bool must be checked *before* int (bool is subclass of int)
        return {"__type": "bool", "__value": val}
    if typ is bytes:
        return {"__type": "bytes", "__value": val.hex()}
    if isinstance(val, list):
        return {"__type": "list", "__value": [_deterministic_bind_value(v) for v in val]}
    if isinstance(val, tuple):
        return {"__type": "tuple", "__value": [_deterministic_bind_value(v) for v in val]}
    if isinstance(val, dict):
        return {"__type": "dict", "__value": {k: _deterministic_bind_value(v) for k, v in val.items()}}
    # Anything else is unsupported
    raise ValueError("unsupported bind type")


def _has_unsupported_binds(binds: dict[str, Any] | None) -> bool:
    """Return True if *binds* contains any value whose type we refuse to cache."""
    if not binds:
        return False
    for val in binds.values():
        if not isinstance(val, _SUPPORTED_BIND_TYPES):
            return True
        # Also reject nested unsupported types in lists/dicts/tuples
        if isinstance(val, (list, tuple)):
            for item in val:
                if not isinstance(item, _SUPPORTED_BIND_TYPES):
                    return True
        elif isinstance(val, dict):
            for v in val.values():
                if not isinstance(v, _SUPPORTED_BIND_TYPES):
                    return True
    return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True, slots=True)
class _CacheConfig:
    """Cache tuning knobs -- configurable-in-code only."""
    db_path: Path = dataclasses.field(default_factory=lambda: _CACHE_DIR_DEFAULT / _DB_FILE_NAME)
    max_size_bytes: int = 256 * 1024 * 1024   # 256 MiB of aggregate result payload
    max_rows: int = 10_000
    matdoc_ttl_seconds: int = 300              # MATDOC-heavy queries
    default_ttl_seconds: int = 60


def make_cache_key(sql: str, binds: dict[str, Any] | None, limit: int, timeout_ms: int) -> str:
    """Deterministic SHA-256 hex digest identifying the query identity.

    * Whitespace-normalises SQL (preserving single-quoted literal contents).
    * Serialises bind values type-safely (rejects unsupported types silently -- caller must check first).
    * Includes limit and timeout_ms in the key so different callers never collide.
    """
    norm_sql = _normalise_sql(sql)
    try:
        norm_binds = json.dumps(
            {k: _deterministic_bind_value(v) for k, v in (binds or {}).items()},
            sort_keys=True, ensure_ascii=True, separators=(",", ":"),
        )
    except ValueError:
        # Unsupported bind type reached here despite best-effort check -- use a distinct sentinel key.
        norm_binds = "UNSUPPORTED"
    payload = f"{norm_sql}|{norm_binds}|L:{limit}|T:{timeout_ms}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# ResultCache
# ---------------------------------------------------------------------------

class ResultCache:
    """SQLite-backed, LRU, TTL-aware local result cache with single-flight dedup."""

    def __init__(self, config: _CacheConfig | None = None) -> None:
        self._cfg: _CacheConfig = config or _CacheConfig()
        self._db_path: Path = Path(self._cfg.db_path)
        self._lock: threading.Lock = threading.Lock()
        self._write_lock: threading.Lock = threading.Lock()
        self._closed: bool = False

        # Per-instance single-flight registry.
        self._single_flight_futures: dict[str, Future] = {}

        # Ensure directory with 0700, file with 0600.
        try:
            parent = self._db_path.parent
            parent.mkdir(parents=True, exist_ok=True)
            os.chmod(str(parent), 0o700)
        except OSError as exc:
            _logger.warning("Cache dir init failed (%s); bypass", type(exc).__name__)
            self._conn: sqlite3.Connection | None = None
            return

        try:
            self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=2000")
            # We do NOT store raw sql / binds in the DB -- only their hash.
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS cache_entry ("
                "key TEXT PRIMARY KEY, key_hash TEXT, limit_val INTEGER,"
                "timeout_ms INTEGER, rows_b64 BLOB, truncated INTEGER,"
                "total_bytes INTEGER, created_at REAL, last_access REAL,"
                "is_matdoc INTEGER)"
            )
            self._conn.commit()
            # Ensure file-level permissions (SQLite may have created it with 0644).
            try:
                os.chmod(str(self._db_path), 0o600)
            except OSError:
                pass
        except Exception as exc:
            _logger.warning("Cache init failed (%s); bypass", type(exc).__name__)
            self._conn = None

    # --- public interface ------------------------------------------------

    def get(
        self, sql: str, binds: dict[str, Any] | None, limit: int, timeout_ms: int
    ):
        """Return ``(hit, entry)``.  ``entry`` contains ``rows`` and ``truncated``."""
        if self._conn is None:
            return False, None

        # Check for unsupported binds -- bypass immediately.
        if _has_unsupported_binds(binds):
            return False, {"cache_status": "bypass:unsupported_binds"}

        key = make_cache_key(sql, binds, limit, timeout_ms)
        try:
            row = self._conn.execute(
                "SELECT rows_b64, truncated, created_at, last_access, is_matdoc "
                "FROM cache_entry WHERE key = ?", (key,)
            ).fetchone()
        except Exception:
            return False, None

        if row is None:
            return False, None

        data_blob, truncated, created_at, last_access, is_matdoc = row

        # Reject truncated / incomplete results on read — caller must recompute.
        if truncated:
            return False, None

        # Update last_access on every successful read (LRU tracking).
        try:
            self._conn.execute(
                "UPDATE cache_entry SET last_access = ? WHERE key = ?",
                (time.time(), key),
            )
            self._conn.commit()
        except Exception:
            pass  # best-effort; TTL will still work via created_at fallback.

        ttl = self._cfg.matdoc_ttl_seconds if is_matdoc else self._cfg.default_ttl_seconds
        if time.time() - created_at > ttl:
            try:
                self._conn.execute("DELETE FROM cache_entry WHERE key = ?", (key,))
                self._conn.commit()
            except Exception:
                pass
            return False, None

        try:
            data = json.loads(data_blob) if isinstance(data_blob, (bytes, bytearray)) else data_blob
        except Exception:
            return False, None

        meta = {
            "rows": data,
            "truncated": bool(truncated),
            "cache_status": "hit",
            "cache_ttl_seconds": ttl,
        }
        return True, meta

    def put(
        self,
        sql: str,
        binds: dict[str, Any] | None,
        limit: int,
        timeout_ms: int,
        rows: list[dict[str, Any]],
        truncated: bool,
    ):
        """Store *rows* and return ``(ok, summary)``.

        Returns:
            * ``(True, summary)`` on success -- ``summary`` contains the bytes stored.
            * ``(False, reason)`` on bypass / error (bypass reasons prefixed with ``bypass:``).
            * *Waiter signal*: when another caller is the single-flight winner, returns
              ``("wait", future)`` so the caller can use the Future for coordination.
        """
        if self._conn is None:
            return False, "bypass:disabled"

        # Reject truncated results -- do not cache incomplete data.
        if truncated:
            return False, "hit:bypass:truncated_result"

        # Detect unsupported binds -- do not store raw data.
        if _has_unsupported_binds(binds):
            return False, "hit:bypass:unsupported_binds"

        key = make_cache_key(sql, binds, limit, timeout_ms)
        total_bytes = len(json.dumps(rows, ensure_ascii=True).encode("utf-8"))

        # --- single-flight coordination (atomic w.r.t. eviction & insert) ---
        with self._lock:
            # Maybe another caller already inserted between our get-miss and now.
            existing = self._conn.execute(
                "SELECT key FROM cache_entry WHERE key = ?", (key,)
            ).fetchone()
            if existing is not None:
                return True, "hit:existing;0B"

            # Single-flight: check for a pending future for this key.
            future = self._single_flight_futures.get(key)
            if future is not None:
                # This caller will block on the already-pending _rows call.
                return ("wait", future)  # type: ignore[return-value]

            # We are the winner -- register a future for waiters, then continue to insert below.
            fut = Future()
            self._single_flight_futures[key] = fut

        # --- outside lock: compute payload and evict ----------------------------------
        try:
            serialized = json.dumps(rows, ensure_ascii=True).encode("utf-8")
        except (TypeError, ValueError) as exc:
            return False, f"bypass:serialise_error_{type(exc).__name__}"

        # Evict *before* insert to keep aggregate within bounds.
        evicted = 0
        try:
            evicted += self._clean_expired_by_ttl(self._conn)
            evicted += self._evict_if_needed(self._conn, total_bytes)
        except Exception:
            pass  # best-effort

        is_matdoc = 1 if "MATDOC" in sql.upper() else 0

        # Serialise writes on shared connection to prevent SQLITE_BUSY conflicts.
        store_ok = False
        _store_exc: BaseException | None = None
        with self._write_lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self._conn.execute(
                    "INSERT INTO cache_entry "
                    "(key, key_hash, limit_val, timeout_ms, rows_b64, truncated,"
                    " total_bytes, created_at, last_access, is_matdoc) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        key,
                        hashlib.sha256(key.encode()).hexdigest(),
                        limit, timeout_ms, serialized, 1 if truncated else 0,
                        total_bytes, time.time(), time.time(), is_matdoc,
                    ),
                )
                self._conn.commit()
                store_ok = True
            except Exception as _exc:
                _store_exc = _exc

        if not store_ok:
            with self._lock:
                fut = self._single_flight_futures.pop(key, None)
            if fut is not None and not fut.done():
                fut.set_exception(_store_exc or RuntimeError("unknown store error"))
            return False, f"bypass:store_error_{_store_exc.__class__.__name__}" if _store_exc else "bypass:store_error_UnknownError"

        # Resolve any waiting futures.
        with self._lock:
            fut = self._single_flight_futures.pop(key, None)
        if fut is not None and not fut.done():
            fut.set_result(serialized)

        return True, f"hit:new_entry;{total_bytes}B"

    def get_or_compute(
        self,
        sql: str,
        binds: dict[str, Any] | None,
        limit: int,
        timeout_ms: int,
        compute_fn: callable,
    ) -> tuple[bool, dict[str, Any]]:
        """Return cached rows or compute once for concurrent misses of the same key.

        In-flight futures are coordination only; SQLite remains the sole cache.
        Complete rows are persisted before waiters are released. Truncated rows and
        errors are shared with current waiters but are never persisted.
        """
        if _has_unsupported_binds(binds):
            return False, {"cache_status": "bypass:unsupported_binds"}

        key = make_cache_key(sql, binds, limit, timeout_ms)
        with self._lock:
            hit, cached = self.get(sql, binds, limit, timeout_ms)
            if hit:
                return True, cached

            future = self._single_flight_futures.get(key)
            if future is None:
                future = Future()
                self._single_flight_futures[key] = future
                is_winner = True
            else:
                is_winner = False

        if not is_winner:
            try:
                # Preserve the normal five-second margin; long SAP @S4 calls
                # receive a larger handoff margin after their explicit DB timeout.
                wait_margin_seconds = 30 if timeout_ms > 60_000 else 5
                outcome = future.result(
                    timeout=max(timeout_ms / 1000 + wait_margin_seconds, 5)
                )
            except Exception as exc:
                return False, {"error": str(exc), "cache_status": "miss_error", "compute_error": True}
            return False, outcome

        try:
            rows = compute_fn(sql, binds, limit, timeout_ms)
            truncated = limit > 0 and len(rows) >= limit
            # Preserve the legacy raw-row contract when SQLite is unavailable;
            # the connector recognizes this shape and must not execute _rows again.
            outcome: Any = rows if self._conn is None else {
                "rows": rows,
                "truncated": truncated,
                "cache_status": "miss_truncated" if truncated else "miss",
            }

            # Persist only complete results. Any cache write failure is fail-open:
            # the successful query result is still returned and shared with waiters.
            ttl = self._cfg.matdoc_ttl_seconds if "MATDOC" in sql.upper() else self._cfg.default_ttl_seconds
            if not truncated and self._conn is not None and ttl > 0:
                try:
                    serialized = json.dumps(rows, ensure_ascii=True).encode("utf-8")
                    if len(serialized) <= self._cfg.max_size_bytes:
                        with self._lock:
                            with self._write_lock:
                                self._clean_expired_by_ttl(self._conn)
                                self._evict_if_needed(self._conn, len(serialized))
                                is_matdoc = int("MATDOC" in sql.upper())
                                self._conn.execute("BEGIN IMMEDIATE")
                                self._conn.execute(
                                    "INSERT OR REPLACE INTO cache_entry "
                                    "(key, key_hash, limit_val, timeout_ms, rows_b64, truncated, "
                                    "total_bytes, created_at, last_access, is_matdoc) "
                                    "VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?)",
                                    (
                                        key,
                                        hashlib.sha256(key.encode()).hexdigest(),
                                        limit,
                                        timeout_ms,
                                        serialized,
                                        len(serialized),
                                        time.time(),
                                        time.time(),
                                        is_matdoc,
                                    ),
                                )
                                self._conn.commit()
                except Exception as exc:
                    try:
                        if self._conn is not None:
                            self._conn.rollback()
                    except Exception:
                        pass
                    _logger.debug("Cache write failed open (%s)", type(exc).__name__)
        except Exception as exc:
            outcome = {
                "error": str(exc),
                "cache_status": "miss_error",
                "compute_error": True,
            }

        # Publish and remove atomically. Existing waiters hold their Future ref;
        # new callers either see the committed SQLite entry or become a new winner.
        with self._lock:
            if self._single_flight_futures.get(key) is future:
                future.set_result(outcome)
                del self._single_flight_futures[key]

        return False, outcome

    def close(self) -> None:
        if self._conn is not None:
            conn, self._conn = self._conn, None
            try:
                conn.close()
            except Exception:
                pass
            self._closed = True

    # --- internal helpers ---------------------------------------------------

    def _clean_expired_by_ttl(self, conn: sqlite3.Connection) -> int:
        """Remove entries past their TTL. Returns count of removed rows."""
        matdoc_ttl = self._cfg.matdoc_ttl_seconds
        default_ttl = self._cfg.default_ttl_seconds
        cutoff = time.time()
        try:
            removed = 0
            # MATDOC entries expire faster; we check them first.
            rows_mat = conn.execute(
                "SELECT key FROM cache_entry WHERE is_matdoc = 1 AND (? - created_at) > ?",
                (cutoff, matdoc_ttl),
            ).fetchall()
            if rows_mat:
                keys = [r[0] for r in rows_mat]
                ph = ",".join("?" for _ in keys)
                conn.execute(f"DELETE FROM cache_entry WHERE key IN ({ph})", keys)
                removed += len(rows_mat)

            # Non-MATDOC entries.
            rows_other = conn.execute(
                "SELECT key FROM cache_entry WHERE is_matdoc <> 1 AND (? - created_at) > ?",
                (cutoff, default_ttl),
            ).fetchall()
            if rows_other:
                keys = [r[0] for r in rows_other]
                ph = ",".join("?" for _ in keys)
                conn.execute(f"DELETE FROM cache_entry WHERE key IN ({ph})", keys)
                removed += len(rows_other)

            if removed:
                conn.commit()
            return removed
        except Exception:
            return 0

    def _evict_if_needed(self, conn: sqlite3.Connection, payload_bytes: int) -> int:
        """Evict entries until both *max_rows* and *max_size_bytes* are respected."""
        evicted = 0
        while True:
            try:
                cnt = conn.execute("SELECT COUNT(*) FROM cache_entry").fetchone()[0]
            except Exception:
                return evicted

            # Check aggregate payload bound (includes new entry).
            try:
                agg = conn.execute("SELECT COALESCE(SUM(total_bytes),0) FROM cache_entry").fetchone()[0]
            except Exception:
                return evicted

            need_count_evict = cnt + 1 > self._cfg.max_rows
            need_size_evict = agg + payload_bytes > self._cfg.max_size_bytes

            if not need_count_evict and not need_size_evict:
                break  # both constraints satisfied -- no eviction needed.

            # LRU victim: smallest last_access (least recently used).
            victim = conn.execute(
                "SELECT key FROM cache_entry ORDER BY last_access ASC LIMIT 1"
            ).fetchone()
            if victim is None:
                break  # nothing left to evict.
            vkey = victim[0]
            try:
                conn.execute("DELETE FROM cache_entry WHERE key = ?", (vkey,))
                conn.commit()
                evicted += 1
            except Exception:
                break
        return evicted


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_cache_instance: ResultCache | None = None
_cache_init_lock = threading.Lock()


def _get_cache() -> ResultCache:
    """Return the module-level singleton (creates on first call)."""
    global _cache_instance
    if _cache_instance is not None and not _cache_instance._closed:
        return _cache_instance
    with _cache_init_lock:
        if _cache_instance is None or _cache_instance._closed:
            _cfg = _CacheConfig()
            _cache_instance = ResultCache(_cfg)
        return _cache_instance
