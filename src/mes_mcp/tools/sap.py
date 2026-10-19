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
    material_stock_evidence, bom_assignments, verify_sap_reference_schema,
    material_document_evidence, order_shortage_evidence_check, bom_structure_evidence,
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
        "production_material_readiness_sap_mining_2026-10-03.md",
        "../mes/ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md")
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
                is_admin_rule = path.name == "ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md"
                identity_query = bool(terms & {"aufnr", "order_no", "gstrp", "gltrp", "gstrs", "gltrs", "bridge", "identity"})
                identity_terms = terms & {"aufnr", "order_no", "bridge", "identity"}
                date_terms = terms & {"gstrp", "gltrp", "gstrs", "gltrs", "mv_pp_order"}
                relevant_identity_paragraph = "AUFNR" in normalized.upper() and bool(identity_terms)
                relevant_date_paragraph = ("MV_PP_ORDER" in normalized.upper() or "GSTRP" in normalized.upper()) and bool(date_terms)
                if is_admin_rule and identity_query and (relevant_identity_paragraph or relevant_date_paragraph):
                    score += 12  # boost only relevant rule paragraphs, not the whole document
                if score:
                    source_name = f"mes/{path.name}" if filename.startswith("../mes/") else filename
                    hits.append({"source": source_name, "score": score, "text": normalized[:1800]})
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
        "sap_order_component_requirements": "Return SAP RESB component demand by normalized SAP AUFNR; MES ORDER_NO/SO is the same production-order identity and does not require TRACE.SAP_SHOP_ORDERS. Production-order dates come from TRACE.MV_PP_ORDER (GSTRP/GLTRP/GSTRS/GLTRS). Overall readiness remains UNVERIFIED until independent evidence gates are verified. All reads use the unified MES read-only query path.",
        "sap_bom_structure_evidence": "Check live MAST/STPO fields, then collect bounded single-level BOM assignment and item rows separately. Does not validate effectivity/alternative/phantom/production version or perform a multi-level explosion.",
        "sap_verify_reference_schema": "Check live SAP DDIC fields for bounded reference objects including MAST/STKO/STAS/STPO/MATDOC/MARD/RESB. Metadata only; errors and empty results remain UNVERIFIED.",
        "sap_material_document_evidence": "Query bounded SAPSR3.MATDOC@S4 evidence by material, plant and required posting-date range only after live verification of required columns. Does not resolve reversal/stock readiness semantics.",
        "sap_order_shortage_evidence_check": "Collect SAP RESB demand and bounded MARD stock evidence for one order/plant. Evidence checker only; not CO24/ATP and never concludes READY/SHORTAGE without missing gates.",
        "sap_bom_assignments": "Read bounded SAPSR3.MAST@S4 BOM assignment candidates by material and plant, optionally BOM usage. Does not expand components or verify validity/status/phantom/production-version semantics.",
        "sap_material_stock": "Read bounded raw SAPSR3.MARD@S4 stock-category rows for a material and plant, optionally storage location. Reference-derived columns and stock semantics are not presumed verified; no READY/SHORTAGE conclusion is made.",
        "sap_material_procurement_evidence": "Read local MES PO schedule/confirmation projection; material match alone does not prove order allocation, delivery ETA or readiness.",
        "sap_material_readiness_evidence": "Combine SAP production-order component demand and candidate procurement evidence only. SO/ORDER_NO and AUFNR are the same identifier after leading-zero normalization; TRACE.MV_PP_ORDER supplies GSTRP/GLTRP/GSTRS/GLTRS. MES material-issue, staging, fulfillment and MI sources are excluded; never claim READY/NOT_READY while demand, allocation, stock or GR/IQC is unverified.",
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
        @server.tool(name="sap_order_component_requirements", description="Read SAP RESB component demand by normalizing MES ORDER_NO/SO to the same SAP AUFNR; no TRACE.SAP_SHOP_ORDERS bridge is required. Reads production-order dates from TRACE.MV_PP_ORDER (GSTRP/GLTRP/GSTRS/GLTRS). Preserves component/plant/UOM grain; all reads use unified MES MCP read-only query path.")
        def sap_order_component_requirements_tool(order_no: str, limit: int = 200) -> dict: return order_component_requirements(order_no, limit)
        @server.tool(name="sap_bom_structure_evidence", description="Check live MAST/STPO fields and collect bounded single-level BOM assignment and item evidence through the unified MES read-only query path. Not a validated multi-level BOM explosion.")
        def sap_bom_structure_evidence_tool(
            material_no: str,
            plant: str,
            bom_usage: str | None = None,
            assignment_limit: int = 20,
            item_limit_per_bom: int = 100,
        ) -> dict:
            return bom_structure_evidence(
                material_no=material_no, plant=plant, bom_usage=bom_usage,
                assignment_limit=assignment_limit,
                item_limit_per_bom=item_limit_per_bom,
            )

        @server.tool(name="sap_verify_reference_schema", description="Verify live SAP DDIC field metadata for a bounded list of SAP reference objects through the unified MES read-only query path. Metadata-only; no business-row authorization is granted.")
        def sap_verify_reference_schema_tool(
            objects: list[str] | None = None,
            expected_fields: dict[str, list[str]] | None = None,
            timeout_ms: int = 30000,
        ) -> dict:
            return verify_sap_reference_schema(objects=objects, expected_fields=expected_fields, timeout_ms=timeout_ms)

        @server.tool(name="sap_material_document_evidence", description="Read bounded MATDOC rows filtered by material, plant and mandatory posting-date range. The tool checks live required-field metadata first; reversal and readiness semantics remain unresolved.")
        def sap_material_document_evidence_tool(
            material_no: str,
            plant: str,
            posting_date_from: str,
            posting_date_to: str,
            limit: int = 100,
        ) -> dict:
            return material_document_evidence(
                material_no=material_no, plant=plant,
                posting_date_from=posting_date_from,
                posting_date_to=posting_date_to, limit=limit,
            )

        @server.tool(name="sap_order_shortage_evidence_check", description="Collect SAP RESB demand and MARD stock evidence for one production order/plant. Not CO24/ATP; no READY/SHORTAGE conclusion while allocation, GR/reversals, QM, UOM, freshness and need-date gates are unresolved.")
        def sap_order_shortage_evidence_check_tool(
            order_no: str,
            plant: str,
            component_limit: int = 20,
        ) -> dict:
            return order_shortage_evidence_check(
                order_no=order_no, plant=plant, component_limit=component_limit,
            )

        @server.tool(name="sap_bom_assignments", description="Read bounded BOM assignment candidates from SAPSR3.MAST@S4 through the unified MES read-only query path. This is not a multi-level BOM explosion and does not prove BOM validity or production-version selection.")
        def sap_bom_assignments_tool(
            material_no: str,
            plant: str,
            bom_usage: str | None = None,
            limit: int = 100,
        ) -> dict:
            return bom_assignments(
                material_no=material_no, plant=plant,
                bom_usage=bom_usage, limit=limit,
            )

        @server.tool(name="sap_material_stock", description="Read bounded raw SAPSR3.MARD@S4 stock-category rows using the unified MES read-only query path. Empty/error results do not establish global absence or material readiness.")
        def sap_material_stock_tool(
            material_no: str,
            plant: str,
            storage_location: str | None = None,
            limit: int = 100,
        ) -> dict:
            return material_stock_evidence(
                material_no=material_no, plant=plant,
                storage_location=storage_location, limit=limit,
            )

        @server.tool(name="sap_material_procurement_evidence", description="Read local PO projection; does not prove order allocation or ETD/ETA.")
        def sap_material_procurement_evidence_tool(material_no: str, plant: str = "6730", limit: int = 100) -> dict: return material_procurement_evidence(material_no, plant, limit)
        @server.tool(name="sap_material_readiness_evidence", description="Normalize MES ORDER_NO/SO to the same SAP AUFNR; read date milestones from TRACE.MV_PP_ORDER. Return SAP component demand and candidate procurement evidence only. Readiness remains UNVERIFIED without allocation, eligible stock, GR/reversals, QM usage decision, UOM and need-date proof; excluded MES issue/staging/fulfillment/MI sources are not used.")
        def sap_material_readiness_evidence_tool(order_no: str, plant: str | None = None, limit: int = 200) -> dict: return material_readiness_evidence(order_no, plant, limit)
        @server.tool(name="sap_order_material_staging_readiness", description="Return MES line-staging evidence status; remains UNVERIFIED until approved component demand is verified. Does not query prohibited legacy objects.")
        def sap_order_material_staging_readiness_tool(order_no: str, limit: int = 300) -> dict: return order_material_staging_readiness(order_no, limit)
    return ToolBundle(name="sap", description="Read-only SAP S/4 and local MES procurement evidence tools.", tools=descriptors, register=register)
