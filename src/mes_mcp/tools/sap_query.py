from __future__ import annotations

from ..bundles import ToolBundle
from ..connectors.sap_oracle import (
    SAP_OBJECTS,
    connection_status,
    query_sap_link,
)
from ..models.library import ToolDescriptor


def build_sap_query_bundle() -> ToolBundle:
    names = (
        "sap_query",
        "sap_query_metadata",
        "sap_query_allowed_objects",
    )
    descriptors = tuple(
        ToolDescriptor(name=n, namespace="sap_query",
                       description=f"Read-only SAP/S4 query tool: {n}.", tags=["sap", "oracle", "read_only", "s4"])
        for n in names
    )

    def register(server, settings, library) -> None:

        @server.tool(name="sap_query",
                      description=("Execute a read-only SELECT against an allowlisted SAPSR3 object "
                                   "through the S4 database link. Results capped at 500 rows per call.\n"
                                   "\n"
                                   "Usage examples:\n"
                                   "  - Objects: AUFK, AFKO, AFPO, RESB, EKKO, EKPO, ZFW_SO_REL_DATE\n"
                                   "  - Always use table alias (e.g. 'SELECT t.* FROM AUFK@\"S4\" t')\n"
                                   "  - Object names are case-insensitive; queries must be SELECT only\n"
                                   "  - No DDL/DML, no COMMIT/ROLLBACK, no EXECUTE allowed"))
        def sap_query(object_name: str, sql_select: str, limit: int = 200) -> dict:
            if not object_name.strip():
                raise ValueError("object_name is required")
            if not sql_select.strip():
                raise ValueError("sql_select (query body) is required")
            obj = object_name.strip().upper()
            query_body = sql_select.strip()
            full_query = f"SELECT {query_body} FROM {obj}@\"S4\" t"
            return query_sap_link(
                object_name=obj,
                sql_select=full_query,
                limit=min(max(limit, 1), 500),
            )

        @server.tool(name="sap_query_metadata",
                      description=("DESCRIBE a single SAPSR3 object through the S4 DB link. "
                                   "Returns column names, types, and lengths for any allowlisted table."))
        def sap_query_metadata_tool(object_name: str) -> dict:
            if not object_name.strip():
                raise ValueError("object_name is required")
            obj = object_name.strip().upper()
            sql = ("SELECT COLUMN_NAME, DATA_TYPE, DATA_LENGTH, DATA_PRECISION, "
                   "DATA_SCALE, NULLABLE FROM ALL_TAB_COLUMNS@\"S4\" "
                   f"WHERE OWNER = 'SAPSR3' AND TABLE_NAME = '{obj}' ORDER BY COLUMN_ID")
            return query_sap_link(
                object_name=obj,
                sql_select=sql,
                limit=100,
            )

        @server.tool(name="sap_query_allowed_objects",
                      description="List all approved SAPSR3 objects that can be queried through the S4 DB link.")
        def sap_query_allowed_objects_tool() -> dict:
            return {
                "schema": "SAPSR3",
                "database_link": "S4",
                "objects": sorted(SAP_OBJECTS),
                "count": len(SAP_OBJECTS),
            }

    return ToolBundle(name="sap_query",
                       description="Read-only SAP S/4 query tools routed through the S4 database link.",
                       tools=descriptors, register=register)
