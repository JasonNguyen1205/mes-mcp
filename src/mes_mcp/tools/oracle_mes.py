from __future__ import annotations

import re
from pathlib import Path

from ..bundles import ToolBundle
from ..config import AppSettings
from ..connectors.oracle_mes import (
    box_traceability,
    columns,
    connection_status,
    customer_barcode_ict_failures,
    daily_production_report,
    database_link_status,
    deliver_daily_production_report,
    find_orders_by_part,
    ict_failures,
    ict_unit_test_evidence,
    internal_barcode_traceability,
    kanban_layout_evidence,
    latest_packed_order,
    line_current_state,
    line_events,
    line_output,
    line_timeline,
    materialized_view_ddl,
    oracle_mes_program_inventory,
    oracle_mes_source_search,
    order_research,
    order_station_history,
    pallet_traceability,
    resolve_so_genealogy,
    resolve_so_routing,
    result_data_blob_sample,
    result_data_blob_samples,
    schema_inventory,
    schema_objects,
    semantic_column_candidates,
    semantic_objects,
    semantic_overlap,
    semantic_sample,
    so_material_transfer_evidence,
    so_production_evidence,
    so_quality_wip_material,
    so_report,
    so_station_remaining,
    so_station_throughput,
    so_station_wip_by_routing,
    so_timeline,
    so_unit_station_evidence,
    so_unit_traceability,
    station_fpy_by_mapped_orders,
    station_fpy_by_serials,
    table_access_metadata,
    write_daily_production_report,
)
from ..models.library import ToolDescriptor
from ..tool_metadata import register_tool


def _sanitize_public_knowledge(value: str) -> str:
    """Mask restricted historical ERP naming in RAG text before it reaches a model."""
    token = ''.join(chr(code) for code in (73, 70, 83))
    pattern = re.compile(
        rf"(?<!\w)(?:[\w$]+\.)*[\w$]*{re.escape(token)}[\w$]*(?!\w)",
        flags=re.IGNORECASE,
    )
    return pattern.sub("previous ERP", value)


def _iter_rag_documents(rag_root: Path) -> list[tuple[str, Path]]:
    """Return curated Markdown documents from MES and SAP knowledge roots."""
    return [
        (domain, path)
        for domain in ("mes", "sap")
        for path in sorted((rag_root / domain).rglob("*.md"))
        if path.is_file()
    ]


_RAG_STATUS_MARKER = re.compile(r"<!--\s*rag-status:\s*(current|historical)\s*-->", re.IGNORECASE)
_RAG_DATE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")


def _rag_query_intent(query: str) -> str:
    terms = {term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query)}
    if terms & {"historical", "history", "snapshot", "previous", "prior", "archived", "dated"}:
        return "historical"
    if terms & {"current", "currently", "latest", "live", "active", "today"}:
        return "current"
    return "current_or_unspecified"


def _rag_document_metadata(path: Path, text: str) -> tuple[str, str | None]:
    # Read explicit YAML-frontmatter freshness metadata without guessing from file age.
    frontmatter = ""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            frontmatter = parts[1]
    current_match = re.search(r"(?im)^is_current:\s*(true|false)\s*$", frontmatter)
    category_match = re.search(r"(?im)^category:\s*[\"']?([^\r\n\"']+)", frontmatter)
    date_match = re.search(r"(?im)^event_date:\s*[\"']?(20\d{2}-\d{2}-\d{2})", frontmatter)
    if current_match:
        status = "CURRENT" if current_match.group(1).lower() == "true" else "HISTORICAL"
    elif category_match and "historical" in category_match.group(1).lower():
        status = "HISTORICAL"
    else:
        status = "UNCLASSIFIED"
    event_date = date_match.group(1) if date_match else None
    if event_date is None:
        filename_date = _RAG_DATE.search(path.name)
        event_date = filename_date.group(1) if filename_date else None
    return status, event_date


def _mes_rag_search(query: str, limit: int = 8) -> dict:
    # Retrieve bounded curated passages with explicit freshness classification.
    if not query.strip():
        raise ValueError("query is required")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    rag_root = Path(__file__).resolve().parents[3] / "rag"
    # Discover curated Markdown dynamically; never infer freshness from file modification time.
    documents = _iter_rag_documents(rag_root)
    terms = {term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query) if len(term) > 1}
    query_intent = _rag_query_intent(query)
    hits = []
    for domain, path in documents:
        document_text = path.read_text(encoding="utf-8")
        document_status, document_date = _rag_document_metadata(path, document_text)
        passage_status = document_status
        section = "Document introduction"
        for paragraph in re.split(r"\n\s*\n", document_text):
            markers = _RAG_STATUS_MARKER.findall(paragraph)
            if markers:
                passage_status = markers[-1].upper()
            clean_paragraph = _RAG_STATUS_MARKER.sub("", paragraph)
            headings = re.findall(r"(?m)^#{1,6}\s+(.+)$", clean_paragraph)
            if headings:
                section = headings[0].strip()
            normalized = " ".join(clean_paragraph.split())
            if not normalized:
                continue
            if query_intent != "historical" and passage_status == "HISTORICAL":
                continue
            if query_intent == "historical" and passage_status == "CURRENT":
                continue
            safe_text = _sanitize_public_knowledge(normalized)
            safe_section = _sanitize_public_knowledge(section)
            haystack = safe_text.lower()
            score = sum(1 for term in terms if term in haystack)
            if path.name == "ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md":
                identity_terms = terms & {"aufnr", "order_no", "bridge", "identity"}
                date_terms = terms & {"gstrp", "gltrp", "gstrs", "gltrs", "mv_pp_order"}
                identity_paragraph = "AUFNR" in safe_text.upper() and bool(identity_terms)
                date_paragraph = "MV_PP_ORDER" in safe_text.upper() and bool(date_terms)
                if identity_paragraph or date_paragraph:
                    score += 12
            if score:
                relative = path.relative_to(rag_root / domain).as_posix()
                source = relative if domain == "mes" else f"sap/{relative}"
                event_date_match = _RAG_DATE.search(section) or _RAG_DATE.search(normalized)
                event_date = event_date_match.group(1) if event_date_match else document_date
                hits.append({
                    "source": source,
                    "section": safe_section,
                    "score": score,
                    "text": safe_text[:1800],
                    "freshness_status": passage_status,
                    "is_current": True if passage_status == "CURRENT" else False if passage_status == "HISTORICAL" else None,
                    "event_date": event_date,
                })
    hits.sort(key=lambda item: (-item["score"], item["source"]))
    return {
        "query": query,
        "query_intent": query_intent,
        "count": min(limit, len(hits)),
        "results": hits[:limit],
        "retrieval": "lexical_keyword_with_freshness_classification",
        "note": "RAG context is guidance/evidence; re-query live MES for current production status.",
    }


def _validate_mes_report_evidence(
    claims: list[dict], knowledge_sources: list[dict], oracle_sources: list[dict],
) -> dict:
    """Deterministic evidence gate for material report claims."""
    knowledge_names = {
        str(item.get("source", "")).strip()
        for item in knowledge_sources if item.get("source")
    }
    oracle_names = {
        str(item.get("source", "")).strip()
        for item in oracle_sources if item.get("source")
    }
    results = []
    for index, claim in enumerate(claims, start=1):
        text = str(claim.get("claim", "")).strip()
        krefs = [str(x) for x in claim.get("knowledge_refs", [])]
        orefs = [str(x) for x in claim.get("oracle_refs", [])]
        needs_knowledge = claim.get("requires_knowledge", True)
        missing = []
        if not text:
            missing.append("claim text is required")
        if needs_knowledge and not any(ref in knowledge_names for ref in krefs):
            missing.append("no matching retrieved knowledge source")
        if not any(ref in oracle_names for ref in orefs):
            missing.append("no matching live Oracle source")
        results.append({
            "claim_index": index, "claim": text,
            "status": "READY" if not missing else "BLOCKED",
            "missing": missing,
        })
    blocked = sum(item["status"] == "BLOCKED" for item in results)
    return {
        "gate": "PASS" if claims and blocked == 0 else "BLOCKED",
        "claim_count": len(results), "blocked_claim_count": blocked,
        "claims": results,
        "note": "Checks source references are present; it does not prove semantic correctness of the cited evidence.",
    }


def build_oracle_mes_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(name="oracle_mes_inventory", namespace="oracle_mes",
                       description="Inventory all non-APEX tables and materialized views in TRACE or LINECONTROL, including full column metadata and up to five pseudonymized sample rows per object; BLOB values are decoded as JSON when valid.",
                       tags=["oracle", "mes", "catalog", "inventory", "sample"]),
        ToolDescriptor(name="oracle_mes_schema", namespace="oracle_mes",
                       description="Discover objects in TRACE and LINECONTROL, and SAPSR3 through DB link S4; optionally inspect columns.",
                       tags=["oracle", "mes", "metadata", "sap"]),
        ToolDescriptor(name="oracle_mes_semantic_objects", namespace="oracle_mes",
                       description="Discover MES_SERIAL, link, order, packaging and history objects from Oracle dictionary; no FK assumptions.",
                       tags=["oracle", "mes", "serial", "genealogy", "history"]),
        ToolDescriptor(name="oracle_mes_semantic_sample", namespace="oracle_mes",
                       description="Return a bounded sample from a discovered semantic object with stable pseudonyms for identifiers.",
                       tags=["oracle", "mes", "sample", "genealogy"]),
        ToolDescriptor(name="oracle_mes_semantic_overlap", namespace="oracle_mes",
                       description="Compare pseudonymized identifier values across bounded samples of two TRACE objects.",
                       tags=["oracle", "mes", "semantic", "relationship"]),
        ToolDescriptor(name="oracle_mes_semantic_column_candidates", namespace="oracle_mes",
                       description="Compare Oracle dictionary columns and propose candidate joins without asserting relationships.",
                       tags=["oracle", "mes", "dictionary", "relationship"]),
        ToolDescriptor(name="oracle_mes_materialized_view_ddl", namespace="oracle_mes",
                       description="Retrieve authoritative DDL and refresh/validity metadata for a local TRACE or LINECONTROL materialized view.",
                       tags=["oracle", "mes", "ddl", "metadata"]),
        ToolDescriptor(name="oracle_mes_connection_status", namespace="oracle_mes",
                       description="Check Oracle configuration readiness without exposing secret values.",
                       tags=["oracle", "mes", "health", "configuration"]),
        ToolDescriptor(name="oracle_mes_db_link_status", namespace="oracle_mes",
                       description="Check read connectivity to Oracle database link S4 without exposing endpoint credentials.",
                       tags=["oracle", "sap", "connectivity"]),
        ToolDescriptor(name="oracle_mes_result_data_blob_sample", namespace="oracle_mes",
                       description="Read one bounded raw TRACE.DATA_ICT.RESULT_DATA BLOB prefix using exact order_no, part_no and barcode filters. Returns Base64, UTF-8 preview, source size and truncation status; read-only, max 16KB.",
                       tags=["oracle", "mes", "ict", "blob", "result_data", "sample"]),
        ToolDescriptor(name="oracle_mes_ict_unit_test_evidence", namespace="oracle_mes",
                       description="Read bounded ICT attempts and parsed RESULT_DATA for one exact SO + Part No + full MES UID barcode. Resolves FA-to-PCBA mapping through exact TRACE.MES_INTERNAL_UID keys when present. Returns per-attempt program/version, raw status/FIRST_TIME, ordered test-step raw values and openFail records. No unit conversion or global status mapping.",
                       tags=["oracle", "mes", "ict", "test-run", "barcode", "traceability", "quality"]),
        ToolDescriptor(name="oracle_mes_result_data_blob_samples", namespace="oracle_mes",
                       description="NOT IMPLEMENTED: placeholder currently returns an empty list. Do not rely on random multi-SO BLOB sampling.",
                       tags=["oracle", "mes", "blob", "result_data", "sample", "defect"]),
        ToolDescriptor(name="oracle_mes_ict_failures", namespace="oracle_mes",
                       description="Query first-time ICT failures using TRACE.DATA_ICT.FIRST_TIME=1 (not FT), with optional exact filters. For FA orders, resolve and query the linked PCBA/MI order; an empty FA-order result does not establish no ICT activity.",
                       tags=["oracle", "mes", "quality", "ict"]),
        ToolDescriptor(name="oracle_mes_customer_barcode_ict_failures", namespace="oracle_mes",
                       description="Resolve an exact CUSTOMER_BARCODE through TRACE.LINK_BARCODE_HOUSING, then TRACE.MES_INTERNAL_UID to the linked PCBA order/part before querying raw first-time ICT failures from TRACE.DATA_ICT. Do not substitute the FA order/part from the housing row.",
                       tags=["oracle", "mes", "barcode", "customer-barcode", "ict", "quality"]),
        ToolDescriptor(name="oracle_mes_internal_barcode_traceability", namespace="oracle_mes",
                       description="Trace an exact MES_INTERNAL_UID.INTERNAL_UID / FRIWO barcode through exact LINK_BARCODE_PANEL.PCB_BARCODE, housing customer-barcode mapping, linked SO/part station events and FINISHED_GOOD_PS.INTERNAL_BARCODE packing rows.",
                       tags=["oracle", "mes", "barcode", "internal-barcode", "genealogy", "traceability"]),
        ToolDescriptor(name="oracle_mes_so_unit_traceability", namespace="oracle_mes",
                       description="Build one keyset-paginated FA/PCBA unit traceability page using exact MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING and FINISHED_GOOD_PS keys. Continue with next_after_internal_uid only when continuation.safe_to_continue=true. Returns full barcode, Box and Pallet identifiers; linked-source overflow blocks continuation. Does not scan history or infer serial normalization.",
                       tags=["oracle", "mes", "so", "part", "unit", "barcode", "genealogy", "packing"]),
        ToolDescriptor(name="oracle_mes_so_unit_station_evidence", namespace="oracle_mes",
                       description="Retrieve exact station-event timelines in bulk for up to 500 supplied MES internal UIDs across exact FA/PCBA order-part pairs. Each station source is independently keyset-paginated by INPUT_DATE and IDX; returns per-UID events, source checkpoints and explicit partial/error states. No inferred disposition.",
                       tags=["oracle", "mes", "so", "unit", "barcode", "station", "events", "traceability"]),
        ToolDescriptor(name="oracle_mes_box_traceability", namespace="oracle_mes",
                       description="Resolve an exact FINISHED_GOOD_PS.BARCODE_BOX and return unit-level customer/internal barcode, order, part, pallet and packing identifiers. Uses exact-scope COUNT(DISTINCT BARCODE) validation and after_barcode keyset continuation; continue until page_exhausted=true.",
                       tags=["oracle", "mes", "barcode", "box", "packing", "traceability"]),
        ToolDescriptor(name="oracle_mes_pallet_traceability", namespace="oracle_mes",
                       description="Resolve an exact FINISHED_GOOD_PS.BARCODE_PALETTE and return unit-level customer/internal barcode, box, order, part and packing identifiers. Uses exact-scope COUNT(DISTINCT BARCODE) validation and after_barcode keyset continuation; continue until page_exhausted=true.",
                       tags=["oracle", "mes", "barcode", "pallet", "packing", "traceability"]),
        ToolDescriptor(name="oracle_mes_find_orders_by_part", namespace="oracle_mes",
                       description="Find production-order candidates from TRACE.MV_PP_ORDER using the exact MES PART_NO mapping in TRACE.SHOP_ORDER_HISTORY. Join production order master to MES order history by normalized ORDER_NO/AUFNR. Do not use released-only TRACE.V_PRODUCTION_PLAN as the production-order population. A match does not prove execution.",
                       tags=["oracle", "mes", "so", "part", "evidence"]),
        ToolDescriptor(name="oracle_mes_resolve_so_routing", namespace="oracle_mes",
                       description="Resolve SAP operation/Work Center rows from TRACE.SAP_OPERATION_LIST; expose Work Center-based production-level classification as UNVERIFIED until the local mapping is validated. Resolve Part-level ROUTING and SO-level V_PRODUCTION_PLAN independently; reject VPP rows whose ORDER_NO does not match the exact requested order with status scope_mismatch. Neither route nor Work Center proves actual execution.",
                       tags=["oracle", "mes", "so", "routing"]),
        ToolDescriptor(name="oracle_mes_resolve_so_genealogy", namespace="oracle_mes",
                       description="Resolve FA↔PCBA order links through TRACE.MES_INTERNAL_UID, with LINK_BARCODE_HOUSING and LINK_BARCODE_PANEL as fallback evidence only when no verified UID edge exists. Do not infer unverified cross-order joins.",
                       tags=["oracle", "mes", "so", "genealogy"]),
        ToolDescriptor(name="oracle_mes_so_production_evidence", namespace="oracle_mes",
                       description="Collect direct and genealogy-derived production evidence for an SO across verified station sources and packing.",
                       tags=["oracle", "mes", "so", "production", "evidence"]),
        ToolDescriptor(name="oracle_mes_so_report", namespace="oracle_mes",
                       description="Evidence-gated read-only semantic SO report combining identity, routing, genealogy, actual production and packing; optionally includes the exact-key unit-level panel/UID/housing/finished-good traceability matrix.",
                       tags=["oracle", "mes", "so", "report", "evidence"]),
        ToolDescriptor(name="oracle_mes_latest_packed_order", namespace="oracle_mes",
                       description="Find the most recently packed order for a part using live TRACE.FINISHED_GOOD_PS records; read-only.",
                       tags=["oracle", "mes", "packing", "order", "traceability"]),
        ToolDescriptor(name="oracle_mes_order_research", namespace="oracle_mes",
                       description="Read-only order evidence pack. Production-order identity comes from TRACE.MV_PP_ORDER and MES Part mapping from TRACE.SHOP_ORDER_HISTORY. Includes the shared Part-level TRACE.ROUTING baseline by exact PART_NO as part_level_routing (mes_route_candidates is a legacy alias, not an SO plan); TRACE.V_PRODUCTION_PLAN is released-order-only planned-route evidence, not the order population. Query errors are not treated as empty. Includes packing, station, quality and material-transfer evidence.",
                       tags=["oracle", "mes", "order", "routing", "fpy", "rework", "materials"]),
        ToolDescriptor(name="oracle_mes_program_inventory", namespace="oracle_mes",
                       description="Always query live Oracle ALL_OBJECTS to list TRACE/LINECONTROL packages, package bodies, standalone procedures/functions with status and last DDL time. Do not use RAG or local inventory as current database truth.",
                       tags=["oracle", "mes", "dictionary", "package", "procedure"]),
        ToolDescriptor(name="oracle_mes_source_search", namespace="oracle_mes",
                       description="Search live Oracle ALL_SOURCE PL/SQL source lines by term (e.g. SO FULFILL, SO STATUS, FULLFIL, STATUS), optionally scoped to owner/object. Use for package/procedure/function discovery; RAG is not authoritative for current source.",
                       tags=["oracle", "mes", "source", "package", "procedure", "function"]),
        ToolDescriptor(name="oracle_mes_so_station_remaining", namespace="oracle_mes",
                       description="Preferred native MES MCP workflow for SO station balance: automatically retrieves relevant RAG knowledge first, then executes live TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC and returns each station's procedure QTY plus remaining_qty derived as REVISED_QTY_DUE - QTY. This replaces the retired Cline workflow; RAG is recorded as interpretation evidence, Oracle procedure output is operational evidence.",
                       tags=["oracle", "mes", "so", "station", "remaining", "rag", "workflow"]),
        ToolDescriptor(name="oracle_mes_so_wip_by_routing", namespace="oracle_mes",
                       description="Preferred live WIP-by-routing tool matching MESystem_FullStack BB ShopOrderStatus: resolve SO revision, get enabled MES route, count each station with COUNT_BY_ORDER_NO_PRC, calculate each waiting bucket as previous counter minus current counter, and query SCRAP separately. This is routing-bucket WIP, not serial-level location proof.",
                       tags=["oracle", "mes", "so", "wip", "routing", "bb"]),
        ToolDescriptor(name="oracle_mes_so_quality_wip_material", namespace="oracle_mes",
                       description="Build a read-only SO quality/WIP/material evidence snapshot. Keeps station FPY scopes separate, routing WIP separate from station remaining, and material transfer evidence separate from readiness.",
                       tags=["oracle", "mes", "so", "quality", "fpy", "wip", "material", "evidence"]),
        ToolDescriptor(name="oracle_mes_so_material_transfer", namespace="oracle_mes",
                       description="Read bounded newest-first material transfer evidence from TRACE.MATERIAL_TRANSFER (COMPONENT_PART_NO) and TRACE.MATERIAL_TRANSFER_BB (COMP_PART_NO). Source errors/empty results remain separate; transfers do not prove current readiness.",
                       tags=["oracle", "mes", "material", "traceability"]),
        ToolDescriptor(name="oracle_mes_so_station_throughput", namespace="oracle_mes",
                       description="Currently returns UNVERIFIED_SOURCE_EXCLUDED without querying production: the former legacy planning source is excluded and the replacement approved production-plan source plus SO-to-production-order bridge are not verified. Do not use as a throughput/OEE input until that gate is closed.",
                       tags=["oracle", "mes", "so", "station", "throughput", "quantity"]),
        ToolDescriptor(name="oracle_mes_station_fpy", namespace="oracle_mes",
                       description="Two FPY scopes: mode=mapped_so returns separate FPY per directly linked SO using LINK_ORDER_PCB; mode=serial_scope calculates only for supplied verified linked unit serials. ICT uses FIRST_TIME=1. Does not pool SOs in mapped_so mode.",
                       tags=["oracle", "mes", "fpy", "serial", "genealogy", "quality"]),
        ToolDescriptor(name="oracle_mes_order_timeline", namespace="oracle_mes",
                       description="Build a complete order-scoped timeline using bounded keyset pages with per-source checkpoints. Optional part_no narrows the scope; source query errors make the result incomplete rather than empty.",
                       tags=["oracle", "mes", "traceability", "timeline", "pagination"]),
        ToolDescriptor(name="oracle_mes_so_timeline", namespace="oracle_mes",
                       description="Build a unified provenance-backed SO timeline combining MES routing, verified SO genealogy, station/test/rework events, Line Control current state and finished/packing evidence.",
                       tags=["oracle", "mes", "so", "timeline", "evidence", "intelligence"]),
        ToolDescriptor(name="oracle_mes_kanban_layout_evidence", namespace="oracle_mes",
                       description="Read bounded Line Control layout and order equipment-plan evidence through fixed read-only queries; candidate destination mapping only.",
                       tags=["oracle", "mes", "kanban", "layout", "read_only"]),
        ToolDescriptor(name="oracle_mes_line_current_state", namespace="oracle_mes",
                       description="Read current Line Control state from LINECONTROL.LINE_LAST_STATE by MES order, line or part. Preserves ORDER_NO_WIP as a distinct WIP field.",
                       tags=["oracle", "mes", "line-control", "state", "wip"]),
        ToolDescriptor(name="oracle_mes_line_events", namespace="oracle_mes",
                       description="Read Line Control event history from LINECONTROL.LINE_EVENTS with state descriptions. ORDER_ID is explicitly treated as a numeric Line Control bridge, not canonical TRACE.ORDER_NO.",
                       tags=["oracle", "mes", "line-control", "events", "timeline"]),
        ToolDescriptor(name="oracle_mes_line_timeline", namespace="oracle_mes",
                       description="Read line-state intervals from LINECONTROL.V_TIMELINE_BY_LINE. Optional date_from/date_to use interval-overlap filtering so states beginning before the window are retained; reports calendar state share separately from official planned-time availability.",
                       tags=["oracle", "mes", "line-control", "timeline"]),
        ToolDescriptor(name="oracle_mes_line_output", namespace="oracle_mes",
                       description="Read Line Control actual/target PPH observations from LINECONTROL.V_LINE_OUTPUT.",
                       tags=["oracle", "mes", "line-control", "output", "pph"]),
        ToolDescriptor(name="oracle_mes_table_access_metadata", namespace="oracle_mes",
                       description="Zero-argument metadata-only DICTIONARY query for fixed target TRACE.SHOP_ORDER_HISTORY. Returns object, table statistics, partitioning, index, constraint, and column metadata with per-source completeness/truncation/error states. No business-row SELECT.",
                       tags=["oracle", "mes", "metadata", "dictionary", "readonly"]),
        ToolDescriptor(name="mes_report_evidence_validate", namespace="oracle_mes",
                       description="MANDATORY final evidence gate before delivering an MES report. For each material claim, provide retrieved knowledge source filenames and live Oracle source identifiers. Blocks claims missing required knowledge or Oracle provenance; does not replace human/agent semantic validation.",
                       tags=["mes", "report", "evidence", "validation", "gate"]),
        ToolDescriptor(name="mes_rag_search", namespace="oracle_mes",
                       description="MANDATORY prerequisite for MES analysis/reporting: retrieve applicable curated knowledge (schema, business logic, routing, genealogy, material, FPY and evidence rules) BEFORE planning Oracle queries. Record returned source and section. RAG defines interpretation only; all current facts/figures must then be verified in live Oracle. If retrieval is empty, disclose the knowledge gap.",
                       tags=["mes", "rag", "routing", "traceability", "fpy", "rework"]),
        ToolDescriptor(name="oracle_mes_daily_production_report", namespace="oracle_mes",
                       description="Build a read-only 06:00->06:00 finished-good/SMT report plus per-SO, per-machine full-order ATE FPY context. FPY is explicitly not date-aligned to the shift and is never pooled across SOs or machines; source completeness is exposed.",
                       tags=["oracle", "mes", "report", "production", "daily"]),
        ToolDescriptor(name="oracle_mes_write_daily_report", namespace="oracle_mes",
                       description="Generate the daily production report and write it to outputs/mes as Markdown.",
                       tags=["oracle", "mes", "report", "daily", "write"]),
        ToolDescriptor(name="oracle_mes_deliver_daily_report", namespace="oracle_mes",
                       description="Send the daily production report by email (SMTP) or Slack webhook. Credentials are read from environment variables only.",
                       tags=["oracle", "mes", "report", "daily", "delivery"]),
    )

    def register(server, settings: AppSettings, library) -> None:
        @register_tool(server, name="mes_report_evidence_validate", description="MANDATORY final gate for MES reports. Each claim must reference retrieved knowledge source filenames and live Oracle source identifiers; missing evidence blocks delivery. This checks reference presence, not semantic correctness.")
        def mes_report_evidence_validate(
            claims: list[dict], knowledge_sources: list[dict], oracle_sources: list[dict],
        ) -> dict:
            return _validate_mes_report_evidence(claims, knowledge_sources, oracle_sources)

        @register_tool(server, name="mes_rag_search", description="MANDATORY first step for MES analysis/reporting. Search relevant business domains before planning Oracle queries; record returned source and section. RAG defines semantics only; verify current facts and all figures in live Oracle. Empty retrieval must be disclosed as a knowledge gap.")
        def mes_rag_search(query: str, limit: int = 8) -> dict:
            return _mes_rag_search(query=query, limit=limit)

        @register_tool(server, name="oracle_mes_daily_production_report", description="Build a read-only daily production report using live Oracle MES queries only (TRACE.FINISHED_GOOD_PS and TRACE.SEMI_GOOD_SMD) for a 06:00->06:00 shift day. RAG is never used for report data. Defaults to yesterday. Does not write or send.")
        def oracle_mes_daily_production_report(report_date: str | None = None) -> dict:
            return daily_production_report(report_date=report_date)

        @register_tool(server, name="oracle_mes_write_daily_report", description="Query live Oracle MES and write the resulting daily production report to outputs/mes/<date>.md as Markdown. RAG is knowledge-only and is not used for figures.")
        def oracle_mes_write_daily_report(report_date: str | None = None, output_dir: str | None = None) -> dict:
            return write_daily_production_report(report_date=report_date, output_dir=output_dir)

        @register_tool(server, name="oracle_mes_deliver_daily_report", description="Send the daily production report by email or Slack webhook. Credentials are read from environment variables only (never passed as arguments).")
        def oracle_mes_deliver_daily_report(channel: str, target: str | None = None, report_date: str | None = None) -> dict:
            return deliver_daily_production_report(channel=channel, target=target, report_date=report_date)

        @register_tool(server, name="oracle_mes_inventory", description="Inventory all non-APEX tables and materialized views in TRACE or LINECONTROL, with complete column metadata and a small pseudonymized sample per object. BLOBs are parsed as JSON when valid.")
        def oracle_mes_inventory(owner: str, sample_limit: int = 3, max_objects: int = 500) -> dict:
            return schema_inventory(owner=owner, sample_limit=sample_limit, max_objects=max_objects)

        @register_tool(server, name="oracle_mes_schema", description="Discover local TRACE/LINECONTROL metadata and named SAPSR3 metadata candidates through @S4. SAP metadata access is allowlisted and does not grant business-row query access; empty/error results are inconclusive.")
        def oracle_mes_schema(owner: str | None = None, table_name: str | None = None) -> dict:
            if table_name:
                schema = (owner or "TRACE").upper()
                return {
                    "owner": schema,
                    "table": table_name.upper(),
                    "remote": schema == "SAPSR3",
                    "columns": columns(table_name, schema, remote=schema == "SAPSR3"),
                }
            return schema_objects(owner)

        @register_tool(server, name="oracle_mes_semantic_objects", description="Discover TRACE %MES_SERIAL%, link, order, packaging and history objects from dictionary metadata. No FK assumptions.")
        def oracle_mes_semantic_objects(owner: str = "TRACE", limit: int = 100) -> dict:
            return semantic_objects(owner=owner, limit=limit)

        @register_tool(server, name="oracle_mes_semantic_sample", description="Sample up to 100 rows from a dictionary-discovered semantic object. Identifier values are stable-pseudonymized by default.")
        def oracle_mes_semantic_sample(owner: str, table_name: str, limit: int = 20) -> dict:
            return semantic_sample(owner=owner, table_name=table_name, limit=limit)

        @register_tool(server, name="oracle_mes_semantic_overlap", description="Compare stable pseudonymized identifier values across bounded samples of two TRACE objects. Output is candidate evidence, not a proven relationship.")
        def oracle_mes_semantic_overlap(owner: str, table_a: str, table_b: str, limit: int = 100) -> dict:
            return semantic_overlap(owner=owner, table_a=table_a, table_b=table_b, limit=limit)

        @register_tool(server, name="oracle_mes_semantic_column_candidates", description="Compare TRACE dictionary columns between two discovered objects and return candidate join columns, not verified relationships.")
        def oracle_mes_semantic_column_candidates(owner: str, table_a: str, table_b: str) -> dict:
            return semantic_column_candidates(owner=owner, table_a=table_a, table_b=table_b)

        @register_tool(server, name="oracle_mes_materialized_view_ddl", description="Return DBMS_METADATA DDL and Oracle refresh/validity metadata for a local materialized view.")
        def oracle_mes_materialized_view_ddl(owner: str, view_name: str) -> dict:
            return materialized_view_ddl(owner=owner, view_name=view_name)

        @register_tool(server, name="oracle_mes_program_inventory", description="Query live Oracle ALL_OBJECTS for bounded TRACE/LINECONTROL package, package body, procedure and function inventory. Read-only; local snapshots and RAG are not current database truth.")
        def oracle_mes_program_inventory_tool(owner: str | None = None, include_standalone: bool = True) -> dict:
            return oracle_mes_program_inventory(owner=owner, include_standalone=include_standalone)

        @register_tool(server, name="oracle_mes_source_search", description="Search live Oracle ALL_SOURCE for PL/SQL text using a bounded term and optional TRACE/LINECONTROL owner/object filters. Read-only; result limit is enforced by the connector.")
        def oracle_mes_source_search_tool(
            query: str,
            owner: str | None = None,
            object_name: str | None = None,
            object_types: list[str] | None = None,
            limit: int = 300,
        ) -> dict:
            return oracle_mes_source_search(
                query=query, owner=owner, object_name=object_name,
                object_types=object_types, limit=limit,
            )

        @register_tool(server, name="oracle_mes_connection_status", description="Report whether Oracle and pseudonym configuration are present without returning secret values.")
        def oracle_mes_connection_status() -> dict:
            return connection_status()

        @register_tool(server, name="oracle_mes_db_link_status", description="Run a bounded read-only connectivity probe through database link S4. Status is query-scoped; failure does not prove permanent outage.")
        def oracle_mes_db_link_status() -> dict:
            return database_link_status()

        @register_tool(server, name="oracle_mes_result_data_blob_sample", description="Read one bounded raw TRACE.DATA_ICT.RESULT_DATA BLOB prefix using exact order_no, part_no and barcode filters. Returns Base64, UTF-8 preview, source size and truncation status; read-only, max 16KB.")
        def oracle_mes_result_data_blob_sample(
            order_no: str | None = None,
            barcode: str | None = None,
            part_no: str | None = None,
            max_bytes: int = 16384,
        ) -> dict:
            return result_data_blob_sample(
                order_no=order_no,
                barcode=barcode,
                part_no=part_no,
                max_bytes=max_bytes,
            )

        @register_tool(server, name="oracle_mes_ict_unit_test_evidence", description="Read exact-barcode ICT attempt history and parse each RESULT_DATA payload; all raw measurement values and openFail records are preserved.")
        def oracle_mes_ict_unit_test_evidence(
            order_no: str,
            part_no: str,
            barcode: str,
            limit: int = 10,
            include_test_steps: bool = True,
            include_raw_payload: bool = False,
        ) -> dict:
            return ict_unit_test_evidence(
                order_no=order_no,
                part_no=part_no,
                barcode=barcode,
                limit=limit,
                include_test_steps=include_test_steps,
                include_raw_payload=include_raw_payload,
            )

        @register_tool(server, name="oracle_mes_result_data_blob_samples", description="NOT IMPLEMENTED: placeholder currently returns an empty list. Do not rely on random multi-SO BLOB sampling.")
        def oracle_mes_result_data_blob_samples(
            table_name: str,
            sample_size: int = 100,
            max_bytes: int = 16_384,
        ) -> dict:
            return result_data_blob_samples(
                table_name,
                sample_size=sample_size,
                max_bytes=max_bytes,
            )

        @register_tool(server, name="oracle_mes_ict_failures", description="Read first-time ICT failures. Exact-match filters; max 1000 rows.")
        def oracle_mes_ict_failures(order_no: str | None = None, barcode: str | None = None,
                                    part_no: str | None = None, limit: int = 100) -> dict:
            rows = ict_failures(order_no=order_no, barcode=barcode, part_no=part_no, limit=limit)
            return {"count": len(rows), "rows": rows}

        @register_tool(server, name="oracle_mes_customer_barcode_ict_failures", description="Resolve an exact customer barcode through LINK_BARCODE_HOUSING and return only matching first-time ICT failures from DATA_ICT.")
        def oracle_mes_customer_barcode_ict_failures(customer_barcode: str, limit: int = 100) -> dict:
            return customer_barcode_ict_failures(customer_barcode=customer_barcode, limit=limit)

        @register_tool(server, name="oracle_mes_internal_barcode_traceability", description="Trace an exact MES internal UID/FRIWO barcode through LINK_BARCODE_PANEL, MES_INTERNAL_UID, housing link, linked order station histories and finished packing.")
        def oracle_mes_internal_barcode_traceability(internal_barcode: str, limit: int = 100) -> dict:
            return internal_barcode_traceability(internal_barcode=internal_barcode, limit=limit)

        @register_tool(server, name="oracle_mes_so_unit_traceability", description="Build one keyset-paginated FA/PCBA unit traceability page using exact MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING and FINISHED_GOOD_PS keys. Continue with next_after_internal_uid only when continuation.safe_to_continue=true. Preserves full barcode, Box and Pallet identifiers; no history scan or serial normalization.")
        def oracle_mes_so_unit_traceability(
            fa_order_no: str,
            fa_part_no: str,
            pcba_order_no: str | None = None,
            pcba_part_no: str | None = None,
            limit: int = 100,
            after_internal_uid: str | None = None,
        ) -> dict:
            return so_unit_traceability(
                fa_order_no=fa_order_no,
                fa_part_no=fa_part_no,
                pcba_order_no=pcba_order_no,
                pcba_part_no=pcba_part_no,
                limit=limit,
                after_internal_uid=after_internal_uid,
            )

        @register_tool(server, name="oracle_mes_so_unit_station_evidence", description="Retrieve exact station-event timelines in bulk for up to 500 supplied MES internal UIDs across exact FA/PCBA order-part pairs. Each station source is independently keyset-paginated by INPUT_DATE and IDX; returns per-UID events, source checkpoints and explicit partial/error states. No inferred disposition.")
        def oracle_mes_so_unit_station_evidence(
            fa_order_no: str,
            fa_part_no: str,
            pcba_order_no: str,
            pcba_part_no: str,
            internal_barcodes: list[str],
            page_size: int = 200,
        ) -> dict:
            return so_unit_station_evidence(
                fa_order_no=fa_order_no,
                fa_part_no=fa_part_no,
                pcba_order_no=pcba_order_no,
                pcba_part_no=pcba_part_no,
                internal_barcodes=internal_barcodes,
                page_size=page_size,
            )

        @register_tool(server, name="oracle_mes_box_traceability", description="Resolve exact Box membership from FINISHED_GOOD_PS. Uses exact-scope COUNT(DISTINCT BARCODE) validation and optional after_barcode keyset continuation; continue until page_exhausted=true.")
        def oracle_mes_box_traceability(
            box_barcode: str, limit: int = 250, after_barcode: str | None = None,
        ) -> dict:
            return box_traceability(box_barcode=box_barcode, limit=limit, after_barcode=after_barcode)

        @register_tool(server, name="oracle_mes_pallet_traceability", description="Resolve exact Pallet unit/box membership from FINISHED_GOOD_PS. Uses exact-scope COUNT(DISTINCT BARCODE) validation and optional after_barcode keyset continuation; continue until page_exhausted=true.")
        def oracle_mes_pallet_traceability(
            pallet_barcode: str, limit: int = 250, after_barcode: str | None = None,
        ) -> dict:
            return pallet_traceability(pallet_barcode=pallet_barcode, limit=limit, after_barcode=after_barcode)

        @register_tool(server, name="oracle_mes_find_orders_by_part", description="Find production-order candidates from TRACE.MV_PP_ORDER using the exact MES PART_NO mapping in TRACE.SHOP_ORDER_HISTORY. Join production order master to MES order history by normalized ORDER_NO/AUFNR. Do not use released-only TRACE.V_PRODUCTION_PLAN as the production-order population. A match does not prove execution.")
        def oracle_mes_find_orders_by_part(part_no: str, limit: int = 100) -> dict:
            return find_orders_by_part(part_no=part_no, limit=limit)

        @register_tool(server, name="oracle_mes_resolve_so_routing", description="Resolve SAP operation/Work Center rows from TRACE.SAP_OPERATION_LIST; expose Work Center-based production-level classification as UNVERIFIED until the local mapping is validated. Resolve Part-level ROUTING and SO-level V_PRODUCTION_PLAN independently; reject VPP rows whose ORDER_NO does not match the exact requested order with status scope_mismatch. Neither route nor Work Center proves actual execution.")
        def oracle_mes_resolve_so_routing(order_no: str, part_no: str) -> dict:
            return resolve_so_routing(order_no=order_no, part_no=part_no)

        @register_tool(server, name="oracle_mes_resolve_so_genealogy", description="Resolve FA↔PCBA order links through TRACE.MES_INTERNAL_UID, with source-scoped LINK_BARCODE_HOUSING and LINK_BARCODE_PANEL fallback evidence; do not infer unverified cross-order joins.")
        def oracle_mes_resolve_so_genealogy(order_no: str, part_no: str | None = None) -> dict:
            return resolve_so_genealogy(order_no=order_no, part_no=part_no)

        @register_tool(server, name="oracle_mes_so_production_evidence", description="Collect direct and genealogy-derived actual production evidence for an SO. Empty sources are not proof of absence.")
        def oracle_mes_so_production_evidence(order_no: str, part_no: str | None = None) -> dict:
            return so_production_evidence(order_no=order_no, part_no=part_no)

        @register_tool(server, name="oracle_mes_so_report", description="Build an evidence-gated read-only semantic report for one MES SO; optionally include exact unit-level barcode and packaging genealogy.")
        def oracle_mes_so_report(
            order_no: str, part_no: str, include_unit_traceability: bool = False
        ) -> dict:
            return so_report(
                order_no=order_no,
                part_no=part_no,
                include_unit_traceability=include_unit_traceability,
            )

        @register_tool(server, name="oracle_mes_latest_packed_order", description="Find the most recently packed order for a part from live TRACE.FINISHED_GOOD_PS records. Read-only.")
        def oracle_mes_latest_packed_order(part_no: str) -> dict:
            return latest_packed_order(part_no)

        @register_tool(server, name="oracle_mes_order_research", description="Read-only order evidence pack. Uses TRACE.MV_PP_ORDER for production-order identity, TRACE.SHOP_ORDER_HISTORY for MES Part mapping, and TRACE.ROUTING by exact PART_NO for the shared Part-level baseline (part_level_routing; mes_route_candidates is a legacy alias only). Released-only TRACE.V_PRODUCTION_PLAN is SO-level planned-route evidence, not the order population. Query errors are not treated as empty. No production writes.")
        def oracle_mes_order_research(order_no: str, part_no: str) -> dict:
            return order_research(order_no=order_no, part_no=part_no)

        @register_tool(server, name="oracle_mes_so_station_remaining", description="Native MES MCP workflow replacing the retired Cline workflow. Mandatory sequence: retrieve RAG references, then execute live TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC; return station QTY and remaining_qty = REVISED_QTY_DUE - QTY with both evidence sources.")
        def oracle_mes_so_station_remaining(order_no: str, part_no: str | None = None,
                                            date_in: str | None = None) -> dict:
            knowledge = _mes_rag_search(
                "GET_ALL_ORDER_NO_FULLFIL_1_PRC station remaining quantity revised_qty_due QTY Station FINISHED_GOOD_PS DATA_ICT SEMI_GOOD_SMD",
                limit=12,
            )
            result = so_station_remaining(order_no=order_no, part_no=part_no, date_in=date_in)
            result["knowledge_evidence"] = [
                {"source": item["source"], "section": item["section"], "text": item["text"]}
                for item in knowledge["results"]
            ]
            result["knowledge_retrieval"] = {
                "query": knowledge["query"], "count": knowledge["count"],
                "retrieval": knowledge["retrieval"],
                "note": "RAG is consulted before Oracle execution and supplies business interpretation, not current figures.",
            }
            if not knowledge["results"]:
                result["status"] = "PARTIAL_KNOWLEDGE_GAP"
            else:
                result["status"] = "LIVE_ORACLE_WITH_RAG_CONTEXT"
            return result

        @register_tool(server, name="oracle_mes_so_wip_by_routing", description="Live reproduction of MESystem_FullStack BB ShopOrderStatus routing-delta WIP calculation. Calls current revision, MES routing and per-station counters; waiting_qty is previous counter minus current counter. Not serial-level location proof.")
        def oracle_mes_so_wip_by_routing(order_no: str, part_no: str) -> dict:
            knowledge = _mes_rag_search("BB ShopOrderStatus WIP routing GET_CURRENT_ORDER_NO_REV_PRC GET_STATION_PRC COUNT_BY_ORDER_NO_PRC waiting quantity", limit=10)
            result = so_station_wip_by_routing(order_no=order_no, part_no=part_no)
            result["knowledge_evidence"] = [{"source": x["source"], "section": x["section"], "text": x["text"]} for x in knowledge["results"]]
            result["knowledge_retrieval"] = {"query": knowledge["query"], "count": knowledge["count"], "retrieval": knowledge["retrieval"]}
            result["status"] = "LIVE_ORACLE_WITH_RAG_CONTEXT" if knowledge["results"] else "PARTIAL_KNOWLEDGE_GAP"
            return result

        @register_tool(server, name="oracle_mes_so_material_transfer", description="Read bounded newest-first material transfer evidence from TRACE.MATERIAL_TRANSFER (COMPONENT_PART_NO) and TRACE.MATERIAL_TRANSFER_BB (COMP_PART_NO). Source errors/empty results remain separate; transfers do not prove current readiness.")
        def oracle_mes_so_material_transfer(
            order_no: str,
            part_no: str | None = None,
        ) -> dict:
            return so_material_transfer_evidence(order_no=order_no, part_no=part_no)

        @register_tool(server, name="oracle_mes_so_quality_wip_material", description="Build a read-only SO quality/WIP/material evidence snapshot. FPY scopes remain separate, routing WIP remains separate from station remaining, and material transfer is not treated as readiness.")
        def oracle_mes_so_quality_wip_material(
            order_no: str,
            part_no: str,
            fpy_stations: list[str] | None = None,
            date_in: str | None = None,
        ) -> dict:
            knowledge = _mes_rag_search(
                "MES FPY first pass WIP routing remaining material transfer readiness "
                "GET_ALL_ORDER_NO_FULLFIL_1_PRC COUNT_BY_ORDER_NO_PRC",
                limit=12,
            )
            result = so_quality_wip_material(
                order_no=order_no,
                part_no=part_no,
                fpy_stations=fpy_stations,
                date_in=date_in,
            )
            result["knowledge_evidence"] = [
                {
                    "source": item["source"],
                    "section": item["section"],
                    "text": item["text"],
                }
                for item in knowledge["results"]
            ]
            result["knowledge_retrieval"] = {
                "query": knowledge["query"],
                "count": knowledge["count"],
                "retrieval": knowledge["retrieval"],
            }
            result["knowledge_status"] = (
                "retrieved_context"
                if knowledge["results"]
                else "knowledge_gap"
            )
            return result

        @register_tool(server, name="oracle_mes_so_station_throughput", description="Returns UNVERIFIED until an approved non-excluded production-plan source and SO-to-production-order bridge are verified. Does not query prohibited legacy planning objects or report current stuck WIP.")
        def oracle_mes_so_station_throughput(order_no: str, station: str) -> dict:
            return so_station_throughput(order_no=order_no, station=station)

        @register_tool(server, name="oracle_mes_station_fpy", description="FPY by mapped SO or by exact linked unit-serial scope. mapped_so returns each mapped SO separately; serial_scope uses only the supplied serials.")
        def oracle_mes_station_fpy(
            mode: str, station: str, target_order_no: str,
            unit_serials: list[str] | None = None,
            part_no: str | None = None,
        ) -> dict:
            if mode == "mapped_so":
                return station_fpy_by_mapped_orders(
                    station=station, target_order_no=target_order_no, part_no=part_no,
                )
            if mode == "serial_scope":
                if not unit_serials:
                    raise ValueError("unit_serials is required for serial_scope mode")
                return station_fpy_by_serials(
                    station=station, unit_serials=unit_serials,
                    order_no=None, part_no=part_no,
                )
            raise ValueError("mode must be 'mapped_so' or 'serial_scope'")

        @register_tool(server, name="oracle_mes_so_timeline", description="Build a unified provenance-backed SO timeline from routing, genealogy, station/test/rework, Line Control current state and finished/packing evidence.")
        def oracle_mes_so_timeline(order_no: str, part_no: str) -> dict:
            return so_timeline(order_no=order_no, part_no=part_no)

        @register_tool(server, name="oracle_mes_kanban_layout_evidence", description="Read bounded Line Control layout and order equipment-plan evidence through fixed read-only queries. Candidate destination mapping only; does not establish material readiness or fulfillment.")
        def oracle_mes_kanban_layout_evidence(order_no: str, part_no: str, limit: int = 500) -> dict:
            return kanban_layout_evidence(order_no=order_no, part_no=part_no, limit=limit)

        @register_tool(server, name="oracle_mes_line_current_state", description="Read current Line Control state from LINECONTROL.LINE_LAST_STATE by MES order, line or part. ORDER_NO_WIP remains a distinct WIP field.")
        def oracle_mes_line_current_state(
            order_no: str | None = None,
            line: str | None = None,
            part_no: str | None = None,
            limit: int = 100,
        ) -> dict:
            return line_current_state(order_no=order_no, line=line, part_no=part_no, limit=limit)

        @register_tool(server, name="oracle_mes_line_events", description="Read Line Control event history from LINECONTROL.LINE_EVENTS. ORDER_ID is a numeric Line Control bridge and is not assumed to equal TRACE.ORDER_NO.")
        def oracle_mes_line_events(
            line_id: int | None = None,
            order_id: int | None = None,
            operation_no: int | None = None,
            limit: int = 200,
        ) -> dict:
            return line_events(
                line_id=line_id,
                order_id=order_id,
                operation_no=operation_no,
                limit=limit,
            )

        @register_tool(server, name="oracle_mes_line_timeline", description="Read Line Control state intervals. Optional date_from/date_to apply interval-overlap filtering.")
        def oracle_mes_line_timeline(
            line_description: str,
            limit: int = 250,
            date_from: str | None = None,
            date_to: str | None = None,
            after_start_event: str | None = None,
            after_id: int | None = None,
        ) -> dict:
            return line_timeline(
                line_description=line_description,
                limit=limit,
                date_from=date_from,
                date_to=date_to,
                after_start_event=after_start_event,
                after_id=after_id,
            )

        @register_tool(server, name="oracle_mes_line_output", description="Read Line Control actual/target PPH observations from LINECONTROL.V_LINE_OUTPUT.")
        def oracle_mes_line_output(
            line_id: int | None = None,
            order_id: int | None = None,
            limit: int = 250,
        ) -> dict:
            return line_output(line_id=line_id, order_id=order_id, limit=limit)

        @register_tool(server, name="oracle_mes_order_timeline", description="Build a complete order-scoped MES timeline. Each source is fetched through bounded deterministic keyset pages with checkpoints; query errors are distinct from empty results and make the timeline incomplete. Optional part_no narrows the scope.")
        def oracle_mes_order_timeline(
            order_no: str,
            limit: int = 200,
            part_no: str | None = None,
            barcode: str | None = None,
        ) -> dict:
            timeline = order_station_history(order_no, limit, part_no, barcode)
            return {
                "order_no": order_no,
                "part_no": part_no,
                "count": len(timeline["events"]),
                "events": timeline["events"],
                "source_status": timeline["source_status"],
                "event_count_fetched": timeline["event_count_fetched"],
                "page_size": timeline["page_size"],
                "complete": timeline["complete"],
                "truncated": timeline["truncated"],
            }

        @register_tool(server, name="oracle_mes_table_access_metadata", description="Zero-argument metadata-only DICTIONARY query for fixed target TRACE.SHOP_ORDER_HISTORY. Returns object, table statistics, partitioning, index, constraint, and column metadata with per-source completeness/truncation/error states. No business-row SELECT.")
        def oracle_mes_table_access_metadata() -> dict:
            return table_access_metadata()

    return ToolBundle(name="oracle_mes", description="Read-only Oracle MES and SAP metadata/investigation tools.",
                      tools=tools, register=register)
