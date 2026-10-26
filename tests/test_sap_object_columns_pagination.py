from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import object_columns as sap_object_columns


class SapObjectColumnsPaginationTests(unittest.TestCase):
    """Verify (name, after_column_id, page_size) is the cache key for sap_object_columns."""

    def test_ddic_cache_uses_after_column_id_and_page_size(self):
        """Second call with same name but different after_column_id/page_size must NOT return cached result."""
        call_count = 0

        def mock_rows(sql: str, binds: dict, **kw) -> list[dict]:
            nonlocal call_count
            call_count += 1
            if "DDIC" in sql or ("DD03L" in sql):
                # DDIC branch — return rows with COLUMN_ID > after_column_id
                after = int(binds.get("after_column_id", 0)) + 1
                return [{"COLUMN_ID": i, "FIELDNAME": f"F{i}"} for i in range(after, after + 3)]
            return []

        captured_sqls: list[str] = []

        def capture(sql: str, binds: dict, **kw) -> list[dict]:
            captured_sqls.append(sql)
            return mock_rows(sql, binds, **kw)

        # First call — DDIC path hits DB once (one _sap_rows call).
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            result1 = sap_object_columns(object_name="MARA", page_size=50)
        self.assertEqual(call_count, 1)  # one paginated DB round-trip
        first_sql = captured_sqls[0]

        # Second call with same object_name but different after_column_id — must NOT reuse cache.
        call_count = len(captured_sqls)
        captured_sqls.clear()

        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            result2 = sap_object_columns(object_name="MARA", page_size=50, after_column_id=100)
        # Must have issued new DB calls (cache miss on after_column_id).
        self.assertGreater(len(captured_sqls), 0, "Expected fresh DB round-trip for different after_column_id")

    def test_catalog_cache_independent_of_ddic(self):
        """Catalog metadata_source path must use its own cache key."""
        call_count = 0

        def mock_rows(sql: str, binds: dict, **kw) -> list[dict]:
            nonlocal call_count
            call_count += 1
            if "ALL_TAB_COLUMNS" in sql and "SAPSR3.DD03L" not in sql:
                # Catalog path — return one row.
                return [{"COLUMN_NAME": "MANDT", "DATA_TYPE": "CHAR"}]
            return []

        captured_sqls: list[str] = []

        def capture(sql: str, binds: dict, **kw) -> list[dict]:
            captured_sqls.append(sql)
            return mock_rows(sql, binds, **kw)

        # First call — catalog path hits DB.
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            result1 = sap_object_columns(object_name="MARA", metadata_source="catalog")
        self.assertGreater(len(captured_sqls), 0)

        # Second call same params — must reuse catalog cache (no new DB calls).
        captured_sqls.clear()
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=capture):
            result2 = sap_object_columns(object_name="MARA", metadata_source="catalog")
        self.assertEqual(len(captured_sqls), 0, "Expected cache hit for same catalog params")


if __name__ == "__main__":
    unittest.main()
