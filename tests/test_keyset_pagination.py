from __future__ import annotations

import unittest

from mes_mcp.pagination import (
    KeysetCheckpoint,
    PaginationContractError,
    run_keyset_research,
)


def page(rows, page_size):
    exhausted = len(rows) < page_size
    return {
        "rows": rows,
        "count": len(rows),
        "result_status": "VERIFIED_ROWS",
        "page_may_be_incomplete": not exhausted,
        "page_exhausted": exhausted,
    }


class KeysetResearchTests(unittest.TestCase):
    def test_exhausts_defined_scope_without_global_row_ceiling(self):
        source = [{"ID": number} for number in range(1, 106)]
        cursors = []
        consumed = []

        def fetch(after, page_size):
            cursors.append(after)
            scoped = [row for row in source if after is None or row["ID"] > after[0]]
            return page(scoped[:page_size], page_size)

        result = run_keyset_research(
            fetch,
            scope_id="orders-test-scope",
            cursor_columns=("ID",),
            page_size=10,
            on_page=lambda rows: consumed.extend(rows),
        )

        self.assertTrue(result.scope_complete)
        self.assertEqual(result.rows_seen, 105)
        self.assertEqual(result.pages_completed, 11)
        self.assertEqual(len(consumed), 105)
        self.assertEqual(cursors, [None, (10,), (20,), (30,), (40,), (50,), (60,), (70,), (80,), (90,), (100,)])
        self.assertEqual(result.checkpoint.after_values, (105,))

    def test_checkpoint_recovery_resumes_after_last_committed_page(self):
        source = [{"ID": number} for number in range(1, 6)]
        saved = []
        first_call = True

        def interrupted_fetch(after, page_size):
            nonlocal first_call
            if after is not None:
                raise RuntimeError("simulated interruption after checkpoint")
            first_call = False
            return page(source[:page_size], page_size)

        with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
            run_keyset_research(
                interrupted_fetch,
                scope_id="orders-test-scope",
                cursor_columns=("ID",),
                page_size=2,
                save_checkpoint=saved.append,
            )

        checkpoint = saved[-1]
        self.assertEqual(checkpoint.scope_id, "orders-test-scope")
        self.assertEqual(checkpoint.after_values, (2,))
        self.assertEqual(checkpoint.pages_completed, 1)
        self.assertEqual(checkpoint.rows_seen, 2)
        self.assertFalse(checkpoint.scope_complete)

        recovered_checkpoint = KeysetCheckpoint.from_dict(checkpoint.to_dict())
        requested_cursors = []

        def resumed_fetch(after, page_size):
            requested_cursors.append(after)
            scoped = [row for row in source if after is None or row["ID"] > after[0]]
            return page(scoped[:page_size], page_size)

        result = run_keyset_research(
            resumed_fetch,
            scope_id="orders-test-scope",
            cursor_columns=("ID",),
            page_size=2,
            checkpoint=recovered_checkpoint,
            save_checkpoint=saved.append,
        )

        self.assertEqual(requested_cursors, [(2,), (4,)])
        self.assertEqual(result.rows_seen, 5)
        self.assertEqual(result.pages_completed, 3)
        self.assertTrue(result.scope_complete)
        self.assertEqual(result.checkpoint.after_values, (5,))

    def test_mixed_descending_and_ascending_cursor_order(self):
        source = [
            {"STAMP": "20261021090000", "ID": "A"},
            {"STAMP": "20261021090000", "ID": "B"},
            {"STAMP": "20261020090000", "ID": "A"},
            {"STAMP": "20261019090000", "ID": "A"},
        ]
        directions = ("DESC", "ASC")
        requested = []

        def advances(key, after):
            for current, previous, direction in zip(key, after, directions, strict=True):
                if current == previous:
                    continue
                return current > previous if direction == "ASC" else current < previous
            return False

        def fetch(after, size):
            requested.append(after)
            rows = [row for row in source if after is None or advances((row["STAMP"], row["ID"]), after)]
            return page(rows[:size], size)

        result = run_keyset_research(
            fetch, scope_id="newest-first-scope", cursor_columns=("STAMP", "ID"),
            cursor_directions=directions, page_size=2,
        )
        self.assertTrue(result.scope_complete)
        self.assertEqual(result.rows_seen, 4)
        self.assertEqual(result.checkpoint.cursor_directions, directions)
        self.assertEqual(requested, [None, ("20261021090000", "B"), ("20261019090000", "A")])
        restored = KeysetCheckpoint.from_dict(result.checkpoint.to_dict())
        self.assertEqual(restored.cursor_directions, directions)

    def test_rejects_duplicate_or_non_advancing_cursor(self):
        responses = iter([
            page([{"ID": 1}, {"ID": 2}], 2),
            page([{"ID": 2}, {"ID": 3}], 2),
        ])

        with self.assertRaisesRegex(PaginationContractError, "strictly increasing"):
            run_keyset_research(
                lambda _after, _size: next(responses),
                scope_id="orders-test-scope",
                cursor_columns=("ID",),
                page_size=2,
            )

    def test_query_error_or_truncation_never_completes_scope(self):
        for response in (
            {"rows": [], "count": 0, "error": "timeout"},
            {"rows": [{"ID": 1}], "count": 1, "truncated": True},
            {"rows": [], "count": 0, "result_status": "UNVERIFIED"},
        ):
            with self.subTest(response=response), self.assertRaises(PaginationContractError):
                run_keyset_research(
                    lambda _after, _size: response,
                    scope_id="orders-test-scope",
                    cursor_columns=("ID",),
                    page_size=5,
                )

    def test_rejects_unverified_page_completeness_metadata(self):
        for response in (
            {"rows": [{"ID": 1}], "count": 1, "result_status": "VERIFIED_ROWS"},
            {
                "rows": [{"ID": 1}],
                "count": 1,
                "result_status": "VERIFIED_ROWS",
                "page_may_be_incomplete": True,
                "page_exhausted": True,
            },
            {
                "rows": [{"ID": 1}],
                "count": 1,
                "result_status": "VERIFIED_ROWS",
                "page_may_be_incomplete": True,
                "page_exhausted": False,
            },
        ):
            with self.subTest(response=response), self.assertRaises(PaginationContractError):
                run_keyset_research(
                    lambda _after, _size: response,
                    scope_id="orders-test-scope",
                    cursor_columns=("ID",),
                    page_size=5,
                )

    def test_checkpoint_deserialization_rejects_malformed_types(self):
        malformed = (
            "not-a-mapping",
            {"cursor_columns": ["ID"], "scope_id": "x", "pages_completed": True},
            {"cursor_columns": ["ID"], "scope_id": "x", "scope_complete": "false"},
            {"cursor_columns": [], "scope_id": "x"},
        )
        for checkpoint in malformed:
            with self.subTest(checkpoint=checkpoint), self.assertRaises(ValueError):
                KeysetCheckpoint.from_dict(checkpoint)

    def test_rejects_missing_cursor_key_and_mismatched_checkpoint(self):
        with self.assertRaisesRegex(PaginationContractError, "cursor column missing"):
            run_keyset_research(
                lambda _after, size: page([{"OTHER": 1}], size),
                scope_id="orders-test-scope",
                cursor_columns=("ID",),
                page_size=5,
            )

        wrong_scope = KeysetCheckpoint(cursor_columns=("ID",), scope_id="different-scope")
        with self.assertRaisesRegex(PaginationContractError, "scope_id"):
            run_keyset_research(
                lambda _after, size: page([], size),
                scope_id="orders-test-scope",
                cursor_columns=("ID",),
                page_size=5,
                checkpoint=wrong_scope,
            )

        checkpoint = KeysetCheckpoint(cursor_columns=("OTHER",), scope_id="orders-test-scope")
        with self.assertRaisesRegex(PaginationContractError, "do not match"):
            run_keyset_research(
                lambda _after, size: page([], size),
                scope_id="orders-test-scope",
                cursor_columns=("ID",),
                page_size=5,
                checkpoint=checkpoint,
            )


if __name__ == "__main__":
    unittest.main()

    def test_terminal_short_page_may_contain_null_cursor_without_persisting_null(self):
        consumed = []
        response = page([{"ID": 3}, {"ID": None}], 5)
        result = run_keyset_research(
            lambda _after, _size: response,
            scope_id="terminal-null-cursor-scope",
            cursor_columns=("ID",),
            page_size=5,
            on_page=lambda rows: consumed.extend(rows),
        )
        self.assertTrue(result.scope_complete)
        self.assertEqual(result.rows_seen, 2)
        self.assertEqual(consumed, [{"ID": 3}, {"ID": None}])
        self.assertEqual(result.checkpoint.after_values, (3,))

    def test_full_page_with_null_cursor_or_non_null_after_null_is_rejected(self):
        with self.assertRaisesRegex(PaginationContractError, "cursor values must be non-null"):
            run_keyset_research(
                lambda _after, size: page([{"ID": 3}, {"ID": None}], size),
                scope_id="full-null-cursor-scope",
                cursor_columns=("ID",),
                page_size=2,
            )
        with self.assertRaisesRegex(PaginationContractError, "followed a terminal NULL"):
            run_keyset_research(
                lambda _after, size: page([{"ID": None}, {"ID": 3}], size),
                scope_id="null-ordering-scope",
                cursor_columns=("ID",),
                page_size=5,
            )
