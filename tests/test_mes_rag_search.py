from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.tools.oracle_mes import _mes_rag_search, _validate_mes_report_evidence


class MesRagSearchTests(unittest.TestCase):
    def test_operational_documents_are_retrievable(self):
        cases = {
            "MATERIAL_EXPORT_LOGIC.md": "material batch lot event ledger",
            "REPORTING_EVIDENCE_RULES.md": "evidence verified not found scope",
            "MES_ROUTING_AND_STATION_LOGIC.md": "MES routing station revision ICT",
            "FPY_PASS_FAIL_LOGIC.md": "FPY FIRST_TIME STATUS denominator",
            "SO_GENEALOGY_RULES.md": "production order relationships many-to-many genealogy",
        }
        for expected_source, query in cases.items():
            with self.subTest(source=expected_source):
                result = _mes_rag_search(query, limit=20)
                sources = {item["source"] for item in result["results"]}
                self.assertIn(expected_source, sources)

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
