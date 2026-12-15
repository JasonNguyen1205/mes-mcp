"""Production-safe adapters for Material Readiness keyset research.

This module never opens a database connection to MES/SAP. The supplied
``tool_call`` must invoke the unified MES MCP tool ``oracle_mes_read_only_query``.
A query builder is specific to one schema-verified research scope and must return
SQL with bound predicates and deterministic ORDER BY matching the cursor keys.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from collections.abc import Callable, Mapping, Sequence
from functools import cmp_to_key
from pathlib import Path
from typing import Any

from .pagination import KeysetCheckpoint, PaginationContractError
from .query_timeout import DEFAULT_QUERY_TIMEOUT_MS, MAX_SAP_DB_LINK_TIMEOUT_MS

TOOL_NAME = "oracle_mes_read_only_query"
MAX_PAGE_SIZE = 1000

QueryBuilder = Callable[[tuple[Any, ...] | None, int], tuple[str, Mapping[str, Any] | None]]
ToolCaller = Callable[[str, Mapping[str, Any]], Any]


def make_scope_id(
    *, source: str, query_template: str, base_binds: Mapping[str, Any], cursor_columns: Sequence[str], schema_evidence_id: str, cursor_directions: Sequence[str] | None = None
) -> str:
    """Hash the exact source/query/filter/cursor contract, excluding secrets from filenames/logs."""
    if not isinstance(schema_evidence_id, str) or not schema_evidence_id.strip():
        raise ValueError("schema_evidence_id must identify the verified metadata evidence")
    payload = {
        "source": source.strip().upper(),
        "query_template": query_template.strip(),
        "base_binds": base_binds,
        "cursor_columns": list(cursor_columns),
        "cursor_directions": [str(item).upper() for item in (cursor_directions or ("ASC",) * len(cursor_columns))],
        "schema_evidence_id": schema_evidence_id.strip(),
        "contract_version": 1,
    }
    try:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("scope inputs must be JSON serializable") from exc
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _decode_tool_result(value: Any) -> Mapping[str, Any]:
    """Normalize a direct dict or MCP text-content result without guessing success."""
    if isinstance(value, Mapping):
        return value
    content = getattr(value, "content", None)
    if isinstance(content, list):
        for item in content:
            text = getattr(item, "text", None)
            if isinstance(text, str):
                try:
                    decoded = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if isinstance(decoded, Mapping):
                    return decoded
    raise PaginationContractError("unified MCP tool returned no decodable structured result")


from .mining.local_cline_dispatch import AuthenticatedLocalClineBridgeCaller as LocalUnifiedMcpToolCaller  # noqa: E402,F401


class UnifiedMcpPageFetcher:
    """Query-specific bounded page fetcher calling only the unified MCP query tool."""

    def __init__(
        self,
        tool_call: ToolCaller,
        query_builder: QueryBuilder,
        *,
        page_size: int,
        cursor_columns: Sequence[str],
        verified_columns: Sequence[str],
        schema_evidence_id: str,
        cursor_directions: Sequence[str] | None = None,
        cursor_predicate_expressions: Sequence[str] | None = None,
        timeout_ms: int = DEFAULT_QUERY_TIMEOUT_MS,
    ) -> None:
        if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= MAX_PAGE_SIZE:
            raise ValueError(f"page_size must be in [1, {MAX_PAGE_SIZE}]")
        if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or not 5000 <= timeout_ms <= MAX_SAP_DB_LINK_TIMEOUT_MS:
            raise ValueError(
                f"timeout_ms must be in [5000, {MAX_SAP_DB_LINK_TIMEOUT_MS}]"
            )
        normalized_cursor = tuple(str(column).upper() for column in cursor_columns)
        normalized_verified = {str(column).upper() for column in verified_columns}
        if not normalized_cursor or len(set(normalized_cursor)) != len(normalized_cursor):
            raise ValueError("cursor_columns must be non-empty and unique")
        if any(column not in normalized_verified for column in normalized_cursor):
            raise ValueError("every cursor column must be present in verified schema evidence")
        if not isinstance(schema_evidence_id, str) or not schema_evidence_id.strip():
            raise ValueError("schema_evidence_id must identify the verified metadata evidence")
        self._tool_call = tool_call
        self._query_builder = query_builder
        self._page_size = page_size
        self._timeout_ms = timeout_ms
        directions = tuple(str(item).upper() for item in (cursor_directions or ("ASC",) * len(normalized_cursor)))
        if len(directions) != len(normalized_cursor) or any(item not in {"ASC", "DESC"} for item in directions):
            raise ValueError("cursor_directions must match cursor_columns and contain ASC/DESC")
        expressions = tuple(cursor_predicate_expressions or normalized_cursor)
        if len(expressions) != len(normalized_cursor) or any(not str(item).strip() for item in expressions):
            raise ValueError("cursor_predicate_expressions must match cursor_columns")
        self._cursor_columns = normalized_cursor
        self._cursor_directions = directions
        self._cursor_predicate_expressions = expressions
        self._schema_evidence_id = schema_evidence_id.strip()

    def __call__(self, after_values: tuple[Any, ...] | None, requested_page_size: int) -> Mapping[str, Any]:
        if requested_page_size != self._page_size:
            raise PaginationContractError("coordinator page_size differs from configured fetcher page_size")
        sql, binds = self._query_builder(after_values, self._page_size)
        if not isinstance(sql, str) or not sql.strip():
            raise PaginationContractError("query builder must return non-empty SQL")
        source_pattern = re.compile(
            r"\b(?:FROM|JOIN)\s+"
            r"((?:\"?[A-Z][A-Z0-9_$#]*\"?\s*\.\s*)?\"?[A-Z][A-Z0-9_$#]*\"?)"
            r"(?:\s*@\s*\"?[A-Z][A-Z0-9_$#]*\"?)?",
            re.IGNORECASE,
        )
        for source_match in source_pattern.finditer(sql):
            source_name = source_match.group(1).replace('"', '').replace(' ', '').upper()
            object_name = source_name.rsplit('.', 1)[-1]
            if "IFS" in object_name:
                raise PaginationContractError("query references a prohibited IFS-named source object")
        if not isinstance(binds, Mapping) or not binds:
            raise PaginationContractError("Material Readiness pages require explicit bind variables")
        bind_tokens = {name.upper() for name in re.findall(r"(?<!:):([A-Za-z][A-Za-z0-9_]*)", sql)}
        bind_names = {str(name).upper() for name in binds}
        if bind_names != bind_tokens:
            raise PaginationContractError("SQL named bind placeholders must exactly match supplied bind variables")
        order_match = re.search(r"\bORDER\s+BY\b(.*?)(?:;\s*)?$", sql, re.IGNORECASE | re.DOTALL)
        if order_match is None:
            raise PaginationContractError("query must have deterministic ORDER BY matching verified cursor columns")
        order_clause = order_match.group(1).upper()
        positions = [order_clause.find(column) for column in self._cursor_columns]
        if any(position < 0 for position in positions) or positions != sorted(positions):
            raise PaginationContractError("ORDER BY must include cursor columns in the same order as the checkpoint")
        for column, direction in zip(self._cursor_columns, self._cursor_directions, strict=True):
            direction_match = re.search(rf"\b{re.escape(column)}\b\s+(ASC|DESC)\b", order_clause)
            actual_direction = direction_match.group(1) if direction_match else "ASC"
            if actual_direction != direction:
                raise PaginationContractError(f"ORDER BY direction for {column} does not match the checkpoint")
        if after_values is not None:
            if len(after_values) != len(self._cursor_columns):
                raise PaginationContractError("cursor values do not match verified cursor columns")
            if not all(value in binds.values() for value in after_values):
                raise PaginationContractError("keyset cursor values must be supplied through bound variables")
            for column, direction, expression in zip(
                self._cursor_columns, self._cursor_directions, self._cursor_predicate_expressions, strict=True
            ):
                operator = ">" if direction == "ASC" else "<"
                predicate = rf"{re.escape(expression)}\s*{re.escape(operator)}\s*:[A-Za-z][A-Za-z0-9_]*"
                if not re.search(predicate, sql, re.IGNORECASE):
                    raise PaginationContractError(
                        f"subsequent pages require a bound {direction} keyset comparison for cursor column {column}"
                    )
        args = {
            "sql": sql,
            "binds": dict(binds),
            "limit": self._page_size,
            "timeout_ms": self._timeout_ms,
        }
        # No connector/driver fallback: this exact tool is the sole query path.
        result = _decode_tool_result(self._tool_call(TOOL_NAME, args))
        rows = result.get("rows")
        count = result.get("count")
        status = result.get("result_status", result.get("status"))
        if not isinstance(rows, list):
            raise PaginationContractError("unified MCP response omitted its rows list")
        if result.get("error") or status in {"ERROR", "UNVERIFIED", "REJECTED"}:
            raise PaginationContractError("unified MCP query did not return verified rows")
        if len(rows) > self._page_size:
            raise PaginationContractError("unified MCP returned more rows than requested limit")
        if result.get("page_limit") != self._page_size:
            raise PaginationContractError("unified MCP page_limit does not match the requested page size")
        if isinstance(count, bool) or not isinstance(count, int) or count != len(rows):
            raise PaginationContractError("unified MCP count is not authoritative for this page")
        if status not in {"VERIFIED_ROWS", "VERIFIED", "NOT_FOUND"}:
            raise PaginationContractError(f"unexpected unified MCP result status: {status!r}")
        if status == "NOT_FOUND" and rows:
            raise PaginationContractError("NOT_FOUND status contradicts a non-empty rows list")
        if status in {"VERIFIED_ROWS", "VERIFIED"} and not rows:
            raise PaginationContractError("verified-row status contradicts an empty rows list")
        may_be_incomplete = result.get("page_may_be_incomplete")
        exhausted = result.get("page_exhausted")
        if not isinstance(may_be_incomplete, bool) or not isinstance(exhausted, bool):
            raise PaginationContractError("unified MCP response omitted page completeness metadata")
        if result.get("truncated"):
            raise PaginationContractError("truncated unified MCP page cannot be consumed")
        return {
            "rows": rows,
            "count": count,
            "result_status": "VERIFIED_ROWS",
            "page_may_be_incomplete": may_be_incomplete,
            "page_exhausted": exhausted,
            "truncated": False,
            "schema_evidence_id": self._schema_evidence_id,
        }


class DurablePaginationStore:
    """SQLite store atomically commits each page's rows and its checkpoint.

    Rows are idempotently keyed by scope + JSON cursor tuple. A crash before the
    transaction commits leaves neither page rows nor checkpoint; a crash after
    commit leaves both, so resume cannot skip a committed page. The consumer can
    query stored rows by scope and cursor rather than duplicating side effects.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.parent.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.path.exists():
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
        self._initialize()
        # Checkpoints can contain production identifiers and result rows.
        os.chmod(self.path, 0o600)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _initialize(self) -> None:
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS mr_checkpoints (
                scope_id TEXT PRIMARY KEY,
                checkpoint_json TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS mr_page_rows (
                scope_id TEXT NOT NULL,
                cursor_json TEXT NOT NULL,
                row_json TEXT NOT NULL,
                PRIMARY KEY (scope_id, cursor_json)
            )""")

    def load_checkpoint(
        self, scope_id: str, *, max_age_hours: int = 168
    ) -> KeysetCheckpoint | None:
        if isinstance(max_age_hours, bool) or not isinstance(max_age_hours, int) or max_age_hours < 1:
            raise ValueError("max_age_hours must be a positive integer")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT checkpoint_json, updated_at < datetime('now', ?) "
                "FROM mr_checkpoints WHERE scope_id = ?",
                (f"-{max_age_hours} hours", scope_id),
            ).fetchone()
        if row is None:
            return None
        if bool(row[1]):
            raise PaginationContractError(
                "durable checkpoint expired; use a new snapshot_id or an operator-confirmed recovery"
            )
        try:
            checkpoint = KeysetCheckpoint.from_dict(json.loads(row[0]))
        except (TypeError, ValueError, KeyError, AttributeError, json.JSONDecodeError) as exc:
            raise PaginationContractError("durable checkpoint is malformed; refusing unsafe resume") from exc
        if checkpoint.scope_id != scope_id:
            raise PaginationContractError("stored checkpoint scope does not match lookup")
        return checkpoint

    def commit_page(self, rows: Sequence[Mapping[str, Any]], checkpoint: KeysetCheckpoint) -> None:
        encoded_checkpoint = json.dumps(checkpoint.to_dict(), sort_keys=True, separators=(",", ":"))
        null_cursor_occurrences: dict[str, int] = {}
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for row in rows:
                try:
                    cursor = [row[column] for column in checkpoint.cursor_columns]
                except KeyError as exc:
                    raise PaginationContractError(f"durable row missing cursor column: {exc.args[0]}") from exc
                row_json = json.dumps(row, sort_keys=True, separators=(",", ":"), default=_json_default)
                if any(value is None for value in cursor):
                    if not checkpoint.scope_complete:
                        raise PaginationContractError("durable cursor values cannot be null on an incomplete scope")
                    digest = hashlib.sha256(row_json.encode("utf-8")).hexdigest()
                    occurrence = null_cursor_occurrences.get(digest, 0)
                    null_cursor_occurrences[digest] = occurrence + 1
                    cursor_json = json.dumps(
                        {"__terminal_null_cursor__": [digest, occurrence]},
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                else:
                    cursor_json = json.dumps(cursor, sort_keys=True, separators=(",", ":"))
                existing = conn.execute(
                    "SELECT row_json FROM mr_page_rows WHERE scope_id = ? AND cursor_json = ?",
                    (checkpoint.scope_id, cursor_json),
                ).fetchone()
                if existing is not None and existing[0] != row_json:
                    raise PaginationContractError(
                        "same scope/cursor returned conflicting row data; refusing unsafe resume"
                    )
                conn.execute(
                    "INSERT INTO mr_page_rows(scope_id, cursor_json, row_json) VALUES(?, ?, ?) "
                    "ON CONFLICT(scope_id, cursor_json) DO NOTHING",
                    (checkpoint.scope_id, cursor_json, row_json),
                )
            conn.execute(
                "INSERT INTO mr_checkpoints(scope_id, checkpoint_json, updated_at) VALUES(?, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(scope_id) DO UPDATE SET checkpoint_json=excluded.checkpoint_json, updated_at=CURRENT_TIMESTAMP",
                (checkpoint.scope_id, encoded_checkpoint),
            )
            conn.commit()

    def count_rows(self, scope_id: str) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM mr_page_rows WHERE scope_id = ?", (scope_id,)).fetchone()
        return int(row[0])

    def prune_old_scopes(
        self,
        *,
        max_age_hours: int = 168,
        max_scopes: int = 2,
        max_rows_per_batch: int = 100,
        max_batches_per_scope: int = 5,
        confirmed: bool = False,
    ) -> int:
        """Manually prune a small batch of expired completed scopes.

        Incomplete scopes are deliberately preserved for operator-reviewed
        recovery/abandonment. Cleanup requires explicit confirmation and commits
        bounded row batches so a single retention pass cannot create an
        unbounded SQLite WAL transaction. This method is never called by the
        scheduled miner.
        """
        values = (max_age_hours, max_scopes, max_rows_per_batch, max_batches_per_scope)
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 1 for value in values):
            raise ValueError("retention limits must be positive integers")
        if confirmed is not True:
            raise PaginationContractError("manual retention cleanup requires confirmed=True")

        with self._connect() as conn:
            expired = [
                row[0]
                for row in conn.execute(
                    "SELECT scope_id FROM mr_checkpoints "
                    "WHERE updated_at < datetime('now', ?) "
                    "AND json_extract(checkpoint_json, '$.scope_complete') = 1 "
                    "ORDER BY updated_at LIMIT ?",
                    (f"-{max_age_hours} hours", max_scopes),
                ).fetchall()
            ]

        pruned = 0
        for scope_id in expired:
            for _ in range(max_batches_per_scope):
                with self._connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    cursor = conn.execute(
                        "DELETE FROM mr_page_rows WHERE scope_id = ? AND cursor_json IN ("
                        "SELECT cursor_json FROM mr_page_rows WHERE scope_id = ? LIMIT ?)",
                        (scope_id, scope_id, max_rows_per_batch),
                    )
                    deleted = cursor.rowcount
                    conn.commit()
                    conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
                if deleted < max_rows_per_batch:
                    break

            with self._connect() as conn:
                remaining = conn.execute(
                    "SELECT 1 FROM mr_page_rows WHERE scope_id = ? LIMIT 1", (scope_id,)
                ).fetchone()
                if remaining is None:
                    conn.execute("BEGIN IMMEDIATE")
                    conn.execute("DELETE FROM mr_checkpoints WHERE scope_id = ?", (scope_id,))
                    conn.commit()
                    conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
                    pruned += 1
        return pruned

    def prune_expired_complete_scopes(
        self,
        *,
        max_age_hours: int = 168,
        max_rows_per_batch: int = 5_000,
        max_batches: int = 10_000,
        confirmed: bool = False,
    ) -> dict[str, int]:
        """Manually prune expired completed scopes in bounded global row batches.

        Incomplete scopes are never selected. Each transaction deletes at most
        max_rows_per_batch rows and max_batches caps total work per invocation.
        Checkpoints remain until every row in a scope has been removed, allowing
        safe continuation after interruption.
        """
        values = (max_age_hours, max_rows_per_batch, max_batches)
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 1 for value in values):
            raise ValueError("retention limits must be positive integers")
        if max_age_hours > 87_600 or max_rows_per_batch > 50_000 or max_batches > 100_000:
            raise ValueError("retention limits exceed the supported safety bounds")
        if confirmed is not True:
            raise PaginationContractError("manual retention cleanup requires confirmed=True")

        cutoff = f"-{max_age_hours} hours"
        with self._connect() as conn:
            expired_complete_scopes = int(conn.execute(
                "SELECT COUNT(*) FROM mr_checkpoints WHERE updated_at < datetime('now', ?) "
                "AND json_extract(checkpoint_json, '$.scope_complete') = 1",
                (cutoff,),
            ).fetchone()[0])
            expired_incomplete_scopes = int(conn.execute(
                "SELECT COUNT(*) FROM mr_checkpoints WHERE updated_at < datetime('now', ?) "
                "AND json_extract(checkpoint_json, '$.scope_complete') = 0",
                (cutoff,),
            ).fetchone()[0])

        deleted_rows = 0
        batches = 0
        for batch_number in range(max_batches):
            with self._connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                cursor = conn.execute(
                    "DELETE FROM mr_page_rows WHERE rowid IN ("
                    "SELECT p.rowid FROM mr_page_rows AS p "
                    "JOIN mr_checkpoints AS c ON c.scope_id = p.scope_id "
                    "WHERE c.updated_at < datetime('now', ?) "
                    "AND json_extract(c.checkpoint_json, '$.scope_complete') = 1 "
                    "ORDER BY c.updated_at ASC, p.scope_id ASC, p.rowid ASC LIMIT ?)",
                    (cutoff, max_rows_per_batch),
                )
                deleted = max(0, int(cursor.rowcount))
                conn.commit()
                if (batch_number + 1) % 20 == 0:
                    conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
            if not deleted:
                break
            deleted_rows += deleted
            batches += 1
            if deleted < max_rows_per_batch:
                break

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                "DELETE FROM mr_checkpoints WHERE updated_at < datetime('now', ?) "
                "AND json_extract(checkpoint_json, '$.scope_complete') = 1 "
                "AND NOT EXISTS (SELECT 1 FROM mr_page_rows AS p "
                "WHERE p.scope_id = mr_checkpoints.scope_id)",
                (cutoff,),
            )
            pruned_scopes = max(0, int(cursor.rowcount))
            conn.commit()
            conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
            remaining_scopes = int(conn.execute(
                "SELECT COUNT(*) FROM mr_checkpoints WHERE updated_at < datetime('now', ?) "
                "AND json_extract(checkpoint_json, '$.scope_complete') = 1",
                (cutoff,),
            ).fetchone()[0])
            remaining_rows = int(conn.execute(
                "SELECT COUNT(*) FROM mr_page_rows AS p "
                "JOIN mr_checkpoints AS c ON c.scope_id = p.scope_id "
                "WHERE c.updated_at < datetime('now', ?) "
                "AND json_extract(c.checkpoint_json, '$.scope_complete') = 1",
                (cutoff,),
            ).fetchone()[0])

        return {
            "expired_complete_scopes_before": expired_complete_scopes,
            "expired_incomplete_scopes_preserved": expired_incomplete_scopes,
            "deleted_rows": deleted_rows,
            "pruned_scopes": pruned_scopes,
            "batches": batches,
            "remaining_expired_complete_scopes": remaining_scopes,
            "remaining_expired_complete_rows": remaining_rows,
        }

    @staticmethod
    def verify_backup(path: str | Path) -> dict[str, Any]:
        """Verify a standalone SQLite backup without modifying the database."""
        backup_path = Path(path).resolve(strict=True)
        uri = f"{backup_path.as_uri()}?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=10.0) as conn:
            integrity = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
            if integrity != "ok":
                raise PaginationContractError("SQLite backup integrity_check failed")
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            required = {"mr_checkpoints", "mr_page_rows"}
            if not required.issubset(tables):
                raise PaginationContractError("SQLite backup is missing required Material Readiness tables")
            checkpoint_count = int(conn.execute("SELECT COUNT(*) FROM mr_checkpoints").fetchone()[0])
            row_count = int(conn.execute("SELECT COUNT(*) FROM mr_page_rows").fetchone()[0])
        return {
            "path": str(backup_path),
            "bytes": backup_path.stat().st_size,
            "integrity_check": integrity,
            "checkpoint_count": checkpoint_count,
            "row_count": row_count,
        }

    def backup_to(self, destination: str | Path) -> dict[str, Any]:
        """Create a consistent, owner-only SQLite backup without changing the source.

        The backup is first written to a temporary file in the destination
        directory, verified read-only, and then published with an atomic
        no-overwrite hard link. Existing destinations are never replaced.
        """
        destination_path = Path(destination).expanduser()
        destination_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        destination_parent = destination_path.parent.resolve(strict=True)
        destination_path = destination_parent / destination_path.name
        source_path = self.path.resolve(strict=True)
        if destination_path == source_path:
            raise ValueError("backup destination must differ from the source database")
        if destination_path.exists() or destination_path.is_symlink():
            raise FileExistsError(destination_path)

        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{destination_path.name}.", suffix=".tmp", dir=destination_parent
        )
        temporary_path = Path(temporary_name)
        try:
            os.fchmod(descriptor, 0o600)
            os.close(descriptor)
            source_uri = f"{source_path.as_uri()}?mode=ro"
            with sqlite3.connect(source_uri, uri=True, timeout=10.0) as source_conn:
                with sqlite3.connect(temporary_path, timeout=10.0) as backup_conn:
                    source_conn.backup(backup_conn, pages=256, sleep=0.05)
                    backup_conn.commit()
            verification = self.verify_backup(temporary_path)
            with temporary_path.open("rb") as backup_file:
                os.fsync(backup_file.fileno())
            os.link(temporary_path, destination_path)
            os.chmod(destination_path, 0o600)
            directory_fd = os.open(destination_parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
            verification["path"] = str(destination_path)
            return verification
        finally:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass

    def read_rows(self, scope_id: str) -> list[dict[str, Any]]:
        checkpoint = self.load_checkpoint(scope_id)
        if checkpoint is None:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT row_json FROM mr_page_rows WHERE scope_id = ?", (scope_id,)
            ).fetchall()
        decoded = [json.loads(row[0]) for row in rows]
        directions = checkpoint.cursor_directions or ("ASC",) * len(checkpoint.cursor_columns)
        def compare(left: Mapping[str, Any], right: Mapping[str, Any]) -> int:
            for name, direction in zip(checkpoint.cursor_columns, directions, strict=True):
                a, b = left[name], right[name]
                if a == b:
                    continue
                if a is None or b is None:
                    return 1 if a is None else -1
                result = -1 if a < b else 1
                return result if direction == "ASC" else -result
            return 0
        return sorted(decoded, key=cmp_to_key(compare))


def _json_default(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"unsupported durable row value type: {type(value).__name__}")


PRODUCTION_PLAN_SOURCE = "TRACE.V_PRODUCTION_PLAN"
PRODUCTION_PLAN_CURSOR_COLUMNS = ("PLAN_START_KEY", "NEED_DATE_KEY", "ID")
PRODUCTION_PLAN_CURSOR_DIRECTIONS = ("DESC", "DESC", "ASC")
PRODUCTION_PLAN_CURSOR_EXPRESSION = "NVL(TO_CHAR(PLAN_START_TIME, 'YYYYMMDDHH24MISS'), '00000000000000')"
PRODUCTION_PLAN_NEED_DATE_EXPRESSION = "NVL(TO_CHAR(NEED_DATE, 'YYYYMMDDHH24MISS'), '00000000000000')"
PRODUCTION_PLAN_QUERY_TEMPLATE = (
    "SELECT ID, CONTRACT, ORDER_NO, PART_NO, WERKS, AUFNR, PLNBEZ, AUFPL, "
    "REVISED_QTY_DUE, NEED_DATE, PLAN_START_TIME, PLAN_FINISHED_TIME, MATERIAL_STATE, "
    "NVL(TO_CHAR(PLAN_START_TIME, 'YYYYMMDDHH24MISS'), '00000000000000') AS PLAN_START_KEY, "
    "NVL(TO_CHAR(NEED_DATE, 'YYYYMMDDHH24MISS'), '00000000000000') AS NEED_DATE_KEY "
    "FROM TRACE.V_PRODUCTION_PLAN WHERE ORDER_NO LIKE :order_prefix "
    "AND LENGTH(ORDER_NO) <> :six_char_length AND ORDER_NO NOT LIKE :excluded_prefix "
    "ORDER BY PLAN_START_KEY DESC, NEED_DATE_KEY DESC, ID ASC"
)

def build_production_plan_page_query(
    after_values: tuple[Any, ...] | None, page_size: int, *, order_prefix: str = "102%"
) -> tuple[str, Mapping[str, Any]]:
    """Build a bounded newest-first operation-grain page for the approved 102%/101% scopes."""
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f"page_size must be in [1, {MAX_PAGE_SIZE}]")
    if order_prefix not in {"102%", "101%"}:
        raise ValueError("order_prefix must be the approved 102% or 101% discovery scope")
    binds: dict[str, Any] = {
        "order_prefix": order_prefix,
        "six_char_length": 6,
        "excluded_prefix": "02%",
    }
    key_expression = PRODUCTION_PLAN_CURSOR_EXPRESSION
    keyset = ""
    if after_values is not None:
        if len(after_values) != 3:
            raise PaginationContractError("production-plan cursor must contain PLAN_START_KEY, NEED_DATE_KEY and ID")
        binds["after_start_key"] = after_values[0]
        binds["after_need_date_key"] = after_values[1]
        binds["after_id"] = after_values[2]
        need_date_expression = PRODUCTION_PLAN_NEED_DATE_EXPRESSION
        keyset = (
            f" AND ({key_expression} < :after_start_key "
            f"OR ({key_expression} = :after_start_key AND {need_date_expression} < :after_need_date_key) "
            f"OR ({key_expression} = :after_start_key AND {need_date_expression} = :after_need_date_key AND ID > :after_id))"
        )
    sql = (
        "SELECT ID, CONTRACT, ORDER_NO, PART_NO, WERKS, AUFNR, PLNBEZ, AUFPL, "
        "REVISED_QTY_DUE, NEED_DATE, PLAN_START_TIME, PLAN_FINISHED_TIME, MATERIAL_STATE, "
        f"{key_expression} AS PLAN_START_KEY, {PRODUCTION_PLAN_NEED_DATE_EXPRESSION} AS NEED_DATE_KEY "
        "FROM TRACE.V_PRODUCTION_PLAN WHERE ORDER_NO LIKE :order_prefix AND LENGTH(ORDER_NO) <> :six_char_length "
        "AND ORDER_NO NOT LIKE :excluded_prefix" + keyset + " ORDER BY PLAN_START_KEY DESC, NEED_DATE_KEY DESC, ID ASC"
    )
    return sql, binds



def select_nearest_future_order_for_customer(
    candidates: Sequence[Mapping[str, Any]], *, customer_name: str, today: str, candidate_scope_complete: bool
) -> dict[str, Any]:
    """Select the nearest future eligible production order for a named customer.

    Each candidate must carry independently verified customer, open-status, and
    TRACE.MV_PP_ORDER.GSTRP evidence. This pure policy function does no I/O.
    """
    from datetime import date
    import re

    if not isinstance(customer_name, str) or not customer_name.strip():
        raise ValueError("customer_name must be a non-empty customer name")
    normalized_customer = re.sub(r"\s+", " ", customer_name).strip().casefold()
    try:
        today_value = date.fromisoformat(today)
    except (TypeError, ValueError) as exc:
        raise ValueError("today must be an ISO date (YYYY-MM-DD)") from exc

    if not candidate_scope_complete:
        return {"status": "UNVERIFIED_CANDIDATE_SCOPE", "customer_name": customer_name.strip(),
                "selected_target": None, "eligible_candidate_count": 0,
                "rejected_candidate_count": len(candidates),
                "reason": "Candidate discovery is incomplete; nearest eligible order cannot be guaranteed."}

    eligible: list[tuple[date, str, Mapping[str, Any]]] = []
    rejected = 0
    for row in candidates:
        candidate_customer = re.sub(r"\s+", " ", str(row.get("customer_name", ""))).strip().casefold()
        verified = (row.get("customer_name_verified") is True
                    and candidate_customer == normalized_customer
                    and row.get("order_status_verified") is True and row.get("is_open") is True
                    and row.get("basic_start_date_verified") is True)
        order_no, start_raw = str(row.get("order_no", "")).strip(), row.get("basic_start_date")
        if not verified or not order_no or not start_raw:
            rejected += 1
            continue
        try:
            start_date = date.fromisoformat(str(start_raw)[:10])
        except (TypeError, ValueError):
            rejected += 1
            continue
        if start_date <= today_value:
            rejected += 1
            continue
        eligible.append((start_date, order_no.lstrip("0") or "0", row))

    if not eligible:
        return {"status": "NO_ELIGIBLE_TARGET_IN_VERIFIED_SCOPE", "customer_name": customer_name.strip(),
                "selected_target": None, "eligible_candidate_count": 0, "rejected_candidate_count": rejected,
                "reason": "No verified open order for the requested customer with a future Basic Start Date was present in the exhausted candidate scope."}
    eligible.sort(key=lambda item: (item[0], item[1].zfill(12), str(item[2].get("order_no"))))
    return {"status": "TARGET_SELECTED_FOR_VERIFIED_SCOPE", "customer_name": customer_name.strip(),
            "selected_target": dict(eligible[0][2]), "selected_start_date": eligible[0][0].isoformat(),
            "eligible_candidate_count": len(eligible), "rejected_candidate_count": rejected,
            "selection_rule": "verified requested-customer relationship + verified open status + future TRACE.MV_PP_ORDER.GSTRP; earliest GSTRP, then normalized AUFNR/order key"}


def summarize_production_order_candidates(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate operation-grain rows to order/part/plant candidates after complete paging."""
    candidates: dict[tuple[Any, ...], dict[str, Any]] = {}
    operation_counts: dict[tuple[Any, ...], int] = {}
    for row in rows:
        key = (row.get("CONTRACT"), row.get("ORDER_NO"), row.get("PART_NO"), row.get("WERKS"))
        if any(value is None for value in key):
            # Keep incomplete identity rows visible rather than silently grouping them.
            key = ("__INCOMPLETE__", row.get("ID"), row.get("ORDER_NO"), row.get("WERKS"))
        operation_counts[key] = operation_counts.get(key, 0) + 1
        if key not in candidates:
            candidates[key] = dict(row)
    result = []
    for key, row in candidates.items():
        row["routing_row_count"] = operation_counts[key]
        row["candidate_grain"] = "incomplete_identity_row" if key[0] == "__INCOMPLETE__" else "CONTRACT, ORDER_NO, PART_NO, WERKS"
        result.append(row)
    return result
