from __future__ import annotations

import re
import logging
from typing import Any

from ..query_timeout import DEFAULT_QUERY_TIMEOUT_MS, validate_query_timeout_ms

from pathlib import Path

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
    material_readiness_order_discovery, quality_release_evidence,
    material_uom_evidence, material_batch_stock_evidence, production_version_evidence, qm_code_text_evidence, dwh_material_readiness_metadata_evidence, dwh_material_readiness_snapshot, qm_selected_set_posting_evidence, qm_material_document_link_evidence, component_supply_pipeline_evidence, sap_pr_scope_diagnostic_evidence, material_plant_stock_evidence, material_special_stock_evidence, component_production_order_evidence,
)
from ..connectors.oracle_mes import read_only_query
from ..guardrails import validate_read_only_sql, validate_table_reference, _sql_without_comments_and_literals, _has_valid_where_clause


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


# ---------------------------------------------------------------------------
# SAP source validator (fail-closed)
# ---------------------------------------------------------------------------


def _validate_sap_source(
    sql: str,
    binds: dict[str, Any] | None,
    sap_objects: set[str],
) -> str:
    """Validate that every FROM/JOIN source targets an approved SAPSR3@S4 object.

    Returns *sql* unchanged on success; raises ValueError on any policy violation.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL is required")

    inspected = _sql_without_comments_and_literals(sql)

    # --- 1. Verify SELECT/WITH start guardrail --------------------------
    validate_read_only_sql(sql)

    # --- 2. Extract sources from FROM / JOIN ----------------------------
    source_re = re.compile(
        r"\b(?:FROM|JOIN)\s+"
        r"((?:\"?[A-Z][A-Z0-9_$#]*\"?\s*\.\s*)?\"?[A-Z][A-Z0-9_$#]*\"?)"
        r"(?:\s*\@\s*\"?([A-Z][A-Z0-9_$#]*)\"?)?",
        re.IGNORECASE,
    )

    if re.search(r"\b(?:FROM|JOIN)\s*\(", inspected, flags=re.IGNORECASE):
        raise ValueError("Derived-table subqueries are not supported by source validation")

    # Comma joins are easy to miss with a FROM/JOIN-only scanner. Reject a
    # top-level comma in the FROM clause rather than silently skipping a source.
    from_match = re.search(r"\bFROM\b", inspected, flags=re.IGNORECASE)
    if from_match:
        tail = inspected[from_match.end():]
        depth = 0
        for position, character in enumerate(tail):
            if depth == 0 and re.match(
                r"\s*(?:WHERE|GROUP\s+BY|ORDER\s+BY|HAVING|CONNECT\s+BY|START\s+WITH|UNION|MINUS|INTERSECT|FETCH|FOR)\b",
                tail[position:],
                flags=re.IGNORECASE,
            ):
                break
            if character == "(":
                depth += 1
            elif character == ")":
                depth = max(0, depth - 1)
            elif character == "," and depth == 0:
                raise ValueError(
                    "Comma-separated FROM sources are not supported; use explicit JOIN so every source can be validated"
                )

    sources = source_re.findall(inspected)
    if not sources:
        raise ValueError("No SAPSR3@S4 sources found in query")

    allowed_ddic = {"DD03L", "DD02L", "DD02T", "DD03T"}
    allowed_metadata = {
        "ALL_TAB_COLUMNS", "ALL_OBJECTS", "ALL_TABLES", "ALL_VIEWS",
        "ALL_COL_COMMENTS", "ALL_TAB_COMMENTS",
    }
    tabname_bind_match = re.search(
        r"\bTABNAME\s*=\s*:([A-Z][A-Z0-9_]*)\b", inspected, re.IGNORECASE
    )
    has_tabname_bind = bool(
        binds
        and tabname_bind_match
        and tabname_bind_match.group(1).upper() in {str(key).upper() for key in binds}
    )

    for raw_source, raw_link in sources:
        source_name = raw_source.replace('"', "").replace(" ", "").upper()

        # The unified tool serves local MES Oracle objects and SAP over @S4.
        # Validate local tables against the shared allowlist; never treat an
        # unlinked SAPSR3 object or a CTE alias as an approved source.
        link_name = raw_link.upper() if raw_link else None
        if link_name is None:
            if "." in source_name:
                schema_name, object_name = source_name.split(".", 1)
                if schema_name in {"TRACE", "LINECONTROL"}:
                    validate_table_reference(f"{schema_name}.{object_name}")
                    continue
                raise ValueError(
                    f"Unlinked source '{source_name}' is not an approved local MES object; SAPSR3 requires @S4."
                )
            if source_name in allowed_metadata:
                if not re.search(r"\bOWNER\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE):
                    raise ValueError("Local Oracle metadata queries require a bound OWNER filter")
                if source_name in {"ALL_TAB_COLUMNS", "ALL_TABLES", "ALL_VIEWS", "ALL_COL_COMMENTS", "ALL_TAB_COMMENTS"} and not re.search(
                    r"\bTABLE_NAME\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE
                ):
                    raise ValueError("Local Oracle metadata queries require a bound TABLE_NAME filter")
                if source_name == "ALL_OBJECTS" and not re.search(
                    r"\bOBJECT_NAME\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE
                ):
                    raise ValueError("Local Oracle ALL_OBJECTS queries require a bound OBJECT_NAME filter")
                continue
            raise ValueError(
                f"Unqualified source detected: '{raw_source}'. Local MES objects must be schema-qualified; SAP objects require @S4."
            )

        # 2b. DUAL probe — only allowed for simple connectivity check
        if source_name == "DUAL":
            if link_name != "S4" or len(sources) != 1:
                raise ValueError(
                    "DUAL@S4 is permitted only as the sole source in a connectivity probe"
                )
            continue

        # 2c. Bounded SAP dictionary/catalog metadata through the approved link.
        if not "." in source_name and link_name == "S4" and source_name in allowed_metadata:
            if not binds or not any(str(key).upper() in {"OWNER", "TABNAME", "TABLE_NAME", "OBJECT_NAME"} for key in binds):
                raise ValueError(f"{source_name}@S4 requires an explicit owner/object bind")
            if source_name in {"ALL_TAB_COLUMNS", "ALL_TABLES", "ALL_VIEWS", "ALL_COL_COMMENTS", "ALL_TAB_COMMENTS"} and not re.search(
                r"\bTABLE_NAME\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE
            ):
                raise ValueError(f"{source_name}@S4 requires a bound TABLE_NAME filter")
            if source_name == "ALL_OBJECTS" and not re.search(
                r"\bOBJECT_NAME\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE
            ):
                raise ValueError("ALL_OBJECTS@S4 requires a bound OBJECT_NAME filter")
            continue

        # 2d. Supported-schema tables (DDIC metadata) — no dot-prefixed schema
        if not "." in source_name and link_name == "S4" and source_name in allowed_ddic:
            if not has_tabname_bind:
                raise ValueError(
                    f"{source_name} requires TABNAME bind parameter"
                )
            continue

        # 2d. Qualified SAPSR3.<object> — verify object against allowlist
        if "." in source_name and link_name == "S4":
            _prefix, obj = source_name.split(".", 1)
            if _prefix != "SAPSR3":
                raise ValueError(
                    f"Unsupported schema '{_prefix}' for {source_name}. "
                    "Only SAPSR3 is approved for business-row queries."
                )
            # Qualified SAP DDIC dictionary tables are metadata-only. Require
            # a real TABNAME predicate whose bind is supplied by the caller.
            if obj in allowed_ddic:
                if not has_tabname_bind:
                    raise ValueError(f"SAPSR3.{obj}@S4 requires a bound TABNAME filter")
                continue
            if obj not in sap_objects:
                raise ValueError(
                    f"Object '{obj}' not in SAP allowlist. Approved: {sorted(sap_objects)}"
                )
            continue

        # 2e. All other cases → unambiguously unsupported
        raise ValueError(
            f"Unsupported source/link combination: {source_name}@{link_name}"
        )

    # --- 3. Reject subqueries/CTEs that can't be safely validated --------
    # A plain SELECT necessarily precedes its first FROM. Do not mistake that
    # root SELECT for a nested query; retain the conservative check for every
    # later SELECT and for SELECT tokens inside WITH/CTE statements.
    root_select = re.match(r"\s*SELECT\b", inspected, flags=re.IGNORECASE)
    for index, m in enumerate(re.finditer(r"\bSELECT\b", inspected)):
        if index == 0 and root_select:
            continue
        before = inspected[:m.start()]
        if "FROM" not in before.upper() and "WITH" not in before.upper():
            raise ValueError(
                "Subquery or CTE detected without safe source validation"
            )

    return sql


# ---- Helper mirrors guardrails internal so it works standalone ----------


def _sql_without_comments_and_literals(sql: str) -> str:
    """Mask comments and quoted string literals before keyword inspection."""
    return re.sub(
        r"--[^\n]*|/\*.*?\*/|'(?:''|[^'])*'",
        lambda m: " " * len(m.group(0)),
        sql,
        flags=re.DOTALL,
    )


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
        "sap_order_component_requirements": "Return SAP RESB component demand by normalized SAP AUFNR, including direct EBELN/EBELP and BANFN/BNFPO references at reservation-item grain. MES ORDER_NO/SO is the same production-order identity and does not require TRACE.SAP_SHOP_ORDERS. Production-order dates come from TRACE.MV_PP_ORDER (GSTRP/GLTRP/GSTRS/GLTRS). Direct references require item/quantity/date/receipt validation; readiness remains UNVERIFIED until independent evidence gates are verified.",
        "sap_material_readiness_order_discovery": "Discover production-order candidates from TRACE.V_PRODUCTION_PLAN with deterministic bounded pagination; groups by CONTRACT, ORDER_NO, PART_NO, WERKS and excludes RELEASE_NO/SEQUENCE_NO as identity keys.",
        "sap_bom_structure_evidence": "Check live MAST/STPO fields, then collect bounded single-level BOM assignment and item rows separately. Does not validate effectivity/alternative/phantom/production version or perform a multi-level explosion.",
        "sap_verify_reference_schema": "Check live SAP DDIC fields for bounded reference objects including MAST/STKO/STAS/STPO/MATDOC/MARD/RESB. Metadata only; errors and empty results remain UNVERIFIED.",
        "sap_material_document_evidence": "Query bounded SAPSR3.MATDOC@S4 evidence by material, plant and required posting-date range, including STOCK_QTY, RECORD_TYPE, QINSPST, reversal/cancellation links, batch, stock category, PO and order references. MDOC_CP requires special reconciliation; no automatic net-stock verdict.",
        "sap_quality_release_evidence": "Read bounded QALS inspection lots and QAVE usage decisions after live metadata verification. Returns raw codes; does not infer quality release or readiness from custom codes.",
        "sap_production_version_evidence": "Read production-order AFPO items and matching MKAL production-version rows through bounded, fixed-purpose SAP reads. Reports order version references and unresolved BOM validity/lot-size gates; read-only.",
        "sap_qm_code_text_evidence": "Read a specific SAP QM usage-decision catalog type 3 code text/status from QPCT after live DDIC verification. Does not infer custom follow-up-action behavior or stock eligibility.",
        "sap_dwh_material_readiness_metadata": "Discover verified columns for a fixed allowlist of SAP reporting objects through the supplementary DWH_PROD database link. Metadata only; no stock/readiness conclusions.",
        "sap_dwh_material_readiness_snapshot": "Read fixed SAP material master, plant planning and batch-stock fields from approved DWH_PROD views using exact material/plant/batch filters. Supplementary evidence only.",
        "sap_qm_selected_set_posting_evidence": "Read QAVE usage decision and matching QPAC/QPAM/TQ07 selected-set posting configuration for one inspection lot. Raw configuration evidence only; no stock posting.",
        "sap_qm_material_document_link_evidence": "Link one SAP inspection lot to material documents via QAMB, then read matching MATDOC rows. Read-only; no stock netting.",
        "sap_order_shortage_evidence_check": "Collect SAP RESB demand and bounded MARD stock evidence for one order/plant. Evidence checker only; not CO24/ATP and never concludes READY/SHORTAGE without missing gates.",
        "sap_bom_assignments": "Read bounded SAPSR3.MAST@S4 BOM assignment candidates by material and plant, optionally BOM usage. Does not expand components or verify validity/status/phantom/production-version semantics.",
        "sap_material_stock": "Read bounded raw SAPSR3.MARD@S4 stock-category rows for a material and plant, optionally storage location. Reference-derived columns and stock semantics are not presumed verified; no READY/SHORTAGE conclusion is made.",
        "sap_material_plant_stock_evidence": "Read exact MARC plant-level stock-in-transfer and planning fields for up to 20 material numbers. Raw fields only; no stock netting or readiness verdict.",
        "sap_material_special_stock_evidence": "Read bounded MSKU customer special stock and MSLB vendor special stock for exact materials and plant. Raw categories only; no stock netting or readiness verdict.",
        "sap_component_production_order_evidence": "Find exact-material SAP production-order item candidates through AFPO/AFKO/AUFK, with deterministic pagination and raw status fields only.",
        "sap_material_uom_evidence": "Read live MARA base UOM and MARM material-specific conversion ratios, optionally with global T006 unit definitions. Raw factors only; no conversion direction or readiness is inferred.",
        "sap_material_batch_stock_evidence": "Read bounded MCHB batch-level stock categories by material and plant. Raw stock evidence only; does not certify quality release, shelf-life or readiness.",
        "sap_material_procurement_evidence": "Read local MES PO schedule/confirmation projection; material match alone does not prove order allocation, delivery ETA or readiness.",
        "sap_component_supply_pipeline_evidence": "Read SAP RESB components through PRs, PR/PO account assignments, PO items, schedules and PO history using bounded joins and verified DDIC fields. Read-only; no readiness verdict.",
        "sap_pr_scope_diagnostic_evidence": "Read bounded procurement-range scope for a set of exact material/plant keys through the unified MES read-only query path. Does not certify readiness.",
        "sap_material_readiness_evidence": "Combine SAP production-order component demand and candidate procurement evidence only. SO/ORDER_NO and AUFNR are the same identifier after leading-zero normalization; TRACE.MV_PP_ORDER supplies GSTRP/GLTRP/GSTRS/GLTRS. MES material-issue, staging, fulfillment and MI sources are excluded; never claim READY/NOT_READY while demand, allocation, stock or GR/IQC is unverified.",
        "sap_order_material_staging_readiness": "Return MES line-staging evidence status; component-level readiness stays UNVERIFIED until an approved component-demand source is verified.",
        "oracle_mes_read_only_query": "Execute a bounded, read-only SELECT through the unified query path. Enforces guardrails: DDL-block (INSERT/UPDATE/DELETE/TRUNCATE denied), SELECT/WITH-only, valid-object check (SAPSR3@S4 allowlist; DUAL@S4 probes only), bind-variable enforcement, mandatory row-bound + timeout, and deterministic ordering for traceability queries. Returns page_limit, page_may_be_incomplete, and keyset pagination guidance. SAP queries require @S4 suffix; RAG objects are excluded until manually verified.",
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
        @server.tool(
            name="oracle_mes_read_only_query",
            description=(
                "Execute a bounded, read-only SELECT against Oracle MES or SAPSR3 through "
                "the unified query path. Enforces guardrails: DDL-block (INSERT/UPDATE/"
                "DELETE/TRUNCATE denied), SELECT/WITH-only, valid-object check, "
                "bind-variable enforcement, mandatory row-bound + timeout, and deterministic "
                "ordering for traceability queries. Augments results with source-policy notes. "
                "SAP queries require @S4 suffix; RAG objects are excluded until manually verified. "
                "SAPSR3 object queries may use explicit timeout_ms up to 1800000 (30 minutes) when justified; "
                "other queries remain capped at 60000 ms. Row pages must remain bounded. "
                "Returns page_limit, page_may_be_incomplete, and keyset pagination guidance for every result."
            ),
        )
        def oracle_mes_read_only_query_tool(
            sql: str,
            binds: dict[str, Any] | None = None,
            limit: int = 200,
            timeout_ms: int = DEFAULT_QUERY_TIMEOUT_MS,
        ) -> dict:
            """Read-only query through the unified MES MCP path."""
            # ── guardrails ────────────────────────────────────────────────────
            if not isinstance(sql, str) or not sql.strip():
                return {"status": "REJECTED", "error": "sql must be a non-empty string."}

            if isinstance(binds, bool):
                binds = None  # reject booleans as dicts

            # ── limit validation (1–500 standard; up to 1,000 when WHERE detected) ────
            _WHERE_CAP = 1000  # matches oracle_mes._rows ceiling
            if isinstance(limit, bool) or not isinstance(limit, int):
                return {
                    "status": "REJECTED",
                    "error": "limit must be an integer in [1, 500].",
                }

            # ── source masking (moved before limit check so WHERE can be detected) ──
            _sql = _sql_without_comments_and_literals(sql) if sql.strip() else ""
            has_where = _has_valid_where_clause(_sql) if _sql else False

            # ── timeout_ms validation ───────────────────────────────────────────
            try:
                validate_query_timeout_ms(sql, timeout_ms)
            except ValueError as exc:
                return {"status": "REJECTED", "error": str(exc)}

            effective_limit = limit
            upper = _WHERE_CAP if has_where else 500
            if limit < 1 or limit > upper:
                return {
                    "status": "REJECTED",
                    "error": f"limit must be an integer in [1, {upper}].",
                }

            # ── source validation ─────────────────────────────────────────────
            try:
                validated_sql = _validate_sap_source(_sql or sql, binds, SAP_OBJECTS)
            except ValueError as exc:
                return {"status": "REJECTED", "error": f"Source validation failed: {exc}"}

            # ── validate SQL through guardrails (masked) ────────────────
            if not validate_read_only_sql(_sql):
                return {
                    "status": "REJECTED",
                    "error": "SQL must be SELECT/WITH only",
                }

            # ── dispatch to the read-only connector ────────────────────────
            result = read_only_query(
                sql=sql,
                binds=binds if isinstance(binds, dict) else None,
                limit=effective_limit,
                timeout_ms=timeout_ms,
            )

            # Merge per-source policy and pagination metadata into the result.
            result["source_policy"] = (
                "All reads use unified MES MCP read-only query path. Empty/timeout/denied = "
                "NOT FOUND in scope; never proof of global absence.\n\n"
                "Source validated: SAP business-row allowlist confirmed. "
                "Mandatory @S4 suffix enforced."
            )
            result["page_limit"] = effective_limit
            rows = result.get("rows")
            count = result.get("count")
            count_is_authoritative = isinstance(count, int) and not isinstance(count, bool)
            if not count_is_authoritative:
                count = len(rows) if isinstance(rows, list) else None

            query_unverified = (
                bool(result.get("error"))
                or result.get("result_status") in {"UNVERIFIED", "ERROR"}
                or result.get("status") in {"UNVERIFIED", "ERROR", "REJECTED"}
            )
            page_may_be_incomplete = (
                query_unverified
                or not count_is_authoritative
                or count is None
                or count >= effective_limit
                or bool(result.get("truncated"))
            )
            result["page_may_be_incomplete"] = page_may_be_incomplete
            result["page_exhausted"] = not page_may_be_incomplete
            # One response cannot certify completion of a multi-page research scope.
            # Cursor keys and stable ordering are query-specific and remain caller-managed.
            result["scope_complete"] = False
            result["pagination_mode"] = "caller_managed_keyset"
            result["keyset_pagination_guidance"] = (
                f"Current page_limit={effective_limit}; returned {count if count is not None else 'an unknown number of'} row(s). "
                "This tool does not infer cursor columns or automatically continue. If page_may_be_incomplete=true, "
                "continue with the same scope and filters, deterministic ORDER BY, and a strict keyset predicate "
                "over verified unique stable key columns; capture the cursor from the last returned row. "
                "Query errors, UNVERIFIED status, missing counts, or explicit truncation never establish exhaustion. "
                "A short page establishes exhaustion only for this exact query execution, not for the full research scope; "
                "scope_complete remains false until the caller reconciles all pages and checkpoints."
            )

            return result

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

        @server.tool(name="sap_material_readiness_order_discovery", description="Discover bounded production-order candidates from TRACE.V_PRODUCTION_PLAN through the unified MES read-only path. Groups by CONTRACT, ORDER_NO, PART_NO and WERKS; excludes RELEASE_NO/SEQUENCE_NO as identity keys. Empty/error/limit-reached results do not prove exhaustive discovery.")
        def sap_material_readiness_order_discovery_tool(
            order_prefix: str = "102%",
            limit: int = 100,
            explicit_orders: list[str] | None = None,
            page_offset: int = 0,
        ) -> dict:
            return material_readiness_order_discovery(order_prefix, limit, explicit_orders, page_offset)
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

        @server.tool(name="sap_material_document_evidence", description="Read bounded MATDOC rows filtered by material, plant and mandatory posting-date range, including STOCK_QTY, RECORD_TYPE, QINSPST and reversal/cancellation fields. Supports deterministic keyset pagination. MDOC_CP rows require careful reconciliation; no net eligible-stock verdict.")
        def sap_material_document_evidence_tool(
            material_no: str,
            plant: str,
            posting_date_from: str,
            posting_date_to: str,
            limit: int = 100,
            after_cursor: dict[str, str] | None = None,
        ) -> dict:
            return material_document_evidence(
                material_no=material_no, plant=plant,
                posting_date_from=posting_date_from,
                posting_date_to=posting_date_to, limit=limit, after_cursor=after_cursor,
            )

        @server.tool(name="sap_production_version_evidence", description="Read AFPO order-item production-version references and matching MKAL rows through the unified MES read-only query path. Does not independently certify BOM effectivity or readiness.")
        def sap_production_version_evidence_tool(order_no: str, plant: str, limit: int = 50) -> dict:
            return production_version_evidence(order_no=order_no, plant=plant, limit=limit)

        @server.tool(name="sap_qm_material_document_link_evidence", description="Link one inspection lot to material documents through QAMB and read exact MATDOC document items. Read-only; does not net stock.")
        def sap_qm_material_document_link_evidence_tool(inspection_lot: str, limit: int = 30) -> dict:
            return qm_material_document_link_evidence(inspection_lot=inspection_lot, limit=limit)

        @server.tool(name="sap_qm_selected_set_posting_evidence", description="Read one inspection lot's QAVE decision and matching selected-set posting configuration. Read-only; never posts stock.")
        def sap_qm_selected_set_posting_evidence_tool(inspection_lot: str, limit: int = 20) -> dict:
            return qm_selected_set_posting_evidence(inspection_lot=inspection_lot, limit=limit)

        @server.tool(name="sap_dwh_material_readiness_snapshot", description="Read material master, material-plant planning and batch stock from fixed SAP reporting views through DWH_PROD using exact keys; supplementary evidence only.")
        def sap_dwh_material_readiness_snapshot_tool(material_no: str, plant: str, batch: str | None = None, limit: int = 50) -> dict:
            return dwh_material_readiness_snapshot(material_no=material_no, plant=plant, batch=batch, limit=limit)

        @server.tool(name="sap_dwh_material_readiness_metadata", description="Discover columns for fixed SAP reporting objects through DWH_PROD after a bounded link probe. Metadata only; no stock/readiness conclusions.")
        def sap_dwh_material_readiness_metadata_tool(limit: int = 200) -> dict:
            return dwh_material_readiness_metadata_evidence(limit=limit)

        @server.tool(name="sap_qm_code_text_evidence", description="Read a specific catalog type 3 SAP QM usage-decision code text/status from QPCT through the unified MES read-only path. Does not infer follow-up-action behavior or stock eligibility.")
        def sap_qm_code_text_evidence_tool(code_group: str, code: str, language: str = "E", limit: int = 20) -> dict:
            return qm_code_text_evidence(code_group=code_group, code=code, language=language, limit=limit)

        @server.tool(name="sap_quality_release_evidence", description="Read bounded QALS inspection lots and QAVE usage decisions after live metadata verification. Returns raw decision codes; does not certify quality release or readiness.")
        def sap_quality_release_evidence_tool(
            material_no: str,
            plant: str,
            po_number: str | None = None,
            batch: str | None = None,
            limit: int = 100,
        ) -> dict:
            return quality_release_evidence(material_no, plant, po_number, batch, limit)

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

        @server.tool(name="sap_material_plant_stock_evidence", description="Read raw SAP MARC plant-level stock-in-transfer and planning fields for exact material numbers. Read-only; no stock netting or readiness verdict.")
        def sap_material_plant_stock_evidence_tool(material_nos: list[str], plant: str, limit: int = 1) -> dict:
            return material_plant_stock_evidence(material_nos=material_nos, plant=plant, limit=limit)

        @server.tool(name="sap_material_special_stock_evidence", description="Read raw SAP MSKU customer special stock and MSLB vendor special stock for exact material numbers and plant. Read-only; no stock netting or readiness verdict.")
        def sap_material_special_stock_evidence_tool(material_nos: list[str], plant: str, limit: int = 20) -> dict:
            return material_special_stock_evidence(material_nos=material_nos, plant=plant, limit=limit)

        @server.tool(name="sap_component_production_order_evidence", description="Find exact-material SAP production-order item candidates through AFPO/AFKO/AUFK with deterministic pagination. Raw phase/deletion fields only; no readiness verdict.")
        def sap_component_production_order_evidence_tool(material_nos: list[str], plant: str, page_size: int = 50, page_offset: int = 0) -> dict:
            return component_production_order_evidence(material_nos=material_nos, plant=plant, page_size=page_size, page_offset=page_offset)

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

        @server.tool(name="sap_material_uom_evidence", description="Read live MARA base UOM and MARM material-specific conversion ratios, optionally with global T006 unit definitions. Raw factors only; no conversion direction or readiness is inferred.")
        def sap_material_uom_evidence_tool(material_no: str, limit: int = 100, units: list[str] | None = None) -> dict:
            return material_uom_evidence(material_no, limit, units)

        @server.tool(name="sap_material_batch_stock_evidence", description="Read bounded MCHB batch-level stock categories by material and plant. Raw stock evidence only; does not certify quality release, shelf-life or readiness.")
        def sap_material_batch_stock_evidence_tool(material_no: str, plant: str, storage_location: str | None = None, batch: str | None = None, limit: int = 100) -> dict:
            return material_batch_stock_evidence(material_no, plant, storage_location, batch, limit)

        @server.tool(name="sap_component_supply_pipeline_evidence", description="Read SAP PR/PO/account-assignment/schedule/history evidence for one production order's component materials through the unified read-only query path. No stock netting or readiness verdict.")
        def sap_component_supply_pipeline_evidence_tool(order_no: str, plant: str | None = None, limit: int = 100) -> dict:
            return component_supply_pipeline_evidence(order_no=order_no, plant=plant, limit=limit)

        @server.tool(name="sap_pr_scope_diagnostic_evidence", description="Read bounded procurement-range scope for a set of exact material/plant keys through the unified MES read-only query path. Does not certify readiness.")
        def sap_pr_scope_diagnostic_evidence_tool(
            exact_keys: list[dict[str, Any]],
            plant: str,
            date_from: str = "20261001",
        ) -> dict:
            return sap_pr_scope_diagnostic_evidence(exact_keys=exact_keys, plant=plant, date_from=date_from)

        @server.tool(name="sap_material_procurement_evidence", description="Read local PO projection; does not prove order allocation or ETD/ETA.")
        def sap_material_procurement_evidence_tool(material_no: str, plant: str = "6730", limit: int = 100) -> dict: return material_procurement_evidence(material_no, plant, limit)
        @server.tool(name="sap_material_readiness_evidence", description="Normalize MES ORDER_NO/SO to the same SAP AUFNR; read date milestones from TRACE.MV_PP_ORDER. Return SAP component demand and candidate procurement evidence only. Readiness remains UNVERIFIED without allocation, eligible stock, GR/reversals, QM usage decision, UOM and need-date proof; excluded MES issue/staging/fulfillment/MI sources are not used.")
        def sap_material_readiness_evidence_tool(order_no: str, plant: str | None = None, limit: int = 200) -> dict: return material_readiness_evidence(order_no, plant, limit)
        @server.tool(name="sap_order_material_staging_readiness", description="Return MES line-staging evidence status; remains UNVERIFIED until approved component demand is verified. Does not query prohibited legacy objects.")
        def sap_order_material_staging_readiness_tool(order_no: str, limit: int = 300) -> dict: return order_material_staging_readiness(order_no, limit)

    return ToolBundle(name="sap", description="Read-only SAP S/4 and local MES procurement evidence tools.", tools=descriptors, register=register)
