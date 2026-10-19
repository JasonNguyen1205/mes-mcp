from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.tools.oracle_mes import _iter_rag_documents, _mes_rag_search, _sanitize_public_knowledge, _validate_mes_report_evidence


class MesRagSearchTests(unittest.TestCase):
    def test_new_markdown_knowledge_is_discovered_without_allowlist_edit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            mes = root / "mes"
            sap = root / "sap"
            mes.mkdir()
            sap.mkdir()
            guide = mes / "new_query_tuning_guide.md"
            guide.write_text("Oracle optimizer plan cardinality tuning", encoding="utf-8")
            (mes / "ignored.json").write_text("not indexed", encoding="utf-8")
            documents = _iter_rag_documents(root)
            self.assertIn(("mes", guide), documents)
            self.assertFalse(any(path.suffix == ".json" for _, path in documents))

    def test_operational_documents_are_retrievable(self):
        cases = {
            "MATERIAL_EXPORT_LOGIC.md": "material batch lot event ledger",
            "REPORTING_EVIDENCE_RULES.md": "evidence verified not found scope",
            "MES_ROUTING_AND_STATION_LOGIC.md": "MES routing station revision ICT",
            "FPY_PASS_FAIL_LOGIC.md": "FPY FIRST_TIME STATUS denominator",
            "SO_GENEALOGY_RULES.md": "production order relationships many-to-many genealogy",
            "ORACLE_SQL_PLSQL_ENGINEERING.md": "Oracle PL SQL schema metadata query optimization execution plan",
        }
        for expected_source, query in cases.items():
            with self.subTest(source=expected_source):
                result = _mes_rag_search(query, limit=20)
                sources = {item["source"] for item in result["results"]}
                self.assertIn(expected_source, sources)

    def test_current_so_aufnr_admin_rule_is_retrievable(self):
        result = _mes_rag_search(
            "SO ORDER_NO AUFNR leading zeros no bridge identity MV_PP_ORDER GSTRP GLTRP GSTRS GLTRS",
            limit=20,
        )
        sources = [item["source"] for item in result["results"]]
        self.assertIn("ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md", sources)
        rule = next(item for item in result["results"] if item["source"] == "ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md")
        rule_texts = [item["text"].lower() for item in result["results"]
                      if item["source"] == "ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md"]
        self.assertTrue(any("supersedes older knowledge" in text for text in rule_texts))
        self.assertTrue(any("trace.mv_pp_order" in text for text in rule_texts))

    def test_sap_uom_semantics_are_retrievable(self):
        result = _mes_rag_search(
            "SAP unit of measure T006 T006A MARM ST ST3 1000 pieces gram G conversion",
            limit=20,
        )
        sources = {item["source"] for item in result["results"]}
        self.assertIn("sap/SAP_UOM_SEMANTICS.md", sources)

    def test_material_readiness_case_and_policy_are_retrievable(self):
        result = _mes_rag_search(
            "47 requirement rows 37 components issue quantity zero PO projection UNVERIFIED",
            limit=20,
        )
        sources = {item["source"] for item in result["results"]}
        self.assertIn("sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md", sources)

        policy = _mes_rag_search("restricted historical ERP naming previous ERP output sanitizer", limit=20)
        policy_sources = {item["source"] for item in policy["results"]}
        self.assertIn("TERMINOLOGY_PRESENTATION_POLICY.md", policy_sources)

    def test_public_knowledge_masks_restricted_token_inside_identifier(self):
        token = ''.join(chr(code) for code in (73, 70, 83))
        result = _sanitize_public_knowledge("Source TRACE." + token + "_SHOP_MATERIAL_ALLOC")
        self.assertEqual(result, "Source previous ERP")
        self.assertNotIn(token.lower(), result.lower())

    def test_rag_search_rejects_invalid_limits(self):
        with self.assertRaises(ValueError):
            _mes_rag_search("routing", limit=0)

    def test_rag_results_include_source_section(self):
        result = _mes_rag_search("FPY FIRST_TIME denominator pass fail", limit=20)
        self.assertTrue(result["results"])
        self.assertTrue(all(item.get("source") and item.get("section") for item in result["results"]))

    def test_evidence_gate_blocks_missing_knowledge_or_oracle(self):
        claims = [
            {"claim": "FPY is 98%", "knowledge_refs": ["FPY_PASS_FAIL_LOGIC.md"], "oracle_refs": ["TRACE.DATA_HIGH_VOLTAGE"]},
            {"claim": "No rework exists", "knowledge_refs": [], "oracle_refs": []},
        ]
        result = _validate_mes_report_evidence(
            claims,
            [{"source": "FPY_PASS_FAIL_LOGIC.md"}],
            [{"source": "TRACE.DATA_HIGH_VOLTAGE"}],
        )
        self.assertEqual(result["gate"], "BLOCKED")
        self.assertEqual(result["blocked_claim_count"], 1)
        self.assertEqual(result["claims"][1]["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
