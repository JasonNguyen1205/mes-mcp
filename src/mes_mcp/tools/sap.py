from __future__ import annotations

from pathlib import Path
import re

from ..bundles import ToolBundle
from ..models.library import ToolDescriptor
from ..connectors.sap_oracle import (
    connection_status, sap_link_health, object_columns, object_inventory, SAP_OBJECTS,
    SAP_REFERENCE_OBJECTS, SAP_COMPATIBILITY_OBJECTS, SAP_METADATA_OBJECTS,
    order_component_requirements, material_procurement_evidence,
    material_readiness_evidence, order_material_staging_readiness,
    custom_po_source_metadata, sample_sap_row,
)


def _sap_knowledge_search(query: str, limit: int = 8) -> dict:
    if not query.strip():
        raise ValueError("query is required")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    root = Path(__file__).resolve().parents[3] / "rag" / "sap"
    allowed = ("RAG_INDEX.md", "SAP_S4.md", "SAP_MATERIAL_READINESS.md",
        "SAP_CUSTOM_PO_TABLES.md", "SAP_SHIPMENT_TRACEABILITY.md",
        "SAP_SQL_QUERY_CORRECTIONS.md", "SAP_S4_TABLE_FIELD_REFERENCE.md",
        "SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md",
        "production_material_readiness_sap_mining_2026-10-03.md")
    terms = {x.lower() for x in re.findall(r"[A-Za-z0-9_]+", query) if len(x) > 1}
    hits = []
    for filename in allowed:
        path = root / filename
        if path.is_file():
            for paragraph in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
                normalized = " ".join(paragraph.split())
                # Historical reports may contain prohibited legacy object names.
                # Do not re-serve those passages as active SAP/MES guidance.
                upper_paragraph = normalized.upper()
                if "IFS_SHOP_MATERIAL_ALLOC" in upper_paragraph or "PRODUCTION_PLAN_IFS" in upper_paragraph:
                    continue
                score = sum(term in normalized.lower() for term in terms)
                if score:
                    hits.append({"source": filename, "score": score, "text": normalized[:1800]})
    hits.sort(key=lambda x: (-x["score"], x["source"]))
    return {"query": query, "count": min(limit, len(hits)), "results": hits[:limit],
        "retrieval": "lexical_keyword", "note": "Knowledge is context only; verify current facts through live read-only Oracle sources."}


def build_sap_bundle() -> ToolBundle:
    descriptions = {
        "sap_knowledge_search": "Search curated SAP reference and verified MES knowledge; retrieval is context only and does not verify live facts.",
        "sap_link_health": "Fresh, read-only DUAL@S4 connectivity probe with a unique bind; failure is UNVERIFIED, not proof of permanent outage.",
        "sap_connection_status": "Check SAPSR3 connectivity through the approved Oracle database link S4 using the unified MES read-only query path.",
        "sap_object_inventory": "Inspect at most 10 SAPSR3 object names through remote metadata only; distinguishes visible, not-returned and query-error states. Candidate metadata visibility does not approve row queries.",
        "sap_sample_row": "Sample at most one row using SELECT * FROM SAPSR3.<table_name>@S4 WHERE ROWNUM <= 1 through the unified MES read-only query path. This is a row sample, not dictionary metadata.",
        "sap_object_columns": "Read one bounded SAP metadata page through @S4. Default DDIC mode returns table/field descriptions, keys and types including COLUMN_ID; metadata_source='catalog' uses Oracle ALL_TAB_COLUMNS for technical metadata including COLUMN_ID. Use after_column_id/next_after_column_id until has_more=false. Empty/error is inconclusive; metadata never authorizes business-row queries. HANA SYS.TABLE_COLUMNS is not used by this Oracle-link connector.",
        "sap_custom_po_source_metadata": "Inspect remote dictionary metadata for approved custom PO schedule/confirmation objects; does not imply current PO allocation or ETA.",
        "sap_allowed_objects": "Return separate SAP business-row query allowlist and metadata-only reference candidates.",
        "sap_order_component_requirements": "Return component-demand evidence only from an approved verified source; currently UNVERIFIED until a replacement source and order bridge are verified.",
        "sap_material_procurement_evidence": "Read local MES PO schedule/confirmation projection; material match alone does not prove order allocation, delivery ETA or readiness.",
        "sap_material_readiness_evidence": "Combine SAP production-order component demand and candidate procurement evidence only. MES material-issue, staging, fulfillment and MI sources are excluded; never claim READY/NOT_READY while demand, allocation, stock or GR/IQC is unverified.",
        "sap_order_material_staging_readiness": "Return MES line-staging evidence status; component-level readiness stays UNVERIFIED until an approved component-demand source is verified.",
    }
    names = list(descriptions)
    descriptors = tuple(
        ToolDescriptor(
            name=name,
            namespace="sap",
            description=description,
            tags=["sap", "oracle", "read_only", "mes", "metadata_first"],
        )
        for name, description in descriptions.items()
    )
    def register(server, settings, library) -> None:
        @server.tool(name="sap_knowledge_search", description="Search curated SAP/MES knowledge; context only, verify current facts live.")
        def sap_knowledge_search(query: str, limit: int = 8) -> dict: return _sap_knowledge_search(query, limit)
        @server.tool(name="sap_link_health", description="Check SAP Oracle DB link S4 with SELECT 1 AS PING FROM DUAL@S4; read-only health probe.")
        def sap_link_health_tool() -> dict: return sap_link_health()
        @server.tool(name="sap_connection_status", description="Check read-only SAPSR3 connectivity through Oracle DB link S4.")
        def sap_connection_status_tool() -> dict: return connection_status()
        @server.tool(name="sap_object_inventory", description="Inspect up to 10 approved SAPSR3 objects through the unified MES query path; includes business-query objects and reference-only metadata candidates. Metadata discovery does not grant business-row query access. Max 60 seconds per object; missing/error is inconclusive.")
        def sap_object_inventory_tool(objects: list[str] | None = None, timeout_ms: int = 60000) -> dict: return object_inventory(objects, timeout_ms)
        @server.tool(name="sap_sample_row", description="Return at most one row from SAPSR3.<table_name>@S4 using SELECT * and ROWNUM <= 1; read-only through unified MES MCP.")
        def sap_sample_row_tool(object_name: str, timeout_ms: int = 60000) -> dict: return sample_sap_row(object_name, timeout_ms)
        @server.tool(name="sap_object_columns", description="Read one deterministic metadata page for an approved SAPSR3 object through the unified MES read-only query path. Default metadata_source='ddic' returns table/field descriptions, key flags and DDIC types including COLUMN_ID; metadata_source='catalog' returns Oracle ALL_TAB_COLUMNS technical metadata including COLUMN_ID. Supports after_column_id/page_size pagination. Reference candidates remain metadata-only. Max 60 seconds; empty/error results are inconclusive. HANA SYS.TABLE_COLUMNS is not applicable to this Oracle @S4 connector.")
        def sap_object_columns_tool(
            object_name: str,
            timeout_ms: int = 60000,
            after_column_id: int = 0,
            page_size: int = 250,
            metadata_source: str = "ddic",
        ) -> dict:
            try:
                columns = object_columns(object_name, timeout_ms, after_column_id, page_size, metadata_source)
            except Exception as exc:
                return {
                    "object": object_name.upper(),
                    "timeout_ms": min(max(int(timeout_ms), 5000), 60000),
                    "after_column_id": after_column_id,
                    "page_size": page_size,
                    "metadata_source": metadata_source,
                    "status": "UNVERIFIED",
                    "columns": [],
                    "error_type": type(exc).__name__,
                    "error_message": str(exc)[:500],
                    "note": "Metadata lookup failed; this does not prove the object or columns are absent.",
                }
            last_column_id = int(columns[-1]["COLUMN_ID"]) if columns else after_column_id
            has_more = len(columns) == page_size
            return {
                "object": object_name.upper(),
                "timeout_ms": min(max(int(timeout_ms), 5000), 60000),
                "after_column_id": after_column_id,
                "page_size": page_size,
                "metadata_source": metadata_source,
                "status": "VERIFIED_PAGE" if columns else "GAP",
                "columns": columns,
                "returned": len(columns),
                "has_more": has_more,
                "next_after_column_id": last_column_id if has_more else None,
                "pagination": "Deterministic COLUMN_ID keyset pagination; call again with next_after_column_id until has_more=false.",
                "note": "An empty metadata result is inconclusive and must not be treated as object absence.",
            }
        @server.tool(name="sap_custom_po_source_metadata", description="Inspect custom PO source metadata through S4; empty/error results are inconclusive.")
        def sap_custom_po_source_metadata_tool(timeout_ms: int = 60000) -> dict: return custom_po_source_metadata(timeout_ms)
        @server.tool(name="sap_allowed_objects", description="List approved SAP business-row query objects separately from reference-only metadata candidates.")
        def sap_allowed_objects_tool() -> dict:
            return {
                "owner": "SAPSR3",
                "database_link": "S4",
                "business_query_objects": sorted(SAP_OBJECTS),
                "business_query_count": len(SAP_OBJECTS),
                "metadata_reference_candidates": sorted(SAP_REFERENCE_OBJECTS),
                "compatibility_metadata_candidates": sorted(SAP_COMPATIBILITY_OBJECTS),
                "metadata_discovery_objects": sorted(SAP_METADATA_OBJECTS),
                "metadata_candidates_live_verified": False,
                "policy": "Metadata visibility does not authorize business-row queries; verify live columns and obtain approval before promoting a candidate.",
            }
        @server.tool(name="sap_order_component_requirements", description="Calculate MES Shop Order (SO) component demand by aggregating verified SAP RESB rows across every mapped AUFNR; preserves component/plant/UOM grain and never queries prohibited legacy objects.")
        def sap_order_component_requirements_tool(order_no: str, limit: int = 200) -> dict: return order_component_requirements(order_no, limit)
        @server.tool(name="sap_material_procurement_evidence", description="Read local PO projection; does not prove order allocation or ETD/ETA.")
        def sap_material_procurement_evidence_tool(material_no: str, plant: str = "6730", limit: int = 100) -> dict: return material_procurement_evidence(material_no, plant, limit)
        @server.tool(name="sap_material_readiness_evidence", description="Calculate material-demand totals at MES Shop Order (SO) grain across all verified mapped SAP Production Orders, then return separate issue, PO and staging evidence. Readiness remains UNVERIFIED without allocation, eligible stock, GR/IQC, UOM and need-date proof.")
        def sap_material_readiness_evidence_tool(order_no: str, plant: str | None = None, limit: int = 200) -> dict: return material_readiness_evidence(order_no, plant, limit)
        @server.tool(name="sap_order_material_staging_readiness", description="Return MES line-staging evidence status; remains UNVERIFIED until approved component demand is verified. Does not query prohibited legacy objects.")
        def sap_order_material_staging_readiness_tool(order_no: str, limit: int = 300) -> dict: return order_material_staging_readiness(order_no, limit)
    return ToolBundle(name="sap", description="Read-only SAP S/4 and local MES procurement evidence tools.", tools=descriptors, register=register)
