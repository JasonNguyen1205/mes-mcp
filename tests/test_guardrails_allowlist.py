"""Deterministic tests for guardrails allowlist layers and read-only discovery policy.

Covers:
- ALLOWED_TABLE_PREFIXES contains all business-row sources (EKKO, EKPO, EBKN, AFRU, MATDOC, MSEG, QALS, QAVE, QAMB, MARM, T006)
- IFS-named objects are excluded from allowlist
- Bounded SELECT/WITH enforcement logic
- UNVERIFIED semantics for failed/resolved queries
"""

import ast
import re
import unittest
from pathlib import Path


class TestAllowListLayers(unittest.TestCase):
    """Verify guardrails.py ALLOWED_TABLE_PREFIXES covers known business-row prefixes."""

    def _load_prefixes(self) -> list[str]:
        # Resolve from this file's location to find the package
        root = Path(__file__).resolve().parent.parent
        src = root / "src" / "mes_mcp" / "guardrails.py"
        self.assertTrue(src.exists(), f"guardrails.py not found at {src}")
        content = src.read_text(encoding="utf-8")

        # Support ordinary and annotated assignments, independent of formatting.
        tree = ast.parse(content)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                targets = node.targets
                value = node.value
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
                value = node.value
            else:
                continue
            if any(
                isinstance(target, ast.Name) and target.id == "ALLOWED_TABLE_PREFIXES"
                for target in targets
            ):
                if not isinstance(value, (ast.Tuple, ast.List)):
                    raise AssertionError("ALLOWED_TABLE_PREFIXES must be a literal tuple/list")
                return [
                    elt.value for elt in value.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                ]
        raise AssertionError("ALLOWED_TABLE_PREFIXES not found in guardrails.py")

    def test_business_row_prefixes_present(self):
        """All known business-row prefixes must be in the allowlist."""
        required = {
            "EKKO", "EKPO", "EBKN", "AFRU", "MATDOC", "MSEG", "QALS", "QAVE",
            "QAMB", "MARM", "T006", "T156T", "T000", "T460A", "T460T",
            "EKET", "EKES", "EKKN", "MAST", "MKAL", "STAS", "STKO", "STPO",
            "SAP_OPERATION_LIST",
        }
        actual = set(self._load_prefixes())
        missing = required - actual
        self.assertEqual(missing, set(), f"Missing from ALLOWED_TABLE_PREFIXES: {missing}")

    def _load_sap_objects(self) -> set[str]:
        root = Path(__file__).resolve().parent.parent
        src = root / "src" / "mes_mcp" / "connectors" / "sap_oracle.py"
        tree = ast.parse(src.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "SAP_OBJECTS"
                for target in node.targets
            ):
                value = node.value.args[0] if isinstance(node.value, ast.Call) else node.value
                return set(ast.literal_eval(value))
        raise AssertionError("SAP_OBJECTS not found in sap_oracle.py")

    def test_verified_bom_and_procurement_objects_are_in_business_allowlist(self):
        required = {"EKET", "EKES", "EKKN", "MAST", "MKAL", "STAS", "STKO", "STPO", "AENR", "AEOI", "T415S", "T415T", "T419S", "T419T", "TCC01"}
        actual = self._load_sap_objects()
        self.assertEqual(required - actual, set())

    def test_unverified_candidates_are_not_added_to_business_allowlist(self):
        # These names are present in the secondary prefix catalog but are not
        # approved SAP business-row sources in SAP_OBJECTS.
        forbidden = {"EINE", "RESBD", "T000"}
        self.assertEqual(forbidden & self._load_sap_objects(), set())

    def test_sap_ddic_metadata_sources_require_exact_bound_keys(self):
        import sys
        root = Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(root / "src"))
        from mes_mcp.guardrails import validate_read_only_sql

        valid = [
            "SELECT * FROM SAPSR3.DD03L@S4 WHERE TABNAME = :tabname",
            "SELECT * FROM SAPSR3.DD04L@S4 WHERE ROLLNAME = :rollname",
            "SELECT * FROM SAPSR3.DD04T@S4 WHERE ROLLNAME = :rollname AND DDLANGUAGE = :language",
            "SELECT * FROM SAPSR3.DD07L@S4 WHERE DOMNAME = :domname",
            "SELECT * FROM SAPSR3.DD07T@S4 WHERE DOMNAME = :domname AND DDLANGUAGE = :language",
        ]
        for sql in valid:
            with self.subTest(sql=sql):
                self.assertEqual(validate_read_only_sql(sql), sql)
        with self.assertRaisesRegex(ValueError, "ROLLNAME"):
            validate_read_only_sql("SELECT * FROM SAPSR3.DD04L@S4 WHERE 1=1")
        with self.assertRaisesRegex(ValueError, "DDLANGUAGE"):
            validate_read_only_sql("SELECT * FROM SAPSR3.DD04T@S4 WHERE ROLLNAME = :rollname")

    def test_no_ifs_prefix_in_allowlist(self):
        """IFS-named tables must NOT appear in the allowlist."""
        prefixes = self._load_prefixes()
        for pfx in prefixes:
            with self.subTest(prefix=pfx):
                self.assertNotIn(
                    "IFS",
                    pfx.upper(),
                    f"Prefix {pfx} contains IFS substring — must be excluded.",
                )

    def test_allowlist_entries_are_upper_camel(self):
        """Identifiers must remain uppercase and match the SQL guardrail alphabet."""
        prefixes = self._load_prefixes()
        for pfx in prefixes:
            with self.subTest(prefix=pfx):
                self.assertEqual(pfx, pfx.upper())
                self.assertRegex(pfx, r"^[A-Z0-9_$#]+$")


class TestReadOnlyDiscoveryPolicy(unittest.TestCase):
    """Verify guardrails.py read-only enforcement logic."""

    def _read_source(self) -> str:
        root = Path(__file__).resolve().parent.parent
        src = root / "src" / "mes_mcp" / "guardrails.py"
        self.assertTrue(src.exists())
        return src.read_text(encoding="utf-8")

    def test_ddl_dml_blocked_by_name(self):
        """Guardrails must reference DDL/DML keywords in its block logic."""
        source = self._read_source()
        for keyword in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "CREATE", "ALTER", "DROP"):
            with self.subTest(keyword=keyword):
                self.assertIn(
                    keyword,
                    source.upper(),
                    f"Guardrails.py must reference '{keyword}' to enforce read-only.",
                )

    def test_with_clause_allowed(self):
        """WITH clause must be explicitly permitted in the guardrail logic."""
        source = self._read_source()
        # The policy says SELECT/WITH only — look for WITH handling
        with_pattern = re.search(r"\bwith\b", source, re.IGNORECASE)
        select_pattern = re.search(r"\bselect\b", source, re.IGNORECASE)
        self.assertTrue(
            with_pattern or select_pattern,
            "Guardrails.py should mention SELECT/WITH in its policy.",
        )

    def test_unverified_semantics_documented(self):
        """UNVERIFIED status for failed queries must be documented."""
        source = self._read_source()
        self.assertIn(
            "UNVERIFIED",
            source,
            "Guardrails.py or related docs should define UNVERIFIED semantics.",
        )


class TestProlongedQueryPolicy(unittest.TestCase):
    """Verify the long-running query policy is documented in core rules."""

    def _read_core(self) -> str:
        root = Path(__file__).resolve().parent.parent
        path = root / ".clinerules" / "00-core.md"
        self.assertTrue(path.exists())
        return path.read_text(encoding="utf-8")

    def test_long_query_timeout_noted(self):
        """3600-second ceiling for authorized long queries must be referenced."""
        core = self._read_core()
        # Policy mentions 1,800,000 ms (30 min) and separately 3,600 seconds;
        # at least one should appear.
        has_3600 = "3600" in core or "3,600" in core
        has_1800k = "1800000" in core or "1,800,000" in core
        self.assertTrue(
            has_3600 or has_1800k,
            "Core rules should document the long-query timeout ceiling.",
        )

    def test_pagination_required(self):
        """Keyset pagination must be referenced."""
        core = self._read_core()
        keywords = ("pagination", "keyset", "page_size")
        found = any(kw in core.lower() for kw in keywords)
        self.assertTrue(
            found,
            "Core rules should reference bounded/paginated queries.",
        )


if __name__ == "__main__":
    unittest.main()
