from __future__ import annotations

from pathlib import Path
import re

from ..bundles import ToolBundle
from ..models.library import ToolDescriptor
from ..connectors.sap_oracle import (
    connection_status, sap_link_health, object_columns, object_inventory, SAP_OBJECTS,
    order_component_requirements, material_procurement_evidence,
    material_readiness_evidence, order_material_staging_readiness,
    custom_po_source_metadata,
)


def _sap_knowledge_search(query: str, limit: int = 8) -> dict:
    if not query.strip():
        raise ValueError("query is required")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    root = Path(__file__).resolve().parents[3] / "rag" / "sap"
    allowed = ("RAG_INDEX.md", "SAP_S4.md", "SAP_MATERIAL_READINESS.md",
        "SAP_CUSTOM_PO_TABLES.md", "SAP_SHIPMENT_TRACEABILITY.md",
        "production_material_readiness_sap_mining_2026-10-03.md")
    terms = {x.lower() for x in re.findall(r"[A-Za-z0-9_]+", query) if len(x) > 1}
    hits = []
    for filename in allowed:
        path = root / filename
        if path.is_file():
            for paragraph in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
                normalized = " ".join(paragraph.split())
                score = sum(term in normalized.lower() for term in terms)
                if score:
                    hits.append({"source": filename, "score": score, "text": normalized[:1800]})
    hits.sort(key=lambda x: (-x["score"], x["source"]))
    return {"query": query, "count": min(limit, len(hits)), "results": hits[:limit],
        "retrieval": "lexical_keyword", "note": "Knowledge is context only; verify current facts through live read-only Oracle sources."}


def build_sap_bundle() -> ToolBundle:
    names = ["sap_knowledge_search", "sap_link_health", "sap_connection_status", "sap_object_inventory", "sap_object_columns",
        "sap_custom_po_source_metadata", "sap_allowed_objects", "sap_order_component_requirements",
        "sap_material_procurement_evidence", "sap_material_readiness_evidence", "sap_order_material_staging_readiness"]
    descriptors = tuple(ToolDescriptor(name=n, namespace="sap", description=f"Unified read-only SAP/MES evidence tool: {n}.", tags=["sap", "oracle", "read_only", "mes"]) for n in names)
    def register(server, settings, library) -> None:
        @server.tool(name="sap_knowledge_search", description="Search curated SAP/MES knowledge; context only, verify current facts live.")
        def sap_knowledge_search(query: str, limit: int = 8) -> dict: return _sap_knowledge_search(query, limit)
        @server.tool(name="sap_link_health", description="Check SAP Oracle DB link S4 with SELECT * FROM DUAL@\"S4\"; read-only health probe.")
        def sap_link_health_tool() -> dict: return sap_link_health()
        @server.tool(name="sap_connection_status", description="Check read-only SAPSR3 connectivity through Oracle DB link S4.")
        def sap_connection_status_tool() -> dict: return connection_status()
        @server.tool(name="sap_object_inventory", description="Inspect up to 10 allowlisted SAPSR3 objects through S4; missing is inconclusive.")
        def sap_object_inventory_tool(objects: list[str] | None = None, timeout_ms: int = 1800000) -> dict: return object_inventory(objects, timeout_ms)
        @server.tool(name="sap_object_columns", description="Read metadata for one allowlisted SAPSR3 object through S4.")
        def sap_object_columns_tool(object_name: str, timeout_ms: int = 1800000) -> dict: return {"object": object_name.upper(), "timeout_ms": timeout_ms, "columns": object_columns(object_name, timeout_ms)}
        @server.tool(name="sap_custom_po_source_metadata", description="Inspect custom PO source metadata through S4; empty/error results are inconclusive.")
        def sap_custom_po_source_metadata_tool(timeout_ms: int = 1800000) -> dict: return custom_po_source_metadata(timeout_ms)
        @server.tool(name="sap_allowed_objects", description="List approved SAP metadata objects.")
        def sap_allowed_objects_tool() -> dict: return {"owner": "SAPSR3", "database_link": "S4", "objects": sorted(SAP_OBJECTS)}
        @server.tool(name="sap_order_component_requirements", description="Read material requirements already loaded into MES; ORDER_NO is the dataset key, not SAP AUFNR unless a bridge is verified. The legacy physical table name is retained internally.")
        def sap_order_component_requirements_tool(order_no: str, limit: int = 200) -> dict: return order_component_requirements(order_no, limit)
        @server.tool(name="sap_material_procurement_evidence", description="Read local PO projection; does not prove order allocation or ETD/ETA.")
        def sap_material_procurement_evidence_tool(material_no: str, plant: str = "6730", limit: int = 100) -> dict: return material_procurement_evidence(material_no, plant, limit)
        @server.tool(name="sap_material_readiness_evidence", description="Return component and candidate PO evidence; readiness remains unverified without allocation/stock/GR/IQC proof.")
        def sap_material_readiness_evidence_tool(order_no: str, plant: str = "6730", limit: int = 200) -> dict: return material_readiness_evidence(order_no, plant, limit)
        @server.tool(name="sap_order_material_staging_readiness", description="Calculate MES line-staging readiness, not SAP ATP or plant-wide availability.")
        def sap_order_material_staging_readiness_tool(order_no: str, limit: int = 300) -> dict: return order_material_staging_readiness(order_no, limit)
    return ToolBundle(name="sap", description="Read-only SAP S/4 and local MES procurement evidence tools.", tools=descriptors, register=register)
