"""Bounded keyset pagination with resumable checkpoints.

The caller owns SQL construction and must keep filters/scope stable across pages,
use ORDER BY matching cursor_columns, and apply a strict keyset predicate based
on after_values. This module validates the returned page stream; it never queries
production data by itself.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any


class PaginationContractError(ValueError):
    """Raised when page results cannot safely establish ordered progress."""


@dataclass(frozen=True)
class KeysetCheckpoint:
    cursor_columns: tuple[str, ...]
    scope_id: str
    cursor_directions: tuple[str, ...] = ()
    after_values: tuple[Any, ...] | None = None
    pages_completed: int = 0
    rows_seen: int = 0
    scope_complete: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["cursor_columns"] = list(self.cursor_columns)
        data["cursor_directions"] = list(self.cursor_directions)
        data["after_values"] = list(self.after_values) if self.after_values is not None else None
        return data

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "KeysetCheckpoint":
        if not isinstance(value, Mapping):
            raise ValueError("checkpoint must be a mapping")
        raw_columns = value.get("cursor_columns")
        raw_scope = value.get("scope_id")
        cursor = value.get("after_values")
        raw_directions = value.get("cursor_directions", [])
        pages = value.get("pages_completed", 0)
        rows = value.get("rows_seen", 0)
        complete = value.get("scope_complete", False)
        if not isinstance(raw_columns, (list, tuple)) or not raw_columns:
            raise ValueError("checkpoint cursor_columns must be a non-empty list")
        if any(not isinstance(name, str) or not name.strip() for name in raw_columns):
            raise ValueError("checkpoint cursor columns must be non-empty strings")
        if not isinstance(raw_directions, (list, tuple)):
            raise ValueError("checkpoint cursor_directions must be a list")
        if raw_directions and (len(raw_directions) != len(raw_columns) or any(str(item).upper() not in {"ASC", "DESC"} for item in raw_directions)):
            raise ValueError("checkpoint cursor_directions must match columns and contain ASC/DESC")
        if not isinstance(raw_scope, str) or not raw_scope.strip():
            raise ValueError("checkpoint scope_id must be a non-empty string")
        if cursor is not None and not isinstance(cursor, (list, tuple)):
            raise ValueError("checkpoint after_values must be a list or null")
        if isinstance(pages, bool) or not isinstance(pages, int) or pages < 0:
            raise ValueError("checkpoint pages_completed must be a non-negative integer")
        if isinstance(rows, bool) or not isinstance(rows, int) or rows < 0:
            raise ValueError("checkpoint rows_seen must be a non-negative integer")
        if not isinstance(complete, bool):
            raise ValueError("checkpoint scope_complete must be boolean")
        return cls(
            cursor_columns=tuple(raw_columns),
            scope_id=raw_scope,
            cursor_directions=tuple(str(item).upper() for item in raw_directions),
            after_values=tuple(cursor) if cursor is not None else None,
            pages_completed=pages,
            rows_seen=rows,
            scope_complete=complete,
        )


@dataclass(frozen=True)
class KeysetResearchResult:
    pages_completed: int
    rows_seen: int
    scope_complete: bool
    checkpoint: KeysetCheckpoint


PageFetcher = Callable[[tuple[Any, ...] | None, int], Mapping[str, Any]]
PageConsumer = Callable[[Sequence[Mapping[str, Any]]], None]
CheckpointSaver = Callable[[KeysetCheckpoint], None]
PageCommitter = Callable[[Sequence[Mapping[str, Any]], KeysetCheckpoint], None]


def run_keyset_research(
    fetch_page: PageFetcher,
    *,
    scope_id: str,
    cursor_columns: Sequence[str],
    page_size: int,
    cursor_directions: Sequence[str] | None = None,
    checkpoint: KeysetCheckpoint | Mapping[str, Any] | None = None,
    save_checkpoint: CheckpointSaver | None = None,
    on_page: PageConsumer | None = None,
    commit_page: PageCommitter | None = None,
) -> KeysetResearchResult:
    """Consume bounded pages until a verified short page, saving resumable state.

    No global page/row ceiling is imposed. Each fetch is bounded by page_size.
    A failed, truncated, malformed, or non-advancing page raises and never
    marks the research scope complete.
    """
    if not isinstance(scope_id, str) or not scope_id.strip():
        raise ValueError("scope_id must identify the exact query scope")
    columns = tuple(str(name) for name in cursor_columns)
    if not columns or any(not name or name.strip() != name for name in columns):
        raise ValueError("cursor_columns must contain non-empty exact column names")
    if len(set(columns)) != len(columns):
        raise ValueError("cursor_columns must be unique")
    directions = tuple(str(item).upper() for item in (cursor_directions or ("ASC",) * len(columns)))
    if len(directions) != len(columns) or any(item not in {"ASC", "DESC"} for item in directions):
        raise ValueError("cursor_directions must match cursor_columns and contain ASC/DESC")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size < 1:
        raise ValueError("page_size must be a positive integer")

    if isinstance(checkpoint, Mapping):
        state = KeysetCheckpoint.from_dict(checkpoint)
    elif checkpoint is None:
        state = KeysetCheckpoint(cursor_columns=columns, scope_id=scope_id, cursor_directions=directions)
    else:
        state = checkpoint
    if state.scope_id != scope_id:
        raise PaginationContractError("checkpoint scope_id does not match this query scope")
    if state.cursor_columns != columns:
        raise PaginationContractError("checkpoint cursor columns do not match this query")
    state_directions = state.cursor_directions or ("ASC",) * len(columns)
    if state_directions != directions:
        raise PaginationContractError("checkpoint cursor directions do not match this query")
    if state.after_values is not None and len(state.after_values) != len(columns):
        raise PaginationContractError("checkpoint cursor value count does not match cursor columns")
    if state.pages_completed < 0 or state.rows_seen < 0:
        raise PaginationContractError("checkpoint counters must be non-negative")
    if state.scope_complete:
        return KeysetResearchResult(
            state.pages_completed, state.rows_seen, True, state
        )

    after_values = state.after_values
    pages_completed = state.pages_completed
    rows_seen = state.rows_seen
    previous_cursor = after_values

    while True:
        page = fetch_page(after_values, page_size)
        if not isinstance(page, Mapping):
            raise PaginationContractError("page response must be a mapping")
        rows = page.get("rows")
        if not isinstance(rows, list):
            raise PaginationContractError("page response must contain a rows list")
        if page.get("error") or page.get("result_status") in {"ERROR", "UNVERIFIED"}:
            raise PaginationContractError("query error/unverified status cannot establish progress")
        if page.get("truncated"):
            raise PaginationContractError("truncated page cannot establish progress")
        if len(rows) > page_size:
            raise PaginationContractError("connector returned more rows than page_size")
        page_may_be_incomplete = page.get("page_may_be_incomplete")
        page_exhausted = page.get("page_exhausted")
        if not isinstance(page_may_be_incomplete, bool) or not isinstance(page_exhausted, bool):
            raise PaginationContractError(
                "page response must include boolean page_may_be_incomplete and page_exhausted metadata"
            )
        if page_may_be_incomplete == page_exhausted:
            raise PaginationContractError("page completeness metadata is contradictory")
        if len(rows) < page_size and (page_may_be_incomplete or not page_exhausted):
            raise PaginationContractError(
                "short page cannot complete the scope unless the query tool verifies page exhaustion"
            )
        if len(rows) == page_size and (not page_may_be_incomplete or page_exhausted):
            raise PaginationContractError(
                "full page must remain marked potentially incomplete and continue to the next keyset"
            )
        count = page.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count != len(rows):
            raise PaginationContractError("authoritative count must equal the returned row count")

        exhausted = len(rows) < page_size
        page_cursor = previous_cursor
        terminal_null_cursor_seen = False
        for row in rows:
            if not isinstance(row, Mapping):
                raise PaginationContractError("each row must be a mapping")
            try:
                key = tuple(row[column] for column in columns)
            except KeyError as exc:
                raise PaginationContractError(
                    f"cursor column missing from row: {exc.args[0]}"
                ) from exc
            if any(value is None for value in key):
                # A verified short page is terminal, so no cursor is needed to fetch
                # another page. Keep the last valid cursor in the checkpoint rather
                # than persisting NULL. A full page with NULL remains unsafe to resume.
                if not exhausted:
                    raise PaginationContractError("cursor values must be non-null")
                terminal_null_cursor_seen = True
                continue
            if terminal_null_cursor_seen:
                raise PaginationContractError(
                    "non-null cursor row followed a terminal NULL cursor row"
                )
            if page_cursor is not None:
                try:
                    advances = _cursor_advances(key, page_cursor, directions)
                except TypeError as exc:
                    raise PaginationContractError(
                        "cursor values are not consistently order-comparable"
                    ) from exc
                if not advances:
                    raise PaginationContractError(
                        "cursor is duplicated or not strictly increasing"
                    )
            page_cursor = key

        if rows and page_cursor == previous_cursor and not terminal_null_cursor_seen:
            raise PaginationContractError("non-empty page did not advance the cursor")
        pages_completed += 1
        rows_seen += len(rows)
        next_cursor = page_cursor if rows and not terminal_null_cursor_seen else previous_cursor
        state = KeysetCheckpoint(
            cursor_columns=columns,
            scope_id=scope_id,
            cursor_directions=directions,
            after_values=next_cursor,
            pages_completed=pages_completed,
            rows_seen=rows_seen,
            scope_complete=exhausted,
        )
        if commit_page is not None:
            # A durable committer can persist page rows and checkpoint atomically.
            commit_page(rows, state)
        else:
            if on_page is not None:
                on_page(rows)
            if save_checkpoint is not None:
                save_checkpoint(state)

        if exhausted:
            return KeysetResearchResult(
                pages_completed, rows_seen, True, state
            )
        if not rows:
            # page_size is positive, so an empty page is short and exits above.
            raise PaginationContractError("empty page failed exhaustion check")
        after_values = next_cursor
        previous_cursor = next_cursor


def _cursor_advances(current: tuple[Any, ...], previous: tuple[Any, ...], directions: Sequence[str]) -> bool:
    """Compare composite cursors under per-column ASC/DESC ordering."""
    for new_value, old_value, direction in zip(current, previous, directions, strict=True):
        if new_value == old_value:
            continue
        return new_value > old_value if direction == "ASC" else new_value < old_value
    return False
