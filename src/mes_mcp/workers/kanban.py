from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from .contracts import (
    WorkerExecution,
    has_complete_source_metadata,
    is_complete_read_only_source,
)


class KanbanEvidenceWorker:
    """Validate supplied MES evidence and build review-only Kanban candidates.

    Collection is delegated to approved fixed-purpose MES tools. This worker never
    connects to databases, SAP/S4, Line Control, or a Kanban API and never creates cards.
    """

    REQUIRED_SOURCES = ("component_demand", "line_layout")

    @staticmethod
    def _identity_key(identity: dict[str, Any]) -> dict[str, str]:
        keys = ("contract", "order_no", "release_no", "sequence_no", "part_no")
        return {key: str(identity.get(key) or "").strip() for key in keys}

    @staticmethod
    def _candidate_id(identity: dict[str, str], material_no: str, source_ref: Any) -> str:
        raw = json.dumps(
            {"identity": identity, "material_no": material_no, "source_ref": source_ref},
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def run(
        self,
        *,
        order_identity: dict[str, Any],
        source_evidence: dict[str, Any],
        material_requirements: list[dict[str, Any]],
    ) -> dict[str, Any]:
        execution = WorkerExecution.start()
        if not isinstance(order_identity, dict):
            order_identity = {}
        identity = self._identity_key(order_identity)
        blockers: list[str] = []
        if not isinstance(source_evidence, dict):
            source_evidence = {}
            blockers.append("source_evidence_must_be_an_object")
        if not isinstance(material_requirements, list):
            material_requirements = []
            blockers.append("material_requirements_must_be_a_list")
        if not identity["contract"] or not identity["order_no"] or not identity["part_no"]:
            blockers.append("exact_order_identity_requires_contract_order_no_and_part_no")
        for source in self.REQUIRED_SOURCES:
            if not is_complete_read_only_source(source_evidence.get(source)):
                blockers.append(f"source_not_complete_read_only:{source}")
        if not material_requirements:
            blockers.append("no_material_requirement_rows_supplied")

        candidates: list[dict[str, Any]] = []
        for index, item in enumerate(material_requirements):
            if not isinstance(item, dict):
                blockers.append(f"material_requirement_not_an_object:{index}")
                continue
            material_no = str(item.get("material_no") or "").strip()
            destination = item.get("destination_evidence") or {}
            if not isinstance(destination, dict):
                destination = {}
            mapping_status = str(destination.get("mapping_status") or "UNVERIFIED").upper()
            try:
                raw_qty = item.get("required_qty")
                if isinstance(raw_qty, bool):
                    raise ValueError("boolean quantity is invalid")
                required_qty = float(raw_qty)
                valid_qty = math.isfinite(required_qty) and required_qty >= 0
            except (TypeError, ValueError):
                required_qty, valid_qty = None, False
            item_blockers: list[str] = []
            if not material_no:
                item_blockers.append("material_no_missing")
            if not valid_qty:
                item_blockers.append("required_qty_missing_or_invalid")
            if not item.get("uom"):
                item_blockers.append("uom_missing")
            if mapping_status != "RESOLVED":
                item_blockers.append(f"destination_mapping:{mapping_status}")
            if (
                destination.get("scope_complete") is not True
                or destination.get("read_only") is not True
                or not str(destination.get("source") or "").strip()
                or destination.get("error") not in (None, "")
                or not has_complete_source_metadata(destination)
            ):
                item_blockers.append("destination_mapping_provenance_incomplete")
            source_ref = item.get("source_ref")
            source_ref_valid = (
                isinstance(source_ref, dict)
                and bool(str(source_ref.get("source") or "").strip())
                and any(source_ref.get(key) not in (None, "") for key in ("row", "key", "id"))
            )
            if not source_ref_valid:
                item_blockers.append("source_ref_requires_source_and_stable_row_key")
            try:
                candidate_id = self._candidate_id(identity, material_no, source_ref)
            except (TypeError, ValueError):
                candidate_id = self._candidate_id(identity, material_no, {"invalid_source_ref": True})
                item_blockers.append("source_ref_must_be_json_serializable")
            item_blockers.extend(blockers)
            candidates.append(
                {
                    "candidate_id": candidate_id,
                    "order_identity": {
                        "contract": identity["contract"],
                        "order_no": identity["order_no"],
                        "part_no": identity["part_no"],
                    },
                    "material_no": material_no,
                    "required_qty": required_qty,
                    "uom": item.get("uom"),
                    "destination_status": mapping_status,
                    "source_ref": source_ref,
                    "status": "BLOCKED" if item_blockers else "DRAFT_READY_FOR_REVIEW",
                    "blockers": sorted(set(item_blockers)),
                    "generation_allowed": False,
                    "side_effects": False,
                }
            )

        complete = bool(candidates) and not blockers and all(
            row["status"] != "BLOCKED" for row in candidates
        )
        source_summaries = []
        for name in self.REQUIRED_SOURCES:
            source_value = source_evidence.get(name)
            if not isinstance(source_value, dict):
                source_value = {}
            source_summaries.append({
                "source": name,
                "status": source_value.get("status"),
                "scope_complete": source_value.get("scope_complete"),
                "read_only": source_value.get("read_only"),
                "observed_at": source_value.get("observed_at"),
                "row_count": source_value.get("row_count"),
            })
        return execution.result(
            worker="kanban_evidence",
            status="completed" if complete else "unverified",
            verdict="CANDIDATES_READY_FOR_REVIEW" if complete else "KANBAN_EVIDENCE_UNVERIFIED",
            summary="Validated source evidence and built review-only Kanban candidates; no live cards were created.",
            evidence=tuple(source_summaries),
            blockers=tuple(
                sorted(set(blockers + [reason for row in candidates for reason in row["blockers"]]))
            ),
            metrics={
                "candidate_count": len(candidates),
                "blocked_count": sum(row["status"] == "BLOCKED" for row in candidates),
                "generation_allowed": False,
                "live_kanban_cards_created": 0,
                "material_fulfillment_executed": False,
                "candidates": candidates,
            },
        )
