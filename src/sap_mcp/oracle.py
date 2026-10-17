from __future__ import annotations

from typing import Any

# Explicitly approved SAP objects only. Add objects after validating purpose and access.
SAP_OBJECTS = frozenset({
    "AUFK", "AFKO", "AFPO", "RESB", "EBAN", "EKKO", "EKPO", "EKET", "EKES",
    "EKBE", "LIKP", "LIPS", "QALS", "QAVE", "MATDOC",
    "MARA", "MARC", "MARD", "MCHB", "MBEW", "MSKU", "MSLB",
    "ZFW_SO_REL_DATE", "ZFWVN_PO_SCHED", "ZFWVN_PO_CONF",
    "ZFWVN_PP_WT_PSA3", "ZFWVN_PP_WT_PSA4",
})
SAP_REFERENCE_OBJECTS = frozenset({"VBAK", "VBAP", "VBEP", "VBFA", "PRCD_ELEMENTS", "PLAF", "ACDOCA"})
SAP_METADATA_OBJECTS = SAP_OBJECTS | SAP_REFERENCE_OBJECTS

# Local OEE/TRACE projections whose lineage/columns were inspected in RAG evidence.
# These are not direct SAP HANA tables and must be labeled as replicated/local data.
LOCAL_EVIDENCE_OBJECTS = frozenset({
    "TRACE.MV_PURCHASE_ORDERS",
})

def _identifier(value: str) -> str:
    import re
    value = value.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", value):
        raise ValueError("Invalid SAP object identifier")
    if value not in SAP_OBJECTS:
        raise ValueError("SAP object is not in the approved allowlist")
    return value

def _metadata_identifier(value: str) -> str:
    import re
    name = value.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", name):
        raise ValueError("Invalid SAP object identifier")
    if name not in SAP_METADATA_OBJECTS:
        raise ValueError("SAP object is not in the approved metadata-discovery set")
    return name


def _rows(sql: str, binds: dict[str, Any] | None = None, limit: int = 100, timeout_ms: int = 15000) -> list[dict[str, Any]]:
    """Legacy compatibility wrapper routed through unified MES read-only query."""
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    effective_timeout_ms = min(max(int(timeout_ms), 5000), 60000)
    from mes_mcp.connectors.oracle_mes import read_only_query
    result = read_only_query(sql=sql, binds=binds or {}, limit=limit, timeout_ms=effective_timeout_ms)
    if result.get("error") or result.get("result_status") == "UNVERIFIED":
        raise RuntimeError(str(result.get("error", "Unified MES query returned UNVERIFIED status"))[:500])
    rows = result.get("rows", [])
    if not isinstance(rows, list):
        raise RuntimeError("Unified MES query returned an invalid rows payload")
    return rows


def sap_link_health() -> dict[str, Any]:
    """Check the S4 link through the unified MES query path."""
    import time
    nonce = time.monotonic_ns()
    query = "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
    started = time.perf_counter()
    try:
        rows = _rows(query, {"probe_nonce": nonce}, limit=1, timeout_ms=30000)
        return {"status": "HEALTHY" if rows else "UNVERIFIED", "reachable": bool(rows),
                "link": "S4", "query": query,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "result": rows[0] if rows else None, "mode": "read_only",
                "note": "A failed/empty probe does not prove permanent outage."}
    except Exception as exc:
        return {"status": "UNVERIFIED", "reachable": False, "link": "S4", "query": query,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "error_type": type(exc).__name__, "error_message": str(exc)[:500],
                "mode": "read_only", "note": "Probe failed; do not infer permanent outage."}


def connection_status() -> dict[str, Any]:
    import time
    nonce = time.monotonic_ns()
    query = "SELECT 1 AS REACHABLE FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
    try:
        rows = _rows(query, {"probe_nonce": nonce}, limit=1, timeout_ms=30000)
        return {"status": "HEALTHY" if rows else "UNVERIFIED", "reachable": bool(rows),
                "link": "S4", "schema": "SAPSR3", "query": query, "mode": "read_only"}
    except Exception as exc:
        return {"status": "UNVERIFIED", "reachable": False, "link": "S4", "schema": "SAPSR3",
                "query": query, "mode": "read_only", "error_type": type(exc).__name__,
                "error_message": str(exc)[:500]}


def object_columns(object_name: str, timeout_ms: int = 60000) -> list[dict[str, Any]]:
    name = _metadata_identifier(object_name)
    return _rows("""SELECT OWNER, TABLE_NAME, COLUMN_ID, COLUMN_NAME, DATA_TYPE,
                         DATA_LENGTH, DATA_PRECISION, DATA_SCALE, NULLABLE
                  FROM ALL_TAB_COLUMNS@S4
                  WHERE OWNER = 'SAPSR3' AND TABLE_NAME = :name
                  ORDER BY COLUMN_ID""", {"name": name}, limit=300, timeout_ms=timeout_ms)

def custom_po_source_metadata(timeout_ms: int = 60000) -> dict[str, Any]:
    """Inspect dictionary columns/comments for the two custom PO source objects through S4."""
    timeout_ms = min(max(int(timeout_ms), 5000), 60000)
    objects = ("ZFWVN_PO_SCHED", "ZFWVN_PO_CONF")
    results: dict[str, Any] = {}
    for name in objects:
        safe_name = _identifier(name)
        try:
            columns = _rows("""SELECT c.OWNER, c.TABLE_NAME, c.COLUMN_ID, c.COLUMN_NAME,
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


def object_inventory(names: list[str] | None = None, timeout_ms: int = 60000) -> dict[str, Any]:
    """Inspect allowlisted objects individually so one slow remote lookup cannot fail a batch."""
    timeout_ms = min(max(int(timeout_ms), 5000), 60000)
    selected = [_metadata_identifier(x) for x in (sorted(SAP_METADATA_OBJECTS) if names is None else names)]
    if not selected:
        raise ValueError("At least one SAP object is required")
    if len(selected) > 10:
        raise ValueError("Request at most 10 objects per call")
    results: list[dict[str, Any]] = []
    for name in selected:
        try:
            rows = _rows("""SELECT OWNER, OBJECT_NAME, OBJECT_TYPE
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
    """Read SAP RESB demand only after a live-verified MES order-to-AUFNR bridge.

    SAP_SHOP_ORDERS is the custom MES/SAP bridge and is intentionally retained.
    This never queries IFS-named legacy allocation objects. SAP RESB demand,
    MES actual issue, PO projection and line staging remain separate evidence.
    """
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no must be a non-empty MES order identifier")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    bridge = _rows("""SELECT ORDER_NO, AUFNR, WERKS, NEED_DATE, PART_NO
                     FROM TRACE.SAP_SHOP_ORDERS
                     WHERE ORDER_NO = :order_no AND ROWNUM <= 2""",
                   {"order_no": order_no}, limit=2, timeout_ms=15000)
    aufnrs = sorted({str(row.get("AUFNR", "")).strip() for row in bridge if row.get("AUFNR")})
    if len(aufnrs) != 1:
        return {
            "order_no": order_no, "order_no_semantics": "MES ORDER_NO",
            "source": None, "candidate_source": "SAPSR3.RESB@S4",
            "candidate_source_status": "UNVERIFIED_BRIDGE" if bridge else "NO_BRIDGE_ROW",
            "bridge_source": "TRACE.SAP_SHOP_ORDERS", "bridge_rows": bridge,
            "rows": [], "returned": 0, "truncated_or_limited": False,
            "evidence_status": "UNVERIFIED_SOURCE_EXCLUDED",
            "reason": "A unique live MES ORDER_NO to SAP AUFNR bridge was not established; RESB was not queried.",
            "interpretation": "No demand rows here means the bridge was not proven, not zero demand.",
        }
    aufnr = aufnrs[0]
    rows = _rows("""SELECT MANDT, AUFNR, RSNUM, RSPOS, MATNR,
                              LTRIM(MATNR, '0') AS COMP_PART_NO,
                              WERKS AS PLANT, BDTER AS NEED_DATE,
                              BDMNG AS REQUIRED_QTY, ENMNG AS WITHDRAWN_QTY,
                              GREATEST(NVL(BDMNG, 0) - NVL(ENMNG, 0), 0) AS OPEN_QTY,
                              MEINS AS UOM, XLOEK AS DELETION_FLAG,
                              KZEAR AS FINAL_ISSUE_FLAG
                       FROM SAPSR3.RESB@S4
                       WHERE MANDT = :mandt AND AUFNR = :aufnr
                       ORDER BY BDTER, MATNR, RSNUM, RSPOS""",
                    {"mandt": "500", "aufnr": aufnr}, limit=limit, timeout_ms=30000)
    active = [row for row in rows if str(row.get("DELETION_FLAG") or "").strip() == ""]
    return {
        "order_no": order_no, "order_no_semantics": "MES ORDER_NO bridged to SAP AUFNR",
        "source": "SAPSR3.RESB@S4", "bridge_source": "TRACE.SAP_SHOP_ORDERS",
        "bridge": bridge[0], "sap_aufnr": aufnr, "candidate_source_status": "VERIFIED",
        "rows": active, "raw_rows_returned": len(rows), "returned": len(active),
        "truncated_or_limited": len(rows) == limit,
        "evidence_status": "VERIFIED_LIVE_RESB_ROWS" if rows else "VERIFIED_QUERY_NO_ROWS",
        "quantity_semantics": "BDMNG=required; ENMNG=withdrawn; OPEN_QTY=max(BDMNG-ENMNG,0). Preserve UOM and reservation item grain.",
        "excluded_rows": len(rows) - len(active),
        "interpretation": "A completed bounded RESB query with no active rows is distinct from an unverified query; zero open quantity is not proof of material readiness.",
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
            "reason": "SAP RESB demand is joined only through the live-verified TRACE.SAP_SHOP_ORDERS bridge; staging, allocation, GR/IQC and need-date supply coverage remain separate evidence.",
            "excluded_claims": ["no plant-wide READY/SHORTAGE conclusion", "no ETD/ETA inference from WANTEDDATE",
                               "no PO-to-order allocation by material number alone"]}

def order_material_staging_readiness(order_no: str, limit: int = 300) -> dict[str, Any]:
    """Report staging as UNVERIFIED until an approved component-demand source is available.

    The previous implementation depended on IFS-named legacy planning/demand
    objects, which are prohibited by Admin Rule. No such object is queried here.
    Transfer milestones alone cannot establish a component-level readiness gap.
    """
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no must be a non-empty MES order identifier")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    return {
        "order_no": order_no,
        "status": "UNVERIFIED",
        "staging_status": "UNVERIFIED",
        "readiness_scope": "MES_LINE_STAGING_ONLY",
        "component_demand_status": "UNVERIFIED_SOURCE_EXCLUDED",
        "components": [],
        "component_summary": {},
        "sources_queried": [],
        "evidence_status": "UNVERIFIED_SOURCE_EXCLUDED",
        "reason": "The current implementation cannot safely calculate component-level staging without a verified, approved demand source. Legacy IFS-named sources were not queried.",
        "limitations": [
            "An empty components list is not evidence of zero demand or zero staging activity",
            "No READY_AT_DESTINATION or NOT_READY conclusion is made",
            "Transfer milestones alone do not prove the required quantity, order allocation, or current material readiness",
            "SAP RESB remains a candidate source until metadata, key bridge, UOM and bounded live rows are verified",
        ],
    }
