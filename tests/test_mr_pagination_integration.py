from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from mes_mcp.mr_pagination import (
    DurablePaginationStore,
    LocalUnifiedMcpToolCaller,
    UnifiedMcpPageFetcher,
    make_scope_id,
    build_production_plan_page_query,
    PRODUCTION_PLAN_CURSOR_COLUMNS,
    PRODUCTION_PLAN_CURSOR_DIRECTIONS,
    PRODUCTION_PLAN_CURSOR_EXPRESSION,
    PRODUCTION_PLAN_NEED_DATE_EXPRESSION,
    summarize_production_order_candidates,
    select_nearest_future_order_for_customer,
)
from mes_mcp.pagination import KeysetCheckpoint, PaginationContractError, run_keyset_research


def mcp_page(rows, limit):
    exhausted = len(rows) < limit
    return {
        "rows": rows,
        "count": len(rows),
        "result_status": "VERIFIED_ROWS" if rows else "NOT_FOUND",
        "page_limit": limit,
        "page_may_be_incomplete": not exhausted,
        "page_exhausted": exhausted,
        "scope_complete": False,
    }


class MaterialReadinessPaginationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.scope_id = make_scope_id(
            source="SAPSR3@S4",
            query_template="SELECT ID, MATERIAL FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID",
            base_binds={"plant": "1000"},
            cursor_columns=("ID",),
            schema_evidence_id="schema-test-001",
        )

    def test_local_cline_caller_requires_auth_and_rejects_other_tools(self):
        caller = LocalUnifiedMcpToolCaller(
            endpoint="http://10.100.10.156:8765/mcp", token="",
            client_factory=lambda *_args, **_kwargs: self.fail("must not create a client without a token"),
        )
        with self.assertRaisesRegex(PaginationContractError, "CLINE_MCP_TOKEN"):
            caller("oracle_mes_read_only_query", {
                "sql": "SELECT :probe FROM DUAL@S4", "binds": {"probe": 1}, "limit": 1, "timeout_ms": 5000,
            })
        with self.assertRaisesRegex(PaginationContractError, "only oracle_mes_read_only_query"):
            caller("sap_query", {})
        with self.assertRaisesRegex(ValueError, "private-network"):
            LocalUnifiedMcpToolCaller("http://example.com/mcp", token="test-token")

    def test_local_cline_caller_has_no_direct_fastmcp_fallback(self):
        import inspect
        from mes_mcp.mining.local_cline_dispatch import AuthenticatedLocalClineToolCaller
        source = inspect.getsource(AuthenticatedLocalClineToolCaller)
        self.assertNotIn("from fastmcp import Client", source)
        self.assertIn("task_events_since", source)
        self.assertIn("task_cancel", source)

    def test_production_plan_query_builder_uses_newest_first_mixed_keyset(self):
        first_sql, first_binds = build_production_plan_page_query(None, 25)
        self.assertIn("FROM TRACE.V_PRODUCTION_PLAN", first_sql)
        self.assertIn("ORDER BY PLAN_START_KEY DESC, NEED_DATE_KEY DESC, ID ASC", first_sql)
        self.assertEqual(first_binds, {"order_prefix": "102%", "six_char_length": 6, "excluded_prefix": "02%"})
        fallback_sql, fallback_binds = build_production_plan_page_query(None, 25, order_prefix="101%")
        self.assertIn("ORDER_NO LIKE :order_prefix", fallback_sql)
        self.assertEqual(fallback_binds["order_prefix"], "101%")
        with self.assertRaisesRegex(ValueError, "approved 102% or 101%"):
            build_production_plan_page_query(None, 25, order_prefix="100%")
        second_sql, second_binds = build_production_plan_page_query(("20261021090000", "20261020120000", "102394410"), 25)
        self.assertIn(f"{PRODUCTION_PLAN_CURSOR_EXPRESSION} < :after_start_key", second_sql)
        self.assertIn(f"{PRODUCTION_PLAN_NEED_DATE_EXPRESSION} < :after_need_date_key", second_sql)
        self.assertIn("ID > :after_id", second_sql)
        self.assertEqual(second_binds["after_start_key"], "20261021090000")
        self.assertEqual(second_binds["after_need_date_key"], "20261020120000")
        self.assertEqual(second_binds["after_id"], "102394410")
        fetcher = UnifiedMcpPageFetcher(
            lambda _name, _args: {
                "rows": [{"PLAN_START_KEY": "20261021090000", "NEED_DATE_KEY": "20261020120000", "ID": "102394410"}],
                "count": 1, "result_status": "VERIFIED", "page_limit": 25,
                "page_may_be_incomplete": False, "page_exhausted": True,
            },
            build_production_plan_page_query, page_size=25,
            cursor_columns=PRODUCTION_PLAN_CURSOR_COLUMNS,
            cursor_directions=PRODUCTION_PLAN_CURSOR_DIRECTIONS,
            cursor_predicate_expressions=(PRODUCTION_PLAN_CURSOR_EXPRESSION, PRODUCTION_PLAN_NEED_DATE_EXPRESSION, "ID"),
            verified_columns=("PLAN_START_KEY", "NEED_DATE_KEY", "ID"), schema_evidence_id="schema-test-001",
        )
        self.assertEqual(fetcher(None, 25)["rows"][0]["ID"], "102394410")

    def test_bsh_target_selector_requires_complete_candidate_scope(self):
        candidates = [{
            "order_no": "1023002", "aufnr": "000001023002", "customer_name": "BSH Home Appliances",
            "customer_name_verified": True, "order_status_verified": True, "is_open": True,
            "basic_start_date_verified": True, "basic_start_date": "2026-10-28",
        }]
        result = select_nearest_future_order_for_customer(candidates, customer_name="BSH Home Appliances", today="2026-10-25", candidate_scope_complete=False)
        self.assertEqual(result["status"], "UNVERIFIED_CANDIDATE_SCOPE")
        self.assertIsNone(result["selected_target"])

    def test_bsh_target_selector_picks_nearest_future_verified_open_order(self):
        candidates = [
            {"order_no": "1023009", "customer_name": "BSH Home Appliances", "customer_name_verified": True,
             "order_status_verified": True, "is_open": True, "basic_start_date_verified": True,
             "basic_start_date": "2026-11-01", "source": "later"},
            {"order_no": "1023002", "customer_name": "BSH Home Appliances", "customer_name_verified": True,
             "order_status_verified": True, "is_open": True, "basic_start_date_verified": True,
             "basic_start_date": "2026-10-28", "source": "nearest"},
            {"order_no": "1023001", "customer_name": "BSH Home Appliances", "customer_name_verified": True,
             "order_status_verified": True, "is_open": False, "basic_start_date_verified": True,
             "basic_start_date": "2026-10-26", "source": "closed"},
            {"order_no": "1023000", "customer_name": "Other Customer", "customer_name_verified": True,
             "order_status_verified": True, "is_open": True, "basic_start_date_verified": True,
             "basic_start_date": "2026-10-26", "source": "other-customer"},
            {"order_no": "1023010", "customer_name": "BSH Home Appliances", "customer_name_verified": False,
             "order_status_verified": True, "is_open": True, "basic_start_date_verified": True,
             "basic_start_date": "2026-10-26", "source": "unverified-customer"},
            {"order_no": "1023011", "customer_name": "BSH Home Appliances", "customer_name_verified": True,
             "order_status_verified": True, "is_open": True, "basic_start_date_verified": True,
             "basic_start_date": "2026-10-25", "source": "today-not-future"},
        ]
        result = select_nearest_future_order_for_customer(candidates, customer_name="BSH Home Appliances", today="2026-10-25", candidate_scope_complete=True)
        self.assertEqual(result["status"], "TARGET_SELECTED_FOR_VERIFIED_SCOPE")
        self.assertEqual(result["selected_target"]["source"], "nearest")
        self.assertEqual(result["selected_start_date"], "2026-10-28")
        self.assertEqual(result["eligible_candidate_count"], 2)
        self.assertEqual(result["rejected_candidate_count"], 4)

    def test_customer_order_selector_uses_requested_customer_name_not_bsh_constant(self):
        candidates = [
            {"order_no": "1024010", "customer_name": "  Acme   Industries ", "customer_name_verified": True,
             "order_status_verified": True, "is_open": True, "basic_start_date_verified": True, "basic_start_date": "2026-10-29"},
            {"order_no": "1024009", "customer_name": "BSH Home Appliances", "customer_name_verified": True,
             "order_status_verified": True, "is_open": True, "basic_start_date_verified": True, "basic_start_date": "2026-10-26"},
        ]
        result = select_nearest_future_order_for_customer(candidates, customer_name="Acme Industries", today="2026-10-25", candidate_scope_complete=True)
        self.assertEqual(result["selected_target"]["order_no"], "1024010")
        self.assertEqual(result["customer_name"], "Acme Industries")

    def test_bsh_target_selector_does_not_claim_global_absence(self):
        result = select_nearest_future_order_for_customer([], customer_name="BSH Home Appliances", today="2026-10-25", candidate_scope_complete=True)
        self.assertEqual(result["status"], "NO_ELIGIBLE_TARGET_IN_VERIFIED_SCOPE")
        self.assertIsNone(result["selected_target"])
        self.assertIn("exhausted candidate scope", result["reason"])

    def test_candidate_summarization_keeps_newest_row_and_counts_operations(self):
        rows = [
            {"ID": "new", "PLAN_START_KEY": "20261021090000", "CONTRACT": "7", "ORDER_NO": "1021000", "PART_NO": "P1", "WERKS": "6730"},
            {"ID": "old", "PLAN_START_KEY": "20261020090000", "CONTRACT": "7", "ORDER_NO": "1021000", "PART_NO": "P1", "WERKS": "6730"},
            {"ID": "other", "PLAN_START_KEY": "20261019090000", "CONTRACT": "7", "ORDER_NO": "1021001", "PART_NO": "P2", "WERKS": "6730"},
        ]
        result = summarize_production_order_candidates(rows)
        self.assertEqual(len(result), 2)
        self.assertEqual(next(row for row in result if row["ORDER_NO"] == "1021000")["ID"], "new")
        self.assertEqual(next(row for row in result if row["ORDER_NO"] == "1021000")["routing_row_count"], 2)

    def test_fetcher_calls_only_unified_tool_with_binds_limit_and_timeout(self):
        caller = Mock(return_value=mcp_page([{"ID": 1, "MATERIAL": "A"}], 2))

        def builder(after, size):
            self.assertIsNone(after)
            return (
                "SELECT ID, MATERIAL FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID",
                {"plant": "1000"},
            )

        fetcher = UnifiedMcpPageFetcher(caller, builder, page_size=2, cursor_columns=("ID",), verified_columns=("ID", "MATERIAL"), schema_evidence_id="schema-test-001", timeout_ms=15000)
        result = fetcher(None, 2)
        caller.assert_called_once_with(
            "oracle_mes_read_only_query",
            {
                "sql": "SELECT ID, MATERIAL FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID",
                "binds": {"plant": "1000"},
                "limit": 2,
                "timeout_ms": 15000,
            },
        )
        self.assertEqual(result["rows"][0]["ID"], 1)
        self.assertTrue(result["page_exhausted"])

    def test_fetcher_fails_closed_on_bad_status_count_or_missing_metadata(self):
        for response in (
            {"rows": [], "count": 0, "result_status": "UNVERIFIED"},
            {"rows": [{"ID": 1}], "count": 0, "result_status": "VERIFIED_ROWS"},
            {"rows": [], "count": 0, "result_status": "VERIFIED_ROWS", "page_limit": 2},
            {"rows": [{"ID": 1}], "count": 1, "result_status": "VERIFIED_ROWS", "page_limit": 2, "truncated": True},
        ):
            with self.subTest(response=response):
                fetcher = UnifiedMcpPageFetcher(
                    lambda _name, _args: response,
                    lambda _after, _size: ("SELECT ID FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID", {"plant": "1000"}),
                    page_size=2, cursor_columns=("ID",), verified_columns=("ID",), schema_evidence_id="schema-test-001",
                )
                with self.assertRaises(PaginationContractError):
                    fetcher(None, 2)

    def test_fetcher_accepts_verified_empty_final_page(self):
        fetcher = UnifiedMcpPageFetcher(
            lambda _name, _args: {
                "rows": [], "count": 0, "result_status": "NOT_FOUND", "page_limit": 2,
                "page_may_be_incomplete": False, "page_exhausted": True, "scope_complete": False,
            },
            lambda _after, _size: (
                "SELECT ID FROM TRACE.V_PRODUCTION_PLAN WHERE PLANT=:plant ORDER BY ID",
                {"plant": "1000"},
            ),
            page_size=2, cursor_columns=("ID",), verified_columns=("ID",), schema_evidence_id="schema-test-001",
        )
        result = fetcher(None, 2)
        self.assertEqual(result["result_status"], "VERIFIED_ROWS")
        self.assertEqual(result["count"], 0)
        self.assertTrue(result["page_exhausted"])

    def test_fetcher_rejects_status_and_row_count_contradictions(self):
        for status, rows in (("NOT_FOUND", [{"ID": 1}]), ("VERIFIED", [])):
            with self.subTest(status=status, rows=rows):
                fetcher = UnifiedMcpPageFetcher(
                    lambda _name, _args: {
                        "rows": rows, "count": len(rows), "result_status": status, "page_limit": 2,
                        "page_may_be_incomplete": False, "page_exhausted": True,
                    },
                    lambda _after, _size: (
                        "SELECT ID FROM TRACE.V_PRODUCTION_PLAN WHERE PLANT=:plant ORDER BY ID",
                        {"plant": "1000"},
                    ),
                    page_size=2, cursor_columns=("ID",), verified_columns=("ID",), schema_evidence_id="schema-test-001",
                )
                with self.assertRaises(PaginationContractError):
                    fetcher(None, 2)

    def test_mcp_text_content_is_decoded_without_assuming_success(self):
        class Text:
            def __init__(self, text):
                self.text = text

        class Response:
            content = [Text(json.dumps(mcp_page([], 2)))]

        fetcher = UnifiedMcpPageFetcher(
            lambda _name, _args: Response(),
            lambda _after, _size: ("SELECT ID FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID", {"plant": "1000"}),
            page_size=2, cursor_columns=("ID",), verified_columns=("ID",), schema_evidence_id="schema-test-001",
        )
        self.assertEqual(fetcher(None, 2)["count"], 0)

    def test_durable_commit_and_restart_resume_are_atomic_and_idempotent(self):
        source = [{"ID": n, "MATERIAL": f"M{n}"} for n in range(1, 6)]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "checkpoints.sqlite3"
            store = DurablePaginationStore(path)
            calls = []

            def call_tool(name, args):
                self.assertEqual(name, "oracle_mes_read_only_query")
                binds = args["binds"] or {}
                after = binds.get("after_id")
                calls.append(after)
                rows = [row for row in source if after is None or row["ID"] > after][:args["limit"]]
                return mcp_page(rows, args["limit"])

            def builder(after, size):
                binds = {"plant": "1000"}
                predicate = ""
                if after is not None:
                    binds["after_id"] = after[0]
                    predicate = " AND ID > :after_id"
                sql = "SELECT ID, MATERIAL FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant" + predicate + " ORDER BY ID"
                return sql, binds

            fetcher = UnifiedMcpPageFetcher(
                call_tool, builder, page_size=2, cursor_columns=("ID",),
                verified_columns=("ID", "MATERIAL"), schema_evidence_id="schema-test-001"
            )
            interrupted = False

            def interrupt_after_first(rows, checkpoint):
                nonlocal interrupted
                store.commit_page(rows, checkpoint)
                if not interrupted:
                    interrupted = True
                    raise RuntimeError("simulated process interruption after durable commit")

            with self.assertRaisesRegex(RuntimeError, "process interruption"):
                run_keyset_research(
                    fetcher,
                    scope_id=self.scope_id,
                    cursor_columns=("ID",),
                    page_size=2,
                    save_checkpoint=None,
                    commit_page=interrupt_after_first,
                )

            checkpoint = store.load_checkpoint(self.scope_id)
            self.assertIsNotNone(checkpoint)
            self.assertEqual(checkpoint.after_values, (2,))
            self.assertEqual(store.count_rows(self.scope_id), 2)
            # New store instance simulates process restart and reopens the durable DB.
            restarted_store = DurablePaginationStore(path)
            resumed_checkpoint = restarted_store.load_checkpoint(self.scope_id)
            result = run_keyset_research(
                fetcher,
                scope_id=self.scope_id,
                cursor_columns=("ID",),
                page_size=2,
                checkpoint=resumed_checkpoint,
                commit_page=restarted_store.commit_page,
            )
            self.assertTrue(result.scope_complete)
            self.assertEqual(result.rows_seen, 5)
            self.assertEqual(result.pages_completed, 3)
            self.assertEqual(restarted_store.count_rows(self.scope_id), 5)
            self.assertEqual(sorted(row["ID"] for row in restarted_store.read_rows(self.scope_id)), [1, 2, 3, 4, 5])
            self.assertEqual(calls, [None, 2, 4])

    def test_completed_scope_reuses_persisted_stage_rows_without_requery(self):
        from mes_mcp.mining.worker import MinerWorker

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "completed-scope.sqlite"
            store = DurablePaginationStore(path)
            rows = [{"ID": 1, "VALUE": "one"}, {"ID": 2, "VALUE": "two"}]
            checkpoint = KeysetCheckpoint(
                cursor_columns=("ID",),
                scope_id="completed-stage",
                after_values=(2,),
                pages_completed=1,
                rows_seen=2,
                scope_complete=True,
                cursor_directions=("ASC",),
            )
            store.commit_page(rows, checkpoint)

            restarted_store = DurablePaginationStore(path)
            tool_call = Mock()
            fetcher = UnifiedMcpPageFetcher(
                tool_call,
                lambda _after, _size: (
                    "SELECT ID FROM SAPSR3.Z_TEST@S4 WHERE PLANT = :plant ORDER BY ID",
                    {"plant": "6730"},
                ),
                page_size=2,
                cursor_columns=("ID",),
                verified_columns=("ID",),
                schema_evidence_id="verified-stage-resume-test",
            )
            result = MinerWorker().run_scope(
                object_name="RESB",
                scan_id=123,
                page_fetcher=fetcher,
                store=restarted_store,
                scope_id="completed-stage",
                cursor_columns=("ID",),
                cursor_directions=("ASC",),
                page_size=2,
            )

            self.assertEqual(result["status"], "COMPLETED_ALREADY")
            self.assertTrue(result["scope_complete"])
            self.assertEqual(restarted_store.read_rows("completed-stage"), rows)
            tool_call.assert_not_called()

    def test_fetcher_requires_verified_cursor_schema_and_stable_order(self):
        caller = Mock(return_value=mcp_page([], 2))
        with self.assertRaisesRegex(ValueError, "verified schema"):
            UnifiedMcpPageFetcher(
                caller,
                lambda _after, _size: ("SELECT ID FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID", {"plant": "1000"}),
                page_size=2, cursor_columns=("ID",), verified_columns=("MATERIAL",), schema_evidence_id="schema-test-001",
            )
        fetcher = UnifiedMcpPageFetcher(
            caller,
            lambda _after, _size: ("SELECT ID FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant", {"plant": "1000"}),
            page_size=2, cursor_columns=("ID",), verified_columns=("ID",), schema_evidence_id="schema-test-001",
        )
        with self.assertRaisesRegex(PaginationContractError, "ORDER BY"):
            fetcher(None, 2)
        caller.assert_not_called()

    def test_fetcher_allows_non_identity_ifs_columns_from_approved_mes_view(self):
        fetcher = UnifiedMcpPageFetcher(
            lambda _name, _args: {
                "rows": [{"ID": "A", "IFS_VERSION": "V1"}], "count": 1,
                "result_status": "VERIFIED", "page_limit": 2,
                "page_may_be_incomplete": False, "page_exhausted": True,
            },
            lambda _after, _size: (
                "SELECT ID, IFS_VERSION FROM TRACE.V_PRODUCTION_PLAN WHERE ORDER_NO LIKE :prefix ORDER BY ID",
                {"prefix": "102%"},
            ),
            page_size=2, cursor_columns=("ID",), verified_columns=("ID", "IFS_VERSION"), schema_evidence_id="schema-test-001",
        )
        self.assertEqual(fetcher(None, 2)["rows"][0]["IFS_VERSION"], "V1")

    def test_fetcher_rejects_prohibited_ifs_references_before_tool_call(self):
        caller = Mock(return_value=mcp_page([], 2))
        fetcher = UnifiedMcpPageFetcher(
            caller,
            lambda _after, _size: (
                "SELECT ID FROM SAPSR3.PRODUCTION_PLAN_IFS@S4 WHERE PLANT=:plant ORDER BY ID",
                {"plant": "1000"},
            ),
            page_size=2, cursor_columns=("ID",), verified_columns=("ID",), schema_evidence_id="schema-test-001",
        )
        with self.assertRaisesRegex(PaginationContractError, "IFS"):
            fetcher(None, 2)
        caller.assert_not_called()

    def test_scope_hash_changes_when_filters_or_cursor_contract_changes(self):
        original = self.scope_id
        changed_filter = make_scope_id(
            source="SAPSR3@S4",
            query_template="SELECT ID, MATERIAL FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID",
            base_binds={"plant": "2000"},
            cursor_columns=("ID",),
            schema_evidence_id="schema-test-001",
        )
        changed_cursor = make_scope_id(
            source="SAPSR3@S4",
            query_template="SELECT ID, MATERIAL FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID",
            base_binds={"plant": "1000"},
            cursor_columns=("ID", "MATERIAL"),
            schema_evidence_id="schema-test-001",
        )
        self.assertNotEqual(original, changed_filter)
        self.assertNotEqual(original, changed_cursor)
        changed_schema_evidence = make_scope_id(
            source="SAPSR3@S4",
            query_template="SELECT ID, MATERIAL FROM SAPSR3.Z_TEST@S4 WHERE PLANT=:plant ORDER BY ID",
            base_binds={"plant": "1000"},
            cursor_columns=("ID",),
            schema_evidence_id="schema-test-002",
        )
        self.assertNotEqual(original, changed_schema_evidence)

    def test_scope_hash_preserves_literal_whitespace_semantics(self):
        first = make_scope_id(
            source="SAPSR3@S4", query_template="SELECT ID FROM T WHERE NAME='A  B' ORDER BY ID",
            base_binds={"plant": "1000"}, cursor_columns=("ID",), schema_evidence_id="schema-test-001",
        )
        second = make_scope_id(
            source="SAPSR3@S4", query_template="SELECT ID FROM T WHERE NAME='A B' ORDER BY ID",
            base_binds={"plant": "1000"}, cursor_columns=("ID",), schema_evidence_id="schema-test-001",
        )
        self.assertNotEqual(first, second)

    def test_durable_commit_is_idempotent_and_conflicting_rows_roll_back(self):
        with TemporaryDirectory() as tmp:
            store = DurablePaginationStore(Path(tmp) / "checkpoint.sqlite3")
            checkpoint = KeysetCheckpoint(
                cursor_columns=("ID",), scope_id=self.scope_id, after_values=(1,),
                pages_completed=1, rows_seen=1, scope_complete=False,
            )
            store.commit_page([{"ID": 1, "MATERIAL": "M1"}], checkpoint)
            store.commit_page([{"ID": 1, "MATERIAL": "M1"}], checkpoint)
            self.assertEqual(store.count_rows(self.scope_id), 1)
            with self.assertRaisesRegex(PaginationContractError, "conflicting row data"):
                store.commit_page([{"ID": 1, "MATERIAL": "DIFFERENT"}], checkpoint)
            self.assertEqual(store.count_rows(self.scope_id), 1)
            self.assertEqual(store.load_checkpoint(self.scope_id), checkpoint)

    def test_corrupt_checkpoint_fails_closed(self):
        with TemporaryDirectory() as tmp:
            store = DurablePaginationStore(Path(tmp) / "checkpoint.sqlite3")
            with sqlite3.connect(store.path) as conn:
                conn.execute(
                    "INSERT INTO mr_checkpoints(scope_id, checkpoint_json) VALUES(?, ?)",
                    (self.scope_id, '{"cursor_columns":'),
                )
            with self.assertRaisesRegex(PaginationContractError, "malformed"):
                store.load_checkpoint(self.scope_id)


    def test_sqlite_backup_is_consistent_owner_only_and_restorable(self):
        with TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "active.sqlite3"
            backup_path = Path(tmp) / "backup" / "mr.sqlite3"
            store = DurablePaginationStore(source_path)
            checkpoint = KeysetCheckpoint(
                cursor_columns=("ID",),
                scope_id=self.scope_id,
                after_values=(2,),
                pages_completed=1,
                rows_seen=2,
                scope_complete=True,
            )
            expected_rows = [{"ID": 1, "VALUE": "one"}, {"ID": 2, "VALUE": "two"}]
            store.commit_page(expected_rows, checkpoint)

            result = store.backup_to(backup_path)
            self.assertEqual(result["integrity_check"], "ok")
            self.assertEqual(result["checkpoint_count"], 1)
            self.assertEqual(result["row_count"], 2)
            self.assertEqual(backup_path.stat().st_mode & 0o777, 0o600)

            verification = DurablePaginationStore.verify_backup(backup_path)
            self.assertEqual(verification["row_count"], 2)
            restored = DurablePaginationStore(backup_path)
            self.assertEqual(restored.load_checkpoint(self.scope_id), checkpoint)
            self.assertEqual(restored.read_rows(self.scope_id), expected_rows)
            self.assertEqual(store.read_rows(self.scope_id), expected_rows)

            with self.assertRaises(FileExistsError):
                store.backup_to(backup_path)

    def test_sqlite_backup_rejects_source_path_and_corrupt_backup(self):
        with TemporaryDirectory() as tmp:
            store = DurablePaginationStore(Path(tmp) / "active.sqlite3")
            with self.assertRaisesRegex(ValueError, "differ"):
                store.backup_to(store.path)
            corrupt = Path(tmp) / "corrupt.sqlite3"
            corrupt.write_bytes(b"not a sqlite database")
            with self.assertRaises((sqlite3.DatabaseError, PaginationContractError)):
                DurablePaginationStore.verify_backup(corrupt)



    def test_durable_store_accepts_null_cursor_rows_only_on_terminal_scope(self):
        with TemporaryDirectory() as tmp:
            store = DurablePaginationStore(Path(tmp) / "checkpoint.sqlite3")
            rows = [
                {"ZAEHLER": 7, "VCODE": "A"},
                {"ZAEHLER": None, "VCODE": "B"},
                {"ZAEHLER": None, "VCODE": "C"},
            ]
            checkpoint = KeysetCheckpoint(
                cursor_columns=("ZAEHLER",), scope_id=self.scope_id, after_values=(7,),
                pages_completed=1, rows_seen=3, scope_complete=True,
            )
            store.commit_page(rows, checkpoint)
            stored = store.read_rows(self.scope_id)
            self.assertEqual(store.count_rows(self.scope_id), 3)
            self.assertEqual(stored[0]["ZAEHLER"], 7)
            self.assertEqual(sum(row["ZAEHLER"] is None for row in stored), 2)
            self.assertEqual(store.load_checkpoint(self.scope_id), checkpoint)

    def test_durable_store_rejects_null_cursor_rows_on_incomplete_scope(self):
        with TemporaryDirectory() as tmp:
            store = DurablePaginationStore(Path(tmp) / "checkpoint.sqlite3")
            checkpoint = KeysetCheckpoint(
                cursor_columns=("ZAEHLER",), scope_id=self.scope_id, after_values=(7,),
                pages_completed=1, rows_seen=2, scope_complete=False,
            )
            with self.assertRaisesRegex(PaginationContractError, "incomplete scope"):
                store.commit_page(
                    [{"ZAEHLER": 7}, {"ZAEHLER": None}], checkpoint
                )
            self.assertEqual(store.count_rows(self.scope_id), 0)
            self.assertIsNone(store.load_checkpoint(self.scope_id))

if __name__ == "__main__":
    unittest.main()
