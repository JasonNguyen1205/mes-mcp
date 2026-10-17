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
        }
        for expected, query in cases.items():
            with self.subTest(source=expected):
                result = sap_knowledge_search(query, limit=20)
                self.assertIn(expected, {item["source"] for item in result["results"]})

    def test_sap_search_rejects_invalid_limits(self):
        with self.assertRaises(ValueError):
            sap_knowledge_search("procurement", limit=0)


if __name__ == "__main__":
    unittest.main()
