from __future__ import annotations

import re
from pathlib import Path

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor
from ..connectors.oracle_mes import (
    columns, connection_status, daily_production_report, database_link_status,
    result_data_blob_sample, result_data_blob_samples,
    deliver_daily_production_report, ict_failures, order_station_history, latest_packed_order, order_research, station_fpy_by_serials, station_fpy_by_mapped_orders,
    schema_objects, semantic_objects, semantic_sample, semantic_overlap,
    semantic_column_candidates, materialized_view_ddl, schema_inventory,
    write_daily_production_report, so_station_throughput, so_station_remaining, so_station_wip_by_routing,
    oracle_mes_program_inventory, oracle_mes_source_search,
    find_orders_by_part, resolve_so_routing, resolve_so_genealogy,
    so_production_evidence, so_report, so_material_transfer_evidence,
    line_current_state, line_events, line_timeline, line_output, kanban_layout_evidence,
)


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


def _mes_rag_search(query: str, limit: int = 8) -> dict:
    """Lexically retrieve bounded MES and approved cross-domain SAP knowledge passages."""
    if not query.strip():
        raise ValueError("query is required")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    rag_root = Path(__file__).resolve().parents[3] / "rag"
    # Discover all curated Markdown knowledge dynamically; new approved documents become searchable without code edits.
    # Runtime outputs, raw JSON/SQL probes and non-curated folders are intentionally excluded.
    documents = _iter_rag_documents(rag_root)
    terms = {term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query) if len(term) > 1}
    hits = []
    for domain, path in documents:
        text = path.read_text(encoding="utf-8")
        section = "Document introduction"
        for paragraph in re.split(r"\n\s*\n", text):
            headings = re.findall(r"(?m)^#{1,6}\s+(.+)$", paragraph)
            if headings:
                section = headings[0].strip()
            normalized = " ".join(paragraph.split())
            if not normalized:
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
                    score += 12  # current Admin Rule outranks conflicting historical notes
            if score:
                relative = path.relative_to(rag_root / domain).as_posix()
                source = relative if domain == "mes" else f"sap/{relative}"
                hits.append({
                    "source": source,
                    "section": safe_section,
                    "score": score,
                    "text": safe_text[:1800],
                })
    hits.sort(key=lambda item: (-item["score"], item["source"]))
    return {
        "query": query,
        "count": min(limit, len(hits)),
        "results": hits[:limit],
        "retrieval": "lexical_keyword",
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
                       description="Read one bounded raw TRACE.DATA_ICT.RESULT_DATA BLOB sample using an exact order/barcode/part filter. Returns Base64 plus UTF-8 preview; read-only and max 16KB.",
                       tags=["oracle", "mes", "ict", "blob", "result_data", "sample"]),
        ToolDescriptor(name="oracle_mes_result_data_blob_samples", namespace="oracle_mes",
                       description="Sample up to 100 distinct random SOs from one approved TRACE RESULT_DATA BLOB table. Returns bounded Base64/UTF-8 samples and uses one random row per SO; read-only.",
                       tags=["oracle", "mes", "blob", "result_data", "sample", "defect"]),
        ToolDescriptor(name="oracle_mes_ict_failures", namespace="oracle_mes",
                       description="Query first-time ICT failures using TRACE.DATA_ICT.FIRST_TIME=1 (not FT), with optional exact filters. For FA orders, resolve and query the linked PCBA/MI order; an empty FA-order result does not establish no ICT activity.",
                       tags=["oracle", "mes", "quality", "ict"]),
        ToolDescriptor(name="oracle_mes_find_orders_by_part", namespace="oracle_mes",
                       description="Find SAP production-order candidates by SAP product/material PLNBEZ through TRACE.V_PRODUCTION_PLAN; normalize AUFNR to MES ORDER_NO and preserve source evidence. A match does not prove execution.",
                       tags=["oracle", "mes", "so", "part", "evidence"]),
        ToolDescriptor(name="oracle_mes_resolve_so_routing", namespace="oracle_mes",
                       description="Resolve SAP production-order operations and MES Final Assembly/Finished-Goods station routing separately. SAP context comes from V_PRODUCTION_PLAN AUFNR/AUFPL; MES route includes ROUTING and ROUTING_STATION for the resolved FG part. Routing never implies execution.",
                       tags=["oracle", "mes", "so", "routing"]),
        ToolDescriptor(name="oracle_mes_resolve_so_genealogy", namespace="oracle_mes",
                       description="Resolve FA↔PCBA order links through TRACE.MES_INTERNAL_UID, with LINK_BARCODE_HOUSING and LINK_BARCODE_PANEL as fallback evidence only when no verified UID edge exists. Do not infer unverified cross-order joins.",
                       tags=["oracle", "mes", "so", "genealogy"]),
        ToolDescriptor(name="oracle_mes_so_production_evidence", namespace="oracle_mes",
                       description="Collect direct and genealogy-derived production evidence for an SO across verified station sources and packing.",
                       tags=["oracle", "mes", "so", "production", "evidence"]),
        ToolDescriptor(name="oracle_mes_so_report", namespace="oracle_mes",
                       description="Evidence-gated read-only semantic SO report combining identity, routing, genealogy, actual production and finished/packing evidence.",
                       tags=["oracle", "mes", "so", "report", "evidence"]),
        ToolDescriptor(name="oracle_mes_latest_packed_order", namespace="oracle_mes",
                       description="Find the most recently packed order for a part using live TRACE.FINISHED_GOOD_PS records; read-only.",
                       tags=["oracle", "mes", "packing", "order", "traceability"]),
        ToolDescriptor(name="oracle_mes_order_research", namespace="oracle_mes",
                       description="Read-only order evidence pack using TRACE.V_PRODUCTION_PLAN as primary identity source and SHOP_ORDER_HISTORY only after an empty result; query errors are not treated as empty. Includes packing, routing, station, quality and material-transfer evidence.",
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
                       description="For one MES SO, return the station-credited quantity and fulfillment percentage using TRACE.TRS_PLANNING_PKG.EXPORT_ORDER_NO_FULLFIL_PRC semantics. station is BB, MI, SMD, or OTHER. MI counts distinct DATA_ICT barcodes with STATUS=1; BB/SMD use FINISHED_GOOD_PS counts; OTHER uses SEMI_GOOD_SMD count or quantity for department V3100. This is throughput/credited quantity, not current stuck WIP.",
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
                       description="Read line-state timeline from LINECONTROL.V_TIMELINE_BY_LINE.",
                       tags=["oracle", "mes", "line-control", "timeline"]),
        ToolDescriptor(name="oracle_mes_line_output", namespace="oracle_mes",
                       description="Read Line Control actual/target PPH observations from LINECONTROL.V_LINE_OUTPUT.",
                       tags=["oracle", "mes", "line-control", "output", "pph"]),
        ToolDescriptor(name="mes_report_evidence_validate", namespace="oracle_mes",
                       description="MANDATORY final evidence gate before delivering an MES report. For each material claim, provide retrieved knowledge source filenames and live Oracle source identifiers. Blocks claims missing required knowledge or Oracle provenance; does not replace human/agent semantic validation.",
                       tags=["mes", "report", "evidence", "validation", "gate"]),
        ToolDescriptor(name="mes_rag_search", namespace="oracle_mes",
                       description="MANDATORY prerequisite for MES analysis/reporting: retrieve applicable curated knowledge (schema, business logic, routing, genealogy, material, FPY and evidence rules) BEFORE planning Oracle queries. Record returned source and section. RAG defines interpretation only; all current facts/figures must then be verified in live Oracle. If retrieval is empty, disclose the knowledge gap.",
                       tags=["mes", "rag", "routing", "traceability", "fpy", "rework"]),
        ToolDescriptor(name="oracle_mes_daily_production_report", namespace="oracle_mes",
                       description="Build a read-only daily production report for a 06:00->06:00 MES shift day: finished-good packing units/boxes/orders by line and order, plus SMT panel output by line.",
                       tags=["oracle", "mes", "report", "production", "daily"]),
        ToolDescriptor(name="oracle_mes_write_daily_report", namespace="oracle_mes",
                       description="Generate the daily production report and write it to outputs/mes as Markdown.",
                       tags=["oracle", "mes", "report", "daily", "write"]),
        ToolDescriptor(name="oracle_mes_deliver_daily_report", namespace="oracle_mes",
                       description="Send the daily production report by email (SMTP) or Slack webhook. Credentials are read from environment variables only.",
                       tags=["oracle", "mes", "report", "daily", "delivery"]),
    )

    def register(server, settings: AppSettings, library) -> None:
        @server.tool(name="mes_report_evidence_validate", description="MANDATORY final gate for MES reports. Each claim must reference retrieved knowledge source filenames and live Oracle source identifiers; missing evidence blocks delivery. This checks reference presence, not semantic correctness.")
        def mes_report_evidence_validate(
            claims: list[dict], knowledge_sources: list[dict], oracle_sources: list[dict],
        ) -> dict:
            return _validate_mes_report_evidence(claims, knowledge_sources, oracle_sources)

        @server.tool(name="mes_rag_search", description="MANDATORY first step for MES analysis/reporting. Search relevant business domains before planning Oracle queries; record returned source and section. RAG defines semantics only; verify current facts and all figures in live Oracle. Empty retrieval must be disclosed as a knowledge gap.")
        def mes_rag_search(query: str, limit: int = 8) -> dict:
            return _mes_rag_search(query=query, limit=limit)

        @server.tool(name="oracle_mes_daily_production_report", description="Build a read-only daily production report using live Oracle MES queries only (TRACE.FINISHED_GOOD_PS and TRACE.SEMI_GOOD_SMD) for a 06:00->06:00 shift day. RAG is never used for report data. Defaults to yesterday. Does not write or send.")
        def oracle_mes_daily_production_report(report_date: str | None = None) -> dict:
            return daily_production_report(report_date=report_date)

        @server.tool(name="oracle_mes_write_daily_report", description="Query live Oracle MES and write the resulting daily production report to outputs/mes/<date>.md as Markdown. RAG is knowledge-only and is not used for figures.")
        def oracle_mes_write_daily_report(report_date: str | None = None, output_dir: str | None = None) -> dict:
            return write_daily_production_report(report_date=report_date, output_dir=output_dir)

        @server.tool(name="oracle_mes_deliver_daily_report", description="Send the daily production report by email or Slack webhook. Credentials are read from environment variables only (never passed as arguments).")
        def oracle_mes_deliver_daily_report(channel: str, target: str | None = None, report_date: str | None = None) -> dict:
            return deliver_daily_production_report(channel=channel, target=target, report_date=report_date)

        @server.tool(name="oracle_mes_inventory", description="Inventory all non-APEX tables and materialized views in TRACE or LINECONTROL, with complete column metadata and a small pseudonymized sample per object. BLOBs are parsed as JSON when valid.")
        def oracle_mes_inventory(owner: str, sample_limit: int = 3, max_objects: int = 500) -> dict:
            return schema_inventory(owner=owner, sample_limit=sample_limit, max_objects=max_objects)

        @server.tool(name="oracle_mes_schema", description="Discover local TRACE/LINECONTROL metadata and named SAPSR3 metadata candidates through @S4. SAP metadata access is allowlisted and does not grant business-row query access; empty/error results are inconclusive.")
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

        @server.tool(name="oracle_mes_semantic_objects", description="Discover TRACE %MES_SERIAL%, link, order, packaging and history objects from dictionary metadata. No FK assumptions.")
        def oracle_mes_semantic_objects(owner: str = "TRACE", limit: int = 100) -> dict:
            return semantic_objects(owner=owner, limit=limit)

        @server.tool(name="oracle_mes_semantic_sample", description="Sample up to 100 rows from a dictionary-discovered semantic object. Identifier values are stable-pseudonymized by default.")
        def oracle_mes_semantic_sample(owner: str, table_name: str, limit: int = 20) -> dict:
            return semantic_sample(owner=owner, table_name=table_name, limit=limit)

        @server.tool(name="oracle_mes_semantic_overlap", description="Compare stable pseudonymized identifier values across bounded samples of two TRACE objects. Output is candidate evidence, not a proven relationship.")
        def oracle_mes_semantic_overlap(owner: str, table_a: str, table_b: str, limit: int = 100) -> dict:
            return semantic_overlap(owner=owner, table_a=table_a, table_b=table_b, limit=limit)

        @server.tool(name="oracle_mes_semantic_column_candidates", description="Compare TRACE dictionary columns between two discovered objects and return candidate join columns, not verified relationships.")
        def oracle_mes_semantic_column_candidates(owner: str, table_a: str, table_b: str) -> dict:
            return semantic_column_candidates(owner=owner, table_a=table_a, table_b=table_b)

        @server.tool(name="oracle_mes_materialized_view_ddl", description="Return DBMS_METADATA DDL and Oracle refresh/validity metadata for a local materialized view.")
        def oracle_mes_materialized_view_ddl(owner: str, view_name: str) -> dict:
            return materialized_view_ddl(owner=owner, view_name=view_name)

        @server.tool(name="oracle_mes_program_inventory", description="Query live Oracle ALL_OBJECTS for bounded TRACE/LINECONTROL package, package body, procedure and function inventory. Read-only; local snapshots and RAG are not current database truth.")
        def oracle_mes_program_inventory_tool(owner: str | None = None, include_standalone: bool = True) -> dict:
            return oracle_mes_program_inventory(owner=owner, include_standalone=include_standalone)

        @server.tool(name="oracle_mes_source_search", description="Search live Oracle ALL_SOURCE for PL/SQL text using a bounded term and optional TRACE/LINECONTROL owner/object filters. Read-only; result limit is enforced by the connector.")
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

        @server.tool(name="oracle_mes_connection_status", description="Report whether Oracle and pseudonym configuration are present without returning secret values.")
        def oracle_mes_connection_status() -> dict:
            return connection_status()

        @server.tool(name="oracle_mes_db_link_status", description="Run a bounded read-only connectivity probe through database link S4. Status is query-scoped; failure does not prove permanent outage.")
        def oracle_mes_db_link_status() -> dict:
            return database_link_status()

        @server.tool(name="oracle_mes_result_data_blob_sample", description="Read one bounded raw TRACE.DATA_ICT.RESULT_DATA BLOB sample using an exact order/barcode/part filter. Returns Base64 plus UTF-8 preview; read-only and max 16KB.")
        def oracle_mes_result_data_blob_sample(
            order_no: str | None = None,
            barcode: str | None = None,
            part_no: str | None = None,
            max_bytes: int = 4096,
        ) -> dict:
            return result_data_blob_sample(
                order_no=order_no,
                barcode=barcode,
                part_no=part_no,
                max_bytes=max_bytes,
            )

        @server.tool(name="oracle_mes_result_data_blob_samples", description="Sample up to 100 distinct random SOs from one approved TRACE RESULT_DATA BLOB table. Returns bounded Base64/UTF-8 samples and uses one random row per SO; read-only.")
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

        @server.tool(name="oracle_mes_ict_failures", description="Read first-time ICT failures. Exact-match filters; max 1000 rows.")
        def oracle_mes_ict_failures(order_no: str | None = None, barcode: str | None = None,
                                    part_no: str | None = None, limit: int = 100) -> dict:
            rows = ict_failures(order_no=order_no, barcode=barcode, part_no=part_no, limit=limit)
            return {"count": len(rows), "rows": rows}

        @server.tool(name="oracle_mes_find_orders_by_part", description="Find SAP production-order candidates by SAP product/material PLNBEZ through TRACE.V_PRODUCTION_PLAN; normalize AUFNR to MES ORDER_NO and preserve source evidence. A match does not prove execution.")
        def oracle_mes_find_orders_by_part(part_no: str, limit: int = 100) -> dict:
            return find_orders_by_part(part_no=part_no, limit=limit)

        @server.tool(name="oracle_mes_resolve_so_routing", description="Resolve SAP production-order operations and MES Final Assembly/Finished-Goods station routing separately; includes AUFNR/AUFPL and TRACE.ROUTING plus ROUTING_STATION. Routing does not prove execution.")
        def oracle_mes_resolve_so_routing(order_no: str, part_no: str) -> dict:
            return resolve_so_routing(order_no=order_no, part_no=part_no)

        @server.tool(name="oracle_mes_resolve_so_genealogy", description="Resolve FA↔PCBA order links through TRACE.MES_INTERNAL_UID, with source-scoped LINK_BARCODE_HOUSING and LINK_BARCODE_PANEL fallback evidence; do not infer unverified cross-order joins.")
        def oracle_mes_resolve_so_genealogy(order_no: str, part_no: str | None = None) -> dict:
            return resolve_so_genealogy(order_no=order_no, part_no=part_no)

        @server.tool(name="oracle_mes_so_production_evidence", description="Collect direct and genealogy-derived actual production evidence for an SO. Empty sources are not proof of absence.")
        def oracle_mes_so_production_evidence(order_no: str, part_no: str | None = None) -> dict:
            return so_production_evidence(order_no=order_no, part_no=part_no)

        @server.tool(name="oracle_mes_so_report", description="Build an evidence-gated read-only semantic report for one MES SO.")
        def oracle_mes_so_report(order_no: str, part_no: str) -> dict:
            return so_report(order_no=order_no, part_no=part_no)

        @server.tool(name="oracle_mes_latest_packed_order", description="Find the most recently packed order for a part from live TRACE.FINISHED_GOOD_PS records. Read-only.")
        def oracle_mes_latest_packed_order(part_no: str) -> dict:
            return latest_packed_order(part_no)

        @server.tool(name="oracle_mes_order_research", description="Read-only order evidence pack. Uses TRACE.V_PRODUCTION_PLAN as primary identity source and SHOP_ORDER_HISTORY only after an empty result; query errors are not treated as empty. No production writes.")
        def oracle_mes_order_research(order_no: str, part_no: str) -> dict:
            return order_research(order_no=order_no, part_no=part_no)

        @server.tool(name="oracle_mes_so_station_remaining", description="Native MES MCP workflow replacing the retired Cline workflow. Mandatory sequence: retrieve RAG references, then execute live TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC; return station QTY and remaining_qty = REVISED_QTY_DUE - QTY with both evidence sources.")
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

        @server.tool(name="oracle_mes_so_wip_by_routing", description="Live reproduction of MESystem_FullStack BB ShopOrderStatus routing-delta WIP calculation. Calls current revision, MES routing and per-station counters; waiting_qty is previous counter minus current counter. Not serial-level location proof.")
        def oracle_mes_so_wip_by_routing(order_no: str, part_no: str) -> dict:
            knowledge = _mes_rag_search("BB ShopOrderStatus WIP routing GET_CURRENT_ORDER_NO_REV_PRC GET_STATION_PRC COUNT_BY_ORDER_NO_PRC waiting quantity", limit=10)
            result = so_station_wip_by_routing(order_no=order_no, part_no=part_no)
            result["knowledge_evidence"] = [{"source": x["source"], "section": x["section"], "text": x["text"]} for x in knowledge["results"]]
            result["knowledge_retrieval"] = {"query": knowledge["query"], "count": knowledge["count"], "retrieval": knowledge["retrieval"]}
            result["status"] = "LIVE_ORACLE_WITH_RAG_CONTEXT" if knowledge["results"] else "PARTIAL_KNOWLEDGE_GAP"
            return result

        @server.tool(name="oracle_mes_so_material_transfer", description="Read bounded newest-first material transfer evidence from TRACE.MATERIAL_TRANSFER (COMPONENT_PART_NO) and TRACE.MATERIAL_TRANSFER_BB (COMP_PART_NO). Source errors/empty results remain separate; transfers do not prove current readiness.")
        def oracle_mes_so_material_transfer(
            order_no: str,
            part_no: str | None = None,
        ) -> dict:
            return so_material_transfer_evidence(order_no=order_no, part_no=part_no)

        @server.tool(name="oracle_mes_so_quality_wip_material", description="Build a read-only SO quality/WIP/material evidence snapshot. FPY scopes remain separate, routing WIP remains separate from station remaining, and material transfer is not treated as readiness.")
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
            result["status"] = (
                "LIVE_ORACLE_WITH_RAG_CONTEXT"
                if knowledge["results"]
                else "PARTIAL_KNOWLEDGE_GAP"
            )
            return result

        @server.tool(name="oracle_mes_so_station_throughput", description="Returns UNVERIFIED until an approved non-excluded production-plan source and SO-to-production-order bridge are verified. Does not query prohibited legacy planning objects or report current stuck WIP.")
        def oracle_mes_so_station_throughput(order_no: str, station: str) -> dict:
            return so_station_throughput(order_no=order_no, station=station)

        @server.tool(name="oracle_mes_station_fpy", description="FPY by mapped SO or by exact linked unit-serial scope. mapped_so returns each mapped SO separately; serial_scope uses only the supplied serials.")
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

        @server.tool(name="oracle_mes_so_timeline", description="Build a unified provenance-backed SO timeline from routing, genealogy, station/test/rework, Line Control current state and finished/packing evidence.")
        def oracle_mes_so_timeline(order_no: str, part_no: str) -> dict:
            return so_timeline(order_no=order_no, part_no=part_no)

        @server.tool(name="oracle_mes_kanban_layout_evidence", description="Read bounded Line Control layout and order equipment-plan evidence through fixed read-only queries. Candidate destination mapping only; does not establish material readiness or fulfillment.")
        def oracle_mes_kanban_layout_evidence(order_no: str, part_no: str, limit: int = 500) -> dict:
            return kanban_layout_evidence(order_no=order_no, part_no=part_no, limit=limit)

        @server.tool(name="oracle_mes_line_current_state", description="Read current Line Control state from LINECONTROL.LINE_LAST_STATE by MES order, line or part. ORDER_NO_WIP remains a distinct WIP field.")
        def oracle_mes_line_current_state(
            order_no: str | None = None,
            line: str | None = None,
            part_no: str | None = None,
            limit: int = 100,
        ) -> dict:
            return line_current_state(order_no=order_no, line=line, part_no=part_no, limit=limit)

        @server.tool(name="oracle_mes_line_events", description="Read Line Control event history from LINECONTROL.LINE_EVENTS. ORDER_ID is a numeric Line Control bridge and is not assumed to equal TRACE.ORDER_NO.")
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

        @server.tool(name="oracle_mes_line_timeline", description="Read Line Control state timeline from LINECONTROL.V_TIMELINE_BY_LINE.")
        def oracle_mes_line_timeline(line_description: str, limit: int = 500) -> dict:
            return line_timeline(line_description=line_description, limit=limit)

        @server.tool(name="oracle_mes_line_output", description="Read Line Control actual/target PPH observations from LINECONTROL.V_LINE_OUTPUT.")
        def oracle_mes_line_output(
            line_id: int | None = None,
            order_id: int | None = None,
            limit: int = 500,
        ) -> dict:
            return line_output(line_id=line_id, order_id=order_id, limit=limit)

        @server.tool(name="oracle_mes_order_timeline", description="Build a complete order-scoped MES timeline. Each source is fetched through bounded deterministic keyset pages with checkpoints; query errors are distinct from empty results and make the timeline incomplete. Optional part_no narrows the scope.")
        def oracle_mes_order_timeline(
            order_no: str,
            limit: int = 200,
            part_no: str | None = None,
        ) -> dict:
            timeline = order_station_history(order_no, limit, part_no)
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

    return ToolBundle(name="oracle_mes", description="Read-only Oracle MES and SAP metadata/investigation tools.",
                      tools=tools, register=register)
