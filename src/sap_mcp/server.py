from __future__ import annotations
from fastmcp import FastMCP
from .knowledge import sap_knowledge_search
from .oracle import connection_status, object_columns, object_inventory, SAP_OBJECTS, order_component_requirements, material_procurement_evidence, material_readiness_evidence, order_material_staging_readiness, custom_po_source_metadata
mcp = FastMCP("sap_mcp")

@mcp.tool(name="sap_knowledge_search")
def sap_knowledge_search_tool(query: str, limit: int = 8) -> dict:
    """Search canonical SAP knowledge in rag/sap; live tools remain authoritative for current facts."""
    return sap_knowledge_search(query, limit)
@mcp.tool()
def sap_connection_status() -> dict: return connection_status()
@mcp.tool()
def sap_object_inventory(objects: list[str] | None = None, timeout_ms: int = 1800000) -> dict: return object_inventory(objects, timeout_ms)
@mcp.tool()
def sap_object_columns(object_name: str, timeout_ms: int = 1800000) -> dict: return {"object": object_name.upper(), "timeout_ms": timeout_ms, "columns": object_columns(object_name, timeout_ms)}
@mcp.tool()
def sap_custom_po_source_metadata(timeout_ms: int = 1800000) -> dict: return custom_po_source_metadata(timeout_ms)
@mcp.tool()
def sap_allowed_objects() -> dict: return {"owner":"SAPSR3", "database_link":"S4", "objects":sorted(SAP_OBJECTS)}
@mcp.tool()
def sap_order_component_requirements(order_no: str, limit: int = 200) -> dict: return order_component_requirements(order_no, limit)
@mcp.tool()
def sap_material_procurement_evidence(material_no: str, plant: str = "6730", limit: int = 100) -> dict: return material_procurement_evidence(material_no, plant, limit)
@mcp.tool()
def sap_material_readiness_evidence(order_no: str, plant: str = "6730", limit: int = 200) -> dict: return material_readiness_evidence(order_no, plant, limit)
@mcp.tool()
def sap_order_material_staging_readiness(order_no: str, limit: int = 300) -> dict: return order_material_staging_readiness(order_no, limit)
def main() -> None: mcp.run()
if __name__ == "__main__": main()
