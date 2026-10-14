from __future__ import annotations

import unittest

from mes_mcp.models.evidence import (
    EvidenceMatrix,
    EvidenceRef,
    ProductionIdentity,
    build_production_evidence,
)


class EvidenceModelTests(unittest.TestCase):
    def test_evidence_matrix_distinguishes_direct_activity_from_verified_production(self):
        matrix = EvidenceMatrix(actual_production=True)
        self.assertTrue(matrix.actual_production)
        self.assertFalse(matrix.actual_production_verified)

        verified = EvidenceMatrix(actual_production=True, genealogy=True)
        self.assertTrue(verified.actual_production_verified)

    def test_production_evidence_serializes_identity_matrix_and_provenance(self):
        evidence = build_production_evidence(
            identity=ProductionIdentity(
                contract="FVN",
                order_no="1028893",
                part_no="20003377",
                release_no=1,
                sequence_no=1,
            ),
            state="started",
            matrix=EvidenceMatrix(identity=True, actual_production=True),
            confidence="direct_order_evidence",
            provenance=(
                EvidenceRef(
                    kind="identity",
                    source="TRACE.SHOP_ORDER_HISTORY",
                    detail="SO identity lookup",
                ),
            ),
        )

        result = evidence.as_dict()

        self.assertEqual(result["identity"]["order_no"], "1028893")
        self.assertEqual(result["evidence_matrix"]["actual_production"], True)
        self.assertEqual(result["confidence"], "direct_order_evidence")
        self.assertEqual(
            result["provenance"][0]["source"],
            "TRACE.SHOP_ORDER_HISTORY",
        )


if __name__ == "__main__":
    unittest.main()
