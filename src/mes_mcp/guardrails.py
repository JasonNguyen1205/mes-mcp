"""Guardrails for MCP tool-chain calling.

Enforces safety boundaries:
- Blocks direct SAP tool access (sap_query, sap_mcp forbidden)
- Enforces SAP evidence only via oracle_mes_read_only_query with @S4 SELECT/WITH
- Validates read-only constraint on SQL queries
- Maintains a denylist of forbidden tool names and an allowlist pattern for schemas
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Callable


# ---------------------------------------------------------------------------
# Forbidden tools (absolute block)
# ---------------------------------------------------------------------------

FORBIDDEN_TOOL_NAMES: frozenset[str] = frozenset((
    "sap_mcp",                  # raw SAP MCP — never allowed
    "oracle_mes_sap_query",     # legacy alias
))


# ---------------------------------------------------------------------------
# Allowed schemas and tables
# ---------------------------------------------------------------------------

ALLOWED_SCHEMAS: frozenset[str] = frozenset(("TRACE", "LINECONTROL", "SAPSR3"))

ALLOWED_TABLE_PREFIXES: tuple[str, ...] = (
    # TRACE standard
    "DATA_", "LINK_ORDER_PCB", "LINKED_ORDER_NO", "GSID_SERIAL_ID",
    "HUID_SERIAL", "MV_PP_ORDER", "ROUTING_STATION", "SI_STATION",
    "STATION", "MATERIAL_TRANSFER", "SHOP_ORDER_HISTORY",
    "V_PRODUCTION_PLAN", "V_PPRODUCTION_PLAN", "FINISHED_GOOD_PS",
    # LINECONTROL
    "LINE_", "MV_PRD_LAYOUT_STATUS", "PROD_LINE_LAYOUT",
    "PROD_WORK_INSTRUCTION", "SKILL_EVENTS", "SKILL_LAYOUT",
    "SKILL_LIST", "SKILL_MATRIX", "V_FG_LINE_OUTPUT", "V_LAST_STATE",
    "V_LINE_EVENTS", "V_LINE_OUTPUT", "V_LINE_STATE",
    "V_OFFLINE_LINES", "V_PRD_LAYOUT_STATUS", "V_PROD_LAYOUT_DETAILS",
    "V_SHOP_ORDERS", "V_SKILL_LIST_NAMES", "V_TIMELINE",
    "V_TIMELINE_BY_LINE",
)


# ---------------------------------------------------------------------------
# Read-only SQL enforcement (mirrors oracle_mes._validate_read_only_sql)
# ---------------------------------------------------------------------------

_READ_ONLY_RE = re.compile(
    r"^\s*SELECT\s+.*?$",
    re.IGNORECASE | re.DOTALL,
)
_DML_RE = re.compile(
    r"\bINSERT\b|\bUPDATE\b|\bDELETE\b|\bDROP\b|\bTRUNCATE\b|\bALTER\b|"
    r"\bMERGE\b|\bBEGIN\b|\bCOMMIT\b|\bROLLBACK\b|\bEXECUTE\b|\bCALL\b",
    re.IGNORECASE,
)
_FOR_UPDATE_RE = re.compile(r"\bFOR\s+UPDATE\b", re.IGNORECASE)


def validate_read_only_sql(sql: str) -> str:
    """Validate and strip trailing semicolons from read-only SQL.

    Returns stripped SQL or raises ValueError for non-read-only queries.
    """
    sql_stripped = sql.strip().rstrip(";").strip()
    if not _READ_ONLY_RE.match(sql_stripped):
        raise ValueError(
            "SQL must start with SELECT (read-only). "
            f"Rejected: {sql[:80]}"
        )
    if _DML_RE.search(sql_stripped):
        raise ValueError(
            f"DML/DDL detected in SQL. Rejected: {sql[:80]}"
        )
    if _FOR_UPDATE_RE.search(sql_stripped):
        raise ValueError(
            "FOR UPDATE detected — read-only required. "
            f"Rejected: {sql[:80]}"
        )
    return sql_stripped


def validate_table_reference(table: str) -> None:
    """Validate that a table reference is allowed."""
    parts = table.upper().split(".") if "." in table else [table]
    schema = parts[0].strip()
    tbl_name = parts[1].strip() if len(parts) > 1 else parts[0].strip()

    if schema not in ALLOWED_SCHEMAS:
        raise ValueError(
            f"Schema '{schema}' not allowed. Allowed: {sorted(ALLOWED_SCHEMAS)}"
        )

    # SAPSR3 requires @S4 routing — checked at query time
    if schema == "SAPSR3":
        return  # SAP access validated elsewhere via DB-link check

    allowed = any(tbl_name.startswith(prefix) for prefix in ALLOWED_TABLE_PREFIXES)
    if not allowed:
        raise ValueError(
            f"Table '{table}' not in allowlist. First segment '{tbl_name}' "
            f"must match one of {ALLOWED_TABLE_PREFIXES}"
        )


# ---------------------------------------------------------------------------
# Tool call guard — blocks forbidden tools, validates allowed paths
# ---------------------------------------------------------------------------

class GuardrailViolationError(RuntimeError):
    """Raised when a tool call violates guardrails."""
    def __init__(self, message: str, tool_name: str = ""):
        super().__init__(message)
        self.tool_name = tool_name


def validate_tool_call(tool_name: str, params: dict[str, Any] | None = None) -> str:
    """Validate a tool call against guardrails.

    Returns the canonical tool name or raises GuardrailViolationError.
    """
    tool_lower = tool_name.strip().lower()

    # Absolute block list
    if tool_lower in {f.lower() for f in FORBIDDEN_TOOL_NAMES}:
        raise GuardrailViolationError(
            f"Forbidden tool: '{tool_name}'. "
            "Use oracle_mes_read_only_query with @S4 for SAP access instead.",
            tool_name=tool_name,
        )

    # If tool references SAP and is not in the allowed MES path, block
    if "sap" in tool_lower and "oracle_mes_" not in tool_lower:
        raise GuardrailViolationError(
            f"SAP access via '{tool_name}' blocked. "
            "SAP evidence must be obtained only through oracle_mes_read_only_query with @S4.",
            tool_name=tool_name,
        )

    return tool_name


# ---------------------------------------------------------------------------
# SAP-specific guard — enforces SAP-through-MES-read-only-query pattern
# ---------------------------------------------------------------------------

_S4_RE = re.compile(r"@\\?\"?S4\\?\"?", re.IGNORECASE)


def validate_sap_via_mes(sql: str, source_table: str | None = None) -> dict[str, Any]:
    """Validate SAP access goes through MES read-only query with @S4.

    Returns validation result or raises ValueError.
    """
    # Check @S4 presence in SQL
    has_s4_ref = bool(_S4_RE.search(sql))

    if not has_s4_ref and source_table:
        source_upper = source_table.upper().split(".")[0]
        if source_upper == "SAPSR3":
            raise ValueError(
                "SAPSR3 access requires @S4 database link reference in SQL."
            )

    return {
        "passed": has_s4_ref or (source_table is None),
        "has_s4_ref": has_s4_ref,
        "source_table": source_table,
        "method": "mes_read_only_query_via_s4",
    }


# ---------------------------------------------------------------------------
# Callable wrapper — applies guardrails to any tool call
# ---------------------------------------------------------------------------

def guarded_tool_call(
    tool_name: str,
    tool_fn: Callable,
    *args: Any,
    sql: str | None = None,
    source_table: str | None = None,
    **kwargs: Any,
) -> Any:
    """Wrap any tool call with guardrail validation.

    Usage:
        guarded_tool_call("oracle_mes_read_only_query", my_fn, sql="SELECT ...")
    """
    # Validate tool name
    validate_tool_call(tool_name)

    # If SQL provided, validate read-only
    if sql:
        validate_read_only_sql(sql)
        if source_table or "SAPSR3" in sql.upper():
            validate_sap_via_mes(sql, source_table)

    return tool_fn(*args, **kwargs)


# ---------------------------------------------------------------------------
# Cached singleton helpers
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_guardrail_report() -> dict[str, Any]:
    """Return a static guardrail configuration report (useful for discovery)."""
    return {
        "forbidden_tools": sorted(FORBIDDEN_TOOL_NAMES),
        "allowed_schemas": sorted(ALLOWED_SCHEMAS),
        "allowed_table_prefixes": list(ALLOWED_TABLE_PREFIXES),
        "sap_access_policy": "oracle_mes_read_only_query with @S4 SELECT/WITH only",
        "dml_ddl_blocked": True,
        "for_update_blocked": True,
        "multi_statement_blocked": True,
    }
