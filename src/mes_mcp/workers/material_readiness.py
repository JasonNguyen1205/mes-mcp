from __future__ import annotations

import math
from typing import Any

from .contracts import WorkerExecution, has_complete_source_metadata

REQUIRED_GATES = (
    "demand", "order_component_allocation", "eligible_stock", "goods_receipt_reversal",
    "issue_reconciliation", "supply_reconciliation", "qm_release", "uom", "need_date",
    "scope_completeness",
)


class MaterialReadinessWorker:
    """Evaluate a supplied, reconciled evidence packet without querying SAP/MES."""

    @staticmethod
    def _quantity(value: float | int | None) -> float | None:
        if value is None or isinstance(value, bool):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) and number >= 0 else None

    def run(
        self, *, order_no: str, material_no: str, demand_qty: float | int | None,
        eligible_supply_qty: float | int | None, uom: str | None,
        available_qty: float | int | None = None, allocated_qty: float | int | None = None,
        issued_qty: float | int | None = None, need_date_covered: bool | None,
        gates: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        execution = WorkerExecution.start()
        blockers: list[str] = []
        if not str(order_no or "").strip() or not str(material_no or "").strip():
            blockers.append("exact_order_and_material_identity_required")
        normalized_order = str(order_no or "").strip()
        normalized_material = str(material_no or "").strip()
        normalized_uom = str(uom or "").strip()
        if not normalized_uom:
            blockers.append("uom_missing")

        demand, supply = self._quantity(demand_qty), self._quantity(eligible_supply_qty)
        quantities_valid = demand is not None and supply is not None
        if not quantities_valid:
            blockers.append("validated_demand_and_eligible_supply_quantities_required")

        supporting: dict[str, float | None] = {}
        for name, value in (("available_qty", available_qty), ("allocated_qty", allocated_qty), ("issued_qty", issued_qty)):
            supporting[name] = self._quantity(value)
            if supporting[name] is None:
                blockers.append(f"{name}_not_separately_verified_or_invalid")
        if need_date_covered is not True:
            blockers.append("supply_by_need_date_not_verified")

        proofs = {
            "demand": ("demand_reconciled",),
            "order_component_allocation": ("allocation_confirmed",),
            "eligible_stock": ("stock_eligibility_verified",),
            "goods_receipt_reversal": ("net_of_reversals",),
            "issue_reconciliation": ("issued_qty_reconciled",),
            "supply_reconciliation": ("deduplicated", "order_allocated"),
            "qm_release": ("qm_release_verified",),
            "uom": ("conversion_verified",),
            "need_date": ("covered_by_need_date",),
            "scope_completeness": ("scope_closed",),
        }
        gate_results: dict[str, dict[str, Any]] = {}
        for name in REQUIRED_GATES:
            value = gates.get(name) if isinstance(gates, dict) else None
            identity_matches = (
                isinstance(value, dict)
                and str(value.get("order_no") or "").strip() == normalized_order
                and str(value.get("material_no") or "").strip() == normalized_material
            )
            passed = (
                isinstance(value, dict)
                and identity_matches
                and str(value.get("status") or "").upper() == "VERIFIED"
                and value.get("scope_complete") is True
                and value.get("read_only") is True
                and bool(str(value.get("source") or "").strip())
                and value.get("error") in (None, "")
                and has_complete_source_metadata(value)
                and all(value.get(key) is True for key in proofs[name])
            )
            gate_results[name] = {
                "status": "VERIFIED" if passed else "UNVERIFIED",
                "order_no": value.get("order_no") if isinstance(value, dict) else None,
                "material_no": value.get("material_no") if isinstance(value, dict) else None,
                "source": value.get("source") if isinstance(value, dict) else None,
                "observed_at": value.get("observed_at") if isinstance(value, dict) else None,
                "scope_id": value.get("scope_id") if isinstance(value, dict) else None,
                "row_count": value.get("row_count") if isinstance(value, dict) else None,
                "page_count": value.get("page_count") if isinstance(value, dict) else None,
                "snapshot_id": value.get("snapshot_id") if isinstance(value, dict) else None,
                "scope_complete": value.get("scope_complete") if isinstance(value, dict) else False,
                "read_only": value.get("read_only") if isinstance(value, dict) else False,
            }
            if not identity_matches:
                blockers.append(f"gate_scope_identity_mismatch:{name}")
            if not has_complete_source_metadata(value):
                blockers.append(f"gate_provenance_incomplete:{name}")
            if not passed:
                blockers.append(f"gate_not_verified:{name}")

        if blockers:
            verdict, status = "UNVERIFIED", "unverified"
        elif supply < demand:
            verdict, status = "SHORTAGE", "completed"
        else:
            verdict, status = "READY_FOR_RELEASE", "completed"
        shortage_qty = max(demand - supply, 0.0) if quantities_valid and verdict == "SHORTAGE" else None

        return execution.result(
            worker="material_readiness", status=status, verdict=verdict,
            summary="Material readiness evaluated from the supplied evidence packet; no live source was queried.",
            evidence=tuple({"gate": name, **value} for name, value in gate_results.items()),
            blockers=tuple(blockers),
            metrics={
                "order_no": order_no, "material_no": material_no,
                "demand_qty": demand, "eligible_supply_qty": supply,
                "available_qty": supporting["available_qty"], "allocated_qty": supporting["allocated_qty"],
                "issued_qty": supporting["issued_qty"], "uom": normalized_uom or None,
                "need_date_covered": need_date_covered, "shortage_qty": shortage_qty,
                "gates_passed": sum(item["status"] == "VERIFIED" for item in gate_results.values()),
                "gates_required": len(REQUIRED_GATES), "evidence_packet_source": "caller_supplied",
                "live_source_collection_performed": False, "sap_live_access_used": False,
                "production_writes": False,
            },
        )
