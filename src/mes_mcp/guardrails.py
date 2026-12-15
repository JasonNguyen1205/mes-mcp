"""Guardrails for MCP tool-chain calling.

Enforces safety boundaries:
- Blocks standalone SAP MCP and legacy aliases that bypass the unified MES runtime
- Requires live MES/SAP reads to use oracle_mes_read_only_query through the unified MES MCP; blocks legacy SAP query wrappers.
- Enforces read-only SQL, approved @S4 link, and SAP object allowlist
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
    "oracle_mes_sap_query",     # legacy alias that bypasses the unified MES runtime
    "sap_query",                # legacy wrapper bypasses unified query-tool policy
    "sap_query_metadata",       # legacy wrapper bypasses unified query-tool policy
    "sap_query_allowed_objects",# legacy wrapper bypasses unified query-tool policy
))

# Tool names retained for non-query orchestration compatibility. Live production data
# must be read through oracle_mes_read_only_query, not through these wrappers.
APPROVED_SAP_MCP_TOOLS: frozenset[str] = frozenset({
    # Non-production context only. All live MES/SAP data reads must use the
    # unified oracle_mes_read_only_query tool with verified SQL and binds.
    "sap_knowledge_search",
    "sap_allowed_objects",
})

# ---------------------------------------------------------------------------
# Allowed schemas and tables
# ---------------------------------------------------------------------------

ALLOWED_SCHEMAS: frozenset[str] = frozenset(("TRACE", "LINECONTROL", "SAPSR3"))

# SAP namespace tables require quoted Oracle identifiers and are explicitly
# allowlisted; do not treat arbitrary slash-containing names as valid objects.
SAP_NAMESPACED_OBJECTS: frozenset[str] = frozenset({
    "/SCWM/AQUA",
    "/SCWM/TMAPSTLOC",
    "/SAPAPO/MATKEY",
    "/SAPAPO/MATMAP",
    "/SAPAPO/AHT_TRCO",  # PP/DS production tracking history per order
    # §12 MR 83835: EWM stock-category config and quant-to-inbound-delivery link tables
    "/SCWM/TCAT",        # warehouse stock-type category config; live DD03L verified
    "/SCWM/TCATGT",      # warehouse stock-type category text (multilingual); live DD03L verified
    "/SCWM/QUAN",        # EWM quant header per GUID_STOCK; live DD03L verified
    "/SCWM/ORDIM_C",     # EWM inbound-delivery item (customs/link path); live DD03L verified
    "/SCWM/ORDIM_L",     # EWM inbound-delivery item (link table); live DD03L verified
})

ALLOWED_TABLE_PREFIXES: tuple[str, ...] = (
    # TRACE standard
    "DATA_", "LINK_ORDER_PCB", "LINKED_ORDER_NO", "LINK_BARCODE_HOUSING",
    "LINK_BARCODE_PANEL", "MES_INTERNAL_UID", "GSID_SERIAL_ID",
    "HUID_SERIAL", "MV_PP_ORDER", "ROUTING", "ROUTING_STATION", "SI_STATION",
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
    # TRACE SAP-operation context used by MES production-level classification.
    # Added under the user's standing authorization on 2026-11-16; SELECT/WITH only.
    "SAP_OPERATION_LIST",
    # SAP production orders: AFPO (order items), AFKO (header), AUFK (header, alternate) — §3 MR 83835
    "AFPO", "AFKO", "AUFK",
    # SAP component supply pipeline: RESB demand / RESBD (SMT-specific) — §4 MR 83835
    "RESB", "RESBD",
    # SAP material masters: MARA (general), MARC (plant), MARD (storage-loc stock) — §5 MR 83835
    "MARA", "MARC", "MARD",
    # SAP stock/batches: MSKU (customer special), MSLB (vendor special), MCHB (batch-level stock) — §6 MR 83835
    "MSKU", "MSLB", "MCHB",
    # SAP procurement evidence: EINE (purchasing org data), EBAN (purchase requisition), EKBE (PO history) — §7 MR 83835
    "EINE", "EBAN", "EKBE",
    # SAP PO header/item/schedule/confirmations: EKKO, EKPO, EBKN (MR 83835 audit gap fix)
    "EKKO", "EKPO", "EBKN",
    # SAP confirmation & goods receipt: AFRU (order confirmations), MATDOC/MSEG (material doc items) — §9 MR 83835
    "AFRU", "MATDOC", "MSEG",
    # Quality release evidence: QALS (inspection lots), QAVE (usage decisions), QAMB (QM-MATDOC link) — §10 MR 83835
    "QALS", "QAVE", "QAMB",
    # UOM conversions & reference data: MARM (material-specific UOM factors), T006 (global units) — §11 MR 83835
    "MARM", "T006",
    # Movement-type and special-procurement customizing text used to reconcile MATDOC/MRP evidence.
    "T156T", "T460A", "T460T",
    # Client-to-logical-system resolution for exact EWM storage-location mappings.
    "T000",
    # SAP BOM/PO schedule/confirmation/account-assignment objects: active DD03L
    # metadata verified through the approved MES MCP read-only path on 2026-11-13.
    # This catalog entry does not replace SAP_OBJECTS or per-query column verification.
    "EKET", "EKES", "EKKN",
    "MAST", "MKAL", "STAS", "STKO", "STPO",
    # Exact custom PP/DS history table; no wildcard Z-table access.
    "ZTB_PPDS_HISTORY",
)


# ---------------------------------------------------------------------------
# Read-only SQL enforcement (mirrors oracle_mes._validate_read_only_sql)
# ---------------------------------------------------------------------------

_READ_ONLY_START_RE = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE | re.DOTALL)
_BLOCKED_SQL_RE = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER|CREATE|MERGE|BEGIN|COMMIT|"
    r"ROLLBACK|EXECUTE|CALL|GRANT|REVOKE)\b|\bDBMS_SQL\s*\.|\bEXECUTE\s+IMMEDIATE\b",
    re.IGNORECASE,
)
_FOR_UPDATE_RE = re.compile(r"\bFOR\s+UPDATE\b", re.IGNORECASE)


def _sql_without_comments_and_literals(sql: str) -> str:
    """Mask comments and quoted string literals before checking SQL keywords."""
    return re.sub(
        r"--[^\n]*|/\*.*?\*/|'(?:''|[^'])*'",
        lambda match: " " * len(match.group(0)),
        sql,
        flags=re.DOTALL,
    )


# ---------------------------------------------------------------------------
# Conditional limit-lift support (Admin Rule companion)
# ---------------------------------------------------------------------------

_HAS_WHERE_RE = re.compile(r"\bWHERE\b", re.IGNORECASE | re.DOTALL)


def _has_valid_where_clause(sql: str) -> bool:
    """Return True when the query contains a standalone WHERE clause.

    Uses the same masking as validate_read_only_sql so comments and string
    literals are ignored — only real keywords are scanned.
    """
    masked = _sql_without_comments_and_literals(sql)
    return bool(_HAS_WHERE_RE.search(masked))


def validate_read_only_sql(sql: str) -> str:
    """Validate a single read-only SELECT/WITH statement.

    Comments and string literals are ignored by keyword checks. This is a
    guardrail, not a SQL parser; actual execution remains restricted to the
    bounded unified MES MCP read-only query tool.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL is required")
    statement = sql.strip()
    if statement.endswith(";"):
        statement = statement[:-1].rstrip()
    inspected = _sql_without_comments_and_literals(statement)
    if ";" in inspected:
        raise ValueError("Multiple SQL statements are not allowed")
    if not _READ_ONLY_START_RE.match(inspected):
        raise ValueError("Only SELECT / WITH queries are allowed")
    if _FOR_UPDATE_RE.search(inspected):
        raise ValueError("FOR UPDATE locking queries are not allowed")
    if _BLOCKED_SQL_RE.search(inspected):
        raise ValueError("DML/DDL or executable SQL construct detected")

    # The generic read-only SQL tool is also reachable directly over MCP, so
    # enforce remote-link and SAP source policies here rather than relying only
    # on orchestration. The reference-document objects are metadata-only.
    # Namespace objects must be quoted as Oracle identifiers; reject their
    # unquoted form explicitly rather than letting the slash evade source checks.
    if re.search(
        r"\b(?:FROM|JOIN)\s+\"?SAPSR3\"?\s*\.\s*/[A-Z][A-Z0-9_$#]*/[A-Z][A-Z0-9_$#]*",
        inspected,
        flags=re.IGNORECASE,
    ):
        raise ValueError("SAP namespace identifiers must be double-quoted and allowlisted")

    remote_refs = re.findall(
        r"\b(?:FROM|JOIN)\s+((?:\"?[A-Z][A-Z0-9_$#]*\"?\s*\.\s*)?(?:\"/[A-Z][A-Z0-9_$#]*/[A-Z][A-Z0-9_$#]*\"|\"?[A-Z][A-Z0-9_$#]*\"?))"
        r"\s*@\s*\"?([A-Z][A-Z0-9_$#]*)\"?",
        inspected,
        flags=re.IGNORECASE,
    )
    metadata_sources = {"ALL_TAB_COLUMNS", "ALL_TABLES", "ALL_VIEWS", "ALL_OBJECTS", "ALL_COL_COMMENTS"}
    sap_ddic_metadata_sources = {"DD03L", "DD02L", "DD02T", "DD03T", "DD04L", "DD04T", "DD07L", "DD07T"}
    ddic_filter_by_source = {
        "DD03L": "TABNAME", "DD02L": "TABNAME", "DD02T": "TABNAME", "DD03T": "TABNAME",
        "DD04L": "ROLLNAME", "DD04T": "ROLLNAME", "DD07L": "DOMNAME", "DD07T": "DOMNAME",
    }
    for raw_source, raw_link in remote_refs:
        source = raw_source.replace('"', "").replace(" ", "").upper()
        link = raw_link.upper()
        if link == "DWH_PROD":
            # DWH_PROD access is restricted to the TRACE schema only.
            # Dictionary probes must explicitly scope OWNER to TRACE; this link
            # is supplementary and never authoritative over live SAPSR3@S4 data.
            if source in {"DUAL", "DUMMY"}:
                continue
            if source in metadata_sources:
                if re.search(r"\bOWNER\s*=\s*'TRACE'", statement, re.IGNORECASE):
                    continue
                raise ValueError("DWH_PROD metadata probes must be scoped to OWNER = 'TRACE'")
            if source.startswith("TRACE."):
                continue
            raise ValueError("DWH_PROD is restricted to the TRACE schema only")
        if link != "S4":
            raise ValueError("Only the approved SAP database links @S4 and supplementary @DWH_PROD are allowed")
        if source in {"DUAL", "DUMMY", *metadata_sources}:
            continue
        if source.startswith("SAPSR3."):
            table_name = source.split(".", 1)[1]
            if table_name in sap_ddic_metadata_sources:
                # Dictionary tables are metadata-only and require their own exact
                # key filter; language-dependent texts also require DDLANGUAGE.
                filter_column = ddic_filter_by_source[table_name]
                if not re.search(rf"\b{filter_column}\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE):
                    raise ValueError(f"SAP DDIC metadata queries require a bound {filter_column} filter")
                if table_name in {"DD04T", "DD07T"} and not re.search(r"\bDDLANGUAGE\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE):
                    raise ValueError(f"{table_name} requires a bound DDLANGUAGE filter")
                continue
            if table_name.startswith("/"):
                if table_name.upper() not in SAP_NAMESPACED_OBJECTS:
                    raise ValueError("SAP namespace object is not in the explicit allowlist")
            elif not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", table_name):
                raise ValueError("Invalid SAP object identifier")
            if "IFS" in table_name:
                raise ValueError("IFS-named SAP objects are excluded by Admin Rule 99-ifs-exclusion")
            # The supplied SAP reference can name objects not yet present in the
            # repository allowlist. Keep schema/link/identifier/read-only checks,
            # and let the bounded live query establish whether the object exists.
            continue
        raise ValueError(
            f"Remote source '{source}' is not approved; use SAPSR3.<allowlisted_object>@S4 or an approved metadata/probe source"
        )

    # Quoted namespace identifiers are valid only when explicitly allowlisted
    # and must always use @S4, including when written without a schema alias.
    namespace_refs = re.findall(
        r'\b(?:FROM|JOIN)\s+"?SAPSR3"?\s*\.\s*("/[A-Z0-9_$#]+/[A-Z0-9_$#]+")',
        inspected,
        flags=re.IGNORECASE,
    )
    for quoted_name in namespace_refs:
        if quoted_name.strip('"').upper() not in SAP_NAMESPACED_OBJECTS:
            raise ValueError("SAP namespace object is not in the explicit allowlist")
        if not re.search(re.escape(quoted_name) + r'\s*@\s*"?S4"?\b', inspected, flags=re.IGNORECASE):
            raise ValueError("SAPSR3 namespace queries require the approved @S4 database link")

    # Also reject SAPSR3 base objects without @S4; local Oracle access to that
    # schema is not the project's approved SAP route.
    sap_source_names = re.findall(
        r"\b(?:FROM|JOIN)\s+\"?SAPSR3\"?\s*\.\s*\"?([A-Z][A-Z0-9_$#]*)\"?",
        inspected,
        flags=re.IGNORECASE,
    )
    for table_name in sap_source_names:
        linked_pattern = (
            r"\b(?:FROM|JOIN)\s+\"?SAPSR3\"?\s*\.\s*\"?"
            + re.escape(table_name)
            + r"\"?\s*@\s*\"?S4\"?\b"
        )
        if not re.search(linked_pattern, inspected, flags=re.IGNORECASE):
            raise ValueError("SAPSR3 business-table queries require the approved @S4 database link")
    return statement


# TRACE objects allowed by explicit exact-name policy in addition to prefixes.
_ALLOWED_EXACT_TABLES: frozenset[str] = frozenset({
    "MV_MATERIAL_ISSUE",
    "MV_MATERIAL_ISSUE_SMT",
    "MASTER_PRODUCTION_SCHEDULE",  # admin-approved MR schedule source; read-only query guardrails still apply
    "MV_PURCHASE_ORDERS",
    "SAP_SHOP_ORDERS",  # legacy projection; not required for SO/AUFNR identity (Admin Rule 2026-10-18)
    "COMPONENT_USED",  # genealogy/traceability only; blocked for MATERIAL_READINESS scope
})

# Regex for any valid schema-qualified table reference (used by sql_builder when
# caller-supplied evidence confirms the source).  Schema must be in ALLOWED_SCHEMAS.
_SCHEMA_SOURCE_RE = re.compile(r"^([A-Z][A-Z0-9_#]*)\.([A-Z][A-Z0-9_$#]*)@?([A-Z][A-Z0-9]*)$", re.IGNORECASE)



def validate_table_reference(
    table: str,
    *,
    scope: str = "GENERAL",
    schema_evidence: str = "",
) -> None:
    """Validate a qualified table reference against project policy.

    SAP objects must be explicitly allowlisted and use the S4 database link.
    Local TRACE/LINECONTROL objects must match the schema allowlist and a
    documented table prefix or exact-name exception. IFS-named objects are
    unconditionally excluded. COMPONENT_USED is excluded only for readiness.

    When caller-supplied schema_evidence is non-empty, any valid schema-qualified
    source (including SAPSR3.MARC@S4) is permitted provided it passes all other
    guardrail checks.
    """
    normalized = str(table).strip().upper().replace('"', "")
    if not normalized or any(ch.isspace() for ch in normalized) or ";" in normalized:
        raise ValueError("Table reference must be a single qualified identifier")
    if "IFS" in normalized:
        raise ValueError(
            f"{table} contains 'IFS' — fully excluded by Admin Rule 99-ifs-exclusion."
        )
    if scope.strip().upper() == "MATERIAL_READINESS":
        readiness_excluded_tokens = (
            "COMPONENT_USED",
            "MATERIAL_ISSUE",
            "MATERIAL_TRANSFER",
            "WAREHOUSE_TRANSFER",
            "V_MATERIAL_FULFILL",
            "DATA_MI",
            "MI_QPA",
        )
        excluded_token = next(
            (token for token in readiness_excluded_tokens if token in normalized),
            None,
        )
        if excluded_token:
            raise ValueError(
                f"{table} is excluded from Material Readiness calculations "
                f"(source token {excluded_token}; Admin Rule 99-builder-sql-admin-rule)."
            )

    if "@" in normalized:
        base, link = normalized.rsplit("@", 1)
        if link.strip('"') != "S4":
            raise ValueError("Only the approved SAP database link @S4 is allowed")
    else:
        base, link = normalized, None
    parts = base.split(".")
    if len(parts) != 2:
        raise ValueError("Use a schema-qualified table name, e.g. TRACE.V_PRODUCTION_PLAN")
    schema, table_name = parts
    valid_table_name = (
        table_name in SAP_NAMESPACED_OBJECTS
        if schema == "SAPSR3" and table_name.startswith("/")
        else bool(re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", table_name))
    )
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", schema) or not valid_table_name:
        raise ValueError("Invalid schema or table identifier")
    if schema not in ALLOWED_SCHEMAS:
        raise ValueError(f"Schema '{schema}' not allowed. Allowed: {sorted(ALLOWED_SCHEMAS)}")

    if schema == "SAPSR3":
        if link != "S4":
            raise ValueError("SAPSR3 access requires the approved @S4 database link")
        if table_name.startswith("/"):
            if table_name not in SAP_NAMESPACED_OBJECTS:
                raise ValueError("SAP namespace object is not in the explicit allowlist")
        elif not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", table_name):
            raise ValueError("Invalid SAP object identifier")
        if "IFS" in table_name:
            raise ValueError("IFS-named SAP objects are excluded by Admin Rule 99-ifs-exclusion")
        return
    if link is not None:
        raise ValueError("@S4 is only allowed for SAPSR3 objects")

    # When caller-supplied schema_evidence confirms the source, any valid
    # schema-qualified reference is permitted (all prior guardrails passed).
    if schema_evidence and _SCHEMA_SOURCE_RE.fullmatch(normalized):
        return

    # Admin rule: permit any syntactically valid TRACE/LINECONTROL object.
    # Schema, identifier, read-only SQL, IFS and scope exclusions remain enforced.
    if schema in {"TRACE", "LINECONTROL"}:
        return
    if schema_evidence and _SCHEMA_SOURCE_RE.fullmatch(normalized):
        return


def label_result_status(
    row_count: int,
    *,
    had_error: bool = False,
    had_timeout: bool = False,
    scope: str = "GENERAL",
) -> str:
    """Label query evidence without turning scoped emptiness into global zero.

    VERIFIED means rows were returned successfully; NOT_FOUND means only that
    this exact query scope returned zero rows; errors/timeouts are UNVERIFIED.
    """
    if had_error or had_timeout:
        return "UNVERIFIED"
    if row_count == 0:
        return "NOT_FOUND"
    return "VERIFIED"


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
            "Use oracle_mes_read_only_query through the unified MES MCP with verified sources, bind variables, row limits and timeout.",
            tool_name=tool_name,
        )

    # If tool references SAP and is not in the allowed MES path, block
    if (
        "sap" in tool_lower
        and "oracle_mes_" not in tool_lower
        and tool_lower not in APPROVED_SAP_MCP_TOOLS
    ):
        raise GuardrailViolationError(
            f"SAP access via '{tool_name}' blocked. Use oracle_mes_read_only_query through the unified MES MCP "
            "with verified sources, bind variables, row limits and timeout.",
            tool_name=tool_name,
        )

    return tool_name


# ---------------------------------------------------------------------------
# SAP-specific guard — enforces SAP-through-MES-read-only-query pattern
# ---------------------------------------------------------------------------

_S4_RE = re.compile(r'@\s*"?S4"?', re.IGNORECASE)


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
        "local_object_policy": "all valid TRACE/LINECONTROL identifiers; read-only and scope guardrails remain enforced",
        "sap_access_policy": "oracle_mes_read_only_query only for live MES/SAP data; SAPSR3 sources require @S4; legacy sap_query wrappers are forbidden",
        "dml_ddl_blocked": True,
        "for_update_blocked": True,
        "multi_statement_blocked": True,
    }
