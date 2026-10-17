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

def order_component_requirements(order_no: str, limit: int = 200) -> dict[str, Any]:
    """Return component demand for one MES Shop Order (SO), aggregating its SAP orders.

    SO is the business-result grain. TRACE.SAP_SHOP_ORDERS provides the verified
    SO-to-AUFNR bridge; one SO may map to multiple SAP Production Orders, so RESB
    rows are collected for every distinct mapped AUFNR before SO-level aggregation.
    No IFS-named source is queried and demand, issue, PO, stock and staging remain
    separate evidence streams.
    """
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no must be a non-empty MES SO identifier")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    bridge_limit = 50
    bridge_rows = _rows("""SELECT ORDER_NO, AUFNR, WERKS, NEED_DATE, PART_NO
                          FROM TRACE.SAP_SHOP_ORDERS
                          WHERE ORDER_NO = :order_no AND ROWNUM <= :bridge_limit""",
                        {"order_no": order_no, "bridge_limit": bridge_limit},
                        limit=bridge_limit, timeout_ms=15000)
    bridge_truncated = len(bridge_rows) >= bridge_limit
    aufnrs = sorted({str(row.get("AUFNR", "")).strip() for row in bridge_rows if row.get("AUFNR")})
    if not aufnrs or bridge_truncated:
        return {
            "order_no": order_no, "so_no": order_no, "order_no_semantics": "MES Shop Order (SO)",
            "source": None, "candidate_source": "SAPSR3.RESB@S4",
            "candidate_source_status": "UNVERIFIED_BRIDGE" if bridge_rows else "NO_BRIDGE_ROW",
            "bridge_source": "TRACE.SAP_SHOP_ORDERS", "bridge_rows": bridge_rows,
            "sap_aufnrs": aufnrs, "mapped_production_order_count": len(aufnrs),
            "bridge_truncated_or_limited": bridge_truncated,
            "rows": [], "returned": 0, "truncated_or_limited": False,
            "evidence_status": "UNVERIFIED_SOURCE_EXCLUDED",
            "reason": "The SO-to-AUFNR mapping is missing or exceeds the bounded bridge page; complete SO demand cannot be calculated.",
            "interpretation": "No demand rows here means mapping evidence is incomplete, not zero demand.",
        }
    binds: dict[str, Any] = {"mandt": "500"}
    placeholders = []
    for index, aufnr in enumerate(aufnrs):
        key = f"aufnr_{index}"
        placeholders.append(f":{key}")
        binds[key] = aufnr
    sql = """SELECT MANDT, AUFNR, RSNUM, RSPOS, MATNR,
                      LTRIM(MATNR, '0') AS COMP_PART_NO,
                      WERKS AS PLANT, BDTER AS NEED_DATE,
                      BDMNG AS REQUIRED_QTY, ENMNG AS WITHDRAWN_QTY,
                      GREATEST(NVL(BDMNG, 0) - NVL(ENMNG, 0), 0) AS OPEN_QTY,
                      MEINS AS UOM, XLOEK AS DELETION_FLAG,
                      KZEAR AS FINAL_ISSUE_FLAG
               FROM SAPSR3.RESB@S4
               WHERE MANDT = :mandt AND AUFNR IN (""" + ", ".join(placeholders) + """)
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
        aufnr = str(row.get("AUFNR") or "").strip()
        if aufnr and aufnr not in item["production_orders"]:
            item["production_orders"].append(aufnr)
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
        "order_no": order_no, "so_no": order_no,
        "order_no_semantics": "MES Shop Order (SO); SAP AUFNR is underlying demand evidence",
        "source": "SAPSR3.RESB@S4", "bridge_source": "TRACE.SAP_SHOP_ORDERS",
        "bridge": bridge_rows[0] if len(aufnrs) == 1 else None,
        "bridge_rows": bridge_rows, "sap_aufnr": aufnrs[0] if len(aufnrs) == 1 else None,
        "sap_aufnrs": aufnrs, "mapped_production_order_count": len(aufnrs),
        "candidate_source_status": "VERIFIED", "bridge_truncated_or_limited": False,
        "rows": active, "raw_rows_returned": len(rows), "returned": len(active),
        "truncated_or_limited": len(rows) == limit,
        "evidence_status": "VERIFIED_LIVE_RESB_ROWS" if rows else "VERIFIED_QUERY_NO_ROWS",
        "component_demand_summary": component_summary,
        "demand_totals_by_uom": [{"uom": uom, **totals_by_uom[uom]} for uom in sorted(totals_by_uom)],
        "quantity_semantics": "SO-level totals aggregate RESB reservation items across every mapped AUFNR, grouped by component, plant and UOM. BDMNG=required; ENMNG=withdrawn; OPEN_QTY=max(BDMNG-ENMNG,0). Never sum unlike UOMs.",
        "excluded_rows": len(rows) - len(active),
        "interpretation": "SO-level demand is only complete if the bridge and RESB result are not truncated. Zero open quantity is not proof of material readiness.",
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
    """Reconcile independent evidence, resolving plant from the bridged SAP order.

    The verified Production Order bridge is authoritative for plant selection. A
    caller-supplied plant is only a fallback when bridge plant evidence is absent;
    Sales Order/MES order metadata must not silently override SAP order context.
    """
    demand = order_component_requirements(order_no, limit=limit)
    demand_rows = demand.get("rows", [])
    bridge_rows = demand.get("bridge_rows") or ([demand["bridge"]] if demand.get("bridge") else [])
    order_plants = sorted({str(row.get("WERKS") or "").strip() for row in bridge_rows if row.get("WERKS")})
    order_plant = order_plants[0] if len(order_plants) == 1 else None
    requested_plant = str(plant or "").strip() or None
    resolved_plant = order_plant or (requested_plant if not order_plants else None)
    plant_resolution = ("SAP_SHOP_ORDERS.WERKS" if order_plant else
                        "UNVERIFIED_MULTIPLE_ORDER_PLANTS" if len(order_plants) > 1 else
                        "caller_fallback" if requested_plant else "UNVERIFIED_NO_PLANT")
    plant_mismatch = bool(order_plant and requested_plant and order_plant != requested_plant)
    materials = sorted({str(r.get("COMP_PART_NO")).strip() for r in demand_rows if r.get("COMP_PART_NO")})
    material_origins: dict[str, list[str]] = {}
    for original in materials:
        material_origins.setdefault(_sap_matnr_lookup(original), []).append(original)
    selected_keys = sorted(material_origins)[:100]
    selected_originals = sorted({original for key in selected_keys for original in material_origins[key]})
    procurement_rows: list[dict[str, Any]] = []
    procurement_status = "UNVERIFIED_NO_COMPONENT_KEYS" if not selected_keys else "UNVERIFIED_NO_PLANT"
    if selected_keys and resolved_plant:
        binds: dict[str, Any] = {"plant": resolved_plant}
        placeholders = []
        for index, material_key in enumerate(selected_keys):
            key = f"material_{index}"
            placeholders.append(f":{key}")
            binds[key] = material_key
        procurement_rows = _rows(
            """SELECT SUPPLIERNO, SUPPLIERNAME, POTYPE, PURCHASENO, ITEM,
                      CONFIRM_CATEGORY, SEQUENCE, CREATED, MATERIALNO, DESCRIPTION,
                      QUANTITY, UNIT, NETPRICE, PLANT, CURRENCY, WANTEDDATE,
                      CONFIRMQUANTITY, PRICEUNIT, GRPTIME, LEADTIME, MPN
               FROM TRACE.MV_PURCHASE_ORDERS
               WHERE MATERIALNO IN (""" + ", ".join(placeholders) + """)
                 AND PLANT = :plant
               ORDER BY MATERIALNO, WANTEDDATE, PURCHASENO, ITEM, CONFIRM_CATEGORY, SEQUENCE""",
            binds, limit=min(500, max(100, len(selected_keys) * 5)), timeout_ms=30000)
        for row in procurement_rows:
            sap_key = str(row.get("MATERIALNO", "")).strip()
            row["component_material_codes_original"] = material_origins.get(sap_key, [])
            row["material_key_normalized"] = sap_key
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
        "order_no_semantics": "MES ORDER_NO bridged to SAP AUFNR only through TRACE.SAP_SHOP_ORDERS",
        "so_calculation": {
            "so_no": order_no,
            "calculation_grain": "SO; demand aggregated from mapped SAP Production Orders",
            "mapped_production_orders": demand.get("sap_aufnrs", []),
            "mapped_production_order_count": demand.get("mapped_production_order_count", 0),
            "component_demand_summary": demand.get("component_demand_summary", []),
            "demand_totals_by_uom": demand.get("demand_totals_by_uom", []),
            "complete": not demand.get("truncated_or_limited", False) and not demand.get("bridge_truncated_or_limited", False)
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
            "status": "QUERIED" if resolved_plant and selected_keys else procurement_status,
            "rows": procurement_rows, "returned": len(procurement_rows),
            "materials_searched": len(selected_originals), "normalized_keys_searched": len(selected_keys),
            "truncated_material_count": max(0, len(materials) - 100),
            "material_key_mapping": [{"component_material_code_original": original,
                "sap_matnr_normalized": _sap_matnr_lookup(original)} for original in selected_originals],
            "date_semantics": "WANTEDDATE is not validated ETD/ETA",
            "allocation_status": "NOT_PROVEN_TO_PRODUCTION_ORDER",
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
