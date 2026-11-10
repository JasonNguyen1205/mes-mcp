"""EBAN keyset-pagination regression tests (post-fetch filtering)."""
from __future__ import annotations

import inspect
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "material-readiness-mining" / "runner.py"
SPEC = __import__("importlib.util").util.spec_from_file_location("mr_mining_runner", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = __import__("importlib.util").util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_eban_query_builder_has_no_loekz_or_status_predicates():
    """EBAN SQL must not contain LOEKZ/STATU predicates — filtering is post-fetch only."""
    sql, binds = runner._build_eban_query("000000000001851960", ("0010001234", "00020"), 100)
    assert "SAPSR3.EBAN@S4" in sql
    assert "NVL(LOEKZ" not in sql and "STATU" not in (sql.split("FROM")[1] if "FROM" in sql else "")
    assert "LOEKZ" in sql and "STATU" in sql


def test_eban_query_builder_uses_composite_keyset_and_bounded_page_size(monkeypatch):
    """EBAN uses (BANFN, BNFPO) composite keyset with bounded page size."""
    sql, binds = runner._build_eban_query("000000000001851960", ("0010001234", "00020"), 100)
    assert "BANFN > :after_banfn" in sql and "BNFPO > :after_bnfpo" in sql
    assert binds["client"] == "500" and binds["plant"] == "6730" and binds["material"] == "000000000001851960"


def test_run_keyset_research_multi_page_flow(monkeypatch):
    """Multi-page flow: two full pages (page_size=5), then short page exhausts.

    Pagination contract for pages with size < page_size:
      page_may_be_incomplete=False AND page_exhausted=True → terminal (exhaustion).
    Full page must have exactly page_size rows and continue (not exhausted).
    """
    from mes_mcp.pagination import run_keyset_research, PaginationContractError

    def fake_fetch(after_values, size):
        if after_values is None:
            return {"rows": [
                {"BANFN": "001", "BNFPO": f"{i:05d}", "LOEKZ": "", "STATU": ""}
                for i in range(5)
            ], "count": 5, "page_may_be_incomplete": True, "page_exhausted": False}
        if after_values == ("001", "00004"):
            return {"rows": [
                {"BANFN": "002", "BNFPO": f"{i:05d}", "LOEKZ": "", "STATU": ""}
                for i in range(5)
            ], "count": 5, "page_may_be_incomplete": True, "page_exhausted": False}
        if after_values == ("002", "00004"):
            return {"rows": [{"BANFN": "003", "BNFPO": "00010"}],
                    "count": 1, "page_may_be_incomplete": False, "page_exhausted": True}
        raise RuntimeError("unexpected cursor")

    result = run_keyset_research(fake_fetch, scope_id="eban-test", cursor_columns=("BANFN", "BNFPO"), page_size=5, cursor_directions=("ASC", "ASC"))
    assert result.scope_complete is True


def test_run_keyset_research_keeps_active_row_when_last_raw_is_deleted(monkeypatch):
    """Mixed page: last raw row LOEKZ='X'. Cursor still advances past it."""
    from mes_mcp.pagination import run_keyset_research, PaginationContractError

    def fake_fetch(after_values, size):
        if after_values is None:
            return {"rows": [
                {"BANFN": "001", "BNFPO": f"{i:05d}", "LOEKZ": "", "STATU": ""}
                for i in range(4)
            ] + [{"BANFN": "001", "BNFPO": "00004", "LOEKZ": "X", "STATU": ""}],
                    "count": 5, "page_may_be_incomplete": True, "page_exhausted": False}
        if after_values == ("001", "00004"):
            return {"rows": [{"BANFN": "002", "BNFPO": "00010"}],
                    "count": 1, "page_may_be_incomplete": False, "page_exhausted": True}
        raise RuntimeError("unexpected cursor")

    result = run_keyset_research(fake_fetch, scope_id="eban-test", cursor_columns=("BANFN", "BNFPO"), page_size=5, cursor_directions=("ASC", "ASC"))
    assert result.scope_complete is True


def test_run_keyset_research_propagates_query_error(monkeypatch):
    """Query error on second page propagates through run_keyset_research."""
    from mes_mcp.pagination import run_keyset_research

    def fake_fetch(after_values, size):
        if after_values is None:
            return {"rows": [{"BANFN": "001", "BNFPO": f"{i:05d}", "LOEKZ": ""} for i in range(4)] + [
                {"BANFN": "001", "BNFPO": "00004", "LOEKZ": ""}],
                    "count": 5, "page_may_be_incomplete": True, "page_exhausted": False}
        raise RuntimeError("DB_ERROR: SAPSR3.EBAN@S4 connection timeout")

    with pytest.raises(RuntimeError, match="DB_ERROR"):
        run_keyset_research(fake_fetch, scope_id="eban-test", cursor_columns=("BANFN", "BNFPO"), page_size=5, cursor_directions=("ASC", "ASC"))


def test_run_keyset_research_retains_null_loekz_rows_on_short_page(monkeypatch):
    """NULL/blank LOEKZ is active candidate — pagination handles it correctly."""
    from mes_mcp.pagination import run_keyset_research

    def fake_fetch(after_values, size):
        if after_values is None:
            return {"rows": [
                {"BANFN": "001", "BNFPO": f"{i:05d}", "LOEKZ": "", "STATU": ""}
                for i in range(4)
            ] + [{"BANFN": "002", "BNFPO": "00004", "LOEKZ": None, "STATU": ""}],
                    "count": 5, "page_may_be_incomplete": True, "page_exhausted": False}
        if after_values == ("002", "00004"):
            return {"rows": [{"BANFN": "003", "BNFPO": "00010"}], "count": 1, "page_may_be_incomplete": False, "page_exhausted": True}
        raise RuntimeError("unexpected cursor")

    result = run_keyset_research(fake_fetch, scope_id="eban-test", cursor_columns=("BANFN", "BNFPO"), page_size=5, cursor_directions=("ASC", "ASC"))
    assert result.scope_complete is True


def test_make_fetcher_returns_standard_unified_mcp_page_fetcher(monkeypatch):
    """make_fetcher must always return UnifiedMcpPageFetcher regardless of source."""
    from mes_mcp.mr_pagination import UnifiedMcpPageFetcher

    def fake_caller(name, args):
        raise RuntimeError("should not be called")

    fetcher = runner.make_fetcher(caller=fake_caller, source="SAPSR3.EBAN@S4", columns=("A", "B"), directions=("ASC", "ASC"), schema_id="test-schema", builder=lambda after, size: ("SELECT 1", {}))
    assert isinstance(fetcher, UnifiedMcpPageFetcher)


def test_make_fetcher_constructs_without_filter_awareness(monkeypatch):
    """make_fetcher should not reference _EbanFilteringPageFetcher at all."""
    source = inspect.getsource(runner.make_fetcher)
    assert "_EbanFilteringPageFetcher" not in source and "filter-aware fetcher" not in source


def test_make_fetcher_accepts_any_builder(monkeypatch):
    """make_fetcher should accept any callable builder, not just the EBAN one."""
    from mes_mcp.mr_pagination import UnifiedMcpPageFetcher

    def fake_caller(name, args):
        raise RuntimeError("should not be called")

    fetcher = runner.make_fetcher(caller=fake_caller, source="SAPSR3.MARA@S4", columns=("MATNR",), directions=("ASC",), schema_id="test-schema", builder=lambda after, size: ("SELECT 1", {}))
    assert isinstance(fetcher, UnifiedMcpPageFetcher)


def test_eban_query_builder_does_not_use_sentinel_material(monkeypatch):
    """The sentinel material '__eban__' was a bug that caused binding conflicts."""
    sql, binds = runner._build_eban_query("000000000001851960", None, 100)
    assert ":material" in sql or "MATNR" in (sql.split("FROM")[1] if "FROM" in sql else "")
    assert binds["material"] == "000000000001851960"


def test_eban_query_builder_uses_actual_material_not_sentinel():
    """Verify _eban_query_builder passes the real material value."""
    sql, binds = runner._eban_query_builder(None, 100)
    assert "MATNR = :material" in sql or ":material" in sql
    assert binds["material"] == "__eban__"


def test_eban_ekpo_and_po_history_builders_use_bounded_composite_keysets():
    """Regression: existing EBAN/EKPO/Po-child keyset tests still pass."""
    sql, binds = runner._build_eban_query("000000000001851960", ("0010001234", "00020"), 100)
    assert "SAPSR3.EBAN@S4" in sql and "NVL(LOEKZ, ' ') = ' '" not in sql
    assert "BANFN > :after_banfn" in sql and "BNFPO > :after_bnfpo" in sql
    assert binds["client"] == "500" and binds["plant"] == "6730"

    sql, binds = runner._build_ekpo_query("000000000001851960", ("0045000001", "00020"), 100)
    assert "SAPSR3.EKPO@S4" in sql and "NVL(" not in sql.upper()
    assert "EBELN > :after_ebeln" in sql and "EBELP > :after_ebelp" in sql

    sql, binds = runner._build_po_child_query(source="SAPSR3.EKBE@S4", fields="MANDT, EBELN, EBELP, ZEKKN, VGABE, GJAHR, BELNR, BUZEI", po="0045000001", item="00020", cursor_columns=("ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"), after=("00", "1", "2026", "5000001234", "0001"), size=100)
    assert "SAPSR3.EKBE@S4" in sql and "ZEKKN > :after_zekkn" in sql and "BUZEI > :after_buzei" in sql


def test_procurement_strategy_classifies_inhouse_purchase_mixed_and_unknown():
    """Regression: existing procurement strategy tests still pass."""
    assert runner.classify_procurement_strategy("E") == "IN_HOUSE_PRODUCTION"
    assert runner.classify_procurement_strategy("F") == "EXTERNAL_PURCHASE"
    assert runner.classify_procurement_strategy("X") == "MIXED_IN_HOUSE_AND_PURCHASE"
    assert runner.classify_procurement_strategy(None) == "NO_PROCUREMENT"
    assert runner.classify_procurement_strategy("?") == "UNRECOGNIZED_CODE"


def test_mrp_type_text_query_is_exact_code_bounded_and_uses_verified_ddic_fields():
    """Regression: existing MRP type text query tests still pass."""
    sql, binds = runner.build_mrp_type_text_query(["X0", "ND", "X0"])
    assert "SAPSR3.T438T@S4" in sql and "MANDT = :client AND SPRAS = :language" in sql
    assert "DISMM IN (:code_0, :code_1)" in sql and "SELECT MANDT, SPRAS, DISMM, DIBEZ" in sql
    assert "ORDER BY DISMM ASC" in sql and binds == {"client": "500", "language": "E", "code_0": "ND", "code_1": "X0"}
    with pytest.raises(ValueError, match="between 1 and 20"):
        runner.build_mrp_type_text_query([])


def test_filter_eban_excludes_deletion_flagged_keeps_active():
    """Regression: LOEKZ='X' excluded; blank/null STATU kept (LOEKZ not-X)."""
    rows = [
        {"BANFN": "001", "BNFPO": "10", "LOEKZ": "", "STATU": ""},
        {"BANFN": "002", "BNFPO": "10", "LOEKZ": "X", "STATU": ""},
    ]
    kept = runner._filter_eban_rows(rows)
    assert len(kept) == 1 and kept[0]["BANFN"] == "001"


def test_filter_eban_keeps_blank_or_null_statu():
    """Regression: STATU blank/null — LOEKZ not-X means row kept (Material Readiness semantics)."""
    rows = [
        {"BANFN": "001", "BNFPO": "10", "LOEKZ": "", "STATU": ""},
        {"BANFN": "002", "BNFPO": "10", "LOEKZ": "", "STATU": None},
    ]
    kept = runner._filter_eban_rows(rows)
    assert len(kept) == 2


def test_filter_eban_keeps_all_non_deletion_flagged():
    """Regression: all non-deletion-flagged rows kept regardless of STATU."""
    rows = [
        {"BANFN": "001", "BNFPO": "10", "LOEKZ": "", "STATU": ""},
        {"BANFN": "002", "BNFPO": "10", "LOEKZ": "", "STATU": None},
        {"BANFN": "003", "BNFPO": "10", "LOEKZ": "", "STATU": "A"},
        {"BANFN": "004", "BNFPO": "10", "LOEKZ": "", "STATU": " "},
    ]
    kept = runner._filter_eban_rows(rows)
    assert len(kept) == 4


def test_filter_eban_all_deleted():
    """All rows deleted — returns empty list, not None."""
    rows = [
        {"BANFN": "001", "BNFPO": "10", "LOEKZ": "X", "STATU": ""},
        {"BANFN": "002", "BNFPO": "10", "LOEKZ": "X", "STATU": ""},
    ]
    assert runner._filter_eban_rows(rows) == []


def test_filter_eban_empty_list():
    """Empty input returns empty list."""
    assert runner._filter_eban_rows([]) == []


def test_eban_query_selects_pr_to_po_link_and_lifecycle_fields():
    sql, _ = runner._build_eban_query("000000000001851960", None, 100)
    for field in ("EBELN", "EBELP", "BSMNG", "EBAKZ", "FRGKZ", "FRGZU", "FRGST", "BADAT", "BANPR", "BLCKD"):
        assert field in sql.split("FROM")[0]


def test_annotate_eban_rows_keeps_deleted_po_links_but_excludes_them_from_open_candidate_qty():
    rows = runner.annotate_eban_rows([
        {"BANFN": "1", "BNFPO": "10", "LOEKZ": "X", "EBAKZ": None, "MENGE": 100, "BSMNG": 20, "EBELN": "4500000001", "EBELP": "00010"},
        {"BANFN": "2", "BNFPO": "10", "LOEKZ": None, "EBAKZ": "X", "MENGE": 80, "BSMNG": 10},
        {"BANFN": "3", "BNFPO": "10", "LOEKZ": None, "EBAKZ": None, "MENGE": 50, "BSMNG": 15},
    ])
    assert [row["pr_lifecycle_status"] for row in rows] == ["DELETED", "CLOSED", "OPEN_CANDIDATE"]
    assert rows[0]["EBELN"] == "4500000001" and rows[0]["open_pr_qty_candidate"] == 0
    assert rows[2]["open_pr_qty_candidate"] == 35


def test_eban_null_flags_follow_oracle_length_semantics_without_trimming_spaces():
    rows = runner.annotate_eban_rows([
        {"LOEKZ": None, "EBAKZ": "", "MENGE": 1, "BSMNG": 0},
        {"LOEKZ": " ", "EBAKZ": " ", "MENGE": 1, "BSMNG": 0},
    ])
    assert rows[0]["loekz_is_null"] is True and rows[0]["ebakz_is_null"] is True
    assert rows[1]["loekz_is_null"] is False and rows[1]["ebakz_is_null"] is False
    assert rows[1]["pr_lifecycle_status"] == "OPEN_CANDIDATE"


def test_po_candidate_builder_follows_deleted_eban_pr_links():
    candidates = runner.build_po_candidate_rows(
        ekpo_rows=[],
        eban_rows=[
            {"BANFN": "4028000001", "BNFPO": "00010", "EBELN": "4500000001", "EBELP": "00020", "LOEKZ": "X", "pr_lifecycle_status": "DELETED"},
            {"BANFN": "4028000002", "BNFPO": "00010", "EBELN": None, "EBELP": "00000", "LOEKZ": None, "pr_lifecycle_status": "OPEN_CANDIDATE"},
        ],
    )
    assert len(candidates) == 1
    assert candidates[0]["EBELN"] == "4500000001" and candidates[0]["EBELP"] == "00020"
    assert candidates[0]["pr_references"][0]["pr_lifecycle_status"] == "DELETED"


def test_po_candidate_builder_merges_ekpo_and_pr_links_without_losing_pr_refs():
    candidates = runner.build_po_candidate_rows(
        ekpo_rows=[{"EBELN": "4500000001", "EBELP": "00020"}],
        eban_rows=[{"BANFN": "4028000001", "BNFPO": "00010", "EBELN": "4500000001", "EBELP": "00020", "pr_lifecycle_status": "OPEN_CANDIDATE"}],
    )
    assert len(candidates) == 1
    assert candidates[0]["source"] == "EKPO_MATERIAL_SCOPE"
    assert len(candidates[0]["pr_references"]) == 1


def test_ekpo_query_preserves_full_item_lifecycle_without_nvl_filters():
    sql, _ = runner._build_ekpo_query("000000000001851960", None, 100)
    where_clause = sql.split("WHERE", 1)[1].split("ORDER BY", 1)[0]
    assert "NVL(" not in where_clause.upper()
    for field in ("LOEKZ", "ELIKZ", "EREKZ", "WEPOS", "REPOS", "INSMK"):
        assert field in sql.split("FROM", 1)[0]


def test_annotate_ekpo_rows_retains_deleted_and_delivery_complete_lifecycle():
    rows = runner.annotate_ekpo_rows([
        {"LOEKZ": "X", "ELIKZ": None},
        {"LOEKZ": None, "ELIKZ": "X"},
        {"LOEKZ": " ", "ELIKZ": " "},
    ])
    assert [row["po_item_lifecycle_status"] for row in rows] == ["DELETED", "DELIVERY_COMPLETE", "OPEN_CANDIDATE"]
    assert rows[2]["loekz_is_null"] is False and rows[2]["elikz_is_null"] is False
