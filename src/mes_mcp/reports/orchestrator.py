"""Source-neutral report planning, evidence classification and result assembly."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from .agents import validate_agent_tool_access
from .contracts import (
    EvidenceStatus,
    ReportEntityType,
    ReportRequest,
    ReportResult,
    ReportKind,
    ReportStatus,
    ReconciliationCategory,
    ReconciliationCheck,
    SourceProfile,
    SourceResult,
    build_source_policy,
    normalize_filter_name,
    validate_request,
)
from ..orchestrator import ChainPlan, ChainStep, StepStatus


def _map_step_to_profile(tool_ref: str) -> SourceProfile:
    """Map only explicitly recognized tool families to source profiles.

    Recognizes the canonical oracle_mes_ prefix and the __oracle_mes_ substring
    used by the mes-mcp__ namespace in the unified MES MCP tool registry.
    """
    if tool_ref.startswith("oracle_mes_") or "__oracle_mes_" in tool_ref:
        return SourceProfile.LIVE_MES
    if tool_ref in {
        "sap_query_mined_data", "mes-mcp__sap_query_mined_data",
        "ppds_history_analytics", "mes-mcp__ppds_history_analytics",
    }:
        return SourceProfile.INDEXED_SAP_ES
    if tool_ref == "sap_order_component_requirements":
        return SourceProfile.LIVE_S4
    if tool_ref in {
        "sap_knowledge_search", "mes-mcp__sap_knowledge_search",
        "documentation_search", "schema_reference_search",
    }:
        return SourceProfile.GENERAL_SAP_REF
    return SourceProfile.UNCLASSIFIED


def _result_row_count(result: dict[str, Any]) -> int:
    raw_rows = result.get("raw_rows")
    raw_count = len(raw_rows) if isinstance(raw_rows, list) else 0
    # Prefer concrete rows when present. A structured report envelope may have
    # raw_rows=[] and row_count=1 to represent one evaluated report, not zero
    # business activity; do not erase that explicit envelope count.
    if raw_count:
        return raw_count
    value = result.get("row_count", 0)
    return value if isinstance(value, int) and value >= 0 else raw_count


def _classify_evidence(step: ChainStep) -> EvidenceStatus:
    """Do not conflate empty results, execution errors and incomplete pages."""
    result = step.result or {}
    row_count = _result_row_count(result)
    if step.status == StepStatus.BLOCKED:
        return EvidenceStatus.PARTIAL if row_count else EvidenceStatus.BLOCKED
    if step.status == StepStatus.FAILED or step.error:
        return EvidenceStatus.PARTIAL if row_count else EvidenceStatus.ERROR
    if step.status not in (StepStatus.COMPLETED, StepStatus.RUNNING):
        return EvidenceStatus.UNVERIFIED
    if step.result is None:
        return EvidenceStatus.UNVERIFIED
    result_status = str(result.get("status") or "").strip().upper()
    if result_status in {"ERROR", "ES_ERROR", "ES_DISABLED"} or result.get("error"):
        return EvidenceStatus.PARTIAL if row_count else EvidenceStatus.ERROR
    if result_status in {"PARTIAL", "CONTINUATION_ERROR", "CONTINUATION_REQUIRED"}:
        return EvidenceStatus.PARTIAL
    unit_traceability = result.get("unit_traceability")
    if isinstance(unit_traceability, dict):
        unit_status = str(unit_traceability.get("status") or "").upper()
        if unit_status in {
            "PARTIAL", "UNVERIFIED", "AMBIGUOUS", "ERROR",
            "NOT_FOUND_IN_EXACT_UID_SCOPE",
        }:
            return EvidenceStatus.PARTIAL
    complete = result.get("page_exhausted") is True and result.get("scope_complete") is not False
    if row_count == 0:
        if result.get("empty_result_is_valid") is True:
            return EvidenceStatus.VERIFIED if complete else EvidenceStatus.PARTIAL
        return EvidenceStatus.NOT_FOUND
    return EvidenceStatus.VERIFIED if complete else EvidenceStatus.PARTIAL


def _compute_report_status(
    gates: dict[str, bool | None], sources: list[SourceResult],
) -> ReportStatus:
    if not sources:
        return ReportStatus.UNVERIFIED
    verified = sum(s.status == EvidenceStatus.VERIFIED for s in sources)
    errors = sum(s.status in (EvidenceStatus.ERROR, EvidenceStatus.BLOCKED) for s in sources)
    incomplete = sum(s.status in (EvidenceStatus.PARTIAL, EvidenceStatus.NOT_FOUND) for s in sources)
    if errors:
        return ReportStatus.INCOMPLETE
    if verified == len(sources):
        # A reporting result cannot authorize production release. Keep
        # READY_FOR_RELEASE reserved for the separate Material Readiness engine.
        return ReportStatus.COMPLETE
    if incomplete or verified:
        return ReportStatus.AT_RISK
    return ReportStatus.UNVERIFIED


def _build_reconciliation_checks(
    request: ReportRequest,
    step_results: dict[str, dict[str, Any]],
) -> tuple[ReconciliationCheck, ...]:
    """Build checks only from explicit, same-scope reconciliation evidence."""
    if request.entity_type not in (ReportEntityType.SO_ORDER, ReportEntityType.PART_MATERIAL):
        return ()
    checks: list[ReconciliationCheck] = []
    for step_id, result in step_results.items():
        pair = result.get("aggregate_detail")
        if isinstance(pair, dict) and pair.get("scope_complete") is True:
            aggregate, detail = pair.get("aggregate_value"), pair.get("detail_value")
            if aggregate is not None and detail is not None:
                checks.append(ReconciliationCheck(
                    category=ReconciliationCategory.AGGREGATE_DETAIL,
                    passed=aggregate == detail,
                    detail=f"step={step_id} unit={pair.get('unit', 'unspecified')} aggregate={aggregate} detail={detail}",
                    aggregate_value=aggregate,
                    detail_sum=detail,
                ))

        identifiers = result.get("identifier_pairs")
        if isinstance(identifiers, list) and identifiers:
            valid = [
                item for item in identifiers
                if isinstance(item, dict)
                and isinstance(item.get("source_value"), str)
                and isinstance(item.get("reported_value"), str)
            ]
            if len(valid) == len(identifiers):
                passed = all(item["source_value"] == item["reported_value"] for item in valid)
                checks.append(ReconciliationCheck(
                    category=ReconciliationCategory.FULL_BARCODE_PRESERVATION,
                    passed=passed,
                    detail=f"{len(valid)} source/reported identifiers compared verbatim",
                ))

        packaging = result.get("packaging_reconciliation")
        if isinstance(packaging, dict) and packaging.get("scope_complete") is True:
            values = (
                packaging.get("packed_pcs"),
                packaging.get("box_assigned_pcs"),
                packaging.get("pallet_assigned_pcs"),
            )
            if all(isinstance(value, (int, float)) for value in values):
                checks.append(ReconciliationCheck(
                    category=ReconciliationCategory.PCS_VS_BOXES_PALLETS,
                    passed=values[0] == values[1] == values[2],
                    detail=f"complete-scope packed/box/pallet PCS={values[0]}/{values[1]}/{values[2]}",
                    aggregate_value=values[0],
                    detail_sum=values[1],
                ))

        event_units = result.get("event_unit_reconciliation")
        if isinstance(event_units, dict) and event_units.get("scope_complete") is True:
            values = (
                event_units.get("event_count"),
                event_units.get("detail_event_count"),
                event_units.get("distinct_unit_count"),
                event_units.get("detail_distinct_unit_count"),
            )
            if all(isinstance(value, int) for value in values):
                checks.append(ReconciliationCheck(
                    category=ReconciliationCategory.EVENT_COUNT_VS_DISTINCT_UNITS,
                    passed=values[0] == values[1] and values[2] == values[3],
                    detail=f"events aggregate/detail={values[0]}/{values[1]}; distinct units={values[2]}/{values[3]}",
                    aggregate_value=values[0],
                    detail_sum=values[1],
                ))
    return tuple(checks)


def plan_report_chain(request: ReportRequest) -> ChainPlan:
    """Create a deterministic bounded plan while preserving every supplied filter."""
    if not validate_request(request):
        raise ValueError("Invalid report request")
    source_policy = build_source_policy(live_s4_enabled=request.live_s4_enabled)

    filter_spec: dict[str, Any] = {}
    for item in request.filters:
        canonical, _ = normalize_filter_name(item.name)
        filter_spec[canonical if canonical != "raw" else f"filter_{item.name}"] = item.value
    filter_spec["_raw_filters"] = [(item.name, item.value) for item in request.filters]

    steps: list[ChainStep] = []
    filter_values = {
        normalize_filter_name(item.name)[0]: item.value
        for item in request.filters
    }
    order_no = filter_values.get("ORDER_NO")
    part_no = filter_values.get("PART_NO")
    barcode = filter_values.get("INTERNAL_BARCODE") or filter_values.get("CUSTOMER_BARCODE")
    line = filter_values.get("LINE_DESCRIPTION")
    line_id = filter_values.get("LINE_ID")
    linecontrol_order_id = filter_values.get("LINECONTROL_ORDER_ID")
    station = filter_values.get("STATION_CODE")
    report_metadata: dict[str, Any] = {}

    if request.report_kind == ReportKind.TRACEABILITY:
        if not order_no or not part_no:
            raise ValueError("Traceability report requires exact order_no and part_no")
        steps.extend((
            ChainStep(
                step_id="semantic_order_report", title="Resolve identity, routing, genealogy, execution and unit-level packing",
                tool_reference="oracle_mes_so_report",
                input_spec={
                    "order_no": order_no,
                    "part_no": part_no,
                    "include_unit_traceability": True,
                },
                optional=False,
            ),
            ChainStep(
                step_id="build_timeline", title="Build unified order/station/packing timeline",
                tool_reference="oracle_mes_so_timeline",
                input_spec={"order_no": order_no, "part_no": part_no},
                dependencies=("semantic_order_report",), optional=False,
            ),
        ))
        if barcode:
            steps.append(ChainStep(
                step_id="ict_unit_test_evidence",
                title="Resolve exact unit ICT attempt history and parse each test run",
                tool_reference="oracle_mes_ict_unit_test_evidence",
                input_spec={
                    "order_no": order_no, "part_no": part_no, "barcode": barcode,
                    "limit": 20, "include_test_steps": True,
                },
                dependencies=("semantic_order_report",), optional=True,
            ))
        report_metadata["traceability_limitations"] = [
            "Unit-level serial coverage is VERIFIED only for returned source scopes and exact MES_INTERNAL_UID order-pair population; unit_traceability is nested in semantic_order_report.",
            "Missing current FINISHED_GOOD_PS rows do not prove unpacked, scrapped or failed disposition.",
            "FINISHED_GOOD_PS_HISTORY is not scanned without a selective approved access path.",
            "The legacy preview_traceability tool is a placeholder and is never used.",
        ]

    elif request.report_kind == ReportKind.PRODUCTION_ORDER:
        if not order_no or not part_no:
            raise ValueError("Production Order report requires exact order_no and part_no")
        sap_order_key = (
            order_no.strip().zfill(12)
            if order_no.strip().isdigit() and len(order_no.strip()) <= 12
            else order_no
        )
        steps.extend((
            ChainStep(
                step_id="semantic_order_report", title="Resolve order identity and evidence matrix",
                tool_reference="oracle_mes_so_report",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=False,
            ),
            ChainStep(
                step_id="resolve_routing", title="Resolve SAP operation context and MES route separately",
                tool_reference="oracle_mes_resolve_so_routing",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=False,
            ),
            ChainStep(
                step_id="station_remaining", title="Read native station remaining quantities",
                tool_reference="oracle_mes_so_station_remaining",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=False,
            ),
            ChainStep(
                step_id="routing_wip", title="Read routing-counter WIP buckets",
                tool_reference="oracle_mes_so_wip_by_routing",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=True,
            ),
            ChainStep(
                step_id="quality_wip_material", title="Read quality, WIP and material evidence separately",
                tool_reference="oracle_mes_so_quality_wip_material",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=True,
            ),
            ChainStep(
                step_id="indexed_sap_context", title="Search indexed SAP evidence by normalized 12-digit AUFNR only",
                tool_reference="sap_query_mined_data",
                input_spec={"query_text": sap_order_key, "size": 100}, optional=True,
            ),
        ))
        if request.live_s4_enabled:
            steps.append(ChainStep(
                step_id="live_sap_component_demand",
                title="Read exact SO component demand from SAP S/4 RESB (bounded, read-only)",
                tool_reference="sap_order_component_requirements",
                input_spec={"order_no": order_no, "limit": 200},
                optional=False,
            ))
            report_metadata["live_s4_access"] = "EXPLICIT OPT-IN: fixed-purpose SAPSR3.RESB@S4 reader only; exact AUFNR, client 500, max 200 reservation items, no arbitrary SQL"
        else:
            report_metadata["live_s4_access"] = "DISABLED — set live_s4_enabled=true for an exact SO-scoped Production Order report"
        report_metadata["material_readiness"] = "UNVERIFIED unless every independent demand/supply/QM/UOM/allocation/need-date gate is evidenced"

    elif request.report_kind == ReportKind.PRODUCTION_HEALTH:
        report_date = request.date_from.date().isoformat() if request.date_from else None
        steps.append(ChainStep(
            step_id="daily_production", title="Build 06:00→06:00 MES daily production report",
            tool_reference="oracle_mes_daily_production_report",
            input_spec={"report_date": report_date}, optional=False,
        ))
        if line:
            steps.append(ChainStep(
                step_id="line_state", title="Read Line Control state for requested line",
                tool_reference="oracle_mes_line_current_state",
                input_spec={"line": line, "limit": 100}, optional=True,
            ))
            timeline_window = (
                datetime.strptime(report_date, "%Y-%m-%d")
                if report_date else None
            )
            steps.append(ChainStep(
                step_id="line_timeline", title="Read line-state timeline for the exact MES 06:00→06:00 shift window",
                tool_reference="oracle_mes_line_timeline",
                input_spec={
                    "line_description": line,
                    "limit": 250,
                    "date_from": (
                        timeline_window.replace(hour=6, minute=0, second=0).isoformat(sep=" ")
                        if timeline_window else None
                    ),
                    "date_to": (
                        (timeline_window.replace(hour=6, minute=0, second=0) + timedelta(days=1)).isoformat(sep=" ")
                        if timeline_window else None
                    ),
                },
                optional=True,
            ))
        report_metadata["kpi_limitations"] = [
            "FPY is not aggregated without a validated station population and denominator.",
            "Daily production source uses the MES 06:00→06:00 shift window.",
        ]

    elif request.report_kind == ReportKind.EFFICIENCY_OEE:
        if not line_id and not linecontrol_order_id:
            raise ValueError("Efficiency/OEE report requires line_id or Line Control order_id")
        steps.append(ChainStep(
            step_id="line_output", title="Read actual/target PPH observations",
            tool_reference="oracle_mes_line_output",
            input_spec={
                "line_id": int(line_id) if line_id else None,
                "order_id": int(linecontrol_order_id) if linecontrol_order_id else None,
                "limit": 250,
            }, optional=False,
        ))
        if line:
            steps.append(ChainStep(
                step_id="line_state", title="Read current line state",
                tool_reference="oracle_mes_line_current_state",
                input_spec={"line": line, "limit": 100}, optional=True,
            ))
        report_metadata["time_scope"] = "LINECONTROL.V_LINE_OUTPUT connector does not expose date predicates; rows are bounded by line_id/order_id and must not be represented as a requested date-range sample"
        report_metadata["oee_components"] = {
            "availability": "UNVERIFIED — downtime/available-time denominator not exposed by validated source",
            "performance": "PARTIAL — actual/target PPH observations only; standard-rate semantics require validation",
            "quality": "UNVERIFIED — aligned good/total inspected population not supplied",
            "oee": None,
        }

    elif request.report_kind == ReportKind.TECHNICAL_PROCESS:
        if not order_no or not part_no:
            raise ValueError("Technical/Process report requires exact order_no and part_no")
        steps.extend((
            ChainStep(
                step_id="resolve_routing", title="Compare SAP operation context and MES route",
                tool_reference="oracle_mes_resolve_so_routing",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=False,
            ),
            ChainStep(
                step_id="production_evidence", title="Collect actual station/test/rework evidence",
                tool_reference="oracle_mes_so_production_evidence",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=False,
            ),
            ChainStep(
                step_id="ict_failures", title="Read exact-scope first-time ICT failures",
                tool_reference="oracle_mes_ict_failures",
                input_spec={"order_no": order_no, "part_no": part_no, "limit": 100}, optional=True,
            ),
            ChainStep(
                step_id="quality_wip_material", title="Read quality and rework context",
                tool_reference="oracle_mes_so_quality_wip_material",
                input_spec={"order_no": order_no, "part_no": part_no}, optional=True,
            ),
        ))
        if barcode:
            steps.append(ChainStep(
                step_id="ict_unit_test_evidence",
                title="Resolve exact unit ICT attempt history and parse each test run",
                tool_reference="oracle_mes_ict_unit_test_evidence",
                input_spec={
                    "order_no": order_no, "part_no": part_no, "barcode": barcode,
                    "limit": 20, "include_test_steps": True,
                },
                optional=True,
            ))
        if request.live_s4_enabled:
            steps.append(ChainStep(
                step_id="live_sap_component_demand",
                title="Read exact SO component demand from SAP S/4 RESB (bounded, read-only)",
                tool_reference="sap_order_component_requirements",
                input_spec={"order_no": order_no, "limit": 200},
                optional=False,
            ))
            report_metadata["live_s4_access"] = "EXPLICIT OPT-IN: fixed-purpose SAPSR3.RESB@S4 reader only; exact AUFNR, client 500, max 200 reservation items, no arbitrary SQL"
        else:
            report_metadata["live_s4_access"] = "DISABLED — set live_s4_enabled=true for an exact SO-scoped Technical/Process report"
        report_metadata["ict_test_parser"] = "RUNTIME VERIFIED 2026-11-25: oracle_mes_ict_unit_test_evidence resolves exact MES_INTERNAL_UID/PCBA scope, reads bounded exact-barcode attempts and parses RESULT_DATA per attempt. Live smoke tests passed for 15.0310/v4.0.0, 20.0310/v1.0.0 and 15.5743/v1.0.0. Raw test values/openFail are retained; status/unit/marker interpretation remains unmapped."
        report_metadata["root_cause"] = "HYPOTHESES_ONLY until independently validated"

    elif request.report_kind == ReportKind.CONTINUOUS_IMPROVEMENT:
        if not part_no or not station:
            raise ValueError("Continuous Improvement report requires part_no and station")
        steps.append(ChainStep(
            step_id="fpy_trend_population", title="Build bounded multi-order FPY trend evidence",
            tool_reference="oracle_mes_part_station_fpy_trend",
            input_spec={"part_no": part_no, "station": station, "limit": 10}, optional=False,
        ))
        report_metadata["time_scope"] = "Part-to-order discovery currently returns the bounded latest candidate set; a historical date-window filter is not exposed by this adapter"
        report_metadata["trend_acceptance"] = "At least three independent orders and a counterexample are required before reusable rule promotion"
        report_metadata["rule_promotion_status"] = "PENDING_COUNTEREXAMPLE_REVIEW"
        report_metadata["report_status_semantics"] = "COMPLETE means the bounded report evidence is complete; it does not mean a process rule has been approved or promoted"

    elif request.report_kind == ReportKind.PPDS_HISTORY:
        raw_filters = {
            item.name.strip().lower(): item.value
            for item in request.filters
        }
        snapshot_id = raw_filters.get("snapshot_id")
        ppds_order = order_no or raw_filters.get("order_no")
        ppds_material = (
            raw_filters.get("material_no")
            or raw_filters.get("material")
            or raw_filters.get("matnr")
            or part_no
        )
        ppds_category = raw_filters.get("category")
        if not snapshot_id:
            raise ValueError("PPDS History report requires exact snapshot_id")
        if not any((ppds_order, ppds_material, ppds_category)):
            raise ValueError("PPDS History report requires exact order_no, material_no, or raw category")
        steps.append(ChainStep(
            step_id="ppds_history_snapshot",
            title="Read bounded indexed PPDS history snapshot evidence",
            tool_reference="ppds_history_analytics",
            input_spec={
                "snapshot_id": snapshot_id,
                "order_no": ppds_order,
                "material_no": ppds_material,
                "category": ppds_category,
                "size": 1000,
                "max_pages": 20,
            },
            optional=False,
        ))
        report_metadata["source_semantics"] = [
            "Indexed immutable PPDS history snapshot only; not a live SAP query.",
            "Snapshot identifier is distinct from row CREATE_DATE and CREATE_TIME.",
            "CATEGORY is retained as a raw source code without inferred mapping.",
            "History rows are planning snapshots; do not sum quantities across history rows or snapshots.",
            "PPDS history flags and quantities do not prove physical issue, MES execution, stock availability, QM release, shortage or material readiness.",
        ]
        report_metadata["pagination_policy"] = "Up to 20 pages of 1,000 rows per report; incomplete/failed continuation remains PARTIAL or ERROR and never implies an empty complete scope."

    elif request.report_kind is None:
        if request.entity_type == ReportEntityType.SO_ORDER:
            steps.append(ChainStep(
                step_id="resolve_routing",
                title="Resolve MES routing and production-level classification",
                tool_reference="oracle_mes_resolve_so_routing",
                input_spec={
                    **filter_spec,
                    "order_no": order_no, "part_no": part_no,
                    "date_from": request.date_from.isoformat() if request.date_from else None,
                    "date_to": request.date_to.isoformat() if request.date_to else None,
                    "shift": request.shift,
                },
                optional=False,
            ))
            steps.append(ChainStep(
                step_id="resolve_genealogy", title="Resolve FA to PCBA order links and unit serials",
                tool_reference="oracle_mes_resolve_so_genealogy",
                input_spec={"order_no": order_no, "part_no": part_no},
                dependencies=("resolve_routing",), optional=False,
            ))
            steps.append(ChainStep(
                step_id="collect_production_evidence",
                title="Collect station, test, rework and finished-packing evidence",
                tool_reference="oracle_mes_so_production_evidence",
                input_spec={"order_no": order_no, "part_no": part_no},
                dependencies=("resolve_genealogy",), optional=False,
            ))
            steps.append(ChainStep(
                step_id="query_station_remaining", title="Query station remaining quantity",
                tool_reference="oracle_mes_so_station_remaining",
                input_spec={"order_no": order_no, "part_no": part_no,
                            "date_in": request.date_from.date().isoformat() if request.date_from else None},
                dependencies=("resolve_routing",), optional=False,
            ))
            steps.append(ChainStep(
                step_id="indexed_sap_context", title="Search indexed SAP order context only",
                tool_reference="sap_query_mined_data",
                input_spec={"query_text": order_no, "size": 100},
                dependencies=("resolve_routing",), optional=True,
            ))
        elif request.entity_type == ReportEntityType.PART_MATERIAL:
            if not part_no:
                raise ValueError("Part/material report requires exact part_no")
            steps.extend((
                ChainStep(
                    step_id="find_orders", title="Find orders mapped to exact MES Part No",
                    tool_reference="oracle_mes_find_orders_by_part",
                    input_spec={**filter_spec, "part_no": part_no, "limit": 100}, optional=False,
                ),
                ChainStep(
                    step_id="latest_packing", title="Find latest packed order for Part No",
                    tool_reference="oracle_mes_latest_packed_order",
                    input_spec={"part_no": part_no}, optional=True,
                ),
            ))
        elif request.entity_type == ReportEntityType.LINE:
            steps.append(ChainStep(
                step_id="query_line_state", title="Query Line Control current state",
                tool_reference="oracle_mes_line_current_state",
                input_spec={"line": line, "part_no": part_no, "limit": 100}, optional=False,
            ))
            if line:
                steps.append(ChainStep(
                    step_id="query_line_timeline", title="Query line state timeline",
                    tool_reference="oracle_mes_line_timeline",
                    input_spec={"line_description": line, "limit": 250}, optional=True,
                ))
        elif request.entity_type == ReportEntityType.SHIFT:
            report_date = request.date_from.date().isoformat() if request.date_from else None
            steps.append(ChainStep(
                step_id="query_shift_production", title="Query 06:00→06:00 shift production",
                tool_reference="oracle_mes_daily_production_report",
                input_spec={"report_date": report_date}, optional=False,
            ))
        elif request.entity_type == ReportEntityType.STATION_PROCESS:
            if order_no:
                production_tool = "oracle_mes_so_production_evidence"
                remaining_tool = "oracle_mes_so_station_remaining"
                production_input = {**filter_spec, "order_no": order_no, "part_no": part_no}
                remaining_input = {**filter_spec, "order_no": order_no, "part_no": part_no}
            else:
                # Preserve a visible, fail-closed station-only plan. There is no
                # verified station-population query that can be keyed by station
                # description alone in the current tool set.
                production_tool = remaining_tool = "unsupported_scope"
                production_input = remaining_input = {"scope": "station_process", **filter_spec}
            steps.extend((
                ChainStep(
                    step_id="collect_production_evidence", title="Read station execution evidence",
                    tool_reference=production_tool,
                    input_spec=production_input, optional=False,
                ),
                ChainStep(
                    step_id="query_station_remaining", title="Read station remaining quantities",
                    tool_reference=remaining_tool,
                    input_spec=remaining_input, optional=True,
                ),
            ))
        elif request.entity_type == ReportEntityType.CUSTOMER_BARCODE:
            customer_barcode = filter_values.get("CUSTOMER_BARCODE")
            if not customer_barcode:
                raise ValueError("Customer barcode report requires exact customer_barcode")
            steps.append(ChainStep(
                step_id="customer_barcode_ict_evidence",
                title="Resolve exact customer barcode through housing links and first-time ICT failures",
                tool_reference="oracle_mes_customer_barcode_ict_failures",
                input_spec={"customer_barcode": customer_barcode, "limit": 100}, optional=False,
            ))
            report_metadata["scope_limitations"] = [
                "Exact customer barcode is resolved through TRACE.LINK_BARCODE_HOUSING, then TRACE.MES_INTERNAL_UID to the linked PCBA order/part before ICT lookup; do not substitute the FA order/part from the housing row.",
                "This report covers housing-link resolution and raw first-time ICT failure rows only; it is not full unit genealogy or packing traceability.",
            ]
        elif request.entity_type == ReportEntityType.INTERNAL_BARCODE:
            internal_barcode = filter_values.get("INTERNAL_BARCODE")
            if not internal_barcode:
                raise ValueError("Internal barcode report requires exact internal_barcode")
            steps.append(ChainStep(
                step_id="internal_barcode_traceability",
                title="Trace exact MES UID/FRIWO barcode through panel, housing, station and packing evidence",
                tool_reference="oracle_mes_internal_barcode_traceability",
                input_spec={"internal_barcode": internal_barcode, "limit": 100}, optional=False,
            ))
            report_metadata["scope_limitations"] = [
                "All identity joins use exact source keys; no fuzzy serial normalization is performed.",
                "The report remains PARTIAL when any bounded source or linked order timeline is incomplete.",
            ]
        elif request.entity_type == ReportEntityType.BOX:
            box_barcode = filter_values.get("BARCODE_BOX")
            if not box_barcode:
                raise ValueError("Box report requires exact box barcode")
            steps.append(ChainStep(
                step_id="box_traceability",
                title="Resolve exact SAP HU Box to unit-level finished packing records",
                tool_reference="oracle_mes_box_traceability",
                input_spec={"box_barcode": box_barcode, "limit": 250}, optional=False,
            ))
            report_metadata["scope_limitations"] = [
                "The result is exact-key current FINISHED_GOOD_PS packing evidence; it does not reconstruct unpack/cancel history.",
                "If page_exhausted=false and cursor_key_unique=true, continue the standalone Box tool with after_barcode=next_after_barcode until page_exhausted=true; reconcile every page before claiming full membership.",
            ]
        elif request.entity_type == ReportEntityType.PALLET:
            pallet_barcode = filter_values.get("BARCODE_PALETTE")
            if not pallet_barcode:
                raise ValueError("Pallet report requires exact pallet barcode")
            steps.append(ChainStep(
                step_id="pallet_traceability",
                title="Resolve exact SAP HU Pallet to unit and box membership records",
                tool_reference="oracle_mes_pallet_traceability",
                input_spec={"pallet_barcode": pallet_barcode, "limit": 250}, optional=False,
            ))
            report_metadata["scope_limitations"] = [
                "The result is exact-key current FINISHED_GOOD_PS pallet membership; it does not reconstruct unpack/cancel history.",
                "If page_exhausted=false and cursor_key_unique=true, continue the standalone Pallet tool with after_barcode=next_after_barcode until page_exhausted=true; reconcile every page before claiming full membership.",
            ]

    else:
        raise ValueError(f"Unsupported report kind: {request.report_kind}")

    # Curated SAP knowledge is optional context only and never a substitute for live evidence.
    if request.report_kind is None and request.entity_type not in (
        ReportEntityType.INTERNAL_BARCODE, ReportEntityType.BOX, ReportEntityType.PALLET,
    ):
        steps.append(ChainStep(
            step_id="sap_knowledge_lookup",
            title="Search curated SAP knowledge for contextual reference",
            tool_reference="sap_knowledge_search",
            input_spec={"query": request.objective, "scope_filters": filter_spec},
            optional=True,
        ))

    # Enforce the registered coordinator contract before exposing the plan.
    for step in steps:
        if step.tool_reference == "unsupported_scope":
            continue
        profile = _map_step_to_profile(step.tool_reference)
        if not validate_agent_tool_access("mes_orchestrator", profile, step.tool_reference):
            raise PermissionError(
                f"mes_orchestrator is not authorized for {profile.value}:{step.tool_reference}"
            )

    return ChainPlan(
        chain_id=uuid.uuid4().hex[:16],
        objective=request.objective,
        steps=tuple(steps),
        metadata={
            "entity_type": request.entity_type.value,
            "filters_carry": {key: value for key, value in filter_spec.items() if not key.startswith("_")},
            "raw_filters": [(item.name, item.value) for item in request.filters],
            "source_policy": [
                f"{rule.profile.value}:{'Y' if rule.allowed else 'N'}"
                for rule in source_policy
            ],
            "agent_id": "mes_orchestrator",
            "report_kind": request.report_kind.value if request.report_kind else None,
            "report_metadata": report_metadata,
        },
    )


def _parse_source_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def assemble_report_result(request: ReportRequest, chain: ChainPlan) -> ReportResult:
    """Assemble source provenance without inventing source timestamps or completeness."""
    source_results: list[SourceResult] = []
    step_results: dict[str, dict[str, Any]] = {}
    evidence_payloads: dict[str, dict[str, Any]] = {}
    gates: dict[str, bool | None] = {}
    for step in chain.steps:
        result = step.result or {}
        if step.status in (StepStatus.COMPLETED, StepStatus.FAILED, StepStatus.BLOCKED) and step.result is not None:
            profile = _map_step_to_profile(step.tool_reference)
            source_results.append(SourceResult(
                profile=profile,
                status=_classify_evidence(step),
                tool_or_source=step.tool_reference,
                objects_queried=tuple(result.get("objects_queried", ())),
                predicates_used=tuple(result.get("predicates_used", ())),
                row_count=_result_row_count(result),
                observed_at=_parse_source_datetime(result.get("observed_at") or result.get("query_completed_at")),
                page_exhausted=result.get("page_exhausted", False),
                timeout_ms=result.get("timeout_ms"),
                error=step.error,
                verified_columns=tuple(result.get("verified_columns", ())),
                freshness_seconds=result.get("freshness_seconds"),
                reported_total_count=(
                    result.get("total_hits", result.get("total_count"))
                    if isinstance(result.get("total_hits", result.get("total_count")), int)
                    else (
                        result.get("total_hits", result.get("total_count")).get("value")
                        if isinstance(result.get("total_hits", result.get("total_count")), dict)
                        else None
                    )
                ),
                reported_total_relation=(
                    result.get("total_hits", result.get("total_count")).get("relation")
                    if isinstance(result.get("total_hits", result.get("total_count")), dict)
                    else None
                ),
                scope_complete=result.get("scope_complete"),
                page_count=result.get("page_count"),
                cursor_present=result.get("cursor_present", bool(result.get("next_cursor"))),
                freshness_class=result.get("freshness_class"),
                source_snapshot_at=_parse_source_datetime(result.get("indexed_at") or result.get("source_snapshot_at")),
            ))
            step_results[step.step_id] = result
            evidence_payloads[step.step_id] = {
                "tool": step.tool_reference,
                "status": step.status.value,
                "result": result,
                "error": step.error,
            }
        title_key = step.title.lower().replace(" ", "_")
        if step.status == StepStatus.COMPLETED:
            gates[title_key] = True
        elif step.status in (StepStatus.FAILED, StepStatus.BLOCKED):
            gates[title_key] = False
        else:
            gates[title_key] = None

    status = _compute_report_status(gates, source_results)
    return ReportResult(
        request_id=request.id or "unresolved",
        entity_type=request.entity_type,
        filters_applied=request.filters,
        status=status,
        evidence_gates=gates,
        source_results=tuple(source_results),
        provenance_chain=tuple(
            step.step_id for step in chain.steps if step.status == StepStatus.COMPLETED
        ),
        reconciliation_checks=_build_reconciliation_checks(request, step_results),
        confidence=_compute_confidence(status, source_results),
        metadata={
            "execution_chain_id": chain.chain_id,
            "report_kind": request.report_kind.value if request.report_kind else None,
            "evidence_payloads": evidence_payloads,
        },
    )


def _compute_confidence(result_status: ReportStatus, sources: list[SourceResult]) -> float:
    if not sources:
        return 0.0
    verified = sum(
        source.status == EvidenceStatus.VERIFIED and source.page_exhausted
        and source.scope_complete is not False
        for source in sources
    )
    total = len(sources)
    if result_status in (ReportStatus.READY_FOR_RELEASE, ReportStatus.COMPLETE):
        return 1.0 if verified == total else 0.0
    if result_status == ReportStatus.AT_RISK:
        return (verified / total) * 0.75
    return min((verified / total) * 0.5, 0.25)
