"""MES/MOM report runtime adapters backed by existing read-only MCP connectors.

All MES reads are executed inside the MES MCP server through its existing
connector functions. SAP context defaults to already-indexed Elasticsearch;
only the fixed-purpose RESB reader may use live S/4 when the exact report request
explicitly opts in. No arbitrary S/4 SQL or general-purpose S/4 connector is exposed.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import json
from typing import Any

from ..connectors import oracle_mes, sap_oracle
from ..tools.mining import _ppds_history_analytics, _sap_query_mined_data
from .contracts import ReportEntityType, ReportKind, build_report_request
from .execution import execute_report_chain


_OBJECTS: dict[str, tuple[str, ...]] = {
    "oracle_mes_resolve_so_genealogy": ("TRACE.MES_INTERNAL_UID", "TRACE.LINK_BARCODE_HOUSING", "TRACE.LINK_BARCODE_PANEL"),
    "oracle_mes_so_unit_traceability": (
        "TRACE.MES_INTERNAL_UID", "TRACE.LINK_BARCODE_PANEL",
        "TRACE.LINK_BARCODE_HOUSING", "TRACE.FINISHED_GOOD_PS",
    ),
    "oracle_mes_so_production_evidence": ("TRACE.FINISHED_GOOD_PS", "TRACE.DATA_ICT", "TRACE.DATA_AOI", "TRACE.DATA_MI", "TRACE.DATA_HIGH_VOLTAGE", "TRACE.DATA_FINAL_TEST", "TRACE.DATA_REWORK"),
    "oracle_mes_so_timeline": ("TRACE.MV_PP_ORDER", "TRACE.SHOP_ORDER_HISTORY", "TRACE.ROUTING", "TRACE.LINK_ORDER_PCB", "TRACE.DATA_*", "TRACE.FINISHED_GOOD_PS", "LINECONTROL.*"),
    "oracle_mes_so_report": ("TRACE.MV_PP_ORDER", "TRACE.SHOP_ORDER_HISTORY", "TRACE.SAP_OPERATION_LIST", "TRACE.ROUTING", "TRACE.MES_INTERNAL_UID", "TRACE.FINISHED_GOOD_PS"),
    "oracle_mes_resolve_so_routing": ("TRACE.SAP_OPERATION_LIST", "TRACE.ROUTING", "TRACE.ROUTING_STATION", "TRACE.STATION"),
    "oracle_mes_so_station_remaining": ("TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC",),
    "oracle_mes_so_wip_by_routing": ("TRACE.ROUTING", "TRACE.COUNT_BY_ORDER_NO_PRC"),
    "oracle_mes_so_quality_wip_material": ("TRACE.DATA_*", "TRACE.MATERIAL_TRANSFER", "TRACE.MATERIAL_TRANSFER_BB", "TRACE.ROUTING"),
    "sap_query_mined_data": ("ELASTICSEARCH:INDEXED_SAP_DATA",),
    "ppds_history_analytics": ("ELASTICSEARCH:mining_ztb_ppds_history",),
    "sap_order_component_requirements": ("SAPSR3.RESB@S4", "TRACE.MV_PP_ORDER"),
    "oracle_mes_daily_production_report": ("TRACE.FINISHED_GOOD_PS", "TRACE.SEMI_GOOD_SMD", "TRACE.DATA_ATE"),
    "oracle_mes_line_output": ("LINECONTROL.V_LINE_OUTPUT",),
    "oracle_mes_line_current_state": ("LINECONTROL.LINE_LAST_STATE",),
    "oracle_mes_line_timeline": ("LINECONTROL.V_TIMELINE_BY_LINE",),
    "oracle_mes_ict_failures": ("TRACE.DATA_ICT",),
    "oracle_mes_ict_unit_test_evidence": ("TRACE.MES_INTERNAL_UID", "TRACE.DATA_ICT"),
    "oracle_mes_customer_barcode_ict_failures": ("TRACE.LINK_BARCODE_HOUSING", "TRACE.DATA_ICT"),
    "oracle_mes_internal_barcode_traceability": (
        "TRACE.MES_INTERNAL_UID", "TRACE.LINK_BARCODE_PANEL",
        "TRACE.LINK_BARCODE_HOUSING", "TRACE.FINISHED_GOOD_PS",
        "TRACE.DATA_ICT", "TRACE.DATA_AOI", "TRACE.DATA_AOI_REWORK", "TRACE.DATA_MI",
        "TRACE.DATA_ATS", "TRACE.DATA_HIGH_VOLTAGE", "TRACE.DATA_FINAL_TEST",
        "TRACE.DATA_BURN_STATION", "TRACE.DATA_REWORK",
    ),
    "oracle_mes_box_traceability": ("TRACE.FINISHED_GOOD_PS",),
    "oracle_mes_pallet_traceability": ("TRACE.FINISHED_GOOD_PS",),
    "oracle_mes_find_orders_by_part": ("TRACE.MV_PP_ORDER", "TRACE.SHOP_ORDER_HISTORY"),
    "oracle_mes_latest_packed_order": ("TRACE.FINISHED_GOOD_PS",),
    "oracle_mes_part_station_fpy_trend": ("TRACE.MV_PP_ORDER", "TRACE.SHOP_ORDER_HISTORY", "TRACE.LINK_ORDER_PCB", "TRACE.DATA_*"),
}


def _rows_from(result: dict[str, Any]) -> list[Any]:
    for key in ("raw_rows", "rows", "events", "orders", "links", "fpy_by_order", "results", "hits"):
        value = result.get(key)
        if isinstance(value, list):
            return value
    unit_traceability = result.get("unit_traceability")
    if isinstance(unit_traceability, dict):
        for key in ("raw_rows", "unit_rows"):
            value = unit_traceability.get(key)
            if isinstance(value, list):
                return value
    return []


def _envelope(
    tool_name: str,
    result: dict[str, Any],
    *,
    page_exhausted: bool | None = None,
    scope_complete: bool | None = None,
) -> dict[str, Any]:
    """Attach report provenance without fabricating pagination completeness."""
    rows = _rows_from(result)
    row_count = result.get("row_count")
    if not isinstance(row_count, int) or row_count < 0:
        row_count = result.get("count")
    if not isinstance(row_count, int) or row_count < 0:
        row_count = len(rows)
    if not rows and row_count == 0:
        if tool_name == "oracle_mes_so_report" and isinstance(result.get("evidence_contract"), dict):
            row_count = 1  # one structured report envelope, not a business-row count
        elif tool_name == "oracle_mes_resolve_so_routing":
            sap = result.get("sap_operation_context") or result.get("sap_routing") or {}
            mes = result.get("mes_routing") or {}
            row_count = len(sap.get("operations", [])) + len(mes.get("stations", []))
        elif tool_name == "oracle_mes_so_quality_wip_material" and all(
            key in result for key in ("quality", "wip", "material")
        ):
            row_count = 1  # structured evidence envelope; nested sources keep their own counts
        elif tool_name == "oracle_mes_daily_production_report" and ("finished_good" in result or "smt" in result):
            row_count = 1  # aggregate report envelope; underlying row pagination is not exposed
        elif tool_name == "oracle_mes_latest_packed_order" and result.get("found") is True:
            row_count = 1
    nested_unit_traceability = result.get("unit_traceability")
    if page_exhausted is None:
        completeness = str(result.get("completeness") or "").strip().upper()
        page_exhausted = (
            result.get("page_exhausted") is True
            or result.get("complete") is True
            or (isinstance(result.get("has_more"), bool) and not result.get("has_more"))
            or completeness == "COMPLETE"
            or (
                isinstance(nested_unit_traceability, dict)
                and nested_unit_traceability.get("page_exhausted") is True
            )
        )
    if result.get("truncated") is True:
        page_exhausted = False
    if scope_complete is None:
        completeness = str(result.get("completeness") or "").strip().upper()
        scope_complete = (
            result.get("scope_complete") is True
            or result.get("complete") is True
            or (isinstance(result.get("has_more"), bool) and not result.get("has_more"))
            or completeness == "COMPLETE"
            or (
                isinstance(nested_unit_traceability, dict)
                and nested_unit_traceability.get("scope_complete") is True
            )
        )
    if result.get("truncated") is True:
        scope_complete = False
    return {
        **result,
        "row_count": row_count,
        "raw_rows": rows,
        "page_exhausted": bool(page_exhausted),
        "scope_complete": scope_complete,
        "objects_queried": list(_OBJECTS.get(tool_name, ())),
        "predicates_used": result.get("predicates_used", []),
        "verified_columns": result.get("verified_columns", []),
    }


def _fpy_trend_adapter(part_no: str, station: str, limit: int = 10) -> dict[str, Any]:
    candidates = oracle_mes.find_orders_by_part(part_no=part_no, limit=limit)
    orders = candidates.get("orders", [])

    def get_ci(row: dict[str, Any], key: str) -> Any:
        target = key.lower()
        return next((value for name, value in row.items() if str(name).lower() == target), None)

    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for candidate in orders:
        order_no = get_ci(candidate, "mes_order_no") or get_ci(candidate, "source_mes_order_no")
        if not order_no:
            errors.append({"order_no": "", "error": "MISSING_MES_ORDER_NO"})
            continue
        try:
            fpy = oracle_mes.station_fpy_by_mapped_orders(
                station=station,
                target_order_no=str(order_no),
                part_no=part_no,
            )
            station_rows = [
                row
                for order_result in fpy.get("fpy_by_order", [])
                for row in order_result.get("station_results", [])
                if int(row.get("denominator_units") or row.get("DENOMINATOR_UNITS") or 0) > 0
            ]
            results.append({
                "target_order_no": str(order_no),
                "station_rows": station_rows,
                "evidence": fpy,
            })
        except Exception as exc:
            errors.append({"order_no": str(order_no), "error": type(exc).__name__})

    orders_with_data = [item for item in results if item["station_rows"]]
    def pick(row: dict[str, Any], upper: str, lower: str) -> Any:
        return row[upper] if upper in row else row.get(lower)

    observations = [
        {
            "order_no": item["target_order_no"],
            "machine_id": pick(row, "MACHINE_ID", "machine_id"),
            "fpy_percent": pick(row, "FPY_PERCENT", "fpy_percent"),
            "denominator_units": pick(row, "DENOMINATOR_UNITS", "denominator_units"),
            "first_pass_units": pick(row, "FIRST_PASS_UNITS", "first_pass_units"),
            "first_fail_units": pick(row, "FIRST_FAIL_UNITS", "first_fail_units"),
        }
        for item in results for row in item["station_rows"]
    ]
    numeric_observations = [item for item in observations if isinstance(item["fpy_percent"], (int, float))]
    lowest_observed = min(numeric_observations, key=lambda item: item["fpy_percent"]) if numeric_observations else None
    highest_observed = max(numeric_observations, key=lambda item: item["fpy_percent"]) if numeric_observations else None
    complete = (
        candidates.get("truncated") is False
        and not errors
        and len(orders_with_data) >= 3
    )
    status = "CANDIDATE_TREND" if complete else "INSUFFICIENT_DATA"
    payload = {
        "status": status,
        "part_no": part_no,
        "station": station,
        "candidate_order_count": len(orders),
        "orders_checked": len(results),
        "orders_with_station_data": len(orders_with_data),
        "observation_count": len(observations),
        "observations": observations,
        "lowest_observed": lowest_observed,
        "highest_observed": highest_observed,
        "fpy_by_order": results,
        "query_errors": errors,
        "truncated": candidates.get("truncated"),
        "trend_eligible": complete,
        "total_relation": "eq" if candidates.get("truncated") is False else "gte",
        "total_count": len(orders),
        "limitations": [
            "FPY is calculated separately per SO; values are not pooled across orders.",
            "Only direct LINK_ORDER_PCB edges are included; no recursive level traversal is assumed.",
            "At least three independent SOs with non-zero station denominators are required.",
            "Counterexample review is required before reusable rule promotion.",
        ],
    }
    payload["row_count"] = len(orders)
    payload["raw_rows"] = orders
    return _envelope(
        "oracle_mes_part_station_fpy_trend",
        payload,
        page_exhausted=complete,
        scope_complete=complete,
    )


def _sap_order_components_envelope(**kwargs) -> dict[str, Any]:
    started_at = datetime.now(timezone.utc).isoformat()
    result = sap_oracle.order_component_requirements(**kwargs)
    completed_at = datetime.now(timezone.utc).isoformat()
    complete = result.get("pagination_complete") is True and not result.get("error")
    result["row_count"] = len(result.get("rows", []))
    result["page_exhausted"] = complete
    result["scope_complete"] = complete
    result["objects_queried"] = ["SAPSR3.RESB@S4", "TRACE.MV_PP_ORDER"]
    result["timeout_ms"] = 30000
    result["query_started_at"] = started_at
    result["query_completed_at"] = completed_at
    result["observed_at"] = completed_at
    result["read_only"] = True
    result["access_mode"] = "explicit_live_s4_opt_in"
    result["source_scope"] = {
        "order_no": str(kwargs.get("order_no", "")),
        "aufnr": result.get("normalized_aufnr"),
        "mandt": "500",
        "row_limit": int(kwargs.get("limit", 200)),
    }
    return _envelope(
        "sap_order_component_requirements", result,
        page_exhausted=complete,
        scope_complete=complete,
    )


def _production_evidence_envelope(**kwargs) -> dict[str, Any]:
    result = oracle_mes.so_production_evidence(**kwargs)
    source_rows = result.get("sources", [])
    row_count = sum(int(item.get("records") or 0) for item in source_rows)
    result["row_count"] = row_count
    complete = not result.get("source_errors") and all(
        item.get("status") in {"rows", "empty"} for item in source_rows
    )
    return _envelope(
        "oracle_mes_so_production_evidence", result,
        page_exhausted=complete,
        scope_complete=complete,
    )


def _find_orders_envelope(**kwargs) -> dict[str, Any]:
    result = oracle_mes.find_orders_by_part(**kwargs)
    complete = result.get("truncated") is False
    return _envelope(
        "oracle_mes_find_orders_by_part", result,
        page_exhausted=complete, scope_complete=complete,
    )


def _line_timeline_envelope(
    *,
    line_description: str,
    limit: int = 250,
    date_from: str | None = None,
    date_to: str | None = None,
    max_pages: int = 20,
) -> dict[str, Any]:
    """Exhaust stable Line Control keyset pages within one exact line/time scope."""
    if not 1 <= max_pages <= 20:
        raise ValueError("max_pages must be between 1 and 20")
    rows: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int]] = set()
    cursor: dict[str, Any] | None = None
    errors: list[str] = []
    final_result: dict[str, Any] = {}

    for page_number in range(1, max_pages + 1):
        arguments: dict[str, Any] = {
            "line_description": line_description,
            "limit": limit,
            "date_from": date_from,
            "date_to": date_to,
        }
        if cursor:
            arguments.update(cursor)
        try:
            result = oracle_mes.line_timeline(**arguments)
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {str(exc)[:200]}")
            break
        if not isinstance(result, dict):
            errors.append("Line Timeline returned a non-object response.")
            break

        page_rows = result.get("rows") if isinstance(result.get("rows"), list) else []
        page_keys: list[tuple[str, int]] = []
        for row in page_rows:
            if not isinstance(row, dict):
                errors.append("Line Timeline returned a non-object row.")
                break
            raw_time = row.get("CURSOR_START_EVENT") or row.get("cursor_start_event")
            raw_id = row.get("ID") if row.get("ID") is not None else row.get("id")
            if raw_time is None or raw_id is None:
                errors.append("A row is missing its stable (cursor_start_event, id) key.")
                break
            key = (str(raw_time), int(raw_id))
            if key in seen_keys:
                errors.append("A duplicate timeline cursor key was returned across pages.")
                break
            seen_keys.add(key)
            page_keys.append(key)
        if errors:
            break

        rows.extend(page_rows)
        pages.append({
            "page": page_number,
            "row_count": len(page_rows),
            "page_exhausted": result.get("page_exhausted") is True,
            "scope_complete": result.get("scope_complete") is True,
            "cursor_key_unique": result.get("cursor_key_unique") is True,
            "after_start_event": arguments.get("after_start_event"),
            "after_id": arguments.get("after_id"),
        })
        final_result = result

        if result.get("page_exhausted") is True:
            break
        if result.get("page_exhausted") is not False:
            errors.append("Source did not provide an explicit page_exhausted state.")
            break
        next_cursor = result.get("next_cursor")
        if (
            not isinstance(next_cursor, dict)
            or not next_cursor.get("after_start_event")
            or next_cursor.get("after_id") is None
            or result.get("cursor_key_unique") is not True
        ):
            errors.append("Continuation is required but no safe unique cursor was supplied.")
            break
        normalized_cursor = {
            "after_start_event": str(next_cursor["after_start_event"]),
            "after_id": int(next_cursor["after_id"]),
        }
        if normalized_cursor == cursor:
            errors.append("Line Timeline cursor did not advance.")
            break
        cursor = normalized_cursor
    else:
        if not final_result.get("page_exhausted"):
            errors.append(f"Maximum page bound reached ({max_pages}).")

    complete = bool(
        pages
        and final_result.get("page_exhausted") is True
        and not errors
        and all(page["cursor_key_unique"] for page in pages)
    )
    aggregate = {
        **final_result,
        "line_description": line_description,
        "rows": rows,
        "row_count": len(rows),
        "limit_per_page": limit,
        "pages_checked": len(pages),
        "pages": pages,
        "page_exhausted": complete,
        "scope_complete": complete,
        "has_more": not complete,
        "pagination_status": "EXHAUSTED" if complete else (
            "CONTINUATION_ERROR" if errors else "CONTINUATION_REQUIRED"
        ),
        "pagination_errors": errors,
        "read_only": True,
    }
    return _envelope(
        "oracle_mes_line_timeline",
        aggregate,
        page_exhausted=complete,
        scope_complete=complete,
    )


def _ict_failures_envelope(
    *,
    order_no: str,
    part_no: str | None = None,
    barcode: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Return exact-scope first-time ICT failures; an exhausted empty result means zero failures."""
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    fetched = oracle_mes.ict_failures(
        order_no=order_no,
        part_no=part_no,
        barcode=barcode,
        limit=limit + 1,
    )
    has_more = len(fetched) > limit
    rows = fetched[:limit]
    result = {
        "order_no": order_no,
        "part_no": part_no,
        "barcode": barcode,
        "rows": rows,
        "failure_count": len(rows),
        "limit": limit,
        "has_more": has_more,
        "status": "FAILURES_FOUND" if rows else "NO_FIRST_TIME_ICT_FAILURES_FOUND",
        "empty_result_is_valid": True,
        "empty_result_semantics": (
            "No STATUS=0 AND FIRST_TIME=1 ICT failure rows were found in this exact scope. "
            "This does not prove that ICT tests were absent; inspect station population in production evidence."
        ),
    }
    return _envelope(
        "oracle_mes_ict_failures",
        result,
        page_exhausted=not has_more,
        scope_complete=not has_more,
    )


def _packing_traceability_all_pages(
    connector,
    *,
    identifier_name: str,
    identifier_value: str,
    limit: int = 250,
) -> dict[str, Any]:
    """Collect all exact Box/Pallet pages while the source proves a safe cursor."""
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 250:
        raise ValueError("packing report page size must be between 1 and 250")
    rows: list[dict[str, Any]] = []
    page_summaries: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    after_barcode: str | None = None
    seen_cursors: set[str] = set()
    first_page: dict[str, Any] = {}
    page_exhausted = False
    max_pages = 20

    for page_number in range(1, max_pages + 1):
        arguments = {identifier_name: identifier_value, "limit": limit}
        if after_barcode is not None:
            arguments["after_barcode"] = after_barcode
        try:
            page = connector(**arguments)
        except Exception as exc:
            errors.append({"page": str(page_number), "error": type(exc).__name__})
            break
        if not isinstance(page, dict):
            errors.append({"page": str(page_number), "error": "INVALID_PAGE_PAYLOAD"})
            break
        if page_number == 1:
            first_page = page
        page_rows = page.get("rows")
        if not isinstance(page_rows, list):
            errors.append({"page": str(page_number), "error": "MISSING_ROWS_ARRAY"})
            break
        rows.extend(row for row in page_rows if isinstance(row, dict))
        page_summaries.append({
            "page": page_number,
            "after_barcode": after_barcode,
            "row_count": len(page_rows),
            "page_exhausted": page.get("page_exhausted") is True,
            "cursor_key_unique": page.get("cursor_key_unique") is True,
        })
        if page.get("page_exhausted") is True:
            page_exhausted = True
            break
        next_cursor = page.get("next_after_barcode")
        if page.get("cursor_key_unique") is not True or not isinstance(next_cursor, str) or not next_cursor:
            errors.append({"page": str(page_number), "error": "UNSAFE_OR_MISSING_CURSOR"})
            break
        if next_cursor in seen_cursors or (after_barcode is not None and next_cursor <= after_barcode):
            errors.append({"page": str(page_number), "error": "NON_ADVANCING_CURSOR"})
            break
        seen_cursors.add(next_cursor)
        after_barcode = next_cursor
    else:
        errors.append({"page": str(max_pages), "error": "MAX_PAGE_BUDGET_REACHED"})

    customer_values = [str(row.get("CUSTOMER_BARCODE")) for row in rows if row.get("CUSTOMER_BARCODE") is not None]
    internal_values = [str(row.get("INTERNAL_BARCODE")) for row in rows if row.get("INTERNAL_BARCODE") is not None]
    total_count = first_page.get("reported_total_count")
    reported_customer_count = first_page.get("reported_distinct_barcode_count")
    reported_internal_count = first_page.get("reported_distinct_internal_barcode_count")
    no_duplicate_customers = len(customer_values) == len(set(customer_values))
    no_duplicate_internal = len(internal_values) == len(set(internal_values))
    reconciled = (
        page_exhausted
        and not errors
        and first_page.get("count_error") is None
        and isinstance(total_count, int)
        and len(rows) == total_count
        and isinstance(reported_customer_count, int)
        and len(set(customer_values)) == reported_customer_count
        and isinstance(reported_internal_count, int)
        and len(set(internal_values)) == reported_internal_count
        and no_duplicate_customers
        and no_duplicate_internal
    )
    return {
        **first_page,
        "rows": rows,
        "row_count": len(rows),
        "unit_count": len(set(customer_values)),
        "internal_barcode_count": len(set(internal_values)),
        "page_count": len(page_summaries),
        "pages": page_summaries,
        "page_exhausted": page_exhausted,
        "scope_complete": reconciled,
        "has_more": not page_exhausted,
        "pagination_status": "EXHAUSTED" if page_exhausted else "PARTIAL",
        "source_errors": errors,
        "reconciliation": {
            "reported_total_count": total_count,
            "rows_returned": len(rows),
            "distinct_customer_barcodes": len(set(customer_values)),
            "reported_distinct_customer_barcodes": reported_customer_count,
            "distinct_internal_barcodes": len(set(internal_values)),
            "reported_distinct_internal_barcodes": reported_internal_count,
            "no_duplicate_customer_barcodes": no_duplicate_customers,
            "no_duplicate_internal_barcodes": no_duplicate_internal,
            "passed": reconciled,
        },
        "identifier": {identifier_name: identifier_value},
    }


def _box_traceability_report_envelope(**kwargs: Any) -> dict[str, Any]:
    result = _packing_traceability_all_pages(
        oracle_mes.box_traceability,
        identifier_name="box_barcode", identifier_value=kwargs["box_barcode"],
        limit=kwargs.get("limit", 250),
    )
    return _envelope(
        "oracle_mes_box_traceability", result,
        page_exhausted=result["page_exhausted"], scope_complete=result["scope_complete"],
    )


def _pallet_traceability_report_envelope(**kwargs: Any) -> dict[str, Any]:
    result = _packing_traceability_all_pages(
        oracle_mes.pallet_traceability,
        identifier_name="pallet_barcode", identifier_value=kwargs["pallet_barcode"],
        limit=kwargs.get("limit", 250),
    )
    return _envelope(
        "oracle_mes_pallet_traceability", result,
        page_exhausted=result["page_exhausted"], scope_complete=result["scope_complete"],
    )


def _ppds_history_analytics_envelope(
    *,
    snapshot_id: str,
    order_no: str | None = None,
    material_no: str | None = None,
    category: str | None = None,
    size: int = 1000,
    max_pages: int = 20,
) -> dict[str, Any]:
    """Exhaust a bounded PPDS snapshot scope using the registered PIT cursor contract."""
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 20:
        raise ValueError("max_pages must be between 1 and 20")
    if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= 1000:
        raise ValueError("size must be between 1 and 1000")

    hits: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    cursor_json: str | None = None
    seen_cursors: set[str] = set()
    errors: list[str] = []
    first_result: dict[str, Any] = {}
    total_hits: int | None = None
    total_relation: str | None = None
    page_exhausted = False

    for page_number in range(1, max_pages + 1):
        result = _ppds_history_analytics(
            snapshot_id=snapshot_id,
            order_no=order_no,
            material_no=material_no,
            category=category,
            size=size,
            sort_order="asc",
            cursor_json=cursor_json,
        )
        if not isinstance(result, dict):
            errors.append("PPDS analytics returned a non-object response.")
            break
        if page_number == 1:
            first_result = result
            total_hits = result.get("total_hits") if isinstance(result.get("total_hits"), int) else None
            total_relation = result.get("total_relation")
        if result.get("status") != "OK":
            errors.append(str(result.get("error") or result.get("status") or "PPDS_QUERY_ERROR"))
            break

        page_hits = result.get("hits")
        if not isinstance(page_hits, list):
            errors.append("PPDS analytics response did not contain a hits array.")
            break
        duplicate = False
        for hit in page_hits:
            if not isinstance(hit, dict):
                errors.append("PPDS analytics returned a non-object hit.")
                duplicate = True
                break
            doc_id = hit.get("_id")
            if doc_id is not None:
                normalized_id = str(doc_id)
                if normalized_id in seen_ids:
                    errors.append("Duplicate PPDS document _id detected across pages.")
                    duplicate = True
                    break
                seen_ids.add(normalized_id)
        if duplicate:
            break
        hits.extend(page_hits)

        pagination = result.get("pagination") if isinstance(result.get("pagination"), dict) else {}
        has_more = result.get("has_more")
        if not isinstance(has_more, bool):
            has_more = pagination.get("has_more")
        if not isinstance(has_more, bool):
            errors.append("PPDS analytics response omitted explicit has_more state.")
            break
        pages.append({
            "page": page_number,
            "hits_count": len(page_hits),
            "has_more": has_more,
            "cursor_used": cursor_json is not None,
        })
        if not has_more:
            page_exhausted = True
            break

        next_cursor = result.get("next_cursor") or pagination.get("next_cursor")
        if isinstance(next_cursor, str):
            next_cursor_json = next_cursor
            try:
                parsed_cursor = json.loads(next_cursor_json)
            except (TypeError, ValueError):
                errors.append("PPDS continuation cursor is not valid JSON.")
                break
            if not isinstance(parsed_cursor, dict) or not parsed_cursor:
                errors.append("PPDS continuation cursor must encode a non-empty object.")
                break
        elif isinstance(next_cursor, dict) and next_cursor:
            next_cursor_json = json.dumps(next_cursor, separators=(",", ":"), sort_keys=True)
        else:
            errors.append("PPDS continuation required but next_cursor is missing.")
            break
        if next_cursor_json in seen_cursors or next_cursor_json == cursor_json:
            errors.append("PPDS continuation cursor repeated and did not advance.")
            break
        seen_cursors.add(next_cursor_json)
        cursor_json = next_cursor_json
    else:
        errors.append(f"Maximum PPDS page budget reached ({max_pages}).")

    complete = page_exhausted and not errors
    source = first_result.get("source", {}) if isinstance(first_result.get("source"), dict) else {}
    scope = first_result.get("scope", {}) if isinstance(first_result.get("scope"), dict) else {}
    response = {
        "status": "OK" if not errors else ("ERROR" if not hits else "PARTIAL"),
        "source": source,
        "scope": scope,
        "snapshot_id": snapshot_id,
        "index_name": source.get("index") or first_result.get("index_name") or "mining_ztb_ppds_history",
        "hits": hits,
        "hits_count": len(hits),
        "row_count": len(hits),
        "total_hits": total_hits,
        "total_relation": total_relation,
        "page_count": len(pages),
        "pages": pages,
        "has_more": not complete,
        "next_cursor": cursor_json if not complete else None,
        "page_exhausted": complete,
        "scope_complete": complete,
        "empty_result_is_valid": complete and not hits,
        "pagination_status": "EXHAUSTED" if complete else ("CONTINUATION_ERROR" if errors else "CONTINUATION_REQUIRED"),
        "pagination_errors": errors,
        "read_only": True,
        "objects_queried": ["ELASTICSEARCH:mining_ztb_ppds_history"],
        "source_profile": "INDEXED_SAP_ES",
        "snapshot_semantics": "immutable indexed snapshot; not current live SAP state",
    }
    return _envelope(
        "ppds_history_analytics",
        response,
        page_exhausted=complete,
        scope_complete=complete,
    )


def build_report_tool_handlers() -> dict[str, Any]:
    """Return the report's explicitly approved MES/ES tool adapter map."""
    def wrap(name: str, fn):
        def handler(**kwargs):
            result = fn(**kwargs)
            if not isinstance(result, dict):
                result = {"rows": result if isinstance(result, list) else []}
            rows = _rows_from(result)
            explicit_page = result.get("page_exhausted")
            explicit_scope = result.get("scope_complete")
            requested_limit = kwargs.get("limit") or result.get("limit")
            if explicit_page is None and isinstance(requested_limit, int):
                explicit_page = len(rows) < requested_limit
            if explicit_scope is None and explicit_page is not None:
                explicit_scope = bool(explicit_page)
            return _envelope(
                name, result,
                page_exhausted=explicit_page,
                scope_complete=explicit_scope,
            )
        return handler

    handlers = {
        "oracle_mes_resolve_so_genealogy": wrap("oracle_mes_resolve_so_genealogy", oracle_mes.resolve_so_genealogy),
        "oracle_mes_so_production_evidence": _production_evidence_envelope,
        "oracle_mes_so_timeline": wrap("oracle_mes_so_timeline", oracle_mes.so_timeline),
        "oracle_mes_so_report": wrap("oracle_mes_so_report", oracle_mes.so_report),
        "oracle_mes_resolve_so_routing": wrap("oracle_mes_resolve_so_routing", oracle_mes.resolve_so_routing),
        "oracle_mes_so_station_remaining": lambda **kwargs: _envelope(
            "oracle_mes_so_station_remaining", oracle_mes.so_station_remaining(**kwargs),
            page_exhausted=True, scope_complete=True,
        ),
        "oracle_mes_so_wip_by_routing": lambda **kwargs: _envelope(
            "oracle_mes_so_wip_by_routing", oracle_mes.so_station_wip_by_routing(**kwargs),
            page_exhausted=True, scope_complete=True,
        ),
        "oracle_mes_so_quality_wip_material": wrap("oracle_mes_so_quality_wip_material", oracle_mes.so_quality_wip_material),
        "sap_query_mined_data": wrap("sap_query_mined_data", _sap_query_mined_data),
        "ppds_history_analytics": _ppds_history_analytics_envelope,
        "sap_order_component_requirements": _sap_order_components_envelope,
        "oracle_mes_daily_production_report": wrap("oracle_mes_daily_production_report", oracle_mes.daily_production_report),
        "oracle_mes_line_output": wrap("oracle_mes_line_output", oracle_mes.line_output),
        "oracle_mes_line_current_state": wrap("oracle_mes_line_current_state", oracle_mes.line_current_state),
        "oracle_mes_line_timeline": _line_timeline_envelope,
        "oracle_mes_ict_failures": _ict_failures_envelope,
        "oracle_mes_ict_unit_test_evidence": wrap("oracle_mes_ict_unit_test_evidence", oracle_mes.ict_unit_test_evidence),
        "oracle_mes_customer_barcode_ict_failures": wrap(
            "oracle_mes_customer_barcode_ict_failures", oracle_mes.customer_barcode_ict_failures,
        ),
        "oracle_mes_internal_barcode_traceability": wrap(
            "oracle_mes_internal_barcode_traceability", oracle_mes.internal_barcode_traceability,
        ),
        "oracle_mes_so_unit_traceability": wrap(
            "oracle_mes_so_unit_traceability", oracle_mes.so_unit_traceability,
        ),
        "oracle_mes_box_traceability": _box_traceability_report_envelope,
        "oracle_mes_pallet_traceability": _pallet_traceability_report_envelope,
        "oracle_mes_find_orders_by_part": lambda **kwargs: _find_orders_envelope(**kwargs),
        "oracle_mes_latest_packed_order": lambda **kwargs: _envelope(
            "oracle_mes_latest_packed_order", oracle_mes.latest_packed_order(**kwargs),
            page_exhausted=True, scope_complete=True,
        ),
        "oracle_mes_part_station_fpy_trend": _fpy_trend_adapter,
    }
    return handlers


_REPORT_ENTITY_TYPES = {
    ReportKind.TRACEABILITY: ReportEntityType.SO_ORDER,
    ReportKind.PRODUCTION_ORDER: ReportEntityType.SO_ORDER,
    ReportKind.PRODUCTION_HEALTH: ReportEntityType.SHIFT,
    ReportKind.EFFICIENCY_OEE: ReportEntityType.LINE,
    ReportKind.TECHNICAL_PROCESS: ReportEntityType.SO_ORDER,
    ReportKind.CONTINUOUS_IMPROVEMENT: ReportEntityType.PART_MATERIAL,
    ReportKind.PPDS_HISTORY: ReportEntityType.PART_MATERIAL,
}


class MESMOMReportService:
    """Build and execute a governed MES/MOM report family."""

    def execute(
        self,
        *,
        report_kind: ReportKind | str,
        objective: str,
        filters: dict[str, str] | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        shift: str | None = None,
        knowledge_context: list[dict[str, Any]] | None = None,
        live_s4_enabled: bool = False,
    ) -> dict[str, Any]:
        kind = ReportKind(report_kind) if isinstance(report_kind, str) else report_kind
        parsed_from = datetime.fromisoformat(date_from) if date_from else None
        parsed_to = datetime.fromisoformat(date_to) if date_to else None
        request = build_report_request(
            objective=objective,
            entity_type=_REPORT_ENTITY_TYPES[kind],
            report_kind=kind,
            filters=list((filters or {}).items()),
            date_from=parsed_from,
            date_to=parsed_to,
            shift=shift,
            live_s4_enabled=live_s4_enabled,
        )
        handlers = build_report_tool_handlers()
        chain, report = execute_report_chain(request, handlers)
        metadata = {
            **report.metadata,
            "report_kind": kind.value,
            "report_metadata": chain.metadata.get("report_metadata", {}),
            "knowledge_context": knowledge_context or [],
            "source_policy": chain.metadata.get("source_policy", []),
            "read_only": True,
            "live_s4_enabled": request.live_s4_enabled,
        }
        report = replace(report, metadata=metadata)
        return {
            **report.as_dict(),
            "execution_chain": chain.as_dict(),
            "request": request.as_dict(),
        }

    def execute_entity(
        self,
        *,
        entity_type: ReportEntityType | str,
        objective: str,
        filters: dict[str, str],
        date_from: str | None = None,
        date_to: str | None = None,
        shift: str | None = None,
        knowledge_context: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Execute one exact-entity lookup (barcode, Box, Pallet, Part, Line or Shift)."""
        entity = ReportEntityType(entity_type) if isinstance(entity_type, str) else entity_type
        parsed_from = datetime.fromisoformat(date_from) if date_from else None
        parsed_to = datetime.fromisoformat(date_to) if date_to else None
        request = build_report_request(
            objective=objective,
            entity_type=entity,
            report_kind=None,
            filters=list(filters.items()),
            date_from=parsed_from,
            date_to=parsed_to,
            shift=shift,
            live_s4_enabled=False,
        )
        handlers = build_report_tool_handlers()
        chain, report = execute_report_chain(request, handlers)
        metadata = {
            **report.metadata,
            "report_kind": None,
            "report_metadata": chain.metadata.get("report_metadata", {}),
            "knowledge_context": knowledge_context or [],
            "source_policy": chain.metadata.get("source_policy", []),
            "read_only": True,
            "live_s4_enabled": False,
        }
        report = replace(report, metadata=metadata)
        return {
            **report.as_dict(),
            "execution_chain": chain.as_dict(),
            "request": request.as_dict(),
        }
