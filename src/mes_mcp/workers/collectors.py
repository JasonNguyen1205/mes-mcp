from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from ..mining.local_cline_dispatch import AuthenticatedLocalClineFixedPurposeCaller
from .material_readiness import REQUIRED_GATES


def _normalized_order_identifier(value: Any) -> str | None:
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{1,12}", text):
        return None
    return text.lstrip("0") or "0"


class MaterialReadinessEvidenceCollector:
    """Collect bounded exact-order SAP evidence through approved Local Cline bridges."""

    def __init__(
        self,
        caller: Callable[[str, Mapping[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self._caller = caller or AuthenticatedLocalClineFixedPurposeCaller()

    def collect(
        self,
        *,
        order_no: str,
        plant: str | None = None,
        limit: int = 200,
        checkpoint: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        exact_order = str(order_no or "").strip()
        if not re.fullmatch(r"\d{7,12}", exact_order):
            raise ValueError("order_no must be an exact 7- to 12-digit production order")
        if plant is not None and not re.fullmatch(r"\d{4}", str(plant).strip()):
            raise ValueError("plant must be an exact four-digit SAP plant")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")

        arguments: dict[str, Any] = {"order_no": exact_order, "limit": limit}
        if plant is not None:
            arguments["plant"] = str(plant).strip()
        response = self._caller("sap_material_readiness_evidence", arguments)
        if not isinstance(response, Mapping):
            raise ValueError("fixed-purpose SAP bridge returned no structured envelope")
        if (
            response.get("result_type") != "sap_material_readiness_evidence"
            or response.get("source_tool") != "sap_material_readiness_evidence"
            or not isinstance(response.get("result"), Mapping)
        ):
            raise ValueError("fixed-purpose SAP bridge provenance did not match the requested tool")

        source_result = dict(response["result"])
        workflow = source_result.get("workflow_checklist")
        workflow = workflow if isinstance(workflow, Mapping) else {}
        demand = source_result.get("component_demand")
        demand = demand if isinstance(demand, Mapping) else {}
        demand_rows = demand.get("rows")
        demand_rows = demand_rows if isinstance(demand_rows, list) else []
        demand_coverage = str(workflow.get("demand_coverage") or "UNVERIFIED").upper()
        so_calculation = source_result.get("so_calculation")
        so_calculation = so_calculation if isinstance(so_calculation, Mapping) else {}
        procurement = source_result.get("candidate_procurement")
        procurement = procurement if isinstance(procurement, Mapping) else {}

        demand_source = str(demand.get("source") or "")
        requested_order_identity = _normalized_order_identifier(exact_order)
        identity_mismatch_count = sum(
            1
            for row in demand_rows
            if not isinstance(row, Mapping)
            or _normalized_order_identifier(row.get("AUFNR")) != requested_order_identity
        )
        demand_identity_matches = identity_mismatch_count == 0
        collected_at = datetime.now(UTC).isoformat()
        resolved_plant = str(procurement.get("plant") or "").strip()
        requested_plant = str(plant or "").strip()
        plant_scope = resolved_plant or requested_plant or "AUTO"
        demand_scope_id = (
            f"SAPSR3.RESB@S4|AUFNR={exact_order}|PLANT={plant_scope}|LIMIT={limit}"
        )
        demand_complete = (
            demand_source == "SAPSR3.RESB@S4"
            and demand_coverage == "VERIFIED"
            and so_calculation.get("complete") is True
            and demand.get("pagination_complete") is True
            and demand.get("truncated_or_limited") is False
            and demand.get("identifier_resolution") == "VERIFIED_NORMALIZED_AUFNR"
            and demand_identity_matches
        )

        if checkpoint is not None:
            checkpoint(
                "stage:material_readiness_source_complete",
                {
                    "stage": "material_readiness_source_complete",
                    "source": demand_source,
                    "scope_id": demand_scope_id,
                    "observed_at": collected_at,
                    "row_count": len(demand_rows),
                    "pagination_pages": demand.get("pagination_pages"),
                    "pagination_page_size": demand.get("pagination_page_size"),
                    "scope_complete": demand_complete,
                    "pagination_mode": "fixed_purpose_bridge_internal_keyset",
                },
            )

        gates = {
            gate: {
                "status": "UNVERIFIED",
                "source": "sap_material_readiness_evidence",
                "scope_complete": False,
                "read_only": True,
                "proof_complete": False,
            }
            for gate in REQUIRED_GATES
        }
        blockers = [
            f"gate_requires_independent_proof:{gate}"
            for gate in REQUIRED_GATES
        ]
        blockers.append("fixed_purpose_sap_source_does_not_prove_all_readiness_gates")
        if not demand_identity_matches:
            blockers.append("component_demand_order_identity_mismatch")

        return {
            "collector": "material_readiness_evidence",
            "order_no": exact_order,
            "status": "unverified",
            "verdict": "UNVERIFIED",
            "summary": (
                "Collected exact-order SAP RESB component-demand and candidate-procurement "
                "evidence. This source is not sufficient to establish material readiness."
            ),
            "source_provenance": {
                "schema_version": str(response.get("schema_version") or "1.0"),
                "source_tool": "sap_material_readiness_evidence",
                "result_type": "sap_material_readiness_evidence",
                "order_no": exact_order,
                "plant": str(plant).strip() if plant is not None else None,
                "resolved_plant": procurement.get("plant"),
                "plant_resolution": procurement.get("plant_resolution"),
                "limit": limit,
                "collected_at": collected_at,
                "read_only": True,
            },
            "source_evidence": {
                "component_demand": {
                    "status": "VERIFIED" if demand_complete else "UNVERIFIED",
                    "scope_complete": demand_complete,
                    "read_only": True,
                    "source": demand_source,
                    "observed_at": collected_at,
                    "scope_id": demand_scope_id,
                    "row_count": len(demand_rows),
                    "error": None,
                    "source_coverage_status": demand_coverage,
                    "source_complete": so_calculation.get("complete") is True,
                    "order_identity_matches": demand_identity_matches,
                    "identity_mismatch_count": identity_mismatch_count,
                    "rows_returned": len(demand_rows),
                    "evidence": dict(demand),
                },
                "candidate_procurement": {
                    "source": str(procurement.get("source") or ""),
                    "coverage_complete": procurement.get("coverage_complete") is True,
                    "evidence": dict(procurement),
                },
                "fixed_purpose_source_result": source_result,
            },
            "gate_evidence": gates,
            "blockers": blockers,
            "read_only": True,
            "side_effects": False,
            "production_writes": False,
            "readiness_decision_permitted": False,
        }


class KanbanLayoutEvidenceCollector:
    """Collect bounded MES layout/equipment evidence through the approved Local Cline bridge."""

    SOURCE_TOOL = "oracle_mes_kanban_layout_evidence"
    EXPECTED_SOURCE = "LINECONTROL.PROD_LINE_LAYOUT + TRACE.SI_EQUIPMENT_PLAN"

    def __init__(
        self,
        caller: Callable[[str, Mapping[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self._caller = caller or AuthenticatedLocalClineFixedPurposeCaller()

    @staticmethod
    def _scope_evidence(
        name: str,
        source: str,
        result: Mapping[str, Any],
        requested_limit: int,
        source_status: str,
        scope_id: str,
        observed_at: str,
    ) -> dict[str, Any]:
        rows = result.get("rows")
        rows = rows if isinstance(rows, list) else []
        count = result.get("count")
        limit = result.get("limit")
        count_valid = (
            isinstance(count, int)
            and not isinstance(count, bool)
            and count == len(rows)
        )
        limit_valid = (
            isinstance(limit, int)
            and not isinstance(limit, bool)
            and limit == requested_limit
        )
        no_error = result.get("error") in (None, "")
        read_only = result.get("read_only") is True
        # The source query has no cursor. A full page may be truncated; only a
        # successful short page is treated as exhausted for its exact filter.
        complete = (
            source_status == "VERIFIED_QUERY"
            and read_only
            and no_error
            and count_valid
            and limit_valid
            and count < requested_limit
        )
        return {
            "source_name": name,
            "source": source,
            "status": "VERIFIED_SCOPE" if complete else "UNVERIFIED",
            "scope_complete": complete,
            "read_only": read_only,
            "observed_at": observed_at,
            "scope_id": scope_id,
            "row_count": len(rows),
            "limit": requested_limit,
            "error": result.get("error"),
            "evidence": dict(result),
        }

    def collect(
        self,
        *,
        order_no: str,
        part_no: str,
        limit: int = 500,
        checkpoint: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        exact_order = str(order_no or "").strip()
        exact_part = str(part_no or "").strip()
        if not re.fullmatch(r"\d{7,12}", exact_order):
            raise ValueError("order_no must be an exact 7- to 12-digit production order")
        if not re.fullmatch(r"[0-9A-Za-z_.-]{1,80}", exact_part):
            raise ValueError("part_no must contain 1 to 80 supported identifier characters")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")

        response = self._caller(
            self.SOURCE_TOOL,
            {"order_no": exact_order, "part_no": exact_part, "limit": limit},
        )
        if not isinstance(response, Mapping):
            raise ValueError("fixed-purpose MES bridge returned no structured envelope")
        if (
            response.get("result_type") != self.SOURCE_TOOL
            or response.get("source_tool") != self.SOURCE_TOOL
            or not isinstance(response.get("result"), Mapping)
        ):
            raise ValueError("fixed-purpose MES bridge provenance did not match the requested tool")

        source_result = dict(response["result"])
        if (
            source_result.get("source") != self.EXPECTED_SOURCE
            or source_result.get("read_only") is not True
        ):
            raise ValueError("MES layout source identity/read-only contract was not satisfied")
        source_status = str(source_result.get("status") or "UNVERIFIED").upper()
        layout = source_result.get("layout")
        equipment = source_result.get("equipment_plan")
        if not isinstance(layout, Mapping) or not isinstance(equipment, Mapping):
            raise ValueError("MES layout bridge omitted a required structured evidence section")

        collected_at = datetime.now(UTC).isoformat()
        scope_context = f"ORDER_NO={exact_order}|PART_NO={exact_part}|LIMIT={limit}"
        line_layout = self._scope_evidence(
            "line_layout",
            "LINECONTROL.PROD_LINE_LAYOUT",
            layout,
            limit,
            source_status,
            f"LINECONTROL.PROD_LINE_LAYOUT|{scope_context}",
            collected_at,
        )
        equipment_plan = self._scope_evidence(
            "equipment_plan",
            "TRACE.SI_EQUIPMENT_PLAN",
            equipment,
            limit,
            source_status,
            f"TRACE.SI_EQUIPMENT_PLAN|{scope_context}",
            collected_at,
        )
        if checkpoint is not None:
            for stage_name, evidence in (
                ("line_layout_source_complete", line_layout),
                ("equipment_plan_source_complete", equipment_plan),
            ):
                checkpoint(
                    f"stage:{stage_name}",
                    {
                        "stage": stage_name,
                        "source": evidence["source"],
                        "scope_id": evidence["scope_id"],
                        "observed_at": evidence["observed_at"],
                        "row_count": evidence["row_count"],
                        "scope_complete": evidence["scope_complete"],
                        "pagination_mode": "bounded_single_page_without_cursor",
                    },
                )
        complete = line_layout["scope_complete"] and equipment_plan["scope_complete"]
        return {
            "collector": "kanban_layout_evidence",
            "order_no": exact_order,
            "part_no": exact_part,
            "status": "verified" if complete else "unverified",
            "verdict": (
                "LAYOUT_EVIDENCE_VERIFIED_FOR_SCOPE"
                if complete
                else "LAYOUT_EVIDENCE_UNVERIFIED"
            ),
            "summary": (
                "Collected bounded MES Line Control layout and order equipment-plan evidence. "
                "Destination mapping remains a separate validation step."
            ),
            "source_provenance": {
                "schema_version": str(response.get("schema_version") or "1.0"),
                "source_tool": self.SOURCE_TOOL,
                "result_type": self.SOURCE_TOOL,
                "source": self.EXPECTED_SOURCE,
                "order_no": exact_order,
                "part_no": exact_part,
                "limit": limit,
                "collected_at": collected_at,
                "read_only": True,
            },
            "source_evidence": {
                "line_layout": line_layout,
                "equipment_plan": equipment_plan,
                "fixed_purpose_source_result": source_result,
            },
            "destination_mapping": {
                "status": "UNVERIFIED",
                "resolved": False,
                "note": (
                    "Layout/equipment rows are raw destination evidence only; "
                    "no station, work-center, validity, or material mapping is inferred."
                ),
            },
            "read_only": True,
            "side_effects": False,
            "production_writes": False,
            "kanban_cards_created": 0,
            "material_fulfillment_executed": False,
        }


class KanbanEvidenceCollector:
    """Assemble exact-order RESB demand and MES layout evidence for the Kanban worker."""

    def __init__(
        self,
        caller: Callable[[str, Mapping[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self._caller = caller or AuthenticatedLocalClineFixedPurposeCaller()

    def collect(
        self,
        *,
        contract: str,
        order_no: str,
        part_no: str,
        plant: str | None = None,
        release_no: str | None = None,
        sequence_no: str | None = None,
        demand_limit: int = 200,
        layout_limit: int = 500,
        checkpoint: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        exact_contract = str(contract or "").strip()
        exact_order = str(order_no or "").strip()
        exact_part = str(part_no or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,20}", exact_contract):
            raise ValueError("contract must contain 1 to 20 supported identifier characters")

        demand = MaterialReadinessEvidenceCollector(self._caller).collect(
            order_no=exact_order,
            plant=plant,
            limit=demand_limit,
            checkpoint=checkpoint,
        )
        layout = KanbanLayoutEvidenceCollector(self._caller).collect(
            order_no=exact_order,
            part_no=exact_part,
            limit=layout_limit,
            checkpoint=checkpoint,
        )

        demand_evidence = demand["source_evidence"]["component_demand"]
        layout_evidence = layout["source_evidence"]["line_layout"]
        layout_rows = layout_evidence["evidence"].get("rows", [])
        layout_rows = layout_rows if isinstance(layout_rows, list) else []
        demand_rows = demand_evidence["evidence"].get("rows", [])
        demand_rows = demand_rows if isinstance(demand_rows, list) else []

        requirements: list[dict[str, Any]] = []
        for index, row in enumerate(demand_rows):
            if not isinstance(row, Mapping):
                continue
            material_no = str(row.get("MATNR") or "").strip()
            component_code = str(row.get("COMP_PART_NO") or "").strip()
            candidate_matches = []
            if component_code:
                for layout_row in layout_rows:
                    if not isinstance(layout_row, Mapping):
                        continue
                    for field in ("COMPONENT_PART", "COMP_OPTIONAL_PART"):
                        if str(layout_row.get(field) or "").strip() == component_code:
                            candidate_matches.append(
                                {
                                    "match_field": field,
                                    "layout_row": dict(layout_row),
                                }
                            )
            aufnr = str(row.get("AUFNR") or "").strip()
            reservation = str(row.get("RSNUM") or "").strip()
            reservation_item = str(row.get("RSPOS") or "").strip()
            source_ref: dict[str, Any] = {"source": "SAPSR3.RESB@S4"}
            if aufnr and reservation and reservation_item:
                source_ref["key"] = f"{aufnr}:{reservation}:{reservation_item}"
            requirements.append(
                {
                    "material_no": material_no,
                    "required_qty": row.get("REQUIRED_QTY"),
                    "quantity_basis": "RAW_RESB_REQUIRED_QTY_NOT_NETTED_WITHDRAWALS",
                    "uom": row.get("UOM"),
                    "source_ref": source_ref,
                    "destination_evidence": {
                        "mapping_status": "UNVERIFIED",
                        "scope_complete": layout_evidence["scope_complete"],
                        "read_only": True,
                        "source": "LINECONTROL.PROD_LINE_LAYOUT",
                        "candidate_match_count": len(candidate_matches),
                        "candidate_matches": candidate_matches,
                        "mapping_rule": "EXACT_DISPLAY_CODE_CANDIDATE_ONLY; NOT A VERIFIED MATERIAL-TO-STATION MAPPING",
                    },
                }
            )

        order_identity = {
            "contract": exact_contract,
            "order_no": exact_order,
            "part_no": exact_part,
            "release_no": str(release_no or "").strip(),
            "sequence_no": str(sequence_no or "").strip(),
        }
        worker_input = {
            "order_identity": order_identity,
            "source_evidence": {
                "component_demand": demand_evidence,
                "line_layout": layout_evidence,
                "equipment_plan": layout["source_evidence"]["equipment_plan"],
            },
            "material_requirements": requirements,
        }
        source_complete = (
            demand_evidence.get("scope_complete") is True
            and layout_evidence.get("scope_complete") is True
        )
        if checkpoint is not None:
            checkpoint(
                "stage:kanban_worker_input_assembled",
                {
                    "stage": "kanban_worker_input_assembled",
                    "scope_id": f"CONTRACT={exact_contract}|ORDER_NO={exact_order}|PART_NO={exact_part}",
                    "observed_at": datetime.now(UTC).isoformat(),
                    "demand_row_count": len(demand_rows),
                    "layout_row_count": len(layout_rows),
                    "material_requirement_count": len(requirements),
                    "scope_complete": source_complete,
                },
            )
        return {
            "collector": "kanban_evidence",
            "status": "verified" if source_complete else "unverified",
            "verdict": (
                "SOURCE_EVIDENCE_VERIFIED_MAPPING_UNVERIFIED"
                if source_complete
                else "KANBAN_SOURCE_EVIDENCE_UNVERIFIED"
            ),
            "summary": (
                "Collected exact-order SAP RESB demand and MES layout/equipment evidence. "
                "Exact display-code matches are candidates only; destination mapping remains UNVERIFIED. "
                "Quantities preserve raw RESB REQUIRED_QTY and are not netted against withdrawals."
            ),
            "worker_input": worker_input,
            "source_provenance": {
                "demand": demand["source_provenance"],
                "layout": layout["source_provenance"],
            },
            "destination_mapping": {
                "status": "UNVERIFIED",
                "resolved": False,
                "candidate_match_count": sum(
                    item["destination_evidence"]["candidate_match_count"]
                    for item in requirements
                ),
            },
            "material_requirement_count": len(requirements),
            "read_only": True,
            "side_effects": False,
            "production_writes": False,
            "kanban_cards_created": 0,
            "material_fulfillment_executed": False,
        }
