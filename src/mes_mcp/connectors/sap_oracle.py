from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Any

# Explicitly approved SAP objects only. Add objects after validating purpose and access.
SAP_OBJECTS = frozenset({
    "AUFK", "AFKO", "AFPO", "RESB", "EBAN", "EKKO", "EKPO", "EKET", "EKES",
    "EKBE", "LIKP", "LIPS", "QALS", "QAVE", "MKPF", "MSEG", "MATDOC",
    "MARA", "MARC", "MARD", "MCHB", "MBEW", "MSKU", "MSLB",
    "ZFW_SO_REL_DATE", "ZFWVN_PO_SCHED", "ZFWVN_PO_CONF",
    "ZFWVN_PP_WT_PSA3", "ZFWVN_PP_WT_PSA4",
})

# Local OEE/TRACE projections whose lineage/columns were inspected in RAG evidence.
# These are not direct SAP HANA tables and must be labeled as replicated/local data.
LOCAL_EVIDENCE_OBJECTS = frozenset({
    "TRACE.MV_PURCHASE_ORDERS",
    "TRACE.IFS_SHOP_MATERIAL_ALLOC",
})

def _identifier(value: str) -> str:
    import re
    value = value.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", value):
        raise ValueError("Invalid SAP object identifier")
    if value not in SAP_OBJECTS:
        raise ValueError("SAP object is not in the approved allowlist")
    return value

@lru_cache(maxsize=1)
def _pool():
    import oracledb
    required = ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_SERVICE")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Oracle configuration missing: {', '.join(missing)}")
    dsn = f"{os.environ['DB_HOST']}:{int(os.getenv('DB_PORT', '1521'))}/{os.environ['DB_SERVICE']}"
    return oracledb.create_pool(user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        dsn=dsn, min=1, max=int(os.getenv("ORACLE_POOL_MAX", "2")), increment=1,
        timeout=30, wait_timeout=5000)

def _rows(sql: str, binds: dict[str, Any] | None = None, limit: int = 100, timeout_ms: int = 15000) -> list[dict[str, Any]]:
    if not 1 <= limit <= 500: raise ValueError("limit must be between 1 and 500")
    with _pool().acquire() as conn:
        conn.call_timeout = timeout_ms
        with conn.cursor() as cur:
            cur.arraysize = min(limit, 100)
            cur.execute(sql, binds or {})
            cols = [d[0] for d in (cur.description or [])]
            return [dict(zip(cols, row)) for row in cur.fetchmany(limit)]


# Query helpers ---------------------------------------------------------------

@lru_cache(maxsize=1)
def _sap_s4_pool():
    """Separate connection pool scoped to the S4 DB link (no schema qualification)."""
    import oracledb
    required = ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_SERVICE")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Oracle configuration missing: {', '.join(missing)}")
    dsn = f"{os.environ['DB_HOST']}:{int(os.getenv('DB_PORT', '1521'))}/{os.environ['DB_SERVICE']}"
    return oracledb.create_pool(
        user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        dsn=dsn, min=1, max=int(os.getenv("SAP_POOL_MAX", "3")), increment=1,
        timeout=30, wait_timeout=5000,
    )


def _sap_rows(sql: str, binds: dict[str, Any] | None = None, limit: int = 100, timeout_ms: int = 15000) -> list[dict[str, Any]]:
    """Execute a read-only SELECT through the S4 DB link via ``_sap_s4_pool``.

    Mirrors ``_rows`` but scopes to the SAP pool; validates *limit* in
    1..500 range and applies ``conn.call_timeout`` before fetching column-name
    mapped dicts capped at *limit* rows.
    """
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    with _sap_s4_pool().acquire() as conn:
        conn.call_timeout = timeout_ms
        with conn.cursor() as cur:
            cur.arraysize = min(limit, 100)
            cur.execute(sql, binds or {})
            cols = [d[0] for d in (cur.description or [])]
            return [dict(zip(cols, row)) for row in cur.fetchmany(limit)][:limit]


def query_sap_link(
    object_name: str,
    sql_select: str,
    limit: int = 200,
    timeout_ms: int = 60000,
) -> dict[str, Any]:
    """Execute a read-only SELECT through the S4 DB link for one allowlisted SAP object.

    * *object_name* must be in **SAP_OBJECTS**.
    * *sql_select* must start with SELECT and contain no DDL/DML keywords.
    * Results are capped at *limit* rows (1-500) per request.
    """
    name = _identifier(object_name)  # allowlist check + upper-casing
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")

    # Read-only enforcement (strips comments, case-insensitive keyword scan)
    clean = re.sub(r"--.*", "", sql_select).strip().upper()
    if not clean.startswith("SELECT"):
        raise ValueError("Only SELECT queries are allowed through the SAPDB link.")
    blocked_keywords = {"INSERT", "UPDATE", "DELETE", "MERGE", "DROP", "ALTER",
                        "CREATE", "TRUNCATE", "GRANT", "REVOKE", "EXECUTE", "COMMIT", "ROLLBACK"}
    tokens = re.findall(r"[A-Z_]+", clean)
    for tok in tokens:
        if tok in blocked_keywords:
            raise ValueError(f"Blocked SQL keyword detected: {tok}")

    timeout_ms = max(timeout_ms, 5000)
    sql = f"{sql_select} WHERE ROWNUM <= :b_limit"
    binds = {"b_limit": limit}

    with _sap_s4_pool().acquire() as conn:
        conn.call_timeout = timeout_ms
        with conn.cursor() as cur:
            cur.arraysize = min(limit, 100)
            try:
                cur.execute(sql, binds)
                cols = [d[0].lower() for d in (cur.description or [])]
                rows = [dict(zip(cols, row)) for row in cur.fetchmany(limit)]
                return {
                    "object": name,
                    "database_link": "S4",
                    "schema": "SAPSR3",
                    "query": sql_select.strip(),
                    "limit": limit,
                    "rows_returned": len(rows),
                    "columns": cols,
                    "mode": "read_only",
                    "rows": rows,
                }
            except Exception as exc:
                return {
                    "object": name,
                    "database_link": "S4",
                    "schema": "SAPSR3",
                    "query": sql_select.strip(),
                    "limit": limit,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc)[:500],
                    "mode": "read_only",
                }


def sap_link_health() -> dict[str, Any]:
    """Check SAP Oracle DB link S4 with the requested minimal read-only query."""
    import time
    query = 'SELECT * FROM DUAL@"S4"'
    started = time.perf_counter()
    try:
        rows = _sap_rows(query, limit=1, timeout_ms=30000)
        return {"status": "healthy" if rows else "unhealthy", "reachable": bool(rows), "link": "S4", "query": query, "latency_ms": round((time.perf_counter() - started) * 1000, 2), "result": rows[0] if rows else None, "mode": "read_only"}
    except Exception as exc:
        return {"status": "unhealthy", "reachable": False, "link": "S4", "query": query, "latency_ms": round((time.perf_counter() - started) * 1000, 2), "error_type": type(exc).__name__, "error_message": str(exc)[:500], "mode": "read_only"}


def connection_status() -> dict[str, Any]:
    try:
        rows = _sap_rows("SELECT 1 AS REACHABLE FROM DUMMY@S4", limit=1, timeout_ms=30000)
        return {"reachable": bool(rows), "link": "S4", "schema": "SAPSR3", "mode": "read_only"}
    except Exception as exc:
        return {"reachable": False, "link": "S4", "schema": "SAPSR3",
                "mode": "read_only", "error_type": type(exc).__name__}

def object_columns(object_name: str, timeout_ms: int = 1800000) -> list[dict[str, Any]]:
    name = _identifier(object_name)
    return _sap_rows("""SELECT OWNER, TABLE_NAME, COLUMN_ID, COLUMN_NAME, DATA_TYPE,
                         DATA_LENGTH, DATA_PRECISION, DATA_SCALE, NULLABLE
                  FROM ALL_TAB_COLUMNS@S4
                  WHERE OWNER = 'SAPSR3' AND TABLE_NAME = :name
                  ORDER BY COLUMN_ID""", {"name": name}, limit=300, timeout_ms=timeout_ms)

def custom_po_source_metadata(timeout_ms: int = 1800000) -> dict[str, Any]:
    """Inspect dictionary columns/comments for the two custom PO source objects through S4."""
    objects = ("ZFWVN_PO_SCHED", "ZFWVN_PO_CONF")
    results: dict[str, Any] = {}
    for name in objects:
        safe_name = _identifier(name)
        try:
            columns = _sap_rows("""SELECT c.OWNER, c.TABLE_NAME, c.COLUMN_ID, c.COLUMN_NAME,
                                      c.DATA_TYPE, c.DATA_LENGTH, c.DATA_PRECISION,
                                      c.DATA_SCALE, c.NULLABLE, cc.COMMENTS
                               FROM ALL_TAB_COLUMNS@S4 c
                               LEFT JOIN ALL_COL_COMMENTS@S4 cc
                                 ON cc.OWNER = c.OWNER AND cc.TABLE_NAME = c.TABLE_NAME
                                AND cc.COLUMN_NAME = c.COLUMN_NAME
                               WHERE c.OWNER = 'SAPSR3' AND c.TABLE_NAME = :name
                               ORDER BY c.COLUMN_ID""",
                            {"name": safe_name}, limit=300, timeout_ms=timeout_ms)
            results[safe_name] = {
                "status": "metadata_returned" if columns else "no_rows_returned",
                "columns": columns,
                "evidence": "ALL_TAB_COLUMNS@S4 joined to ALL_COL_COMMENTS@S4",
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


def object_inventory(names: list[str] | None = None, timeout_ms: int = 1800000) -> dict[str, Any]:
    """Inspect allowlisted objects individually so one slow remote lookup cannot fail a batch."""
    selected = [_identifier(x) for x in (sorted(SAP_OBJECTS) if names is None else names)]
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
    """Read material requirements already loaded into MES. ORDER_NO is the key in the legacy MES material dataset, not SAP AUFNR unless a bridge is verified."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no must be a non-empty MES material-dataset order identifier")
    rows = _rows("""SELECT ORDER_NO, RELEASE_NO, SEQUENCE_NO, PART_NO, START_DATE, DUE_DATE,
                           COMP_PART_NO, COMP_PART_DESCR, QTY_REQUIRED, QTY_ISSUED,
                           QTY_PER_ASSEMBLY, UOM
                    FROM TRACE.IFS_SHOP_MATERIAL_ALLOC
                    WHERE ORDER_NO = :order_no
                    ORDER BY RELEASE_NO, SEQUENCE_NO, COMP_PART_NO""",
                 {"order_no": order_no}, limit=limit, timeout_ms=30000)
    for row in rows:
        issued_qty = float(row.get("QTY_ISSUED") or 0)
        # Preserve the physical column while exposing canonical API semantics and a deprecated alias.
        row["MES_LOADED_QTY_ISSUED"] = issued_qty
        row["mes_loaded_qty_issued"] = issued_qty
        row["ifs_issued_qty"] = issued_qty
    return {"display_label": "Thông tin nguyên vật liệu đã được load xuống MES", "source": "OEE.TRACE.IFS_SHOP_MATERIAL_ALLOC", "source_semantics": "legacy physical table storing material requirements loaded into MES; name retained for database compatibility", "grain": "order component",
            "order_no": order_no, "order_no_semantics": "ORDER_NO from the material dataset loaded into MES; not SAP AUFNR unless a bridge is verified",
            "rows": rows, "returned": len(rows), "truncated_or_limited": len(rows) == limit,
            "evidence_status": "VERIFIED_SOURCE_COLUMNS; LIVE_QUERY_RESULT"}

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


def material_readiness_evidence(order_no: str, plant: str = "6730", limit: int = 200) -> dict[str, Any]:
    """Return component demand plus candidate PO evidence; deliberately does not assert READY/SHORTAGE."""
    demand = order_component_requirements(order_no, limit=limit)
    materials = sorted({str(r.get("COMP_PART_NO")).strip() for r in demand["rows"] if r.get("COMP_PART_NO")})
    material_origins: dict[str, list[str]] = {}
    for original in materials:
        material_origins.setdefault(_sap_matnr_lookup(original), []).append(original)
    selected_keys = sorted(material_origins)[:100]
    selected_originals = sorted({original for key in selected_keys for original in material_origins[key]})
    procurement_rows: list[dict[str, Any]] = []
    if selected_keys:
        binds: dict[str, Any] = {"plant": plant}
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
    staging = order_material_staging_readiness(order_no, limit=min(limit, 300))
    return {"order_no": order_no, "display_label": "Thông tin nguyên vật liệu đã được load xuống MES", "order_no_semantics": "ORDER_NO from the material dataset loaded into MES; not SAP AUFNR unless a bridge is verified",
            "component_demand": demand,
            "candidate_procurement": {"source": "OEE.TRACE.MV_PURCHASE_ORDERS",
                "grain": "PO item schedule/confirmation projection", "plant": plant,
                "rows": procurement_rows, "returned": len(procurement_rows),
                "materials_searched": len(selected_originals), "normalized_keys_searched": len(selected_keys),
                "truncated_material_count": max(0, len(materials) - 100),
                "material_key_mapping": [{"component_material_code_original": original,
                    "sap_matnr_normalized": _sap_matnr_lookup(original)} for original in selected_originals],
                "date_semantics": "WANTEDDATE is not ETD/ETA",
                "allocation_status": "NOT_PROVEN_TO_PRODUCTION_ORDER"},
            "procurement_readiness": "UNVERIFIED", "mes_line_staging": staging,
            "overall_material_readiness": "UNVERIFIED",
            "reason": "MES staging can be measured, but plant-wide stock eligibility, PO allocation, GR/IQC and need-date supply coverage are not fully proven.",
            "excluded_claims": ["no plant-wide READY/SHORTAGE conclusion", "no ETD/ETA inference from WANTEDDATE",
                               "no PO-to-order allocation by material number alone"]}

def order_material_staging_readiness(order_no: str, limit: int = 300) -> dict[str, Any]:
    """Calculate MES line-staging coverage from material requirements loaded into MES and warehouse transfer milestones.

    This is not SAP ATP or plant-wide stock availability. Final receipt is location-specific:
    MARKET→BB for BB departments; PREP receipt for other departments (MI flow).
    """
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no must be a non-empty MES material-dataset order identifier")
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")

    header_rows = _rows(
        """SELECT ORDER_NO, MIN(AUFNR) AS AUFNR, MIN(PART_NO) AS PART_NO,
                  MIN(DEPARTMENT_NO) AS DEPARTMENT_NO,
                  MIN(NEED_DATE) AS NEED_DATE, MIN(REVISED_START_DATE) AS REVISED_START_DATE,
                  MIN(OBJSTATE) AS OBJSTATE,
                  COUNT(DISTINCT AUFNR) AS AUFNR_VARIANTS,
                  COUNT(DISTINCT PART_NO) AS PART_VARIANTS,
                  COUNT(DISTINCT DEPARTMENT_NO) AS DEPARTMENT_VARIANTS
           FROM TRACE.PRODUCTION_PLAN_IFS
           WHERE ORDER_NO = :order_no
           GROUP BY ORDER_NO""",
        {"order_no": order_no}, 1, timeout_ms=20000,
    )
    if not header_rows:
        return {"order_no": order_no, "status": "NOT_FOUND",
                "source": "OEE.TRACE.PRODUCTION_PLAN_IFS",
                "source_semantics": "legacy MES planning object; its name is not an ERP system label",
                "evidence_status": "NO_PLAN_ROW"}

    header = header_rows[0]
    if any(int(header.get(k) or 0) > 1 for k in
           ("AUFNR_VARIANTS", "PART_VARIANTS", "DEPARTMENT_VARIANTS")):
        return {"order_no": order_no, "status": "AMBIGUOUS_ORDER_MAPPING",
                "header": header, "evidence_status": "MULTIPLE_PLAN_IDENTITIES"}

    demand_rows = _rows(
        """SELECT ORDER_NO, PART_NO, COMP_PART_NO, MIN(COMP_PART_DESCR) AS COMP_PART_DESCR,
                  UOM, MAX(OPTIONAL_PART) AS OPTIONAL_PART,
                  SUM(QTY_REQUIRED) AS REQUIRED_QTY, SUM(QTY_ISSUED) AS MES_LOADED_QTY_ISSUED,
                  COUNT(*) AS SOURCE_ROWS, MIN(DUE_DATE) AS COMPONENT_DUE_DATE
           FROM TRACE.IFS_SHOP_MATERIAL_ALLOC
           WHERE ORDER_NO = :order_no AND QTY_REQUIRED > 0
           GROUP BY ORDER_NO, PART_NO, COMP_PART_NO, UOM
           ORDER BY COMP_PART_NO, PART_NO""",
        {"order_no": order_no}, limit, timeout_ms=30000,
    )
    if not demand_rows:
        return {"order_no": order_no, "status": "NO_COMPONENT_DEMAND",
                "header": header, "source": "OEE.TRACE.IFS_SHOP_MATERIAL_ALLOC",
                "source_semantics": "legacy physical table storing material requirements loaded into MES; name retained for database compatibility",
                "evidence_status": "NO_POSITIVE_REQUIREMENTS"}

    transfer_rows = _rows(
        """SELECT ORDER_NO, PART_NO, COMPONENT_PART_NO,
                  SUM(CASE WHEN STATUS = 'RECEIVED' AND FROM_LOCATION = 'MARKET'
                           THEN QUANTITY ELSE 0 END) AS BB_RECEIVED_QTY,
                  SUM(CASE WHEN STATUS = 'RECEIVED' AND FROM_LOCATION = 'PREP'
                           THEN QUANTITY ELSE 0 END) AS MI_RECEIVED_QTY,
                  SUM(CASE WHEN STATUS = 'PICKING' AND FROM_LOCATION = 'WHS'
                           THEN QUANTITY ELSE 0 END) AS WHS_PICKING_QTY,
                  SUM(CASE WHEN STATUS = 'RECEIVED' AND FROM_LOCATION = 'WHS-P'
                           THEN QUANTITY ELSE 0 END) AS IC_RECEIVED_QTY,
                  SUM(CASE WHEN STATUS = 'TRANSFERRED' AND FROM_LOCATION = 'MARKET'
                           THEN QUANTITY ELSE 0 END) AS MARKET_TRANSFERRED_QTY,
                  COUNT(DISTINCT TRANSFER_ID) AS TRANSFER_COUNT,
                  MAX(DATE_OF_TRANSFER) AS LAST_TRANSFER_AT,
                  MAX(DATE_OF_RECEIVE) AS LAST_RECEIVE_AT
           FROM TRACE.WAREHOUSE_TRANSFER
           WHERE ORDER_NO = :order_no
           GROUP BY ORDER_NO, PART_NO, COMPONENT_PART_NO""",
        {"order_no": order_no}, 500, timeout_ms=30000,
    )
    transfers = {
        (str(r.get("PART_NO")), str(r.get("COMPONENT_PART_NO"))): r
        for r in transfer_rows
    }
    bb_flow = str(header.get("DEPARTMENT_NO") or "").upper() in {"V3500", "E3500"}
    details: list[dict[str, Any]] = []
    totals = {"components": 0, "ready": 0, "in_progress": 0, "no_evidence": 0,
              "required_qty_by_uom": {}, "final_received_qty_by_uom": {},
              "gap_qty_by_uom": {}}
    for row in demand_rows:
        key = (str(row.get("PART_NO")), str(row.get("COMP_PART_NO")))
        transfer = transfers.get(key, {})
        required = float(row.get("REQUIRED_QTY") or 0)
        received = float((transfer.get("BB_RECEIVED_QTY") if bb_flow
                          else transfer.get("MI_RECEIVED_QTY")) or 0)
        upstream = {k.lower(): float(transfer.get(k) or 0) for k in
                    ("WHS_PICKING_QTY", "IC_RECEIVED_QTY", "MARKET_TRANSFERRED_QTY")}
        has_upstream = any(value > 0 for value in upstream.values())
        gap = max(required - received, 0.0)
        if received >= required:
            state = "READY_AT_DESTINATION"
            totals["ready"] += 1
        elif received > 0 or has_upstream:
            state = "IN_PROGRESS"
            totals["in_progress"] += 1
        else:
            state = "NO_STAGING_EVIDENCE"
            totals["no_evidence"] += 1
        uom = str(row.get("UOM") or "UNKNOWN")
        totals["components"] += 1
        for bucket, amount in (("required_qty_by_uom", required),
                               ("final_received_qty_by_uom", received),
                               ("gap_qty_by_uom", gap)):
            totals[bucket][uom] = round(totals[bucket].get(uom, 0.0) + amount, 6)
        details.append({
            "part_no": row.get("PART_NO"), "component_part_no": row.get("COMP_PART_NO"),
            "description": row.get("COMP_PART_DESCR"), "uom": uom,
            "optional_part_flag": row.get("OPTIONAL_PART"),
            "required_qty": required, "mes_loaded_qty_issued": float(row.get("MES_LOADED_QTY_ISSUED") or 0),
            "ifs_issued_qty": float(row.get("MES_LOADED_QTY_ISSUED") or 0),  # deprecated compatibility alias; not an ERP source label
            "destination_received_qty": received, "gap_to_destination_qty": gap,
            "upstream_milestone_qty_by_state": upstream,
            "warehouse_transfer_count": int(transfer.get("TRANSFER_COUNT") or 0),
            "last_transfer_at": transfer.get("LAST_TRANSFER_AT"),
            "last_receive_at": transfer.get("LAST_RECEIVE_AT"),
            "component_due_date": row.get("COMPONENT_DUE_DATE"),
            "staging_state": state,
        })
    if totals["no_evidence"] or totals["in_progress"]:
        staging_status = "NOT_READY"
    else:
        staging_status = "READY_AT_DESTINATION"
    return {
        "order_no": order_no, "header": header,
        "readiness_scope": "MES_LINE_STAGING_ONLY",
        "destination_rule": "MARKET→BB receipt" if bb_flow else "PREP receipt (MI flow)",
        "staging_status": staging_status,
        "component_summary": totals,
        "components": details,
        "sources": ["OEE.TRACE.PRODUCTION_PLAN_IFS",
                    "OEE.TRACE.IFS_SHOP_MATERIAL_ALLOC",
                    "OEE.TRACE.WAREHOUSE_TRANSFER"],
        "source_semantics": {"OEE.TRACE.PRODUCTION_PLAN_IFS": "legacy MES planning object; physical name retained",
            "OEE.TRACE.IFS_SHOP_MATERIAL_ALLOC": "legacy physical table storing material requirements loaded into MES; name retained for database compatibility",
            "OEE.TRACE.WAREHOUSE_TRANSFER": "MES warehouse-transfer evidence"},
        "limitations": [
            "Not SAP ATP or plant-wide unrestricted stock availability",
            "PO supply, GR, IQC and ETD/ETA are not included",
            "Intermediate transfer milestones are not added to final receipt; they can represent the same material at different stages",
            "Component quantities are summarized separately by UOM; do not sum unlike units",
            "QTY_ISSUED in the MES-loaded material dataset is reported separately and is not substituted for destination receipt",
            "Current transfer rows may be a state snapshot; historical/cancelled transfer semantics require validation",
        ],
        "evidence_status": "LIVE_ORDER_COMPONENT_AND_WAREHOUSE_JOIN; STAGING_ONLY",
    }
