from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mes_mcp.tools.sap import _sap_knowledge_search as sap_knowledge_search


class SapKnowledgeSearchTests(unittest.TestCase):
    def test_sap_documents_are_retrievable_from_sap_domain(self):
        cases = {
            "SAP_S4.md": "S4 DUMMY SAPSR3 database link",
            "SAP_MATERIAL_READINESS.md": "procurement material readiness ETD ETA WANTEDDATE",
            "SAP_CUSTOM_PO_TABLES.md": "custom PO schedule confirmation",
            "SAP_SHIPMENT_TRACEABILITY.md": "Box-HU Pallet-HU shipment",
            "MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md": "20261112T085920Z INCOMPLETE_RESUMABLE 1031075 1031102",
            "PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md": "PPDS ZTB_PPDS_HISTORY CREATE_DATE CREATE_TIME ITEM keyset",
        }
        for expected, query in cases.items():
            with self.subTest(source=expected):
                result = sap_knowledge_search(query, limit=20)
                self.assertIn(expected, {item["source"] for item in result["results"]})

    def test_admin_rule_is_prioritized_for_identity_and_date_queries(self):
        result = sap_knowledge_search(
            "SO ORDER_NO AUFNR leading zeros bridge identity GSTRP GLTRP GSTRS GLTRS",
            limit=20,
        )
        self.assertTrue(result["results"])
        self.assertEqual(result["results"][0]["source"], "mes/ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md")
        self.assertIn("same production order", result["results"][0]["text"].lower())
        admin_texts = [item["text"] for item in result["results"]
                       if item["source"] == "mes/ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md"]
        self.assertTrue(any("TRACE.MV_PP_ORDER" in text for text in admin_texts))

    def test_sap_search_rejects_invalid_limits(self):
        with self.assertRaises(ValueError):
            sap_knowledge_search("procurement", limit=0)


if __name__ == "__main__":
    unittest.main()
