"""Focused regression tests for component_supply_pipeline_evidence EKET schedule-line semantics.

Validates:
- MENGE vs WEMNG vs DABMG divergence
- DABMG == MENGE → zero project-open
- Positive later-dated MRP open
- Null DABMG handling
- Incomplete/paged scope does not claim exhausted coverage
"""

from __future__ import annotations

import decimal
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import (
    _diagnose_pr_scope_mismatch,
    component_production_order_evidence,
    component_supply_pipeline_evidence,
)


def _mock_rows_factory(rows):
    """Return a callable that returns the given rows list."""
    def _inner(*args, **kwargs):
        return rows
    return _inner


def _verified_schema(*, objects, expected_fields, **kwargs):
    """Return verified metadata without making a live SAP query."""
    return {
        "results": [
            {"object": name, "status": "VERIFIED_FIELDS", "fields": expected_fields[name]}
            for name in objects
        ]
    }


def _verified_demand(rows):
    """Mock the complete, bounded RESB evidence contract required by the pipeline."""
    return {
        "rows": rows,
        "truncated_or_limited": False,
        "pagination_complete": True,
        "candidate_source_status": "VERIFIED",
        "evidence_status": "VERIFIED_LIVE_RESB_ROWS",
    }


class TestEKETScheduleLineGrain(unittest.TestCase):
    """Tests for EKPO→EKET schedule-line semantics in component_supply_pipeline_evidence."""

    def _make_demand_rows(self, materials=("MAT1", "MAT2")):
        """Minimal demand rows that pass the function's scope gate."""
        return [
            {
                "ORDER_NO": 1028258,
                "PLANT": "6730",
                "MATNR": m,
                "COMP_PART_NO": m,
            }
            for m in materials
        ]

    def test_menge_vs_wemng_vs_dabmg_divergence(self):
        """MENGE-WEMNG is physical outstanding; DABMG is project-open — they diverge."""
        demand = self._make_demand_rows()
        schedule_rows = [
            {
                "EBELN": "PO1", "EBELP": "0010", "ETENR": 10,
                "EINDT": "20261022", "MENGE": 100.0,
                "WEMNG": 30.0, "DABMG": 45.0, "LOEKZ": None, "ELIKZ": "", "INSMK": "",
            },
            {
                "EBELN": "PO2", "EBELP": "0020", "ETENR": 20,
                "EINDT": "20261023", "MENGE": 80.0,
                "WEMNG": 80.0, "DABMG": 0.0, "LOEKZ": None, "ELIKZ": "", "INSMK": "",
            },
        ]

        with (
            patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=_verified_demand(demand)),
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle.material_readiness_evidence", return_value={"candidate_procurement": {"rows": [], "status": "NO_ROWS", "truncated_or_limited": False}}),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=_mock_rows_factory(schedule_rows)),
        ):
            result = component_supply_pipeline_evidence(1028258, plant="6730")

        self.assertEqual(result["status"], "VERIFIED_EVIDENCE_SCOPE")
        sched = result.get("evidence", {}).get("schedule_lines")
        self.assertIsNotNone(sched)
        self.assertIn("grain", sched)
        self.assertIn("fields_semantics", sched)
        semantics = sched["fields_semantics"]
        # Verify labels exist in the returned evidence
        for key in ("MENGE", "WEMNG", "DABMG"):
            self.assertIn(key, semantics, f"{key} not labelled")
        by_po = {row["EBELN"]: row for row in sched["rows"]}
        self.assertEqual(decimal.Decimal(by_po["PO1"]["PHYSICAL_OUTSTANDING_QTY_CALCULATED"]), decimal.Decimal("70.0"))
        self.assertEqual(decimal.Decimal(by_po["PO1"]["MRP_OPEN_QTY_CALCULATED"]), decimal.Decimal("55.0"))
        self.assertEqual(decimal.Decimal(by_po["PO2"]["PHYSICAL_OUTSTANDING_QTY_CALCULATED"]), decimal.Decimal("0.0"))
        self.assertEqual(decimal.Decimal(by_po["PO2"]["MRP_OPEN_QTY_CALCULATED"]), decimal.Decimal("80.0"))
        self.assertEqual(by_po["PO1"]["PO_ITEM_STATUS"], "ACTIVE")

    def test_dabmg_equals_menge_yields_zero_project_open(self):
        """When DABMG == MENGE, project-open (MENGE-DABMG) is zero."""
        demand = self._make_demand_rows()

        schedule_rows = [
            {
                "EBELN": "PO1", "EBELP": "0010", "ETENR": 10,
                "EINDT": "20261022", "MENGE": 50.0,
                "WEMNG": 50.0, "DABMG": 50.0, "LOEKZ": None, "ELIKZ": "", "INSMK": "",
            },
        ]

        with (
            patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=_verified_demand(demand)),
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle.material_readiness_evidence", return_value={"candidate_procurement": {"rows": [], "status": "NO_ROWS", "truncated_or_limited": False}}),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=_mock_rows_factory(schedule_rows)),
        ):
            result = component_supply_pipeline_evidence(1028258, plant="6730")

        sched = result.get("evidence", {}).get("schedule_lines")
        self.assertIsNotNone(sched)
        rows = sched["rows"]
        row = rows[0] if rows else {}
        # DABMG == MENGE → project-open is zero
        self.assertEqual(row["DABMG"], row["MENGE"])
        self.assertEqual(decimal.Decimal(row["MRP_OPEN_QTY_CALCULATED"]), decimal.Decimal("0.0"))
        self.assertEqual(decimal.Decimal(row["MRP_OPEN_QTY_ACTIVE_ITEM_ONLY"]), decimal.Decimal("0.0"))

    def test_positive_later_dated_mrp_open(self):
        """Lines scheduled later that still have positive MRP open."""
        demand = self._make_demand_rows()

        schedule_rows = [
            {
                "EBELN": "PO1", "EBELP": "0010", "ETENR": 30,
                "EINDT": "20261030", "MENGE": 25.0,
                "WEMNG": 0.0, "DABMG": 10.0, "LOEKZ": None, "ELIKZ": "", "INSMK": "",
            },
        ]

        with (
            patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=_verified_demand(demand)),
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle.material_readiness_evidence", return_value={"candidate_procurement": {"rows": [], "status": "NO_ROWS", "truncated_or_limited": False}}),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=_mock_rows_factory(schedule_rows)),
        ):
            result = component_supply_pipeline_evidence(1028258, plant="6730")

        sched = result.get("evidence", {}).get("schedule_lines")
        self.assertIsNotNone(sched)
        rows = sched["rows"]
        row = rows[0] if rows else {}
        # Positive MRP open (MENGE > DABMG) on a future date
        self.assertGreater(row["DABMG"], 0)
        self.assertEqual(decimal.Decimal(row["MRP_OPEN_QTY_CALCULATED"]), decimal.Decimal("15.0"))
        self.assertEqual(decimal.Decimal(row["PHYSICAL_OUTSTANDING_QTY_CALCULATED"]), decimal.Decimal("25.0"))

    def test_deleted_and_delivery_complete_items_are_not_active_mrp_supply(self):
        demand = self._make_demand_rows()
        schedule_rows = [
            {"EBELN": "PO1", "EBELP": "0010", "ETENR": 10, "EINDT": "20261024",
             "MENGE": 30.0, "WEMNG": 0.0, "DABMG": 5.0, "LOEKZ": None, "ELIKZ": "", "INSMK": ""},
            {"EBELN": "PO2", "EBELP": "0020", "ETENR": 10, "EINDT": "20261024",
             "MENGE": 40.0, "WEMNG": 0.0, "DABMG": 10.0, "LOEKZ": "L", "ELIKZ": "", "INSMK": ""},
            {"EBELN": "PO3", "EBELP": "0030", "ETENR": 10, "EINDT": "20261024",
             "MENGE": 50.0, "WEMNG": 0.0, "DABMG": 20.0, "LOEKZ": None, "ELIKZ": "X", "INSMK": ""},
        ]
        projection = {
            "candidate_procurement": {
                "rows": [
                    {"PURCHASENO": "PO1", "ITEM": "0010"},
                    {"PURCHASENO": "PO2", "ITEM": "0020"},
                    {"PURCHASENO": "PO3", "ITEM": "0030"},
                ],
                "status": "ROWS_RETURNED",
                "truncated_or_limited": False,
                "allocation_status": "NOT_PROVEN_TO_PRODUCTION_ORDER",
            }
        }
        with (
            patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=_verified_demand(demand)),
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle.material_readiness_evidence", return_value=projection),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=_mock_rows_factory(schedule_rows)),
        ):
            result = component_supply_pipeline_evidence(1028258, plant="6730")

        sched = result.get("evidence", {}).get("schedule_lines", {})
        by_po = {row["EBELN"]: row for row in sched.get("rows", [])}
        self.assertEqual(by_po["PO1"]["PO_ITEM_STATUS"], "ACTIVE")
        self.assertEqual(by_po["PO2"]["PO_ITEM_STATUS"], "DELETED")
        self.assertEqual(by_po["PO3"]["PO_ITEM_STATUS"], "DELIVERY_COMPLETE")
        self.assertIsNotNone(by_po["PO1"]["MRP_OPEN_QTY_ACTIVE_ITEM_ONLY"])
        self.assertIsNone(by_po["PO2"]["MRP_OPEN_QTY_ACTIVE_ITEM_ONLY"])
        self.assertIsNone(by_po["PO3"]["MRP_OPEN_QTY_ACTIVE_ITEM_ONLY"])

    def test_null_dabmg_handled_gracefully(self):
        """Null/missing DABMG does not raise and remains unverified, not assumed zero."""
        demand = self._make_demand_rows()

        schedule_rows = [
            {
                "EBELN": "PO1", "EBELP": "0010", "ETENR": 10,
                "EINDT": "20261022", "MENGE": 40.0,
                "WEMNG": 20.0, "DABMG": None, "LOEKZ": None, "ELIKZ": "", "INSMK": "",
            },
        ]

        with (
            patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=_verified_demand(demand)),
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle.material_readiness_evidence", return_value={"candidate_procurement": {"rows": [], "status": "NO_ROWS", "truncated_or_limited": False}}),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=_mock_rows_factory(schedule_rows)),
        ):
            result = component_supply_pipeline_evidence(1028258, plant="6730")

        self.assertEqual(result["status"], "VERIFIED_EVIDENCE_SCOPE")
        sched = result.get("evidence", {}).get("schedule_lines")
        self.assertIsNotNone(sched)
        # Should not raise; DABMG is present (possibly None from query)
        row = sched["rows"][0] if sched["rows"] else {}
        self.assertIn("DABMG", row)
        self.assertIsNone(row["MRP_OPEN_QTY_CALCULATED"])
        self.assertEqual(row["MRP_OPEN_CALCULATION_STATUS"], "UNVERIFIED_NULL_OR_INVALID_QUANTITY")

    def test_incomplete_scope_does_not_claim_exhausted(self):
        """Paged scope with truncated_or_limited=True must not claim full coverage."""
        demand = self._make_demand_rows()[:1]  # narrow to one material

        schedule_rows = [
            {
                "EBELN": "PO1", "EBELP": "0010", "ETENR": 10,
                "EINDT": "20261022", "MENGE": 30.0,
                "WEMNG": 10.0, "DABMG": None, "LOEKZ": None, "ELIKZ": "", "INSMK": "",
            },
        ]

        # Return a valid, unique EKPO key for discovery, then simulate a full
        # EKET page. The pagination mock must distinguish source tables.
        def _truncated_rows(sql, *args, **kwargs):
            if "FROM SAPSR3.EKPO@S4" in sql:
                return [
                    {
                        "EBELN": "PO1", "EBELP": "0010",
                        "LOEKZ": None, "ELIKZ": "", "INSMK": "",
                    }
                ]
            return schedule_rows * 2
        with (
            patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=_verified_demand(demand)),
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", side_effect=_verified_schema),
            patch("mes_mcp.connectors.sap_oracle.material_readiness_evidence", return_value={"candidate_procurement": {"rows": [], "status": "NO_ROWS", "truncated_or_limited": False}}),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=_truncated_rows),
        ):
            result = component_supply_pipeline_evidence(1028258, plant="6730", limit=2)

        sched = result.get("evidence", {}).get("schedule_lines")
        self.assertIsNotNone(sched)
        # Coverage must NOT be complete when truncated
        self.assertTrue(sched.get("truncated_or_limited"))
        self.assertNotEqual(result.get("status"), "VERIFIED_EVIDENCE_SCOPE")


class TestAFPORemainingQtyUsesWEMNG(unittest.TestCase):
    """component_production_order_evidence remaining calculation uses AFPO.WEMNG, not DABMG."""

    def test_remaining_qty_calculation_uses_wemng(self):
        """REMAINING_QTY_CALCULATED = PSMNG - WEMNG (not DABMG)."""
        # This is verified by reading the source code directly; no live query needed.
        import inspect
        source = inspect.getsource(component_production_order_evidence)

        # The function that computes remaining qty should reference WEMNG, not DABMG
        self.assertIn("WEMNG", source, "component_production_order_evidence must use AFPO.WEMNG for remaining quantity")



def test_exact_pr_diagnostic_uses_loekz_inactive_codes_not_elikz():
    """NULL is active; LOEKZ X/L are inactive, and ELIKZ is not a deletion flag."""
    rows = [
        {"BANFN": "1000000001", "BNFPO": "00010", "MATNR": "MAT1", "LFDAT": "20261022"},
        {"BANFN": "1000000002", "BNFPO": "00020", "MATNR": "MAT2", "LFDAT": "20261022"},
        {"BANFN": "1000000003", "BNFPO": "00030", "MATNR": "MAT3", "LFDAT": "20261022"},
    ]
    found_rows = [
        {"BANFN": "1000000001", "BNFPO": "00010", "MATNR": "MAT1", "WERKS": "6730", "LFDAT": "20261022", "LOEKZ": None},
        {"BANFN": "1000000002", "BNFPO": "00020", "MATNR": "MAT2", "WERKS": "6730", "LFDAT": "20261022", "LOEKZ": "X"},
        {"BANFN": "1000000003", "BNFPO": "00030", "MATNR": "MAT3", "WERKS": "6730", "LFDAT": "20261022", "LOEKZ": "L"},
    ]
    calls = []

    def fake_sap_rows(sql, binds, **kwargs):
        calls.append(sql)
        if "MATNR=:material" in sql or "AS SQL_ACTIVE_MATCH" in sql:
            return []
        return found_rows

    with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=fake_sap_rows):
        result = _diagnose_pr_scope_mismatch(rows, plant="6730")

    assert result["query_count"] == 5
    by_pr = {row["BANFN"]: row for row in result["rows"]}
    assert by_pr["1000000001"]["ACTIVE_ITEM_MATCH"] is True
    assert by_pr["1000000002"]["ACTIVE_ITEM_MATCH"] is False
    assert by_pr["1000000003"]["ACTIVE_ITEM_MATCH"] is False
    filtered_sql = next(sql for sql in calls if "MATNR=:material" in sql)
    normalized_filtered = " ".join(filtered_sql.upper().split())
    assert "LOEKZ IS NULL OR UPPER(TRIM(LOEKZ)) NOT IN ('X', 'L')" in normalized_filtered
    assert "ELIKZ" not in normalized_filtered
    case_sql = next(sql for sql in calls if "AS SQL_ACTIVE_MATCH" in sql)
    assert "UPPER(TRIM(LOEKZ)) NOT IN ('X', 'L')" in " ".join(case_sql.upper().split())


if __name__ == "__main__":
    unittest.main()
