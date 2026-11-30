from __future__ import annotations

import unittest
from unittest.mock import patch

from mes_mcp.connectors.oracle_mes import so_report


class OracleMesEvidenceContractTests(unittest.TestCase):
    @patch("mes_mcp.connectors.oracle_mes._rows")
    @patch("mes_mcp.connectors.oracle_mes.so_production_evidence")
    @patch("mes_mcp.connectors.oracle_mes.resolve_so_genealogy")
    @patch("mes_mcp.connectors.oracle_mes.resolve_so_routing")
    def test_so_report_exposes_typed_evidence_contract(
        self,
        routing,
        genealogy,
        production,
        rows,
    ):
        rows.return_value = [
            {
                "CONTRACT": "FVN",
                "ORDER_NO": "1028893",
                "PART_NO": "20003377",
                "RELEASE_NO": 1,
                "SEQUENCE_NO": 1,
                "IFS_VERSION": 1,
                "REVISED_QTY_DUE": 10,
                "CONFIRM": "Y",
                "LOT_BATCH": None,
            },
            {
                "SOURCE": "TRACE.FINISHED_GOOD_PS",
                "PACKED_ROWS": 0,
                "DISTINCT_UNITS": 0,
                "BOXES": 0,
                "PALLETS": 0,
            },
        ]
        routing.return_value = {
            "routing_verified": True,
            "operations": [{"operation_no": 10}],
            "scope_complete": True,
        }
        genealogy.return_value = {
            "verified": True,
            "truncated": False,
            "source_status": {"TRACE.MES_INTERNAL_UID": {"status": "rows", "truncated": False}},
        }
        production.return_value = {
            "actual_evidence_found": True,
            "sources": [{"source": "TRACE.DATA_ICT", "status": "rows"}],
            "source_errors": [],
        }

        result = so_report("1028893", "20003377")

        contract = result["evidence_contract"]
        self.assertEqual(contract["identity"]["order_no"], "1028893")
        self.assertTrue(contract["evidence_matrix"]["actual_production"])
        self.assertTrue(contract["evidence_matrix"]["genealogy"])
        self.assertEqual(contract["confidence"], "strong")
        self.assertTrue(result["page_exhausted"])
        self.assertTrue(result["scope_complete"])
        self.assertTrue(all(result["source_completeness"].values()))
        self.assertEqual(
            contract["provenance"][0]["source"],
            "TRACE.MV_PP_ORDER + TRACE.SHOP_ORDER_HISTORY",
        )


if __name__ == "__main__":
    unittest.main()
