from __future__ import annotations

import re
from pathlib import Path

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor
from ..connectors.oracle_mes import (
    columns, connection_status, daily_production_report, database_link_status,
    deliver_daily_production_report, ict_failures, order_station_history, latest_packed_order, order_research, station_fpy_by_serials, station_fpy_by_mapped_orders,
    schema_objects, semantic_objects, semantic_sample, semantic_overlap,
    semantic_column_candidates, materialized_view_ddl, schema_inventory,
    write_daily_production_report, so_station_throughput, so_station_remaining, so_station_wip_by_routing,
    oracle_mes_program_inventory, oracle_mes_source_search,
)


def _mes_rag_search(query: str, limit: int = 8) -> dict:
    """Lexically retrieve bounded, curated MES RAG passages from rag/mes."""
    if not query.strip():
        raise ValueError("query is required")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    root = Path(__file__).resolve().parents[3] / "rag" / "mes"
    allowed = (
        "RAG_INDEX.md",
        "MES_EVIDENCE_GATED_WORKFLOW.md",
        "MES_CORE.md",
        "MES_CORE_LOGIC.md",
        "MES_DATABASE_CATALOG.md",
        "SERIAL_GENEALOGY.md",
        "ORDER_1023944_ANALYSIS.md",
        "MATERIAL_EXPORT_LOGIC.md",
        "REPORTING_EVIDENCE_RULES.md",
        "MES_ROUTING_AND_STATION_LOGIC.md",
        "FPY_PASS_FAIL_LOGIC.md",
        "SO_STATION_THROUGHPUT.md",
        "SO_WIP_ROUTING_DELTA.md",
        "ORACLE_LIVE_SOURCE_POLICY.md",
        "SO_GENEALOGY_RULES.md",
        "LINE_CONTROL.md",
        "PRODUCTION_REPORT.md",
    )
    terms = {term.lower() for term in re.findall(r"[A-Za-z0-9_]+", query) if len(term) > 1}
    hits = []
    for filename in allowed:
        path = root / filename
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        section = "Document introduction"
        for paragraph in re.split(r"\n\s*\n", text):
            headings = re.findall(r"(?m)^#{1,6}\s+(.+)$", paragraph)
            if headings:
                section = headings[0].strip()
            normalized = " ".join(paragraph.split())
            if not normalized:
                continue
            haystack = normalized.lower()
            score = sum(1 for term in terms if term in haystack)
            if score:
                hits.append({"source": filename, "section": section, "score": score, "text": normalized[:1800]})
    hits.sort(key=lambda item: (-item["score"], item["source"]))
    return {"query": query, "count": min(limit, len(hits)), "results": hits[:limit],
            "retrieval": "lexical_keyword", "note": "RAG context is guidance/evidence; re-query live MES for current production status."}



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
        ToolDescriptor(name="oracle_mes_ict_failures", namespace="oracle_mes",
                       description="Query first-time ICT failures using TRACE.DATA_ICT.FIRST_TIME=1 (not FT), with optional exact filters. For FA orders, resolve and query the linked PCBA/MI order; an empty FA-order result does not establish no ICT activity.",
                       tags=["oracle", "mes", "quality", "ict"]),
        ToolDescriptor(name="oracle_mes_latest_packed_order", namespace="oracle_mes",
                       description="Find the most recently packed order for a part using live TRACE.FINISHED_GOOD_PS records; read-only.",
                       tags=["oracle", "mes", "packing", "order", "traceability"]),
        ToolDescriptor(name="oracle_mes_order_research", namespace="oracle_mes",
                       description="Read-only evidence pack for one MES order and part: identity, packing, MES route candidates, station counts, HV status/FT groups and material transfer counts.",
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
        ToolDescriptor(name="oracle_mes_so_station_throughput", namespace="oracle_mes",
                       description="For one MES SO, return the station-credited quantity and fulfillment percentage using TRACE.TRS_PLANNING_PKG.EXPORT_ORDER_NO_FULLFIL_PRC semantics. station is BB, MI, SMD, or OTHER. MI counts distinct DATA_ICT barcodes with STATUS=1; BB/SMD use FINISHED_GOOD_PS counts; OTHER uses SEMI_GOOD_SMD count or quantity for department V3100. This is throughput/credited quantity, not current stuck WIP.",
                       tags=["oracle", "mes", "so", "station", "throughput", "quantity"]),
        ToolDescriptor(name="oracle_mes_station_fpy", namespace="oracle_mes",
                       description="Two FPY scopes: mode=mapped_so returns separate FPY per directly linked SO using LINK_ORDER_PCB; mode=serial_scope calculates only for supplied verified linked unit serials. ICT uses FIRST_TIME=1. Does not pool SOs in mapped_so mode.",
                       tags=["oracle", "mes", "fpy", "serial", "genealogy", "quality"]),
        ToolDescriptor(name="oracle_mes_order_timeline", namespace="oracle_mes",
                       description="Build an event timeline for an order across verified TRACE station data tables.",
                       tags=["oracle", "mes", "traceability", "timeline"]),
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

        @server.tool(name="oracle_mes_schema", description="Discover metadata in TRACE, LINECONTROL and SAPSR3@S4. SAP objects are read via database link S4.")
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

        @server.tool(name="oracle_mes_connection_status", description="Report whether Oracle and pseudonym configuration are present without returning secret values.")
        def oracle_mes_connection_status() -> dict:
            return connection_status()

        @server.tool(name="oracle_mes_db_link_status", description="Verify SELECT connectivity through database link S4.")
        def oracle_mes_db_link_status() -> dict:
            return database_link_status()

        @server.tool(name="oracle_mes_ict_failures", description="Read first-time ICT failures. Exact-match filters; max 1000 rows.")
        def oracle_mes_ict_failures(order_no: str | None = None, barcode: str | None = None,
                                    part_no: str | None = None, limit: int = 100) -> dict:
            rows = ict_failures(order_no=order_no, barcode=barcode, part_no=part_no, limit=limit)
            return {"count": len(rows), "rows": rows}

        @server.tool(name="oracle_mes_latest_packed_order", description="Find the most recently packed order for a part from live TRACE.FINISHED_GOOD_PS records. Read-only.")
        def oracle_mes_latest_packed_order(part_no: str) -> dict:
            return latest_packed_order(part_no)

        @server.tool(name="oracle_mes_order_research", description="Read-only evidence pack for a MES order and part. Uses fixed source objects and bind variables; does not write data.")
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

        @server.tool(name="oracle_mes_so_station_throughput", description="Legacy station throughput helper only; it is not the authoritative remaining-quantity procedure. Prefer oracle_mes_so_station_remaining, which executes TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC. station: BB, MI, SMD, OTHER. Does not report current stuck WIP.")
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

        @server.tool(name="oracle_mes_order_timeline", description="Build a bounded MES order timeline across station/test/rework sources plus finished-good packing. Empty sources are reported separately from query errors.")
        def oracle_mes_order_timeline(order_no: str, limit: int = 200) -> dict:
            timeline = order_station_history(order_no, limit)
            return {
                "order_no": order_no,
                "count": len(timeline["events"]),
                "events": timeline["events"],
                "source_status": timeline["source_status"],
                "event_count_fetched": timeline["event_count_fetched"],
                "truncated": timeline["truncated"],
            }

    return ToolBundle(name="oracle_mes", description="Read-only Oracle MES and SAP metadata/investigation tools.",
                      tools=tools, register=register)
