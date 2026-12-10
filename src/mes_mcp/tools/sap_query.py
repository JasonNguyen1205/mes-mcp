from __future__ import annotations

import re
from typing import Any

from ..bundles import ToolBundle
from ..connectors.sap_oracle import (
    SAP_NAMESPACED_OBJECTS,
    SAP_OBJECTS,
    _query_identifier,
    object_columns,
    query_sap_link,
)
from ..models.library import ToolDescriptor
from ..tool_metadata import register_tool


def _qualify_target_source(sql: str, object_name: str) -> str:
    """Schema-qualify unqualified references to the declared target object only."""
    target = re.escape(object_name)
    pattern = rf"(\b(?:FROM|JOIN)\s+)(?!SAPSR3\s*\.)(\"?{target}\"?\s*@\s*\"?S4\"?)"
    return re.sub(pattern, rf"\1SAPSR3.{object_name}@S4", sql, flags=re.IGNORECASE)


def build_sap_query_bundle() -> ToolBundle:
    names = ("sap_query", "sap_query_metadata", "sap_query_allowed_objects")
    descriptors = (
        ToolDescriptor(
            name="sap_query",
            namespace="sap_query",
            description=(
                "Execute a bounded, read-only SELECT against an explicitly allowlisted SAPSR3 business object "
                "through @S4. Only SAP_OBJECTS and explicitly approved namespaced objects are permitted; "
                "syntactic validity alone never grants access. Use bind variables and schema-qualified joins. "
                "Results are capped at 500 rows through the unified MES Oracle read-only pool."
            ),
            tags=["sap", "oracle", "read_only", "s4", "compatibility"],
        ),
        ToolDescriptor(
            name="sap_query_metadata",
            namespace="sap_query",
            description=(
                "Read a bounded page of SAP object metadata through the unified MES read-only "
                "query path. Metadata visibility does not authorize business-row queries."
            ),
            tags=["sap", "oracle", "read_only", "s4", "metadata", "compatibility"],
        ),
        ToolDescriptor(
            name="sap_query_allowed_objects",
            namespace="sap_query",
            description="List the exact SAP business-row object allowlist. Unknown, metadata-only and excluded objects are not queryable through this tool.",
            tags=["sap", "oracle", "read_only", "s4", "compatibility"],
        ),
    )

    def register(server, settings, library) -> None:
        @register_tool(server, name="sap_query", description=descriptors[0].description)
        def sap_query(
            object_name: str,
            sql_select: str,
            limit: int = 200,
            binds: dict[str, Any] | None = None,
            timeout_ms: int = 60000,
        ) -> dict[str, Any]:
            if not isinstance(object_name, str) or not object_name.strip():
                raise ValueError("object_name is required")
            if not isinstance(sql_select, str) or not sql_select.strip():
                raise ValueError("sql_select must be a complete SELECT statement")
            obj = _query_identifier(object_name)
            if not 1 <= limit <= 500:
                raise ValueError("limit must be between 1 and 500")
            if not 5000 <= timeout_ms <= 60000:
                raise ValueError("timeout_ms must be between 5000 and 60000")
            statement = sql_select.strip()
            if not re.match(r"^SELECT\b", statement, re.IGNORECASE):
                raise ValueError("sql_select must be a complete SELECT statement")
            statement = _qualify_target_source(statement, obj)
            return query_sap_link(
                object_name=obj,
                sql_select=statement,
                limit=limit,
                timeout_ms=timeout_ms,
                binds=binds,
            )

        @register_tool(server, name="sap_query_metadata", description=descriptors[1].description)
        def sap_query_metadata(
            object_name: str,
            after_column_id: int = 0,
            page_size: int = 250,
            timeout_ms: int = 60000,
            metadata_source: str = "catalog",
        ) -> dict[str, Any]:
            if not isinstance(object_name, str) or not object_name.strip():
                raise ValueError("object_name is required")
            if not 5000 <= timeout_ms <= 60000:
                raise ValueError("timeout_ms must be between 5000 and 60000")
            columns = object_columns(
                object_name=object_name.strip().upper(),
                timeout_ms=timeout_ms,
                after_column_id=after_column_id,
                page_size=page_size,
                metadata_source=metadata_source,
            )
            return {
                "object": object_name.strip().upper(),
                "metadata_source": metadata_source,
                "columns_returned": len(columns),
                "columns": columns,
                "read_only": True,
                "note": "Metadata visibility does not authorize business-row access.",
            }

        @register_tool(server, name="sap_query_allowed_objects", description=descriptors[2].description)
        def sap_query_allowed_objects() -> dict[str, Any]:
            return {
                "schema": "SAPSR3",
                "database_link": "S4",
                "objects": sorted(SAP_OBJECTS | SAP_NAMESPACED_OBJECTS),
                "curated_candidate_count": len(SAP_OBJECTS),
                "business_query_object_count": len(SAP_OBJECTS | SAP_NAMESPACED_OBJECTS),
                "allowlist_policy": "exact SAP_OBJECTS plus explicitly approved namespaced objects; unknown and metadata-only objects are rejected",
                "mode": "read_only",
            }

    return ToolBundle(
        name="sap_query",
        description="Legacy-compatible SAP query tools hosted by unified MES MCP; all reads use the unified read-only Oracle path.",
        tools=descriptors,
        register=register,
    )
