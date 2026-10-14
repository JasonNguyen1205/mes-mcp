from __future__ import annotations

import re
from typing import Any

from fastmcp import FastMCP

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor

_MATERIAL_SOURCE = "TRACE.MV_MATERIAL_ISSUE"
_SMT_SOURCE = "TRACE.MV_MATERIAL_ISSUE_SMT"
_ALLOWED_SOURCES = {_MATERIAL_SOURCE, _SMT_SOURCE}
_IDENTIFIER = re.compile(r"[A-Z][A-Z0-9_#]*")
_ORDER_ITEM = re.compile(r"([A-Z][A-Z0-9_#]*)(?:\s+(ASC|DESC))?", re.IGNORECASE)
_SCALAR_TYPES = (str, int, float, bool)


def build_sql_query(
    *,
    intent: str,
    source: str,
    columns: list[str],
    verified_columns: list[str],
    filters: dict[str, Any] | None = None,
    order_by: list[str] | None = None,
    page_size: int = 100,
    offset: int = 0,
    scope: str = "GENERAL",
    schema_evidence: str = "",
) -> dict[str, Any]:
    """Build one bounded SELECT using caller-supplied schema evidence; never execute it."""
    warnings = [
        "Schema columns are caller-supplied. Verify them with oracle_mes_schema before execution.",
        "SQL generation and SQL execution are separate operations; execute only via oracle_mes_read_only_query.",
    ]
    try:
        if not isinstance(intent, str) or not intent.strip():
            raise ValueError("intent is required")
        normalized_source = str(source).strip().upper()
        if "IFS" in normalized_source or normalized_source not in _ALLOWED_SOURCES:
            raise ValueError("source is not an approved business source")
        normalized_scope = str(scope).strip().upper()
        if normalized_source == _SMT_SOURCE and normalized_scope != "SMT":
            raise ValueError("TRACE.MV_MATERIAL_ISSUE_SMT requires explicit scope SMT")
        if not isinstance(schema_evidence, str) or not schema_evidence.strip():
            raise ValueError("schema_evidence is required; supply the oracle_mes_schema evidence reference")

        metadata_columns = {
            str(item).strip().upper()
            for item in verified_columns
            if isinstance(item, str) and _IDENTIFIER.fullmatch(item.strip().upper())
        }
        if not metadata_columns:
            raise ValueError("verified_columns must contain columns returned by schema discovery")

        selected_columns = [str(item).strip().upper() for item in columns]
        if not selected_columns:
            raise ValueError("at least one selected column is required")
        for column in selected_columns:
            if not _IDENTIFIER.fullmatch(column) or column not in metadata_columns:
                raise ValueError(f"column is not present in supplied schema metadata: {column}")
        if len(set(selected_columns)) != len(selected_columns):
            raise ValueError("selected columns must not contain duplicates")

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be a nonnegative integer")
        if isinstance(page_size, bool) or not isinstance(page_size, int):
            raise ValueError("page_size must be an integer")
        bounded_page_size = max(1, min(page_size, 500))
        if bounded_page_size != page_size:
            warnings.append("page_size was clamped to the supported range 1..500")

        order_items: list[str] = []
        for item in order_by or []:
            match = _ORDER_ITEM.fullmatch(str(item).strip())
            if not match:
                raise ValueError(f"invalid order_by item: {item}")
            column = match.group(1).upper()
            direction = (match.group(2) or "ASC").upper()
            if column not in metadata_columns:
                raise ValueError(f"order_by column is not present in supplied schema metadata: {column}")
            order_items.append(f"{column} {direction}")
        if not order_items:
            raise ValueError("order_by is required for deterministic pagination")

        binds: dict[str, Any] = {}
        predicates: list[str] = []
        filter_values = filters or {}
        if not isinstance(filter_values, dict):
            raise ValueError("filters must be an object mapping column names to scalar values")
        for index, column_raw in enumerate(sorted(filter_values, key=lambda item: str(item).upper()), start=1):
            column = str(column_raw).strip().upper()
            if not _IDENTIFIER.fullmatch(column) or column not in metadata_columns:
                raise ValueError(f"filter column is not present in supplied schema metadata: {column}")
            value = filter_values[column_raw]
            if value is None:
                predicates.append(f"{column} IS NULL")
                continue
            if not isinstance(value, _SCALAR_TYPES):
                raise ValueError(f"filter value for {column} must be a scalar")
            bind_name = f"f_{index}"
            predicates.append(f"{column} = :{bind_name}")
            binds[bind_name] = value

        binds["page_offset"] = offset
        binds["page_size"] = bounded_page_size
        sql = f"SELECT {', '.join(selected_columns)} FROM {normalized_source}"
        if predicates:
            sql += " WHERE " + " AND ".join(predicates)
        sql += " ORDER BY " + ", ".join(order_items)
        sql += " OFFSET :page_offset ROWS FETCH NEXT :page_size ROWS ONLY"

        return {
            "ok": True,
            "intent": intent.strip(),
            "sql": sql,
            "binds": binds,
            "source_metadata": {
                "source": normalized_source,
                "verification_status": "caller_supplied_schema_evidence",
                "schema_evidence": schema_evidence.strip(),
                "columns": sorted(metadata_columns),
                "independently_verified": False,
            },
            "pagination": {"page_size": bounded_page_size, "offset": offset, "deterministic": True},
            "warnings": warnings,
            "errors": [],
        }
    except (TypeError, ValueError) as exc:
        return {
            "ok": False,
            "intent": intent if isinstance(intent, str) else "",
            "sql": None,
            "binds": {},
            "source_metadata": {"source": str(source), "verification_status": "unverified"},
            "pagination": {"page_size": page_size, "offset": offset, "deterministic": False},
            "warnings": warnings,
            "errors": [{"code": "SQL_BUILDER_VALIDATION_ERROR", "message": str(exc)}],
        }


def build_sql_builder_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="sql_builder",
            namespace="sql_builder",
            description="Build or validate a bounded read-only SQL statement using caller-supplied schema evidence. Never executes SQL.",
            tags=["sql", "builder", "read-only", "binds", "pagination", "mes"],
        ),
    )

    def register(server: FastMCP, settings: AppSettings, library) -> None:
        @server.tool(
            name="sql_builder",
            description="Build one bounded SELECT from approved MES material sources. Supply columns and schema_evidence from oracle_mes_schema. This tool never executes SQL.",
        )
        def sql_builder(
            intent: str,
            source: str,
            columns: list[str],
            verified_columns: list[str],
            filters: dict[str, Any] | None = None,
            order_by: list[str] | None = None,
            page_size: int = 100,
            offset: int = 0,
            scope: str = "GENERAL",
            schema_evidence: str = "",
        ) -> dict[str, Any]:
            return build_sql_query(
                intent=intent,
                source=source,
                columns=columns,
                verified_columns=verified_columns,
                filters=filters,
                order_by=order_by,
                page_size=page_size,
                offset=offset,
                scope=scope,
                schema_evidence=schema_evidence,
            )

    return ToolBundle(
        name="sql_builder",
        description="Safe SQL generation and validation; execution remains a separate read-only operation.",
        tools=tools,
        register=register,
    )
