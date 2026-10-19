from __future__ import annotations

import datetime
import re
from typing import Any

# Explicitly approved SAP objects only. Add objects after validating purpose and access.
# Explicitly approved SAP business-query objects. This list controls row-level
# SELECT access; only add after project-specific verification and approval.
SAP_OBJECTS = frozenset({
    "AUFK", "AFKO", "AFPO", "RESB", "EBAN", "EKKO", "EKPO", "EKET", "EKES",
    "EKBE", "LIKP", "LIPS", "QALS", "QAVE", "MATDOC",
    "MARA", "MARC", "MARD", "MCHB", "MBEW", "MSKU", "MSLB",
    "ZFW_SO_REL_DATE", "ZFWVN_PO_SCHED", "ZFWVN_PO_CONF",
    "ZFWVN_PP_WT_PSA3", "ZFWVN_PP_WT_PSA4",
})

# Objects named by the supplied SAP S/4HANA table/field reference. They are
# enabled for bounded metadata discovery only; their live existence, columns,
# compatibility-view behavior and business-row access are not thereby verified.
SAP_REFERENCE_OBJECTS = frozenset({
    "VBAK", "VBAP", "VBEP", "VBFA", "PRCD_ELEMENTS", "PLAF", "ACDOCA",
    "MAST", "STKO", "STAS", "STPO",
})
# S/4 material-document predecessors are discoverable as metadata only; MATDOC
# remains the preferred S/4 source until the live system proves otherwise.
SAP_COMPATIBILITY_OBJECTS = frozenset({"MKPF", "MSEG"})
SAP_METADATA_OBJECTS = SAP_OBJECTS | SAP_REFERENCE_OBJECTS | SAP_COMPATIBILITY_OBJECTS

# Local OEE/TRACE projections whose lineage/columns were inspected in RAG evidence.
# These are not direct SAP HANA tables and must be labeled as replicated/local data.
LOCAL_EVIDENCE_OBJECTS = frozenset({
    "TRACE.MV_PURCHASE_ORDERS",
})

def _identifier(value: str) -> str:
    """Validate an identifier against the explicit helper/business allowlist."""
    name = value.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", name):
        raise ValueError("Invalid SAP object identifier")
    if name not in SAP_OBJECTS:
        raise ValueError("SAP object is not in the approved allowlist")
    return name


def _query_identifier(value: str) -> str:
    """Validate a reference-driven live-query candidate without allowlist gating."""
    name = value.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", name):
        raise ValueError("Invalid SAP object identifier")
    if "IFS" in name:
        raise ValueError("IFS-named SAP objects are excluded by Admin Rule 99-ifs-exclusion")
    return name

def _metadata_identifier(value: str) -> str:
    """Validate a SAP object name for dictionary-only metadata discovery."""
    name = value.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", name):
        raise ValueError("Invalid SAP object identifier")
    if name not in SAP_METADATA_OBJECTS:
        raise ValueError("SAP object is not in the approved metadata-discovery set")
    return name


def _rows(
    sql: str,
    binds: dict[str, Any] | None = None,
    limit: int = 100,
    timeout_ms: int = 15000,
) -> list[dict[str, Any]]:
    """Execute local MES projection reads through the unified MES query path."""
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    effective_timeout_ms = min(max(int(timeout_ms), 5000), 60000)
    from .oracle_mes import read_only_query

    result = read_only_query(
        sql=sql,
        binds=binds or {},
        limit=limit,
        timeout_ms=effective_timeout_ms,
    )
    if result.get("error") or result.get("result_status") == "UNVERIFIED":
        raise RuntimeError(str(result.get("error", "MES query returned UNVERIFIED status"))[:500])
    rows = result.get("rows", [])
    if not isinstance(rows, list):
        raise RuntimeError("Unified MES query returned an invalid rows payload")
    return rows


# Query helpers ---------------------------------------------------------------

def _sap_rows(
    sql: str,
    binds: dict[str, Any] | None = None,
    limit: int = 100,
    timeout_ms: int = 60000,
) -> list[dict[str, Any]]:
    """Execute SAP metadata/business SELECTs through the unified MES query path.

    Reuses ``oracle_mes.read_only_query`` and its shared Oracle pool, timeout
    handling, cache, and read-only validation; no separate SAP pool is opened.
    """
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    effective_timeout_ms = min(max(int(timeout_ms), 5000), 60000)
    from .oracle_mes import read_only_query

    result = read_only_query(
        sql=sql,
        binds=binds or {},
        limit=limit,
        timeout_ms=effective_timeout_ms,
    )
    if result.get("error") or result.get("result_status") == "UNVERIFIED":
        raise RuntimeError(str(result.get("error", "SAP query returned UNVERIFIED status"))[:500])
    rows = result.get("rows", [])
    if not isinstance(rows, list):
        raise RuntimeError("Unified MES query returned an invalid rows payload")
    return rows


def query_sap_link(
    object_name: str,
    sql_select: str,
    limit: int = 200,
    timeout_ms: int = 60000,
    binds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a bounded read-only SELECT through the S4 DB link for a named SAP object.

    The repository allowlist is advisory, not proof of live schema presence.
    The query must still reference exactly SAPSR3.<object_name>@S4 and pass
    shared read-only validation. Results are capped at 1-500 rows per request.
    """
    name = _query_identifier(object_name)  # syntax/safety check; live existence remains unverified
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")

    # Validate one read-only SELECT. Comments/literals are masked so a word such
    # as 'UPDATE' in a text value does not trigger a false positive.
    statement = sql_select.strip()
    if statement.endswith(";"):
        statement = statement[:-1].rstrip()
    if not statement or not re.match(r"^SELECT\b", statement, re.IGNORECASE):
        raise ValueError("Only SELECT queries are allowed through the SAP S4 link.")
    inspected = re.sub(r"--[^\n]*|/\*.*?\*/|'(?:''|[^'])*'", " ", statement, flags=re.DOTALL).upper()
    if ";" in inspected:
        raise ValueError("Multiple SQL statements are not allowed")
    blocked_keywords = {"INSERT", "UPDATE", "DELETE", "MERGE", "DROP", "ALTER",
                        "CREATE", "TRUNCATE", "GRANT", "REVOKE", "EXECUTE", "COMMIT", "ROLLBACK", "BEGIN", "CALL"}
    tokens = re.findall(r"[A-Z_]+", inspected)
    for tok in tokens:
        if tok in blocked_keywords:
            raise ValueError(f"Blocked SQL keyword detected: {tok}")
    if re.search(r"\bFOR\s+UPDATE\b|\bDBMS_SQL\s*\.|\bEXECUTE\s+IMMEDIATE\b", inspected):
        raise ValueError("Locking or dynamic SQL constructs are not allowed")

    # Only the requested allowlisted object or approved remote dictionary views
    # may be referenced. This prevents object_name from being used as a misleading
    # label for a query against a different remote object.
    source_refs = re.findall(
        r"\b(?:FROM|JOIN)\s+((?:[A-Z][A-Z0-9_$#]*\.)?[A-Z][A-Z0-9_$#]*)"
        r"\s*@\s*\"?([A-Z][A-Z0-9_$#]*)\"?",
        inspected,
    )
    if not source_refs:
        raise ValueError("SAP query must reference an approved remote object through @S4")
    metadata_sources = {"ALL_TAB_COLUMNS", "ALL_COL_COMMENTS", "ALL_OBJECTS"}
    sap_ddic_metadata_sources = {"DD03L", "DD02L", "DD02T", "DD03T"}
    for source_ref, link_name in source_refs:
        source_name = source_ref.split(".")[-1]
        if link_name != "S4":
            raise ValueError("SAP query sources must use the approved @S4 database link")
        if source_name in sap_ddic_metadata_sources:
            if source_ref != f"SAPSR3.{source_name}":
                raise ValueError("SAP DDIC metadata sources must be schema-qualified as SAPSR3.<dictionary_table>")
            if not re.search(r"\b(?:[A-Z][A-Z0-9_$#]*\.)?TABNAME\s*=\s*:[A-Z][A-Z0-9_]*\b", inspected, re.IGNORECASE):
                raise ValueError("SAP DDIC metadata queries require a bound TABNAME filter")
        if source_name in metadata_sources or source_name in sap_ddic_metadata_sources:
            continue
        if source_ref != f"SAPSR3.{name}":
            raise ValueError(
                f"Query source '{source_ref}' does not match allowlisted object; "
                f"must be schema-qualified as SAPSR3.{name}"
            )

    timeout_ms = max(timeout_ms, 5000)
    # Wrap the caller's SELECT instead of appending WHERE, which breaks queries
    # that already contain a WHERE clause or ORDER BY.
    sql = f"SELECT * FROM ({statement}) SAP_QUERY_PAGE WHERE ROWNUM <= :b_limit"
    query_binds = dict(binds or {})
    if "b_limit" in query_binds:
        raise ValueError("The bind name 'b_limit' is reserved for the enforced result limit")
    query_binds["b_limit"] = limit

    try:
        rows = _sap_rows(sql, query_binds, limit=limit, timeout_ms=timeout_ms)
        cols = [key.lower() for key in rows[0].keys()] if rows else []
        normalized_rows = [{str(key).lower(): value for key, value in row.items()} for row in rows]
        return {
            "object": name,
            "database_link": "S4",
            "schema": "SAPSR3",
            "query": statement,
            "limit": limit,
            "rows_returned": len(normalized_rows),
            "columns": cols,
            "mode": "read_only",
            "rows": normalized_rows,
        }
    except Exception as exc:
        return {
            "object": name,
            "database_link": "S4",
            "schema": "SAPSR3",
            "query": statement,
            "limit": limit,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:500],
            "mode": "read_only",
        }



def sap_link_health() -> dict[str, Any]:
    """Check SAP Oracle DB link S4 with the requested minimal read-only query."""
    import time
    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    # A unique bind prevents a cached prior probe from being mistaken for live health.
    probe_nonce = time.monotonic_ns()
    query = "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
    started = time.perf_counter()
    try:
        rows = _sap_rows(query, {"probe_nonce": probe_nonce}, limit=1, timeout_ms=30000)
        return {
            "status": "HEALTHY" if rows else "UNVERIFIED",
            "reachable": bool(rows),
            "link": "S4",
            "query": query,
            "checked_at": checked_at,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "result": rows[0] if rows else None,
            "mode": "read_only",
            "note": "Status applies only to this live probe; a failed/empty probe does not prove permanent outage.",
        }
    except Exception as exc:
        return {
            "status": "UNVERIFIED",
            "reachable": False,
            "link": "S4",
            "query": query,
            "checked_at": checked_at,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:500],
            "mode": "read_only",
            "note": "Probe failed; do not infer permanent outage or object absence.",
        }


def connection_status() -> dict[str, Any]:
    import time
    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    probe_nonce = time.monotonic_ns()
    query = "SELECT 1 AS REACHABLE FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
    try:
        rows = _sap_rows(query, {"probe_nonce": probe_nonce}, limit=1, timeout_ms=30000)
        return {
            "status": "HEALTHY" if rows else "UNVERIFIED",
            "reachable": bool(rows),
            "link": "S4",
            "schema": "SAPSR3",
            "mode": "read_only",
            "query": query,
            "checked_at": checked_at,
            "note": "This is a query-scoped connectivity result, not a permanent health guarantee.",
        }
    except Exception as exc:
        return {
            "status": "UNVERIFIED",
            "reachable": False,
            "link": "S4",
            "schema": "SAPSR3",
            "mode": "read_only",
            "query": query,
            "checked_at": checked_at,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:500],
            "note": "Probe failed; do not infer permanent outage or object absence.",
        }

def sample_sap_row(
    object_name: str,
    timeout_ms: int = 60000,
) -> dict[str, Any]:
    """Return at most one sample row from SAPSR3.<object>@S4 via unified MES MCP.

    This is a row-sample probe, not dictionary metadata.
    """
    name = _query_identifier(object_name)
    sql = f"SELECT * FROM SAPSR3.{name}@S4 WHERE ROWNUM <= 1"
    result = query_sap_link(name, sql, limit=1, timeout_ms=timeout_ms)
    rows = result.get("rows", [])
    return {
        "object": name,
        "sql": sql,
        "rows": rows,
        "rows_returned": result.get("rows_returned", len(rows)),
        "status": "VERIFIED_ROW" if rows else "NO_ROW_RETURNED",
        "note": "A zero-row sample does not prove the SAP object is absent.",
    }


def object_columns(
    object_name: str,
    timeout_ms: int = 60000,
    after_column_id: int = 0,
    page_size: int = 250,
    metadata_source: str = "ddic",
) -> list[dict[str, Any]]:
    """Read a bounded metadata page through @S4; metadata never grants row-query access.

    ``ddic`` returns SAP field/table descriptions and DDIC technical types.
    ``catalog`` returns Oracle's exposed ALL_TAB_COLUMNS technical metadata.
    The HANA SYS.TABLE_COLUMNS dialect is intentionally not used by this Oracle
    DB-link connector.
    """
    name = _metadata_identifier(object_name)
    if isinstance(after_column_id, bool) or not isinstance(after_column_id, int) or after_column_id < 0:
        raise ValueError("after_column_id must be a non-negative integer")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= 300:
        raise ValueError("page_size must be between 1 and 300")
    source = metadata_source.strip().lower()
    if source not in {"ddic", "catalog"}:
        raise ValueError("metadata_source must be 'ddic' or 'catalog'")
    if source == "catalog":
        return _sap_rows("""SELECT *
                          FROM ALL_TAB_COLUMNS@S4
                          WHERE OWNER = 'SAPSR3' AND TABLE_NAME = :name
                            AND COLUMN_ID > :after_column_id
                          ORDER BY COLUMN_ID""",
                         {"name": name, "after_column_id": after_column_id},
                         limit=page_size, timeout_ms=timeout_ms)

    # Restrict all joins to the same active dictionary version and English text.
    # The target table name remains a bind value; identifiers are not interpolated.
    return _sap_rows("""SELECT f.TABNAME AS TABLE_NAME,
                             t.DDTEXT AS TABLE_DESCRIPTION,
                             f.FIELDNAME AS COLUMN_NAME,
                             f.POSITION AS COLUMN_ID,
                             f.KEYFLAG AS IS_KEY,
                             f.DATATYPE AS DATA_TYPE,
                             f.LENG AS DATA_LENGTH,
                             CAST(NULL AS NUMBER) AS DATA_PRECISION,
                             CAST(NULL AS NUMBER) AS DATA_SCALE,
                             CAST(NULL AS VARCHAR2(1)) AS NULLABLE,
                             ft.DDTEXT AS COLUMN_DESCRIPTION
                      FROM SAPSR3.DD03L@S4 f
                      JOIN SAPSR3.DD02L@S4 d
                        ON d.TABNAME = f.TABNAME
                       AND d.AS4LOCAL = 'A'
                       AND d.AS4VERS = f.AS4VERS
                      LEFT JOIN SAPSR3.DD02T@S4 t
                        ON t.TABNAME = f.TABNAME
                       AND t.DDLANGUAGE = 'E'
                       AND t.AS4LOCAL = 'A'
                       AND t.AS4VERS = f.AS4VERS
                      LEFT JOIN SAPSR3.DD03T@S4 ft
                        ON ft.TABNAME = f.TABNAME
                       AND ft.FIELDNAME = f.FIELDNAME
                       AND ft.DDLANGUAGE = 'E'
                       AND ft.AS4LOCAL = 'A'
                       AND ft.AS4VERS = f.AS4VERS
                      WHERE f.TABNAME = :name
                        AND f.AS4LOCAL = 'A'
                        AND f.POSITION > :after_column_id
                      ORDER BY f.POSITION""",
                     {"name": name, "after_column_id": after_column_id},
                     limit=page_size, timeout_ms=timeout_ms)

def custom_po_source_metadata(timeout_ms: int = 60000) -> dict[str, Any]:
    """Inspect dictionary columns/comments for the two custom PO source objects through S4."""
    timeout_ms = min(max(int(timeout_ms), 5000), 60000)
    objects = ("ZFWVN_PO_SCHED", "ZFWVN_PO_CONF")
    results: dict[str, Any] = {}
    for name in objects:
        safe_name = _identifier(name)
        try:
            columns = _sap_rows("""SELECT *
                               FROM ALL_TAB_COLUMNS@S4
                               WHERE OWNER = 'SAPSR3' AND TABLE_NAME = :name
                               ORDER BY COLUMN_ID""",
                            {"name": safe_name}, limit=300, timeout_ms=timeout_ms)
            comments: list[dict[str, Any]] = []
            try:
                comments = _sap_rows("""SELECT *
                                      FROM ALL_COL_COMMENTS@S4
                                      WHERE OWNER = 'SAPSR3' AND TABLE_NAME = :name
                                      ORDER BY COLUMN_NAME""",
                                     {"name": safe_name}, limit=300, timeout_ms=timeout_ms)
            except Exception:
                comments = []
            results[safe_name] = {
                "status": "metadata_returned" if columns else "no_rows_returned",
                "columns": columns,
                "comments": comments,
                "evidence": "SELECT * from ALL_TAB_COLUMNS@S4 and separately ALL_COL_COMMENTS@S4",
                "note": "No rows is inconclusive when remote dictionary visibility is restricted."
            }
        except Exception as exc:
            results[safe_name] = {
                "status": "lookup_error", "error_type": type(exc).__name__,
                "error": str(exc)[:500],
                "evidence": "Remote metadata lookup did not complete; object absence cannot be inferred."
            }
    return {"owner": "SAPSR3", "database_link": "S4", "timeout_ms": timeout_ms,
            "objects": results,
            "source_ddl": "TRACE.V_PURCHASE_ORDERS references both objects with UNION ALL",
            "verification_boundary": "Source DDL is verified; live remote columns/comments are reported only when returned."}


def object_inventory(names: list[str] | None = None, timeout_ms: int = 60000) -> dict[str, Any]:
    """Inspect allowlisted objects individually so one slow remote lookup cannot fail a batch."""
    timeout_ms = min(max(int(timeout_ms), 5000), 60000)
    default_inventory = (
        "VBAK", "VBAP", "VBEP", "VBFA", "PLAF", "AUFK", "AFKO", "AFPO", "RESB", "MATDOC"
    )
    selected = [_metadata_identifier(x) for x in (default_inventory if names is None else names)]
    if not selected:
        raise ValueError("At least one SAP object is required")
    if len(selected) > 10:
        raise ValueError("Request at most 10 objects per call")
    results: list[dict[str, Any]] = []
    for name in selected:
        try:
            rows = _sap_rows("""SELECT OWNER, OBJECT_NAME, OBJECT_TYPE
                   FROM ALL_OBJECTS@S4
                   WHERE OWNER = 'SAPSR3' AND OBJECT_NAME = :name
                   AND ROWNUM = 1""", {"name": name}, limit=1, timeout_ms=timeout_ms)
            results.append({"object_name": name, "status": "visible" if rows else "not_returned",
                "object": rows[0] if rows else None, "evidence": "ALL_OBJECTS@S4 lookup completed", "timeout_ms": timeout_ms})
        except Exception as exc:
            results.append({"object_name": name, "status": "error", "error_type": type(exc).__name__,
                "evidence": "Lookup did not complete; absence cannot be inferred"})
    return {"owner": "SAPSR3", "database_link": "S4", "requested": len(selected), "results": results,
        "summary": {"visible": sum(x["status"] == "visible" for x in results),
                    "not_returned": sum(x["status"] == "not_returned" for x in results),
                    "errors": sum(x["status"] == "error" for x in results)},
        "note": "not_returned is inconclusive; remote dictionary visibility may be restricted."}

def _normalize_aufnr(order_no: str) -> str | None:
    """Normalize a numeric MES ORDER_NO/SO to SAP AUFNR's 12-character form.

    MES ORDER_NO and SAP AUFNR identify the same production order. Only leading
    zero padding is normalized; non-numeric, blank, all-zero, or overlength input
    is rejected instead of guessed or resolved through a separate bridge.
    """
    value = str(order_no or "").strip()
    if not value or not value.isdigit() or len(value) > 12:
        return None
    significant = value.lstrip("0")
    if not significant:
        return None
    return significant.zfill(12)


def order_component_requirements(
    order_no: str, limit: int = 200
) -> dict[str, Any]:
    """Return SAP RESB component demand using canonical SO/AUFNR identity.

    MES ORDER_NO/SO and SAP AUFNR are the same production-order identifier; the
    SAP representation is normalized to 12 digits. TRACE.SAP_SHOP_ORDERS is not
    required for identity. Production-order date milestones are independently
    read from TRACE.MV_PP_ORDER (GSTRP, GLTRP, GSTRS, GLTRS). All reads use the
    unified MES read-only query path; demand and date evidence remain separate.
    """
    if order_no is None or not str(order_no).strip() or len(str(order_no).strip()) > 40:
        raise ValueError("order_no must be a non-empty MES SO identifier")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")

    order_no = str(order_no).strip()
    aufnr = _normalize_aufnr(order_no)
    base = {
        "order_no": order_no,
        "so_no": order_no,
        "order_no_semantics": "MES ORDER_NO/SO and SAP AUFNR are the same production order; leading-zero formatting is normalized",
        "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR" if aufnr else "UNVERIFIED_IDENTIFIER_FORMAT",
        "normalized_aufnr": aufnr,
        "sap_aufnr": aufnr,
        "sap_aufnrs": [aufnr] if aufnr else [],
        "mapped_production_order_count": 1 if aufnr else 0,
        "bridge_source": None,
        "bridge_rows": [],
        "bridge_truncated_or_limited": False,
        "bridge_partial_evidence": False,
        "bridge_page": None,
    }
    if not aufnr:
        return {
            **base,
            "source": None,
            "candidate_source": "SAPSR3.RESB@S4",
            "candidate_source_status": "UNVERIFIED_IDENTIFIER_FORMAT",
            "rows": [],
            "returned": 0,
            "truncated_or_limited": False,
            "evidence_status": "UNVERIFIED_IDENTIFIER_FORMAT",
            "production_order_dates": {
                "source": "TRACE.MV_PP_ORDER",
                "status": "NOT_QUERIED_INVALID_IDENTIFIER",
                "fields": ["GSTRP", "GLTRP", "GSTRS", "GLTRS"],
            },
            "reason": "The order identifier cannot safely be normalized to a numeric 12-character SAP AUFNR; no bridge fallback was attempted.",
        }

    # Dates are authoritative only when the exact normalized AUFNR is present
    # in the confirmed local projection. A date lookup gap does not block the
    # independent SAP RESB demand query.
    date_evidence: dict[str, Any] = {
        "source": "TRACE.MV_PP_ORDER",
        "status": "UNVERIFIED_NOT_QUERIED",
        "aufnr": aufnr,
        "fields": ["GSTRP", "GLTRP", "GSTRS", "GLTRS"],
        "basic_start_date": None,
        "basic_finish_date": None,
        "scheduled_start_date": None,
        "scheduled_finish_date": None,
    }
    try:
        date_rows = _rows(
            """SELECT AUFNR, OBJNR, GSTRP, GLTRP, GSTRS, GLTRS
               FROM TRACE.MV_PP_ORDER
               WHERE AUFNR = :aufnr AND ROWNUM <= :row_limit""",
            {"aufnr": aufnr, "row_limit": 2}, limit=2, timeout_ms=15000,
        )
        if len(date_rows) == 1:
            date_row = date_rows[0]
            date_evidence.update({
                "status": "VERIFIED",
                "basic_start_date": date_row.get("GSTRP"),
                "basic_finish_date": date_row.get("GLTRP"),
                "scheduled_start_date": date_row.get("GSTRS"),
                "scheduled_finish_date": date_row.get("GLTRS"),
                "objnr": date_row.get("OBJNR"),
            })
        elif len(date_rows) > 1:
            date_evidence["status"] = "UNVERIFIED_AMBIGUOUS_ROWS"
        else:
            date_evidence["status"] = "UNVERIFIED_NO_MV_PP_ORDER_ROW"
    except Exception as exc:
        date_evidence.update({
            "status": "UNVERIFIED_QUERY_ERROR",
            "error_type": type(exc).__name__,
        })

    binds: dict[str, Any] = {"mandt": "500", "aufnr_0": aufnr}
    sql = """SELECT MANDT, AUFNR, RSNUM, RSPOS, MATNR,
                      LTRIM(MATNR, '0') AS COMP_PART_NO,
                      WERKS AS PLANT, BDTER AS NEED_DATE,
                      BDMNG AS REQUIRED_QTY, ENMNG AS WITHDRAWN_QTY,
                      GREATEST(NVL(BDMNG, 0) - NVL(ENMNG, 0), 0) AS OPEN_QTY,
                      MEINS AS UOM, XLOEK AS DELETION_FLAG,
                      KZEAR AS FINAL_ISSUE_FLAG
               FROM SAPSR3.RESB@S4
               WHERE MANDT = :mandt AND AUFNR = :aufnr_0
               ORDER BY AUFNR, BDTER, MATNR, RSNUM, RSPOS"""
    rows = _sap_rows(sql, binds, limit=limit, timeout_ms=30000)
    active = [row for row in rows if str(row.get("DELETION_FLAG") or "").strip() == ""]
    summaries: dict[tuple[str, str, str], dict[str, Any]] = {}
    totals_by_uom: dict[str, dict[str, float]] = {}
    for row in active:
        material = str(row.get("COMP_PART_NO") or "").strip()
        row_plant = str(row.get("PLANT") or "").strip()
        uom = str(row.get("UOM") or "UNSPECIFIED").strip() or "UNSPECIFIED"
        key = (material, row_plant, uom)
        item = summaries.setdefault(key, {
            "component_material": material, "plant": row_plant, "uom": uom,
            "reservation_rows": 0, "production_orders": [],
            "required_qty": 0.0, "withdrawn_qty": 0.0, "open_qty": 0.0,
            "quantity_rows_complete": True,
        })
        item["reservation_rows"] += 1
        row_aufnr = str(row.get("AUFNR") or aufnr).strip()
        if row_aufnr and row_aufnr not in item["production_orders"]:
            item["production_orders"].append(row_aufnr)
        bucket = totals_by_uom.setdefault(uom, {"required_qty": 0.0, "withdrawn_qty": 0.0, "open_qty": 0.0})
        for field, total_field in (("REQUIRED_QTY", "required_qty"), ("WITHDRAWN_QTY", "withdrawn_qty"), ("OPEN_QTY", "open_qty")):
            try:
                value = float(row.get(field) or 0)
            except (TypeError, ValueError):
                item["quantity_rows_complete"] = False
                continue
            item[total_field] += value
            bucket[total_field] += value
    component_summary = sorted(summaries.values(), key=lambda item: (item["component_material"], item["plant"], item["uom"]))
    for item in component_summary:
        item["production_orders"].sort()
    return {
        **base,
        "source": "SAPSR3.RESB@S4",
        "candidate_source": "SAPSR3.RESB@S4",
        "candidate_source_status": "VERIFIED",
        "production_order_dates": date_evidence,
        "rows": active,
        "raw_rows_returned": len(rows),
        "returned": len(active),
        "truncated_or_limited": len(rows) == limit,
        "evidence_status": "VERIFIED_LIVE_RESB_ROWS" if rows else "VERIFIED_QUERY_NO_ROWS",
        "component_demand_summary": component_summary,
        "demand_totals_by_uom": [{"uom": uom, **totals_by_uom[uom]} for uom in sorted(totals_by_uom)],
        "quantity_semantics": "One production order is queried directly by normalized AUFNR. BDMNG=required; ENMNG=withdrawn; OPEN_QTY=max(BDMNG-ENMNG,0). Never sum unlike UOMs.",
        "excluded_rows": len(rows) - len(active),
        "interpretation": "Demand completeness depends on the bounded RESB result, not a separate SO/AUFNR bridge. Zero open quantity is not proof of material readiness.",
    }

def material_procurement_evidence(material_no: str, plant: str = "6730", limit: int = 100) -> dict[str, Any]:
    """Read local PO schedule/confirmation projection; not an order allocation or shipment ledger."""
    if not material_no or len(material_no) > 40:
        raise ValueError("material_no must be non-empty")
    if not plant or len(plant) > 8:
        raise ValueError("plant must be non-empty")
    rows = _rows("""SELECT SUPPLIERNO, SUPPLIERNAME, POTYPE, PURCHASENO, ITEM,
                           CONFIRM_CATEGORY, SEQUENCE, CREATED, MATERIALNO, DESCRIPTION,
                           QUANTITY, UNIT, NETPRICE, PLANT, CURRENCY, WANTEDDATE,
                           CONFIRMQUANTITY, PRICEUNIT, GRPTIME, LEADTIME, MPN
                    FROM TRACE.MV_PURCHASE_ORDERS
                    WHERE MATERIALNO = :material_no AND PLANT = :plant
                    ORDER BY WANTEDDATE, PURCHASENO, ITEM, CONFIRM_CATEGORY, SEQUENCE""",
                 {"material_no": material_no, "plant": plant}, limit=limit, timeout_ms=30000)
    return {"source": "OEE.TRACE.MV_PURCHASE_ORDERS",
            "lineage": "SAPSR3.ZFWVN_PO_SCHED@S4 UNION ALL SAPSR3.ZFWVN_PO_CONF@S4",
            "grain": "PO item schedule/confirmation projection", "material_no": material_no,
            "plant": plant, "rows": rows, "returned": len(rows), "truncated_or_limited": len(rows) == limit,
            "date_semantics": "WANTEDDATE is PO projection date; do not label as ETD/ETA without source validation",
            "allocation_status": "NOT_PROVEN_TO_PRODUCTION_ORDER",
            "evidence_status": "VERIFIED_SOURCE_LINEAGE_AND_COLUMNS; LIVE_QUERY_RESULT"}

def bom_assignments(
    material_no: str,
    plant: str,
    bom_usage: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Read bounded SAP BOM assignment candidates from MAST; does not explode components.

    MAST fields are reference-derived until returned by a successful live query.
    A failed or empty query does not prove the material has no BOM.
    """
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    usage = str(bom_usage or "").strip().upper() or None
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if usage is not None and not re.fullmatch(r"[A-Z0-9_$#]{1,4}", usage):
        raise ValueError("bom_usage must contain 1..4 valid identifier characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")

    predicates = ["MANDT = :mandt", "LTRIM(MATNR, '0') = LTRIM(:matnr, '0')", "WERKS = :plant"]
    binds: dict[str, Any] = {"mandt": "500", "matnr": material, "plant": plant_value}
    if usage is not None:
        predicates.append("STLAN = :bom_usage")
        binds["bom_usage"] = usage
    sql = (
        "SELECT MANDT, MATNR, WERKS, STLAN, STLNR, STLAL "
        "FROM SAPSR3.MAST@S4 WHERE " + " AND ".join(predicates) +
        " ORDER BY MATNR, WERKS, STLAN, STLAL"
    )
    try:
        rows = _sap_rows(sql, binds, limit=limit, timeout_ms=30000)
    except Exception as exc:
        return {
            "status": "UNVERIFIED", "source": "SAPSR3.MAST@S4",
            "material_no": material, "plant": plant_value,
            "bom_usage": usage, "rows": [], "returned": 0,
            "limit": limit, "error_type": type(exc).__name__,
            "error_message": str(exc)[:500], "read_only": True,
            "interpretation": "The BOM assignment query failed; object/columns and BOM existence remain unverified.",
        }
    return {
        "status": "VERIFIED_ROWS" if rows else "NOT_FOUND_IN_SCOPE",
        "source": "SAPSR3.MAST@S4", "material_no": material,
        "plant": plant_value, "bom_usage": usage,
        "rows": rows, "returned": len(rows), "limit": limit,
        "truncated_or_limited": len(rows) == limit,
        "read_only": True,
        "interpretation": "BOM assignment candidates only. This does not verify BOM validity/status, component items, multi-level expansion, phantom assemblies or production-version selection.",
    }


def verify_sap_reference_schema(
    objects: list[str] | None = None,
    expected_fields: dict[str, list[str]] | None = None,
    timeout_ms: int = 30000,
) -> dict[str, Any]:
    """Check SAP DDIC metadata for bounded reference objects through MES MCP.

    A successful metadata result verifies only the fields actually returned.
    Failed/empty metadata lookups remain UNVERIFIED and do not prove absence.
    """
    selected = [str(item).strip().upper() for item in (objects or ["MAST", "STKO", "STAS", "STPO", "MATDOC", "MARD", "RESB"])]
    if not selected or len(selected) > 10:
        raise ValueError("objects must contain 1..10 object names")
    if len(set(selected)) != len(selected):
        raise ValueError("objects must not contain duplicates")
    for name in selected:
        _metadata_identifier(name)
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or not 5000 <= timeout_ms <= 60000:
        raise ValueError("timeout_ms must be between 5000 and 60000")
    expected = {str(k).upper(): [str(v).upper() for v in values] for k, values in (expected_fields or {}).items()}
    results = []
    for name in selected:
        try:
            columns = object_columns(name, timeout_ms=timeout_ms, after_column_id=0, page_size=300, metadata_source="ddic")
            field_names = sorted({str(row.get("COLUMN_NAME") or "").upper() for row in columns if row.get("COLUMN_NAME")})
            required = expected.get(name, [])
            missing = sorted(set(required) - set(field_names))
            results.append({
                "object": name,
                "status": "VERIFIED_FIELDS" if field_names and not missing else "UNVERIFIED_FIELDS_MISSING" if field_names else "UNVERIFIED_NO_METADATA",
                "source": "SAPSR3.DD03L/DD02L/DD02T/DD03T@S4",
                "returned_field_count": len(field_names),
                "fields": field_names,
                "expected_fields": required,
                "missing_expected_fields": missing,
                "metadata_rows": columns,
                "read_only": True,
            })
        except Exception as exc:
            results.append({
                "object": name, "status": "UNVERIFIED_QUERY_ERROR",
                "source": "SAPSR3.DD03L/DD02L/DD02T/DD03T@S4",
                "returned_field_count": 0, "fields": [],
                "expected_fields": expected.get(name, []),
                "missing_expected_fields": [],
                "error_type": type(exc).__name__, "error_message": str(exc)[:500],
                "read_only": True,
            })
    return {
        "status": "VERIFIED_FOR_RETURNED_METADATA" if results and all(item["status"] == "VERIFIED_FIELDS" for item in results) else "UNVERIFIED",
        "database_link": "S4", "owner": "SAPSR3", "objects_checked": len(results),
        "results": results, "read_only": True,
        "interpretation": "Metadata verification only; it does not prove business-row availability, join cardinality, BOM validity, material-document semantics or readiness.",
    }


def bom_structure_evidence(
    material_no: str,
    plant: str,
    bom_usage: str | None = None,
    assignment_limit: int = 20,
    item_limit_per_bom: int = 100,
) -> dict[str, Any]:
    """Collect single-level BOM assignment and item evidence after live DDIC checks.

    This intentionally does not claim multi-level explosion or validity/alternative
    selection. MAST assignments and STPO items are fetched separately to avoid
    unverified joins and row multiplication.
    """
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    usage = str(bom_usage or "").strip().upper() or None
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if usage is not None and not re.fullmatch(r"[A-Z0-9_$#]{1,4}", usage):
        raise ValueError("bom_usage must contain 1..4 valid identifier characters")
    if isinstance(assignment_limit, bool) or not isinstance(assignment_limit, int) or not 1 <= assignment_limit <= 20:
        raise ValueError("assignment_limit must be between 1 and 20")
    if isinstance(item_limit_per_bom, bool) or not isinstance(item_limit_per_bom, int) or not 1 <= item_limit_per_bom <= 200:
        raise ValueError("item_limit_per_bom must be between 1 and 200")

    expected = {
        "MAST": ["MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL"],
        "STPO": ["MANDT", "STLNR", "STLKN", "IDNRK", "MENGE", "MEINS", "POSTP", "LKENZ"],
    }
    schema = verify_sap_reference_schema(objects=["MAST", "STPO"], expected_fields=expected, timeout_ms=30000)
    schema_by_object = {item["object"]: item for item in schema["results"]}
    if any(schema_by_object[name]["status"] != "VERIFIED_FIELDS" for name in expected):
        return {
            "status": "UNVERIFIED_SCHEMA", "material_no": material,
            "plant": plant_value, "bom_usage": usage, "assignments": [],
            "schema_evidence": schema["results"], "read_only": True,
            "interpretation": "Required MAST/STPO fields were not all verified; no BOM business-row query was executed.",
        }

    predicates = ["MANDT = :mandt", "LTRIM(MATNR, '0') = LTRIM(:matnr, '0')", "WERKS = :plant"]
    binds: dict[str, Any] = {"mandt": "500", "matnr": material, "plant": plant_value}
    if usage:
        predicates.append("STLAN = :bom_usage")
        binds["bom_usage"] = usage
    assignment_sql = "SELECT MANDT, MATNR, WERKS, STLAN, STLNR, STLAL FROM SAPSR3.MAST@S4 WHERE " + " AND ".join(predicates) + " ORDER BY STLNR, STLAL"
    try:
        assignments = _sap_rows(assignment_sql, binds, limit=assignment_limit, timeout_ms=30000)
    except Exception as exc:
        return {"status": "UNVERIFIED_QUERY_ERROR", "material_no": material,
                "plant": plant_value, "bom_usage": usage, "assignments": [],
                "schema_evidence": schema["results"], "error_type": type(exc).__name__,
                "error_message": str(exc)[:500], "read_only": True}

    results = []
    for assignment in assignments:
        bom_number = str(assignment.get("STLNR") or "").strip()
        if not bom_number:
            results.append({"assignment": assignment, "item_status": "UNVERIFIED_NO_BOM_NUMBER", "items": []})
            continue
        try:
            items = _sap_rows(
                "SELECT MANDT, STLNR, STLKN, IDNRK, MENGE, MEINS, POSTP, LKENZ "
                "FROM SAPSR3.STPO@S4 WHERE MANDT = :mandt AND STLNR = :stlnr "
                "ORDER BY STLKN, IDNRK",
                {"mandt": "500", "stlnr": bom_number},
                limit=item_limit_per_bom, timeout_ms=30000,
            )
            results.append({"assignment": assignment, "item_status": "VERIFIED_ROWS" if items else "NOT_FOUND_IN_SCOPE",
                            "items": items, "items_returned": len(items),
                            "items_truncated_or_limited": len(items) == item_limit_per_bom})
        except Exception as exc:
            results.append({"assignment": assignment, "item_status": "UNVERIFIED_QUERY_ERROR", "items": [],
                            "error_type": type(exc).__name__, "error_message": str(exc)[:500]})
    all_item_queries_ok = all(item["item_status"] in {"VERIFIED_ROWS", "NOT_FOUND_IN_SCOPE"} for item in results)
    return {
        "status": "EVIDENCE_COLLECTED_NOT_VALIDATED_BOM" if assignments and all_item_queries_ok else "UNVERIFIED",
        "source_assignments": "SAPSR3.MAST@S4", "source_items": "SAPSR3.STPO@S4",
        "material_no": material, "plant": plant_value, "bom_usage": usage,
        "assignments_returned": len(assignments), "assignment_limit": assignment_limit,
        "assignment_truncated_or_limited": len(assignments) == assignment_limit,
        "bom_evidence": results, "schema_evidence": schema["results"],
        "read_only": True,
        "missing_gates": ["BOM validity interval and status", "alternative BOM selection", "STKO/STAS relationship and effectivity", "item deletion and phantom semantics", "UOM validation", "recursive multi-level expansion", "production-version selection"],
        "interpretation": "Single-level assignment/item evidence only. This is not a validated BOM explosion and cannot be used as production-order demand or Material Readiness evidence without resolving the listed gates.",
    }


def material_document_evidence(
    material_no: str,
    plant: str,
    posting_date_from: str,
    posting_date_to: str,
    limit: int = 100,
) -> dict[str, Any]:
    """Query bounded MATDOC material-document rows only after live field verification."""
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    start_date = str(posting_date_from or "").strip()
    end_date = str(posting_date_to or "").strip()
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    for label, value in (("posting_date_from", start_date), ("posting_date_to", end_date)):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(f"{label} must use YYYY-MM-DD")
        try:
            datetime.date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{label} is not a valid date") from exc
    if start_date > end_date:
        raise ValueError("posting_date_from must be <= posting_date_to")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")

    required = ["MANDT", "MATNR", "WERKS", "BUDAT", "MBLNR", "MJAHR", "ZEILE", "BWART", "SHKZG", "MENGE"]
    schema = verify_sap_reference_schema(objects=["MATDOC"], expected_fields={"MATDOC": required}, timeout_ms=30000)
    schema_result = schema["results"][0]
    if schema_result["status"] != "VERIFIED_FIELDS":
        return {
            "status": "UNVERIFIED_SCHEMA", "source": "SAPSR3.MATDOC@S4",
            "material_no": material, "plant": plant_value,
            "posting_date_from": start_date, "posting_date_to": end_date,
            "rows": [], "returned": 0, "schema_evidence": schema_result,
            "read_only": True,
            "interpretation": "Required MATDOC fields were not all verified live; business-row query was not executed.",
        }
    sql = """SELECT MANDT, MATNR, WERKS, BUDAT, MBLNR, MJAHR, ZEILE,
                    BWART, SHKZG, MENGE
             FROM SAPSR3.MATDOC@S4
             WHERE MANDT = :mandt
               AND LTRIM(MATNR, '0') = LTRIM(:matnr, '0')
               AND WERKS = :plant
               AND BUDAT >= :date_from
               AND BUDAT <= :date_to
             ORDER BY BUDAT, MBLNR, MJAHR, ZEILE"""
    binds = {"mandt": "500", "matnr": material, "plant": plant_value,
             "date_from": start_date.replace("-", ""), "date_to": end_date.replace("-", "")}
    try:
        rows = _sap_rows(sql, binds, limit=limit, timeout_ms=30000)
    except Exception as exc:
        return {
            "status": "UNVERIFIED_QUERY_ERROR", "source": "SAPSR3.MATDOC@S4",
            "material_no": material, "plant": plant_value,
            "posting_date_from": start_date, "posting_date_to": end_date,
            "rows": [], "returned": 0, "schema_evidence": schema_result,
            "error_type": type(exc).__name__, "error_message": str(exc)[:500],
            "read_only": True,
        }
    return {
        "status": "VERIFIED_ROWS" if rows else "NOT_FOUND_IN_SCOPE",
        "source": "SAPSR3.MATDOC@S4", "material_no": material,
        "plant": plant_value, "posting_date_from": start_date,
        "posting_date_to": end_date, "rows": rows, "returned": len(rows),
        "limit": limit, "truncated_or_limited": len(rows) == limit,
        "schema_evidence": {"status": schema_result["status"], "fields": schema_result["fields"]},
        "read_only": True,
        "interpretation": "Bounded material-document evidence only. Movement reversal/cancellation, debit/credit, stock category, batch and usable-stock semantics are not reconciled; do not infer GR readiness or shortage from this result alone.",
    }


def order_shortage_evidence_check(
    order_no: str,
    plant: str,
    component_limit: int = 20,
) -> dict[str, Any]:
    """Compare bounded order demand and raw stock evidence without claiming CO24/ATP."""
    if not str(order_no or "").strip():
        raise ValueError("order_no is required")
    plant_value = str(plant or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if isinstance(component_limit, bool) or not isinstance(component_limit, int) or not 1 <= component_limit <= 20:
        raise ValueError("component_limit must be between 1 and 20")
    demand = order_component_requirements(str(order_no).strip(), limit=200)
    demand_rows = demand.get("rows", [])
    components = sorted({str(row.get("COMP_PART_NO") or "").strip() for row in demand_rows if str(row.get("PLANT") or "").strip() == plant_value and row.get("COMP_PART_NO")})
    selected = components[:component_limit]
    stock_results = []
    for component in selected:
        stock = material_stock_evidence(component, plant_value, limit=100)
        stock_results.append({"component_material": component, "stock_evidence": stock})
    complete = bool(demand.get("evidence_status") == "VERIFIED_LIVE_RESB_ROWS") and len(components) <= component_limit and bool(selected) and all(item["stock_evidence"].get("status") == "VERIFIED_ROWS" for item in stock_results)
    return {
        "status": "UNVERIFIED" if not complete else "EVIDENCE_COLLECTED_NOT_SHORTAGE_VERDICT",
        "order_no": str(order_no).strip(), "plant": plant_value,
        "demand_evidence": demand, "components_in_plant_scope": len(components),
        "components_checked": len(selected), "component_stock_evidence": stock_results,
        "component_scope_truncated": len(components) > component_limit,
        "missing_gates": ["order/component allocation", "stock UOM and snapshot freshness", "GR and reversal reconciliation", "QM usage decision", "need-date coverage", "stock-category eligibility"],
        "read_only": True,
        "interpretation": "This is a demand-versus-raw-stock evidence check, not SAP CO24 or ATP. No shortage/ready conclusion is authorized while the listed evidence gates remain unresolved.",
    }


def material_stock_evidence(
    material_no: str,
    plant: str,
    storage_location: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Return bounded raw MARD stock-category rows through the unified MES MCP path.

    Column names come from the user-provided SAP S/4 reference and are not
    presumed verified before the query. Query errors therefore return UNVERIFIED;
    this tool does not calculate readiness or treat quality/blocked stock as usable.
    """
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    storage = str(storage_location or "").strip().upper() or None
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if storage is not None and not re.fullmatch(r"[A-Z0-9_$#]{1,4}", storage):
        raise ValueError("storage_location must contain 1..4 valid identifier characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")

    predicates = ["MANDT = :mandt", "LTRIM(MATNR, '0') = LTRIM(:matnr, '0')", "WERKS = :plant"]
    binds: dict[str, Any] = {"mandt": "500", "matnr": material, "plant": plant_value}
    if storage is not None:
        predicates.append("LGORT = :storage_location")
        binds["storage_location"] = storage
    sql = (
        "SELECT MANDT, MATNR, WERKS, LGORT, LABST, INSME, SPEME "
        "FROM SAPSR3.MARD@S4 WHERE " + " AND ".join(predicates) +
        " ORDER BY MATNR, WERKS, LGORT"
    )
    try:
        rows = _sap_rows(sql, binds, limit=limit, timeout_ms=30000)
    except Exception as exc:
        return {
            "status": "UNVERIFIED", "source": "SAPSR3.MARD@S4",
            "material_no": material, "plant": plant_value,
            "storage_location": storage, "rows": [], "returned": 0,
            "limit": limit, "error_type": type(exc).__name__,
            "error_message": str(exc)[:500], "read_only": True,
            "interpretation": "The stock query failed; columns, object existence and stock availability remain unverified.",
        }
    return {
        "status": "VERIFIED_ROWS" if rows else "NOT_FOUND_IN_SCOPE",
        "source": "SAPSR3.MARD@S4", "material_no": material,
        "plant": plant_value, "storage_location": storage,
        "rows": rows, "returned": len(rows), "limit": limit,
        "truncated_or_limited": len(rows) == limit,
        "read_only": True,
        "schema_status": "FIELDS_RETURNED_BY_LIVE_QUERY" if rows else "UNVERIFIED_EMPTY_RESULT",
        "interpretation": "Raw MARD stock-category evidence only. UOM, snapshot freshness, batch/stock-category coverage and readiness are not established by this result. LABST/INSME/SPEME meanings remain reference-derived until independently verified.",
    }


def _sap_matnr_lookup(component_material: str) -> str:
    """Normalize MES-loaded material codes to SAP MATNR's 18-character key.

    Keep the original component code separately for traceability; non-numeric keys
    are passed through unchanged rather than guessed or rewritten.
    """
    value = str(component_material).strip()
    if value.isdigit() and len(value) <= 18:
        return value.zfill(18)
    return value


def material_readiness_evidence(order_no: str, plant: str | None = None, limit: int = 200) -> dict[str, Any]:
    """Reconcile independent evidence using direct SO/AUFNR identity.

    Resolve plant from SAP RESB component-demand rows when a single plant is
    evidenced. A caller-supplied plant is only a fallback when demand rows do not
    establish a plant; it never establishes order/component allocation by itself.
    """
    demand = order_component_requirements(order_no, limit=limit)
    demand_rows = demand.get("rows", [])
    order_plants = sorted({str(row.get("PLANT") or row.get("WERKS") or "").strip()
                           for row in demand_rows if row.get("PLANT") or row.get("WERKS")})
    order_plant = order_plants[0] if len(order_plants) == 1 else None
    requested_plant = str(plant or "").strip() or None
    resolved_plant = order_plant or (requested_plant if not order_plants else None)
    plant_resolution = ("SAPSR3.RESB.WERKS" if order_plant else
                        "UNVERIFIED_MULTIPLE_ORDER_PLANTS" if len(order_plants) > 1 else
                        "caller_fallback" if requested_plant else "UNVERIFIED_NO_PLANT")
    plant_mismatch = bool(order_plant and requested_plant and order_plant != requested_plant)
    materials = sorted({str(r.get("COMP_PART_NO")).strip() for r in demand_rows if r.get("COMP_PART_NO")})
    material_origins: dict[str, list[str]] = {}
    for original in materials:
        material_origins.setdefault(_sap_matnr_lookup(original), []).append(original)
    # Do not impose a global material-key ceiling: query every normalized key in
    # bounded batches. Each request stays within the shared 500-row safety cap.
    selected_keys = sorted(material_origins)
    selected_originals = sorted({original for key in selected_keys for original in material_origins[key]})
    procurement_rows: list[dict[str, Any]] = []
    procurement_status = "UNVERIFIED_NO_COMPONENT_KEYS" if not selected_keys else "UNVERIFIED_NO_PLANT"
    procurement_batches = 0
    procurement_truncated = False
    procurement_errors: list[str] = []
    if selected_keys and resolved_plant:
        procurement_status = "QUERIED_INCOMPLETE"
        for batch_start in range(0, len(selected_keys), 100):
            batch_keys = selected_keys[batch_start:batch_start + 100]
            binds: dict[str, Any] = {"plant": resolved_plant}
            placeholders = []
            for index, material_key in enumerate(batch_keys):
                key = f"material_{index}"
                placeholders.append(f":{key}")
                binds[key] = material_key
            query_limit = 500
            try:
                batch_rows = _rows(
                    """SELECT SUPPLIERNO, SUPPLIERNAME, POTYPE, PURCHASENO, ITEM,
                              CONFIRM_CATEGORY, SEQUENCE, CREATED, MATERIALNO, DESCRIPTION,
                              QUANTITY, UNIT, NETPRICE, PLANT, CURRENCY, WANTEDDATE,
                              CONFIRMQUANTITY, PRICEUNIT, GRPTIME, LEADTIME, MPN
                       FROM TRACE.MV_PURCHASE_ORDERS
                       WHERE MATERIALNO IN (""" + ", ".join(placeholders) + """)
                         AND PLANT = :plant
                       ORDER BY MATERIALNO, WANTEDDATE, PURCHASENO, ITEM, CONFIRM_CATEGORY, SEQUENCE""",
                    binds, limit=query_limit, timeout_ms=30000)
            except Exception as exc:
                procurement_errors.append(f"batch {procurement_batches + 1}: {type(exc).__name__}: {str(exc)[:200]}")
                procurement_status = "UNVERIFIED_QUERY_ERROR"
                break
            procurement_batches += 1
            for row in batch_rows:
                sap_key = str(row.get("MATERIALNO", "")).strip()
                row["component_material_codes_original"] = material_origins.get(sap_key, [])
                row["material_key_normalized"] = sap_key
            procurement_rows.extend(batch_rows)
            if len(batch_rows) >= query_limit:
                procurement_truncated = True
                procurement_status = "UNVERIFIED_TRUNCATED_RESULT"
                break
        else:
            procurement_status = "QUERIED_ALL_KEY_BATCHES"
    # Material issue, staging, fulfillment and MI sources are intentionally
    # excluded from this Material Readiness evidence path by current Admin Rules.
    reconciliation = []
    for row in demand_rows:
        original = str(row.get("COMP_PART_NO", "")).strip()
        reconciliation.append({
            "component_material": original,
            "sap_matnr": str(row.get("MATNR", "")).strip(),
            "required_qty": row.get("REQUIRED_QTY"),
            "sap_withdrawn_qty": row.get("WITHDRAWN_QTY"),
            "sap_open_qty": row.get("OPEN_QTY"),
            "uom": row.get("UOM"),
            "interpretation": "SAP RESB demand/withdrawal evidence only; no MES issue, staging, fulfillment or MI source is used in this Material Readiness path.",
        })
    return {
        "order_no": order_no,
        "display_label": "Material readiness evidence — not a binary guarantee",
        "order_no_semantics": "MES ORDER_NO/SO and SAP AUFNR are the same production order; normalized leading-zero comparison, no bridge required",
        "production_order_dates": demand.get("production_order_dates", {"source": "TRACE.MV_PP_ORDER", "status": "UNVERIFIED"}),
        "so_calculation": {
            "so_no": order_no,
            "calculation_grain": "SO; demand aggregated from mapped SAP Production Orders",
            "mapped_production_orders": demand.get("sap_aufnrs", []),
            "mapped_production_order_count": demand.get("mapped_production_order_count", 0),
            "component_demand_summary": demand.get("component_demand_summary", []),
            "demand_totals_by_uom": demand.get("demand_totals_by_uom", []),
            "complete": not demand.get("truncated_or_limited", False)
                       and demand.get("evidence_status") in {"VERIFIED_LIVE_RESB_ROWS", "VERIFIED_QUERY_NO_ROWS"},
        },
        "component_demand": demand,
        "component_reconciliation": reconciliation,
        "readiness_evidence_scope": "SAP production-order component demand and candidate procurement only; MES issue, staging, fulfillment and MI sources are excluded.",
        "candidate_procurement": {
            "source": "TRACE.MV_PURCHASE_ORDERS", "lineage": "SAPSR3.ZFWVN_PO_SCHED@S4 UNION ALL SAPSR3.ZFWVN_PO_CONF@S4",
            "grain": "PO schedule/confirmation projection", "plant": resolved_plant,
            "plant_resolution": plant_resolution, "production_order_plant": order_plant,
            "requested_plant": requested_plant, "requested_plant_differs_from_order": plant_mismatch,
            "status": ("QUERIED" if procurement_status == "QUERIED_ALL_KEY_BATCHES" else procurement_status),
            "rows": procurement_rows, "returned": len(procurement_rows),
            "materials_searched": len(selected_originals), "normalized_keys_searched": len(selected_keys),
            "truncated_material_count": 0,
            "material_key_mapping": [{"component_material_code_original": original,
                "sap_matnr_normalized": _sap_matnr_lookup(original)} for original in selected_originals],
            "batch_count": procurement_batches,
            "batch_size": 100,
            "coverage_complete": bool(selected_keys and resolved_plant and not procurement_truncated
                                      and not procurement_errors and procurement_status == "QUERIED_ALL_KEY_BATCHES"),
            "truncated_or_limited": procurement_truncated,
            "errors": procurement_errors,
            "date_semantics": "WANTEDDATE is not validated ETD/ETA",
            "allocation_status": "NOT_PROVEN_TO_PRODUCTION_ORDER",
        },
        "workflow_checklist": {
            "status": "UNVERIFIED",
            "demand_coverage": "VERIFIED" if (
                not demand.get("truncated_or_limited", False)
                and demand.get("identifier_resolution") == "VERIFIED_NORMALIZED_AUFNR"
                and demand.get("evidence_status") in {"VERIFIED_LIVE_RESB_ROWS", "VERIFIED_QUERY_NO_ROWS"}
            ) else "UNVERIFIED",
            "identity_resolution": demand.get("identifier_resolution", "UNVERIFIED"),
            "bridge_coverage": ("NOT_REQUIRED" if demand.get("identifier_resolution") == "VERIFIED_NORMALIZED_AUFNR"
                                else "UNVERIFIED"),
            "plant_resolution": plant_resolution,
            "component_key_coverage": {
                "total_component_materials": len(materials),
                "normalized_keys": len(selected_keys),
                "all_keys_considered": len(selected_keys) == len(material_origins),
                "truncated_material_count": 0,
            },
            "procurement_coverage": procurement_status,
            "blockers": [
                reason for condition, reason in [
                    (bool(demand.get("truncated_or_limited")),
                     "SAP RESB demand evidence is incomplete or reached the result limit."),
                    (demand.get("identifier_resolution") != "VERIFIED_NORMALIZED_AUFNR",
                     "SO/AUFNR identifier could not be safely normalized."),
                    (not resolved_plant, "A single authoritative production-order plant is not resolved."),
                    (procurement_truncated, "At least one procurement batch reached the 500-row safety cap."),
                    (bool(procurement_errors), "One or more procurement batches failed; coverage is incomplete."),
                    (procurement_status != "QUERIED_ALL_KEY_BATCHES" and bool(selected_keys) and bool(resolved_plant),
                     "Procurement evidence did not complete across every component-key batch."),
                ] if condition
            ],
            "next_actions": [
                "Resolve incomplete SO-to-AUFNR or RESB demand coverage before calculating readiness.",
                "Verify eligible stock, GR and reversals, QM usage decision, UOM, supply-by-need-date and order allocation from authorized evidence.",
                "Do not interpret WANTEDDATE as ETA or infer PO allocation from material number alone.",
            ],
        },
        "procurement_readiness": "UNVERIFIED",
        "overall_material_readiness": "UNVERIFIED",
        "reason": "Readiness cannot be finalized until demand population, order allocation, eligible stock, actual GR/reversals, IQC usage decision, UOM and supply-by-need-date are reconciled. This tool intentionally does not query MES material-issue, staging, fulfillment or MI sources.",
        "excluded_claims": ["no READY/SHORTAGE conclusion from missing rows", "no ETD/ETA inference from WANTEDDATE", "no PO-to-order allocation by material number alone", "no MES material-issue, staging, fulfillment or MI source used for Material Readiness"],
    }

def order_material_staging_readiness(order_no: str, limit: int = 300) -> dict[str, Any]:
    """Return custom MES fulfillment evidence without treating it as SAP stock/QM readiness."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no must be a non-empty MES order identifier")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    sources = [
        ("TRACE.V_MATERIAL_FULFILL_FG_STATUS", "fg_fulfillment"),
        ("TRACE.V_MATERIAL_FULFILL_MI_STATUS", "mi_fulfillment"),
    ]
    evidence: dict[str, Any] = {}
    for source, key in sources:
        try:
            evidence[key] = {"status": "VERIFIED_ROWS", "rows": _rows(
                f"SELECT * FROM {source} WHERE ORDER_NO = :order_no",
                {"order_no": order_no}, limit=min(limit, 200), timeout_ms=15000)}
            if not evidence[key]["rows"]:
                evidence[key]["status"] = "VERIFIED_QUERY_NO_ROWS"
        except Exception as exc:
            evidence[key] = {"status": "UNVERIFIED", "error": str(exc)[:240], "rows": []}
    return {
        "order_no": order_no, "status": "UNVERIFIED", "staging_status": "UNVERIFIED",
        "readiness_scope": "MES_LINE_STAGING_ONLY",
        "sources_queried": [name for name, _ in sources],
        "evidence": evidence,
        "evidence_status": "PARTIAL" if any(v["status"] != "UNVERIFIED" for v in evidence.values()) else "UNVERIFIED",
        "reason": "Custom FG/MI fulfillment views are preserved as staging evidence; column-level quantity reconciliation and destination readiness rules must be verified before assigning READY/NOT_READY.",
        "limitations": [
            "A missing view row is not proof of zero demand or zero stock",
            "MES staging/receipt is not SAP unrestricted stock or IQC usage decision",
            "Transfer/issue milestones alone do not prove required quantity, order allocation or current readiness",
        ],
    }
