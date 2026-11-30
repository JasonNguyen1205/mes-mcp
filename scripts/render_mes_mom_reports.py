#!/usr/bin/env python3
"""Render structured MES/MOM MCP report payloads into Markdown and CSV artifacts."""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


def load_payload(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return value


def step(payload: dict[str, Any], name: str) -> dict[str, Any]:
    return (
        payload.get("metadata", {})
        .get("evidence_payloads", {})
        .get(name, {})
        .get("result", {})
    )


def cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    return str(value).replace("|", "\\|").replace("\n", " ")


def md_table(headers: list[str], rows: Iterable[Iterable[Any]]) -> str:
    output = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        output.append("| " + " | ".join(cell(value) for value in row) + " |")
    return "\n".join(output)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value, ensure_ascii=False, default=str)
                if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            })


def source_table(payload: dict[str, Any]) -> str:
    rows = []
    for item in payload.get("source_results", []):
        rows.append((
            item.get("tool_or_source"), item.get("profile"), item.get("status"),
            item.get("row_count"), item.get("page_exhausted"),
            item.get("scope_complete"), item.get("error"),
        ))
    return md_table(
        ["Source/tool", "Profile", "Status", "Rows", "Page exhausted", "Scope complete", "Error"],
        rows,
    )


def common(payload: dict[str, Any], title: str) -> list[str]:
    metadata = payload.get("metadata", {})
    return [
        f"# {title}",
        "",
        f"- Generated from MES MCP report execution: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"- Report status: **{payload.get('status', 'unknown')}**",
        f"- Evidence confidence: {payload.get('confidence', 'unknown')}",
        f"- Read-only: {metadata.get('read_only', True)}",
        f"- Live SAP S/4 enabled: {metadata.get('live_s4_enabled', False)}",
        "",
        "## Source execution and evidence coverage",
        source_table(payload),
        "",
        "## Report metadata and limitations",
        "```json",
        json.dumps(metadata.get("report_metadata", {}), ensure_ascii=False, indent=2, default=str),
        "```",
        "",
    ]


def render_traceability(payload: dict[str, Any], out: Path) -> str:
    report = step(payload, "semantic_order_report")
    timeline = step(payload, "build_timeline")
    evidence = report.get("evidence_contract", {})
    identity = evidence.get("identity", {})
    events = timeline.get("events", [])
    statuses = timeline.get("source_status", [])
    event_rows = [
        {key: value for key, value in event.items()}
        for event in events if isinstance(event, dict)
    ]
    write_csv(out / "timeline.csv", event_rows)
    times = [str(event.get("event_time")) for event in events if event.get("event_time")]
    source_lines = md_table(
        ["Source table", "Status", "Events", "Complete", "Truncated"],
        [(x.get("source_table"), x.get("status"), x.get("event_count"), x.get("complete"), x.get("truncated")) for x in statuses],
    )
    matrix = evidence.get("evidence_matrix", {})
    lines = common(payload, "Traceability Report — SO 1023944 / Part No 20003377")
    lines += [
        "## Identity resolution",
        f"- MES SO: `1023944`; Part No: `20003377`",
        f"- Canonical identity found: **{identity.get('found')}**",
        f"- Identity source: `{identity.get('source')}`",
        f"- Resolution note: {identity.get('fallback_reason') or 'No fallback required'}",
        "",
        "## Evidence matrix",
        md_table(["Evidence domain", "Verified"], [(key, value) for key, value in matrix.items()]),
        "",
        "## Timeline coverage",
        f"- Event count: **{timeline.get('event_count', len(events)):,}**",
        f"- First event: {min(times) if times else '—'}",
        f"- Last event: {max(times) if times else '—'}",
        f"- Timeline complete in queried scope: **{timeline.get('complete')}**",
        f"- Full event-level data: [`timeline.csv`](timeline.csv) ({len(events):,} rows)",
        "",
        source_lines,
        "",
        "## Interpretation",
        "The timeline contains production and finished-packing events, but the canonical SO/Part identity lookup did not resolve this order in the examined identity sources. The report therefore remains `AT_RISK`; event presence is not used to silently override the identity gate.",
        "",
        "All event-level barcode values returned by the source are preserved in `timeline.csv` and the raw JSON payload.",
    ]
    return "\n".join(lines) + "\n"


def render_production_order(payload: dict[str, Any], out: Path) -> str:
    report = step(payload, "semantic_order_report")
    remaining = step(payload, "station_remaining")
    wip = step(payload, "routing_wip")
    quality = step(payload, "quality_wip_material")
    sap = step(payload, "indexed_sap_context")
    live_sap = step(payload, "live_sap_component_demand")
    evidence = report.get("evidence_contract", {})
    identity = evidence.get("identity", {})
    matrix = evidence.get("evidence_matrix", {})
    remaining_rows = remaining.get("rows", [])
    wip_rows = wip.get("rows", [])
    write_csv(out / "station_remaining.csv", remaining_rows)
    write_csv(out / "routing_wip.csv", wip_rows)
    fpy_rows = []
    for station, station_result in quality.get("quality", {}).get("fpy_by_station", {}).items():
        for order_result in station_result.get("fpy_by_order", []):
            for row in order_result.get("station_results", []):
                fpy_rows.append({"station": station, **row})
    write_csv(out / "fpy_by_station.csv", fpy_rows)
    live_sap_rows = live_sap.get("rows", [])
    write_csv(out / "sap_live_resb_components.csv", live_sap_rows)
    live_sap_open = [row for row in live_sap_rows if float(row.get("OPEN_QTY") or 0) > 0]
    auxiliary_path = out.parent / "raw" / "sap_live_auxiliary_snapshots.json"
    auxiliary = json.loads(auxiliary_path.read_text(encoding="utf-8")) if auxiliary_path.exists() else {}
    def snapshot_rows(name: str) -> list[dict[str, Any]]:
        wrapper = auxiliary.get(name, {})
        result = wrapper.get("result", {}) if isinstance(wrapper, dict) else {}
        return result.get("rows", []) if isinstance(result, dict) else []
    afko_rows = snapshot_rows("AFKO")
    afpo_rows = snapshot_rows("AFPO")
    mard_rows = snapshot_rows("MARD")
    mchb_rows = snapshot_rows("MCHB")
    write_csv(out / "sap_live_afko.csv", afko_rows)
    write_csv(out / "sap_live_afpo.csv", afpo_rows)
    write_csv(out / "sap_live_mard.csv", mard_rows)
    write_csv(out / "sap_live_mchb.csv", mchb_rows)
    lines = common(payload, "Production Order Report — SO 1030671 / Part No 01899400")
    lines += [
        "## Order identity and evidence matrix",
        f"- Identity verified: **{identity.get('found')}**",
        f"- Identity source: `{identity.get('source')}`",
        md_table(["Evidence domain", "Verified"], [(key, value) for key, value in matrix.items()]),
        "",
        "## Station remaining",
        f"- Procedure source: `{remaining.get('source')}`",
        f"- Returned rows: {len(remaining_rows)}",
        f"- Detail: [`station_remaining.csv`](station_remaining.csv)",
        md_table(["Station", "Revised qty due", "Credited qty", "Remaining qty"], [
            (r.get("station_name") or r.get("station"), r.get("revised_qty_due"), r.get("qty"), r.get("remaining_qty"))
            for r in remaining_rows
        ]),
        "",
        "## Routing WIP",
        f"- Routing revision: {wip.get('revision')}",
        f"- WIP rows: {len(wip_rows)}; detail: [`routing_wip.csv`](routing_wip.csv)",
        md_table(["Station", "Counter", "Waiting qty", "Rule"], [
            (r.get("station"), r.get("counter"), r.get("waiting_qty"), r.get("rule")) for r in wip_rows
        ]),
        "",
        "## Quality and FPY evidence",
        f"- Quality collection status: {quality.get('status')}",
        f"- Station FPY detail: [`fpy_by_station.csv`](fpy_by_station.csv)",
        md_table(["Station", "Order", "Machine", "Tested", "First pass", "First fail", "FPY %"], [
            (r.get("station"), r.get("ORDER_NO"), r.get("MACHINE_ID"), r.get("UNITS_TESTED"), r.get("FIRST_PASS_UNITS"), r.get("FIRST_FAIL_UNITS"), r.get("FPY_PERCENT"))
            for r in fpy_rows
        ]),
        "",
        "## SAP indexed context",
        f"- Elasticsearch query status: `{sap.get('status')}`; total hits: {sap.get('total_hits')}",
        "",
        "## SAP Live S/4 — explicit read-only opt-in",
        f"- Enabled for this exact SO report: **{payload.get('metadata', {}).get('live_s4_enabled', False)}**",
        f"- Source: `{live_sap.get('source')}`; AUFNR: `{live_sap.get('normalized_aufnr')}`; client: `500`",
        f"- Reservation items: **{len(live_sap_rows)}**; pagination complete: **{live_sap.get('pagination_complete')}**",
        f"- Full RESB detail: [`sap_live_resb_components.csv`](sap_live_resb_components.csv)",
        md_table(["UOM", "Required", "Withdrawn", "Open"], [
            (row.get("uom"), row.get("required_qty"), row.get("withdrawn_qty"), row.get("open_qty"))
            for row in live_sap.get("demand_totals_by_uom", [])
        ]),
        "",
        "### Live production-order header and item",
        f"- AFKO rows: {len(afko_rows)}; detail: [`sap_live_afko.csv`](sap_live_afko.csv)",
        md_table(["AUFNR", "Basic start", "Basic finish", "Scheduled start", "Scheduled finish", "Order qty", "UOM", "Release date"], [
            (r.get("AUFNR"), r.get("GSTRP"), r.get("GLTRP"), r.get("GSTRS"), r.get("GLTRS"), r.get("GAMNG"), r.get("GMEIN"), r.get("FTRMI"))
            for r in afko_rows
        ]),
        f"- AFPO rows: {len(afpo_rows)}; detail: [`sap_live_afpo.csv`](sap_live_afpo.csv)",
        md_table(["Item", "Material", "Plant", "Planned qty", "Delivered qty", "UOM", "Deletion flag"], [
            (r.get("POSNR"), r.get("MATNR"), r.get("DWERK"), r.get("PSMNG"), r.get("WEMNG"), r.get("MEINS"), r.get("XLOEK"))
            for r in afpo_rows
        ]),
        "",
        "### Live stock check for the open component",
        f"- MARD exact plant/storage rows: {len(mard_rows)}; detail: [`sap_live_mard.csv`](sap_live_mard.csv)",
        md_table(["Material", "Plant", "Storage", "LABST", "INSME", "SPEME", "UMLME", "EINME", "RETME"], [
            (r.get("MATNR"), r.get("WERKS"), r.get("LGORT"), r.get("LABST"), r.get("INSME"), r.get("SPEME"), r.get("UMLME"), r.get("EINME"), r.get("RETME"))
            for r in mard_rows
        ]),
        f"- MCHB exact plant/storage batch rows: {len(mchb_rows)}; detail: [`sap_live_mchb.csv`](sap_live_mchb.csv)",
        "- MARD/MCHB are exact-scope stock evidence only; other storage locations, special stock, procurement, QM and need-date eligibility remain separate gates.",
        "",
        "### Open component reservation items",
        md_table(["Component", "Reservation", "Item", "Plant", "Need date", "Storage", "Required", "Withdrawn", "Open", "UOM", "PR", "PO"], [
            (row.get("COMP_PART_NO"), row.get("RSNUM"), row.get("RSPOS"), row.get("PLANT"), row.get("NEED_DATE"), row.get("LGORT"), row.get("REQUIRED_QTY"), row.get("WITHDRAWN_QTY"), row.get("OPEN_QTY"), row.get("UOM"), row.get("BANFN"), row.get("EBELN"))
            for row in live_sap_open
        ]),
        "",
        f"- Direct PR references: {live_sap.get('procurement_reference_summary', {}).get('direct_pr_item_references')}",
        f"- Direct PO references: {live_sap.get('procurement_reference_summary', {}).get('direct_po_item_references')}",
        "- Live SAP scope is fixed-purpose `SAPSR3.RESB@S4`, exact AUFNR, client 500, maximum 200 reservation items. Arbitrary SQL is not exposed through this report flag.",
        "",
        "## Material Readiness gate",
        "`UNVERIFIED` — this report does not establish component demand coverage, eligible stock, QM release, PO schedule/GR eligibility, UOM conversion, order allocation and need-date sufficiency as one reconciled calculation.",
    ]
    return "\n".join(lines) + "\n"


def render_production_health(payload: dict[str, Any], out: Path) -> str:
    daily = step(payload, "daily_production")
    fg = daily.get("finished_good", {})
    smt = daily.get("smt", {})
    by_line = fg.get("by_line", [])
    by_order = fg.get("by_order", [])
    smt_by_line = smt.get("by_line", [])
    write_csv(out / "finished_good_by_line.csv", by_line)
    write_csv(out / "finished_good_by_order.csv", by_order)
    write_csv(out / "smt_by_line.csv", smt_by_line)
    lines = common(payload, f"Production Health Report — {daily.get('report_date', 'unknown date')}")
    lines += [
        "## Reporting window",
        f"- {daily.get('window_start')} → {daily.get('window_end')} (MES day: 06:00→06:00)",
        "",
        "## Finished goods",
        f"- Units: **{fg.get('units', 0):,}**",
        f"- Boxes: **{fg.get('boxes', 0):,}**",
        f"- Orders: **{fg.get('orders', 0):,}**",
        f"- Line detail: [`finished_good_by_line.csv`](finished_good_by_line.csv)",
        md_table(["Line", "Line ID", "Units", "Boxes"], [
            (r.get("line_name"), r.get("LINE_ID"), r.get("units"), r.get("boxes")) for r in by_line
        ]),
        "",
        f"- Order detail: [`finished_good_by_order.csv`](finished_good_by_order.csv)",
        md_table(["SO", "Part No", "Line", "Units", "Boxes"], [
            (r.get("ORDER_NO"), r.get("part_no"), r.get("line_name"), r.get("units"), r.get("boxes")) for r in by_order
        ]),
        "",
        "## SMT",
        f"- Panels: **{smt.get('panels', 0):,}**",
        f"- Line detail: [`smt_by_line.csv`](smt_by_line.csv)",
        md_table(["Line", "Line ID", "Panels", "Orders"], [
            (r.get("line_name"), r.get("LINE_ID"), r.get("panels"), r.get("orders")) for r in smt_by_line
        ]),
        "",
        "## KPI limitations",
        "FPY is not aggregated without a validated station population and denominator. The MES day boundary is 06:00→06:00 and must be confirmed with KPI owners before official publication.",
        f"- Data source status: {cell(daily.get('data_source_status'))}",
        f"- Notes: {cell(daily.get('notes'))}",
    ]
    return "\n".join(lines) + "\n"


def render_oee(payload: dict[str, Any], out: Path) -> str:
    line_output = step(payload, "line_output")
    line_state = step(payload, "line_state")
    output_rows = line_output.get("rows", [])
    state_rows = line_state.get("rows", [])
    write_csv(out / "line_output.csv", output_rows)
    write_csv(out / "line_state.csv", state_rows)
    components = payload.get("metadata", {}).get("report_metadata", {}).get("oee_components", {})
    lines = common(payload, "Efficiency / OEE Evidence Report — Assembly 2 / Line ID 6")
    lines += [
        "## Line output evidence",
        f"- Source: `{line_output.get('source')}`; rows: {len(output_rows)}",
        f"- Detail: [`line_output.csv`](line_output.csv)",
        "",
        "## Line Control state",
        f"- Source: `{line_state.get('source')}`; rows: {len(state_rows)}",
        f"- Detail: [`line_state.csv`](line_state.csv)",
        md_table(["SO", "Part No", "State", "Produced", "FPY field", "Pass", "Fail", "PPH actual field", "PPH target", "Last update"], [
            (r.get("ORDER_NO"), r.get("PART_NO"), r.get("STATE"), r.get("PRODUCED_QTY"), r.get("FPY"), r.get("QTY_PASS"), r.get("QTY_FAIL"), r.get("PPH_ACTUAL"), r.get("PPH_TARGET"), r.get("LAST_UPDATE"))
            for r in state_rows
        ]),
        "",
        "## OEE component gates",
        md_table(["Component", "Evidence status"], [(key, value) for key, value in components.items()]),
        "",
        "**OEE is not calculated.** Availability lacks validated downtime/available-time evidence; Performance lacks validated standard-rate semantics and date scope; Quality lacks an aligned inspected/good population. The current line-output view returned no rows for Line ID 6. Raw Line Control fields are preserved without relabelling them as official OEE inputs.",
    ]
    return "\n".join(lines) + "\n"


def render_technical(payload: dict[str, Any], out: Path) -> str:
    production = step(payload, "production_evidence")
    ict = step(payload, "ict_failures")
    quality = step(payload, "quality_wip_material")
    routing = step(payload, "resolve_routing")
    source_rows = production.get("sources", [])
    write_csv(out / "production_evidence_sources.csv", source_rows)
    ict_rows = ict.get("rows", [])
    write_csv(out / "ict_failures.csv", ict_rows)
    fpy_rows = []
    for station, value in quality.get("quality", {}).get("fpy_by_station", {}).items():
        for order_result in value.get("fpy_by_order", []):
            for row in order_result.get("station_results", []):
                fpy_rows.append({"station": station, **row})
    write_csv(out / "fpy_by_station.csv", fpy_rows)
    lines = common(payload, "Technical / Process Report — SO 1030671 / Part No 01899400")
    lines += [
        "## Routing context",
        f"- SAP operations: {len((routing.get('sap_operation_context') or {}).get('operations', []))}",
        f"- MES route stations: {len((routing.get('mes_routing') or {}).get('stations', []))}",
        "- SAP operation context and MES route remain separate evidence domains.",
        "",
        "## Actual production and packing evidence",
        md_table(["Source", "Status", "Records", "Units", "Boxes", "Pallets", "Status 1", "Status 0", "First event", "Last event", "Error"], [
            (r.get("source"), r.get("status"), r.get("records"), r.get("units"), r.get("boxes"), r.get("pallets"), r.get("status_1_records"), r.get("status_0_records"), r.get("first_event") or r.get("first_packing"), r.get("last_event") or r.get("last_packing"), r.get("error"))
            for r in source_rows
        ]),
        f"- Actual evidence found: {production.get('actual_evidence_found')}",
        f"- Packing evidence found: {production.get('packing_evidence_found')}",
        f"- Source errors: {cell(production.get('source_errors'))}",
        f"- Source detail: [`production_evidence_sources.csv`](production_evidence_sources.csv)",
        "",
        "## ICT failures",
        f"- Returned first-time ICT failure rows in this exact SO/Part scope: {len(ict_rows)}",
        f"- Detail: [`ict_failures.csv`](ict_failures.csv)",
        "",
        "## FPY evidence by station and machine",
        f"- Detail: [`fpy_by_station.csv`](fpy_by_station.csv)",
        md_table(["Station", "SO", "Machine", "Tested", "Pass", "Fail", "FPY %"], [
            (r.get("station"), r.get("ORDER_NO"), r.get("MACHINE_ID"), r.get("UNITS_TESTED"), r.get("FIRST_PASS_UNITS"), r.get("FIRST_FAIL_UNITS"), r.get("FPY_PERCENT"))
            for r in fpy_rows
        ]),
        "",
        "## Root-cause status",
        "Root-cause statements remain hypotheses only. The DATA_REWORK source returned a DatabaseError, and empty station sources do not prove that a process was never executed.",
    ]
    return "\n".join(lines) + "\n"


def render_ci(payload: dict[str, Any], out: Path) -> str:
    trend = step(payload, "fpy_trend_population")
    observations = trend.get("observations", [])
    write_csv(out / "fpy_observations.csv", observations)
    metadata = payload.get("metadata", {}).get("report_metadata", {})
    lines = common(payload, "Continuous Improvement Candidate Report — Part No 01899400 / ATE")
    lines += [
        "## Population and coverage",
        f"- Candidate SOs: **{trend.get('candidate_order_count')}**",
        f"- SOs checked: **{trend.get('orders_checked')}**",
        f"- SOs with station data: **{trend.get('orders_with_station_data')}**",
        f"- Machine/order observations: **{trend.get('observation_count')}**",
        f"- Trend eligible: **{trend.get('trend_eligible')}**",
        "",
        "## Per-order, per-machine FPY observations",
        "No cross-SO or cross-machine pooling is performed.",
        f"- Detail: [`fpy_observations.csv`](fpy_observations.csv)",
        md_table(["SO", "Machine", "Tested", "First pass", "First fail", "FPY %"], [
            (r.get("order_no"), r.get("machine_id"), r.get("denominator_units"), r.get("first_pass_units"), r.get("first_fail_units"), r.get("fpy_percent"))
            for r in observations
        ]),
        "",
        f"- Lowest observed: {cell(trend.get('lowest_observed'))}",
        f"- Highest observed: {cell(trend.get('highest_observed'))}",
        "",
        "## Learning governance",
        f"- Rule promotion status: **{metadata.get('rule_promotion_status', 'PENDING_COUNTEREXAMPLE_REVIEW')}**",
        f"- Acceptance: {metadata.get('trend_acceptance')}",
        f"- Status semantics: {metadata.get('report_status_semantics')}",
        "- The lowest observed order is a review candidate, not an automatically diagnosed defect. Counterexample and process-context review remain mandatory before knowledge promotion.",
    ]
    return "\n".join(lines) + "\n"


REPORTS = {
    "traceability": ("traceability.json", "traceability", render_traceability),
    "production_order": ("production_order.json", "production_order", render_production_order),
    "production_health": ("production_health.json", "production_health", render_production_health),
    "efficiency_oee": ("efficiency_oee.json", "efficiency_oee", render_oee),
    "technical_process": ("technical_process.json", "technical_process", render_technical),
    "continuous_improvement": ("continuous_improvement.json", "continuous_improvement", render_ci),
}


def render_all(input_dir: Path, output_dir: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = {"generated_at": datetime.now().astimezone().isoformat(), "reports": {}}
    for key, (filename, folder, renderer) in REPORTS.items():
        source = input_dir / filename
        if not source.exists():
            raise FileNotFoundError(source)
        payload = load_payload(source)
        report_dir = output_dir / folder
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "report.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        markdown = renderer(payload, report_dir)
        (report_dir / "report.md").write_text(markdown, encoding="utf-8")
        manifest["reports"][key] = {
            "status": payload.get("status"),
            "confidence": payload.get("confidence"),
            "source_count": len(payload.get("source_results", [])),
            "markdown": f"{folder}/report.md",
            "json": f"{folder}/report.json",
        }

    index_lines = [
        "# MES/MOM Intelligence — Report Pack (2026-11-20)",
        "",
        "This pack contains six live MES MCP report executions. The Production Order report additionally uses explicit, bounded SAP Live S/4 opt-in through the fixed-purpose RESB reader. Every report preserves source-level status, scope completeness and limitations. `COMPLETE` for Continuous Improvement means the bounded report evidence is complete; rule promotion remains pending counterexample review. See [`SAP_LIVE_READ_ONLY_POLICY.md`](../../../docs/reports/SAP_LIVE_READ_ONLY_POLICY.md) for access controls.",
        "",
        md_table(["Report", "Status", "Confidence", "Markdown", "Full JSON"], [
            (name.replace("_", " ").title(), item["status"], item["confidence"], f"[{item['markdown']}]({item['markdown']})", f"[{item['json']}]({item['json']})")
            for name, item in manifest["reports"].items()
        ]),
        "",
        "## Important scope notes",
        "- Traceability SO 1023944 / Part 20003377 has a complete 4,871-event timeline but unresolved canonical identity in `MV_PP_ORDER` / `SHOP_ORDER_HISTORY`; report remains AT_RISK.",
        "- Production Order SO 1030671 / Part 01899400 was re-run with explicit LIVE_S4 opt-in: AFKO/AFPO returned one row each; RESB returned 22 complete reservation items. One open component (20007476) remains at 7,280 ST. MARD is zero only in exact plant 6730/storage 673C scope; MCHB returned no batch rows. Material Readiness remains UNVERIFIED.",
        "- Production Health covers the 2026-11-19 MES day (06:00→06:00): FG and SMT figures are separate populations.",
        "- Efficiency/OEE for Assembly 2 has no rows from `LINECONTROL.V_LINE_OUTPUT`; OEE is deliberately null.",
        "- Technical/Process includes a `TRACE.DATA_REWORK` DatabaseError; other empty station sources are not proof of non-execution.",
        "- Continuous Improvement has ten SOs and per-machine ATE observations; no cross-SO pooling and no rule promotion.",
        "",
        "## Full-detail exports",
        "- Traceability: [`traceability/timeline.csv`](traceability/timeline.csv)",
        "- Production Order: [`production_order/station_remaining.csv`](production_order/station_remaining.csv), [`production_order/routing_wip.csv`](production_order/routing_wip.csv), [`production_order/fpy_by_station.csv`](production_order/fpy_by_station.csv), [`production_order/sap_live_afko.csv`](production_order/sap_live_afko.csv), [`production_order/sap_live_afpo.csv`](production_order/sap_live_afpo.csv), [`production_order/sap_live_resb_components.csv`](production_order/sap_live_resb_components.csv), [`production_order/sap_live_mard.csv`](production_order/sap_live_mard.csv), [`production_order/sap_live_mchb.csv`](production_order/sap_live_mchb.csv)",
        "- Production Health: [`production_health/finished_good_by_line.csv`](production_health/finished_good_by_line.csv), [`production_health/finished_good_by_order.csv`](production_health/finished_good_by_order.csv), [`production_health/smt_by_line.csv`](production_health/smt_by_line.csv)",
        "- Efficiency/OEE: [`efficiency_oee/line_state.csv`](efficiency_oee/line_state.csv), [`efficiency_oee/line_output.csv`](efficiency_oee/line_output.csv)",
        "- Technical/Process: [`technical_process/production_evidence_sources.csv`](technical_process/production_evidence_sources.csv), [`technical_process/fpy_by_station.csv`](technical_process/fpy_by_station.csv)",
        "- Continuous Improvement: [`continuous_improvement/fpy_observations.csv`](continuous_improvement/fpy_observations.csv)",
    ]
    (output_dir / "INDEX.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    manifest = render_all(args.input_dir, args.output_dir)
    for name, report in manifest["reports"].items():
        print(f"{name}: {report['status']} -> {report['markdown']}")
    print(f"INDEX: {args.output_dir / 'INDEX.md'}")


if __name__ == "__main__":
    main()
