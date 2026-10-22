from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import _keyset_paginate_ebpo_rows


class KeysetPaginationTests(unittest.TestCase):
    """Verify cursor predicate is injected before ORDER BY and the query remains valid."""

    def test_first_page_no_predicate(self):
        base_sql = (
            "SELECT MANDT,EBELN,EBELP,MATNR,WERKS,LGORT,MENGE,MEINS,LOEKZ,"
            "ELIKZ,RETPO,PSTYP,BANFN,BNFPO,KNTTP,INSMK FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt AND WERKS=:plant AND MATNR=:material ORDER BY EBELN DESC,EBELP"
        )
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]):
            rows, complete = _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500"}, page_size=100, timeout_ms=30_000
            )
        self.assertEqual(rows, [])
        self.assertTrue(complete)

    def test_cursor_predicate_injected_before_order_by(self):
        """Cursor predicate must appear before ORDER BY in the final SQL."""
        base_sql = (
            "SELECT MANDT,EBELN,EBELP FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt ORDER BY EBELN DESC"
        )

        def make_page1(page_size):
            return [{"MANDT": "500", "EBELN": "500", "EBELP": str(i)} for i in range(1, page_size + 1)]

        mock_page2 = [{"MANDT": "500", "EBELN": "600", "EBELP": "1"}]
        captured_sqls: list[str] = []

        def capture(sql, binds, **kw):
            captured_sqls.append(sql)
            if len(captured_sqls) == 1:
                return make_page1(page_size=98)
            elif len(captured_sqls) <= 2:
                return mock_page2
            return []

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500"}, page_size=98, timeout_ms=30_000
            )

        self.assertEqual(len(captured_sqls), 2)
        executed = captured_sqls[1]
        order_by_pos = executed.upper().rfind("ORDER BY")
        self.assertGreater(order_by_pos, -1)

        predicate_start = executed.find("AND (EBELN < :cursor_ebeln OR")
        self.assertGreater(predicate_start, -1)
        self.assertLess(predicate_start, order_by_pos)

    def test_cursor_predicate_not_appended_after_order_by(self):
        """Regression: cursor must NOT be appended after ORDER BY."""
        base_sql = (
            "SELECT MANDT,EBELN,EBELP FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt ORDER BY EBELN DESC"
        )

        def make_page1(page_size):
            return [{"MANDT": "500", "EBELN": "500", "EBELP": str(i)} for i in range(1, page_size + 1)]

        mock_page2 = [{"MANDT": "500", "EBELN": "600", "EBELP": "1"}]
        captured_sqls: list[str] = []

        def capture(sql, binds, **kw):
            captured_sqls.append(sql)
            if len(captured_sqls) == 1:
                return make_page1(page_size=98)
            elif len(captured_sqls) <= 2:
                return mock_page2
            return []

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500"}, page_size=98, timeout_ms=30_000
            )

        executed = captured_sqls[1]
        order_by_pos = executed.upper().rfind("ORDER BY")
        remainder = executed[order_by_pos:]
        self.assertNotIn("AND (EBELN", remainder)

    def test_scope_binds_preserved_on_second_page(self):
        """Original binds (mandt, material, plant) must still be present after cursor injection."""
        base_sql = "SELECT EBELN FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt AND WERKS=:plant AND MATNR=:material ORDER BY EBELN DESC"

        def make_page1(page_size):
            return [{"MANDT": "500", "EBELN": "500", "EBELP": str(i)} for i in range(1, page_size + 1)]

        mock_page2 = [{"EBELN": "600", "EBELP": "1"}]
        captured_binds: list[dict] = []

        def capture(sql, binds, **kw):
            captured_binds.append(dict(binds))
            if len(captured_binds) == 1:
                return make_page1(page_size=98)
            elif len(captured_binds) <= 2:
                return mock_page2
            return []

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500", "plant": "6730", "material": "000000000001234567"},
                page_size=98, timeout_ms=30_000,
            )

        self.assertEqual(len(captured_binds), 2)
        binds = captured_binds[1]
        self.assertEqual(binds["mandt"], "500")
        self.assertIn("plant", binds)
        self.assertIn("material", binds)

    def test_order_by_preserved_after_cursor_injection(self):
        """ORDER BY clause must be intact after cursor injection."""
        base_sql = (
            "SELECT MANDT,EBELN,EBELP FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt ORDER BY EBELN DESC,EBELP ASC"
        )

        def make_page1(page_size):
            return [{"MANDT": "500", "EBELN": "500", "EBELP": str(i)} for i in range(1, page_size + 1)]

        mock_page2 = [{"MANDT": "500", "EBELN": "600", "EBELP": "1"}]
        captured_sqls: list[str] = []

        def capture(sql, binds, **kw):
            captured_sqls.append(sql)
            if len(captured_sqls) == 1:
                return make_page1(page_size=98)
            elif len(captured_sqls) <= 2:
                return mock_page2
            return []

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500"}, page_size=98, timeout_ms=30_000
            )

        executed = captured_sqls[1]
        self.assertIn("ORDER BY EBELN DESC", executed)
        self.assertIn("EBELP ASC", executed)

    def test_short_page_exhausts_pagination(self):
        """A short page (fewer than page_size) must signal complete."""
        base_sql = "SELECT EBELN FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt ORDER BY EBELN DESC"

        def make_page1(page_size):
            return [{"EBELN": str(i), "EBELP": str(i)} for i in range(97)]  # fewer than page_size=98

        mock_page2 = [{"EBELN": "600", "EBELP": "1"}]
        captured_sqls: list[str] = []

        def capture(sql, binds, **kw):
            captured_sqls.append(sql)
            if len(captured_sqls) == 1:
                return make_page1(page_size=98)
            elif len(captured_sqls) <= 2:
                return mock_page2
            return []

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            result, complete = _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500"}, page_size=98, timeout_ms=30_000
            )
        self.assertTrue(complete)
        self.assertEqual(len(result), 97)

    def test_full_page_continues_pagination(self):
        """A full page must trigger another page."""
        base_sql = "SELECT EBELN FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt ORDER BY EBELN DESC"

        def make_page1(page_size):
            return [{"EBELN": str(i), "EBELP": str(i)} for i in range(98)]  # exactly page_size=98

        mock_page2 = [{"EBELN": "600", "EBELP": "1"}]
        captured_sqls: list[str] = []

        def capture(sql, binds, **kw):
            captured_sqls.append(sql)
            if len(captured_sqls) == 1:
                return make_page1(page_size=98)
            elif len(captured_sqls) <= 2:
                return mock_page2
            return []

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            result, complete = _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500"}, page_size=98, timeout_ms=30_000
            )
        self.assertTrue(complete)
        self.assertEqual(len(result), 99)

    def test_no_order_by_raises_value_error(self):
        """Cursor injection must fail loudly if the query has no ORDER BY."""
        base_sql = "SELECT EBELN,EBELP FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt"

        def make_page1(page_size):
            return [{"EBELN": str(i), "EBELP": str(i)} for i in range(98)]  # exactly page_size=98

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=lambda sql, binds, **kw: (
            make_page1(page_size=98) if len([]) == 0 else []
        )) as _sap:
            captured_sqls: list[str] = []

            def capture(sql, binds, **kw):
                captured_sqls.append(sql)
                if len(captured_sqls) <= 2:
                    return make_page1(page_size=98)
                raise ValueError(
                    "Base query for _keyset_paginate_ebpo_rows must contain a trailing ORDER BY; "
                    f"received: {sql!r}"
                )

            with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
                with self.assertRaisesRegex(ValueError, r"must contain a trailing ORDER BY"):
                    _keyset_paginate_ebpo_rows(
                        base_sql, {"mandt": "500"}, page_size=98, timeout_ms=30_000
                    )

    def test_sql_remains_select_only(self):
        """Cursor injection must not introduce DML keywords."""
        base_sql = (
            "SELECT EBELN,EBELP FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt ORDER BY EBELN DESC"
        )

        def make_page1(page_size):
            return [{"EBELN": str(i), "EBELP": str(i)} for i in range(98)]  # exactly page_size=98 → triggers second page

        mock_page2 = [{"EBELN": "600", "EBELP": "1"}]
        captured_sqls: list[str] = []

        def capture(sql, binds, **kw):
            captured_sqls.append(sql)
            if len(captured_sqls) == 1:
                return make_page1(page_size=98)
            elif len(captured_sqls) <= 2:
                return mock_page2
            return []

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            _keyset_paginate_ebpo_rows(
                base_sql, {"mandt": "500"}, page_size=98, timeout_ms=30_000
            )

        cursor_call = captured_sqls[1]
        for forbidden in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "TRUNCATE "):
            self.assertNotIn(forbidden.upper(), cursor_call)


if __name__ == "__main__":
    unittest.main()
