from __future__ import annotations

import re
from typing import Any

from fastmcp import FastMCP

from ..bundles import ToolBundle
from ..config import AppSettings
from ..guardrails import validate_table_reference
from ..models.library import ToolDescriptor
from ..tool_metadata import register_tool

_SCHEMA_SOURCE_RE = re.compile(r"^([A-Z][A-Z0-9_#]*)\.([A-Z][A-Z0-9_$#]*)@?([A-Z][A-Z0-9]*)$", re.IGNORECASE)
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
        "SQL generation and execution are separate operations; this builder never executes SQL. Use approved domain-specific MES tools; general-purpose SQL execution is not exposed in the MCP tool list.",
        "source must be a valid schema-qualified table/view from oracle_mes_schema.",
        "TRACE.COMPONENT_USED is excluded from Material Readiness calculations (Admin Rule 99-builder-sql-admin-rule).",
        "Material-issue projections (MV_MATERIAL_ISSUE and MV_MATERIAL_ISSUE_SMT), transfer/issue history, MES staging/fulfillment, and MI sources are excluded from Material Readiness evidence; source scope is enforced by validate_table_reference.",
        "Material Readiness remains UNVERIFIED until approved demand, order/component allocation, eligible stock, GR/reversals, QM usage decision, UOM, and supply-by-need-date are verified.",
    ]
    try:
        if not isinstance(intent, str) or not intent.strip():
            raise ValueError("intent is required")
        normalized_source = str(source).strip().upper()

        # Validate source format: SCHEMA.TABLE[@DBLINK] with schema_evidence verification
        source_match = _SCHEMA_SOURCE_RE.match(normalized_source)
        if not source_match:
            raise ValueError(f"source must be a valid schema-qualified table/view (got '{normalized_source}')")
        source_schema, source_table, source_dblink = source_match.groups()

        # Require evidence before relaxing the local object allowlist. SAPSR3
        # objects still require @S4; IFS exclusion is unconditional.
        if not isinstance(schema_evidence, str) or not schema_evidence.strip():
            raise ValueError("schema_evidence is required; supply the oracle_mes_schema evidence reference")
        validate_table_reference(
            normalized_source,
            scope=scope,
            schema_evidence=schema_evidence.strip(),
        )
        if source_table.endswith("_SMT") and str(scope).strip().upper() != "SMT":
            raise ValueError("SMT-specific sources require explicit SMT scope")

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

        if not order_by:
            raise ValueError("order_by must include at least one deterministic ordering column")
        order_items: list[str] = []
        for item in order_by:
            match = _ORDER_ITEM.fullmatch(str(item).strip())
            if not match:
                raise ValueError(f"invalid order_by item: {item}")
            column = match.group(1).upper()
            if column not in metadata_columns:
                raise ValueError(f"order_by column is not present in supplied schema metadata: {column}")
            direction = match.group(2) or "ASC"
            order_items.append(f"{column} {direction}")

        binds: dict[str, Any] = {}
        predicates: list[str] = []
        if filters:
            for index, (filter_col, value) in enumerate(filters.items(), start=1):
                column = str(filter_col).strip().upper()
                if not _IDENTIFIER.fullmatch(column) or column not in metadata_columns:
                    raise ValueError(f"filter column is not present in supplied schema metadata: {column}")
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
        # IFS-named sources are an unconditional Admin Rule violation, not a
        # recoverable validation result that callers might accidentally ignore.
        if "IFS" in str(source).upper() or "IFS" in str(exc).upper():
            raise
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
            description="Build or validate bounded read-only SQL using schema evidence and source-scope guardrails. Material Readiness exclusions apply; never executes SQL.",
            tags=["sql", "builder", "read-only", "binds", "pagination", "mes"],
        ),
    )

    def register(server: FastMCP, settings: AppSettings, library) -> None:
        @register_tool(server,
            name="sql_builder",
            description="Build one bounded SELECT from a schema-qualified source after oracle_mes_schema evidence. Enforces source-scope exclusions (including Material Readiness); never executes SQL. Execute only through the approved unified MES MCP read-only query tool.",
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
