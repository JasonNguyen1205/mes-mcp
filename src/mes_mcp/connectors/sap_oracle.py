from __future__ import annotations

import contextlib
import datetime
import os
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Iterator

from ..query_timeout import is_sap_s4_db_link_query, is_dual_s4_query, validate_query_timeout_ms

# Explicit SAP business-row query allowlist. Object syntax validation alone
# never grants query access. SAP metadata-only candidates are kept in a separate
# allowlist and do not inherit business-row authorization.
SAP_OBJECTS = frozenset({
    "AUFK", "AFKO", "AFPO", "AFRU", "AFVC", "RESB", "EBAN", "EBKN", "EKKO", "EKPO", "EKET", "EKES", "EKKN",
    # Narrow audit-history access authorized 2026-11-27 for exact PO/PR change reconciliation;
    # runtime queries must remain filtered by client, object class, object ID and changed fields.
    "CDHDR", "CDPOS",
    "EKBE", "LIKP", "LIPS", "QALS", "QAVE", "MATDOC", "MKPF", "MSEG", "T156T", "T006", "T006A", "TQ07", "T460A", "T460T",
    "MARA", "MAKT", "MARC", "MARD", "MARM", "MCHB", "MBEW", "MSKU", "MSLB", "MSKA", "MSPR", "MKOL",
    "MAST", "MKAL", "STKO", "STAS", "STPO",
    # BOM validation sources: engineering-change master/object assignment and BOM status customizing.
    # Live SAP DDIC verified 2026-12-15; query-time guards require exact client/key filters.
    "AENR", "AEOI", "T415S", "T415T", "T419S", "T419T", "TCC01",
    "VBAK", "VBAP", "VBEP", "VBFA", "PRCD_ELEMENTS", "PLAF", "ACDOCA",
    "QPCT", "QPAC", "QPAM", "QAMB",
    # Additional QM/status discovery candidates requested for the expanded list.
    # Membership is not proof of live object existence or verified DDIC fields.
    "QBFA", "QAPL", "QAUF", "QMEL", "QMMA", "QPLM", "QPRU",
    "MDKP", "MDTB", "MDVM", "MDVL", "PBED", "PBIM", "T001W", "T438T",
    "ZFW_SO_REL_DATE", "ZFWVN_PO_SCHED", "ZFWVN_PO_CONF",
    "ZFWVN_PP_WT_PSA3", "ZFWVN_PP_WT_PSA4", "ZTB_PPDS_HISTORY",
})

# Provenance sets retain which candidates came from supplied references and
# which are S/4 compatibility predecessors. A candidate is business-queryable
# only when it is also present in SAP_OBJECTS (or SAP_NAMESPACED_OBJECTS below).
# Metadata visibility and reference provenance never grant row-query access.
SAP_REFERENCE_OBJECTS = frozenset({
    "AFRU", "VBAK", "VBAP", "VBEP", "VBFA", "PRCD_ELEMENTS", "PLAF", "ACDOCA",
    "QPCT", "QPAC", "QPAM", "TQ07", "QAMB", "T000", "T460A", "T460T",
})
SAP_COMPATIBILITY_OBJECTS = frozenset({"MKPF", "MSEG"})
# Metadata-only customer master lookup, authorized for schema discovery without
# granting KNA1 business-row access through the SAP object inventory.
SAP_METADATA_ONLY_OBJECTS = frozenset({"KNA1"})
# Metadata helpers have a separate, stricter allowlist; dictionary/catalog
# sources remain metadata-only and require table/object-name binds.
SAP_NAMESPACED_OBJECTS = frozenset({"/SCWM/AQUA", "/SCWM/TMAPSTLOC", "/SAPAPO/MATKEY", "/SAPAPO/MATMAP", "/SAPAPO/AHT_TRCO", "/SCWM/TCAT", "/SCWM/TCATGT", "/SCWM/QUAN", "/SCWM/ORDIM_C", "/SCWM/ORDIM_L"})
SAP_METADATA_OBJECTS = SAP_OBJECTS | SAP_REFERENCE_OBJECTS | SAP_COMPATIBILITY_OBJECTS | SAP_METADATA_ONLY_OBJECTS | SAP_NAMESPACED_OBJECTS

# Short-lived, process-local metadata cache. Metadata is technical and changes
# infrequently, but must not be held indefinitely across SAP transports. Keep the
# source/cursor/page size in the key and bound memory use.
_DDIC_CACHE_TTL_SECONDS = 60.0
_DDIC_CACHE_MAX_ENTRIES = 256
# key = (object_name, metadata_source, after_column_id, page_size)
_ddic_cache: OrderedDict[tuple[str, str, int, int], tuple[float, Any]] = OrderedDict()


def _cache_get(key: tuple[str, str, int, int]) -> Any | None:
    """Return a fresh cached metadata page, or ``None`` on miss/expiry."""
    entry = _ddic_cache.get(key)
    if entry is None:
        return None
    inserted_at, value = entry
    if time.monotonic() - inserted_at >= _DDIC_CACHE_TTL_SECONDS:
        _ddic_cache.pop(key, None)
        return None
    _ddic_cache.move_to_end(key)
    return value


def _cache_put(key: tuple[str, str, int, int], value: Any) -> None:
    """Cache only successful metadata pages with a short TTL and bounded size."""
    _ddic_cache[key] = (time.monotonic(), value)
    _ddic_cache.move_to_end(key)
    while len(_ddic_cache) > _DDIC_CACHE_MAX_ENTRIES:
        _ddic_cache.popitem(last=False)


# Local OEE/TRACE projections whose lineage/columns were inspected in RAG evidence.
# These are not direct SAP HANA tables and must be labeled as replicated/local data.
LOCAL_EVIDENCE_OBJECTS = frozenset({
    "TRACE.MV_PURCHASE_ORDERS",
})

def _query_identifier(value: str) -> str:
    """Validate an object against the explicit SAP business-row allowlist."""
    name = value.strip().upper().replace('"', "")
    if not name:
        raise ValueError("SAP object identifier is required")
    if name in SAP_NAMESPACED_OBJECTS:
        return name
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", name):
        raise ValueError("Invalid SAP object identifier")
    if name in {"SYS", "SYSTEM"} or name.startswith(("SYS_", "SYSTEM_")):
        raise ValueError("Oracle SYS/SYSTEM objects are excluded from SAP business queries")
    if "IFS" in name:
        raise ValueError("Excluded legacy-named SAP objects are not queryable")
    if name not in SAP_OBJECTS:
        raise ValueError(f"SAP object '{name}' is not in the approved business-query allowlist")
    return name


def _identifier(value: str) -> str:
    """Validate a SAPSR3 business object against the explicit allowlist."""
    return _query_identifier(value)

def _sap_material_key(value: str) -> str:
    """Normalize numeric SAP material IDs to the live 18-character internal key."""
    material = str(value or "").strip()
    if material.isdigit() and len(material) < 18:
        return material.zfill(18)
    return material


def _metadata_identifier(value: str) -> str:
    """Validate a SAP object name for dictionary-only metadata discovery."""
    name = value.strip().upper().replace('"', "")
    if name not in SAP_NAMESPACED_OBJECTS and not re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", name):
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
    if is_sap_s4_db_link_query(sql):
        effective_timeout_ms = validate_query_timeout_ms(sql, timeout_ms)
    else:
        # Preserve the legacy 60-second clamp for non-DB-link local projections.
        # DUAL@S4 probes are capped by query_timeout policy (DUAL_S4_CAP_MS).
        effective_timeout_ms = min(max(int(timeout_ms), 5000), 60_000) if not is_dual_s4_query(sql) else timeout_ms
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


# Sap session helper for the mining worker -----------------------------------

@dataclass(frozen=True)
class SapSession:
    """Thin wrapper around a direct Oracle DB connection so the mining
    worker can call ``session.oracle_conn.cursor()``.

    The mining worker (MinerWorker.mine_object) expects an object whose
    .oracle_conn attribute is an oracledb.Connection capable of creating a
    cursor.  This function provides that without adding a separate pool:
    the mining worker runs as a one-shot scan so a single connection is
    sufficient.
    """
    oracle_conn: Any  # oracledb.Connection


@contextlib.contextmanager
def _get_sap_session() -> Iterator[SapSession]:
    """Open a direct Oracle DB connection to the SAP S/4 system and yield it.

    Uses the same environment variables as the unified MES connector:
    DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_SERVICE.

    Context manager ensures the connection is always closed on exit,
even if mining fails or raises an exception mid-scan.
    """
    user = os.environ.get("DB_USER")
    password = os.environ.get("DB_PASSWORD")
    host = os.environ.get("DB_HOST") or "localhost"
    port = int(os.environ.get("DB_PORT") or "1521")
    service = os.environ.get("DB_SERVICE", "")

    if not user or not password:
        raise RuntimeError(
            "DB_USER and DB_PASSWORD must be set for SAP mining sessions"
        )

    dsn = f"{host}:{port}/{service}" if service else f"{host}:{port}"

    try:
        import oracledb  # noqa: PLC0415
    except ImportError as exc:
        raise RuntimeError("oracledb is required for SAP mining sessions") from exc

    conn = None
    try:
        conn = oracledb.connect(
            user=user,
            password=password,
            dsn=dsn,
        )
    except Exception as exc:
        raise RuntimeError(f"Failed to connect to SAP S/4 DB (DSN={dsn}): {exc}") from exc

    yield SapSession(oracle_conn=conn)

    try:
        if conn is not None and conn.is_closed:
            conn.close()
    except Exception:
        pass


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
        r'\b(?:FROM|JOIN)\s+((?:[A-Z][A-Z0-9_$#]*\.)?(?:"/[A-Z0-9_$#]+/[A-Z0-9_$#]+"|[A-Z][A-Z0-9_$#]*))'
        r'\s*@\s*"?([A-Z][A-Z0-9_$#]*)"?',
        inspected,
    )
    if not source_refs:
        raise ValueError("SAP query must reference an approved remote object through @S4")
    metadata_sources = {"ALL_TAB_COLUMNS", "ALL_TABLES", "ALL_VIEWS", "ALL_COL_COMMENTS", "ALL_OBJECTS"}
    sap_ddic_metadata_sources = {"DD03L", "DD02L", "DD02T", "DD03T", "DD04L", "DD04T", "DD07L", "DD07T"}
    for source_ref, link_name in source_refs:
        source_ref = source_ref.replace('"', "")
        source_name = source_ref.split(".")[-1]
        if link_name != "S4":
            raise ValueError("SAP query sources must use the approved @S4 database link")
        if source_name in sap_ddic_metadata_sources:
            if source_ref != f"SAPSR3.{source_name}":
                raise ValueError("SAP DDIC metadata sources must be schema-qualified as SAPSR3.<dictionary_table>")
            ddic_filter = {
                "DD03L": "TABNAME", "DD02L": "TABNAME", "DD02T": "TABNAME", "DD03T": "TABNAME",
                "DD04L": "ROLLNAME", "DD04T": "ROLLNAME", "DD07L": "DOMNAME", "DD07T": "DOMNAME",
            }[source_name]
            supplied_binds = {str(key).upper() for key in (binds or {})}
            filter_match = re.search(rf"\b{ddic_filter}\s*=\s*:([A-Z][A-Z0-9_]*)\b", inspected, re.IGNORECASE)
            if not filter_match or filter_match.group(1).upper() not in supplied_binds:
                raise ValueError(f"SAP DDIC metadata queries require a bound {ddic_filter} filter")
            if source_name in {"DD04T", "DD07T"}:
                language_match = re.search(r"\bDDLANGUAGE\s*=\s*:([A-Z][A-Z0-9_]*)\b", inspected, re.IGNORECASE)
                if not language_match or language_match.group(1).upper() not in supplied_binds:
                    raise ValueError(f"{source_name} requires a bound DDLANGUAGE filter")
        if source_name in metadata_sources or source_name in sap_ddic_metadata_sources:
            continue
        required_scope = {
            "AENR": ("MANDT", "AENNR"),
            "AEOI": ("MANDT", "AENNR", "AETYP", "OBJKT"),
            "T415S": ("MANDT", "STLST"),
            "T415T": ("MANDT", "SPRAS", "STLST"),
            "T419S": ("MANDT", "AENST"),
            "T419T": ("MANDT", "SPRAS", "AENST"),
            "TCC01": ("AETYP",),
        }.get(source_name, ())
        supplied_binds = {str(key).upper() for key in (binds or {})}
        for column in required_scope:
            match = re.search(rf"\b{column}\s*=\s*:([A-Z][A-Z0-9_]*)\b", inspected)
            if not match or match.group(1).upper() not in supplied_binds:
                raise ValueError(f"SAPSR3.{source_name}@S4 requires a bound {column} filter")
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




def warehouse_managed_stock_evidence(
    material_no: str,
    plant: str,
    storage_location: str,
    batch: str | None = None,
    limit: int = 100,
    after_cursor: str | None = None,
) -> dict[str, Any]:
    """Read bounded raw EWM stock evidence; never infer stock eligibility.

    Resolve the current client logical system through T000 before selecting
    /SCWM/TMAPSTLOC mappings. Resolve product identity from MARA.SCM_MATID_GUID16
    and compare RAW16 directly with /SCWM/AQUA.MATID; do not infer identity from
    an ad-hoc base64 encoding. Missing or ambiguous mapping remains UNVERIFIED.
    Cursor format: 64 hexadecimal characters = GUID_PARENT (32) + GUID_STOCK (32).
    """
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip()
    sloc = str(storage_location or "").strip()
    batch_value = str(batch or "").strip()
    if not all((material, plant_value, sloc)):
        return {"status": "UNVERIFIED", "error": "material_no, plant and storage_location are required", "rows": []}
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        return {"status": "UNVERIFIED", "error": "limit must be between 1 and 200", "rows": []}
    cursor_parent = cursor_stock = None
    if after_cursor is not None:
        if not re.fullmatch(r"[0-9A-Fa-f]{64}", after_cursor):
            return {"status": "UNVERIFIED", "error": "after_cursor must be 64 hex characters (GUID_PARENT + GUID_STOCK)", "rows": []}
        cursor_parent, cursor_stock = after_cursor[:32].upper(), after_cursor[32:].upper()

    sources = ["SAPSR3.\"/SCWM/TMAPSTLOC\"@S4", "SAPSR3.T000@S4", "SAPSR3.MARA@S4", "SAPSR3.\"/SCWM/AQUA\"@S4"]
    expected_fields = {
        "/SCWM/TMAPSTLOC": ["MANDT", "PLANT", "STGE_LOC", "LGNUM", "LOGSYS"],
        "T000": ["MANDT", "LOGSYS"],
        "MARA": ["MANDT", "MATNR", "SCM_MATID_GUID16"],
        "/SCWM/AQUA": ["MANDT", "LGNUM", "MATID", "CHARG", "GUID_PARENT", "GUID_STOCK"],
    }
    schema = verify_sap_reference_schema(
        objects=list(expected_fields), expected_fields=expected_fields, timeout_ms=30000
    )
    schema_by_object = {str(row.get("object")): row for row in schema.get("results", [])}
    if any(schema_by_object.get(name, {}).get("status") != "VERIFIED_FIELDS" for name in expected_fields):
        return {
            "status": "UNVERIFIED_SCHEMA", "rows": [], "source": sources,
            "schema_evidence": schema.get("results", []), "query_errors": [],
            "read_only": True,
            "note": "EWM mapping, client logical-system, MARA GUID16 or AQUA key fields are not fully verified; no stock query was executed.",
        }
    try:
        warehouse_rows = _sap_rows(
            'SELECT M.MANDT, M.PLANT, M.STGE_LOC, M.LGNUM, M.LOGSYS, M.AVLGRP '
            'FROM SAPSR3."/SCWM/TMAPSTLOC"@S4 M '
            'JOIN SAPSR3.T000@S4 C ON C.MANDT = M.MANDT AND C.LOGSYS = M.LOGSYS '
            'WHERE M.MANDT = :mandt AND M.PLANT = :plant AND M.STGE_LOC = :stge_loc '
            'ORDER BY M.LGNUM',
            {"mandt": "500", "plant": plant_value, "stge_loc": sloc}, limit=20, timeout_ms=30000,
        )
        warehouse_ids = sorted({str(r.get("LGNUM") or r.get("lgnum") or "").strip() for r in warehouse_rows} - {""})
        if not warehouse_ids:
            return {"status": "NOT_FOUND_IN_SCOPE" if warehouse_rows == [] else "UNVERIFIED", "rows": [], "source": sources[:1], "query_errors": [], "scope": {"mandt": "500", "plant": plant_value, "storage_location": sloc}, "note": "No warehouse mapping returned for this exact plant/storage-location scope; this does not prove global absence."}

        material_rows = _sap_rows(
            "SELECT MANDT, MATNR, RAWTOHEX(SCM_MATID_GUID16) AS MATID_HEX "
            "FROM SAPSR3.MARA@S4 WHERE MANDT = :mandt AND MATNR = :matnr ORDER BY MATNR",
            {"mandt": "500", "matnr": _sap_material_key(material)},
            limit=2, timeout_ms=30000,
        )
        matid_hexes = sorted({
            str(row.get("MATID_HEX") or row.get("matid_hex") or "").strip().upper()
            for row in material_rows
            if str(row.get("MATID_HEX") or row.get("matid_hex") or "").strip()
        })
        if len(matid_hexes) != 1 or not re.fullmatch(r"[0-9A-F]{32}", matid_hexes[0]):
            return {
                "status": "UNVERIFIED", "rows": [], "source": sources[:3],
                "query_errors": [], "material_mapping_rows": len(material_rows),
                "matid_candidates": matid_hexes[:10],
                "note": "MARA.SCM_MATID_GUID16 did not resolve to exactly one RAW16 GUID; no stock-zero conclusion is allowed.",
            }
        matid_hex = matid_hexes[0]

        lg_binds = {f"lgnum_{i}": value for i, value in enumerate(warehouse_ids)}
        lg_slots = ", ".join(f":lgnum_{i}" for i in range(len(warehouse_ids)))
        cursor_clause = ""
        if cursor_parent is not None and cursor_stock is not None:
            cursor_clause = " AND (a.GUID_PARENT > HEXTORAW(:cursor_parent) OR (a.GUID_PARENT = HEXTORAW(:cursor_parent) AND a.GUID_STOCK > HEXTORAW(:cursor_stock)))"
            lg_binds.update({"cursor_parent": cursor_parent, "cursor_stock": cursor_stock})
        batch_clause = " AND a.CHARG = :batch" if batch_value else ""
        sql = (
            'SELECT RAWTOHEX(a.GUID_PARENT) AS GUID_PARENT_HEX, RAWTOHEX(a.GUID_STOCK) AS GUID_STOCK_HEX, '
            'a.LGNUM, a.LGTYP, a.LGPLA, RAWTOHEX(a.MATID) AS MATID_HEX, RAWTOHEX(a.BATCHID) AS BATCHID_HEX, '
            'a.CAT, a.CHARG, a.QUAN, a.UNIT, a.STOCK_DOCCAT, a.STOCK_DOCNO, a.STOCK_ITMNO, '
            'a.VFDAT, a.WDATU, a.INSPTYP, a.INSPID '
            'FROM SAPSR3."/SCWM/AQUA"@S4 a '
            f'WHERE a.MANDT = :mandt AND a.LGNUM IN ({lg_slots}) AND RAWTOHEX(a.MATID) = :matid_hex'
            + batch_clause + cursor_clause + ' ORDER BY a.GUID_PARENT, a.GUID_STOCK'
        )
        lg_binds.update({"mandt": "500", "matid_hex": matid_hex})
        if batch_value:
            lg_binds["batch"] = batch_value
        fetched = _sap_rows(sql, lg_binds, limit=limit + 1, timeout_ms=60000)
        has_more = len(fetched) > limit
        rows = fetched[:limit]
        next_cursor = None
        if has_more and rows:
            last = rows[-1]
            parent_hex = str(last.get("GUID_PARENT_HEX") or last.get("guid_parent_hex") or "").upper()
            stock_hex = str(last.get("GUID_STOCK_HEX") or last.get("guid_stock_hex") or "").upper()
            if re.fullmatch(r"[0-9A-F]{32}", parent_hex) and re.fullmatch(r"[0-9A-F]{32}", stock_hex):
                next_cursor = parent_hex + stock_hex
            else:
                return {"status": "UNVERIFIED", "rows": rows, "source": sources, "error": "Could not form a validated keyset cursor", "page_may_be_incomplete": True}
        # MARA.SCM_MATID_GUID16 and AQUA.MATID are both RAW16; compare their exact hex representations.
        mismatches = [r for r in rows if str(r.get("MATID_HEX") or r.get("matid_hex") or "").upper() != matid_hex]
        if mismatches:
            return {"status": "UNVERIFIED", "rows": rows, "source": sources, "error": "MARA SCM_MATID_GUID16 did not match returned EWM RAW16 key", "page_may_be_incomplete": has_more}
        if not rows:
            return {"status": "VERIFIED_SCOPE_NO_QUANTS", "rows": [], "rows_returned": 0, "source": sources, "database_link": "S4", "client": "500", "scope": {"material_no": material, "plant": plant_value, "storage_location_mapping_input": sloc, "batch": batch_value or None, "warehouse_numbers": warehouse_ids, "quant_grain": "warehouse-level; /SCWM/AQUA has no LGORT column"}, "material_mapping": {"source": "SAPSR3.MARA@S4.SCM_MATID_GUID16", "matid_raw16_hex": matid_hex, "comparison": "RAW16 identity against RAWTOHEX(AQUA.MATID)"}, "page_may_be_incomplete": False, "page_exhausted": True, "next_cursor": None, "query_errors": [], "read_only": True, "note": "No EWM quant rows matched the exact material GUID and mapped warehouse(s), with the optional batch filter if supplied. /SCWM/AQUA has no LGORT column, so storage_location is a mapping input rather than a direct quant-level location filter. This is scoped absence only."}
        return {
            "status": "VERIFIED_ROWS", "rows": rows, "rows_returned": len(rows),
            "source": sources, "database_link": "S4", "client": "500", "scope": {"material_no": material, "plant": plant_value, "storage_location_mapping_input": sloc, "batch": batch_value or None, "warehouse_numbers": warehouse_ids, "quant_grain": "warehouse-level; /SCWM/AQUA has no LGORT column"},
            "material_mapping": {"source": "SAPSR3.MARA@S4.SCM_MATID_GUID16", "matid_raw16_hex": matid_hex, "comparison": "RAW16 identity against RAWTOHEX(AQUA.MATID)"},
            "page_may_be_incomplete": has_more, "page_exhausted": not has_more, "next_cursor": next_cursor,
            "read_only": True, "query_errors": [], "interpretation": "Raw EWM quant evidence only. AQUA is warehouse-level and has no LGORT column; storage_location selects the TMAPSTLOC mapping but does not directly filter quant rows. CAT, inspection fields and quantity do not by themselves prove order allocation or Material Readiness. Empty results are scoped only to mapped warehouse(s) and exact filters."}
    except Exception as exc:
        return {"status": "UNVERIFIED", "rows": [], "source": sources, "error_type": type(exc).__name__, "error": str(exc)[:500], "query_errors": [{"error_type": type(exc).__name__, "message": str(exc)[:500]}], "read_only": True, "note": "Query error is inconclusive; it is not evidence of zero stock."}


# ---------------------------------------------------------------------------
# EWM warehouse stock category → quant → MATDOC evidence chain (MR 83835 §12)
# ---------------------------------------------------------------------------

def _fixed_ddic_verify(
    table_name: str,
    required_columns: list[str],
    timeout_ms: int = 30_000,
) -> dict[str, Any]:
    """Run a fixed-purpose DDIC verification for an exact SAP object via live-DDIC."""
    safe_name = table_name.strip().upper()
    if not re.fullmatch(r"/[A-Z0-9_]+/[A-Z0-9_]+", safe_name) and not re.fullmatch(r"[A-Z][A-Z0-9_$#]{1,30}", safe_name):
        return {"object": table_name, "status": "UNVERIFIED_SCHEMA", "error": "Invalid DDIC object name format"}
    try:
        columns = _sap_rows(
            """SELECT f.FIELDNAME AS COLUMN_NAME, f.POSITION AS COLUMN_ID
               FROM SAPSR3.DD03L@S4 f WHERE f.TABNAME = :tabname AND f.AS4LOCAL = 'A' ORDER BY f.POSITION""",
            {"tabname": safe_name}, limit=200, timeout_ms=timeout_ms,
        )
    except Exception as exc:
        return {"object": table_name, "status": "UNVERIFIED_SCHEMA", "error_type": type(exc).__name__, "error": str(exc)[:500]}
    if not columns:
        return {"object": table_name, "status": "UNVERIFIED_SCHEMA", "note": "DDIC returned zero rows"}
    found_cols = {str(col.get("COLUMN_NAME") or col.get("column_name") or "").upper() for col in columns}
    missing = [c for c in required_columns if c.upper() not in found_cols]
    if missing:
        return {"object": table_name, "status": "UNVERIFIED_SCHEMA", "verified_fields": sorted(found_cols), "missing_fields": sorted(missing)}
    return {"object": table_name, "status": "VERIFIED_FIELDS", "verified_columns": sorted(found_cols)}


def sap_warehouse_stock_category_document_link_evidence(
    material_no: str,
    plant: str,
    storage_location: str,
    batch: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip()
    sloc = str(storage_location or "").strip()
    batch_value = str(batch or "").strip() if batch is not None else ""

    if not all((material, plant_value, sloc)):
        return {"status": "UNVERIFIED", "rows": [], "read_only": True, "error": "material_no, plant and storage_location are required"}
    if not plant_value.isdigit() or len(plant_value) > 4:
        return {"status": "UNVERIFIED", "rows": [], "read_only": True, "error": "plant must be a numeric string of 1-4 characters"}
    if batch is not None and (len(batch) < 1 or len(batch) > 40):
        return {"status": "UNVERIFIED", "rows": [], "read_only": True, "error": "batch must be between 1-40 characters when provided"}
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        return {"status": "UNVERIFIED", "rows": [], "read_only": True, "error": "limit must be between 1 and 100"}

    aqua_result = warehouse_managed_stock_evidence(material, plant_value, sloc, batch or None, limit=limit)
    if aqua_result.get("status") == "UNVERIFIED_SCHEMA":
        return {**{k: v for k, v in aqua_result.items() if k != "rows"}, "rows": [], "read_only": True,
                "note": "AQUA seed did not complete; no quant rows available to continue.", "sources_included": ["/SCWM/AQUA"]}

    aqua_rows = aqua_result.get("rows", [])
    if not aqua_rows:
        return {**{k: v for k, v in aqua_result.items() if k != "status"}, "status": "VERIFIED_SCOPE_NO_QUANTS",
                "read_only": True, "sources_included": ["/SCWM/AQUA"], "note": "No AQUA quant rows returned."}

    tc_schema_status = _fixed_ddic_verify("/SCWM/TCAT", ["MANDT","LGNUM","CAT","CATGRPR","CATGRPQ","AVLGRP","CATLOCN","CAT_ROLE"], timeout_ms=30_000)

    tcab_ids: set[tuple[str, str]] = set()
    for row in aqua_rows:
        lgnum = str(row.get("LGNUM") or row.get("lgnum") or "").strip()
        cat_val = str(row.get("CAT") or row.get("cat") or "").strip()
        if lgnum and cat_val:
            tcab_ids.add((lgnum, cat_val))

    query_errors: list[dict] = []
    for (lgnum, cat_val) in sorted(tcab_ids):
        try:
            _sap_rows(
                "SELECT MANDT,LGNUM,CAT FROM SAPSR3." + "/SCWM/TCAT" + "@S4 t WHERE t.MANDT=:m AND t.LGNUM=:lg AND t.CAT=:c",
                {"m": "500", "lg": lgnum, "c": cat_val}, limit=10, timeout_ms=30_000,
            )
        except Exception as exc:
            query_errors.append({"source": "/SCWM/TCAT", "lgnum": lgnum, "cat": cat_val, "error_type": type(exc).__name__})

    quan_rows_by_stock: dict[str, list[dict]] = {}
    for row in aqua_rows:
        stock_hex = str(row.get("GUID_STOCK_HEX") or row.get("guid_stock_hex") or "").strip().upper()
        parent_hex = str(row.get("GUID_PARENT_HEX") or row.get("guid_parent_hex") or "").strip().upper()
        lgnum_val = str(row.get("LGNUM") or row.get("lgnum") or "").strip()
        if not stock_hex:
            continue
        try:
            quan_result = _sap_rows(
                "SELECT RAWTOHEX(GUID_STOCK) AS GS FROM SAPSR3." + "/SCWM/QUAN" + "@S4 q WHERE q.MANDT=:m AND q.GUID_PARENT=HEXTORAW(:p) AND q.GUID_STOCK=HEXTORAW(:s)",
                {"m": "500", "p": parent_hex, "s": stock_hex}, limit=10, timeout_ms=30_000,
            )
            quan_rows_by_stock.setdefault(stock_hex, list(quan_result))
        except Exception as exc:
            query_errors.append({"source": "/SCWM/QUAN", "lgnum": lgnum_val, "guid_stock": stock_hex, "error_type": type(exc).__name__})

    ordim_c_rows: list[dict] = []
    ordim_l_rows: list[dict] = []
    matdoc_rows: list[dict] = []
    seen_keys: set[tuple] = set()

    for stock_hex, quans in quan_rows_by_stock.items():
        lgnum_val = str(aqua_rows[0].get("LGNUM") or aqua_rows[0].get("lgnum") or "").strip()
        matid_h = str(quans[0].get("matid") if quans else "").strip().upper() if quans else ""

        for tbl in ("/SCWM/ORDIM_C", "/SCWM/ORDIM_L"):
            try:
                sql_ordim_check = "SELECT TANUM FROM SAPSR3." + tbl + "@S4 o WHERE o.MANDT=:m AND o.LGNUM=:lg AND o.GUID_STOCK=HEXTORAW(:s) AND o.MATID=HEXTORAW(:mi)"
                _sap_rows(sql_ordim_check,
                    {"m": "500", "lg": lgnum_val, "s": stock_hex, "mi": matid_h}, limit=10, timeout_ms=60_000)
            except Exception as exc:
                query_errors.append({"source": tbl, "guid_stock": stock_hex, "error_type": type(exc).__name__})

        for tbl in ("/SCWM/ORDIM_C", "/SCWM/ORDIM_L"):
            try:
                sql_ordim = "SELECT TANUM,TAPOS,GUID_STOCK,MATID,BATCHID,MMIM_MBLNR,MMIM_MJAHR,MMIM_ZEILE FROM SAPSR3." + tbl + "@S4 o WHERE o.MANDT=:m AND o.LGNUM=:lg AND o.GUID_STOCK=HEXTORAW(:s) AND o.MATID=HEXTORAW(:mi)"
                for row in _sap_rows(sql_ordim,
                    {"m": "500", "lg": lgnum_val, "s": stock_hex, "mi": matid_h}, limit=10, timeout_ms=60_000):
                    (ordim_c_rows if "/ORDIM_C" in tbl else ordim_l_rows).append({k.lower(): v for k, v in row.items()})
            except Exception:
                pass


        for r in ordim_c_rows + ordim_l_rows:
            mblnr = str(r.get("mmim_mblnr") or "").strip()
            mjahr = str(r.get("mmim_mjahr") or "").strip()
            zeile = str(r.get("mmim_zeile") or "").strip()
            if not mblnr or not mjahr or not zeile:
                continue
            dk = (mblnr, mjahr, zeile)
            if dk in seen_keys:
                continue
            seen_keys.add(dk)
            try:
                for md_row in _sap_rows("SELECT MBLNR,MJAHR,ZEILE,MATNR FROM SAPSR3.MATDOC@S4 m WHERE m.MBLNR=:mb AND m.MJAHR=:mj AND m.ZEILE=:z",
                    {"mb": mblnr, "mj": mjahr, "z": zeile}, limit=50, timeout_ms=60_000):
                    matdoc_rows.append({k.lower(): v for k, v in md_row.items()})
            except Exception as exc:
                query_errors.append({"source": "MATDOC", "mblnr": mblnr, "error_type": type(exc).__name__})

    return {
        "status": "VERIFIED_ROWS" if aqua_rows else "VERIFIED_SCOPE_NO_QUANTS",
        "rows": list(aqua_rows)[:limit],
        "schema_verification_tc": tc_schema_status,
        "quant_sources": list(quan_rows_by_stock.keys()),
        "ordim_c_rows": ordim_c_rows,
        "ordim_l_rows": ordim_l_rows,
        "matdoc_rows": matdoc_rows,
        "read_only": True,
        "client": "500",
        "scope": {"material_no": material, "plant": plant_value, "storage_location_input": sloc, "batch": batch_value or None},
        "sources_included": ["/SCWM/AQUA", "/SCWM/TCAT", "/SCWM/TCATGT", "/SCWM/QUAN", "/SCWM/ORDIM_C", "/SCWM/ORDIM_L", "MATDOC"],
        "query_errors": query_errors,
        "interpretation": "Raw warehouse stock-category + quant + inbound-delivery item + MATDOC document evidence only.",
        "note": "Empty link rows are scoped absence for exact keys queried.",
    }



def sap_link_health() -> dict[str, Any]:
    """Fresh read-only DUAL@S4 connectivity probe with a unique nonce."""
    import time
    from datetime import datetime, timezone
    probe_nonce = time.monotonic_ns()
    query = "SELECT 1 AS PING FROM SAPSR3.DUAL@S4 WHERE :probe_nonce IS NOT NULL"
    try:
        rows = _sap_rows(query, {"probe_nonce": probe_nonce}, limit=1, timeout_ms=60_000)
        return {
            "status": "HEALTHY" if rows else "UNVERIFIED",
            "reachable": bool(rows),
            "link": "S4",
            "schema": "SAPSR3",
            "mode": "read_only",
            "query": query,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "note": "This is a query-scoped connectivity result; not a permanent health guarantee.",
        }
    except Exception as exc:
        return {
            "status": "UNVERIFIED",
            "reachable": False,
            "link": "S4",
            "schema": "SAPSR3",
            "mode": "read_only",
            "query": query,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:500],
            "note": "Probe failed; do not infer permanent outage.",
        }




def connection_status() -> dict[str, Any]:
    import time
    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    probe_nonce = time.monotonic_ns()
    query = "SELECT 1 AS REACHABLE FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
    try:
        rows = _sap_rows(query, {"probe_nonce": probe_nonce}, limit=1, timeout_ms=3_960_000)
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
    remote_name = f'"{name}"' if name in SAP_NAMESPACED_OBJECTS else name
    sql = f"SELECT * FROM SAPSR3.{remote_name}@S4 WHERE ROWNUM <= 1"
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
    cache_key = (name, source, after_column_id, page_size)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    if source == "catalog":
        result = _sap_rows("""SELECT *
                          FROM ALL_TAB_COLUMNS@S4
                          WHERE OWNER = 'SAPSR3' AND TABLE_NAME = :name
                            AND COLUMN_ID > :after_column_id
                          ORDER BY COLUMN_ID""",
                         {"name": name, "after_column_id": after_column_id},
                         limit=page_size, timeout_ms=timeout_ms)
        _cache_put(cache_key, result)
        return result

    # Cache by (name, after_column_id, page_size) — catalog path already has its own key.
    result = _sap_rows("""SELECT f.TABNAME AS TABLE_NAME,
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
                      WHERE f.TABNAME = :name
                        AND f.AS4LOCAL = 'A'
                        AND f.POSITION > :after_column_id
                      ORDER BY f.POSITION""",
                     {"name": name, "after_column_id": after_column_id},
                     limit=page_size, timeout_ms=timeout_ms)
    _cache_put(cache_key, result)
    return result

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

def material_readiness_order_discovery(
    order_prefix: str = "%",
    limit: int = 100,
    explicit_orders: list[str] | None = None,
    page_offset: int = 0,
    after_aufnr: str | None = None,
) -> dict[str, Any]:
    """Discover ZP01 orders from MV_PP_ORDER and cross-check identity/status in AUFK.

    TRACE.MV_PP_ORDER is the sole candidate source. AUFK is used only to verify
    plant, order type and deletion state; V_PRODUCTION_PLAN is never queried.
    """
    prefix = str(order_prefix or "%").strip()
    if not re.fullmatch(r"[0-9%_]{1,32}", prefix):
        raise ValueError("order_prefix must be a numeric AUFNR prefix pattern")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    if isinstance(page_offset, bool) or not isinstance(page_offset, int) or page_offset != 0:
        raise ValueError("page_offset is no longer supported; continue with after_aufnr keyset")
    cursor = str(after_aufnr or "").strip()
    if cursor and (not cursor.isdigit() or len(cursor) > 12):
        raise ValueError("after_aufnr must be a numeric SAP AUFNR cursor of at most 12 digits")
    selected = list(dict.fromkeys(str(value).strip() for value in (explicit_orders or []) if str(value).strip()))
    if len(selected) > 100 or any(not re.fullmatch(r"[0-9]{1,12}", value) for value in selected):
        raise ValueError("explicit_orders must contain at most 100 numeric AUFNR identifiers")

    binds: dict[str, Any] = {"order_prefix": prefix, "row_limit": limit}
    predicates = ["AUART = 'ZP01'", "LTRIM(AUFNR, '0') LIKE :order_prefix"]
    if cursor:
        predicates.append("AUFNR > :after_aufnr")
        binds["after_aufnr"] = cursor.zfill(12)
    if selected:
        names = []
        for index, value in enumerate(selected):
            name = f"order_{index}"
            names.append(f":{name}")
            binds[name] = value.zfill(12)
        predicates.append(f"AUFNR IN ({', '.join(names)})")
    sql = (
        "SELECT AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, "
        "ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL "
        "FROM TRACE.MV_PP_ORDER WHERE " + " AND ".join(predicates)
        + " ORDER BY AUFNR ASC FETCH NEXT :row_limit ROWS ONLY"
    )
    rows = _rows(sql, binds, limit=limit, timeout_ms=60000)
    if not rows:
        return {
            "status": "VERIFIED_EMPTY" if not cursor else "VERIFIED_EMPTY_AFTER_CURSOR",
            "source": "TRACE.MV_PP_ORDER", "rows": [], "count": 0,
            "scope_complete": True, "next_after_aufnr": None,
            "identity_cross_check": "NOT_REQUIRED",
            "read_only": True,
        }

    aufnrs = [str(row.get("AUFNR") or "").strip() for row in rows]
    if any(not value.isdigit() or len(value) > 12 for value in aufnrs):
        raise RuntimeError("MV_PP_ORDER returned an invalid AUFNR")
    if len(set(aufnrs)) != len(aufnrs):
        raise RuntimeError("MV_PP_ORDER returned duplicate AUFNR values in one page")
    au_binds: dict[str, Any] = {"mandt": "500"}
    placeholders = []
    for index, value in enumerate(aufnrs):
        name = f"aufnr_{index}"
        placeholders.append(f":{name}")
        au_binds[name] = value.zfill(12)
    au_rows = _sap_rows(
        "SELECT AUFNR, AUART, WERKS, LOEKZ FROM SAPSR3.AUFK@S4 "
        f"WHERE MANDT = :mandt AND AUFNR IN ({', '.join(placeholders)}) ORDER BY AUFNR",
        au_binds,
        limit=min(500, len(aufnrs) + 1),
        timeout_ms=60000,
    )
    au_by_order = {str(row.get("AUFNR") or "").strip(): row for row in au_rows}
    if set(value.zfill(12) for value in aufnrs) != set(au_by_order):
        return {
            "status": "UNVERIFIED_AUFK_CROSS_CHECK_INCOMPLETE",
            "source": "TRACE.MV_PP_ORDER", "rows": rows, "count": len(rows),
            "scope_complete": False, "identity_cross_check": "INCOMPLETE",
            "missing_aufnr": sorted(set(value.zfill(12) for value in aufnrs) - set(au_by_order)),
            "read_only": True,
        }
    verified_rows = []
    for row in rows:
        key = str(row["AUFNR"]).zfill(12)
        au = au_by_order[key]
        if str(row.get("AUART") or "").strip().upper() != "ZP01" or str(au.get("AUART") or "").strip().upper() != "ZP01":
            raise RuntimeError(f"MV_PP_ORDER/AUFK AUART mismatch for AUFNR {key}")
        if str(au.get("LOEKZ") or "").strip():
            continue
        verified_rows.append({**row, "WERKS": str(au.get("WERKS") or "").strip()})
    exhausted = len(rows) < limit
    return {
        "status": "VERIFIED_SCOPE_EXHAUSTED" if exhausted else "VERIFIED_PAGE",
        "source": "TRACE.MV_PP_ORDER",
        "rows": verified_rows,
        "count": len(verified_rows),
        "source_rows": len(rows),
        "scope_complete": exhausted,
        "next_after_aufnr": aufnrs[-1] if not exhausted else None,
        "identity_cross_check": "SAPSR3.AUFK@S4",
        "identity_fields": ["AUFNR", "AUART", "WERKS", "LOEKZ"],
        "excluded_rows": len(rows) - len(verified_rows),
        "read_only": True,
        "note": "Continue keyset paging with next_after_aufnr until scope_complete=true; V_PRODUCTION_PLAN is not queried.",
    }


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
    Preserve RESB.MATNR as sap_matnr; COMP_PART_NO is LTRIM display-only. Group
    by raw MATNR + plant + UOM, and never reconstruct a missing raw key from the
    display value.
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

    page_size = min(limit, 500)
    rows: list[dict[str, Any]] = []
    cursor: tuple[Any, Any, Any, Any, Any] | None = None
    seen_cursors: set[tuple[str, str, str, str, str]] = set()
    pagination_complete = False
    page_count = 0
    while True:
        binds: dict[str, Any] = {"mandt": "500", "aufnr_0": aufnr}
        cursor_predicate = ""
        if cursor is not None:
            cursor_date, cursor_matnr, cursor_rsnum, cursor_rspos, cursor_rsart = cursor
            if cursor_date is None or str(cursor_date).strip() == "":
                cursor_predicate = (
                    " AND BDTER IS NULL AND (MATNR > :cursor_matnr OR "
                    "(MATNR = :cursor_matnr AND RSNUM > :cursor_rsnum) OR "
                    "(MATNR = :cursor_matnr AND RSNUM = :cursor_rsnum AND RSPOS > :cursor_rspos) OR "
                    "(MATNR = :cursor_matnr AND RSNUM = :cursor_rsnum AND RSPOS = :cursor_rspos AND RSART > :cursor_rsart))"
                )
            else:
                cursor_predicate = (
                    " AND (BDTER > :cursor_date OR "
                    "(BDTER = :cursor_date AND MATNR > :cursor_matnr) OR "
                    "(BDTER = :cursor_date AND MATNR = :cursor_matnr AND RSNUM > :cursor_rsnum) OR "
                    "(BDTER = :cursor_date AND MATNR = :cursor_matnr AND RSNUM = :cursor_rsnum AND RSPOS > :cursor_rspos) OR "
                    "(BDTER = :cursor_date AND MATNR = :cursor_matnr AND RSNUM = :cursor_rsnum AND RSPOS = :cursor_rspos AND RSART > :cursor_rsart) OR BDTER IS NULL)"
                )
                binds["cursor_date"] = cursor_date
            binds.update({"cursor_matnr": cursor_matnr, "cursor_rsnum": cursor_rsnum, "cursor_rspos": cursor_rspos, "cursor_rsart": cursor_rsart})
        sql = """SELECT MANDT, AUFNR, RSNUM, RSPOS, RSART, MATNR,
                      LTRIM(MATNR, '0') AS COMP_PART_NO,
                      WERKS AS PLANT, BDTER AS NEED_DATE,
                      EBELN, EBELP, BANFN, BNFPO, CHARG, LGORT, SOBKZ, PLNUM,
                      BDMNG AS REQUIRED_QTY, ENMNG AS WITHDRAWN_QTY,
                      GREATEST(NVL(BDMNG, 0) - NVL(ENMNG, 0), 0) AS OPEN_QTY,
                      MEINS AS UOM, XLOEK AS DELETION_FLAG,
                      KZEAR AS FINAL_ISSUE_FLAG
               FROM SAPSR3.RESB@S4
               WHERE MANDT = :mandt AND AUFNR = :aufnr_0""" + cursor_predicate + " ORDER BY BDTER NULLS LAST, MATNR, RSNUM, RSPOS, RSART"
        page = _sap_rows(sql, binds, limit=page_size, timeout_ms=30000)
        page_count += 1
        rows.extend(page)
        if len(page) < page_size:
            pagination_complete = True
            break
        last = page[-1]
        cursor = (last.get("NEED_DATE"), last.get("MATNR"), last.get("RSNUM"), last.get("RSPOS"), last.get("RSART"))
        cursor_key = tuple(str(value or "") for value in cursor)
        if not all(cursor_key[1:]) or cursor_key in seen_cursors:
            raise RuntimeError("RESB keyset pagination cursor missing or did not advance; demand scope remains incomplete")
        seen_cursors.add(cursor_key)
    active = [row for row in rows if str(row.get("DELETION_FLAG") or "").strip() == ""]
    procurement_references = []
    for row in active:
        po_no = str(row.get("EBELN") or "").strip()
        po_item = str(row.get("EBELP") or "").strip()
        pr_no = str(row.get("BANFN") or "").strip()
        pr_item = str(row.get("BNFPO") or "").strip()
        if po_no and po_item:
            allocation_status = "DIRECT_PO_ITEM_REFERENCE"
        elif pr_no and pr_item:
            allocation_status = "DIRECT_PR_ITEM_REFERENCE"
        else:
            allocation_status = "NO_DIRECT_PROCUREMENT_REFERENCE_IN_RESB"
        procurement_references.append({
            "aufnr": row.get("AUFNR"), "reservation": row.get("RSNUM"),
            "reservation_item": row.get("RSPOS"), "reservation_type": row.get("RSART"),
            "sap_matnr": str(row.get("MATNR") or "").strip() or None,
            "component_material": row.get("COMP_PART_NO"),
            "plant": row.get("PLANT"), "required_qty": row.get("REQUIRED_QTY"),
            "uom": row.get("UOM"), "purchase_order": po_no or None,
            "purchase_order_item": po_item or None, "purchase_requisition": pr_no or None,
            "purchase_requisition_item": pr_item or None, "batch": row.get("CHARG"),
            "storage_location": row.get("LGORT"), "special_stock": row.get("SOBKZ"),
            "planned_order": row.get("PLNUM"), "evidence_status": allocation_status,
        })
    summaries: dict[tuple[Any, ...], dict[str, Any]] = {}
    totals_by_uom: dict[str, dict[str, float]] = {}
    missing_raw_key_rows = 0
    for row in active:
        material = str(row.get("COMP_PART_NO") or "").strip()
        sap_matnr = str(row.get("MATNR") or "").strip() or None
        row_plant = str(row.get("PLANT") or "").strip()
        uom = str(row.get("UOM") or "UNSPECIFIED").strip() or "UNSPECIFIED"
        if sap_matnr:
            key = (sap_matnr, row_plant, uom)
        else:
            # Keep rows with missing SAP identity separate; never group them by
            # the display-only component code or silently reconstruct the key.
            missing_raw_key_rows += 1
            key = (None, row_plant, uom, str(row.get("RSNUM") or ""), str(row.get("RSPOS") or ""))
        item = summaries.setdefault(key, {
            "sap_matnr": sap_matnr,
            "raw_material_key_status": "VERIFIED_RAW_KEY" if sap_matnr else "UNVERIFIED_MISSING_RAW_KEY",
            "component_material": material or None,
            "plant": row_plant,
            "uom": uom,
            "reservation_rows": 0,
            "production_orders": [],
            "required_qty": 0.0,
            "withdrawn_qty": 0.0,
            "open_qty": 0.0,
            "quantity_rows_complete": True,
        })
        item["reservation_rows"] += 1
        row_aufnr = str(row.get("AUFNR") or aufnr).strip()
        if row_aufnr and row_aufnr not in item["production_orders"]:
            item["production_orders"].append(row_aufnr)
        bucket = totals_by_uom.setdefault(
            uom, {"required_qty": 0.0, "withdrawn_qty": 0.0, "open_qty": 0.0}
        )
        for field, total_field in (
            ("REQUIRED_QTY", "required_qty"),
            ("WITHDRAWN_QTY", "withdrawn_qty"),
            ("OPEN_QTY", "open_qty"),
        ):
            try:
                value = float(row.get(field) or 0)
            except (TypeError, ValueError):
                item["quantity_rows_complete"] = False
                continue
            item[total_field] += value
            bucket[total_field] += value
    component_summary = sorted(
        summaries.values(),
        key=lambda item: (
            item["sap_matnr"] or "",
            item["plant"],
            item["uom"],
            item["component_material"] or "",
        ),
    )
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
        "truncated_or_limited": not pagination_complete,
        "pagination_complete": pagination_complete,
        "pagination_pages": page_count,
        "pagination_page_size": page_size,
        "evidence_status": "VERIFIED_LIVE_RESB_ROWS" if rows and pagination_complete else "VERIFIED_QUERY_NO_ROWS" if pagination_complete else "UNVERIFIED_INCOMPLETE_PAGINATION",
        "component_demand_summary": component_summary,
        "raw_material_key_complete": bool(active) and missing_raw_key_rows == 0,
        "raw_material_key_missing_rows": missing_raw_key_rows,
        "raw_material_key_semantics": "MATNR is the exact SAP source key; COMP_PART_NO is LTRIM display-only and is never used as a substitute lookup/group key.",
        "procurement_references": procurement_references,
        "procurement_reference_summary": {
            "direct_po_item_references": sum(item["evidence_status"] == "DIRECT_PO_ITEM_REFERENCE" for item in procurement_references),
            "direct_pr_item_references": sum(item["evidence_status"] == "DIRECT_PR_ITEM_REFERENCE" for item in procurement_references),
            "no_direct_reference_in_resb": sum(item["evidence_status"] == "NO_DIRECT_PROCUREMENT_REFERENCE_IN_RESB" for item in procurement_references),
            "note": "Direct RESB references are allocation evidence candidates at reservation-item grain; validate PO item status, quantities, dates and receipts before counting supply coverage.",
        },
        "demand_totals_by_uom": [{"uom": uom, **totals_by_uom[uom]} for uom in sorted(totals_by_uom)],
        "quantity_semantics": "One production order is queried directly by normalized AUFNR. BDMNG=required; ENMNG=withdrawn; OPEN_QTY=max(BDMNG-ENMNG,0). Never sum unlike UOMs.",
        "excluded_rows": len(rows) - len(active),
        "interpretation": "Demand completeness depends on the bounded RESB result, not a separate SO/AUFNR bridge. Zero open quantity is not proof of material readiness.",
    }



def _diagnose_pr_scope_mismatch(rows: list[dict[str, Any]], plant: str, limit: int = 10) -> dict[str, Any]:
    """Compare exact known EBAN keys with the exact broad-query predicates."""
    keys = sorted({
        (str(r.get("BANFN") or "").strip(), str(r.get("BNFPO") or "").strip(),
         _sap_matnr_lookup(str(r.get("MATNR") or "").strip()), str(r.get("LFDAT") or "").strip())
        for r in rows
        if r.get("BANFN") and r.get("BNFPO") and r.get("MATNR")
    })
    if not keys:
        return {"status": "NOT_RUN_NO_EXACT_KEYS", "exact_keys": [], "rows": []}
    key_binds: dict[str, Any] = {"mandt": "500"}
    key_predicates = []
    for i, (pr, item, _material, _date) in enumerate(keys):
        key_binds[f"pr{i}"] = pr
        key_binds[f"item{i}"] = item
        key_predicates.append(f"(BANFN=:pr{i} AND BNFPO=:item{i})")
    key_sql = (
        "SELECT MANDT,BANFN,BNFPO,MATNR,WERKS,LFDAT,LOEKZ "
        "FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND (" + " OR ".join(key_predicates) + ") "
        "ORDER BY LFDAT DESC,BANFN DESC,BNFPO DESC"
    )
    case_binds = {**key_binds, "plant": str(plant).strip(), "date_from": "20261001"}
    case_material_terms = []
    for i, (pr, item, material, _date) in enumerate(keys):
        case_binds[f"case_pr{i}"] = pr
        case_binds[f"case_item{i}"] = item
        case_binds[f"case_mat{i}"] = material
        case_material_terms.append(
            f"(BANFN=:case_pr{i} AND BNFPO=:case_item{i} AND MATNR=:case_mat{i})"
        )
    case_sql = (
        "SELECT MANDT,BANFN,BNFPO,MATNR,WERKS,LFDAT,LOEKZ,"
        "CASE WHEN (" + " OR ".join(case_material_terms) + ") THEN 1 ELSE 0 END AS SQL_MATERIAL_MATCH,"
        "CASE WHEN WERKS=:plant THEN 1 ELSE 0 END AS SQL_PLANT_MATCH,"
        "CASE WHEN LFDAT >= :date_from THEN 1 ELSE 0 END AS SQL_DATE_MATCH,"
        "CASE WHEN (LOEKZ IS NULL OR UPPER(TRIM(LOEKZ)) NOT IN ('X', 'L')) THEN 1 ELSE 0 END AS SQL_ACTIVE_MATCH "
        "FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND (" + " OR ".join(key_predicates) + ") "
        "ORDER BY LFDAT DESC,BANFN DESC,BNFPO DESC"
    )
    query_errors = []
    try:
        found = _sap_rows(key_sql, key_binds, limit=min(max(limit, len(keys)), 20), timeout_ms=20000)
    except Exception as exc:
        return {
            "status": "PARTIAL_DIAGNOSTIC",
            "exact_keys": [{"BANFN": pr, "BNFPO": item, "MATNR": material, "LFDAT": date}
                           for pr, item, material, date in keys],
            "rows": [], "query_errors": [{"stage": "exact_keys", "error_type": type(exc).__name__, "message": str(exc)[:250]}],
        }
    filtered = []
    per_key_filter_results = []
    for pr, item, material, _date in keys:
        filtered_binds = {
            "mandt": "500", "banfn": pr, "bnfpo": item, "material": material,
            "plant": str(plant).strip(), "date_from": "20261001",
        }
        filtered_sql = (
            "SELECT MANDT,BANFN,BNFPO,MATNR,WERKS,LFDAT,LOEKZ "
            "FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND BANFN=:banfn AND BNFPO=:bnfpo "
            "AND MATNR=:material AND WERKS=:plant AND LFDAT >= :date_from "
            "AND (LOEKZ IS NULL OR UPPER(TRIM(LOEKZ)) NOT IN ('X', 'L')) "
            "ORDER BY LFDAT DESC,BANFN DESC,BNFPO DESC"
        )
        try:
            key_rows = _sap_rows(filtered_sql, filtered_binds, limit=10, timeout_ms=20000)
            filtered.extend(key_rows)
            per_key_filter_results.append({
                "BANFN": pr, "BNFPO": item, "MATNR": material,
                "returned": len(key_rows), "status": "MATCHED" if key_rows else "NO_MATCH_UNDER_FILTERS",
            })
        except Exception as exc:
            query_errors.append({
                "stage": f"exact_key_with_filters:{pr}/{item}",
                "error_type": type(exc).__name__, "message": str(exc)[:250],
            })
            per_key_filter_results.append({
                "BANFN": pr, "BNFPO": item, "MATNR": material,
                "returned": 0, "status": "UNVERIFIED_QUERY_ERROR",
            })
    try:
        sql_flags = _sap_rows(case_sql, case_binds, limit=min(max(limit, len(keys)), 20), timeout_ms=20000)
    except Exception as exc:
        sql_flags = []
        query_errors.append({"stage": "exact_keys_predicate_flags", "error_type": type(exc).__name__, "message": str(exc)[:250]})
    expected = {(pr, item): (material, date) for pr, item, material, date in keys}
    checked = []
    found_keys = set()
    for row in found:
        key = (str(row.get("BANFN") or "").strip(), str(row.get("BNFPO") or "").strip())
        found_keys.add(key)
        material, expected_date = expected.get(key, (None, None))
        actual_material = str(row.get("MATNR") or "").strip()
        actual_plant = str(row.get("WERKS") or "").strip()
        actual_date = str(row.get("LFDAT") or "").strip()
        deletion = str(row.get("LOEKZ") or "").strip().upper()
        checked.append({
            **row, "EXPECTED_MATNR": material, "EXPECTED_LFDAT": expected_date,
            "MATNR_MATCH": actual_material == material, "PLANT_MATCH": actual_plant == str(plant).strip(),
            "DATE_MATCH": actual_date >= "20261001", "ACTIVE_ITEM_MATCH": deletion not in {"X", "L"},
            "MATCHES_BROAD_FILTERS": (
                actual_material == material and actual_plant == str(plant).strip()
                and actual_date >= "20261001" and deletion not in {"X", "L"}
            ),
        })
    filtered_keys = {(str(r.get("BANFN") or "").strip(), str(r.get("BNFPO") or "").strip()) for r in filtered}
    missing = [
        {"BANFN": pr, "BNFPO": item, "MATNR": material, "LFDAT": date}
        for pr, item, material, date in keys if (pr, item) not in found_keys
    ]
    filtered_missing = [
        {"BANFN": pr, "BNFPO": item, "MATNR": material, "LFDAT": date}
        for pr, item, material, date in keys if (pr, item) in found_keys and (pr, item) not in filtered_keys
    ]
    return {
        "status": "VERIFIED_DIAGNOSTIC" if not missing else "PARTIAL_DIAGNOSTIC",
        "exact_keys": [{"BANFN": pr, "BNFPO": item, "MATNR": material, "LFDAT": date}
                       for pr, item, material, date in keys],
        "rows": checked, "exact_key_rows_returned": len(found),
        "filtered_exact_key_rows_returned": len(filtered),
        "per_key_filter_results": per_key_filter_results,
        "sql_predicate_flags": sql_flags,
        "missing_exact_keys": missing, "missing_under_broad_predicates": filtered_missing,
        "query_count": 2 + len(keys), "query_errors": query_errors,
        "interpretation": "The identity query fetches known PR keys, separate single-key queries apply the exact broad-query material/plant/date/active-item predicates, and a CASE query evaluates individual predicates on the exact rows. This distinguishes bind/key-composition issues from absent PR identity; it does not establish allocation or readiness.",
    }


def sap_pr_scope_diagnostic_evidence(
    exact_keys: list[dict[str, Any]],
    plant: str,
    date_from: str = "20261001",
) -> dict[str, Any]:
    """Diagnose exact EBAN PR items against broad material/plant/date/active filters.

    This is a bounded, read-only diagnostic only. It does not infer PO allocation
    or material readiness. At most ten caller-supplied keys are queried together.
    """
    if not isinstance(exact_keys, list) or not 1 <= len(exact_keys) <= 10:
        raise ValueError("exact_keys must contain 1..10 items")
    plant_value = str(plant or "").strip()
    if not plant_value or len(plant_value) > 4:
        raise ValueError("plant must contain 1..4 characters")
    date_value = str(date_from or "").strip()
    if not re.fullmatch(r"\d{8}", date_value):
        raise ValueError("date_from must use YYYYMMDD format")

    keys: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(exact_keys):
        if not isinstance(item, dict):
            raise ValueError(f"exact_keys[{index}] must be an object")
        banfn = str(item.get("BANFN") or "").strip()
        bnfpo = str(item.get("BNFPO") or "").strip()
        matnr = _sap_matnr_lookup(str(item.get("MATNR") or "").strip())
        if not re.fullmatch(r"\d{1,10}", banfn):
            raise ValueError(f"exact_keys[{index}].BANFN must be numeric")
        if not re.fullmatch(r"\d{1,5}", bnfpo):
            raise ValueError(f"exact_keys[{index}].BNFPO must be numeric")
        if not matnr or len(matnr) > 40:
            raise ValueError(f"exact_keys[{index}].MATNR must contain 1..40 characters")
        if (banfn, bnfpo) in seen:
            raise ValueError("exact_keys must not contain duplicate BANFN/BNFPO pairs")
        seen.add((banfn, bnfpo))
        keys.append({"BANFN": banfn, "BNFPO": bnfpo, "MATNR": matnr})

    expected_fields = ["MANDT", "BANFN", "BNFPO", "MATNR", "WERKS", "LFDAT", "LOEKZ"]
    try:
        schema = verify_sap_reference_schema(
            objects=["EBAN"], expected_fields={"EBAN": expected_fields}, timeout_ms=30000
        )
    except Exception as exc:
        return {
            "status": "UNVERIFIED_SCHEMA", "diagnostic_status": "SKIPPED_SCHEMA_FAILURE",
            "schema_error": {"type": type(exc).__name__, "message": str(exc)[:500]},
            "query_count": 0, "read_only": True,
        }
    meta = next((row for row in schema.get("results", [])
                 if str(row.get("object", "")).upper() == "EBAN"), None)
    if (not meta or meta.get("status") != "VERIFIED_FIELDS"
            or set(expected_fields) - {str(field).upper() for field in meta.get("fields", [])}):
        return {
            "status": "UNVERIFIED_SCHEMA", "diagnostic_status": "SKIPPED_SCHEMA_FAILURE",
            "schema_gate": meta or {"object": "EBAN", "status": "UNVERIFIED_NO_METADATA"},
            "query_count": 0, "read_only": True,
        }

    binds: dict[str, Any] = {"mandt": "500", "plant": plant_value, "date_from": date_value}
    key_predicates: list[str] = []
    case_flags: list[str] = []
    for index, key in enumerate(keys):
        binds[f"banfn_{index}"] = key["BANFN"]
        binds[f"bnfpo_{index}"] = key["BNFPO"]
        binds[f"matnr_{index}"] = key["MATNR"]
        pair = f"(BANFN = :banfn_{index} AND BNFPO = :bnfpo_{index})"
        key_predicates.append(pair)
        case_flags.extend([
            f"CASE WHEN MATNR = :matnr_{index} THEN 1 ELSE 0 END AS MATNR_MATCH_{index}",
            "CASE WHEN WERKS = :plant THEN 1 ELSE 0 END AS PLANT_MATCH_" + str(index),
            "CASE WHEN LFDAT >= :date_from THEN 1 ELSE 0 END AS DATE_MATCH_" + str(index),
            "CASE WHEN LOEKZ IS NULL OR UPPER(TRIM(LOEKZ)) NOT IN ('X', 'L') THEN 1 ELSE 0 END AS ACTIVE_ITEM_MATCH_" + str(index),
        ])
    sql = (
        "SELECT BANFN, BNFPO, MATNR, WERKS, LFDAT, LOEKZ, " + ", ".join(case_flags)
        + " FROM SAPSR3.EBAN@S4 WHERE MANDT = :mandt AND ("
        + " OR ".join(key_predicates)
        + ") ORDER BY LFDAT DESC, BANFN DESC, BNFPO DESC"
    )
    try:
        rows = _sap_rows(sql, binds, limit=10, timeout_ms=20000)
    except Exception as exc:
        return {
            "status": "UNVERIFIED_QUERY_ERROR", "diagnostic_status": "QUERY_ERROR",
            "query_error": {"type": type(exc).__name__, "message": str(exc)[:500]},
            "query_count": 1, "schema_gate": {"object": "EBAN", "status": "VERIFIED_FIELDS"},
            "read_only": True,
        }

    requested = {(key["BANFN"], key["BNFPO"]): key for key in keys}
    returned: set[tuple[str, str]] = set()
    classified: list[dict[str, Any]] = []
    for row in rows:
        banfn = str(row.get("BANFN") or "").strip()
        bnfpo = str(row.get("BNFPO") or "").strip()
        key = requested.get((banfn, bnfpo))
        if key is None:
            continue
        returned.add((banfn, bnfpo))
        flags = {
            "MATNR_MATCH": bool(row.get(f"MATNR_MATCH_{keys.index(key)}")),
            "PLANT_MATCH": bool(row.get(f"PLANT_MATCH_{keys.index(key)}")),
            "DATE_MATCH": bool(row.get(f"DATE_MATCH_{keys.index(key)}")),
            "ACTIVE_ITEM_MATCH": bool(row.get(f"ACTIVE_ITEM_MATCH_{keys.index(key)}")),
        }
        classification = "MATCHED_UNDER_BROAD_FILTERS" if all(flags.values()) else "FILTERED_BY_PREDICATES"
        classified.append({**row, "expected_MATNR": key["MATNR"], "predicate_flags": flags,
                           "categorization": classification})
    missing = [key for key in keys if (key["BANFN"], key["BNFPO"]) not in returned]
    return {
        "status": "VERIFIED_DIAGNOSTIC" if not missing else "PARTIAL_DIAGNOSTIC",
        "diagnostic_status": "COMPLETE" if not missing else "MISSING_EXACT_KEYS",
        "schema_gate": {"object": "EBAN", "status": "VERIFIED_FIELDS"},
        "plant": plant_value, "date_from": date_value, "exact_keys_requested": keys,
        "rows": classified, "missing_exact_keys": missing,
        "rows_matched_under_filters": sum(row["categorization"] == "MATCHED_UNDER_BROAD_FILTERS" for row in classified),
        "rows_present_but_filtered": sum(row["categorization"] == "FILTERED_BY_PREDICATES" for row in classified),
        "exact_key_rows_returned": len(classified), "query_count": 1,
        "read_only": True,
        "interpretation": "Exact EBAN key evidence and predicate flags only; no allocation or readiness verdict is inferred.",
    }

def _keyset_paginate_ebpo_rows(
    query: str,
    base_binds: dict[str, Any],
    page_size: int = 100,
    timeout_ms: int = 30_000,
) -> tuple[list[dict[str, Any]], bool]:
    """Deterministic keyset-paginated EKPO discovery for one material/plant scope.

    Uses EBELN DESC, EBELP as the stable order and cursor basis. Continues paging
    until a short page confirms exhaustion or an error occurs. Does not impose any
    global max-page count; full pages always trigger another page.

    Returns (rows, pagination_complete) where *pagination_complete* is True only when
    a short/empty terminal page has been observed and no query errors occurred.
    """
    rows: list[dict[str, Any]] = []
    cursor: tuple | None = None
    seen_cursors: set[tuple] = set()
    pagination_complete = True

    while True:
        sql_with_cursor = query  # base SQL with :cursor_? placeholders
        binds = dict(base_binds)  # copy to avoid mutating caller's dict

        if cursor is not None:
            cur_ebeln, cur_ebelp = cursor
            predicate = (
                " AND (EBELN < :cursor_ebeln OR "
                "(EBELN = :cursor_ebeln AND EBELP > :cursor_ebelp))"  # ASC second key uses > to advance forward
            )
            # Insert the cursor predicate before the trailing ORDER BY clause.
            order_by_match = re.search(r"\s+ORDER\s+BY\b", sql_with_cursor, flags=re.IGNORECASE)
            if order_by_match is None:
                raise ValueError(
                    "Base query for _keyset_paginate_ebpo_rows must contain a trailing ORDER BY; "
                    f"received: {sql_with_cursor!r}"
                )
            sql_with_cursor = (
                sql_with_cursor[:order_by_match.start()]
                + predicate
                + sql_with_cursor[order_by_match.start():]
            )
            binds["cursor_ebeln"] = str(cur_ebeln).strip()
            binds["cursor_ebelp"] = cur_ebelp

        page = _sap_rows(sql_with_cursor, binds, limit=page_size, timeout_ms=timeout_ms)

        if not page:
            # Empty terminal page → verified exhaustion (complete zero result)
            return rows, pagination_complete

        for row in page:
            r_ebeln = str(row.get("EBELN") or "").strip()
            r_ebelp = str(row.get("EBELP") or "").strip()
            if not r_ebeln or not r_ebelp:
                # Without both key columns we cannot advance a deterministic cursor.
                rows.extend(page)
                return rows, False
            key = (r_ebeln, r_ebelp)
            if key in seen_cursors:
                # Duplicate cursor detected — stable order violated or data mutated.
                return rows, False
            seen_cursors.add(key)

        rows.extend(page)

        # A full page may have more; continue paging. Only a short/empty page exhausts.
        if len(page) < page_size:
            return rows, pagination_complete

        last = page[-1]
        cursor = (
            str(last.get("EBELN") or "").strip(),
            str(last.get("EBELP") or ""),
        )


def component_supply_pipeline_evidence(order_no: str, plant: str | None = None, limit: int = 100) -> dict[str, Any]:
    order = str(order_no or "").strip()
    if not re.fullmatch(r"\d{1,12}", order):
        raise ValueError("order_no must be numeric")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")
    # Do not confuse this pipeline's requested output limit with the demand
    # helper's evidence scope. RESB has a separate hard cap, so request that full
    # supported range and refuse to proceed if the helper reports truncation.
    demand = order_component_requirements(order, limit=500)
    demand_rows = demand.get("rows", [])
    if (
        not demand_rows
        or demand.get("truncated_or_limited") is not False
        or demand.get("pagination_complete") is not True
        or demand.get("candidate_source_status") != "VERIFIED"
        or not str(demand.get("evidence_status") or "").startswith("VERIFIED_")
    ):
        return {
            "status": "UNVERIFIED_DEMAND_SCOPE",
            "order_no": order,
            "demand_rows": len(demand_rows),
            "demand_truncated_or_limited": demand.get("truncated_or_limited"),
            "demand_pagination_complete": demand.get("pagination_complete"),
            "demand_evidence_status": demand.get("evidence_status"),
            "read_only": True,
        }
    plants = sorted({str(r.get("PLANT") or "").strip() for r in demand_rows if r.get("PLANT")})
    requested_plant = str(plant or "").strip()
    plant_value = plants[0] if len(plants) == 1 else requested_plant
    if not plant_value or (plants and plant_value != plants[0]):
        return {"status": "UNVERIFIED_PLANT_SCOPE", "order_no": order, "demand_plants": plants, "read_only": True}
    materials = sorted({_sap_matnr_lookup(str(r.get("MATNR") or r.get("COMP_PART_NO") or "")) for r in demand_rows if r.get("MATNR") or r.get("COMP_PART_NO")})
    expected = {
        "EBAN": ["MANDT", "BANFN", "BNFPO", "MATNR", "WERKS", "LGORT", "MENGE", "MEINS", "LFDAT", "FRGKZ", "LOEKZ", "EBELN", "EBELP", "STATU", "BANPR"],
        "EBKN": ["MANDT", "BANFN", "BNFPO", "ZEBKN", "AUFNR", "PS_PSP_PNR", "KOSTL", "SAKTO"],
        "EKKO": ["MANDT", "EBELN", "BSART", "BSTYP", "LOEKZ", "FRGKE", "AEDAT", "LIFNR"],
        "EKPO": ["MANDT", "EBELN", "EBELP", "MATNR", "WERKS", "LGORT", "MENGE", "MEINS", "LOEKZ", "ELIKZ", "RETPO", "PSTYP", "BANFN", "BNFPO", "KNTTP", "INSMK"],
        "EKET": ["MANDT", "EBELN", "EBELP", "ETENR", "EINDT", "MENGE", "WEMNG", "DABMG"],
        "EKES": ["MANDT", "EBELN", "EBELP", "ETENS", "EBTYP", "EINDT", "MENGE", "DABMG", "ERDAT", "EZEIT", "LOEKZ", "KZDIS", "XBLNR", "VBELN", "VBELP"],
        "EKBE": ["MANDT", "EBELN", "EBELP", "ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI", "BUDAT", "MENGE", "SHKZG", "BWART"],
        "EKKN": ["MANDT", "EBELN", "EBELP", "ZEKKN", "AUFNR", "PS_PSP_PNR", "KOSTL", "SAKTO", "MENGE", "VPROZ"],
    }
    schema = verify_sap_reference_schema(objects=list(expected), expected_fields=expected, timeout_ms=30000)
    sr = schema.get("results", [])
    sm = {r.get("object"): r for r in sr}
    failures = [name for name in expected if sm.get(name, {}).get("status") != "VERIFIED_FIELDS"]
    base = {"order_no": order, "plant": plant_value, "source": "SAPSR3.*@S4", "demand_rows": len(demand_rows), "materials": materials, "schema_evidence": [{"object": n, "status": sm.get(n, {}).get("status"), "missing": sm.get(n, {}).get("missing_expected_fields", [])} for n in expected], "read_only": True}
    if failures:
        return {**base, "status": "UNVERIFIED_SCHEMA", "schema_failures": failures, "evidence": {}}
    evidence = {}
    errors = []
    common = {"mandt": "500", "plant": plant_value}
    pr_rows_all = []
    pr_truncated = False
    pr_pagination_complete = True
    pr_page_stats = []
    pr_page_size = min(limit, 100)
    for material in materials:
        cursor = None
        material_count = 0
        raw_count = 0
        page_count = 0
        scope_cutoff_reached = False
        seen_cursors = set()
        try:
            while True:
                cursor_predicate = ""
                page_binds = {"mandt": "500", "material": material}
                if cursor is not None:
                    if cursor[0]:
                        cursor_predicate = (
                            " AND (LFDAT < :cursor_date OR "
                            "(LFDAT = :cursor_date AND BANFN < :cursor_banfn) OR "
                            "(LFDAT = :cursor_date AND BANFN = :cursor_banfn AND BNFPO < :cursor_item) "
                            "OR LFDAT IS NULL)"
                        )
                        page_binds.update({
                            "cursor_date": cursor[0], "cursor_banfn": cursor[1], "cursor_item": cursor[2]
                        })
                    else:
                        cursor_predicate = (
                            " AND LFDAT IS NULL AND (BANFN < :cursor_banfn OR "
                            "(BANFN = :cursor_banfn AND BNFPO < :cursor_item))"
                        )
                        page_binds.update({"cursor_banfn": cursor[1], "cursor_item": cursor[2]})
                sql = (
                    "SELECT MANDT,BANFN,BNFPO,MATNR,WERKS,LGORT,MENGE,MEINS,LFDAT,FRGKZ,LOEKZ,EBELN,EBELP,STATU,BANPR "
                    "FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND MATNR=:material" + cursor_predicate +
                    " ORDER BY LFDAT DESC NULLS LAST,BANFN DESC,BNFPO DESC"
                )
                page = _sap_rows(sql, page_binds, limit=pr_page_size, timeout_ms=20000)
                page_count += 1
                raw_count += len(page)
                scoped_page = [
                    row for row in page
                    if str(row.get("WERKS") or "").strip() == plant_value
                    and str(row.get("LFDAT") or "").strip() >= "20261001"
                    and str(row.get("LOEKZ") or "").strip().upper() not in {"X", "L"}
                ]
                material_count += len(scoped_page)
                pr_rows_all.extend(scoped_page)
                if len(page) < pr_page_size:
                    break
                last = page[-1]
                last_date = str(last.get("LFDAT") or "").strip()
                # Pages are ordered newest-first. Once the oldest row on a page
                # is before the research date floor (or has no delivery date),
                # every later row is outside the defined scope.
                if not last_date or last_date < "20261001":
                    scope_cutoff_reached = True
                    break
                next_cursor = (
                    last_date,
                    str(last.get("BANFN") or "").strip(),
                    str(last.get("BNFPO") or "").strip(),
                )
                if not next_cursor[1] or not next_cursor[2] or next_cursor in seen_cursors or next_cursor == cursor:
                    pr_pagination_complete = False
                    errors.append({
                        "source": f"purchase_requisitions:{material}",
                        "error_type": "PaginationProgressError",
                        "message": "EBAN keyset cursor missing or failed to advance; scope remains incomplete.",
                    })
                    break
                seen_cursors.add(next_cursor)
                cursor = next_cursor
            pr_page_stats.append({
                "material_no": material, "page_size": pr_page_size,
                "page_count": page_count, "rows_scanned": raw_count,
                "rows_returned_in_scope": material_count,
                "scope_exhausted": page_count > 0 and (len(page or []) < pr_page_size or scope_cutoff_reached),
                "date_cutoff_reached": scope_cutoff_reached,
                "last_cursor": list(cursor) if cursor else None,
            })
        except Exception as exc:
            pr_pagination_complete = False
            errors.append({"source": f"purchase_requisitions:{material}", "error_type": type(exc).__name__, "message": str(exc)[:250]})
            pr_page_stats.append({
                "material_no": material, "page_size": pr_page_size,
                "page_count": page_count, "rows_scanned": raw_count,
                "rows_returned_in_scope": material_count,
                "scope_exhausted": False, "error": str(exc)[:250],
            })
    pr_truncated = not pr_pagination_complete
    active_pr_rows = [r for r in pr_rows_all if str(r.get("LOEKZ") or "").strip().upper() not in {"X", "L"}]
    evidence["purchase_requisitions"] = {
        "status": "UNVERIFIED_QUERY_ERROR" if any(e["source"].startswith("purchase_requisitions:") for e in errors) else ("ROWS_RETURNED" if pr_rows_all else "NO_ROWS_IN_DATE_SCOPE"),
        "rows": pr_rows_all, "active_rows": active_pr_rows, "returned": len(pr_rows_all), "active_returned": len(active_pr_rows),
        "truncated_or_limited": pr_truncated, "pagination_complete": pr_pagination_complete,
        "pages_by_material": pr_page_stats,
        "scope": "exact component materials and plant with PR delivery date >= 2026-10-01; newest-first keyset pagination stops once the oldest row on a page is before the date floor. Plant/date/deletion predicates are applied per page in Python because the live EBAN DB-link query returned zero under combined SQL predicates despite exact-key rows satisfying each predicate individually.",
    }
    try:
        rows = _sap_rows(
            "SELECT B.MANDT,B.BANFN,B.BNFPO,B.ZEBKN,B.AUFNR,B.PS_PSP_PNR,B.KOSTL,B.SAKTO "
            "FROM SAPSR3.EBAN@S4 A JOIN SAPSR3.EBKN@S4 B ON B.MANDT=A.MANDT AND B.BANFN=A.BANFN AND B.BNFPO=A.BNFPO "
            "WHERE B.MANDT=:mandt AND B.AUFNR=:aufnr ORDER BY B.BANFN,B.BNFPO,B.ZEBKN",
            {"mandt": "500", "aufnr": order.zfill(12)}, limit=min(limit, 200), timeout_ms=20000)
        evidence["pr_account_assignments"] = {"status": "ROWS_RETURNED" if rows else "NO_ROWS_IN_FILTERED_SCOPE", "rows": rows, "returned": len(rows), "truncated_or_limited": len(rows) >= min(limit, 200)}
    except Exception as exc:
        errors.append({"source": "pr_account_assignments", "error_type": type(exc).__name__, "message": str(exc)[:250]})
        evidence["pr_account_assignments"] = {"status": "UNVERIFIED_QUERY_ERROR", "rows": [], "error_type": type(exc).__name__, "message": str(exc)[:250]}
    all_po_rows = []
    ekpo_complete = True
    # EKPO: component demand per order-item (keyset-paginated)
    for material in materials:
        page_size = 100
        try:
            ekpo_rows, material_ekpo_complete = _keyset_paginate_ebpo_rows(
                "SELECT MANDT,EBELN,EBELP,MATNR,WERKS,LGORT,MENGE,MEINS,LOEKZ,ELIKZ,RETPO,PSTYP,BANFN,BNFPO,KNTTP,INSMK FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt AND WERKS=:plant AND MATNR=:material ORDER BY EBELN DESC,EBELP",
                {**common, "material": material},
                page_size=page_size,
                timeout_ms=20000,
            )
        except Exception as exc:
            errors.append({"source": f"purchase_orders:{material}", "error_type": type(exc).__name__, "message": str(exc)[:250]})
            ekpo_rows, material_ekpo_complete = [], False
        all_po_rows.extend(ekpo_rows)
        ekpo_complete = ekpo_complete and material_ekpo_complete
    po_rows = [r for r in all_po_rows if str(r.get("LOEKZ") or "").strip().upper() not in {"X", "L"} and str(r.get("ELIKZ") or "").strip().upper() != "X"]
    ekpo_has_error = any(e["source"].startswith("purchase_orders:") for e in errors)
    ekpo_truncated = not ekpo_complete
    ekpo_status = "UNVERIFIED_QUERY_ERROR" if ekpo_has_error else "UNVERIFIED_INCOMPLETE_PAGINATION" if not ekpo_complete else None
    evidence["purchase_order_items_all"] = {"status": ekpo_status or ("ROWS_RETURNED" if all_po_rows else "NO_ROWS_IN_FILTERED_SCOPE"), "rows": all_po_rows, "returned": len(all_po_rows), "truncated_or_limited": ekpo_truncated, "pagination_complete": ekpo_complete, "scope": "all exact component material/plant PO items; newest PO numbers first per material"}
    evidence["purchase_orders"] = {"status": ekpo_status or ("ROWS_RETURNED" if po_rows else "NO_OPEN_ROWS_IN_FILTERED_SCOPE"), "rows": po_rows, "returned": len(po_rows), "truncated_or_limited": ekpo_truncated, "pagination_complete": ekpo_complete, "query_grain": "Python-filtered non-deleted, not delivery-completed items from complete direct PO item result"}
    projection = material_readiness_evidence(order, plant_value, limit=limit)
    candidate_rows = projection.get("candidate_procurement", {}).get("rows", [])
    evidence["local_projection_candidates"] = {"status": projection.get("candidate_procurement", {}).get("status", "UNVERIFIED"), "source": projection.get("candidate_procurement", {}).get("source"), "rows": candidate_rows, "returned": len(candidate_rows), "truncated_or_limited": projection.get("candidate_procurement", {}).get("truncated_or_limited", True), "allocation_status": projection.get("candidate_procurement", {}).get("allocation_status", "NOT_PROVEN_TO_PRODUCTION_ORDER")}
    candidate_keys = sorted({(str(r.get("PURCHASENO") or ""), str(r.get("ITEM") or "")) for r in candidate_rows if r.get("PURCHASENO") and r.get("ITEM")})
    exact_candidate_rows = []
    if candidate_keys:
        cb = {"mandt": "500"}
        cpreds = []
        for i, (po, item) in enumerate(candidate_keys[:100]):
            cb[f"po{i}"] = po
            cb[f"item{i}"] = item
            cpreds.append(f"(EBELN=:po{i} AND EBELP=:item{i})")
        try:
            exact_candidate_rows = _sap_rows("SELECT MANDT,EBELN,EBELP,MATNR,WERKS,LGORT,MENGE,MEINS,LOEKZ,ELIKZ,RETPO,PSTYP,BANFN,BNFPO,KNTTP,INSMK FROM SAPSR3.EKPO@S4 WHERE MANDT=:mandt AND ("+" OR ".join(cpreds)+") ORDER BY EBELN,EBELP", cb, limit=100, timeout_ms=20000)
            evidence["candidate_po_direct_items"] = {"status": "ROWS_RETURNED" if exact_candidate_rows else "NO_ROWS_FOR_PROJECTION_PO_KEYS", "rows": exact_candidate_rows, "returned": len(exact_candidate_rows), "candidate_po_keys": candidate_keys, "truncated_or_limited": len(exact_candidate_rows) >= 100}
        except Exception as exc:
            errors.append({"source": "candidate_po_direct_items", "error_type": type(exc).__name__, "message": str(exc)[:250]})
            evidence["candidate_po_direct_items"] = {"status": "UNVERIFIED_QUERY_ERROR", "rows": [], "candidate_po_keys": candidate_keys, "error_type": type(exc).__name__, "message": str(exc)[:250]}
    else:
        evidence["candidate_po_direct_items"] = {"status": "NOT_QUERIED_NO_PROJECTION_PO_KEYS", "rows": [], "returned": 0}
    candidate_pr_keys = sorted({(str(r.get("BANFN") or ""), str(r.get("BNFPO") or "")) for r in exact_candidate_rows if r.get("BANFN") and r.get("BNFPO") and str(r.get("BNFPO")) not in ("00000", "0")})
    if candidate_pr_keys:
        pb = {"mandt": "500"}
        ppreds = []
        for i, (pr, item) in enumerate(candidate_pr_keys[:100]):
            pb[f"pr{i}"] = pr
            pb[f"pri{i}"] = item
            ppreds.append(f"(BANFN=:pr{i} AND BNFPO=:pri{i})")
        try:
            pr_details = _sap_rows("SELECT MANDT,BANFN,BNFPO,MATNR,WERKS,LGORT,MENGE,MEINS,LFDAT,FRGKZ,LOEKZ,EBELN,EBELP,STATU,BANPR FROM SAPSR3.EBAN@S4 WHERE MANDT=:mandt AND ("+" OR ".join(ppreds)+") ORDER BY BANFN,BNFPO", pb, limit=100, timeout_ms=20000)
            evidence["candidate_pr_direct_items"] = {"status": "ROWS_RETURNED" if pr_details else "NO_EBAN_ROW_FOR_PO_PR_REFERENCE", "rows": pr_details, "returned": len(pr_details), "candidate_pr_keys": candidate_pr_keys, "truncated_or_limited": len(pr_details) >= 100}
        except Exception as exc:
            errors.append({"source": "candidate_pr_direct_items", "error_type": type(exc).__name__, "message": str(exc)[:250]})
            evidence["candidate_pr_direct_items"] = {"status": "UNVERIFIED_QUERY_ERROR", "rows": [], "candidate_pr_keys": candidate_pr_keys, "error_type": type(exc).__name__, "message": str(exc)[:250]}
    else:
        evidence["candidate_pr_direct_items"] = {"status": "NOT_QUERIED_NO_PO_PR_REFERENCES", "rows": [], "returned": 0}
    linked_po_rows = po_rows + exact_candidate_rows
    # Preserve item flags for interpreting EKET schedule lines. Raw schedule quantities
    # remain visible, but deleted/completed EKPO items must not be treated as active supply.
    po_item_status: dict[tuple[str, str], dict[str, Any]] = {}
    for item_row in all_po_rows + exact_candidate_rows:
        po_number = str(item_row.get("EBELN") or "").strip()
        po_item = str(item_row.get("EBELP") or "").strip()
        if po_number and po_item:
            po_item_status[(po_number, po_item)] = item_row
    po_numbers = sorted({str(r.get("EBELN") or "") for r in linked_po_rows if r.get("EBELN")})
    po_keys = sorted({(str(r.get("EBELN") or ""), str(r.get("EBELP") or "")) for r in linked_po_rows if r.get("EBELN") and r.get("EBELP")})
    if po_numbers:
        hb = {"mandt": "500"}
        hslots = []
        for i, po in enumerate(po_numbers[:100]):
            hb[f"po{i}"] = po
            hslots.append(f":po{i}")
        try:
            headers = _sap_rows("SELECT MANDT,EBELN,BSART,BSTYP,LOEKZ,FRGKE,AEDAT,LIFNR FROM SAPSR3.EKKO@S4 WHERE MANDT=:mandt AND EBELN IN ("+",".join(hslots)+") ORDER BY EBELN", hb, limit=min(limit, 200), timeout_ms=20000)
            evidence["purchase_order_headers"] = {"status": "ROWS_RETURNED" if headers else "NO_ROWS_IN_FILTERED_SCOPE", "rows": headers, "returned": len(headers), "truncated_or_limited": len(headers) >= min(limit, 200)}
        except Exception as exc:
            errors.append({"source": "purchase_order_headers", "error_type": type(exc).__name__, "message": str(exc)[:250]})
            evidence["purchase_order_headers"] = {"status": "UNVERIFIED_QUERY_ERROR", "rows": [], "error_type": type(exc).__name__, "message": str(exc)[:250]}
        if len(po_keys) <= 100:
            kb = {"mandt": "500"}
            preds = []
            for i, (po, item) in enumerate(po_keys):
                kb[f"po{i}"] = po
                kb[f"item{i}"] = item
                preds.append(f"(EBELN=:po{i} AND EBELP=:item{i})")
            where = " OR ".join(preds)
            for name, sql in {
                "schedule_lines": "SELECT MANDT,EBELN,EBELP,ETENR,EINDT,MENGE,WEMNG,DABMG FROM SAPSR3.EKET@S4 WHERE MANDT=:mandt AND ("+where+") ORDER BY EBELN,EBELP,ETENR",
                "supplier_confirmations": "SELECT MANDT,EBELN,EBELP,ETENS,EBTYP,EINDT,MENGE,DABMG,ERDAT,EZEIT,LOEKZ,KZDIS,XBLNR,VBELN,VBELP FROM SAPSR3.EKES@S4 WHERE MANDT=:mandt AND ("+where+") ORDER BY EBELN,EBELP,ETENS",
                "purchase_order_history": "SELECT MANDT,EBELN,EBELP,ZEKKN,VGABE,GJAHR,BELNR,BUZEI,BUDAT,MENGE,SHKZG,BWART FROM SAPSR3.EKBE@S4 WHERE MANDT=:mandt AND ("+where+") ORDER BY EBELN,EBELP,BUDAT,GJAHR,BELNR,BUZEI",
                "po_account_assignments": "SELECT MANDT,EBELN,EBELP,ZEKKN,AUFNR,PS_PSP_PNR,KOSTL,SAKTO,MENGE,VPROZ FROM SAPSR3.EKKN@S4 WHERE MANDT=:mandt AND ("+where+") ORDER BY EBELN,EBELP,ZEKKN",
            }.items():
                try:
                    rows = _sap_rows(sql, kb, limit=min(limit, 200), timeout_ms=20000)
                    is_schedule = name == "schedule_lines"
                    entry: dict[str, Any] = {
                        "status": "ROWS_RETURNED" if rows else "NO_ROWS_IN_FILTERED_SCOPE",
                        "rows": rows,
                        "returned": len(rows),
                        "truncated_or_limited": len(rows) >= min(limit, 200),
                        "po_keys_queried": len(po_keys),
                    }
                    if is_schedule and rows:
                        from decimal import Decimal, InvalidOperation

                        entry["grain"] = "EKET schedule-line (EBELN+EBELP+ETENR)"
                        entry["fields_semantics"] = {
                            "MENGE": "scheduled quantity per line",
                            "WEMNG": "physical received quantity per line; physical outstanding is MENGE-WEMNG",
                            "DABMG": "MRP-reduced quantity per line; in the verified project scope, MENGE-DABMG is the MRP-open calculation, not a universal SAP guarantee",
                        }
                        for schedule_row in rows:
                            def _quantity(field: str) -> Decimal | None:
                                value = schedule_row.get(field)
                                if value is None or str(value).strip() == "":
                                    return None
                                try:
                                    number = Decimal(str(value))
                                except (InvalidOperation, ValueError):
                                    return None
                                return number if number.is_finite() else None

                            menge = _quantity("MENGE")
                            wemng = _quantity("WEMNG")
                            dabmg = _quantity("DABMG")
                            physical_open = menge - wemng if menge is not None and wemng is not None else None
                            mrp_open = menge - dabmg if menge is not None and dabmg is not None else None
                            po_key = (
                                str(schedule_row.get("EBELN") or "").strip(),
                                str(schedule_row.get("EBELP") or "").strip(),
                            )
                            item_row = po_item_status.get(po_key)
                            loekz = str((item_row or {}).get("LOEKZ") or "").strip().upper()
                            elikz = str((item_row or {}).get("ELIKZ") or "").strip().upper()
                            item_status_known = item_row is not None and "LOEKZ" in item_row and "ELIKZ" in item_row
                            item_deleted = loekz in {"X", "L"}
                            item_complete = elikz == "X"
                            schedule_row["PHYSICAL_OUTSTANDING_QTY_CALCULATED"] = (
                                str(physical_open) if physical_open is not None else None
                            )
                            schedule_row["MRP_OPEN_QTY_CALCULATED"] = (
                                str(mrp_open) if mrp_open is not None else None
                            )
                            schedule_row["EKPO_LOEKZ"] = loekz or None
                            schedule_row["EKPO_ELIKZ"] = elikz or None
                            schedule_row["EKPO_INSMK"] = (item_row or {}).get("INSMK")
                            schedule_row["PO_ITEM_STATUS"] = (
                                "DELETED" if item_deleted else
                                "DELIVERY_COMPLETE" if item_complete else
                                "ACTIVE" if item_status_known else
                                "UNVERIFIED_ITEM_STATUS"
                            )
                            schedule_row["MRP_OPEN_QTY_ACTIVE_ITEM_ONLY"] = (
                                str(mrp_open)
                                if mrp_open is not None and item_status_known and not item_deleted and not item_complete
                                else None
                            )
                            schedule_row["MRP_OPEN_CALCULATION_STATUS"] = (
                                "UNVERIFIED_NULL_OR_INVALID_QUANTITY"
                                if menge is None or dabmg is None
                                else "EXCLUDED_DELETED_ITEM" if item_deleted
                                else "EXCLUDED_DELIVERY_COMPLETE_ITEM" if item_complete
                                else "UNVERIFIED_ITEM_STATUS" if not item_status_known
                                else "CALCULATED_ACTIVE_ITEM"
                            )
                        entry["interpretation"] = (
                            "EKPO item → EKET schedule-line mapping. PHYSICAL_OUTSTANDING_QTY_CALCULATED is MENGE-WEMNG. "
                            "MRP_OPEN_QTY_CALCULATED is MENGE-DABMG for this verified project scope only; "
                            "MRP_OPEN_QTY_ACTIVE_ITEM_ONLY is populated only when EKPO deletion/completion flags are verified active. "
                            "Null/invalid quantities and unknown item status remain unverified. This is not order allocation, "
                            "quality release, unrestricted-stock, or readiness proof."
                        )
                    evidence[name] = entry
                except Exception as exc:
                    errors.append({"source": name, "error_type": type(exc).__name__, "message": str(exc)[:250]})
                    evidence[name] = {"status": "UNVERIFIED_QUERY_ERROR", "rows": [], "error_type": type(exc).__name__, "message": str(exc)[:250]}
        else:
            for name in ("schedule_lines", "purchase_order_history", "po_account_assignments"):
                evidence[name] = {"status": "UNVERIFIED_TOO_MANY_PO_KEYS", "rows": [], "returned": 0, "po_keys_found": len(po_keys)}
    else:
        for name in ("purchase_order_headers", "schedule_lines", "supplier_confirmations", "purchase_order_history", "po_account_assignments"):
            evidence[name] = {"status": "NOT_QUERIED_NO_PO_KEYS", "rows": [], "returned": 0}
    pr_scope = evidence.get("purchase_requisitions", {})
    pr_keys_seen = {(str(r.get("BANFN") or ""), str(r.get("BNFPO") or "")) for r in pr_scope.get("rows", [])}
    candidate_pr_rows = evidence.get("candidate_pr_direct_items", {}).get("rows", [])
    exact_active_prs = [r for r in candidate_pr_rows if str(r.get("LOEKZ") or "").strip().upper() not in {"X", "L"}]
    missing_from_material_scope = [
        {"BANFN": str(r.get("BANFN") or ""), "BNFPO": str(r.get("BNFPO") or ""), "MATNR": str(r.get("MATNR") or ""), "LFDAT": str(r.get("LFDAT") or "")}
        for r in exact_active_prs
        if (str(r.get("BANFN") or ""), str(r.get("BNFPO") or "")) not in pr_keys_seen
        and str(r.get("LFDAT") or "") >= "20261001"
    ]
    if missing_from_material_scope:
        pr_scope["status"] = "UNVERIFIED_SCOPE_MISMATCH"
        pr_scope["scope_mismatch_exact_candidate_prs"] = missing_from_material_scope
        pr_scope["scope_mismatch_diagnostics"] = _diagnose_pr_scope_mismatch(
            missing_from_material_scope, plant_value, limit=10
        )
        pr_scope["interpretation"] = "Exact EBAN keys linked from live EKPO exist in the requested date/material scope but are absent from the broad material query. The exact-key predicate ladder records which filter, if any, excludes them. Do not treat the broad query's empty result as proof of no PRs."
    complete = not errors and not missing_from_material_scope and all(not v.get("truncated_or_limited") and not str(v.get("status","")).startswith("UNVERIFIED") for v in evidence.values())
    return {**base, "status": "VERIFIED_EVIDENCE_SCOPE" if complete else "PARTIAL", "evidence": evidence, "query_errors": errors, "coverage_complete": complete, "interpretation": "Material match is not order allocation. Exact PR keys take precedence over a contradictory broad material query. Check EBKN/EKKN AUFNR for order assignment. EKET dates are scheduled dates; EKBE rows are raw history, not net stock. No readiness verdict is produced."}

def material_procurement_evidence(material_no: str, plant: str = "6730", limit: int = 100) -> dict[str, Any]:
    """Read local PO schedule/confirmation projection; not an order allocation or shipment ledger."""
    if not material_no or len(material_no) > 40:
        raise ValueError("material_no must be non-empty")
    if not plant or len(plant) > 8:
        raise ValueError("plant must be non-empty")
    material_key = _sap_matnr_lookup(material_no)
    rows = _rows("""SELECT SUPPLIERNO, SUPPLIERNAME, POTYPE, PURCHASENO, ITEM,
                           CONFIRM_CATEGORY, SEQUENCE, CREATED, MATERIALNO, DESCRIPTION,
                           QUANTITY, UNIT, NETPRICE, PLANT, CURRENCY, WANTEDDATE,
                           CONFIRMQUANTITY, PRICEUNIT, GRPTIME, LEADTIME, MPN
                    FROM TRACE.MV_PURCHASE_ORDERS
                    WHERE MATERIALNO = :material_no AND PLANT = :plant
                    ORDER BY WANTEDDATE, PURCHASENO, ITEM, CONFIRM_CATEGORY, SEQUENCE""",
                 {"material_no": material_key, "plant": plant}, limit=limit, timeout_ms=30000)
    return {"source": "OEE.TRACE.MV_PURCHASE_ORDERS",
            "lineage": "SAPSR3.ZFWVN_PO_SCHED@S4 UNION ALL SAPSR3.ZFWVN_PO_CONF@S4",
            "grain": "PO item schedule/confirmation projection", "material_no": material_no,
            "material_key_normalized": material_key,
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

    predicates = ["MANDT = :mandt", "MATNR = :matnr", "WERKS = :plant"]
    binds: dict[str, Any] = {"mandt": "500", "matnr": _sap_material_key(material), "plant": plant_value}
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
                "metadata_rows_returned": len(columns),
                "metadata_page_size": 300,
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
    bom_alternative: str | None = None,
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
    alternative_filter = str(bom_alternative or "").strip().upper() or None
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if usage is not None and not re.fullmatch(r"[A-Z0-9_$#]{1,4}", usage):
        raise ValueError("bom_usage must contain 1..4 valid identifier characters")
    if alternative_filter is not None and not re.fullmatch(r"[A-Z0-9_$#]{1,4}", alternative_filter):
        raise ValueError("bom_alternative must contain 1..4 valid identifier characters")
    if isinstance(assignment_limit, bool) or not isinstance(assignment_limit, int) or not 1 <= assignment_limit <= 20:
        raise ValueError("assignment_limit must be between 1 and 20")
    if isinstance(item_limit_per_bom, bool) or not isinstance(item_limit_per_bom, int) or not 1 <= item_limit_per_bom <= 200:
        raise ValueError("item_limit_per_bom must be between 1 and 200")

    expected = {
        "MAST": ["MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL"],
        "STKO": ["MANDT", "STLNR", "STLAL", "STKOZ", "DATUV", "AENNR", "LKENZ", "STLST", "BMENG", "BMEIN"],
        "STAS": ["MANDT", "STLNR", "STLAL", "STLKN", "DATUV", "AENNR", "LKENZ", "STLTY"],
        "STPO": ["MANDT", "STLNR", "STLKN", "IDNRK", "MENGE", "MEINS", "POSTP", "LKENZ"],
    }
    schema = verify_sap_reference_schema(objects=["MAST", "STKO", "STAS", "STPO"], expected_fields=expected, timeout_ms=30000)
    schema_by_object = {item["object"]: item for item in schema["results"]}
    if any(schema_by_object[name]["status"] != "VERIFIED_FIELDS" for name in expected):
        return {
            "status": "UNVERIFIED_SCHEMA", "material_no": material,
            "plant": plant_value, "bom_usage": usage, "bom_alternative": alternative_filter, "assignments": [],
            "schema_evidence": schema["results"], "read_only": True,
            "interpretation": "Required MAST/STPO fields were not all verified; no BOM business-row query was executed.",
        }

    predicates = ["MANDT = :mandt", "MATNR = :matnr", "WERKS = :plant"]
    binds: dict[str, Any] = {"mandt": "500", "matnr": _sap_material_key(material), "plant": plant_value}
    if usage:
        predicates.append("STLAN = :bom_usage")
        binds["bom_usage"] = usage
    if alternative_filter:
        predicates.append("STLAL = :bom_alternative")
        binds["bom_alternative"] = alternative_filter
    assignment_sql = "SELECT MANDT, MATNR, WERKS, STLAN, STLNR, STLAL FROM SAPSR3.MAST@S4 WHERE " + " AND ".join(predicates) + " ORDER BY STLNR, STLAL"
    try:
        # Fetch one sentinel row beyond the cap to detect truncation precisely.
        assignment_rows = _sap_rows(assignment_sql, binds, limit=assignment_limit + 1, timeout_ms=30000)
        assignment_truncated = len(assignment_rows) > assignment_limit
        assignments = assignment_rows[:assignment_limit]
    except Exception as exc:
        return {"status": "UNVERIFIED_QUERY_ERROR", "material_no": material,
                "plant": plant_value, "bom_usage": usage, "bom_alternative": alternative_filter, "assignments": [],
                "schema_evidence": schema["results"], "error_type": type(exc).__name__,
                "error_message": str(exc)[:500], "read_only": True}

    results = []
    for assignment in assignments:
        bom_number = str(assignment.get("STLNR") or "").strip()
        alternative = str(assignment.get("STLAL") or "").strip()
        if not bom_number or not alternative:
            results.append({"assignment": assignment, "item_status": "UNVERIFIED_NO_BOM_NUMBER_OR_ALTERNATIVE", "items": [], "headers": [], "selection_nodes": []})
            continue
        query_errors = []
        headers: list[dict[str, Any]] = []
        selection_nodes: list[dict[str, Any]] = []
        items: list[dict[str, Any]] = []
        headers_truncated = selection_nodes_truncated = items_truncated = False
        try:
            header_rows = _sap_rows(
                "SELECT MANDT, STLNR, STLAL, STKOZ, DATUV, AENNR, LKENZ, STLST, BMENG, BMEIN "
                "FROM SAPSR3.STKO@S4 WHERE MANDT = :mandt AND STLNR = :stlnr AND STLAL = :stlal "
                "ORDER BY DATUV DESC, STKOZ DESC",
                {"mandt": "500", "stlnr": bom_number, "stlal": alternative},
                limit=51, timeout_ms=30000,
            )
            headers_truncated = len(header_rows) > 50
            headers = header_rows[:50]
        except Exception as exc:
            query_errors.append({"source": "STKO", "type": type(exc).__name__, "message": str(exc)[:300]})
        try:
            selection_rows = _sap_rows(
                "SELECT MANDT, STLNR, STLAL, STLKN, DATUV, AENNR, LKENZ, STLTY "
                "FROM SAPSR3.STAS@S4 WHERE MANDT = :mandt AND STLNR = :stlnr AND STLAL = :stlal "
                "ORDER BY STLKN, DATUV DESC",
                {"mandt": "500", "stlnr": bom_number, "stlal": alternative},
                limit=item_limit_per_bom + 1, timeout_ms=30000,
            )
            selection_nodes_truncated = len(selection_rows) > item_limit_per_bom
            selection_nodes = selection_rows[:item_limit_per_bom]
        except Exception as exc:
            query_errors.append({"source": "STAS", "type": type(exc).__name__, "message": str(exc)[:300]})
        try:
            item_rows = _sap_rows(
                "SELECT MANDT, STLNR, STLKN, STLTY, IDNRK, MENGE, MEINS, POSTP, LKENZ, DATUV "
                "FROM SAPSR3.STPO@S4 WHERE MANDT = :mandt AND STLNR = :stlnr "
                "ORDER BY STLKN, IDNRK",
                {"mandt": "500", "stlnr": bom_number},
                limit=item_limit_per_bom + 1, timeout_ms=30000,
            )
            items_truncated = len(item_rows) > item_limit_per_bom
            items = item_rows[:item_limit_per_bom]
        except Exception as exc:
            query_errors.append({"source": "STPO", "type": type(exc).__name__, "message": str(exc)[:300]})
        non_deleted_nodes = {str(row.get("STLKN") or "").strip() for row in selection_nodes if not str(row.get("LKENZ") or "").strip()}
        non_deleted_items = [row for row in items if not str(row.get("LKENZ") or "").strip()]
        selected_items = [row for row in non_deleted_items if str(row.get("STLKN") or "").strip() in non_deleted_nodes]
        item_status = "UNVERIFIED_QUERY_ERROR" if query_errors else "VERIFIED_ROWS" if items else "NOT_FOUND_IN_SCOPE"
        results.append({
            "assignment": assignment,
            "header_status": "VERIFIED_ROWS" if headers else "NOT_FOUND_IN_SCOPE" if not query_errors else "UNVERIFIED_QUERY_ERROR",
            "headers": headers,
            "header_rows_returned": len(headers),
            "selection_status": "VERIFIED_NONDELETED_NODE_MATCHES" if selection_nodes and selected_items else "VERIFIED_NO_NONDELETED_NODE_MATCHES" if selection_nodes else "UNVERIFIED_NO_SELECTION_ROWS",
            "selection_nodes": selection_nodes,
            "selection_nodes_returned": len(selection_nodes),
            "non_deleted_selection_node_count": len(non_deleted_nodes),
            "items": items,
            "items_returned": len(items),
            "non_deleted_items": non_deleted_items,
            "selected_non_deleted_items": selected_items,
            "selected_non_deleted_item_count": len(selected_items),
            "headers_truncated_or_limited": headers_truncated,
            "selection_nodes_truncated_or_limited": selection_nodes_truncated,
            "items_truncated_or_limited": items_truncated,
            "item_status": item_status,
            "query_errors": query_errors,
        })
    all_item_queries_ok = all(item["item_status"] in {"VERIFIED_ROWS", "NOT_FOUND_IN_SCOPE"} and item.get("header_status") in {"VERIFIED_ROWS", "NOT_FOUND_IN_SCOPE"} and item.get("selection_status") != "UNVERIFIED_NO_SELECTION_ROWS" for item in results)
    return {
        "status": "EVIDENCE_COLLECTED_NOT_VALIDATED_BOM" if assignments and all_item_queries_ok else "UNVERIFIED",
        "source_assignments": "SAPSR3.MAST@S4", "source_items": "SAPSR3.STPO@S4",
        "material_no": material, "plant": plant_value, "bom_usage": usage, "bom_alternative": alternative_filter,
        "assignments_returned": len(assignments), "assignment_limit": assignment_limit,
        "assignment_truncated_or_limited": assignment_truncated,
        "bom_evidence": results, "schema_evidence": schema["results"],
        "read_only": True,
        "missing_gates": ["BOM validity interval and status", "alternative BOM selection", "STKO/STAS relationship and effectivity", "item deletion and phantom semantics", "UOM validation", "recursive multi-level expansion", "production-version selection"],
        "interpretation": "Single-level assignment/item evidence only. This is not a validated BOM explosion and cannot be used as production-order demand or Material Readiness evidence without resolving the listed gates.",
    }



def production_version_evidence(
    order_no: str,
    plant: str,
    limit: int = 50,
) -> dict[str, Any]:
    """Read order-level AFPO production-version and matching MKAL evidence.

    This fixed-purpose read-only tool is deliberately conservative: it reports
    candidate/version metadata and does not claim that a BOM was selected unless
    AFPO carries a matching VERID and the version is valid for the order context.
    """
    order_value = str(order_no or "").strip()
    aufnr = _normalize_aufnr(order_value)
    plant_value = str(plant or "").strip().upper()
    if not aufnr:
        raise ValueError("order_no must be a numeric production-order identifier of at most 12 digits")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    expected = {
        "AFPO": ["MANDT", "AUFNR", "POSNR", "MATNR", "DWERK", "PWERK", "VERID", "PSMNG", "MEINS"],
        "MKAL": ["MANDT", "MATNR", "WERKS", "VERID", "ADATU", "BDATU", "BSTMI", "BSTMA", "STLAN", "STLAL"],
    }
    schema = verify_sap_reference_schema(
        objects=["AFPO", "MKAL"], expected_fields=expected, timeout_ms=30000
    )
    schema_by_object = {item["object"]: item for item in schema["results"]}
    if any(schema_by_object.get(name, {}).get("status") != "VERIFIED_FIELDS" for name in expected):
        return {
            "status": "UNVERIFIED_SCHEMA", "order_no": order_value,
            "normalized_aufnr": aufnr, "plant": plant_value,
            "order_items": [], "production_versions": [],
            "schema_evidence": schema["results"], "read_only": True,
            "missing_gates": ["AFPO/MKAL live field verification"],
        }

    try:
        order_items = _sap_rows(
            "SELECT MANDT, AUFNR, POSNR, MATNR, DWERK, PWERK, VERID, PSMNG, MEINS "
            "FROM SAPSR3.AFPO@S4 WHERE MANDT = :mandt AND AUFNR = :aufnr "
            "ORDER BY POSNR",
            {"mandt": "500", "aufnr": aufnr},
            limit=min(limit, 20), timeout_ms=30000,
        )
    except Exception as exc:
        return {
            "status": "UNVERIFIED_QUERY_ERROR", "order_no": order_value,
            "normalized_aufnr": aufnr, "plant": plant_value,
            "order_items": [], "production_versions": [],
            "schema_evidence": schema["results"], "error_type": type(exc).__name__,
            "error_message": str(exc)[:500], "read_only": True,
        }

    order_date_evidence: dict[str, Any] = {
        "source": "TRACE.MV_PP_ORDER",
        "status": "UNVERIFIED_NOT_QUERIED",
        "basic_start_date": None, "basic_finish_date": None,
        "scheduled_start_date": None, "scheduled_finish_date": None,
    }
    try:
        date_rows = _rows(
            "SELECT AUFNR, GSTRP, GLTRP, GSTRS, GLTRS FROM TRACE.MV_PP_ORDER "
            "WHERE AUFNR = :aufnr AND ROWNUM <= :row_limit",
            {"aufnr": aufnr, "row_limit": 2}, limit=2, timeout_ms=15000,
        )
        if len(date_rows) == 1:
            row = date_rows[0]
            order_date_evidence.update({
                "status": "VERIFIED",
                "basic_start_date": row.get("GSTRP"),
                "basic_finish_date": row.get("GLTRP"),
                "scheduled_start_date": row.get("GSTRS"),
                "scheduled_finish_date": row.get("GLTRS"),
            })
        else:
            order_date_evidence["status"] = "UNVERIFIED_AMBIGUOUS_ROWS" if date_rows else "UNVERIFIED_NO_ORDER_DATE_ROW"
    except Exception as exc:
        order_date_evidence.update({"status": "UNVERIFIED_QUERY_ERROR", "error_type": type(exc).__name__})

    version_results: list[dict[str, Any]] = []
    query_errors: list[dict[str, str]] = []
    for item in order_items:
        material = str(item.get("MATNR") or "").strip()
        verid = str(item.get("VERID") or "").strip()
        item_plant = str(item.get("DWERK") or item.get("PWERK") or plant_value).strip().upper()
        if not material:
            version_results.append({
                "order_item": item, "status": "UNVERIFIED_NO_MATERIAL",
                "versions": [], "selected_version": None,
            })
            continue
        predicates = ["MANDT = :mandt", "MATNR = :matnr", "WERKS = :werks"]
        binds: dict[str, Any] = {
            "mandt": "500", "matnr": material, "werks": plant_value or item_plant
        }
        if verid:
            predicates.append("VERID = :verid")
            binds["verid"] = verid
        sql = (
            "SELECT MANDT, MATNR, WERKS, VERID, ADATU, BDATU, BSTMI, BSTMA, "
            "STLAN, STLAL, PLNTY, PLNNR, ALNAL "
            "FROM SAPSR3.MKAL@S4 WHERE " + " AND ".join(predicates) +
            " ORDER BY VERID, ADATU, BDATU"
        )
        try:
            versions = _sap_rows(sql, binds, limit=limit, timeout_ms=30000)
            selected_version = versions[0] if verid and len(versions) == 1 else None
            validity_check: dict[str, Any] = {"status": "UNVERIFIED"}
            if selected_version is not None and order_date_evidence.get("status") == "VERIFIED":
                explosion_date = str(order_date_evidence.get("basic_start_date") or "").replace("-", "")
                valid_from = str(selected_version.get("ADATU") or "").replace("-", "")
                valid_to = str(selected_version.get("BDATU") or "").replace("-", "")
                if all(re.fullmatch(r"\d{8}", value) for value in (explosion_date, valid_from, valid_to)):
                    validity_check = {
                        "status": "BASIC_START_DATE_WITHIN_VERSION_VALIDITY" if valid_from <= explosion_date <= valid_to else "BASIC_START_DATE_OUTSIDE_VERSION_VALIDITY",
                        "comparison_date": explosion_date,
                        "valid_from": valid_from,
                        "valid_to": valid_to,
                        "note": "Uses production-order basic start date as a comparison proxy; the actual BOM explosion date/revision status must still be confirmed.",
                    }
                else:
                    validity_check = {"status": "UNVERIFIED_INVALID_OR_MISSING_DATE"}
            lot_size_check: dict[str, Any] = {"status": "UNVERIFIED"}
            if selected_version is not None:
                try:
                    order_qty = float(item.get("PSMNG"))
                    min_qty = float(selected_version.get("BSTMI"))
                    max_qty = float(selected_version.get("BSTMA"))
                    lot_size_check = {
                        "status": "NUMERIC_RANGE_CHECK_ONLY",
                        "order_quantity": order_qty,
                        "order_uom": item.get("MEINS"),
                        "minimum_quantity": min_qty,
                        "maximum_quantity": max_qty,
                        "within_numeric_range": min_qty <= order_qty <= max_qty,
                        "note": "Numerical comparison only; confirm SAP production-version lot-size UOM semantics before treating as a closed gate.",
                    }
                except (TypeError, ValueError):
                    lot_size_check = {"status": "UNVERIFIED_MISSING_OR_NONNUMERIC_QUANTITY"}
            version_results.append({
                "order_item": item,
                "order_item_plant": item_plant,
                "order_verid": verid or None,
                "lot_size_check": lot_size_check,
                "validity_check": validity_check,
                "status": (
                    "MATCHED_ORDER_PRODUCTION_VERSION"
                    if verid and len(versions) == 1
                    else "AMBIGUOUS_MATCHING_VERSION_ROWS"
                    if verid and len(versions) > 1
                    else "CANDIDATE_VERSIONS_ONLY"
                    if versions
                    else "UNVERIFIED_NO_MATCHING_VERSION_ROWS"
                ),
                "versions": versions,
                "selected_version": selected_version,
                "truncated_or_limited": len(versions) == limit,
            })
        except Exception as exc:
            query_errors.append({"source": "MKAL", "type": type(exc).__name__, "message": str(exc)[:300]})
            version_results.append({
                "order_item": item, "order_item_plant": item_plant,
                "order_verid": verid or None, "status": "UNVERIFIED_QUERY_ERROR",
                "versions": [], "selected_version": None,
                "error_type": type(exc).__name__, "error_message": str(exc)[:300],
            })

    selected_count = sum(1 for row in version_results if row.get("status") == "MATCHED_ORDER_PRODUCTION_VERSION")
    status = (
        "VERIFIED_ORDER_PRODUCTION_VERSION_ROWS"
        if order_items and selected_count == len(order_items) and not query_errors
        else "UNVERIFIED_NO_AFPO_ROWS"
        if not order_items and not query_errors
        else "UNVERIFIED"
    )
    return {
        "status": status, "source_order_items": "SAPSR3.AFPO@S4",
        "source_production_versions": "SAPSR3.MKAL@S4",
        "order_no": order_value, "normalized_aufnr": aufnr,
        "plant": plant_value, "order_items": order_items,
        "order_items_returned": len(order_items),
        "order_items_truncated_or_limited": len(order_items) == min(limit, 20),
        "production_versions": version_results,
        "production_versions_matched": selected_count,
        "order_date_evidence": order_date_evidence,
        "schema_evidence": schema["results"], "query_errors": query_errors,
        "read_only": True,
        "missing_gates": [
            "Confirm the actual BOM explosion date/revision status; basic start date is only a comparison proxy",
            "Confirm production-version lot-size UOM semantics; numeric range check is not a complete UOM validation",
            "Compare MKAL STLAN/STLAL to the effective MAST/STKO/STAS/STPO BOM",
            "Verify no subsequent order master-data reread changed the selected components",
        ],
        "interpretation": (
            "AFPO/MKAL row evidence only. A matching VERID identifies the order's referenced "
            "production version, but does not by itself prove effective BOM selection or readiness."
        ),
    }


def quality_release_evidence(
    material_no: str,
    plant: str,
    po_number: str | None = None,
    batch: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Collect bounded inspection-lot and usage-decision evidence without interpreting custom codes."""
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    po_value = str(po_number or "").strip()
    batch_value = str(batch or "").strip()
    if po_value and not re.fullmatch(r"[0-9A-Za-z]{1,20}", po_value):
        raise ValueError("po_number contains unsupported characters")
    if batch_value and not re.fullmatch(r"[0-9A-Za-z_$#.-]{1,40}", batch_value):
        raise ValueError("batch contains unsupported characters")

    required = {
        "QALS": ["MANDANT", "PRUEFLOS", "MATNR", "WERK", "CHARG", "EBELN", "EBELP", "INSMK", "BWART", "ERSTELDAT", "ENSTEHDAT"],
        "QAVE": ["MANDANT", "PRUEFLOS", "VCODEGRP", "VCODE", "VDATUM", "VAENAME", "VBEWERTUNG", "DBEWERTUNG", "VFOLGEAKTI", "VEZEITAEN", "VEZEITERF"],
    }
    schema = verify_sap_reference_schema(objects=["QALS", "QAVE"], expected_fields=required, timeout_ms=30000)
    schema_by_object = {item["object"]: item for item in schema.get("results", [])}
    if any(schema_by_object.get(name, {}).get("status") != "VERIFIED_FIELDS" for name in required):
        return {"status": "UNVERIFIED_SCHEMA", "schema_evidence": schema_by_object, "inspection_lots": [], "usage_decisions": [], "read_only": True,
                "interpretation": "Required QALS/QAVE metadata is incomplete; business-row queries were not executed."}

    lot_binds: dict[str, Any] = {"mandt": "500", "matnr": _sap_material_key(material), "plant": plant_value}
    lot_filters = ["MANDANT = :mandt", "MATNR = :matnr", "WERK = :plant"]
    if po_value:
        lot_filters.append("EBELN = :po_number")
        lot_binds["po_number"] = po_value
    if batch_value:
        lot_filters.append("CHARG = :batch")
        lot_binds["batch"] = batch_value
    lot_sql = """SELECT MANDANT, PRUEFLOS, MATNR, WERK, CHARG, EBELN, EBELP,
                        INSMK, BWART, ERSTELDAT, ENSTEHDAT
                 FROM SAPSR3.QALS@S4
                 WHERE """ + " AND ".join(lot_filters) + " ORDER BY PRUEFLOS"
    try:
        lots = _sap_rows(lot_sql, lot_binds, limit=limit, timeout_ms=300000)
    except Exception as exc:
        return {"status": "UNVERIFIED_QUERY_ERROR", "source": "SAPSR3.QALS@S4", "inspection_lots": [], "usage_decisions": [],
                "error_type": type(exc).__name__, "error_message": str(exc)[:500], "read_only": True}
    if not lots:
        return {"status": "NOT_FOUND_IN_SCOPE", "source": "SAPSR3.QALS/QAVE@S4", "inspection_lots": [], "usage_decisions": [],
                "limit": limit, "read_only": True, "interpretation": "No matching inspection lot rows were returned in this filter scope; this does not prove no quality records exist elsewhere."}

    lot_numbers = list(dict.fromkeys(str(row.get("PRUEFLOS") or "").strip() for row in lots if row.get("PRUEFLOS")))
    decision_binds: dict[str, Any] = {"mandt": "500"}
    placeholders = []
    for index, lot_no in enumerate(lot_numbers):
        bind_name = f"lot_{index}"
        placeholders.append(f":{bind_name}")
        decision_binds[bind_name] = lot_no
    decisions: list[dict[str, Any]] = []
    decision_error = None
    if placeholders:
        decision_sql = """SELECT MANDANT, PRUEFLOS, VCODEGRP, VCODE, VDATUM,
                                  VAENAME, VBEWERTUNG, DBEWERTUNG, VFOLGEAKTI,
                                  VEZEITAEN, VEZEITERF
                           FROM SAPSR3.QAVE@S4
                           WHERE MANDANT = :mandt AND PRUEFLOS IN (""" + ", ".join(placeholders) + ") ORDER BY PRUEFLOS, VDATUM DESC, VEZEITAEN DESC, VEZEITERF DESC"
        try:
            decisions = _sap_rows(decision_sql, decision_binds, limit=limit, timeout_ms=300000)
        except Exception as exc:
            decision_error = {"type": type(exc).__name__, "message": str(exc)[:500]}
    limited = len(lots) == limit or len(decisions) == limit
    status = "UNVERIFIED_QUERY_ERROR" if decision_error else "PARTIAL" if limited or not decisions else "VERIFIED_ROWS"
    return {
        "status": status,
        "source": "SAPSR3.QALS + SAPSR3.QAVE@S4",
        "material_no": material, "plant": plant_value, "po_number": po_value or None, "batch": batch_value or None,
        "inspection_lots": lots, "inspection_lot_count": len(lots), "inspection_lots_limited": len(lots) == limit,
        "usage_decisions": decisions, "usage_decision_count": len(decisions), "usage_decisions_limited": len(decisions) == limit,
        "usage_decision_error": decision_error, "schema_evidence": {name: {"status": item.get("status"), "fields": item.get("fields")} for name, item in schema_by_object.items()},
        "read_only": True,
        "interpretation": "Returns inspection-lot links and raw usage-decision fields. Custom code meaning, decision recency/currentness and resulting eligible-stock posting must be independently verified; this tool does not certify quality release or readiness.",
    }



def qm_code_text_evidence(
    code_group: str,
    code: str,
    language: str = "E",
    limit: int = 20,
) -> dict[str, Any]:
    """Read SAP QM usage-decision catalog text for a specific code group/code."""
    group_value = str(code_group or "").strip().upper()
    code_value = str(code or "").strip().upper()
    language_value = str(language or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9_$#]{1,8}", group_value):
        raise ValueError("code_group must contain 1..8 valid characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", code_value):
        raise ValueError("code must contain 1..4 valid characters")
    if not re.fullmatch(r"[A-Z]", language_value):
        raise ValueError("language must be a one-character SAP language key")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    required = ["MANDT", "KATALOGART", "CODEGRUPPE", "CODE", "SPRACHE", "VERSION",
                "GUELTIGAB", "KURZTEXT", "LTEXTV", "INAKTIV", "GELOESCHT"]
    schema = verify_sap_reference_schema(
        objects=["QPCT"], expected_fields={"QPCT": required}, timeout_ms=30000
    )
    schema_result = schema.get("results", [{}])[0]
    if schema_result.get("status") != "VERIFIED_FIELDS":
        return {
            "status": "UNVERIFIED_SCHEMA", "code_group": group_value,
            "code": code_value, "language": language_value,
            "catalog_type": "3", "rows": [], "schema_evidence": schema_result,
            "read_only": True,
            "interpretation": "QPCT fields were not fully verified; no business-row query was executed.",
        }
    sql = (
        "SELECT MANDT, KATALOGART, CODEGRUPPE, CODE, SPRACHE, VERSION, "
        "GUELTIGAB, KURZTEXT, LTEXTV, INAKTIV, GELOESCHT "
        "FROM SAPSR3.QPCT@S4 WHERE MANDT = :mandt AND KATALOGART = :catalog "
        "AND CODEGRUPPE = :code_group AND CODE = :code AND SPRACHE = :language "
        "ORDER BY GUELTIGAB DESC, VERSION DESC"
    )
    try:
        rows = _sap_rows(sql, {
            "mandt": "500", "catalog": "3", "code_group": group_value,
            "code": code_value, "language": language_value,
        }, limit=limit, timeout_ms=30000)
    except Exception as exc:
        return {
            "status": "UNVERIFIED_QUERY_ERROR", "code_group": group_value,
            "code": code_value, "language": language_value, "catalog_type": "3",
            "rows": [], "schema_evidence": schema_result,
            "error_type": type(exc).__name__, "error_message": str(exc)[:500],
            "read_only": True,
        }
    return {
        "status": "VERIFIED_ROWS" if rows else "NOT_FOUND_IN_SCOPE",
        "source": "SAPSR3.QPCT@S4", "catalog_type": "3",
        "code_group": group_value, "code": code_value, "language": language_value,
        "rows": rows, "returned": len(rows), "limit": limit,
        "truncated_or_limited": len(rows) == limit,
        "schema_evidence": {"status": schema_result.get("status"), "fields": schema_result.get("fields")},
        "read_only": True,
        "interpretation": "Catalog text/status evidence only. A code's short text does not establish configured automatic stock posting, custom follow-up-action behavior, or current stock eligibility.",
    }





def qm_material_document_link_evidence(inspection_lot: str, limit: int = 30) -> dict[str, Any]:
    """Resolve inspection-lot material documents through SAP QAMB and MATDOC."""
    lot = str(inspection_lot or "").strip()
    if not re.fullmatch(r"\d{1,12}", lot):
        raise ValueError("inspection_lot must be numeric")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    expected = {
        "QAMB": ["MANDANT", "PRUEFLOS", "ZAEHLER", "TYP", "MBLNR", "MJAHR", "ZEILE", "CPUDT", "CPUTM"],
        "MATDOC": ["MANDT", "MBLNR", "MJAHR", "ZEILE", "MATNR", "WERKS", "LGORT", "CHARG", "BWART", "STOCK_QTY", "RECORD_TYPE", "QINSPST", "INSMK", "CANCELLATION_TYPE", "SMBLN", "SJAHR", "SMBLP"],
    }
    schema = verify_sap_reference_schema(objects=list(expected), expected_fields=expected, timeout_ms=30000)
    schema_rows = schema.get("results", [])
    by_object = {row.get("object"): row for row in schema_rows}
    failed = [name for name in expected if by_object.get(name, {}).get("status") != "VERIFIED_FIELDS"]
    if failed:
        return {"status": "UNVERIFIED_SCHEMA", "inspection_lot": lot, "schema_evidence": schema_rows, "schema_failures": failed, "read_only": True}
    try:
        links = _sap_rows(
            "SELECT MANDANT, PRUEFLOS, ZAEHLER, TYP, MBLNR, MJAHR, ZEILE, CPUDT, CPUTM "
            "FROM SAPSR3.QAMB@S4 WHERE MANDANT = :mandt AND PRUEFLOS = :lot ORDER BY ZAEHLER",
            {"mandt": "500", "lot": lot}, limit=limit, timeout_ms=30000)
    except Exception as exc:
        return {"status": "UNVERIFIED_QAMB_QUERY_ERROR", "inspection_lot": lot, "error_type": type(exc).__name__, "error_message": str(exc)[:300], "read_only": True}
    documents = []
    errors = []
    for link in links:
        binds = {"mblnr": str(link.get("MBLNR") or ""), "mjahr": str(link.get("MJAHR") or ""), "zeile": str(link.get("ZEILE") or "")}
        doc = {"qamb_link": link, "matdoc_rows": []}
        if not all(binds.values()):
            doc["status"] = "UNVERIFIED_INCOMPLETE_DOCUMENT_KEY"
            documents.append(doc)
            continue
        try:
            doc["matdoc_rows"] = _sap_rows(
                "SELECT MANDT, MBLNR, MJAHR, ZEILE, MATNR, WERKS, LGORT, CHARG, BWART, STOCK_QTY, RECORD_TYPE, QINSPST, INSMK, CANCELLATION_TYPE, SMBLN, SJAHR, SMBLP "
                "FROM SAPSR3.MATDOC@S4 WHERE MANDT = :mandt AND MBLNR = :mblnr "
                "AND MJAHR = :mjahr AND ZEILE = :zeile ORDER BY RECORD_TYPE",
                {"mandt": "500", "mblnr": binds["mblnr"], "mjahr": binds["mjahr"], "zeile": binds["zeile"]}, limit=10, timeout_ms=30000)
            doc["status"] = "MATDOC_MATCHED" if doc["matdoc_rows"] else "NO_MATDOC_ROW_FOR_QAMB_KEY"
        except Exception as exc:
            doc["status"] = "UNVERIFIED_MATDOC_QUERY_ERROR"
            doc["error_type"] = type(exc).__name__
            doc["error_message"] = str(exc)[:300]
            errors.append({"error_type": type(exc).__name__, "error_message": str(exc)[:300]})
        documents.append(doc)
    return {"status": "VERIFIED_ROWS" if links and not errors else ("NOT_FOUND_IN_SCOPE" if not links else "PARTIAL"), "source": ["SAPSR3.QAMB@S4", "SAPSR3.MATDOC@S4"], "inspection_lot": lot, "qamb_links_returned": len(links), "documents": documents, "query_errors": errors, "schema_evidence": [{"object": r.get("object"), "status": r.get("status")} for r in schema_rows], "read_only": True, "interpretation": "QAMB is the SAP QM inspection-lot to material-document link. QAMB TYP values should be interpreted using verified SAP reference semantics; MATDOC rows include complementary record types and must not be blindly summed."}


def qm_selected_set_posting_evidence(inspection_lot: str, limit: int = 20) -> dict[str, Any]:
    """Read QAVE and matching QM selected-set posting configuration without side effects."""
    lot = str(inspection_lot or "").strip()
    if not re.fullmatch(r"\d{1,12}", lot):
        raise ValueError("inspection_lot must be a numeric SAP inspection lot identifier")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    expected = {
        "QAVE": ["MANDANT", "PRUEFLOS", "ZAEHLER", "VKATART", "VWERKS", "VAUSWAHLMG", "VCODEGRP", "VCODE", "VBEWERTUNG", "DBEWERTUNG", "VFOLGEAKTI", "VDATUM", "QFOL_UP_EXE"],
        "QPAC": ["MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "CODEGRUPPE", "CODE", "VERSIONAM", "VERSIONCD", "GUELTIGAB", "BEWERTUNG", "FOLGEAKTI", "BB_VORSCH", "BB_DUNKEL", "FELDNAME", "GELOESCHT"],
        "QPAM": ["MANDT", "WERKS", "KATALOGART", "AUSWAHLMGE", "STATUS", "DEFAULTCODEGR", "DEFAULTCODE", "VERWENDUNG"],
        "TQ07": ["MANDT", "FOLGEAKTI", "QFOART", "FOLGEAKTI_EWM", "STATUS"],
    }
    schema = verify_sap_reference_schema(objects=list(expected), expected_fields=expected, timeout_ms=30000)
    schema_results = schema.get("results", [])
    by_object = {row.get("object"): row for row in schema_results}
    failed = [name for name in expected if by_object.get(name, {}).get("status") != "VERIFIED_FIELDS"]
    if failed:
        return {"status": "UNVERIFIED_SCHEMA", "inspection_lot": lot, "schema_evidence": schema_results, "schema_failures": failed, "read_only": True, "interpretation": "Required live DDIC fields were not all verified; configuration rows were not queried."}
    try:
        decisions = _sap_rows(
            "SELECT MANDANT, PRUEFLOS, ZAEHLER, VKATART, VWERKS, VAUSWAHLMG, VCODEGRP, VCODE, VBEWERTUNG, DBEWERTUNG, VFOLGEAKTI, VDATUM, QFOL_UP_EXE FROM SAPSR3.QAVE@S4 WHERE MANDANT = :mandt AND PRUEFLOS = :lot ORDER BY ZAEHLER DESC",
            {"mandt": "500", "lot": lot}, limit=min(limit, 20), timeout_ms=30000)
    except Exception as exc:
        return {"status": "UNVERIFIED_QAVE_QUERY_ERROR", "inspection_lot": lot, "error_type": type(exc).__name__, "error_message": str(exc)[:300], "schema_evidence": schema_results, "read_only": True}
    details = []
    errors = []
    for decision in decisions:
        binds = {"mandt": str(decision.get("MANDANT") or "500"), "plant": str(decision.get("VWERKS") or ""), "catalog": str(decision.get("VKATART") or "3"), "selected_set": str(decision.get("VAUSWAHLMG") or ""), "code_group": str(decision.get("VCODEGRP") or ""), "code": str(decision.get("VCODE") or "")}
        detail = {"qave": decision, "selected_set": [], "selected_code": [], "follow_up_action": []}
        if not all(binds[k] for k in ("plant", "selected_set", "code_group", "code")):
            detail["status"] = "UNVERIFIED_INCOMPLETE_QAVE_KEY"
            details.append(detail)
            continue
        try:
            detail["selected_code"] = _sap_rows(
                "SELECT MANDT, WERKS, KATALOGART, AUSWAHLMGE, CODEGRUPPE, CODE, VERSIONAM, VERSIONCD, GUELTIGAB, BEWERTUNG, FOLGEAKTI, BB_VORSCH, BB_DUNKEL, FELDNAME, GELOESCHT FROM SAPSR3.QPAC@S4 WHERE MANDT = :mandt AND WERKS = :plant AND KATALOGART = :catalog AND AUSWAHLMGE = :selected_set AND CODEGRUPPE = :code_group AND CODE = :code ORDER BY GUELTIGAB DESC, VERSIONAM DESC",
                binds, limit=10, timeout_ms=30000)
            detail["selected_set"] = _sap_rows(
                "SELECT MANDT, WERKS, KATALOGART, AUSWAHLMGE, STATUS, DEFAULTCODEGR, DEFAULTCODE, VERWENDUNG FROM SAPSR3.QPAM@S4 WHERE MANDT = :mandt AND WERKS = :plant AND KATALOGART = :catalog AND AUSWAHLMGE = :selected_set",
                {"mandt": binds["mandt"], "plant": binds["plant"], "catalog": binds["catalog"], "selected_set": binds["selected_set"]},
                limit=5, timeout_ms=30000)
            follow_codes = sorted({str(row.get("FOLGEAKTI")) for row in detail["selected_code"] if row.get("FOLGEAKTI")})
            for follow_code in follow_codes[:5]:
                detail["follow_up_action"].extend(_sap_rows(
                    "SELECT MANDT, FOLGEAKTI, QFOART, FOLGEAKTI_EWM, STATUS FROM SAPSR3.TQ07@S4 WHERE MANDT = :mandt AND FOLGEAKTI = :follow_code",
                    {"mandt": binds["mandt"], "follow_code": follow_code}, limit=5, timeout_ms=20000))
            detail["status"] = "CONFIG_ROWS_RETURNED" if detail["selected_code"] else "NO_QPAC_MATCH_FOR_QAVE_KEY"
        except Exception as exc:
            detail["status"] = "UNVERIFIED_CONFIGURATION_QUERY_ERROR"
            detail["error_type"] = type(exc).__name__
            detail["error_message"] = str(exc)[:300]
            errors.append({"error_type": type(exc).__name__, "error_message": str(exc)[:300]})
        details.append(detail)
    return {"status": "VERIFIED_ROWS" if decisions and not errors else ("NOT_FOUND_IN_SCOPE" if not decisions else "PARTIAL"), "source": ["SAPSR3.QAVE@S4", "SAPSR3.QPAC@S4", "SAPSR3.QPAM@S4", "SAPSR3.TQ07@S4"], "inspection_lot": lot, "qave_rows_returned": len(decisions), "decisions": details, "query_errors": errors, "schema_evidence": [{"object": r.get("object"), "status": r.get("status")} for r in schema_results], "read_only": True, "interpretation": "QPAC BB_VORSCH and BB_DUNKEL are raw selected-set stock-posting proposal/background-processing flags; values require local domain semantics. QAVE QFOL_UP_EXE and TQ07 follow-up metadata are separate evidence. This tool does not post stock or prove current stock eligibility."}


def dwh_material_readiness_metadata_evidence(limit: int = 200) -> dict[str, Any]:
    """Discover columns for the approved supplementary DWH_PROD material sources."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 300:
        raise ValueError("limit must be between 1 and 300")
    objects = [
        "MATERIAL", "MATERIAL_PLANT", "BATCH_STOCKS", "INVENTORY",
        "MATERIAL_ALLOCATION", "PURCHASE_ORDERS", "PURCHASE_ORDER_ITEMS",
        "PURCHASE_ORDER_SCHEDULES", "GOODS_RECEIPTS", "MATERIAL_DOCUMENTS",
    ]
    try:
        ping = _sap_rows(
            "SELECT 1 AS DWH_LINK_OK FROM DUAL@DWH_PROD WHERE ROWNUM <= :row_limit",
            {"row_limit": 1}, limit=1, timeout_ms=15000,
        )
    except Exception as exc:
        return {
            "status": "UNVERIFIED_DWH_LINK_ERROR", "source": "DWH_PROD",
            "objects": [], "columns": [], "error_type": type(exc).__name__,
            "error_message": str(exc)[:300], "read_only": True,
        }
    try:
        rows = _sap_rows(
            "SELECT OWNER, TABLE_NAME, COLUMN_NAME, DATA_TYPE, DATA_LENGTH, "
            "DATA_PRECISION, DATA_SCALE, NULLABLE, COLUMN_ID "
            "FROM ALL_TAB_COLUMNS@DWH_PROD "
            "WHERE OWNER = :owner AND TABLE_NAME IN ("
            + ", ".join(f":obj{i}" for i in range(len(objects)))
            + ") ORDER BY TABLE_NAME, COLUMN_ID",
            {"owner": "SAP", **{f"obj{i}": name for i, name in enumerate(objects)}},
            limit=limit, timeout_ms=30000,
        )
    except Exception as exc:
        return {
            "status": "UNVERIFIED_DWH_METADATA_ERROR", "source": "ALL_TAB_COLUMNS@DWH_PROD",
            "dwh_link_reachable": bool(ping), "objects": objects, "columns": [],
            "error_type": type(exc).__name__, "error_message": str(exc)[:300],
            "read_only": True,
        }
    found = sorted({str(row.get("TABLE_NAME")) for row in rows if row.get("TABLE_NAME")})
    catalog_rows: list[dict[str, Any]] = []
    catalog_error: dict[str, str] | None = None
    try:
        catalog_rows = _sap_rows(
            "SELECT OWNER, OBJECT_NAME, OBJECT_TYPE, STATUS, LAST_DDL_TIME "
            "FROM ALL_OBJECTS@DWH_PROD "
            "WHERE OBJECT_TYPE IN (:table_type, :view_type) "
            "AND (UPPER(OBJECT_NAME) LIKE :material_pattern "
            "OR UPPER(OBJECT_NAME) LIKE :stock_pattern "
            "OR UPPER(OBJECT_NAME) LIKE :inventory_pattern "
            "OR UPPER(OBJECT_NAME) LIKE :purchase_pattern "
            "OR UPPER(OBJECT_NAME) LIKE :receipt_pattern "
            "OR UPPER(OBJECT_NAME) LIKE :allocation_pattern "
            "OR UPPER(OBJECT_NAME) LIKE :transfer_pattern) "
            "ORDER BY OWNER, OBJECT_NAME, OBJECT_TYPE",
            {"table_type": "TABLE", "view_type": "VIEW", "material_pattern": "%MATERIAL%",
             "stock_pattern": "%STOCK%", "inventory_pattern": "%INVENTORY%",
             "purchase_pattern": "%PURCH%", "receipt_pattern": "%RECEIPT%",
             "allocation_pattern": "%ALLOC%", "transfer_pattern": "%TRANSFER%"},
            limit=limit, timeout_ms=30000,
        )
    except Exception as exc:
        catalog_error = {"error_type": type(exc).__name__, "error_message": str(exc)[:300]}
    return {
        "status": "VERIFIED_METADATA" if rows else "UNVERIFIED_NO_METADATA_ROWS",
        "source": "ALL_TAB_COLUMNS@DWH_PROD", "owner": "SAP",
        "dwh_link_reachable": bool(ping), "objects_requested": objects,
        "objects_found": found, "columns": rows, "returned": len(rows),
        "catalog_objects": catalog_rows, "catalog_objects_returned": len(catalog_rows),
        "catalog_truncated_or_limited": len(catalog_rows) == limit,
        "catalog_error": catalog_error,
        "limit": limit, "truncated_or_limited": len(rows) == limit,
        "read_only": True,
        "interpretation": "Supplementary DWH metadata only; no row-level stock or supply conclusions are made. Follow with bounded, object-specific queries only after reviewing the returned columns.",
    }



def dwh_material_readiness_snapshot(
    material_no: str,
    plant: str,
    batch: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Read narrowly filtered supplementary DWH material, plant and batch-stock evidence."""
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    batch_value = str(batch or "").strip()
    if not material or len(material) > 40:
        raise ValueError("material_no is required and must be <= 40 characters")
    if not re.fullmatch(r"[A-Z0-9]{1,8}", plant_value):
        raise ValueError("plant must be 1..8 alphanumeric characters")
    if batch_value and len(batch_value) > 40:
        raise ValueError("batch must be <= 40 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    material_padded = _sap_material_key(material)
    common_binds = {"material": material, "material_padded": material_padded}
    output: dict[str, Any] = {
        "status": "PARTIAL", "source": "SAP.*@DWH_PROD",
        "material_input": material, "material_padded_candidate": material_padded,
        "plant": plant_value, "batch_filter": batch_value or None,
        "read_only": True, "evidence": {},
    }
    queries = {
        "material_master": (
            "SELECT MATERIAL_NUMBER, DESCRIPTION_EN, MATERIAL_TYPE, MATERIAL_GROUP, "
            "BASE_UNIT, ORDER_UNIT, MATERIAL_STATUS_CROSS_PLANT "
            "FROM SAP.MATERIAL@DWH_PROD WHERE MATERIAL_NUMBER IN (:material, :material_padded) "
            "ORDER BY MATERIAL_NUMBER",
            common_binds,
        ),
        "material_plant": (
            "SELECT MATERIAL_NUMBER, PLANT, PURCHASER_GROUP, MRP_TYPE, MRP_CONTROLLER, "
            "PROCUREMENT_TYPE, SPECIAL_PROCUREMENT_TYPE, SAFETY_STOCK, MINIMUM_LOT_SIZE, "
            "MAXIMUM_LOT_SIZE, MATERIAL_STATUS_PLANT_SPECIFIC "
            "FROM SAP.MATERIAL_PLANT@DWH_PROD "
            "WHERE MATERIAL_NUMBER IN (:material, :material_padded) AND PLANT = :plant "
            "ORDER BY MATERIAL_NUMBER, PLANT",
            {**common_binds, "plant": plant_value},
        ),
    }
    stock_sql = (
        "SELECT MATERIAL_NUMBER, BATCH_NUMBER, PLANT, STORAGE_LOCATION, "
        "VALUATED_UNRESTRICTED_STOCK, STOCK_IN_TRANSFER, STOCK_IN_QUALITY_INSPECTION, "
        "RESTRICTED_STOCK, BLOCKED_BATCH_STOCK, BLOCKED_RETURNS_STOCK "
        "FROM SAP.BATCH_STOCKS@DWH_PROD "
        "WHERE MATERIAL_NUMBER IN (:material, :material_padded) AND PLANT = :plant"
    )
    stock_binds = {**common_binds, "plant": plant_value}
    if batch_value:
        stock_sql += " AND BATCH_NUMBER = :batch"
        stock_binds["batch"] = batch_value
    stock_sql += " ORDER BY MATERIAL_NUMBER, BATCH_NUMBER, STORAGE_LOCATION"
    queries["batch_stock"] = (stock_sql, stock_binds)
    errors: list[dict[str, str]] = []
    for key, (sql, binds) in queries.items():
        try:
            rows = _sap_rows(sql, binds, limit=limit, timeout_ms=20000)
            output["evidence"][key] = {
                "status": "ROWS_RETURNED" if rows else "NO_ROWS_IN_FILTERED_SCOPE",
                "rows": rows, "returned": len(rows),
                "truncated_or_limited": len(rows) == limit,
            }
        except Exception as exc:
            errors.append({"source": key, "error_type": type(exc).__name__,
                           "error_message": str(exc)[:300]})
            output["evidence"][key] = {
                "status": "UNVERIFIED_QUERY_ERROR", "rows": [],
                "error_type": type(exc).__name__, "error_message": str(exc)[:300],
            }
    output["query_errors"] = errors
    output["status"] = "VERIFIED_SNAPSHOT" if not errors else "PARTIAL"
    output["interpretation"] = (
        "DWH is supplementary and may be delayed relative to live SAP. Empty rows mean no rows in this exact material/plant/batch scope, not global absence. "
        "Stock categories are returned separately; no netting across stock types or material-document records is performed."
    )
    return output


def material_document_evidence(
    material_no: str,
    plant: str,
    posting_date_from: str,
    posting_date_to: str,
    limit: int = 100,
    after_cursor: dict[str, str] | None = None,
    batch: str | None = None,
) -> dict[str, Any]:
    """Query bounded MATDOC material-document rows only after live field verification.

    An optional exact batch filter narrows the receipt/reversal search while
    preserving the same deterministic keyset cursor and posting-date bounds.
    """
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    start_date = str(posting_date_from or "").strip()
    end_date = str(posting_date_to or "").strip()
    batch_value = str(batch or "").strip()
    if batch_value and not re.fullmatch(r"[0-9A-Za-z_$#.-]{1,40}", batch_value):
        raise ValueError("batch contains unsupported characters")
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
    cursor = after_cursor or None
    if cursor is not None:
        expected_cursor_keys = {"BUDAT", "MBLNR", "MJAHR", "ZEILE", "LINE_ID", "PARENT_ID", "RECORD_TYPE"}
        if set(cursor) != expected_cursor_keys:
            raise ValueError("after_cursor must contain exactly BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID and RECORD_TYPE")
        numeric_widths = {"BUDAT": 8, "MBLNR": 10, "MJAHR": 4, "ZEILE": 4, "LINE_ID": 6, "PARENT_ID": 6}
        if any(not re.fullmatch(rf"\d{{{width}}}", str(cursor[key])) for key, width in numeric_widths.items()):
            raise ValueError("after_cursor numeric fields must use SAP fixed-width keys")
        if not re.fullmatch(r"[A-Z0-9_]{1,30}", str(cursor["RECORD_TYPE"])):
            raise ValueError("after_cursor RECORD_TYPE contains unsupported characters")

    required = ["MANDT", "MATNR", "WERKS", "BUDAT", "MBLNR", "MJAHR", "ZEILE", "LINE_ID", "PARENT_ID", "RECORD_TYPE", "BWART", "SHKZG", "MENGE", "STOCK_QTY", "SJAHR", "SMBLN", "SMBLP", "XSTOR", "CANCELLED", "CANCELLATION_TYPE", "REVERSAL_MOVEMENT", "CHARG", "LGORT", "INSMK", "BESTQ", "SOBKZ", "QINSPST", "EBELN", "EBELP", "AUFNR", "RSNUM", "RSPOS", "MEINS"]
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
    sql = """SELECT MANDT, MATNR, WERKS, LGORT, CHARG, BUDAT,
                    MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE,
                    BWART, SHKZG, MENGE, STOCK_QTY, MEINS, SJAHR, SMBLN, SMBLP,
                    XSTOR, CANCELLED, CANCELLATION_TYPE, REVERSAL_MOVEMENT,
                    INSMK, BESTQ, SOBKZ, QINSPST, EBELN, EBELP, AUFNR, RSNUM, RSPOS
             FROM SAPSR3.MATDOC@S4
             WHERE MANDT = :mandt
               AND MATNR = :matnr
               AND WERKS = :plant
               AND BUDAT >= :date_from
               AND BUDAT <= :date_to
             ORDER BY BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE"""
    binds = {"mandt": "500", "matnr": _sap_material_key(material), "plant": plant_value,
             "date_from": start_date.replace("-", ""), "date_to": end_date.replace("-", "")}
    if batch_value:
        sql = sql.replace(" AND WERKS = :plant", " AND WERKS = :plant AND CHARG = :batch")
        binds["batch"] = batch_value
    if cursor:
        sql = sql.replace(
            " ORDER BY BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE",
            " AND (BUDAT > :after_budat"
            " OR (BUDAT = :after_budat AND MBLNR > :after_mblnr)"
            " OR (BUDAT = :after_budat AND MBLNR = :after_mblnr AND MJAHR > :after_mjahr)"
            " OR (BUDAT = :after_budat AND MBLNR = :after_mblnr AND MJAHR = :after_mjahr AND ZEILE > :after_zeile)"
            " OR (BUDAT = :after_budat AND MBLNR = :after_mblnr AND MJAHR = :after_mjahr AND ZEILE = :after_zeile AND LINE_ID > :after_line_id)"
            " OR (BUDAT = :after_budat AND MBLNR = :after_mblnr AND MJAHR = :after_mjahr AND ZEILE = :after_zeile AND LINE_ID = :after_line_id AND PARENT_ID > :after_parent_id)"
            " OR (BUDAT = :after_budat AND MBLNR = :after_mblnr AND MJAHR = :after_mjahr AND ZEILE = :after_zeile AND LINE_ID = :after_line_id AND PARENT_ID = :after_parent_id AND RECORD_TYPE > :after_record_type))"
            " ORDER BY BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE",
        )
        binds.update({f"after_{key.lower()}": value for key, value in cursor.items()})
    try:
        rows = _sap_rows(sql, binds, limit=limit, timeout_ms=300000)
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
        "plant": plant_value, "batch": batch_value or None,
        "posting_date_from": start_date, "posting_date_to": end_date,
        "rows": rows, "returned": len(rows),
        "limit": limit, "truncated_or_limited": len(rows) == limit,
        "next_cursor": ({"BUDAT": str(rows[-1].get("BUDAT") or ""), "MBLNR": str(rows[-1].get("MBLNR") or ""), "MJAHR": str(rows[-1].get("MJAHR") or ""), "ZEILE": str(rows[-1].get("ZEILE") or ""), "LINE_ID": str(rows[-1].get("LINE_ID") or ""), "PARENT_ID": str(rows[-1].get("PARENT_ID") or ""), "RECORD_TYPE": str(rows[-1].get("RECORD_TYPE") or "")} if len(rows) == limit and rows else None),
        "pagination": "Stable keyset pagination by BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID and RECORD_TYPE; pass next_cursor as after_cursor until a page returns fewer rows than limit.",
        "schema_evidence": {"status": schema_result["status"], "fields": schema_result["fields"]},
        "read_only": True,
        "movement_reconciliation_fields": ["STOCK_QTY", "SJAHR", "SMBLN", "SMBLP", "XSTOR", "CANCELLED", "CANCELLATION_TYPE", "REVERSAL_MOVEMENT", "SHKZG", "BWART", "RECORD_TYPE", "QINSPST"],
        "interpretation": "Returns STOCK_QTY alongside MENGE/SHKZG, reversal/cancellation links, RECORD_TYPE, batch, storage-location and quality-stock fields. SAP documents MDOC_CP as complementary postings used in dynamic stock calculation; do not sum MDOC and MDOC_CP as independent movements without validating local view semantics. This tool does not calculate net eligible stock or certify readiness.",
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


def material_uom_evidence(material_no: str, limit: int = 100, units: list[str] | None = None) -> dict[str, Any]:
    """Read material base UOM and SAP alternative-UOM conversion ratios as raw evidence."""
    material = str(material_no or "").strip()
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    unit_codes = list(dict.fromkeys(str(unit).strip().upper() for unit in (units or []) if str(unit).strip()))
    if len(unit_codes) > 10 or any(not re.fullmatch(r"[A-Z0-9_$#]{1,3}", unit) for unit in unit_codes):
        raise ValueError("units must contain at most 10 valid SAP unit codes")
    required = {
        "MARA": ["MANDT", "MATNR", "MEINS"],
        "MARM": ["MANDT", "MATNR", "MEINH", "UMREZ", "UMREN"],
    }
    schema = verify_sap_reference_schema(objects=["MARA", "MARM"], expected_fields=required, timeout_ms=30000)
    schema_by_object = {item["object"]: item for item in schema.get("results", [])}
    if any(schema_by_object.get(name, {}).get("status") != "VERIFIED_FIELDS" for name in required):
        return {"status": "UNVERIFIED_SCHEMA", "material_no": material, "base_uom": None, "alternative_uoms": [],
                "schema_evidence": {name: {"status": item.get("status"), "missing_expected_fields": item.get("missing_expected_fields")} for name, item in schema_by_object.items()},
                "read_only": True, "interpretation": "MARA/MARM UOM fields are not fully verified; no business-row query was executed."}
    key = _sap_material_key(material)
    try:
        base_rows = _sap_rows("SELECT MANDT, MATNR, MEINS FROM SAPSR3.MARA@S4 WHERE MANDT = :mandt AND MATNR = :matnr ORDER BY MATNR",
                              {"mandt": "500", "matnr": key}, limit=1, timeout_ms=30000)
        alternatives = _sap_rows("SELECT MANDT, MATNR, MEINH, UMREZ, UMREN FROM SAPSR3.MARM@S4 WHERE MANDT = :mandt AND MATNR = :matnr ORDER BY MEINH",
                                 {"mandt": "500", "matnr": key}, limit=limit, timeout_ms=30000)
    except Exception as exc:
        return {"status": "UNVERIFIED_QUERY_ERROR", "material_no": material, "base_uom": None, "alternative_uoms": [],
                "error_type": type(exc).__name__, "error_message": str(exc)[:500], "read_only": True}
    global_units: list[dict[str, Any]] = []
    global_unit_status = "NOT_REQUESTED"
    global_unit_error = None
    if unit_codes:
        unit_fields = ["MSEHI", "DIMID", "EXP10", "ZAEHL", "NENNR", "ANDEC"]
        unit_schema = verify_sap_reference_schema(objects=["T006"], expected_fields={"T006": unit_fields}, timeout_ms=30000)
        unit_schema_result = unit_schema["results"][0]
        if unit_schema_result.get("status") != "VERIFIED_FIELDS":
            global_unit_status = "UNVERIFIED_SCHEMA"
        else:
            unit_binds: dict[str, Any] = {}
            placeholders = []
            for index, code in enumerate(unit_codes):
                bind_name = f"unit_{index}"
                placeholders.append(f":{bind_name}")
                unit_binds[bind_name] = code
            mandt_clause = "MANDT = :mandt AND " if "MANDT" in unit_schema_result.get("fields", []) else ""
            if mandt_clause:
                unit_binds["mandt"] = "500"
            unit_sql = "SELECT MSEHI, DIMID, EXP10, ZAEHL, NENNR, ANDEC FROM SAPSR3.T006@S4 WHERE " + mandt_clause + "MSEHI IN (" + ", ".join(placeholders) + ") ORDER BY MSEHI"
            try:
                global_units = _sap_rows(unit_sql, unit_binds, limit=len(unit_codes), timeout_ms=30000)
                returned_codes = {str(row.get("MSEHI") or "").strip().upper() for row in global_units}
                global_unit_status = "VERIFIED_ROWS" if returned_codes == set(unit_codes) else "PARTIAL_OR_NOT_FOUND_IN_SCOPE"
            except Exception as exc:
                global_unit_status = "UNVERIFIED_QUERY_ERROR"
                global_unit_error = {"type": type(exc).__name__, "message": str(exc)[:500]}
    return {"status": "VERIFIED_ROWS" if base_rows else "NOT_FOUND_IN_SCOPE", "material_no": material,
            "base_material": base_rows[0] if base_rows else None, "base_uom": base_rows[0].get("MEINS") if base_rows else None,
            "alternative_uoms": alternatives, "alternative_uoms_limited": len(alternatives) == limit,
            "global_unit_codes_requested": unit_codes, "global_unit_status": global_unit_status,
            "global_unit_definitions": global_units, "global_unit_error": global_unit_error,
            "schema_evidence": {name: {"status": item.get("status"), "missing_expected_fields": item.get("missing_expected_fields")} for name, item in schema_by_object.items()},
            "read_only": True, "interpretation": "Returns raw SAP base and material-specific alternative-UOM ratios plus optional global T006 unit definitions. Do not infer conversion direction from field names alone; validate SAP unit semantics before arithmetic and never derive readiness from UOM evidence alone."}




def component_production_order_evidence(
    material_nos: list[str], plant: str, page_size: int = 50, page_offset: int = 0
) -> dict[str, Any]:
    """Find SAP production-order item candidates for exact component materials.

    Reads AFPO/AFKO/AUFK through the unified read-only gateway. Results are
    paginated after joins with a stable row-number ordering. Raw order phase and
    deletion fields are returned without asserting release/availability status.
    """
    from decimal import Decimal, InvalidOperation

    if not isinstance(material_nos, list) or not material_nos or len(material_nos) > 20:
        raise ValueError("material_nos must contain 1..20 material numbers")
    plant_value = str(plant or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= 100:
        raise ValueError("page_size must be between 1 and 100")
    if isinstance(page_offset, bool) or not isinstance(page_offset, int) or page_offset < 0:
        raise ValueError("page_offset must be a non-negative integer")
    materials = sorted({_sap_material_key(str(m or "").strip()) for m in material_nos if str(m or "").strip()})
    if not materials:
        raise ValueError("material_nos must contain at least one non-empty material number")
    expected = {
        "AFPO": ["MANDT", "AUFNR", "POSNR", "MATNR", "DWERK", "PWERK", "PSMNG", "WEMNG", "MEINS", "XLOEK", "KDAUF", "KDPOS", "SOBKZ"],
        "AFKO": ["MANDT", "AUFNR", "GSTRP", "GLTRP", "GSTRS", "GLTRS", "GAMNG", "GMEIN", "FTRMI"],
        "AUFK": ["MANDT", "AUFNR", "AUART", "AUTYP", "OBJNR", "WERKS", "LOEKZ", "PHAS0", "PHAS1", "PHAS2", "PHAS3", "KDAUF", "KDPOS", "PSPEL"],
    }
    schema = verify_sap_reference_schema(objects=list(expected), expected_fields=expected, timeout_ms=30000)
    schema_rows = {str(r.get("object")): r for r in schema.get("results", [])}
    if any(schema_rows.get(obj, {}).get("status") != "VERIFIED_FIELDS" for obj in expected):
        return {"status": "UNVERIFIED_SCHEMA", "plant": plant_value, "materials": materials,
                "schema_evidence": list(schema_rows.values()), "rows": [], "read_only": True}
    material_binds = {f"mat{i}": material for i, material in enumerate(materials)}
    in_clause = ",".join(f":mat{i}" for i in range(len(materials)))
    sql = (
        "WITH candidate AS ("
        " SELECT AFPO.MANDT,AFPO.AUFNR,AFPO.POSNR,AFPO.MATNR,AFPO.DWERK,AFPO.PWERK,"
        " AFPO.PSMNG,AFPO.WEMNG,AFPO.MEINS,AFPO.XLOEK,AFPO.KDAUF AS AFPO_KDAUF,AFPO.KDPOS AS AFPO_KDPOS,AFPO.SOBKZ,AFKO.GSTRP,AFKO.GLTRP,AFKO.GSTRS,"
        " AFKO.GLTRS,AFKO.GAMNG,AFKO.GMEIN,AFKO.FTRMI,AUFK.AUART,AUFK.AUTYP,AUFK.OBJNR,AUFK.WERKS,"
        " AUFK.LOEKZ,AUFK.AUFK_STATUS,AUFK.PHAS0,AUFK.PHAS1,AUFK.PHAS2,AUFK.PHAS3,AUFK.KDAUF AS AUFK_KDAUF,AUFK.KDPOS AS AUFK_KDPOS,AUFK.PSPEL,"
        " ROW_NUMBER() OVER (ORDER BY AFKO.GSTRP DESC NULLS LAST,AFPO.MATNR,AFPO.AUFNR,AFPO.POSNR) AS RN"
        " FROM SAPSR3.AFPO@S4 AFPO"
        " JOIN SAPSR3.AFKO@S4 AFKO ON AFKO.MANDT=AFPO.MANDT AND AFKO.AUFNR=AFPO.AUFNR"
        " JOIN SAPSR3.AUFK@S4 AUFK ON AUFK.MANDT=AFPO.MANDT AND AUFK.AUFNR=AFPO.AUFNR"
        f" WHERE AFPO.MANDT=:mandt AND AFPO.MATNR IN ({in_clause})"
        " AND (AFPO.DWERK=:plant OR AFPO.PWERK=:plant OR AUFK.WERKS=:plant)"
        ") SELECT * FROM candidate WHERE RN > :page_offset AND RN <= :page_end ORDER BY RN"
    )
    binds = {"mandt": "500", "plant": plant_value, "page_offset": page_offset,
             "page_end": page_offset + page_size + 1, **material_binds}
    try:
        fetched = _sap_rows(sql, binds, limit=page_size + 1, timeout_ms=30000)
    except Exception as exc:
        return {"status": "UNVERIFIED_QUERY_ERROR", "plant": plant_value, "materials": materials,
                "rows": [], "error_type": type(exc).__name__, "error_message": str(exc)[:500],
                "schema_evidence": {k: v.get("status") for k, v in schema_rows.items()}, "read_only": True}
    has_more = len(fetched) > page_size
    rows = fetched[:page_size]
    for row in rows:
        try:
            planned = Decimal(str(row.get("PSMNG") or "0"))
            delivered = Decimal(str(row.get("WEMNG") or "0"))
            row["REMAINING_QTY_CALCULATED"] = str(planned - delivered)
        except (InvalidOperation, ValueError):
            row["REMAINING_QTY_CALCULATED"] = None
    return {
        "status": "VERIFIED_ROWS" if rows else "NO_ROWS_IN_EXACT_SCOPE",
        "source": ["SAPSR3.AFPO@S4", "SAPSR3.AFKO@S4", "SAPSR3.AUFK@S4"],
        "plant": plant_value, "materials": materials, "rows": rows,
        "returned": len(rows), "page_size": page_size, "page_offset": page_offset,
        "has_more": has_more, "next_page_offset": page_offset + len(rows) if has_more else None,
        "pagination_order": "AFKO.GSTRP DESC NULLS LAST, AFPO.MATNR, AFPO.AUFNR, AFPO.POSNR",
        "schema_status": "VERIFIED_FIELDS",
        "read_only": True,
        "interpretation": "Production-order item candidates for these exact materials/plant fields. Remaining quantity is PSMNG-WEMNG in AFPO.MEINS. PHAS0-3, AUFK_STATUS and deletion flags are raw only; this tool does not assert order release, final confirmation, supply allocation to a different order, or material readiness.",
    }


def material_plant_stock_evidence(material_nos: list[str], plant: str, limit: int = 20) -> dict[str, Any]:
    """Read exact MARC plant-level stock-in-transfer and planning fields per material."""
    if not isinstance(material_nos, list) or not material_nos or len(material_nos) > 20:
        raise ValueError("material_nos must contain 1..20 material numbers")
    plant_value = str(plant or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    materials = sorted({_sap_material_key(str(m or "").strip()) for m in material_nos if str(m or "").strip()})
    if not materials:
        raise ValueError("material_nos must contain at least one non-empty material number")
    expected = ["MANDT", "MATNR", "WERKS", "TRAME", "UMLMC", "DISMM", "BESKZ", "SOBSL", "XCHPF"]
    schema = verify_sap_reference_schema(objects=["MARC"], expected_fields={"MARC": expected}, timeout_ms=30000)
    schema_rows = schema.get("results", [])
    if not schema_rows or schema_rows[0].get("status") != "VERIFIED_FIELDS":
        return {"status": "UNVERIFIED_SCHEMA", "plant": plant_value, "materials": materials, "schema_evidence": schema_rows, "results": [], "read_only": True}
    results = []
    errors = []
    for material in materials:
        try:
            rows = _sap_rows(
                "SELECT MANDT,MATNR,WERKS,TRAME,UMLMC,DISMM,BESKZ,SOBSL,XCHPF "
                "FROM SAPSR3.MARC@S4 WHERE MANDT=:mandt AND MATNR=:matnr AND WERKS=:plant ORDER BY MATNR,WERKS",
                {"mandt": "500", "matnr": material, "plant": plant_value}, limit=limit, timeout_ms=20000)
            results.append({"material_no": material, "status": "VERIFIED_ROWS" if rows else "NO_ROWS_IN_EXACT_SCOPE", "rows": rows, "returned": len(rows), "truncated_or_limited": len(rows) >= limit})
        except Exception as exc:
            errors.append({"material_no": material, "error_type": type(exc).__name__, "message": str(exc)[:250]})
            results.append({"material_no": material, "status": "UNVERIFIED_QUERY_ERROR", "rows": [], "error_type": type(exc).__name__, "message": str(exc)[:250]})
    complete = not errors and all(not r.get("truncated_or_limited") for r in results)
    return {"status": "VERIFIED_ROWS" if complete and all(r["status"] == "VERIFIED_ROWS" for r in results) else ("VERIFIED_SCOPE_WITH_EMPTY_MATERIALS" if complete else "PARTIAL"), "source": "SAPSR3.MARC@S4", "plant": plant_value, "results": results, "query_errors": errors, "schema_status": schema_rows[0].get("status"), "read_only": True, "interpretation": "Raw MARC plant-level fields only. TRAME/UMLMC and planning flags must be interpreted alongside MARD/MCHB and exact MATDOC history; no netting or readiness verdict is performed."}



def material_special_stock_evidence(material_nos: list[str], plant: str, limit: int = 20) -> dict[str, Any]:
    """Read bounded customer/vendor special-stock categories for exact materials and plant."""
    if not isinstance(material_nos, list) or not material_nos or len(material_nos) > 20:
        raise ValueError("material_nos must contain 1..20 material numbers")
    plant_value = str(plant or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    materials = sorted({_sap_material_key(str(m or "").strip()) for m in material_nos if str(m or "").strip()})
    if not materials:
        raise ValueError("material_nos must contain at least one non-empty material number")
    expected = {
        "MSKU": ["MANDT", "MATNR", "WERKS", "KUNNR", "CHARG", "KULAB", "KUINS", "KUSPR"],
        "MSLB": ["MANDT", "MATNR", "WERKS", "LIFNR", "CHARG", "LBLAB", "LBINS", "LBSPR"],
    }
    schema = verify_sap_reference_schema(objects=["MSKU", "MSLB"], expected_fields=expected, timeout_ms=30000)
    schema_rows = {str(r.get("object")): r for r in schema.get("results", [])}
    if any(schema_rows.get(obj, {}).get("status") != "VERIFIED_FIELDS" for obj in expected):
        return {"status": "UNVERIFIED_SCHEMA", "plant": plant_value, "materials": materials, "schema_evidence": list(schema_rows.values()), "results": [], "read_only": True}
    results = []
    errors = []
    for material in materials:
        item = {"material_no": material, "customer_special_stock": [], "vendor_special_stock": []}
        for obj, sql, key in [
            ("MSKU", "SELECT MANDT,MATNR,WERKS,KUNNR,CHARG,SOBKZ,KULAB,KUINS,KUSPR FROM SAPSR3.MSKU@S4 WHERE MANDT=:mandt AND MATNR=:matnr AND WERKS=:plant ORDER BY MATNR,WERKS,KUNNR,CHARG", "customer_special_stock"),
            ("MSLB", "SELECT MANDT,MATNR,WERKS,LIFNR,CHARG,SOBKZ,LBLAB,LBINS,LBSPR FROM SAPSR3.MSLB@S4 WHERE MANDT=:mandt AND MATNR=:matnr AND WERKS=:plant ORDER BY MATNR,WERKS,LIFNR,CHARG", "vendor_special_stock"),
        ]:
            try:
                rows = _sap_rows(sql, {"mandt": "500", "matnr": material, "plant": plant_value}, limit=limit, timeout_ms=20000)
                item[key] = rows
                item[key + "_status"] = "ROWS_RETURNED" if rows else "NO_ROWS_IN_EXACT_SCOPE"
                item[key + "_truncated_or_limited"] = len(rows) >= limit
            except Exception as exc:
                errors.append({"material_no": material, "object": obj, "error_type": type(exc).__name__, "message": str(exc)[:250]})
                item[key + "_status"] = "UNVERIFIED_QUERY_ERROR"
                item[key + "_error"] = str(exc)[:250]
        results.append(item)
    complete = not errors and all(not r.get("customer_special_stock_truncated_or_limited") and not r.get("vendor_special_stock_truncated_or_limited") for r in results)
    return {"status": "VERIFIED_SCOPE" if complete else "PARTIAL", "source": ["SAPSR3.MSKU@S4", "SAPSR3.MSLB@S4"], "plant": plant_value, "results": results, "query_errors": errors, "schema_status": "VERIFIED_FIELDS", "read_only": True, "interpretation": "Customer/vendor special stock only; zero rows do not cover sales-order stock, project stock, supplier transit, or every special-stock category. No netting or readiness verdict is performed."}


def material_batch_stock_evidence(material_no: str, plant: str, storage_location: str | None = None,
                                  batch: str | None = None, limit: int = 100) -> dict[str, Any]:
    """Read bounded batch-level stock categories from MCHB without asserting eligibility."""
    material = str(material_no or "").strip()
    plant_value = str(plant or "").strip().upper()
    storage = str(storage_location or "").strip().upper() or None
    batch_value = str(batch or "").strip() or None
    if not material or len(material) > 40:
        raise ValueError("material_no must contain 1..40 characters")
    if not re.fullmatch(r"[A-Z0-9_$#]{1,4}", plant_value):
        raise ValueError("plant must contain 1..4 valid identifier characters")
    if storage and not re.fullmatch(r"[A-Z0-9_$#]{1,4}", storage):
        raise ValueError("storage_location must contain 1..4 valid identifier characters")
    if batch_value and not re.fullmatch(r"[A-Z0-9_$#.-]{1,40}", batch_value):
        raise ValueError("batch contains unsupported characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")
    required = ["MANDT", "MATNR", "WERKS", "LGORT", "CHARG", "CLABS", "CINSM", "CSPEM", "CUMLM", "CEINM", "CRETM"]
    schema = verify_sap_reference_schema(objects=["MCHB"], expected_fields={"MCHB": required}, timeout_ms=30000)
    schema_result = schema["results"][0]
    if schema_result.get("status") != "VERIFIED_FIELDS":
        return {"status": "UNVERIFIED_SCHEMA", "material_no": material, "plant": plant_value, "rows": [],
                "schema_evidence": {"status": schema_result.get("status"), "missing_expected_fields": schema_result.get("missing_expected_fields")},
                "read_only": True}
    predicates = ["MANDT = :mandt", "MATNR = :matnr", "WERKS = :plant"]
    binds: dict[str, Any] = {"mandt": "500", "matnr": _sap_material_key(material), "plant": plant_value}
    if storage:
        predicates.append("LGORT = :storage_location")
        binds["storage_location"] = storage
    if batch_value:
        predicates.append("CHARG = :batch")
        binds["batch"] = batch_value
    sql = "SELECT MANDT, MATNR, WERKS, LGORT, CHARG, CLABS, CINSM, CSPEM, CUMLM, CEINM, CRETM FROM SAPSR3.MCHB@S4 WHERE " + " AND ".join(predicates) + " ORDER BY LGORT, CHARG"
    try:
        rows = _sap_rows(sql, binds, limit=limit, timeout_ms=30000)
    except Exception as exc:
        return {"status": "UNVERIFIED_QUERY_ERROR", "material_no": material, "plant": plant_value, "rows": [],
                "error_type": type(exc).__name__, "error_message": str(exc)[:500], "read_only": True}
    return {"status": "VERIFIED_ROWS" if rows else "NOT_FOUND_IN_SCOPE", "material_no": material,
            "plant": plant_value, "storage_location": storage, "batch": batch_value, "rows": rows,
            "returned": len(rows), "limit": limit, "truncated_or_limited": len(rows) == limit,
            "read_only": True, "interpretation": "Raw batch stock categories only. Quality status, unrestricted-stock semantics, shelf-life, batch restrictions, and date-specific supply coverage remain separate gates."}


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

    predicates = ["MANDT = :mandt", "MATNR = :matnr", "WERKS = :plant"]
    binds: dict[str, Any] = {"mandt": "500", "matnr": _sap_material_key(material), "plant": plant_value}
    if storage is not None:
        predicates.append("LGORT = :storage_location")
        binds["storage_location"] = storage
    sql = (
        "SELECT MANDT, MATNR, WERKS, LGORT, LABST, INSME, SPEME, UMLME, EINME, RETME "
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
    Procurement lookup keys are derived only from raw RESB.MATNR. Display-only
    COMP_PART_NO values are retained for presentation and never used as keys.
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
    material_origins: dict[str, list[dict[str, str | None]]] = {}
    unresolved_material_key_rows: list[dict[str, Any]] = []
    for row in demand_rows:
        raw_matnr = str(row.get("MATNR") or "").strip()
        display_material = str(row.get("COMP_PART_NO") or "").strip()
        if not raw_matnr:
            unresolved_material_key_rows.append({
                "aufnr": row.get("AUFNR"),
                "reservation": row.get("RSNUM"),
                "reservation_item": row.get("RSPOS"),
                "component_material": display_material or None,
                "status": "UNVERIFIED_MISSING_RAW_MATNR",
            })
            continue
        sap_key = _sap_matnr_lookup(raw_matnr)
        if not sap_key:
            unresolved_material_key_rows.append({
                "aufnr": row.get("AUFNR"),
                "reservation": row.get("RSNUM"),
                "reservation_item": row.get("RSPOS"),
                "component_material": display_material or None,
                "status": "UNVERIFIED_INVALID_RAW_MATNR",
            })
            continue
        origins = material_origins.setdefault(sap_key, [])
        origin = {
            "sap_matnr": raw_matnr,
            "component_material_code_original": display_material or None,
        }
        if origin not in origins:
            origins.append(origin)
    for origins in material_origins.values():
        origins.sort(key=lambda item: (item["sap_matnr"] or "", item["component_material_code_original"] or ""))
    # Do not impose a global material-key ceiling: query every normalized key in
    # bounded batches. Each request stays within the shared 500-row safety cap.
    selected_keys = sorted(material_origins)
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
                origins = material_origins.get(sap_key, [])
                row["component_material_codes_original"] = sorted({
                    item["component_material_code_original"]
                    for item in origins
                    if item["component_material_code_original"]
                })
                row["sap_matnr"] = sap_key or None
                row["sap_matnr_lookup"] = sap_key or None
                row["material_key_normalized"] = sap_key  # backward-compatible alias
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
        original = str(row.get("COMP_PART_NO") or "").strip()
        raw_matnr = str(row.get("MATNR") or "").strip()
        reconciliation.append({
            "component_material": original or None,
            "sap_matnr": raw_matnr or None,
            "sap_matnr_lookup": _sap_matnr_lookup(raw_matnr) if raw_matnr else None,
            "raw_material_key_status": "VERIFIED_RAW_KEY" if raw_matnr else "UNVERIFIED_MISSING_RAW_MATNR",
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
            "materials_searched": len(selected_keys), "normalized_keys_searched": len(selected_keys),
            "truncated_material_count": 0,
            "raw_material_key_complete": bool(demand_rows) and not unresolved_material_key_rows,
            "unresolved_material_key_rows": unresolved_material_key_rows,
            "material_key_mapping": [
                {
                    "component_material_code_original": item["component_material_code_original"],
                    "sap_matnr": item["sap_matnr"],
                    "sap_matnr_lookup": sap_key,
                    "sap_matnr_normalized": sap_key,
                }
                for sap_key, origins in sorted(material_origins.items())
                for item in origins
            ],
            "batch_count": procurement_batches,
            "batch_size": 100,
            "coverage_complete": bool(
                selected_keys
                and resolved_plant
                and not unresolved_material_key_rows
                and not procurement_truncated
                and not procurement_errors
                and procurement_status == "QUERIED_ALL_KEY_BATCHES"
            ),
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
                "total_component_materials": len(selected_keys),
                "normalized_keys": len(selected_keys),
                "raw_sap_matnr_values": sum(len(origins) for origins in material_origins.values()),
                "unresolved_raw_key_rows": len(unresolved_material_key_rows),
                "all_keys_considered": bool(demand_rows) and not unresolved_material_key_rows,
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
