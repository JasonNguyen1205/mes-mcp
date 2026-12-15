from __future__ import annotations

import base64
import datetime
import importlib.util
import json
import logging
import os
import re
import smtplib
import time
import urllib.error
import urllib.request
from email.message import EmailMessage
from functools import lru_cache
from pathlib import Path
from typing import Any
import threading

from ..query_timeout import validate_query_timeout_ms
from ..ict.parser import (
    analyze_ict_failure,
    build_ict_program_catalog,
    build_ict_unit_attempt_report,
    parse_ict_result_data,
)

from mes_mcp.connectors.result_cache import _get_cache
from mes_mcp.guardrails import label_result_status, validate_read_only_sql

_IDENTIFIER = re.compile(r"^[A-Z][A-Z0-9_$#]{0,127}$")
_ALLOWED_SCHEMAS = {"TRACE", "LINECONTROL", "SAPSR3"}
_ALLOWED_TABLES = {
    "TRACE": {
        "DATA_ICT", "DATA_AOI", "DATA_AOI_REWORK", "DATA_BURN_STATION",
        "MATERIAL_TRANSFER", "MATERIAL_TRANSFER_BB", "SHOP_ORDER_HISTORY",
        "LINKED_ORDER_NO", "LINK_ORDER_PCB", "LINK_BARCODE_HOUSING",
        "LINK_BARCODE_PANEL", "MES_INTERNAL_UID", "GSID_SERIAL_ID", "HUID_SERIAL",
        "MV_PP_ORDER", "MASTER_PRODUCTION_SCHEDULE", "V_PRODUCTION_PLAN", "ROUTING", "ROUTING_STATION",
        "SI_STATION", "STATION", "DATA_REWORK",
    },
    "LINECONTROL": {
        "LINE_COMMENTS", "LINE_EVENTS", "LINE_LAST_STATE", "LINE_STATE",
        "MV_PRD_LAYOUT_STATUS", "PROD_LINE_LAYOUT", "PROD_LINE_LAYOUT_BACKUP",
        "PROD_LINE_LAYOUT_HISTORY", "PROD_WORK_INSTRUCTION", "SKILL_EVENTS",
        "SKILL_LAYOUT", "SKILL_LIST", "SKILL_MATRIX", "V_FG_LINE_OUTPUT",
        "V_LAST_STATE", "V_LAST_STATE_OLD", "V_LINE_EVENTS",
        "V_LINE_EVENTS_DETAIL", "V_LINE_OUTPUT", "V_LINE_OUTPUT_TEST",
        "V_LINE_STATE", "V_OFFLINE_LINES", "V_PRD_LAYOUT_STATUS",
        "V_PRODUCTION_PLAN", "V_PROD_LAYOUT_DETAILS", "V_SHOP_ORDERS",
        "V_SKILL_LIST_NAMES", "V_TIMELINE", "V_TIMELINE_BY_LINE",
    },
    "SAPSR3": set(),
}


class OraclePoolConfig:
    """Bounded configuration for the Oracle thin pool."""

    def __init__(
        self,
        db_user: str,
        db_password: str,
        db_host: str,
        db_port: int,
        db_service: str,
        min_connections: int,
        max_connections: int,
        wait_timeout_ms: int,
    ) -> None:
        self.db_user = db_user
        self._password = db_password
        self.db_host = db_host
        self.db_port = db_port
        self.db_service = db_service
        self.min_connections = min_connections
        self.max_connections = max_connections
        self.wait_timeout_ms = wait_timeout_ms

    @property
    def dsn(self) -> str:
        return f"{self.db_host}:{self.db_port}/{self.db_service}"

    def __repr__(self) -> str:
        return (
            f"OraclePoolConfig(user={self.db_user!r}, "
            f"password=*****, dsn={self.dsn!r}, "
            f"min={self.min_connections}, max={self.max_connections}, "
            f"wait_timeout_ms={self.wait_timeout_ms})"
        )

    @classmethod
    def from_environment(cls) -> "OraclePoolConfig":
        required = ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_SERVICE")
        missing = [k for k in required if not os.getenv(k)]
        if missing:
            raise RuntimeError(f"Oracle configuration missing: {', '.join(missing)}")

        port_str = os.getenv("DB_PORT", "1521")
        port = int(port_str)
        min_c = int(os.getenv("ORACLE_POOL_MIN", "1"))
        max_c = int(os.getenv("ORACLE_POOL_MAX", "4"))
        wait_ms = int(os.getenv("ORACLE_POOL_WAIT_TIMEOUT_MS", "5000"))

        if min_c > max_c:
            raise RuntimeError(
                f"ORACLE_POOL_MIN ({min_c}) exceeds ORACLE_POOL_MAX ({max_c})"
            )

        return cls(
            db_user=os.environ["DB_USER"],
            db_password=os.environ["DB_PASSWORD"],
            db_host=os.environ["DB_HOST"],
            db_port=port,
            db_service=os.environ["DB_SERVICE"],
            min_connections=min_c,
            max_connections=max_c,
            wait_timeout_ms=wait_ms,
        )


def _pool():
    try:
        import oracledb
    except ImportError as exc:
        raise RuntimeError("Install the declared dependency: oracledb") from exc
    config = OraclePoolConfig.from_environment()
    if config.min_connections < 0 or config.max_connections < 1:
        raise RuntimeError("Oracle pool bounds must satisfy min >= 0 and max >= 1")
    if config.wait_timeout_ms < 1:
        raise RuntimeError("ORACLE_POOL_WAIT_TIMEOUT_MS must be positive")
    return oracledb.create_pool(
        user=config.db_user,
        password=config._password,
        dsn=config.dsn,
        min=config.min_connections,
        max=config.max_connections,
        increment=1,
        timeout=30,
        getmode=oracledb.POOL_GETMODE_TIMEDWAIT,
        wait_timeout=config.wait_timeout_ms,
    )


@lru_cache(maxsize=1)
def get_pool():
    return _pool()


_POOL_METRICS_LOCAL = threading.local()


def _pool_metrics(pool: Any) -> dict[str, Any]:
    """Return non-sensitive Oracle pool capacity and utilization metadata."""
    try:
        opened = int(pool.opened)
        busy = int(pool.busy)
        maximum = int(pool.max)
        minimum = int(pool.min)
        wait_timeout = int(pool.wait_timeout)
        mode_value = pool.getmode
        try:
            import oracledb as oracle_driver

            timedwait_mode = oracle_driver.POOL_GETMODE_TIMEDWAIT
        except ImportError:
            timedwait_mode = object()
        getmode = "TIMEDWAIT" if mode_value == timedwait_mode else str(mode_value)
    except (AttributeError, TypeError, ValueError):
        return {"state": "unavailable"}
    return {
        "state": "available",
        "sample_phase": "after_acquire",
        "opened": opened,
        "busy": busy,
        "idle": max(0, opened - busy),
        "minimum": minimum,
        "maximum": maximum,
        "capacity_remaining": max(0, maximum - opened),
        "getmode": getmode,
        "wait_timeout_ms": wait_timeout,
    }


def oracle_pool_metrics() -> dict[str, Any]:
    """Return the pool snapshot captured immediately after the current query acquired a connection."""
    captured = getattr(_POOL_METRICS_LOCAL, "last", None)
    if isinstance(captured, dict):
        return dict(captured)
    if get_pool.cache_info().currsize == 0:
        return {"state": "not_initialized"}
    return _pool_metrics(get_pool())


def _json_value(value: Any) -> Any:
    """Convert Oracle LOBs safely; decode BLOB JSON without dumping arbitrary binary."""
    if hasattr(value, "read"):
        try:
            size = int(value.size())
        except Exception:
            size = None
        raw = value.read(1, 1_048_576)
        if isinstance(raw, bytes):
            if size is not None and size > 1_048_576:
                return {
                    "_blob": {"size_bytes": size, "json_valid": False,
                              "reason": "exceeds_json_parse_limit"},
                }
            try:
                decoded = raw.decode("utf-8")
            except UnicodeDecodeError:
                return {"_blob": {"size_bytes": size or len(raw),
                                  "json_valid": False, "reason": "not_utf8"}}
            try:
                return json.loads(decoded)
            except (json.JSONDecodeError, ValueError):
                return {"_blob": {"size_bytes": size or len(raw),
                                  "json_valid": False, "reason": "invalid_json"}}
        # CLOB: retain ordinary text; parse only if it is JSON.
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, ValueError):
                return raw
        return raw
    if isinstance(value, bytes):
        try:
            decoded = value.decode("utf-8")
            return json.loads(decoded)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return {"_blob": {"size_bytes": len(value), "json_valid": False,
                              "reason": "invalid_utf8_or_json"}}
    return value


def _is_unusable_connection_error(exc: BaseException) -> bool:
    """Identify driver errors that mean a pooled connection is no longer usable."""
    full_code = getattr(exc, "full_code", None)
    if full_code in {"DPY-1001", "DPY-4011"}:
        return True
    message = str(exc)
    return any(code in message for code in ("DPY-1001", "DPY-4011"))


def _rows(sql: str, binds: dict[str, Any] | None = None, limit: int = 200, timeout_ms: int = 30_000) -> list[dict[str, Any]]:
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    pool = get_pool()
    acquire_started = time.perf_counter()
    with pool.acquire() as conn:
        metrics = _pool_metrics(pool)
        metrics["acquire_latency_ms"] = round((time.perf_counter() - acquire_started) * 1000, 3)
        _POOL_METRICS_LOCAL.last = metrics
        try:
            conn.call_timeout = timeout_ms
            with conn.cursor() as cur:
                cur.arraysize = min(limit, 200)
                cur.execute(sql, binds or {})
                names = [d[0] for d in cur.description or []]
                return [
                    {key: _json_value(value) for key, value in zip(names, row)}
                    for row in cur.fetchmany(limit)
                ]
        except Exception as exc:
            if _is_unusable_connection_error(exc):
                try:
                    pool.drop(conn)
                except Exception as drop_exc:
                    logging.getLogger(__name__).warning(
                        "Failed to discard unusable Oracle connection (%s)",
                        type(drop_exc).__name__,
                    )
            raise

def _schema(owner: str) -> str:
    value = owner.upper()
    if value not in _ALLOWED_SCHEMAS:
        raise ValueError("Schema is not allowlisted")
    return value


def _table(owner: str, table_name: str) -> str:
    schema = _schema(owner)
    table = table_name.upper()
    if not _IDENTIFIER.fullmatch(table):
        raise ValueError("Invalid Oracle object identifier")
    if schema == "SAPSR3":
        from .sap_oracle import SAP_METADATA_OBJECTS
        if table not in SAP_METADATA_OBJECTS:
            raise ValueError("SAPSR3 object is not in the approved metadata-discovery set")
    # Admin rule: any valid local TRACE/LINECONTROL identifier is permitted.
    return table


def _shop_order_identity(order_no: str, part_no: str) -> tuple[list[dict], str, str | None]:
    """Resolve production-order identity from MV_PP_ORDER and its MES part mapping.

    V_PRODUCTION_PLAN is intentionally excluded from order discovery/identity:
    it contains the released-order planning/routing population only.
    SHOP_ORDER_HISTORY supplies the MES PART_NO relationship; MV_PP_ORDER
    confirms that the normalized AUFNR exists in the production-order master.
    """
    raw_order_no = str(order_no or "").strip()
    if not raw_order_no.isdigit() or len(raw_order_no) > 12:
        raise ValueError("order_no must be a numeric MES ORDER_NO/SAP AUFNR of at most 12 digits")
    normalized_order_no = raw_order_no.lstrip("0") or "0"
    aufnr = normalized_order_no.zfill(12)
    binds = {"aufnr": aufnr, "part_no": part_no}
    rows = _rows(
        """SELECT h.contract, h.order_no, h.part_no, h.release_no, h.sequence_no,
                  h.ifs_version, h.revised_qty_due AS mes_revised_qty_due,
                  h.confirm, h.lot_batch,
                  m.aufnr, m.objnr, m.auart, m.erdat, m.dispo, m.fevor,
                  m.gamng, m.gmein, m.zz_ba_st, m.gstrp, m.gltrp,
                  m.gstrs, m.gltrs, m.aufpl,
                  'TRACE.MV_PP_ORDER' AS production_order_source,
                  'TRACE.SHOP_ORDER_HISTORY' AS part_mapping_source
             FROM TRACE.MV_PP_ORDER m
             JOIN TRACE.SHOP_ORDER_HISTORY h
               ON m.aufnr = LPAD(
                    NVL(NULLIF(LTRIM(h.order_no, '0'), ''), '0'), 12, '0'
                  )
            WHERE m.aufnr = :aufnr
              AND h.part_no = :part_no
            ORDER BY h.ifs_version DESC NULLS LAST,
                     h.contract, h.release_no, h.sequence_no""",
        binds,
        21,
    )
    if rows:
        return rows, "TRACE.MV_PP_ORDER + TRACE.SHOP_ORDER_HISTORY", None
    return (
        [],
        "TRACE.MV_PP_ORDER",
        "no_matching_production_order_and_mes_part_mapping",
    )


def _shop_order_identity_diagnostics(
    order_no: str, part_no: str,
) -> dict[str, Any]:
    """Explain a failed canonical SO join without promoting alternate sources."""
    raw_order_no = str(order_no or "").strip()
    if not raw_order_no.isdigit() or len(raw_order_no) > 12:
        raise ValueError("order_no must be a numeric MES ORDER_NO/SAP AUFNR of at most 12 digits")
    normalized = raw_order_no.lstrip("0") or "0"
    aufnr = normalized.zfill(12)
    diagnostics: dict[str, Any] = {
        "canonical_rule": "MV_PP_ORDER master row AND exact SHOP_ORDER_HISTORY PART_NO mapping are both required",
        "master_order": {"source": "TRACE.MV_PP_ORDER", "status": "error", "row_count": 0, "rows": []},
        "shop_order_history": {"source": "TRACE.SHOP_ORDER_HISTORY", "status": "error", "row_count": 0, "rows": []},
        "canonical_identity_verified": False,
        "fallback_permitted": False,
    }
    try:
        master_rows = _rows(
            """SELECT aufnr, objnr, auart, erdat, dispo, fevor, gamng, gmein,
                      gstrp, gltrp, gstrs, gltrs, aufpl
                 FROM TRACE.MV_PP_ORDER
                WHERE aufnr = :aufnr
                FETCH NEXT 20 ROWS ONLY""",
            {"aufnr": aufnr}, 20, 30_000,
        )
        diagnostics["master_order"] = {
            "source": "TRACE.MV_PP_ORDER",
            "status": "found" if master_rows else "not_found_in_scope",
            "row_count": len(master_rows),
            "rows": master_rows,
        }
    except Exception as exc:
        diagnostics["master_order"].update({"error": type(exc).__name__})
    try:
        history_rows = _rows(
            """SELECT contract, order_no, part_no, release_no, sequence_no,
                      ifs_version, revised_qty_due, confirm, lot_batch
                 FROM TRACE.SHOP_ORDER_HISTORY
                WHERE NVL(LTRIM(order_no, '0'), '0') = :order_no
                  AND part_no = :part_no
                ORDER BY ifs_version DESC NULLS LAST, contract, release_no, sequence_no
                FETCH NEXT 20 ROWS ONLY""",
            {"order_no": normalized, "part_no": part_no}, 20, 30_000,
        )
        diagnostics["shop_order_history"] = {
            "source": "TRACE.SHOP_ORDER_HISTORY",
            "status": "found" if history_rows else "not_found_in_scope",
            "row_count": len(history_rows),
            "rows": history_rows,
        }
    except Exception as exc:
        diagnostics["shop_order_history"].update({"error": type(exc).__name__})

    master_found = diagnostics["master_order"]["status"] == "found"
    mapping_found = diagnostics["shop_order_history"]["status"] == "found"
    diagnostics["canonical_identity_verified"] = master_found and mapping_found
    if master_found and mapping_found:
        diagnostics["resolution"] = "canonical_sources_present; inspect join normalization if the canonical join still returns no row"
    elif not master_found and mapping_found:
        diagnostics["resolution"] = "MV_PP_ORDER_MASTER_ROW_MISSING; exact MES order/part mapping exists but canonical identity remains unresolved"
    elif master_found and not mapping_found:
        diagnostics["resolution"] = "SHOP_ORDER_HISTORY_PART_MAPPING_MISSING; production-order master exists but exact MES part mapping is absent"
    else:
        diagnostics["resolution"] = "NO_CANONICAL_SOURCE_ROWS_FOUND_IN_EXAMINED_SCOPE"
    return diagnostics

def schema_objects(owner: str | None = None) -> dict[str, Any]:
    if owner:
        owners = [_schema(owner)]
    else:
        owners = ["TRACE", "LINECONTROL"]
    result: dict[str, Any] = {"local": [], "remote": [], "errors": []}
    for schema in owners:
        try:
            result["local"].extend(_rows(
                """SELECT owner, object_name, object_type
                   FROM all_objects
                   WHERE owner = :owner
                     AND object_type IN ('TABLE','VIEW','MATERIALIZED VIEW','SYNONYM')
                     AND object_name NOT LIKE 'APEX%'
                     AND object_name NOT LIKE 'WWV!_%' ESCAPE '!'
                     AND object_name NOT LIKE 'FLOWS!_%' ESCAPE '!'
                   ORDER BY object_name""",
                {"owner": schema}, 1000,
            ))
        except Exception as exc:
            result["errors"].append({"target": schema, "error": type(exc).__name__})
    try:
        result["remote"] = _rows(
            """SELECT owner, object_name, object_type
               FROM all_objects@S4
               WHERE owner = :owner
                 AND object_type IN ('TABLE','VIEW','MATERIALIZED VIEW','SYNONYM')
                 AND object_name NOT LIKE 'APEX%'
                 AND object_name NOT LIKE 'WWV!_%' ESCAPE '!'
                 AND object_name NOT LIKE 'FLOWS!_%' ESCAPE '!'
               ORDER BY object_name""",
            {"owner": "SAPSR3"}, 1000, timeout_ms=5_000,
        )
        result["db_link"] = "S4 reachable"
    except Exception as exc:
        result["db_link"] = "unverified or unavailable"
        result["errors"].append({"target": "SAPSR3@S4", "error": type(exc).__name__})
    return result


def columns(table_name: str, owner: str = "TRACE", remote: bool = False) -> list[dict[str, Any]]:
    schema = _schema(owner)
    try:
        table = _table(schema, table_name)
    except ValueError:
        candidate = table_name.upper()
        if schema not in {"TRACE", "LINECONTROL"} or not _IDENTIFIER.fullmatch(candidate):
            raise
        exists = _rows(
            """SELECT 1 AS PRESENT FROM all_objects
               WHERE owner = :owner AND object_name = :table_name
                 AND object_type IN ('TABLE','VIEW','MATERIALIZED VIEW')
               AND ROWNUM = 1""",
            {"owner": schema, "table_name": candidate}, 1,
        )
        if not exists:
            raise ValueError(f"{schema} object was not found in Oracle metadata")
        table = candidate
    if remote and schema != "SAPSR3":
        raise ValueError("Remote metadata is supported only for SAPSR3")
    if schema == "SAPSR3" and not remote:
        raise ValueError("SAPSR3 metadata must be queried through database link S4")
    source = "all_tab_columns@S4" if remote else "all_tab_columns"
    return _rows(
        f"""SELECT owner, table_name, column_id, column_name, data_type,
                   data_length, char_length, char_used, data_precision, data_scale,
                   nullable
            FROM {source}
            WHERE owner = :owner AND table_name = :table_name
            ORDER BY column_id""",
        {"owner": schema, "table_name": table}, 500,
    )


def database_link_status() -> dict[str, Any]:

    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        rows = _rows(
            """SELECT 1 AS reachable FROM dual@S4""",
            limit=1, timeout_ms=3_960_000,
        )
        return {
            "link": "S4",
            "reachable": bool(rows),
            "target_schema": "SAPSR3",
            "checked_at": checked_at,
        }
    except Exception as exc:
        return {
            "link": "S4",
            "reachable": False,
            "target_schema": "SAPSR3",
            "error": type(exc).__name__,
            "checked_at": checked_at,
        }


def ict_failures(order_no: str | None = None, barcode: str | None = None,
                 part_no: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    predicates = ["status = 0", "first_time = 1"]
    binds: dict[str, Any] = {}
    for key, value in (("order_no", order_no), ("barcode", barcode), ("part_no", part_no)):
        if value:
            predicates.append(f"{key} = :{key}")
            binds[key] = value
    binds["row_limit"] = limit
    sql = f"""SELECT order_no, barcode, part_no, status, first_time,
                     input_date, machine_id, result_data
              FROM (SELECT order_no, barcode, part_no, status, first_time,
                           input_date, machine_id, result_data
                    FROM TRACE.DATA_ICT
                    WHERE {' AND '.join(predicates)}
                    ORDER BY input_date DESC)
              WHERE ROWNUM <= :row_limit"""
    return _rows(sql, binds, limit)


def latest_packed_order(part_no: str) -> dict[str, Any]:
    """Return the most recently packed order for a part from live MES FG packing records."""
    if not part_no or len(part_no) > 40:
        raise ValueError("part_no is required and must be at most 40 characters")
    rows = _rows(
        """SELECT order_no, part_no, last_packing_time, packed_units, packed_boxes
           FROM (
               SELECT order_no, part_no, MAX(date_of_packing) AS last_packing_time,
                      COUNT(*) AS packed_units,
                      COUNT(DISTINCT barcode_box) AS packed_boxes
                 FROM TRACE.FINISHED_GOOD_PS
                WHERE part_no = :part_no
                  AND order_no IS NOT NULL
                  AND date_of_packing IS NOT NULL
                GROUP BY order_no, part_no
                ORDER BY MAX(date_of_packing) DESC, order_no DESC
           )
          WHERE ROWNUM = 1""",
        {"part_no": part_no}, 1,
    )
    return {
        "part_no": part_no,
        "found": bool(rows),
        "selection_basis": "MAX(TRACE.FINISHED_GOOD_PS.DATE_OF_PACKING) per ORDER_NO",
        "source": "TRACE.FINISHED_GOOD_PS",
        "record": rows[0] if rows else None,
    }



_FPY_SERIAL_TABLES = {
    "ICT": ("DATA_ICT", "FIRST_TIME"),
    "AOI": ("DATA_AOI", "IDX"),
    "ATE": ("DATA_ATE", "IDX"),
    "ATS": ("DATA_ATS", "IDX"),
    "FINAL_TEST": ("DATA_FINAL_TEST", "IDX"),
}


def station_fpy_by_serials(
    station: str, unit_serials: list[str], order_no: str | None = None,
    part_no: str | None = None,
) -> dict[str, Any]:
    """Calculate station first-pass outcome for an explicitly verified serial scope."""
    key = station.upper()
    if key not in _FPY_SERIAL_TABLES:
        raise ValueError(f"Unsupported station; choose one of: {', '.join(_FPY_SERIAL_TABLES)}")
    if not unit_serials or len(unit_serials) > 1000:
        raise ValueError("unit_serials must contain 1 to 1000 serials")
    serials = list(dict.fromkeys(str(x).strip() for x in unit_serials if str(x).strip()))
    if not serials:
        raise ValueError("unit_serials must contain non-empty values")
    table, first_marker = _FPY_SERIAL_TABLES[key]
    binds: dict[str, Any] = {f"sn{i}": sn for i, sn in enumerate(serials)}
    serial_predicate = ", ".join(f":sn{i}" for i in range(len(serials)))
    filters = [f"barcode IN ({serial_predicate})"]
    if order_no:
        filters.append("order_no = :order_no")
        binds["order_no"] = order_no
    if part_no:
        filters.append("part_no = :part_no")
        binds["part_no"] = part_no
    if key == "ICT":
        # ICT's business first-pass marker is FIRST_TIME, not FT/IDX.
        sql = f"""SELECT barcode, order_no, part_no, first_time AS first_marker,
                         status, COUNT(*) AS source_rows,
                         MIN(input_date) AS first_event, MAX(input_date) AS last_event
                  FROM TRACE.{table}
                  WHERE {' AND '.join(filters)} AND first_time = 1
                  GROUP BY barcode, order_no, part_no, first_time, status
                  ORDER BY barcode"""
    else:
        # Match the established V_FPY_* pattern: the minimum IDX is the first
        # recorded attempt for that unit/order/machine; retain its outcome only.
        sql = f"""WITH scoped AS (
                    SELECT barcode, order_no, part_no, machine_id, idx, status, input_date,
                           MIN(idx) OVER (
                               PARTITION BY barcode, order_no, part_no, machine_id
                           ) AS first_idx
                    FROM TRACE.{table}
                    WHERE {' AND '.join(filters)}
                  )
                  SELECT barcode, order_no, part_no, machine_id,
                         MIN(idx) AS first_marker,
                         MAX(status) KEEP (DENSE_RANK FIRST ORDER BY idx) AS first_status,
                         COUNT(*) AS source_rows,
                         MIN(input_date) AS first_event, MAX(input_date) AS last_event
                  FROM scoped
                  WHERE idx = first_idx
                  GROUP BY barcode, order_no, part_no, machine_id
                  ORDER BY barcode"""
    rows = _rows(sql, binds, min(1000, len(serials) * 10))
    # One serial may legitimately have more than one order/machine record.
    # Report record-grain results and distinct-unit coverage separately.
    units_with_result = len({str(row.get("BARCODE")) for row in rows})
    if key == "ICT":
        passed = sum(1 for row in rows if row.get("STATUS") == 1)
        failed = sum(1 for row in rows if row.get("STATUS") == 0)
        status_field = "STATUS"
    else:
        passed = sum(1 for row in rows if row.get("FIRST_STATUS") == 1)
        failed = sum(1 for row in rows if row.get("FIRST_STATUS") == 0)
        status_field = "FIRST_STATUS"
    return {
        "station": key, "source_table": f"TRACE.{table}",
        "serial_scope_count": len(serials), "units_with_result": units_with_result,
        "missing_serial_count": len(set(serials) - {str(row.get("BARCODE")) for row in rows}),
        "first_pass_records": passed, "first_fail_records": failed,
        "record_grain": "barcode × order × part" + (" × status" if key == "ICT" else " × machine"),
        "fpy_percent": round(100 * passed / (passed + failed), 2) if passed + failed else None,
        "status_field": status_field, "first_pass_marker": first_marker,
        "rows": rows,
        "limitations": [
            "Serial scope must come from verified SO genealogy links; this tool does not resolve SO-to-serial links.",
            "FPY denominator is first-pass records, not all requested serials; missing serials are reported separately.",
            "ICT uses FIRST_TIME=1. Other stations use minimum IDX per barcode/order/part/machine, consistent with the available V_FPY_* pattern; validate station-specific semantics before official KPI use.",
            "Multiple machine/order records for one serial remain separate records; use distinct-unit aggregation only after defining the station KPI grain.",
        ],
    }


def station_fpy_by_mapped_orders(
    station: str, target_order_no: str, part_no: str | None = None,
) -> dict[str, Any]:
    """Return station FPY separately per directly mapped SO with page evidence."""
    key = station.upper()
    if key not in _FPY_SERIAL_TABLES:
        raise ValueError(f"Unsupported station; choose one of: {', '.join(_FPY_SERIAL_TABLES)}")
    if not target_order_no or len(str(target_order_no)) > 40:
        raise ValueError("target_order_no is required and must be at most 40 characters")
    if part_no is not None and (not part_no or len(part_no) > 40):
        raise ValueError("part_no must be non-empty and at most 40 characters when supplied")

    query_limit = 500
    mapped_page = _rows(
        """SELECT DISTINCT parent_order, child_order, link_source
             FROM (
               SELECT order_no AS parent_order, child_order_no AS child_order,
                      'LINK_ORDER_PCB' AS link_source
                 FROM TRACE.LINK_ORDER_PCB WHERE order_no = :order_no
               UNION ALL
               SELECT order_no AS parent_order, child_order_no AS child_order,
                      'LINK_ORDER_PCB' AS link_source
                 FROM TRACE.LINK_ORDER_PCB WHERE child_order_no = :order_no
             ) ORDER BY parent_order, child_order""",
        {"order_no": target_order_no}, query_limit + 1,
    )
    mapping_truncated = len(mapped_page) > query_limit
    mapped = mapped_page[:query_limit]
    orders = {str(target_order_no)}
    for row in mapped:
        orders.add(str(row["PARENT_ORDER"]))
        orders.add(str(row["CHILD_ORDER"]))
    table, marker = _FPY_SERIAL_TABLES[key]
    results: list[dict[str, Any]] = []
    order_completeness: list[dict[str, Any]] = []
    source_errors: list[dict[str, str]] = []
    for so in sorted(orders):
        binds: dict[str, Any] = {"order_no": so}
        part_filter = ""
        if part_no:
            part_filter = " AND part_no = :part_no"
            binds["part_no"] = part_no
        if key == "ICT":
            sql = f"""SELECT order_no, part_no, machine_id, COUNT(DISTINCT barcode) AS units_tested,
                             COUNT(DISTINCT CASE WHEN status=1 THEN barcode END) AS first_pass_units,
                             COUNT(DISTINCT CASE WHEN status=0 THEN barcode END) AS first_fail_units
                      FROM TRACE.{table}
                      WHERE order_no=:order_no {part_filter} AND first_time=1
                      GROUP BY order_no, part_no, machine_id ORDER BY part_no, machine_id"""
        else:
            sql = f"""WITH first_attempt AS (
                        SELECT order_no, part_no, machine_id, barcode, status,
                               ROW_NUMBER() OVER (
                                 PARTITION BY order_no, part_no, machine_id, barcode
                                 ORDER BY idx
                               ) AS rn
                        FROM TRACE.{table}
                        WHERE order_no=:order_no {part_filter}
                      )
                      SELECT order_no, part_no, machine_id,
                             COUNT(DISTINCT barcode) AS units_tested,
                             COUNT(DISTINCT CASE WHEN status=1 THEN barcode END) AS first_pass_units,
                             COUNT(DISTINCT CASE WHEN status=0 THEN barcode END) AS first_fail_units
                      FROM first_attempt WHERE rn=1
                      GROUP BY order_no, part_no, machine_id ORDER BY part_no, machine_id"""
        try:
            page = _rows(sql, binds, query_limit + 1)
            truncated = len(page) > query_limit
            rows = page[:query_limit]
        except Exception as exc:
            rows = []
            truncated = True
            source_errors.append({"order_no": so, "error": type(exc).__name__})
        for row in rows:
            tested = int(row.get("UNITS_TESTED") or 0)
            passed = int(row.get("FIRST_PASS_UNITS") or 0)
            failed = int(row.get("FIRST_FAIL_UNITS") or 0)
            row["FPY_PERCENT"] = round(100 * passed / (passed + failed), 2) if passed + failed else None
            row["DENOMINATOR_UNITS"] = passed + failed
            row["MISSING_OR_UNCLASSIFIED_UNITS"] = max(0, tested - passed - failed)
            row["POPULATION_GRAIN"] = "ORDER_NO × PART_NO × MACHINE_ID × BARCODE"
            row["FIRST_ATTEMPT_RULE"] = "FIRST_TIME=1" if key == "ICT" else "minimum IDX per barcode/order/part/machine"
        results.append({
            "order_no": so,
            "is_target_order": so == str(target_order_no),
            "source_status": "rows" if rows else "empty",
            "row_count": len(rows),
            "row_limit": query_limit,
            "page_exhausted": not truncated,
            "scope_complete": not truncated and not any(e["order_no"] == so for e in source_errors),
            "station_results": rows,
        })
        order_completeness.append({
            "order_no": so, "row_count": len(rows), "row_limit": query_limit,
            "page_exhausted": not truncated,
            "scope_complete": not truncated and not any(e["order_no"] == so for e in source_errors),
        })
    mapping_complete = not mapping_truncated
    all_pages_exhausted = mapping_complete and all(item["page_exhausted"] for item in order_completeness)
    all_scopes_complete = mapping_complete and all(item["scope_complete"] for item in order_completeness)
    return {
        "mode": "mapped_so", "target_order_no": str(target_order_no),
        "mapping_source": "TRACE.LINK_ORDER_PCB", "mapping_direction": "both directions, direct edges only",
        "mapped_edges": mapped, "orders_in_scope": sorted(orders),
        "fpy_by_order": results,
        "query_completeness": {
            "mapping": {"source": "TRACE.LINK_ORDER_PCB", "row_count": len(mapped),
                        "row_limit": query_limit, "page_exhausted": mapping_complete,
                        "scope_complete": mapping_complete},
            "station_by_order": order_completeness,
            "page_exhausted": all_pages_exhausted,
            "scope_complete": all_scopes_complete,
            "source_errors": source_errors,
        },
        "denominator_definition": "FIRST_PASS_UNITS + FIRST_FAIL_UNITS; MISSING_OR_UNCLASSIFIED_UNITS is reported separately and is not silently included in FPY denominator.",
        "population_definition": "Distinct BARCODE per ORDER_NO × PART_NO × MACHINE_ID, selecting the first attempt for each barcode.",
        "limitations": [
            "FPY is calculated separately per SO and machine; no cross-SO or cross-machine pooling.",
            "Only direct LINK_ORDER_PCB edges are included; no recursive level traversal is assumed.",
            "ICT uses FIRST_TIME=1. Other stations use minimum IDX per barcode/order/part/machine; validate station-specific semantics before official KPI use.",
            "This mode covers SO-mapped station records, not only genealogy-linked unit serials. Use serial_scope mode for that exact population.",
        ],
    }

def order_research(order_no: str, part_no: str) -> dict[str, Any]:
    """Bounded read-only evidence pack for a MES order; fixed SQL and bind variables only."""
    if not order_no or len(order_no) > 40 or not part_no or len(part_no) > 40:
        raise ValueError("order_no and part_no are required (max 40 characters each)")
    binds = {"order_no": order_no, "part_no": part_no}
    identity_rows, identity_source, identity_fallback_reason = _shop_order_identity(order_no, part_no)
    identity_truncated = len(identity_rows) > 20
    identity_rows = identity_rows[:20]
    packing = _rows(
        """SELECT 'CURRENT' AS source, COUNT(*) AS packed_rows,
                  COUNT(DISTINCT barcode) AS distinct_units,
                  COUNT(DISTINCT barcode_box) AS boxes,
                  COUNT(DISTINCT barcode_palette) AS pallets,
                  MIN(date_of_packing) AS first_packing,
                  MAX(date_of_packing) AS last_packing
             FROM TRACE.FINISHED_GOOD_PS
            WHERE order_no = :order_no AND part_no = :part_no""", binds, 20)
    route = _rows(
        """SELECT r.contract, r.part_no, r.revision, r.order_station, r.idx,
                  r.station_id, rs.station_name, rs.table_name AS route_table_name,
                  rs.fp_calculate, rs.collect_data_flag, st.station_description
             FROM TRACE.ROUTING r
             LEFT JOIN TRACE.ROUTING_STATION rs
               ON rs.idx = r.station_id
             LEFT JOIN TRACE.STATION st ON st.station_id = r.station_id
            WHERE r.part_no = :part_no
            ORDER BY r.contract, r.revision DESC, r.order_station""", {"part_no": part_no}, 100)
    station_tables = ("DATA_ICT", "DATA_AOI", "DATA_AOI_REWORK", "DATA_MI", "DATA_ATS",
                      "DATA_HIGH_VOLTAGE", "DATA_FINAL_TEST", "DATA_BURN_STATION", "DATA_REWORK")
    station_evidence = []
    for table in station_tables:
        try:
            rows = _rows(
                f"""SELECT '{table}' AS source_table, COUNT(*) AS records,
                           COUNT(DISTINCT barcode) AS units,
                           MIN(input_date) AS first_event, MAX(input_date) AS last_event,
                           SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) AS status_1_records,
                           SUM(CASE WHEN status = 0 THEN 1 ELSE 0 END) AS status_0_records
                    FROM TRACE.{table}
                   WHERE order_no = :order_no AND part_no = :part_no""", binds, 1)
            station_evidence.extend(rows)
        except Exception as exc:
            station_evidence.append({"SOURCE_TABLE": table, "query_error": type(exc).__name__})
    # ICT FPY is keyed by FIRST_TIME (not FT). Keep this evidence separate
    # from the FA order: callers must pass the linked PCBA/MI order for ICT.
    ict_first_time_groups = _rows(
        """SELECT first_time, status, COUNT(*) AS records,
                  COUNT(DISTINCT barcode) AS units,
                  MIN(input_date) AS first_event, MAX(input_date) AS last_event
             FROM TRACE.DATA_ICT
            WHERE order_no = :order_no AND part_no = :part_no
            GROUP BY first_time, status ORDER BY first_time, status""", binds, 20)
    hv_groups = _rows(
        """SELECT status, ft, COUNT(*) AS records, COUNT(DISTINCT barcode) AS units,
                  MIN(input_date) AS first_event, MAX(input_date) AS last_event
             FROM TRACE.DATA_HIGH_VOLTAGE
            WHERE order_no = :order_no AND part_no = :part_no
            GROUP BY status, ft ORDER BY status, ft""", binds, 20)
    materials = {}
    for table, component_col in (("MATERIAL_TRANSFER", "COMPONENT_PART_NO"),
                                 ("MATERIAL_TRANSFER_BB", "COMP_PART_NO")):
        try:
            materials[table] = _rows(
                f"""SELECT COUNT(*) AS records,
                           COUNT(DISTINCT {component_col}) AS component_parts,
                           COUNT(DISTINCT lot_batch_no) AS lots,
                           SUM(quantity) AS quantity,
                           MIN(date_of_transfer) AS first_transfer,
                           MAX(date_of_transfer) AS last_transfer
                    FROM TRACE.{table}
                   WHERE order_no = :order_no AND part_no = :part_no""", binds, 1)
        except Exception as exc:
            materials[table] = {"query_error": type(exc).__name__}
    # Legacy alias preserved for compatibility. Semantics: ROUTING by exact PART_NO is the
    # Part-level shared/standard baseline, not a candidate. See MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md.
    return {
        "order_no": order_no, "part_no": part_no,
        "identity": identity_rows, "packing": packing,
        "identity_source": identity_source,
        "identity_fallback_reason": identity_fallback_reason,
        "identity_truncated": identity_truncated,
        "identity_scope_complete": not identity_truncated,
        # Legacy key: kept for backward compatibility. Use `part_level_routing` instead.
        "mes_route_candidates": route,
        "part_level_routing": {
            "source": "TRACE.ROUTING",
            "part_no": part_no,
            "meaning": "exact PART_NO shared/standard baseline — not an SO-specific plan or execution evidence",
            "status": "part_level_shared_route_baseline" if route else "no_route_rows",
            "rows": route,
            "count": len(route),
            "row_limit": 100,
            "truncation_possible": len(route) >= 100,
        },
        "station_evidence": station_evidence,
        "ict_first_time_status_groups": ict_first_time_groups,
        "high_voltage_status_ft_groups": hv_groups,
        "material_transfer_evidence": materials,
        "evidence_rules": [
            "ROUTING by exact PART_NO is the Part-level shared/standard baseline; it does not prove a specific SO was planned to follow it or actually traversed it.",
            "Station summary counts do not establish attempt order or official FPY.",
            "No rows in queried sources means not found there, not proof the activity did not occur.",
        ],
    }


def order_station_history(
    order_no: str,
    limit: int = 200,
    part_no: str | None = None,
    barcode: str | None = None,
) -> dict[str, Any]:
    """Return the complete order-scoped event history using bounded keyset pages.

    ``limit`` is the maximum rows fetched by each individual SQL page, not a
    global event cap. Every source has its own stable cursor and page checkpoints.
    A failed source remains incomplete and makes the aggregate timeline truncated.
    """
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    if part_no is not None and (not part_no or len(part_no) > 40):
        raise ValueError("part_no must be non-empty and at most 40 characters when supplied")
    if barcode is not None and (not barcode or len(barcode) > 128):
        raise ValueError("barcode must be non-empty and at most 128 characters when supplied")

    station_tables = (
        "DATA_ICT", "DATA_AOI", "DATA_AOI_REWORK", "DATA_MI", "DATA_ATS",
        "DATA_HIGH_VOLTAGE", "DATA_FINAL_TEST", "DATA_BURN_STATION", "DATA_REWORK",
    )
    events: list[dict[str, Any]] = []
    source_status: list[dict[str, Any]] = []

    def _as_datetime(value: Any) -> datetime.datetime | None:
        if value is None:
            return None
        if isinstance(value, datetime.datetime):
            return value
        if isinstance(value, datetime.date):
            return datetime.datetime.combine(value, datetime.time.min)
        if isinstance(value, str):
            normalized = value.replace("Z", "+00:00")
            try:
                return datetime.datetime.fromisoformat(normalized)
            except ValueError:
                return None
        return None

    def _cursor_advances(
        old_date: datetime.datetime | None,
        old_key: Any,
        new_date: datetime.datetime | None,
        new_key: Any,
    ) -> bool:
        if old_date is None:
            return new_date is None and new_key > old_key
        if new_date is None:
            return True  # NULL dates are ordered last
        return new_date > old_date or (new_date == old_date and new_key > old_key)

    def _fetch_source(
        table: str,
        date_column: str,
        key_column: str,
        extra_columns: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None, str | None]:
        source_events: list[dict[str, Any]] = []
        checkpoints: list[dict[str, Any]] = []
        cursor_date: datetime.datetime | None = None
        cursor_key: Any = None
        has_cursor = False
        page_number = 0
        error_type: str | None = None
        error_detail: str | None = None

        while True:
            predicates = ["order_no = :order_no"]
            binds: dict[str, Any] = {"order_no": order_no, "source_table": table}
            if part_no is not None:
                predicates.append("part_no = :part_no")
                binds["part_no"] = part_no
            if barcode is not None:
                barcode_column = "internal_barcode" if table == "FINISHED_GOOD_PS" else "barcode"
                predicates.append(f"{barcode_column} = :barcode")
                binds["barcode"] = barcode
            if has_cursor:
                if cursor_date is None:
                    predicates.append(f"{date_column} IS NULL AND {key_column} > :last_key")
                    binds["last_key"] = cursor_key
                else:
                    predicates.append(
                        f"({date_column} > :last_date OR "
                        f"({date_column} = :last_date AND {key_column} > :last_key) OR "
                        f"{date_column} IS NULL)"
                    )
                    binds["last_date"] = cursor_date
                    binds["last_key"] = cursor_key

            sql = (
                f"SELECT :source_table AS source_table, order_no, barcode, part_no, "
                f"{date_column} AS event_time, {extra_columns}, "
                f"{key_column} AS pagination_key FROM TRACE.{table} "
                f"WHERE {' AND '.join(predicates)} "
                f"ORDER BY {date_column} NULLS LAST, {key_column} "
                f"FETCH NEXT {limit} ROWS ONLY"
            )
            try:
                page_rows = _rows(sql, binds, limit, timeout_ms=15_000)
            except Exception as exc:
                error_type = type(exc).__name__
                detail = next((line.strip() for line in str(exc).splitlines() if "ORA-" in line), "")
                error_detail = (detail or error_type)[:240]
                checkpoints.append({
                    "page": page_number + 1,
                    "events_in_page": 0,
                    "last_event_time": cursor_date.isoformat() if cursor_date else None,
                    "last_key": str(cursor_key) if cursor_key is not None else None,
                    "key_column": key_column,
                    "complete": False,
                    "error": error_type,
                    "error_detail": error_detail,
                })
                break

            page_number += 1
            if not page_rows:
                checkpoints.append({
                    "page": page_number,
                    "events_in_page": 0,
                    "last_event_time": cursor_date.isoformat() if cursor_date else None,
                    "last_key": str(cursor_key) if cursor_key is not None else None,
                    "key_column": key_column,
                    "complete": True,
                    "terminal_page": True,
                })
                break

            last_row = page_rows[-1]
            new_date = _as_datetime(last_row.get("EVENT_TIME") or last_row.get("event_time"))
            new_key = last_row.get("PAGINATION_KEY")
            if new_key is None:
                new_key = last_row.get("pagination_key")
            if new_key is None or (has_cursor and not _cursor_advances(cursor_date, cursor_key, new_date, new_key)):
                error_type = "PaginationCursorError"
                error_detail = "Pagination cursor did not advance; source marked incomplete"
                checkpoints.append({
                    "page": page_number,
                    "events_in_page": len(page_rows),
                    "last_event_time": new_date.isoformat() if new_date else None,
                    "last_key": str(new_key) if new_key is not None else None,
                    "key_column": key_column,
                    "complete": False,
                    "error": error_type,
                    "error_detail": error_detail,
                })
                break

            # Deduplicate defensive overlaps at page boundaries by the verified
            # source cursor key. Keep the cursor key in returned evidence so callers
            # can audit page continuity and prove cross-page uniqueness.
            seen_keys = {
                str(row.get("PAGINATION_KEY", row.get("pagination_key")))
                for row in source_events
                if row.get("PAGINATION_KEY", row.get("pagination_key")) is not None
            }
            for row in page_rows:
                row_key = row.get("PAGINATION_KEY", row.get("pagination_key"))
                if row_key is not None and str(row_key) in seen_keys:
                    continue
                source_events.append(row)
                if row_key is not None:
                    seen_keys.add(str(row_key))
            page_is_full = len(page_rows) == limit
            checkpoints.append({
                "page": page_number,
                "events_in_page": len(page_rows),
                "last_event_time": new_date.isoformat() if new_date else None,
                "last_key": str(new_key),
                "key_column": key_column,
                "more_available": page_is_full,
                "complete": not page_is_full,
            })
            cursor_date = new_date
            cursor_key = new_key
            has_cursor = True
            if not page_is_full:
                break

        return source_events, checkpoints, error_type, error_detail

    for table in station_tables:
        if table == "DATA_REWORK":
            extra = (
                "CAST(NULL AS VARCHAR2(50)) AS machine_id, "
                "CAST(NULL AS VARCHAR2(50)) AS status, area, ng_code, block_status, "
                "customer_barcode, output_date, scrap, pcba, corrective_action, fail_parameter, remark"
            )
        else:
            extra = "machine_id, status"
        rows, checkpoints, error_type, error_detail = _fetch_source(
            table, "input_date", "idx", extra
        )
        events.extend(rows)
        failed = error_type is not None
        source_status.append({
            "source_table": table,
            "status": "partial_query_error" if failed and rows else "query_error" if failed else "ok" if rows else "empty",
            "event_count": len(rows),
            "pages_fetched": len(checkpoints),
            "checkpoints": checkpoints,
            "complete": not failed,
            "truncated": failed,
            **({"error": error_type, "error_detail": error_detail} if failed else {}),
        })

    # FINISHED_GOOD_PS has no IDX; BARCODE is its verified primary key.
    packing_extra = (
        "CAST(NULL AS VARCHAR2(50)) AS machine_id, "
        "CAST(NULL AS VARCHAR2(50)) AS status, internal_barcode, barcode_box, box_number, "
        "barcode_palette, palette_number, line_id, shift_id, contract, release_no, sequence_no"
    )
    packing_rows, packing_checkpoints, packing_error, packing_detail = _fetch_source(
        "FINISHED_GOOD_PS", "date_of_packing", "barcode", packing_extra
    )
    events.extend(packing_rows)
    packing_failed = packing_error is not None
    source_status.append({
        "source_table": "FINISHED_GOOD_PS",
        "status": "partial_query_error" if packing_failed and packing_rows else "query_error" if packing_failed else "ok" if packing_rows else "empty",
        "event_count": len(packing_rows),
        "pages_fetched": len(packing_checkpoints),
        "checkpoints": packing_checkpoints,
        "complete": not packing_failed,
        "truncated": packing_failed,
        **({"error": packing_error, "error_detail": packing_detail} if packing_failed else {}),
    })

    def _event_sort_key(item: dict[str, Any]) -> tuple[str, str, tuple[int, Any]]:
        timestamp = item.get("EVENT_TIME") or item.get("event_time")
        timestamp_text = timestamp.isoformat() if isinstance(timestamp, (datetime.date, datetime.datetime)) else str(timestamp or "9999-12-31")
        source = str(item.get("SOURCE_TABLE") or item.get("source_table") or "")
        key = item.get("PAGINATION_KEY")
        if key is None:
            key = item.get("pagination_key")
        try:
            key_sort: tuple[int, Any] = (0, int(key))
        except (TypeError, ValueError):
            key_sort = (1, str(key or ""))
        return timestamp_text, source, key_sort

    events.sort(key=_event_sort_key)
    for event in events:
        event.pop("PAGINATION_KEY", None)
        event.pop("pagination_key", None)

    truncated = any(item.get("truncated") or not item.get("complete") for item in source_status)
    return {
        "events": events,
        "source_status": source_status,
        "event_count_fetched": len(events),
        "truncated": truncated,
        "complete": not truncated,
        "page_size": limit,
        "part_no": part_no,
        "barcode": barcode or "",
    }



def so_unit_station_evidence(
    fa_order_no: str,
    fa_part_no: str,
    pcba_order_no: str,
    pcba_part_no: str,
    internal_barcodes: list[str],
    page_size: int = 200,
) -> dict[str, Any]:
    """Collect exact station events for a bounded set of MES internal UIDs."""
    for name, value in (
        ("fa_order_no", fa_order_no), ("fa_part_no", fa_part_no),
        ("pcba_order_no", pcba_order_no), ("pcba_part_no", pcba_part_no),
    ):
        if not value or len(value) > 40:
            raise ValueError(f"{name} is required and must be at most 40 characters")
    if not internal_barcodes or len(internal_barcodes) > 500:
        raise ValueError("internal_barcodes must contain between 1 and 500 exact UIDs")
    if not 1 <= page_size <= 250:
        raise ValueError("page_size must be between 1 and 250")
    if any(not value or len(value) > 128 for value in internal_barcodes):
        raise ValueError("each internal barcode must be non-empty and at most 128 characters")
    barcodes = list(dict.fromkeys(str(value) for value in internal_barcodes))
    if len(barcodes) != len(internal_barcodes):
        raise ValueError("internal_barcodes must not contain duplicates")

    station_tables = (
        "DATA_ICT", "DATA_AOI", "DATA_AOI_REWORK", "DATA_MI", "DATA_ATS",
        "DATA_HIGH_VOLTAGE", "DATA_FINAL_TEST", "DATA_BURN_STATION", "DATA_REWORK",
    )
    binds: dict[str, Any] = {
        "fa_order_no": fa_order_no, "fa_part_no": fa_part_no,
        "pcba_order_no": pcba_order_no, "pcba_part_no": pcba_part_no,
    }
    barcode_names = []
    for index, barcode in enumerate(barcodes, start=1):
        name = f"barcode_{index}"
        binds[name] = barcode
        barcode_names.append(f":{name}")
    barcode_clause = ", ".join(barcode_names)
    order_pair = (
        "((order_no = :fa_order_no AND part_no = :fa_part_no) OR "
        "(order_no = :pcba_order_no AND part_no = :pcba_part_no))"
    )
    all_events: list[dict[str, Any]] = []
    source_status: list[dict[str, Any]] = []

    def as_datetime(value: Any) -> datetime.datetime | None:
        if isinstance(value, datetime.datetime):
            return value
        if isinstance(value, datetime.date):
            return datetime.datetime.combine(value, datetime.time.min)
        if isinstance(value, str):
            try:
                return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                return None
        return None

    for table in station_tables:
        extra = (
            "CAST(NULL AS VARCHAR2(50)) AS machine_id, "
            "CAST(NULL AS VARCHAR2(50)) AS status, area, ng_code, block_status, "
            "customer_barcode, output_date, scrap, pcba, corrective_action, "
            "fail_parameter, remark"
            if table == "DATA_REWORK" else "machine_id, status"
        )
        source_events: list[dict[str, Any]] = []
        checkpoints: list[dict[str, Any]] = []
        cursor_date: datetime.datetime | None = None
        cursor_idx: Any = None
        has_cursor = False
        error_type: str | None = None
        error_detail: str | None = None

        while True:
            predicates = [order_pair, f"barcode IN ({barcode_clause})"]
            page_binds = dict(binds)
            if has_cursor:
                if cursor_date is None:
                    predicates.append("input_date IS NULL AND idx > :last_idx")
                    page_binds["last_idx"] = cursor_idx
                else:
                    predicates.append(
                        "(input_date > :last_date OR "
                        "(input_date = :last_date AND idx > :last_idx) OR input_date IS NULL)"
                    )
                    page_binds["last_date"] = cursor_date
                    page_binds["last_idx"] = cursor_idx
            sql = (
                f"SELECT :source_table AS source_table, order_no, barcode, part_no, "
                f"input_date AS event_time, {extra}, idx AS pagination_key "
                f"FROM TRACE.{table} WHERE {' AND '.join(predicates)} "
                f"ORDER BY input_date NULLS LAST, idx FETCH NEXT {page_size + 1} ROWS ONLY"
            )
            page_binds["source_table"] = table
            try:
                fetched = _rows(sql, page_binds, page_size + 1, timeout_ms=30_000)
            except Exception as exc:
                error_type = type(exc).__name__
                detail = next((line.strip() for line in str(exc).splitlines() if "ORA-" in line), "")
                error_detail = (detail or error_type)[:240]
                checkpoints.append({
                    "page": len(checkpoints) + 1, "rows": 0,
                    "last_event_time": cursor_date.isoformat() if cursor_date else None,
                    "last_idx": str(cursor_idx) if cursor_idx is not None else None,
                    "complete": False, "error": error_type, "error_detail": error_detail,
                })
                break
            if not fetched:
                checkpoints.append({
                    "page": len(checkpoints) + 1, "rows": 0,
                    "last_event_time": cursor_date.isoformat() if cursor_date else None,
                    "last_idx": str(cursor_idx) if cursor_idx is not None else None,
                    "complete": True, "terminal_page": True,
                })
                break

            has_more = len(fetched) > page_size
            page_rows = fetched[:page_size]
            last_row = page_rows[-1]
            new_date = as_datetime(last_row.get("EVENT_TIME") or last_row.get("event_time"))
            new_idx = last_row.get("PAGINATION_KEY", last_row.get("pagination_key"))
            if new_idx is None:
                error_type, error_detail = "PaginationCursorError", "Missing IDX cursor key"
            elif has_cursor and cursor_date is None:
                if new_date is not None or new_idx <= cursor_idx:
                    error_type, error_detail = "PaginationCursorError", "Cursor did not advance"
            elif has_cursor and cursor_date is not None and new_date is not None:
                if new_date < cursor_date or (new_date == cursor_date and new_idx <= cursor_idx):
                    error_type, error_detail = "PaginationCursorError", "Cursor did not advance"
            if error_type:
                checkpoints.append({
                    "page": len(checkpoints) + 1, "rows": len(page_rows),
                    "last_event_time": new_date.isoformat() if new_date else None,
                    "last_idx": str(new_idx) if new_idx is not None else None,
                    "complete": False, "error": error_type, "error_detail": error_detail,
                })
                break

            for row in page_rows:
                row["source_table"] = row.get("SOURCE_TABLE", row.get("source_table", table))
                row["internal_uid"] = row.get("BARCODE", row.get("barcode"))
                row["pagination_key"] = row.get("PAGINATION_KEY", row.get("pagination_key"))
                source_events.append(row)
            checkpoints.append({
                "page": len(checkpoints) + 1, "rows": len(page_rows),
                "last_event_time": new_date.isoformat() if new_date else None,
                "last_idx": str(new_idx), "more_available": has_more,
                "complete": not has_more,
            })
            cursor_date, cursor_idx, has_cursor = new_date, new_idx, True
            if not has_more:
                break

        all_events.extend(source_events)
        failed = error_type is not None
        source_status.append({
            "source_table": f"TRACE.{table}",
            "status": "partial_query_error" if failed and source_events else
                      "query_error" if failed else "ok" if source_events else "empty",
            "event_count": len(source_events), "pages_fetched": len(checkpoints),
            "checkpoints": checkpoints, "complete": not failed, "truncated": failed,
            **({"error": error_type, "error_detail": error_detail} if failed else {}),
        })

    all_events.sort(key=lambda row: (
        str(row.get("EVENT_TIME") or row.get("event_time") or "9999-12-31"),
        str(row.get("SOURCE_TABLE") or row.get("source_table") or ""),
        str(row.get("PAGINATION_KEY") or row.get("pagination_key") or ""),
    ))
    grouped = {barcode: [] for barcode in barcodes}
    for event in all_events:
        uid = str(event.get("internal_uid") or "")
        if uid in grouped:
            grouped[uid].append(event)
    complete = all(item["complete"] for item in source_status)
    return {
        "status": "QUERY_COMPLETE" if complete else "PARTIAL",
        "fa_order_no": fa_order_no, "fa_part_no": fa_part_no,
        "pcba_order_no": pcba_order_no, "pcba_part_no": pcba_part_no,
        "uid_count": len(barcodes), "event_count": len(all_events),
        "events": all_events,
        "unit_events": [
            {"internal_uid": uid, "event_count": len(rows), "events": rows}
            for uid, rows in grouped.items()
        ],
        "source_status": source_status, "complete": complete, "read_only": True,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "scope_note": (
            "Exact internal UID barcode IN list and exact FA/PCBA order-part pairs only. "
            "Station sources are independently keyset-paginated by INPUT_DATE and IDX. "
            "An empty complete source means no event was found in that source and exact scope, "
            "not proof of global absence or failed disposition."
        ),
    }


def customer_barcode_ict_failures(customer_barcode: str, limit: int = 100) -> dict[str, Any]:
    """Resolve customer barcode through housing + MES UID, then query linked PCBA ICT failures."""
    if not customer_barcode or len(customer_barcode) > 128:
        raise ValueError("customer_barcode is required and must be at most 128 characters")
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    mapping_page = _rows(
        """SELECT order_no, part_no, friwo_barcode, customer_barcode, date_of_link, sn_eppendorf
             FROM TRACE.LINK_BARCODE_HOUSING
            WHERE customer_barcode = :customer_barcode
            ORDER BY date_of_link DESC NULLS LAST, friwo_barcode""",
        {"customer_barcode": customer_barcode}, limit + 1, 30_000,
    )
    mapping_truncated = len(mapping_page) > limit
    mappings = mapping_page[:limit]
    failures: list[dict[str, Any]] = []
    uid_rows_all: list[dict[str, Any]] = []
    identity_resolutions: list[dict[str, Any]] = []
    source_errors: list[dict[str, str]] = []
    identity_complete = True
    failure_pages_complete = True

    for mapping in mappings:
        friwo_barcode = mapping.get("FRIWO_BARCODE")
        if not friwo_barcode:
            identity_complete = False
            identity_resolutions.append({
                "friwo_barcode": None,
                "status": "MISSING_FRIWO_BARCODE",
                "source": "TRACE.LINK_BARCODE_HOUSING",
                "fa_order_no": mapping.get("ORDER_NO"),
                "fa_part_no": mapping.get("PART_NO"),
            })
            continue

        try:
            uid_rows = _rows(
                """SELECT internal_uid, order_no_fa, part_no_fa,
                          order_no_pcba, part_no_pcba, external_uid
                     FROM TRACE.MES_INTERNAL_UID
                    WHERE internal_uid = :internal_barcode
                    ORDER BY order_no_fa, part_no_fa, order_no_pcba, part_no_pcba""",
                {"internal_barcode": friwo_barcode},
                10,
                30_000,
            )
        except Exception as exc:
            identity_complete = False
            source_errors.append({
                "source": "TRACE.MES_INTERNAL_UID",
                "friwo_barcode": str(friwo_barcode),
                "error": type(exc).__name__,
                "error_detail": str(exc)[:500],
            })
            identity_resolutions.append({
                "friwo_barcode": friwo_barcode,
                "status": "QUERY_ERROR",
                "source": "TRACE.MES_INTERNAL_UID.INTERNAL_UID",
            })
            continue

        uid_rows_all.extend(uid_rows)
        pcba_pairs = {
            (row.get("ORDER_NO_PCBA"), row.get("PART_NO_PCBA"))
            for row in uid_rows
            if row.get("ORDER_NO_PCBA") is not None and row.get("PART_NO_PCBA") is not None
        }
        if len(pcba_pairs) != 1:
            identity_complete = False
            resolution_status = "NOT_FOUND" if not pcba_pairs else "AMBIGUOUS"
            identity_resolutions.append({
                "friwo_barcode": friwo_barcode,
                "status": resolution_status,
                "source": "TRACE.MES_INTERNAL_UID.INTERNAL_UID",
                "candidate_pcba_pairs": [
                    {"order_no": order_no, "part_no": part_no}
                    for order_no, part_no in sorted(pcba_pairs, key=lambda pair: (str(pair[0]), str(pair[1])))
                ],
                "fa_order_no": mapping.get("ORDER_NO"),
                "fa_part_no": mapping.get("PART_NO"),
            })
            continue

        pcba_order_no, pcba_part_no = next(iter(pcba_pairs))
        identity_resolutions.append({
            "friwo_barcode": friwo_barcode,
            "status": "LINKED_PCBA_RESOLVED",
            "source": "TRACE.MES_INTERNAL_UID.INTERNAL_UID",
            "fa_order_no": mapping.get("ORDER_NO"),
            "fa_part_no": mapping.get("PART_NO"),
            "pcba_order_no": pcba_order_no,
            "pcba_part_no": pcba_part_no,
        })
        binds = {
            "order_no": pcba_order_no,
            "part_no": pcba_part_no,
            "friwo_barcode": friwo_barcode,
        }
        try:
            page = _rows(
                """SELECT order_no, part_no, barcode AS internal_barcode, status,
                          first_time, machine_id, idx, input_date
                     FROM TRACE.DATA_ICT
                    WHERE order_no = :order_no
                      AND part_no = :part_no
                      AND barcode = :friwo_barcode
                      AND status = 0
                      AND first_time = 1
                    ORDER BY input_date DESC NULLS LAST, idx DESC""",
                binds, limit + 1, 30_000,
            )
            if len(page) > limit:
                failure_pages_complete = False
            for row in page[:limit]:
                row["CUSTOMER_BARCODE"] = customer_barcode
                failures.append(row)
        except Exception as exc:
            failure_pages_complete = False
            source_errors.append({
                "source": "TRACE.DATA_ICT",
                "friwo_barcode": str(friwo_barcode),
                "pcba_order_no": str(pcba_order_no),
                "pcba_part_no": str(pcba_part_no),
                "error": type(exc).__name__,
                "error_detail": str(exc)[:500],
            })

    page_exhausted = not mapping_truncated and identity_complete and failure_pages_complete
    scope_complete = page_exhausted and not source_errors
    status = (
        "partial" if not scope_complete
        else "mapped_with_ict_failures" if failures
        else "mapped_no_ict_failure" if mappings
        else "not_found_in_examined_scope"
    )
    raw_rows = [{"source": "TRACE.LINK_BARCODE_HOUSING", **row} for row in mappings]
    raw_rows.extend({"source": "TRACE.MES_INTERNAL_UID", **row} for row in uid_rows_all)
    raw_rows.extend({"source": "TRACE.DATA_ICT", **row} for row in failures)
    return {
        "customer_barcode": customer_barcode,
        "status": status,
        "mapping_source": "TRACE.LINK_BARCODE_HOUSING.CUSTOMER_BARCODE -> FRIWO_BARCODE",
        "identity_source": "TRACE.MES_INTERNAL_UID.INTERNAL_UID -> ORDER_NO_PCBA/PART_NO_PCBA",
        "ict_failure_source": "TRACE.DATA_ICT.BARCODE + exact linked PCBA order/part + STATUS=0 + FIRST_TIME=1",
        "mappings": mappings,
        "mapping_count": len(mappings),
        "identity_resolutions": identity_resolutions,
        "identity_row_count": len(uid_rows_all),
        "ict_failures": failures,
        "failure_count": len(failures),
        "raw_rows": raw_rows,
        "row_count": len(raw_rows),
        "limit": limit,
        "page_exhausted": page_exhausted,
        "scope_complete": scope_complete,
        "source_errors": source_errors,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "scope_note": (
            "Exact customer barcode lookup resolves housing FRIWO barcode, then exact MES_INTERNAL_UID "
            "PCBA order/part, before querying first-time ICT failures. The FA order/part in LINK_BARCODE_HOUSING "
            "is retained as mapping context and is not substituted for the linked PCBA ICT scope. "
            "This is not full genealogy or final product disposition."
        ),
    }


def internal_barcode_traceability(internal_barcode: str, limit: int = 100) -> dict[str, Any]:
    """Trace an exact MES internal UID/FRIWO barcode across linked orders and packing."""
    if not internal_barcode or len(internal_barcode) > 128:
        raise ValueError("internal_barcode is required and must be at most 128 characters")
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    uid_rows = _rows(
        """SELECT internal_uid, order_no_smd, part_no_smd, order_no_tht, part_no_tht,
                  order_no_pcba, part_no_pcba, order_no_fa, part_no_fa,
                  temporary_link_iuid, external_uid, customer_uid, serial,
                  status, current_location, created_date
             FROM TRACE.MES_INTERNAL_UID
            WHERE internal_uid = :internal_barcode
            ORDER BY created_date DESC NULLS LAST
            FETCH NEXT 21 ROWS ONLY""",
        {"internal_barcode": internal_barcode}, 21, 30_000,
    )
    uid_truncated = len(uid_rows) > 20
    uid_rows = uid_rows[:20]
    panel_rows = _rows(
        """SELECT panel_id, panel_barcode, panel_barcode2, pcb_barcode, date_of_link,
                  order_no, part_no
             FROM TRACE.LINK_BARCODE_PANEL
            WHERE pcb_barcode = :internal_barcode
            ORDER BY date_of_link DESC NULLS LAST
            FETCH NEXT 51 ROWS ONLY""",
        {"internal_barcode": internal_barcode}, 51, 30_000,
    )
    panel_truncated = len(panel_rows) > 50
    panel_rows = panel_rows[:50]
    housing_rows = _rows(
        """SELECT order_no, part_no, friwo_barcode, customer_barcode, date_of_link, sn_eppendorf
             FROM TRACE.LINK_BARCODE_HOUSING
            WHERE friwo_barcode = :internal_barcode
            ORDER BY date_of_link DESC NULLS LAST
            FETCH NEXT 51 ROWS ONLY""",
        {"internal_barcode": internal_barcode}, 51, 30_000,
    )
    housing_truncated = len(housing_rows) > 50
    housing_rows = housing_rows[:50]
    packing_rows = _rows(
        """SELECT order_no, part_no, barcode AS customer_barcode, internal_barcode,
                  barcode_box, box_number, barcode_palette, palette_number,
                  date_of_packing, date_of_packing_palette, line_id, shift_id,
                  contract, release_no, sequence_no
             FROM TRACE.FINISHED_GOOD_PS
            WHERE internal_barcode = :internal_barcode
            ORDER BY date_of_packing DESC NULLS LAST, barcode
            FETCH NEXT 251 ROWS ONLY""",
        {"internal_barcode": internal_barcode}, 251, 30_000,
    )
    packing_truncated = len(packing_rows) > 250
    packing_rows = packing_rows[:250]

    scopes: set[tuple[str, str | None]] = set()
    order_fields = (
        ("ORDER_NO_SMD", "PART_NO_SMD"),
        ("ORDER_NO_THT", "PART_NO_THT"),
        ("ORDER_NO_PCBA", "PART_NO_PCBA"),
        ("ORDER_NO_FA", "PART_NO_FA"),
    )
    for row in uid_rows:
        for order_field, part_field in order_fields:
            order = str(row.get(order_field) or "").strip()
            part = str(row.get(part_field) or "").strip() or None
            if order:
                scopes.add((order, part))
    if not scopes:
        for row in housing_rows:
            order = str(row.get("ORDER_NO") or "").strip()
            part = str(row.get("PART_NO") or "").strip() or None
            if order:
                scopes.add((order, part))

    order_timelines: list[dict[str, Any]] = []
    timeline_errors: list[dict[str, str]] = []
    for order, part in sorted(scopes):
        try:
            history = order_station_history(order, limit=min(limit, 100), part_no=part, barcode=internal_barcode)
            order_timelines.append({"order_no": order, "part_no": part or "", "history": history})
            if not history.get("complete"):
                timeline_errors.append({"order_no": order, "error": "IncompleteOrderTimeline"})
        except Exception as exc:
            timeline_errors.append({"order_no": order, "error": type(exc).__name__})
    timelines_complete = not timeline_errors and all(item["history"].get("complete") for item in order_timelines)
    page_exhausted = not uid_truncated and not panel_truncated and not housing_truncated and not packing_truncated and timelines_complete
    scope_complete = page_exhausted
    identity_status = "verified" if uid_rows else "not_found_in_uid_scope"
    status = "verified" if uid_rows and scope_complete else "partial" if (uid_rows or panel_rows or housing_rows or packing_rows) else "not_found_in_examined_scope"
    customer_barcodes = sorted({str(row.get("CUSTOMER_BARCODE")) for row in housing_rows if row.get("CUSTOMER_BARCODE")})
    raw_rows: list[dict[str, Any]] = (
        [{"source": "TRACE.MES_INTERNAL_UID", **row} for row in uid_rows]
        + [{"source": "TRACE.LINK_BARCODE_PANEL", **row} for row in panel_rows]
        + [{"source": "TRACE.LINK_BARCODE_HOUSING", **row} for row in housing_rows]
        + [{"source": "TRACE.FINISHED_GOOD_PS", **row} for row in packing_rows]
    )
    for item in order_timelines:
        raw_rows.extend({"source": "TRACE.ORDER_STATION_HISTORY", "order_no": item["order_no"], **event} for event in item["history"].get("events", []))
    return {
        "internal_barcode": internal_barcode,
        "status": status,
        "identity_status": identity_status,
        "identity_source": "TRACE.MES_INTERNAL_UID.INTERNAL_UID",
        "customer_barcodes": customer_barcodes,
        "mes_internal_uid": uid_rows,
        "panel_links": panel_rows,
        "panel_truncated": panel_truncated,
        "housing_links": housing_rows,
        "packing_rows": packing_rows,
        "order_timelines": order_timelines,
        "row_count": len(raw_rows),
        "raw_rows": raw_rows,
        "page_exhausted": page_exhausted,
        "scope_complete": scope_complete,
        "source_errors": timeline_errors,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "scope_note": "Exact internal UID/FRIWO barcode only. Panel rows use exact PCB_BARCODE; housing rows use exact FRIWO_BARCODE; station rows use exact BARCODE; packing rows use exact INTERNAL_BARCODE. No fuzzy or part-only join is used.",
    }



def so_unit_traceability(
    fa_order_no: str,
    fa_part_no: str,
    pcba_order_no: str | None = None,
    pcba_part_no: str | None = None,
    limit: int = 100,
    after_internal_uid: str | None = None,
) -> dict[str, Any]:
    """Build one exact-key FA/PCBA unit page with safe INTERNAL_UID keyset continuation."""
    if not fa_order_no or len(fa_order_no) > 40:
        raise ValueError("fa_order_no is required and must be at most 40 characters")
    if not fa_part_no or len(fa_part_no) > 40:
        raise ValueError("fa_part_no is required and must be at most 40 characters")
    if pcba_order_no is not None and (not pcba_order_no or len(pcba_order_no) > 40):
        raise ValueError("pcba_order_no must be at most 40 characters when supplied")
    if pcba_part_no is not None and (not pcba_part_no or len(pcba_part_no) > 40):
        raise ValueError("pcba_part_no must be at most 40 characters when supplied")
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    if after_internal_uid is not None and (
        not after_internal_uid or len(after_internal_uid) > 256
    ):
        raise ValueError("after_internal_uid must be a non-empty value up to 256 characters")

    if pcba_order_no:
        genealogy = {
            "status": "user_supplied",
            "fa_order_no": fa_order_no,
            "fa_part_no": fa_part_no,
            "pcba_order_no": pcba_order_no,
            "pcba_part_no": pcba_part_no or "",
        }
        link_resolution_source = "user_supplied_pcba_order"
    else:
        link_resolution_source = "TRACE.MES_INTERNAL_UID"
        try:
            genealogy = resolve_so_genealogy(fa_order_no, fa_part_no)
        except Exception as exc:
            return {
                "status": "ERROR",
                "fa_order_no": fa_order_no,
                "fa_part_no": fa_part_no,
                "genealogy_resolution": {"status": "error", "error": type(exc).__name__},
                "source_errors": [
                    {"source": "TRACE.MES_INTERNAL_UID_genealogy", "error": type(exc).__name__}
                ],
                "read_only": True,
                "scope_complete": False,
            }
        candidates = {
            (
                str(edge.get("target") or "").strip(),
                str(edge.get("source_part_no_pcba") or "").strip(),
            )
            for edge in genealogy.get("edges", [])
            if str(edge.get("source") or "").strip() == fa_order_no
            and str(edge.get("source_part_no_fa") or "").strip() == fa_part_no
            and str(edge.get("target") or "").strip()
        }
        if not candidates:
            return {
                "status": "UNVERIFIED",
                "fa_order_no": fa_order_no,
                "fa_part_no": fa_part_no,
                "genealogy_resolution": genealogy,
                "source_status": {
                    "TRACE.MES_INTERNAL_UID": {
                        "status": "not_queried_no_verified_pcba_edge",
                        "count": 0,
                    }
                },
                "source_errors": [],
                "read_only": True,
                "page_exhausted": False,
                "scope_complete": False,
                "limitations": [
                    "No direct FA-to-PCBA edge was resolved for this exact FA order/part.",
                    "No serial/barcode join is attempted until the PCBA order is verified.",
                ],
            }
        if len(candidates) > 1:
            return {
                "status": "AMBIGUOUS",
                "fa_order_no": fa_order_no,
                "fa_part_no": fa_part_no,
                "candidate_pcba_orders": [
                    {"pcba_order_no": order, "pcba_part_no": part}
                    for order, part in sorted(candidates)
                ],
                "genealogy_resolution": genealogy,
                "read_only": True,
                "page_exhausted": False,
                "scope_complete": False,
            }
        resolved_order, resolved_part = next(iter(candidates))
        pcba_order_no = resolved_order
        pcba_part_no = pcba_part_no or resolved_part or None

    uid_sql = (
        "SELECT internal_uid, order_no_pcba, part_no_pcba, order_no_fa, part_no_fa, "
        "external_uid, customer_uid, current_location, created_date "
        "FROM TRACE.MES_INTERNAL_UID "
        "WHERE order_no_pcba = :pcba_order_no "
        "AND order_no_fa = :fa_order_no AND part_no_fa = :fa_part_no"
    )
    uid_binds: dict[str, Any] = {
        "pcba_order_no": pcba_order_no,
        "fa_order_no": fa_order_no,
        "fa_part_no": fa_part_no,
    }
    if pcba_part_no:
        uid_sql += " AND part_no_pcba = :pcba_part_no"
        uid_binds["pcba_part_no"] = pcba_part_no
    if after_internal_uid is not None:
        uid_sql += " AND internal_uid > :after_internal_uid"
        uid_binds["after_internal_uid"] = after_internal_uid
    uid_sql += f" ORDER BY internal_uid FETCH NEXT {limit + 1} ROWS ONLY"

    try:
        uid_page = _rows(uid_sql, uid_binds, limit + 1, 30_000)
    except Exception as exc:
        error = type(exc).__name__
        return {
            "status": "ERROR",
            "fa_order_no": fa_order_no,
            "fa_part_no": fa_part_no,
            "pcba_order_no": pcba_order_no,
            "pcba_part_no": pcba_part_no or "",
            "genealogy_resolution": genealogy,
            "source_status": {
                "TRACE.MES_INTERNAL_UID": {"status": "error", "count": 0, "error": error}
            },
            "source_errors": [{"source": "TRACE.MES_INTERNAL_UID", "error": error}],
            "read_only": True,
            "page_exhausted": False,
            "scope_complete": False,
        }

    uid_truncated = len(uid_page) > limit
    uid_rows = uid_page[:limit]
    source_status: dict[str, dict[str, Any]] = {
        "TRACE.MES_INTERNAL_UID": {
            "status": "rows" if uid_rows else "empty",
            "count": len(uid_rows),
            "truncated": uid_truncated,
            "query_scope": "exact FA order/part + linked PCBA order/optional part",
        }
    }
    if not uid_rows:
        page_exhausted = not uid_truncated
        scope_complete = page_exhausted and after_internal_uid is None
        return {
            "status": "NOT_FOUND_IN_EXACT_UID_SCOPE",
            "fa_order_no": fa_order_no,
            "fa_part_no": fa_part_no,
            "pcba_order_no": pcba_order_no,
            "pcba_part_no": pcba_part_no or "",
            "genealogy_resolution": genealogy,
            "unit_count": 0,
            "unit_rows": [],
            "source_status": source_status,
            "source_errors": [],
            "after_internal_uid": after_internal_uid,
            "next_after_internal_uid": None,
            "continuation": {
                "strategy": "keyset",
                "cursor_column": "INTERNAL_UID",
                "after_internal_uid": after_internal_uid,
                "next_after_internal_uid": None,
                "has_more": False,
                "safe_to_continue": False,
                "page_exhausted": page_exhausted,
                "scope_complete": scope_complete,
                "scope_complete_note": (
                    "A continuation page cannot certify reconciliation of earlier pages."
                    if after_internal_uid is not None else "Single-page scope is exhausted."
                ),
            },
            "page_exhausted": page_exhausted,
            "scope_complete": scope_complete,
            "read_only": True,
        }

    unit_ids = list(dict.fromkeys(
        str(row.get("INTERNAL_UID") or "").strip()
        for row in uid_rows
        if str(row.get("INTERNAL_UID") or "").strip()
    ))
    unit_binds = {f"u{index}": value for index, value in enumerate(unit_ids, start=1)}
    in_clause = ", ".join(f":{name}" for name in unit_binds)
    source_errors: list[dict[str, str]] = []
    # Unit page size and linked-row page size are separate: one unit may have
    # multiple panel/housing/packing rows. A saturated linked source blocks the
    # UID continuation so no related rows are silently skipped.
    source_row_limit = 1000
    source_truncated = {"TRACE.MES_INTERNAL_UID": uid_truncated}

    def fetch_source(source: str, sql: str) -> list[dict[str, Any]]:
        try:
            page = _rows(sql, unit_binds, source_row_limit, 30_000)
        except Exception as exc:
            error = type(exc).__name__
            source_status[source] = {
                "status": "error", "count": 0, "truncated": False, "error": error
            }
            source_errors.append({"source": source, "error": error})
            source_truncated[source] = False
            return []
        # _rows caps at 1000. Treat a saturated page conservatively as
        # potentially truncated because an exact 1000-row result is ambiguous.
        truncated = len(page) >= source_row_limit
        rows = page
        source_status[source] = {
            "status": "rows" if rows else "empty",
            "count": len(rows),
            "truncated": truncated,
            "query_scope": "exact IN list of returned MES_INTERNAL_UID.INTERNAL_UID values",
            "row_limit": source_row_limit,
        }
        source_truncated[source] = truncated
        return rows

    panel_rows = fetch_source(
        "TRACE.LINK_BARCODE_PANEL",
        "SELECT panel_id, panel_barcode, panel_barcode2, pcb_barcode, date_of_link, "
        "order_no, part_no FROM TRACE.LINK_BARCODE_PANEL "
        f"WHERE pcb_barcode IN ({in_clause}) "
        f"ORDER BY pcb_barcode, date_of_link DESC NULLS LAST FETCH NEXT {source_row_limit} ROWS ONLY",
    )
    housing_rows = fetch_source(
        "TRACE.LINK_BARCODE_HOUSING",
        "SELECT order_no, part_no, friwo_barcode, customer_barcode, date_of_link, sn_eppendorf "
        "FROM TRACE.LINK_BARCODE_HOUSING "
        f"WHERE friwo_barcode IN ({in_clause}) "
        f"ORDER BY friwo_barcode, date_of_link DESC NULLS LAST FETCH NEXT {source_row_limit} ROWS ONLY",
    )
    finished_good_rows = fetch_source(
        "TRACE.FINISHED_GOOD_PS",
        "SELECT order_no, part_no, internal_barcode, barcode, barcode_box, box_number, "
        "barcode_palette, palette_number, date_of_packing, date_of_packing_palette, "
        "line_id, shift_id, contract, release_no, sequence_no "
        "FROM TRACE.FINISHED_GOOD_PS "
        f"WHERE internal_barcode IN ({in_clause}) "
        f"ORDER BY internal_barcode, date_of_packing DESC NULLS LAST, barcode "
        f"FETCH NEXT {source_row_limit} ROWS ONLY",
    )

    unit_rows: list[dict[str, Any]] = []
    all_box_ids: set[str] = set()
    all_pallet_ids: set[str] = set()
    all_panel_pairs: set[tuple[str, str]] = set()
    for uid_row in uid_rows:
        internal_uid = str(uid_row.get("INTERNAL_UID") or "").strip()
        external_uid = str(uid_row.get("EXTERNAL_UID") or "").strip()
        panels = [row for row in panel_rows if row.get("PCB_BARCODE") == internal_uid]
        housings = [row for row in housing_rows if row.get("FRIWO_BARCODE") == internal_uid]
        finished_goods = [
            row for row in finished_good_rows
            if row.get("INTERNAL_BARCODE") == internal_uid
        ]
        exact_finished_goods = [
            row for row in finished_goods
            if external_uid and row.get("BARCODE") == external_uid
        ]
        exact_customer_links = [
            row for row in housings
            if external_uid and row.get("CUSTOMER_BARCODE") == external_uid
        ]
        box_ids = sorted({
            str(row.get("BARCODE_BOX")).strip()
            for row in exact_finished_goods if row.get("BARCODE_BOX")
        })
        pallet_ids = sorted({
            str(row.get("BARCODE_PALETTE")).strip()
            for row in exact_finished_goods if row.get("BARCODE_PALETTE")
        })
        all_box_ids.update(box_ids)
        all_pallet_ids.update(pallet_ids)
        all_panel_pairs.update(
            (str(row.get("PANEL_BARCODE") or ""), str(row.get("PANEL_BARCODE2") or ""))
            for row in panels
        )
        identity_verified = bool(panels and housings and exact_customer_links)
        finished_good_status = (
            "VERIFIED" if exact_finished_goods
            else "INTERNAL_BARCODE_MATCH_ONLY" if finished_goods
            else "NOT_FOUND_IN_CURRENT_FINISHED_GOOD_PS"
        )
        unit_rows.append({
            "internal_uid": internal_uid,
            "external_uid": external_uid or None,
            "order_no_pcba": uid_row.get("ORDER_NO_PCBA"),
            "part_no_pcba": uid_row.get("PART_NO_PCBA"),
            "order_no_fa": uid_row.get("ORDER_NO_FA"),
            "part_no_fa": uid_row.get("PART_NO_FA"),
            "current_location": uid_row.get("CURRENT_LOCATION"),
            "created_date": uid_row.get("CREATED_DATE"),
            "mes_internal_uid_row": uid_row,
            "panel_links": panels,
            "housing_links": housings,
            "customer_external_match": bool(exact_customer_links),
            "finished_good_rows": finished_goods,
            "finished_good_exact_pair_rows": exact_finished_goods,
            "finished_good_status": finished_good_status,
            "identity_chain_status": "VERIFIED" if identity_verified else "PARTIAL",
            "box_ids": box_ids,
            "pallet_ids": pallet_ids,
            "packing_timestamps": sorted({
                str(row.get("DATE_OF_PACKING"))
                for row in exact_finished_goods if row.get("DATE_OF_PACKING")
            }),
        })

    unit_count = len(unit_rows)
    panel_linked = sum(bool(row["panel_links"]) for row in unit_rows)
    housing_linked = sum(bool(row["housing_links"]) for row in unit_rows)
    customer_external_matches = sum(bool(row["customer_external_match"]) for row in unit_rows)
    fg_internal_matches = sum(bool(row["finished_good_rows"]) for row in unit_rows)
    fg_exact_matches = sum(bool(row["finished_good_exact_pair_rows"]) for row in unit_rows)
    identity_status = (
        "VERIFIED"
        if unit_count and all(row["identity_chain_status"] == "VERIFIED" for row in unit_rows)
        else "PARTIAL"
    )
    packaging_status = (
        "VERIFIED" if unit_count and fg_exact_matches == unit_count
        else "PARTIAL" if fg_exact_matches or fg_internal_matches
        else "NOT_FOUND_IN_CURRENT_FINISHED_GOOD_PS"
    )
    truncated = any(source_truncated.values())
    source_overflow = any(
        source_truncated.get(source, False)
        for source in (
            "TRACE.LINK_BARCODE_PANEL",
            "TRACE.LINK_BARCODE_HOUSING",
            "TRACE.FINISHED_GOOD_PS",
        )
    )
    page_exhausted = not uid_truncated and not source_overflow and not source_errors
    # A later keyset page can be terminal while the caller still needs to
    # reconcile all preceding pages. Only a single, unpaged exhausted result
    # can claim scope_complete here.
    scope_complete = page_exhausted and after_internal_uid is None
    last_internal_uid = (
        str(uid_rows[-1].get("INTERNAL_UID") or "").strip()
        if uid_rows else ""
    )
    safe_to_continue = (
        uid_truncated and not source_overflow and not source_errors
        and bool(last_internal_uid)
    )
    next_after_internal_uid = last_internal_uid if safe_to_continue else None
    status = (
        "ERROR" if source_errors
        else "PARTIAL" if truncated or identity_status != "VERIFIED" or packaging_status != "VERIFIED"
        else "VERIFIED"
    )
    raw_rows = (
        [{"source": "TRACE.MES_INTERNAL_UID", **row} for row in uid_rows]
        + [{"source": "TRACE.LINK_BARCODE_PANEL", **row} for row in panel_rows]
        + [{"source": "TRACE.LINK_BARCODE_HOUSING", **row} for row in housing_rows]
        + [{"source": "TRACE.FINISHED_GOOD_PS", **row} for row in finished_good_rows]
    )
    return {
        "status": status,
        "fa_order_no": fa_order_no,
        "fa_part_no": fa_part_no,
        "pcba_order_no": pcba_order_no,
        "pcba_part_no": pcba_part_no or "",
        "link_resolution_source": link_resolution_source,
        "genealogy_resolution": genealogy,
        "identity_chain_status": identity_status,
        "packaging_status": packaging_status,
        "unit_count": unit_count,
        "summary": {
            "unit_count": unit_count,
            "panel_linked_unit_count": panel_linked,
            "housing_linked_unit_count": housing_linked,
            "customer_external_match_unit_count": customer_external_matches,
            "finished_good_internal_match_unit_count": fg_internal_matches,
            "finished_good_exact_pair_unit_count": fg_exact_matches,
            "finished_good_customer_mismatch_unit_count": fg_internal_matches - fg_exact_matches,
            "current_finished_good_unmatched_unit_count": unit_count - fg_exact_matches,
            "box_count": len(all_box_ids),
            "pallet_count": len(all_pallet_ids),
            "panel_barcode_pair_count": len(all_panel_pairs),
        },
        "unit_rows": unit_rows,
        "source_status": source_status,
        "source_errors": source_errors,
        "raw_rows": raw_rows,
        "row_count": len(raw_rows),
        "limit": limit,
        "after_internal_uid": after_internal_uid,
        "next_after_internal_uid": next_after_internal_uid,
        "continuation": {
            "strategy": "keyset",
            "cursor_column": "INTERNAL_UID",
            "after_internal_uid": after_internal_uid,
            "next_after_internal_uid": next_after_internal_uid,
            "has_more": uid_truncated,
            "safe_to_continue": safe_to_continue,
            "blocked_reason": (
                "A linked source failed; continuation would risk losing source evidence."
                if source_errors else
                "A linked source reached its 1000-row safety cap; source-level pagination is required before advancing the UID cursor."
                if source_overflow else
                "The final returned UID is blank; a stable continuation cursor cannot be formed."
                if uid_truncated and not last_internal_uid else None
            ),
            "page_exhausted": page_exhausted,
            "scope_complete": scope_complete,
            "scope_complete_note": (
                "A continuation page cannot certify reconciliation of earlier pages."
                if after_internal_uid is not None else
                "Single-page scope is exhausted."
                if scope_complete else
                "More UID rows remain; continue from next_after_internal_uid."
            ),
        },
        "page_exhausted": page_exhausted,
        "scope_complete": scope_complete,
        "history_lookup": {
            "status": "not_performed",
            "reason": (
                "FINISHED_GOOD_PS_HISTORY has no selective barcode/internal-barcode index "
                "in the historical inventory snapshot; broad history scans are not performed."
            ),
        },
        "read_only": True,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "scope_note": (
            "Unit population is the exact MES_INTERNAL_UID FA/PCBA order-pair result. "
            "Panel, housing and current finished-good records are joined only by exact barcode keys. "
            "Missing current finished-good rows do not establish unpacked, scrapped or failed disposition. "
            "No history scan or serial normalization is performed."
        ),
        "limitations": [
            "The result is one keyset page bounded by the MES_INTERNAL_UID FA/PCBA order-pair scope and requested unit limit; continue with next_after_internal_uid when safe_to_continue is true.",
            "Linked-source pages use a 1000-row safety cap; a saturated source blocks UID continuation rather than risking skipped linked rows.",
            "A terminal continuation page does not independently certify reconciliation of earlier pages; the caller must aggregate all pages before claiming scope_complete.",
            "Finished-good history is not queried because no selective barcode/internal-barcode index is documented.",
            "Station/test/rework execution history is not included; use exact internal-barcode traceability for station timelines.",
        ],
    }


def _packing_traceability_page(
    *,
    identifier_column: str,
    identifier_bind: str,
    identifier_value: str,
    limit: int,
    after_barcode: str | None,
) -> dict[str, Any]:
    """Read one exact packing page and expose a verified BARCODE keyset cursor.

    BARCODE is used as the cursor only after an exact-scope aggregate confirms
    COUNT(*) == COUNT(DISTINCT BARCODE). If the key is not unique, the page is
    returned but continuation is blocked rather than silently skipping rows.
    """
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    if after_barcode is not None and (not after_barcode or len(after_barcode) > 128):
        raise ValueError("after_barcode must be a non-empty value up to 128 characters")

    scope_binds = {identifier_bind: identifier_value}
    count_error: str | None = None
    try:
        count_rows = _rows(
            f"""SELECT COUNT(*) AS total_count,
                       COUNT(DISTINCT barcode) AS distinct_barcode_count,
                       COUNT(DISTINCT internal_barcode) AS distinct_int_barcode_count,
                       COUNT(DISTINCT barcode_box) AS total_box_count
                  FROM TRACE.FINISHED_GOOD_PS
                 WHERE {identifier_column} = :{identifier_bind}""",
            scope_binds,
            1,
            30_000,
        )
    except Exception as exc:
        count_rows = []
        count_error = type(exc).__name__
    count_row = count_rows[0] if count_rows else {}
    total_count = int(count_row.get("TOTAL_COUNT") or 0) if count_rows else None
    distinct_barcode_count = (
        int(count_row.get("DISTINCT_BARCODE_COUNT") or 0) if count_rows else None
    )
    distinct_internal_barcode_count = (
        int(count_row.get("DISTINCT_INT_BARCODE_COUNT") or 0) if count_rows else None
    )
    total_box_count = int(count_row.get("TOTAL_BOX_COUNT") or 0) if count_rows else None
    cursor_key_unique = (
        total_count is not None
        and distinct_barcode_count is not None
        and total_count == distinct_barcode_count
    )

    page_binds = {
        **scope_binds,
        "after_barcode": after_barcode,
        "row_limit": limit + 1,
    }
    page = _rows(
        f"""SELECT order_no, part_no, barcode AS customer_barcode, internal_barcode,
                  barcode_box, box_number, barcode_palette, palette_number,
                  date_of_packing, date_of_packing_palette, line_id, shift_id,
                  contract, release_no, sequence_no
             FROM TRACE.FINISHED_GOOD_PS
            WHERE {identifier_column} = :{identifier_bind}
              AND (:after_barcode IS NULL OR barcode > :after_barcode)
            ORDER BY barcode
            FETCH NEXT :row_limit ROWS ONLY""",
        page_binds,
        limit + 1,
        30_000,
    )
    has_more = len(page) > limit
    rows = page[:limit]
    next_after_barcode = (
        str(rows[-1].get("CUSTOMER_BARCODE"))
        if has_more and cursor_key_unique and rows and rows[-1].get("CUSTOMER_BARCODE") is not None
        else None
    )
    cursor_safe = cursor_key_unique and (not has_more or next_after_barcode is not None)
    page_exhausted = not has_more
    scope_complete = page_exhausted
    if has_more and not cursor_safe:
        pagination_status = "CURSOR_VALIDATION_ERROR" if count_error else "UNSAFE_CURSOR_KEY"
        scope_complete = False
    elif has_more:
        pagination_status = "CONTINUE_WITH_AFTER_BARCODE"
    else:
        pagination_status = "EXHAUSTED"

    customer_barcodes = [
        str(row.get("CUSTOMER_BARCODE")) for row in rows if row.get("CUSTOMER_BARCODE") is not None
    ]
    internal_barcodes = [
        str(row.get("INTERNAL_BARCODE")) for row in rows if row.get("INTERNAL_BARCODE") is not None
    ]
    box_barcodes = [
        str(row.get("BARCODE_BOX")) for row in rows if row.get("BARCODE_BOX") is not None
    ]
    return {
        "rows": rows,
        "row_count": len(rows),
        "unit_count": len(set(customer_barcodes)),
        "internal_barcode_count": len(set(internal_barcodes)),
        "box_count": len(set(box_barcodes)),
        "reported_total_count": total_count,
        "reported_distinct_barcode_count": distinct_barcode_count,
        "reported_distinct_internal_barcode_count": distinct_internal_barcode_count,
        "reported_total_box_count": total_box_count,
        "count_error": count_error,
        "cursor_key": "BARCODE",
        "cursor_key_unique": cursor_key_unique,
        "after_barcode": after_barcode,
        "next_after_barcode": next_after_barcode,
        "has_more": has_more,
        "pagination_status": pagination_status,
        "page_exhausted": page_exhausted,
        "scope_complete": scope_complete,
        "limit": limit,
    }


def box_traceability(
    box_barcode: str,
    limit: int = 250,
    after_barcode: str | None = None,
) -> dict[str, Any]:
    """Return exact unit-level packing rows for a box with safe keyset continuation."""
    if not box_barcode or len(box_barcode) > 128:
        raise ValueError("box_barcode is required and must be at most 128 characters")
    result = _packing_traceability_page(
        identifier_column="barcode_box",
        identifier_bind="box_barcode",
        identifier_value=box_barcode,
        limit=limit,
        after_barcode=after_barcode,
    )
    return {
        "box_barcode": box_barcode,
        "source": "TRACE.FINISHED_GOOD_PS.BARCODE_BOX",
        **result,
        "scope_note": "Exact box key; one row per packed unit. BARCODE keyset continuation is allowed only after uniqueness is verified for this exact box scope.",
    }


def pallet_traceability(
    pallet_barcode: str,
    limit: int = 250,
    after_barcode: str | None = None,
) -> dict[str, Any]:
    """Return exact unit/box membership for a pallet with safe keyset continuation."""
    if not pallet_barcode or len(pallet_barcode) > 128:
        raise ValueError("pallet_barcode is required and must be at most 128 characters")
    result = _packing_traceability_page(
        identifier_column="barcode_palette",
        identifier_bind="pallet_barcode",
        identifier_value=pallet_barcode,
        limit=limit,
        after_barcode=after_barcode,
    )
    return {
        "pallet_barcode": pallet_barcode,
        "source": "TRACE.FINISHED_GOOD_PS.BARCODE_PALETTE",
        **result,
        "scope_note": "Exact pallet key; one row per packed unit. BARCODE keyset continuation is allowed only after uniqueness is verified for this exact pallet scope.",
    }


# MES serial semantic discovery is intentionally dictionary-driven. No FK assumptions.
_IDENTIFIER_HINTS = (
    "SERIAL", "BARCODE", "UNIT", "PANEL", "PALLET", "ORDER", "LOT", "BATCH",
    "HU", "CARTON", "BOX", "PACKAGE", "PACK", "HOUSING", "PCB", "PARENT",
    "CHILD", "COMPONENT", "MATERIAL", "PART", "PRODUCT", "GSID", "PS",
)
_EXCLUDED_SAMPLE_TYPES = {"CLOB", "NCLOB", "LONG", "LONG RAW", "BFILE"}
_EXCLUDED_COLUMN_HINTS = (
    "RESULT_DATA", "PAYLOAD", "MESSAGE", "COMMENT", "REMARK", "DESCRIPTION",
    "USER", "EMPLOYEE", "OPERATOR", "EMAIL", "PHONE", "ADDRESS", "PASSWORD",
    "TOKEN", "JSON", "XML", "RAW_DATA",
)


def _stable_mask(value: Any) -> str:
    """Keyed stable pseudonym so equal identifiers match without exposing raw values."""
    import hashlib
    import hmac

    key = os.getenv("MES_MCP_PSEUDONYM_KEY")
    if not key:
        raise RuntimeError("Set MES_MCP_PSEUDONYM_KEY to pseudonymize MES identifiers")
    digest = hmac.new(
        key.encode("utf-8"),
        str(value).encode("utf-8", errors="replace"),
        hashlib.sha256,
    ).hexdigest()[:16]
    return f"ID_{digest}"


def semantic_objects(owner: str = "TRACE", limit: int = 100) -> dict[str, Any]:
    """Discover likely serial/link/order/history objects from dictionary names."""
    schema = _schema(owner)
    if schema != "TRACE":
        raise ValueError("MES serial semantic discovery is scoped to TRACE")
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    rows = _rows(
        """SELECT owner, object_name, object_type
           FROM all_objects
           WHERE owner = :owner
             AND object_type IN ('TABLE', 'VIEW', 'MATERIALIZED VIEW')
             AND (
                 object_name LIKE '%MES_SERIAL%'
                 OR object_name LIKE '%HISTORY%'
                 OR object_name LIKE '%LINK%'
                 OR object_name LIKE '%ORDER%'
                 OR object_name LIKE '%FINISH%'
                 OR object_name LIKE '%PALLET%'
                 OR object_name LIKE '%HOUSING%'
                 OR object_name LIKE '%PCB%'
             )
           ORDER BY CASE WHEN object_name LIKE '%MES_SERIAL%' THEN 0 ELSE 1 END,
                    object_name""",
        {"owner": schema}, min(limit, 250),
    )
    rows = [
        row for row in rows
        if not str(row.get("OBJECT_NAME", "")).upper().startswith(
            ("APEX", "WWV_", "WWV_FLOW", "FLOWS_")
        )
    ]
    return {
        "owner": schema,
        "count": len(rows),
        "objects": rows,
        "semantics": {
            "MES_SERIAL": "administrator-confirmed central Unit/Serial family",
            "station_links": "business links between product levels; exact mappings require data verification",
            "order_links": "many-to-many: one lower-level order may feed multiple higher-level orders and one higher-level order may consume multiple lower-level orders",
            "history": "preserves records removed from current/main tables; inspect history to reconstruct prior state",
            "confirmed_removal_cases": [
                "housing/PCB separation deletes the current housing-barcode link",
                "carton cancellation or unit removal deletes the Finish Good PS row",
                "pallet cancellation deletes the pallet-column value",
            ],
        },
        "evidence_status": "object-name discovery only; not proof of relationships",
    }


def semantic_sample(owner: str, table_name: str, limit: int = 20) -> dict[str, Any]:
    """Sample a dictionary-discovered semantic object; pseudonymize identifier values."""
    schema = _schema(owner)
    table = table_name.upper()
    if not _IDENTIFIER.fullmatch(table):
        raise ValueError("Invalid Oracle object identifier")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    allowed = semantic_objects(schema, 250)["objects"]
    if table not in {str(row["OBJECT_NAME"]) for row in allowed}:
        raise ValueError("Object is not in the semantic discovery allowlist")

    metadata = columns(table, schema)
    safe_columns = [
        row for row in metadata
        if str(row.get("DATA_TYPE", "")).upper() not in _EXCLUDED_SAMPLE_TYPES
        and (
            str(row.get("DATA_TYPE", "")).upper() == "BLOB"
            or not any(
                hint in str(row.get("COLUMN_NAME", "")).upper()
                for hint in _EXCLUDED_COLUMN_HINTS
            )
        )
    ]
    omitted_columns = [
        str(row.get("COLUMN_NAME", ""))
        for row in metadata
        if row not in safe_columns
    ]
    if not safe_columns:
        return {
            "owner": schema, "table": table, "columns": metadata, "rows": [],
            "omitted_columns": omitted_columns,
            "warning": "No scalar columns available for safe sampling",
        }

    selected = [str(row["COLUMN_NAME"]) for row in safe_columns]
    # Column names came from ALL_TAB_COLUMNS and are still validated before interpolation.
    if any(not _IDENTIFIER.fullmatch(name) for name in selected):
        raise ValueError("Unsafe column metadata returned by Oracle")
    projection = ", ".join(f'"{name}"' for name in selected)
    temporal_columns = [
        str(row["COLUMN_NAME"]) for row in metadata
        if (str(row.get("DATA_TYPE", "")).upper() == "DATE"
            or str(row.get("DATA_TYPE", "")).upper().startswith("TIMESTAMP"))
        and _IDENTIFIER.fullmatch(str(row.get("COLUMN_NAME", "")))
    ]
    priority = ("INPUT_DATE", "EVENT_TIME", "CREATE_DATE", "CREATED_DATE", "UPDATE_DATE",
                "UPDATED_DATE", "MODIFY_DATE", "LAST_UPDATE_DATE", "ERDAT", "AEDAT")
    ordering_column = next(
        (name for hint in priority for name in temporal_columns if name.upper() == hint),
        temporal_columns[0] if temporal_columns else None,
    )
    ordering_basis = "temporal_column" if ordering_column else None
    if ordering_column is None:
        # No timestamp: use a deterministic indexed numeric sequence/key as a
        # recency proxy. This is an inference, not proof of wall-clock order.
        index_candidates = _rows(
            """SELECT c.column_name, c.data_type, i.uniqueness,
                      ic.index_name, ic.column_position
               FROM all_ind_columns ic
               JOIN all_indexes i
                 ON i.owner = ic.index_owner
                AND i.index_name = ic.index_name
               JOIN all_tab_columns c
                 ON c.owner = ic.table_owner
                AND c.table_name = ic.table_name
                AND c.column_name = ic.column_name
               WHERE ic.table_owner = :owner
                 AND ic.table_name = :table_name
                 AND ic.column_position = 1
                 AND c.data_type IN ('NUMBER', 'INTEGER', 'FLOAT')
               ORDER BY CASE WHEN i.uniqueness = 'UNIQUE' THEN 0 ELSE 1 END,
                        CASE
                          WHEN REGEXP_LIKE(UPPER(c.column_name), '(^|_)(ID|SEQ|SEQUENCE|NO|NUM|KEY)(_|$)') THEN 0
                          ELSE 1
                        END,
                        i.index_name""",
            {"owner": schema, "table_name": table}, 100, timeout_ms=10_000,
        )
        usable_index_candidates = [
            item for item in index_candidates
            if item.get("COLUMN_NAME")
            and _IDENTIFIER.fullmatch(str(item["COLUMN_NAME"]))
        ]
        if usable_index_candidates:
            ordering_column = str(usable_index_candidates[0]["COLUMN_NAME"])
            ordering_basis = "indexed_numeric_key_proxy"
    order_clause = f' ORDER BY "{ordering_column}" DESC NULLS LAST' if ordering_column else ""
    rows = _rows(
        f'SELECT * FROM (SELECT {projection} FROM "{schema}"."{table}"{order_clause}) WHERE ROWNUM <= :row_limit',
        {"row_limit": limit}, limit,
    )
    identifier_columns = {
        str(row["COLUMN_NAME"]) for row in safe_columns
        if any(hint in str(row["COLUMN_NAME"]).upper() for hint in _IDENTIFIER_HINTS)
    }
    blob_columns = {
        str(row["COLUMN_NAME"]).upper() for row in safe_columns
        if str(row.get("DATA_TYPE", "")).upper() == "BLOB"
    }
    masked_rows = []
    for row in rows:
        masked = {}
        for key, value in row.items():
            if value is not None and key.upper() in blob_columns:
                masked[key] = _sanitize_blob_json(value)
            elif value is not None and key.upper() in identifier_columns:
                masked[key] = _stable_mask(value)
            elif isinstance(value, bytes):
                masked[key] = f"<binary:{len(value)} bytes>"
            else:
                masked[key] = value
        masked_rows.append(masked)
    return {
        "owner": schema,
        "table": table,
        "sample_count": len(masked_rows),
        "sample_order": (
            "newest_first_by_timestamp" if ordering_basis == "temporal_column"
            else "descending_indexed_key_proxy" if ordering_basis == "indexed_numeric_key_proxy"
            else "unordered_no_temporal_or_numeric_index"
        ),
        "ordering_basis": ordering_basis or "none",
        "ordered_by": ordering_column,
        "columns": metadata,
        "omitted_columns": omitted_columns,
        "identifier_columns_pseudonymized": sorted(identifier_columns),
        "rows": masked_rows,
        "evidence_status": "bounded sample; pseudonymized identifiers; candidate evidence only",
        "warning": "Do not infer a relationship from column names alone. Compare stable pseudonyms, station/process context, order semantics, and history.",
    }


def semantic_overlap(
    owner: str, table_a: str, table_b: str, limit: int = 100
) -> dict[str, Any]:
    """Compare stable identifier pseudonyms across bounded samples of two objects."""
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    left = semantic_sample(owner, table_a, limit)
    right = semantic_sample(owner, table_b, limit)
    left_columns = set(left["identifier_columns_pseudonymized"])
    right_columns = set(right["identifier_columns_pseudonymized"])
    matches = []
    for left_column in sorted(left_columns):
        left_values = {
            str(row[left_column]) for row in left["rows"]
            if row.get(left_column) is not None
        }
        if not left_values:
            continue
        for right_column in sorted(right_columns):
            right_values = {
                str(row[right_column]) for row in right["rows"]
                if row.get(right_column) is not None
            }
            overlap = sorted(left_values & right_values)
            if overlap:
                matches.append({
                    "column_a": left_column,
                    "column_b": right_column,
                    "distinct_sample_values_a": len(left_values),
                    "distinct_sample_values_b": len(right_values),
                    "overlap_count": len(overlap),
                    "overlap_ratio_min_sample": round(
                        len(overlap) / min(len(left_values), len(right_values)), 4
                    ),
                    "matching_pseudonyms": overlap[:20],
                })
    matches.sort(key=lambda item: (-item["overlap_count"], item["column_a"], item["column_b"]))
    return {
        "owner": owner.upper(),
        "table_a": left["table"],
        "table_b": right["table"],
        "sample_limit_per_table": limit,
        "matches": matches,
        "evidence_status": "sample-level value overlap; candidate semantic relationship only",
        "warning": "A sample overlap does not prove a key, direction, cardinality, or business relationship. Validate station/process context, order levels, timestamps, and history records.",
    }


def semantic_column_candidates(
    owner: str, table_a: str, table_b: str
) -> dict[str, Any]:
    """Compare dictionary columns to propose candidate joins, never declare keys."""
    schema = _schema(owner)
    if schema != "TRACE":
        raise ValueError("MES semantic comparison is scoped to TRACE")
    discovered = {
        str(row["OBJECT_NAME"])
        for row in semantic_objects(schema, 250)["objects"]
    }
    left_name, right_name = table_a.upper(), table_b.upper()
    if left_name not in discovered or right_name not in discovered:
        raise ValueError("Both objects must be present in semantic discovery")
    left = columns(left_name, schema)
    right = columns(right_name, schema)
    left_by_name = {str(row["COLUMN_NAME"]).upper(): row for row in left}
    right_by_name = {str(row["COLUMN_NAME"]).upper(): row for row in right}
    candidates = []
    for name in sorted(left_by_name.keys() & right_by_name.keys()):
        a, b = left_by_name[name], right_by_name[name]
        a_type, b_type = str(a.get("DATA_TYPE", "")).upper(), str(b.get("DATA_TYPE", "")).upper()
        candidates.append({
            "column_a": name,
            "column_b": name,
            "match": "exact_name",
            "data_type_a": a_type,
            "data_type_b": b_type,
            "type_compatible": a_type == b_type or {a_type, b_type} <= {"VARCHAR2", "CHAR", "NVARCHAR2", "NCHAR"},
            "identifier_like": any(hint in name for hint in _IDENTIFIER_HINTS),
        })
    return {
        "owner": schema,
        "table_a": left_name,
        "table_b": right_name,
        "candidate_columns": candidates,
        "evidence_status": "dictionary name/type comparison only; candidate joins, not verified relationships",
        "warning": "Confirm value overlap, station/process meaning, order-level direction and history before assigning a relationship.",
    }


def materialized_view_ddl(owner: str, view_name: str) -> dict[str, Any]:
    """Return Oracle's authoritative DDL for an allowlisted materialized view."""
    schema = _schema(owner)
    name = view_name.upper()
    if not _IDENTIFIER.fullmatch(name):
        raise ValueError("Invalid Oracle object identifier")
    if schema not in {"TRACE", "LINECONTROL"}:
        raise ValueError("DDL extraction is supported only for local MES schemas")
    found = _rows(
        "SELECT owner, mview_name, refresh_mode, refresh_method, compile_state "
        "FROM all_mviews WHERE owner = :owner AND mview_name = :name",
        {"owner": schema, "name": name}, 1, timeout_ms=10_000,
    )
    if not found:
        raise ValueError("Materialized view was not found in ALL_MVIEWS")
    ddl_rows = _rows(
        "SELECT DBMS_METADATA.GET_DDL('MATERIALIZED_VIEW', :name, :owner) AS DDL FROM dual",
        {"name": name, "owner": schema}, 1, timeout_ms=20_000,
    )
    if not ddl_rows or not ddl_rows[0].get("DDL"):
        raise RuntimeError("Oracle returned no materialized-view DDL")
    return {"metadata": found[0], "ddl": ddl_rows[0]["DDL"], "source": "DBMS_METADATA.GET_DDL"}


def _sanitize_blob_json(value: Any) -> Any:
    """Redact sensitive JSON keys and pseudonymize MES identifiers recursively."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            upper = str(key).upper()
            if any(hint in upper for hint in _EXCLUDED_COLUMN_HINTS):
                cleaned[str(key)] = "[REDACTED]"
            elif item is not None and any(hint in upper for hint in _IDENTIFIER_HINTS):
                cleaned[str(key)] = _stable_mask(item)
            else:
                cleaned[str(key)] = _sanitize_blob_json(item)
        return cleaned
    if isinstance(value, list):
        return [_sanitize_blob_json(item) for item in value]
    return value


def schema_inventory(owner: str, sample_limit: int = 3, max_objects: int = 500) -> dict[str, Any]:
    """Inventory every non-APEX table/MV in a local MES schema with bounded samples."""
    schema = _schema(owner)
    if schema not in {"TRACE", "LINECONTROL"}:
        raise ValueError("Full inventory is limited to local TRACE and LINECONTROL schemas")
    if not 1 <= sample_limit <= 5 or not 1 <= max_objects <= 1000:
        raise ValueError("sample_limit must be 1..5 and max_objects must be 1..1000")
    objects = _rows(
        """SELECT owner, object_name,
                  CASE WHEN MAX(CASE WHEN object_type = 'MATERIALIZED VIEW' THEN 1 ELSE 0 END) = 1
                       THEN 'MATERIALIZED VIEW' ELSE 'TABLE' END AS object_type
           FROM all_objects
           WHERE owner = :owner
             AND object_type IN ('TABLE', 'MATERIALIZED VIEW')
             AND object_name NOT LIKE 'APEX%'
             AND object_name NOT LIKE 'WWV!_%' ESCAPE '!'
             AND object_name NOT LIKE 'FLOWS!_%' ESCAPE '!'
           GROUP BY owner, object_name
           ORDER BY object_name""",
        {"owner": schema}, max_objects,
    )
    index_rows = _rows(
        """SELECT ic.table_name, i.index_name, i.uniqueness,
                  ic.column_name, ic.column_position
           FROM all_indexes i
           JOIN all_ind_columns ic
             ON ic.index_owner = i.owner AND ic.index_name = i.index_name
            AND ic.table_owner = i.table_owner AND ic.table_name = i.table_name
           WHERE i.table_owner = :owner
           ORDER BY ic.table_name, i.index_name, ic.column_position""",
        {"owner": schema}, 1000,
    )
    constraint_rows = _rows(
        """SELECT c.table_name, c.constraint_name, c.constraint_type, c.status,
                  c.r_constraint_name, cc.column_name, cc.position
           FROM all_constraints c
           LEFT JOIN all_cons_columns cc
             ON cc.owner = c.owner AND cc.constraint_name = c.constraint_name
            AND cc.table_name = c.table_name
           WHERE c.owner = :owner
             AND c.constraint_type IN ('P', 'U', 'R', 'C')
           ORDER BY c.table_name, c.constraint_name, cc.position""",
        {"owner": schema}, 1000,
    )
    table_comments = _rows(
        "SELECT table_name, comments FROM all_tab_comments WHERE owner = :owner",
        {"owner": schema}, 1000,
    )
    table_stats = _rows(
        """SELECT table_name, num_rows, blocks, avg_row_len, last_analyzed,
                  temporary, partitioned
           FROM all_tables WHERE owner = :owner""",
        {"owner": schema}, 1000,
    )
    column_comments = _rows(
        "SELECT table_name, column_name, comments FROM all_col_comments WHERE owner = :owner",
        {"owner": schema}, 1000,
    )
    indexes_by_table: dict[str, dict[str, Any]] = {}
    for item in index_rows:
        key = str(item["TABLE_NAME"]) + ":" + str(item["INDEX_NAME"])
        entry = indexes_by_table.setdefault(key, {
            "index_name": item["INDEX_NAME"], "uniqueness": item["UNIQUENESS"], "columns": []
        })
        entry["columns"].append({
            "position": item["COLUMN_POSITION"], "column_name": item["COLUMN_NAME"]
        })
    indexes_by_table_name: dict[str, list[dict[str, Any]]] = {}
    for key, item in indexes_by_table.items():
        table_key = key.split(":", 1)[0]
        indexes_by_table_name.setdefault(table_key, []).append(item)
    constraints_by_table: dict[str, dict[str, Any]] = {}
    for item in constraint_rows:
        key = str(item["TABLE_NAME"])
        entry = constraints_by_table.setdefault(key + ":" + str(item["CONSTRAINT_NAME"]), {
            "constraint_name": item["CONSTRAINT_NAME"],
            "constraint_type": item["CONSTRAINT_TYPE"], "status": item["STATUS"],
            "references_constraint": item["R_CONSTRAINT_NAME"], "columns": []
        })
        if item.get("COLUMN_NAME"):
            entry["columns"].append({
                "position": item["POSITION"], "column_name": item["COLUMN_NAME"]
            })
    constraints_by_table_name: dict[str, list[dict[str, Any]]] = {}
    for key, item in constraints_by_table.items():
        table_key = key.split(":", 1)[0]
        constraints_by_table_name.setdefault(table_key, []).append(item)
    table_comment_by_name = {str(item["TABLE_NAME"]): item.get("COMMENTS") for item in table_comments}
    table_stats_by_name = {str(item["TABLE_NAME"]): item for item in table_stats}
    column_comments_by_table: dict[str, dict[str, Any]] = {}
    for item in column_comments:
        if item.get("COMMENTS"):
            column_comments_by_table.setdefault(str(item["TABLE_NAME"]), {})[
                str(item["COLUMN_NAME"])
            ] = item["COMMENTS"]
    inventory = []
    for obj in objects:
        name = str(obj["OBJECT_NAME"]).upper()
        if not _IDENTIFIER.fullmatch(name):
            continue
        meta = columns(name, schema)
        safe_meta = [
            col for col in meta
            if str(col.get("DATA_TYPE", "")).upper() not in {"LONG", "LONG RAW", "BFILE", "CLOB", "NCLOB"}
            and (
                str(col.get("DATA_TYPE", "")).upper() == "BLOB"
                or not any(
                    hint in str(col.get("COLUMN_NAME", "")).upper()
                    for hint in _EXCLUDED_COLUMN_HINTS
                )
            )
        ]
        projection_names = [str(col["COLUMN_NAME"]) for col in safe_meta]
        # Broad inventory samples are intentionally cheap and bounded.
        # Use semantic_sample for latest-first timestamp/index ordering.
        ordering_column = None
        ordering_basis = None
        if not projection_names:
            sample_rows = []
        else:
            projection = ", ".join(
                '"' + col.replace('"', '""') + '"' for col in projection_names
            )
            sample_sql = (
                f'SELECT {projection} FROM "{schema}"."{name}" '
                "WHERE ROWNUM <= :sample_limit"
            )
            sample_error = None
            try:
                sample_rows = _rows(
                    sample_sql, {"sample_limit": sample_limit}, sample_limit, timeout_ms=3_000,
                )
            except Exception as exc:
                sample_rows = []
                sample_error = type(exc).__name__
        if not projection_names:
            sample_error = None
        identifier_columns = {
            str(col["COLUMN_NAME"]).upper() for col in safe_meta
            if any(hint in str(col["COLUMN_NAME"]).upper() for hint in _IDENTIFIER_HINTS)
        }
        blob_columns = {
            str(col["COLUMN_NAME"]).upper() for col in safe_meta
            if str(col.get("DATA_TYPE", "")).upper() == "BLOB"
        }
        samples = []
        for raw_row in sample_rows:
            row = {}
            for key, value in raw_row.items():
                if value is not None and key.upper() in blob_columns:
                    row[key] = _sanitize_blob_json(value)
                elif value is not None and key.upper() in identifier_columns:
                    row[key] = _stable_mask(value)
                else:
                    row[key] = value
            samples.append(row)
        inventory.append({
            **obj,
            "table_comment": table_comment_by_name.get(name),
            "table_stats": table_stats_by_name.get(name),
            "columns": meta,
            "column_comments": column_comments_by_table.get(name, {}),
            "indexes": indexes_by_table_name.get(name, []),
            "constraints": constraints_by_table_name.get(name, []),
            "sample_order": "unordered_bounded_inventory_sample",
            "ordering_basis": ordering_basis or "none",
            "ordered_by": ordering_column,
            "sample_query_status": sample_error or "ok",
            "sample_count": len(samples),
            "samples": samples,
            "identifier_columns_pseudonymized": sorted(identifier_columns),
            "omitted_columns": [
                str(col["COLUMN_NAME"]) for col in meta if col not in safe_meta
            ],
        })
    return {
        "owner": schema,
        "object_count_returned": len(inventory),
        "object_count_discovered": len(objects),
        "sample_limit_per_object": sample_limit,
        "apex_objects_excluded": True,
        "objects": inventory,
        "warning": "Each sample reports whether it is ordered by an indexed timestamp, an indexed numeric-key proxy, or unordered. Slow ordered reads fall back to a bounded unordered sample and record the query status. Identifier-like values are pseudonymized.",
    }


def connection_status() -> dict[str, Any]:
    """Report configuration readiness and database connectivity without returning secret values."""
    required = ("DB_HOST", "DB_SERVICE", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]

    # If configuration is missing, don't probe the database.
    if missing:
        return {
            "oracle_driver_available": importlib.util.find_spec("oracledb") is not None,
            "connection_configured": False,
            "missing_settings": sorted(missing),
            "pseudonym_key_configured": bool(os.getenv("MES_MCP_PSEUDONYM_KEY")),
            "secrets_exposed": False,
            "database_reachable": False,
            "dual_probe": None,
        }

    # Configuration present — verify oracledb driver is available.
    if importlib.util.find_spec("oracledb") is None:
        return {
            "oracle_driver_available": False,
            "connection_configured": True,
            "missing_settings": [],
            "pseudonym_key_configured": bool(os.getenv("MES_MCP_PSEUDONYM_KEY")),
            "secrets_exposed": False,
            "database_reachable": False,
            "dual_probe": None,
        }

    # Both config and driver present — perform the dual probe.
    try:
        rows = _rows(
            "SELECT * FROM dual",
            limit=1,
            timeout_ms=5000,
        )
        return {
            "oracle_driver_available": True,
            "connection_configured": True,
            "missing_settings": [],
            "pseudonym_key_configured": bool(os.getenv("MES_MCP_PSEUDONYM_KEY")),
            "secrets_exposed": False,
            "database_reachable": True,
            "dual_probe": {"success": True, "rows": rows},
        }
    except Exception as exc:
        # Sanitize the error message — redact password/secret-like values.
        error_message = str(exc)
        error_message = re.sub(
            r"(password\s*[=:]\s*)\S+",
            r"\1[REDACTED]",
            error_message,
            flags=re.IGNORECASE,
        )
        error_message = re.sub(
            r"(secret[s]?\s*[=:]\s*)\S+",
            r"\1[REDACTED]",
            error_message,
            flags=re.IGNORECASE,
        )
        # Retain the original ORA error code if present.
        ora_match = re.search(r"ORA-\d{5}", error_message)
        ora_code = f"{ora_match.group(0)}: " if ora_match else ""
        return {
            "oracle_driver_available": True,
            "connection_configured": True,
            "missing_settings": [],
            "pseudonym_key_configured": bool(os.getenv("MES_MCP_PSEUDONYM_KEY")),
            "secrets_exposed": False,
            "database_reachable": False,
            "dual_probe": {"success": False, "error": f"{ora_code}{error_message}"},
        }


# ---------------------------------------------------------------------------
# Daily production report (FG packing + SMT panel output) and delivery.
# MES day/shift definition: 06:00 -> 06:00 (see TRACE.V_FG_LINE_OUPUT).
# Output tables are fixed identifiers, so no user value reaches SQL text.
# ---------------------------------------------------------------------------
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FG_REPORT_SQL = """
SELECT f.line_id, l.line_description AS line_name, f.order_no, f.part_no,
       COUNT(*) AS units, COUNT(DISTINCT f.barcode_box) AS boxes
  FROM TRACE.FINISHED_GOOD_PS f
  LEFT JOIN TRACE.LINE l ON f.line_id = l.line_id
 WHERE f.date_of_packing >= :w_from AND f.date_of_packing < :w_to
 GROUP BY f.line_id, l.line_description, f.order_no, f.part_no
"""
_SMD_REPORT_SQL = """
SELECT s.line_id, l.line_description AS line_name,
       COUNT(*) AS panels, COUNT(DISTINCT s.order_no) AS orders
  FROM TRACE.SEMI_GOOD_SMD s
  LEFT JOIN TRACE.LINE l ON s.line_id = l.line_id
 WHERE s.date_of_packing >= :w_from AND s.date_of_packing < :w_to
 GROUP BY s.line_id, l.line_description
"""


def _mes_shift_window(report_date: str) -> tuple[datetime.datetime, datetime.datetime]:
    """Return the MES 06:00->06:00 window for a report date."""
    if not report_date or not _DATE_RE.match(report_date):
        raise ValueError("report_date is required as YYYY-MM-DD")
    day = datetime.datetime.strptime(report_date, "%Y-%m-%d")
    w_from = day.replace(hour=6, minute=0, second=0, microsecond=0)
    return w_from, w_from + datetime.timedelta(days=1)


def _group_rows(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    buckets: dict[Any, dict[str, Any]] = {}
    is_fg = any("UNITS" in row for row in rows)
    for row in rows:
        bucket = buckets.setdefault(row.get(key), {key: row.get(key)})
        line_name = row.get("LINE_NAME")
        if line_name and not bucket.get("line_name"):
            bucket["line_name"] = line_name
        if is_fg:
            if key == "ORDER_NO":
                bucket["part_no"] = row.get("PART_NO")
            bucket["units"] = bucket.get("units", 0) + int(row.get("UNITS") or 0)
            bucket["boxes"] = bucket.get("boxes", 0) + int(row.get("BOXES") or 0)
        else:
            bucket["panels"] = bucket.get("panels", 0) + int(row.get("PANELS") or 0)
            bucket["orders"] = max(bucket.get("orders", 0), int(row.get("ORDERS") or 0))
    return sorted(buckets.values(), key=lambda item: -(item.get("units") or item.get("panels") or 0))


_ROUTE_TEST_TABLES = {
    "DATA_ATE": "ATE",
    "DATA_ATE_PRE_POTTING": "PRE-POTTING",
}


def _route_flag(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _route_test_sources_by_part(
    part_numbers: list[str], row_limit: int = 999,
) -> dict[str, Any]:
    """Resolve ATE-related route applicability from the station dictionary.

    ROUTING.STATION_ID references ROUTING_STATION.IDX.  The dictionary contract
    is independent of ROUTING.CONTRACT, so the join must not include contract.
    """
    parts = sorted({str(value).strip() for value in part_numbers if str(value).strip()})
    if not parts:
        return {
            "source": "TRACE.ROUTING + TRACE.ROUTING_STATION",
            "join": "ROUTING.STATION_ID = ROUTING_STATION.IDX",
            "row_count": 0,
            "row_limit": row_limit,
            "page_exhausted": True,
            "scope_complete": True,
            "error": None,
            "by_part": {},
        }

    binds = {f"part_{index}": part for index, part in enumerate(parts)}
    predicate = " OR ".join(
        f"r.part_no = :part_{index}" for index in range(len(parts))
    )
    sql = f"""SELECT r.part_no, r.contract, r.revision,
                     r.order_station, r.idx AS route_idx, r.station_id,
                     rs.contract AS station_contract, rs.idx AS station_idx,
                     rs.station_name, rs.table_name AS station_table_name,
                     rs.area, rs.fp_calculate, rs.collect_data_flag
                FROM TRACE.ROUTING r
                LEFT JOIN TRACE.ROUTING_STATION rs
                  ON rs.idx = r.station_id
               WHERE {predicate}
               ORDER BY r.part_no, r.revision DESC NULLS LAST,
                        r.order_station, r.idx"""
    try:
        fetched = _rows(sql, binds, row_limit + 1, timeout_ms=90_000)
    except Exception as exc:
        return {
            "source": "TRACE.ROUTING + TRACE.ROUTING_STATION",
            "join": "ROUTING.STATION_ID = ROUTING_STATION.IDX",
            "row_count": 0,
            "row_limit": row_limit,
            "page_exhausted": False,
            "scope_complete": False,
            "error": type(exc).__name__,
            "by_part": {
                part: {
                    "part_no": part,
                    "status": "query_error",
                    "route_row_count": 0,
                    "applicable_ate_fpy_sources": [],
                    "collection_only_sources": [],
                    "page_exhausted": False,
                    "scope_complete": False,
                }
                for part in parts
            },
        }

    truncated = len(fetched) > row_limit
    rows = fetched[:row_limit]
    by_part: dict[str, dict[str, Any]] = {}
    for part in parts:
        part_rows = [
            row for row in rows
            if str(row.get("PART_NO") or "").strip() == part
        ]
        if not part_rows:
            by_part[part] = {
                "part_no": part,
                "status": "no_route_rows",
                "route_row_count": 0,
                "revisions": [],
                "applicable_ate_fpy_sources": [],
                "collection_only_sources": [],
                "station_mappings": [],
                "page_exhausted": not truncated,
                "scope_complete": False,
            }
            continue

        mapping_complete = True
        revision_rules: dict[str, dict[str, set[str]]] = {}
        station_mappings: dict[tuple[Any, ...], dict[str, Any]] = {}
        for row in part_rows:
            revision = str(row.get("REVISION") if row.get("REVISION") is not None else "<null>")
            station_name = str(row.get("STATION_NAME") or "").strip()
            table_name = str(row.get("STATION_TABLE_NAME") or "").strip().upper()
            station_idx = row.get("STATION_IDX")
            if station_idx is None or not station_name or not table_name:
                mapping_complete = False

            rules = revision_rules.setdefault(
                revision, {"fpy": set(), "collection_only": set()}
            )
            if table_name in _ROUTE_TEST_TABLES:
                fp_calculate = _route_flag(row.get("FP_CALCULATE"))
                collect_data_flag = _route_flag(row.get("COLLECT_DATA_FLAG"))
                if fp_calculate is None or collect_data_flag is None:
                    mapping_complete = False
                elif fp_calculate == 1:
                    rules["fpy"].add(table_name)
                elif collect_data_flag == 1:
                    rules["collection_only"].add(table_name)

            key = (
                row.get("STATION_ID"), station_name, table_name,
                _route_flag(row.get("FP_CALCULATE")),
                _route_flag(row.get("COLLECT_DATA_FLAG")),
                row.get("STATION_CONTRACT"), station_idx,
            )
            station_mappings[key] = {
                "station_id": row.get("STATION_ID"),
                "station_name": station_name or None,
                "source_table": table_name or None,
                "fp_calculate": _route_flag(row.get("FP_CALCULATE")),
                "collect_data_flag": _route_flag(row.get("COLLECT_DATA_FLAG")),
                "station_contract": row.get("STATION_CONTRACT"),
                "station_idx": station_idx,
            }

        revision_signatures = {
            (
                tuple(sorted(rule["fpy"])),
                tuple(sorted(rule["collection_only"])),
            )
            for rule in revision_rules.values()
        }
        revision_ambiguous = len(revision_signatures) > 1
        fpy_sources = sorted({
            source for rule in revision_rules.values() for source in rule["fpy"]
        })
        collection_sources = sorted({
            source
            for rule in revision_rules.values()
            for source in rule["collection_only"]
        })
        unsupported_sources = (
            set(fpy_sources) - {"DATA_ATE"}
            | set(collection_sources) - {"DATA_ATE_PRE_POTTING", "DATA_ATE"}
        )
        part_complete = (
            not truncated
            and mapping_complete
            and not revision_ambiguous
            and not unsupported_sources
        )
        by_part[part] = {
            "part_no": part,
            "status": "mapped" if part_complete else "partial",
            "route_row_count": len(part_rows),
            "revisions": sorted(revision_rules),
            "applicable_ate_fpy_sources": fpy_sources,
            "collection_only_sources": collection_sources,
            "station_mappings": list(station_mappings.values()),
            "revision_source_rules": {
                revision: {
                    "fpy_sources": sorted(rule["fpy"]),
                    "collection_only_sources": sorted(rule["collection_only"]),
                }
                for revision, rule in revision_rules.items()
            },
            "revision_ambiguous": revision_ambiguous,
            "unsupported_sources": sorted(unsupported_sources),
            "page_exhausted": not truncated,
            "scope_complete": part_complete,
        }

    return {
        "source": "TRACE.ROUTING + TRACE.ROUTING_STATION",
        "join": "ROUTING.STATION_ID = ROUTING_STATION.IDX",
        "row_count": len(rows),
        "row_limit": row_limit,
        "page_exhausted": not truncated,
        "scope_complete": (
            not truncated and all(item["scope_complete"] for item in by_part.values())
        ),
        "error": None,
        "by_part": by_part,
    }


def _station_data_presence_by_mapped_orders(
    source_table: str, target_order_no: str, part_no: str,
) -> dict[str, Any]:
    """Return collection-only source presence without calculating FPY."""
    if source_table not in {"DATA_ATE_PRE_POTTING", "DATA_ATE"}:
        raise ValueError("Unsupported collection-only station source")
    if not target_order_no or len(str(target_order_no)) > 40:
        raise ValueError("target_order_no is required and must be at most 40 characters")
    if not part_no or len(str(part_no)) > 40:
        raise ValueError("part_no is required and must be at most 40 characters")

    query_limit = 500
    source_errors: list[dict[str, str]] = []
    mapping_error: str | None = None
    try:
        mapped_page = _rows(
            """SELECT DISTINCT parent_order, child_order, link_source
                 FROM (
                   SELECT order_no AS parent_order, child_order_no AS child_order,
                          'LINK_ORDER_PCB' AS link_source
                     FROM TRACE.LINK_ORDER_PCB WHERE order_no = :order_no
                   UNION ALL
                   SELECT order_no AS parent_order, child_order_no AS child_order,
                          'LINK_ORDER_PCB' AS link_source
                     FROM TRACE.LINK_ORDER_PCB WHERE child_order_no = :order_no
                 ) ORDER BY parent_order, child_order""",
            {"order_no": target_order_no},
            query_limit + 1,
            30_000,
        )
    except Exception as exc:
        mapped_page = []
        mapping_error = type(exc).__name__
    mapping_truncated = len(mapped_page) > query_limit
    mapped = mapped_page[:query_limit]
    orders = {str(target_order_no)}
    for edge in mapped:
        orders.add(str(edge["PARENT_ORDER"]))
        orders.add(str(edge["CHILD_ORDER"]))

    results: list[dict[str, Any]] = []
    for order in sorted(orders):
        try:
            page = _rows(
                f"""SELECT order_no, part_no,
                           COUNT(*) AS event_rows,
                           COUNT(DISTINCT barcode) AS distinct_units,
                           COUNT(DISTINCT machine_id) AS machine_count,
                           MIN(input_date) AS first_input,
                           MAX(input_date) AS last_input
                      FROM TRACE.{source_table}
                     WHERE order_no = :order_no AND part_no = :part_no
                     GROUP BY order_no, part_no""",
                {"order_no": order, "part_no": part_no},
                2,
                30_000,
            )
            truncated = len(page) > 1
            rows = page[:1]
            data = rows[0] if rows else None
            results.append({
                "order_no": order,
                "is_target_order": order == str(target_order_no),
                "source_status": "rows" if data else "empty",
                "row_count": len(rows),
                "data": data,
                "page_exhausted": not truncated,
                "scope_complete": not truncated,
            })
        except Exception as exc:
            source_errors.append({"order_no": order, "error": type(exc).__name__})
            results.append({
                "order_no": order,
                "is_target_order": order == str(target_order_no),
                "source_status": "error",
                "row_count": 0,
                "data": None,
                "page_exhausted": False,
                "scope_complete": False,
            })

    target_result = next(
        (item for item in results if item["is_target_order"]),
        {
            "order_no": str(target_order_no),
            "is_target_order": True,
            "source_status": "empty",
            "row_count": 0,
            "data": None,
            "page_exhausted": not mapping_truncated and mapping_error is None,
            "scope_complete": not mapping_truncated and mapping_error is None,
        },
    )
    mapping_complete = not mapping_truncated and mapping_error is None
    page_exhausted = mapping_complete and all(item["page_exhausted"] for item in results)
    scope_complete = mapping_complete and all(item["scope_complete"] for item in results)
    if mapping_error:
        source_errors.append({"order_no": str(target_order_no), "error": mapping_error})
    return {
        "source": f"TRACE.{source_table}",
        "target_order_no": str(target_order_no),
        "mapped_edges": mapped,
        "orders_in_scope": sorted(orders),
        "target_result": target_result,
        "results": results,
        "query_completeness": {
            "mapping": {
                "row_count": len(mapped),
                "row_limit": query_limit,
                "page_exhausted": mapping_complete,
                "scope_complete": mapping_complete,
                "error": mapping_error,
            },
            "orders": [
                {
                    "order_no": item["order_no"],
                    "row_count": item["row_count"],
                    "page_exhausted": item["page_exhausted"],
                    "scope_complete": item["scope_complete"],
                }
                for item in results
            ],
            "page_exhausted": page_exhausted,
            "scope_complete": scope_complete,
            "source_errors": source_errors,
        },
    }


def daily_production_report(report_date: str | None = None) -> dict[str, Any]:
    """Build a read-only 06:00->06:00 FG/SMT report plus separate full-SO ATE FPY context."""
    if report_date is None:
        today = _rows("SELECT to_char(sysdate, 'YYYY-MM-DD') AS today FROM dual", limit=1)
        current = datetime.datetime.strptime(today[0]["TODAY"], "%Y-%m-%d")
        report_date = (current - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    w_from, w_to = _mes_shift_window(report_date)
    binds = {"w_from": w_from, "w_to": w_to}
    query_limit = 1000

    fg_rows: list[dict[str, Any]] = []
    fg_error: str | None = None
    fg_started = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        fg_rows = _rows(_FG_REPORT_SQL, binds, limit=query_limit, timeout_ms=90_000)
    except Exception as exc:
        fg_error = type(exc).__name__
    fg_completed = datetime.datetime.now().isoformat(timespec="seconds")

    smd_rows: list[dict[str, Any]] = []
    smd_error: str | None = None
    smd_started = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        smd_rows = _rows(_SMD_REPORT_SQL, binds, limit=query_limit, timeout_ms=90_000)
    except Exception as exc:
        smd_error = type(exc).__name__
    smd_completed = datetime.datetime.now().isoformat(timespec="seconds")

    by_order = _group_rows(fg_rows, "ORDER_NO")
    by_line = _group_rows(fg_rows, "LINE_ID")
    smd_by_line = _group_rows(smd_rows, "LINE_ID")

    # ATE FPY applicability is route-driven. DATA_ATE with FP_CALCULATE=1
    # participates in ATE FPY; PRE-POTTING with FP_CALCULATE=0 is collection-only.
    fpy_order_results: list[dict[str, Any]] = []
    fpy_observations: list[dict[str, Any]] = []
    fpy_query_errors: list[dict[str, str]] = []
    fpy_orders_without_data: list[dict[str, str]] = []
    fpy_orders_not_applicable: list[dict[str, str]] = []
    fpy_collection_missing: list[dict[str, str]] = []
    fpy_completeness: list[dict[str, Any]] = []
    candidate_orders = by_order[:50]
    route_mapping = _route_test_sources_by_part([
        str(item.get("part_no") or "").strip() for item in candidate_orders
    ])
    if route_mapping.get("error"):
        fpy_query_errors.append({
            "source": "TRACE.ROUTING + TRACE.ROUTING_STATION",
            "error": str(route_mapping["error"]),
        })

    for item in candidate_orders:
        order = str(item.get("ORDER_NO") or "").strip()
        part = str(item.get("part_no") or "").strip()
        if not order or not part:
            fpy_query_errors.append({
                "order_no": order, "part_no": part,
                "error": "MissingExactOrderOrPartKey",
            })
            fpy_order_results.append({
                "order_no": order, "part_no": part,
                "source_status": "applicability_unknown",
                "row_count": 0, "station_results": [], "source_results": [],
                "applicable_ate_fpy_sources": [],
                "collection_only_sources": [],
                "status": "applicability_unknown",
            })
            fpy_completeness.append({
                "order_no": order, "part_no": part,
                "page_exhausted": False, "scope_complete": False,
            })
            continue

        route_info = route_mapping.get("by_part", {}).get(part)
        if not route_info or not route_info.get("scope_complete"):
            fpy_query_errors.append({
                "order_no": order, "part_no": part,
                "error": "RouteMappingIncomplete",
            })
            fpy_order_results.append({
                "order_no": order, "part_no": part,
                "source_status": "applicability_unknown",
                "row_count": 0, "station_results": [], "source_results": [],
                "applicable_ate_fpy_sources": [],
                "collection_only_sources": [],
                "status": "applicability_unknown",
            })
            fpy_completeness.append({
                "order_no": order, "part_no": part,
                "page_exhausted": bool(route_mapping.get("page_exhausted")),
                "scope_complete": False,
            })
            continue

        source_results: list[dict[str, Any]] = []
        generic_ate_rows: list[dict[str, Any]] = []
        source_page_flags: list[bool] = []
        source_scope_flags: list[bool] = []

        for source_table in route_info.get("applicable_ate_fpy_sources", []):
            if source_table != "DATA_ATE":
                fpy_query_errors.append({
                    "order_no": order, "part_no": part,
                    "source": f"TRACE.{source_table}",
                    "error": "UnsupportedFPYSourceMapping",
                })
                source_results.append({
                    "station": "ATE", "source": f"TRACE.{source_table}",
                    "source_status": "error", "row_count": 0,
                    "station_results": [], "page_exhausted": False,
                    "scope_complete": False,
                })
                source_page_flags.append(False)
                source_scope_flags.append(False)
                continue
            try:
                fpy_result = station_fpy_by_mapped_orders("ATE", order, part)
                target = next(
                    (
                        entry for entry in fpy_result.get("fpy_by_order", [])
                        if entry.get("is_target_order")
                    ),
                    None,
                )
                target_rows = (target or {}).get("station_results", [])
                query_completeness = fpy_result.get("query_completeness") or {}
                page_exhausted_source = bool(query_completeness.get("page_exhausted"))
                scope_complete_source = bool(query_completeness.get("scope_complete"))
                source_result = {
                    "station": "ATE",
                    "source": "TRACE.DATA_ATE",
                    "source_status": (target or {}).get("source_status", "empty"),
                    "row_count": len(target_rows),
                    "station_results": target_rows,
                    "page_exhausted": page_exhausted_source,
                    "scope_complete": scope_complete_source,
                    "query_completeness": query_completeness,
                }
                generic_ate_rows = target_rows
                if not target_rows:
                    fpy_orders_without_data.append({
                        "order_no": order, "part_no": part,
                        "source": "TRACE.DATA_ATE",
                        "station": "ATE",
                        "status": "not_found_in_required_ATE_FPY_scope",
                    })
                for row in target_rows:
                    fpy_observations.append({
                        "source": "TRACE.DATA_ATE", "station": "ATE",
                        "order_no": order, "part_no": part, **row,
                    })
                for error in query_completeness.get("source_errors", []):
                    fpy_query_errors.append({
                        "order_no": str(error.get("order_no") or order),
                        "part_no": part,
                        "source": "TRACE.DATA_ATE",
                        "error": str(error.get("error") or "QueryError"),
                    })
            except Exception as exc:
                source_result = {
                    "station": "ATE", "source": "TRACE.DATA_ATE",
                    "source_status": "error", "row_count": 0,
                    "station_results": [], "page_exhausted": False,
                    "scope_complete": False, "error": type(exc).__name__,
                }
                fpy_query_errors.append({
                    "order_no": order, "part_no": part,
                    "source": "TRACE.DATA_ATE", "error": type(exc).__name__,
                })
            source_results.append(source_result)
            source_page_flags.append(bool(source_result.get("page_exhausted")))
            source_scope_flags.append(bool(source_result.get("scope_complete")))

        for source_table in route_info.get("collection_only_sources", []):
            try:
                presence = _station_data_presence_by_mapped_orders(
                    source_table, order, part,
                )
                target_presence = presence.get("target_result") or {}
                data = target_presence.get("data") or {}
                event_rows = int(data.get("EVENT_ROWS") or 0)
                query_completeness = presence.get("query_completeness") or {}
                page_exhausted_source = bool(query_completeness.get("page_exhausted"))
                scope_complete_source = bool(query_completeness.get("scope_complete"))
                station_name = _ROUTE_TEST_TABLES.get(source_table, source_table)
                source_result = {
                    "station": station_name,
                    "source": f"TRACE.{source_table}",
                    "source_status": "rows" if event_rows else target_presence.get("source_status", "empty"),
                    "row_count": event_rows,
                    "distinct_units": int(data.get("DISTINCT_UNITS") or 0),
                    "machine_count": int(data.get("MACHINE_COUNT") or 0),
                    "first_input": data.get("FIRST_INPUT"),
                    "last_input": data.get("LAST_INPUT"),
                    "fp_calculate": 0,
                    "collect_data_flag": 1,
                    "page_exhausted": page_exhausted_source,
                    "scope_complete": scope_complete_source,
                    "query_completeness": query_completeness,
                }
                if not event_rows:
                    fpy_collection_missing.append({
                        "order_no": order, "part_no": part,
                        "source": f"TRACE.{source_table}",
                        "station": station_name,
                        "status": "not_found_in_required_collection_source",
                    })
                else:
                    fpy_observations.append({
                        "source": f"TRACE.{source_table}",
                        "station": station_name,
                        "order_no": order,
                        "part_no": part,
                        **data,
                    })
                for error in query_completeness.get("source_errors", []):
                    fpy_query_errors.append({
                        "order_no": str(error.get("order_no") or order),
                        "part_no": part,
                        "source": f"TRACE.{source_table}",
                        "error": str(error.get("error") or "QueryError"),
                    })
            except Exception as exc:
                source_result = {
                    "station": _ROUTE_TEST_TABLES.get(source_table, source_table),
                    "source": f"TRACE.{source_table}",
                    "source_status": "error", "row_count": 0,
                    "page_exhausted": False, "scope_complete": False,
                    "error": type(exc).__name__,
                }
                fpy_query_errors.append({
                    "order_no": order, "part_no": part,
                    "source": f"TRACE.{source_table}",
                    "error": type(exc).__name__,
                })
            source_results.append(source_result)
            source_page_flags.append(bool(source_result.get("page_exhausted")))
            source_scope_flags.append(bool(source_result.get("scope_complete")))

        applicable_ate_fpy_sources = route_info.get("applicable_ate_fpy_sources", [])
        collection_only_sources = route_info.get("collection_only_sources", [])
        if not applicable_ate_fpy_sources:
            fpy_orders_not_applicable.append({
                "order_no": order, "part_no": part,
                "status": "not_applicable_to_ATE_FPY",
                "reason": "Part-level route has no DATA_ATE station with FP_CALCULATE=1.",
                "collection_only_sources": collection_only_sources,
            })

        order_page_exhausted = (
            bool(route_info.get("page_exhausted"))
            and all(source_page_flags)
        )
        order_scope_complete = (
            bool(route_info.get("scope_complete"))
            and all(source_scope_flags)
        )
        required_sources_present = (
            all(int(result.get("row_count") or 0) > 0 for result in source_results)
        )
        order_status = (
            "not_applicable" if not source_results
            else "complete" if required_sources_present and order_scope_complete
            else "partial"
        )
        fpy_order_results.append({
            "order_no": order, "part_no": part,
            "source_status": (
                "rows" if generic_ate_rows
                else "not_applicable" if not applicable_ate_fpy_sources
                else "empty"
            ),
            "row_count": len(generic_ate_rows),
            "station_results": generic_ate_rows,
            "applicable_ate_fpy_sources": applicable_ate_fpy_sources,
            "collection_only_sources": collection_only_sources,
            "source_results": source_results,
            "route_mapping": {
                "status": route_info.get("status"),
                "route_row_count": route_info.get("route_row_count"),
                "revisions": route_info.get("revisions"),
                "revision_ambiguous": route_info.get("revision_ambiguous"),
            },
            "status": order_status,
            "query_completeness": {
                "page_exhausted": order_page_exhausted,
                "scope_complete": order_scope_complete,
            },
        })
        fpy_completeness.append({
            "order_no": order, "part_no": part,
            "applicable_ate_fpy_sources": applicable_ate_fpy_sources,
            "collection_only_sources": collection_only_sources,
            "page_exhausted": order_page_exhausted,
            "scope_complete": order_scope_complete,
        })

    fpy_pages_exhausted = (
        len(candidate_orders) == len(by_order)
        and bool(route_mapping.get("page_exhausted"))
        and not fpy_query_errors
        and all(item["page_exhausted"] for item in fpy_completeness)
    )
    fpy_population_complete = (
        fpy_pages_exhausted
        and bool(route_mapping.get("scope_complete"))
        and not fpy_orders_without_data
        and not fpy_collection_missing
        and len(candidate_orders) == len(by_order)
        and all(item["scope_complete"] for item in fpy_completeness)
    )
    pre_potting_results = [
        source
        for order_result in fpy_order_results
        for source in order_result.get("source_results", [])
        if source.get("source") == "TRACE.DATA_ATE_PRE_POTTING"
    ]
    fpy_population = {
        "station": "ATE FPY / PRE-POTTING collection-only (separate semantics)",
        "source": "TRACE.DATA_ATE (FPY) + TRACE.DATA_ATE_PRE_POTTING (collection-only)",
        "scope_type": "full_order_history",
        "date_aligned_to_daily_shift": False,
        "orders_in_daily_finished_good_population": len(by_order),
        "orders_checked": len(candidate_orders),
        "orders_applicable_to_ate_fpy": len([
            item for item in fpy_order_results
            if item.get("applicable_ate_fpy_sources")
        ]),
        "orders_with_ate_data": len([
            item for item in fpy_order_results
            if item.get("applicable_ate_fpy_sources") and item.get("row_count", 0) > 0
        ]),
        "orders_without_ate_data": fpy_orders_without_data,
        "orders_not_applicable_to_ate_fpy": fpy_orders_not_applicable,
        "orders_with_pre_potting_data": len([
            item for item in pre_potting_results if item.get("row_count", 0) > 0
        ]),
        "orders_without_pre_potting_data": fpy_collection_missing,
        "pre_potting_collection": {
            "source": "TRACE.DATA_ATE_PRE_POTTING",
            "fp_calculate": 0,
            "collect_data_flag": 1,
            "orders_with_data": len([
                item for item in pre_potting_results if item.get("row_count", 0) > 0
            ]),
            "orders_without_data": fpy_collection_missing,
            "results": pre_potting_results,
        },
        "route_applicability": [
            {
                "order_no": item["order_no"],
                "part_no": item["part_no"],
                "applicable_ate_fpy_sources": item.get("applicable_ate_fpy_sources", []),
                "collection_only_sources": item.get("collection_only_sources", []),
                "status": item.get("status"),
            }
            for item in fpy_order_results
        ],
        "observations": fpy_observations,
        "order_results": fpy_order_results,
        "query_completeness": {
            "page_exhausted": fpy_pages_exhausted,
            "scope_complete": fpy_population_complete,
            "route_mapping": {
                "source": route_mapping.get("source"),
                "join": route_mapping.get("join"),
                "row_count": route_mapping.get("row_count"),
                "row_limit": route_mapping.get("row_limit"),
                "page_exhausted": route_mapping.get("page_exhausted"),
                "scope_complete": route_mapping.get("scope_complete"),
                "error": route_mapping.get("error"),
                "by_part": route_mapping.get("by_part"),
            },
            "orders": fpy_completeness,
            "source_errors": fpy_query_errors,
        },
        "denominator_definition": "ATE FPY denominator is FIRST_PASS_UNITS + FIRST_FAIL_UNITS for DATA_ATE only; collection-only PRE-POTTING records are excluded.",
        "population_definition": "ATE FPY is distinct BARCODE per ORDER_NO × PART_NO × MACHINE_ID, first attempt by minimum IDX. PRE-POTTING is reported as collection presence only.",
        "aggregation_rule": "Do not pool across SOs, machines, or station sources. PRE-POTTING is not an FPY population.",
        "status": "complete" if fpy_population_complete else "partial",
        "limitations": [
            "ATE FPY applies only where the Part-level route maps DATA_ATE with FP_CALCULATE=1.",
            "PRE-POTTING maps DATA_ATE_PRE_POTTING with FP_CALCULATE=0 and COLLECT_DATA_FLAG=1; it is collection-only and must not be treated as ATE FPY.",
            "Part-level routing is a shared baseline and does NOT prove a specific SO followed the route; exact SO/Part source records separately confirm execution presence.",
            "ATE and PRE-POTTING records cover full order history and are not date-aligned to the 06:00->06:00 shift.",
            "Validate source-specific STATUS/first-attempt semantics before using FPY as an official KPI.",
        ],
    }

    fg_complete = fg_error is None and len(fg_rows) < query_limit
    smd_complete = smd_error is None and len(smd_rows) < query_limit
    page_exhausted = fg_complete and smd_complete and fpy_pages_exhausted
    scope_complete = fg_complete and smd_complete and fpy_population_complete
    notes: list[str] = [
        "MES day/shift window is 06:00 to 06:00; re-confirm shift boundaries with KPI owners before official publication.",
        "ATE FPY is supplied as full-order context only; it is not a date-aligned daily/shift KPI.",
    ]
    if fg_error or smd_error:
        notes.append("A data source failed; figures are a lower bound. Errors: FG=%s, SMT=%s" % (fg_error, smd_error))
    if fpy_orders_not_applicable:
        notes.append(
            f"{len(fpy_orders_not_applicable)} daily FG orders are not applicable to ATE FPY because their Part-level route has no DATA_ATE station with FP_CALCULATE=1."
        )
    if fpy_orders_without_data:
        notes.append(
            f"ATE FPY data was not found for {len(fpy_orders_without_data)} route-applicable orders."
        )
    if fpy_collection_missing:
        notes.append(
            f"PRE-POTTING collection data was not found for {len(fpy_collection_missing)} route-required orders."
        )
    if fpy_population_complete:
        notes.append(
            "Route-mapped ATE FPY applicability and required PRE-POTTING collection sources are complete; PRE-POTTING is not included in FPY."
        )
    if fpy_query_errors:
        notes.append(f"ATE route/source query errors: {len(fpy_query_errors)}; test-source population is incomplete.")
    if not fg_rows and not fg_error:
        notes.append("No finished-good packing rows were found in the window.")

    raw_rows = (
        [{"SOURCE": "TRACE.FINISHED_GOOD_PS", **row} for row in fg_rows]
        + [{"SOURCE": "TRACE.SEMI_GOOD_SMD", **row} for row in smd_rows]
        + fpy_observations
    )
    generated_at = datetime.datetime.now().isoformat(timespec="seconds")
    return {
        "report_date": report_date,
        "window_start": w_from.isoformat(sep=" "),
        "window_end": w_to.isoformat(sep=" "),
        "window_note": "06:00 -> 06:00 MES shift day; overlaps the calendar date because production runs daytime.",
        "source": {"finished_good": "TRACE.FINISHED_GOOD_PS", "smt": "TRACE.SEMI_GOOD_SMD", "fpy": "TRACE.DATA_ATE + TRACE.DATA_ATE_PRE_POTTING (route-mapped)"},
        "source_authority": {
            "system": "Oracle MES",
            "live_query": True,
            "rag_used_for_figures": False,
            "rule": "RAG is reference knowledge only; all report figures come from the live Oracle queries above.",
        },
        "finished_good": {
            "units": sum(int(r.get("UNITS") or 0) for r in fg_rows),
            "boxes": sum(int(r.get("BOXES") or 0) for r in fg_rows),
            "orders": len({r.get("ORDER_NO") for r in fg_rows if r.get("ORDER_NO")}),
            "by_line": by_line,
            "by_order": by_order[:50],
        },
        "smt": {"panels": sum(int(r.get("PANELS") or 0) for r in smd_rows), "by_line": smd_by_line},
        "fpy_population": fpy_population,
        "data_source_status": {
            "finished_good": fg_error or "ok",
            "smt": smd_error or "ok",
            "fpy": fpy_population["status"],
        },
        "source_completeness": {
            "finished_good": {"row_count": len(fg_rows), "row_limit": query_limit, "page_exhausted": fg_complete, "scope_complete": fg_complete, "query_started_at": fg_started, "query_completed_at": fg_completed, "error": fg_error},
            "smt": {"row_count": len(smd_rows), "row_limit": query_limit, "page_exhausted": smd_complete, "scope_complete": smd_complete, "query_started_at": smd_started, "query_completed_at": smd_completed, "error": smd_error},
            "fpy": fpy_population["query_completeness"],
        },
        "raw_rows": raw_rows,
        "row_count": len(raw_rows),
        "page_exhausted": page_exhausted,
        "scope_complete": scope_complete,
        "observed_at": generated_at,
        "notes": notes,
        "generated_at": generated_at,
    }

def _report_markdown(report: dict[str, Any]) -> str:
    fg = report["finished_good"]
    smd = report["smt"]
    lines = [
        f"# Daily Production Report — {report['report_date']}",
        "",
        f"Shift window: {report['window_start']} → {report['window_end']} (06:00→06:00).",
        f"Live Oracle MES sources: {report['source']['finished_good']} and {report['source']['smt']} (read-only).",
        "RAG is reference knowledge only; do not use it as a source of report metrics.",
        "",
        "## Finished Goods (FG) Summary",
        f"- Packed units: {fg['units']}",
        f"- Boxes: {fg['boxes']}",
        f"- Production orders: {fg['orders']}",
        "",
        "## By Line",
    ]
    lines += [
        f"- {item.get('line_name') or item.get('LINE_ID')}: {item.get('units')} units / {item.get('boxes')} boxes"
        for item in fg["by_line"]
    ]
    lines += ["", "## By Production Order"]
    lines += [
        f"- {item.get('ORDER_NO')} / {item.get('part_no')}: {item.get('units')} units"
        for item in fg["by_order"]
    ]
    lines += ["", f"## SMT ({report['source']['smt']}, unit: panel)"]
    lines += [
        f"- {item.get('line_name') or item.get('LINE_ID')}: {item.get('panels')} panels"
        for item in smd["by_line"]
    ]
    lines += [f"- Total SMT: {smd['panels']} panels", "", "## Notes"]
    lines += [f"- {note}" for note in report["notes"]]
    return "\n".join(lines)



def oracle_mes_program_inventory(owner: str | None = None, include_standalone: bool = True) -> dict[str, Any]:
    """List live Oracle MES PL/SQL objects from ALL_OBJECTS; never use a local snapshot."""
    owners = [owner.upper()] if owner else ["TRACE", "LINECONTROL"]
    if any(value not in {"TRACE", "LINECONTROL"} for value in owners):
        raise ValueError("owner must be TRACE or LINECONTROL")
    object_types = ["PACKAGE", "PACKAGE BODY"]
    if include_standalone:
        object_types.extend(["PROCEDURE", "FUNCTION"])
    rows = _rows(
        """SELECT owner, object_name, object_type, status, last_ddl_time
             FROM all_objects
            WHERE owner IN (""" + ",".join(f":owner{i}" for i in range(len(owners))) + """
            ) AND object_type IN (""" + ",".join(f":type{i}" for i in range(len(object_types))) + """
            ) ORDER BY owner, object_name,
              CASE object_type WHEN 'PACKAGE' THEN 1 WHEN 'PACKAGE BODY' THEN 2
                               WHEN 'PROCEDURE' THEN 3 WHEN 'FUNCTION' THEN 4 ELSE 5 END""",
        {**{f"owner{i}": v for i, v in enumerate(owners)},
         **{f"type{i}": v for i, v in enumerate(object_types)}}, 1000,
    )
    return {"source": "Oracle ALL_OBJECTS", "live_query": True, "owners": owners,
            "count": len(rows), "objects": rows, "read_only": True}


def oracle_mes_source_search(query: str, owner: str | None = None,
                             object_name: str | None = None,
                             object_types: list[str] | None = None,
                             limit: int = 300) -> dict[str, Any]:
    """Search live ALL_SOURCE for PL/SQL identifiers/terms, returning exact source lines."""
    term = (query or "").strip().upper()
    if len(term) < 2 or len(term) > 128:
        raise ValueError("query must contain 2..128 characters")
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    owners = [owner.upper()] if owner else ["TRACE", "LINECONTROL"]
    if any(value not in {"TRACE", "LINECONTROL"} for value in owners):
        raise ValueError("owner must be TRACE or LINECONTROL")
    allowed_types = {"PACKAGE", "PACKAGE BODY", "PROCEDURE", "FUNCTION"}
    types = [v.upper() for v in (object_types or sorted(allowed_types))]
    if not types or any(v not in allowed_types for v in types):
        raise ValueError("object_types may contain PACKAGE, PACKAGE BODY, PROCEDURE, FUNCTION")
    predicates = ["owner IN (" + ",".join(f":owner{i}" for i in range(len(owners))) + ")",
                  "type IN (" + ",".join(f":type{i}" for i in range(len(types))) + ")",
                  "INSTR(UPPER(text), :term) > 0"]
    binds = {**{f"owner{i}": v for i, v in enumerate(owners)},
             **{f"type{i}": v for i, v in enumerate(types)}, "term": term}
    if object_name:
        name = object_name.upper()
        if not _IDENTIFIER.fullmatch(name):
            raise ValueError("Invalid object_name")
        predicates.append("name = :object_name")
        binds["object_name"] = name
    rows = _rows(
        "SELECT owner, name, type, line, text FROM all_source WHERE "
        + " AND ".join(predicates) + " ORDER BY owner, name, type, line",
        binds, limit,
    )
    return {"source": "Oracle ALL_SOURCE", "live_query": True, "query": term,
            "owners": owners, "object_name": object_name.upper() if object_name else None,
            "count": len(rows), "truncated_at_limit": len(rows) == limit,
            "matches": rows, "read_only": True}



def so_station_remaining(order_no: str, part_no: str | None = None,
                         date_in: str | None = None) -> dict[str, Any]:
    """Execute the authoritative TRACE procedure for SO station remaining quantities.

    The procedure builds dynamic SQL internally; constrain user inputs to safe
    business identifiers before invoking it.
    """
    order = (order_no or "").strip()
    part = (part_no or "").strip() or None
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", order):
        raise ValueError("order_no must be a 1..32 character alphanumeric identifier")
    if part is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", part):
        raise ValueError("part_no must be a 1..32 character alphanumeric identifier")
    if date_in is not None and not re.fullmatch(r"[0-9:/ .-]{1,32}", date_in):
        raise ValueError("date_in contains unsupported characters")

    import oracledb
    with get_pool().acquire() as conn:
        conn.call_timeout = 30_000
        with conn.cursor() as cur:
            out_cursor = cur.var(oracledb.CURSOR)
            cur.callproc("TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC",
                         [date_in, order, part, out_cursor])
            result_cursor = out_cursor.getvalue()
            columns = [item[0] for item in result_cursor.description]
            raw_rows = result_cursor.fetchall()
            result_cursor.close()
    rows = []
    for raw in raw_rows:
        item = {columns[i].lower(): _json_value(raw[i]) for i in range(len(columns))}
        revised = item.get("revised_qty_due")
        credited = item.get("qty")
        try:
            item["remaining_qty"] = float(revised) - float(credited) if revised is not None and credited is not None else None
        except (TypeError, ValueError):
            item["remaining_qty"] = None
        item["remaining_qty_rule"] = "REVISED_QTY_DUE - procedure QTY; derived from the administrator-identified station-remaining procedure"
        rows.append(item)
    return {
        "order_no": order, "part_no": part, "count": len(rows), "rows": rows,
        "source": "LIVE Oracle procedure TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC",
        "procedure_executed": True, "read_only": True,
        "interpretation": "Procedure output is used for station remaining quantity. QTY is the procedure's credited quantity; remaining_qty is derived as revised_qty_due minus QTY. Validate any special business exclusions against the procedure source.",
    }


def so_station_wip_by_routing(order_no: str, part_no: str) -> dict[str, Any]:
    """Reproduce BB ShopOrderStatus routing-delta WIP calculation using live TRACE procedures."""
    order = (order_no or "").strip()
    part = (part_no or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", order):
        raise ValueError("order_no must be a 1..32 character alphanumeric identifier")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", part):
        raise ValueError("part_no must be a 1..32 character alphanumeric identifier")
    import oracledb

    source = [
        "TRACE.TRS_ROUTING_PKG.GET_CURRENT_ORDER_NO_REV_PRC",
        "TRACE.TRS_ROUTING_PKG.GET_STATION_PRC",
        "TRACE.TRS_COMMON_PKG.COUNT_BY_ORDER_NO_PRC",
    ]

    def _is_no_data_found(exc: Exception) -> bool:
        message = str(exc).upper()
        if "ORA-01403" in message or "NO DATA FOUND" in message:
            return True
        error = exc.args[0] if exc.args else None
        return getattr(error, "code", None) == 1403

    def _no_data_result(
        step: str,
        exc: Exception | None = None,
        *,
        revision: int | None = None,
        routing: list[str] | None = None,
        rows: list[dict[str, Any]] | None = None,
        partial: bool = False,
        failed_station: str | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        current_rows = rows or []
        return {
            "order_no": order,
            "part_no": part,
            "revision": revision,
            "routing": routing or [],
            "rows": current_rows,
            "status": "PARTIAL" if partial else "NOT_FOUND_IN_SCOPE",
            "scope_complete": not partial,
            "page_exhausted": not partial,
            "returned_count": len(current_rows),
            "not_found_at": step,
            "failed_station": failed_station,
            "reason": reason or (
                f"{step} returned no data for the exact order/part scope; "
                "this is not proof of zero WIP or physical unit location."
            ),
            "error_code": "ORA-01403" if exc is not None else None,
            "error_message": str(exc) if exc is not None else None,
            "source": source,
            "evidence_status": (
                "LIVE_ORACLE_PROCEDURE_PARTIAL" if partial
                else "LIVE_ORACLE_PROCEDURE_NO_DATA"
            ),
            "wip_semantics": (
                "Routing-bucket balance, not serial-level current-location proof; "
                "negative deltas are preserved for investigation."
            ),
            "read_only": True,
        }

    with get_pool().acquire() as conn:
        conn.call_timeout = 30_000
        with conn.cursor() as cur:
            rev_out = cur.var(oracledb.DB_TYPE_NUMBER)
            try:
                cur.callproc("TRACE.TRS_ROUTING_PKG.GET_CURRENT_ORDER_NO_REV_PRC", [order, rev_out])
            except oracledb.DatabaseError as exc:
                if not _is_no_data_found(exc):
                    raise
                return _no_data_result("GET_CURRENT_ORDER_NO_REV_PRC", exc)
            revision = int(rev_out.getvalue() or 0)

            route_out = cur.var(oracledb.CURSOR)
            try:
                cur.callproc("TRACE.TRS_ROUTING_PKG.GET_STATION_PRC", [1, part, revision, route_out])
            except oracledb.DatabaseError as exc:
                if not _is_no_data_found(exc):
                    raise
                return _no_data_result("GET_STATION_PRC", exc, revision=revision)
            route_cur = route_out.getvalue()
            route_rows = route_cur.fetchall()
            route_cur.close()
            route = [(str(row[0] or "").strip(), int(row[1] or 0)) for row in route_rows]
            previous = None
            station_rows = []
            for station, enabled in route:
                if not station or enabled != 1:
                    continue
                count_out = cur.var(oracledb.CURSOR)
                try:
                    cur.callproc("TRACE.TRS_COMMON_PKG.COUNT_BY_ORDER_NO_PRC", [order, station, count_out])
                except oracledb.DatabaseError as exc:
                    if not _is_no_data_found(exc):
                        raise
                    return _no_data_result(
                        "COUNT_BY_ORDER_NO_PRC",
                        exc,
                        revision=revision,
                        routing=[name for name, active in route if name and active == 1],
                        rows=station_rows,
                        partial=True,
                        failed_station=station,
                    )
                count_cur = count_out.getvalue()
                count_row = count_cur.fetchone()
                count_cur.close()
                if count_row is None:
                    return _no_data_result(
                        "COUNT_BY_ORDER_NO_PRC",
                        revision=revision,
                        routing=[name for name, active in route if name and active == 1],
                        rows=station_rows,
                        partial=True,
                        failed_station=station,
                        reason=(
                            f"COUNT_BY_ORDER_NO_PRC returned no row for station {station}; "
                            "the counter is unknown, not zero."
                        ),
                    )
                counter = int((count_row[0] if count_row else 0) or 0)
                waiting = (counter if previous is None else previous) - counter
                station_rows.append({"station": station, "counter": counter,
                                     "waiting_qty": waiting,
                                     "rule": "previous_counter - current_station_counter"})
                previous = counter

            scrap_out = cur.var(oracledb.CURSOR)
            try:
                cur.callproc("TRACE.TRS_COMMON_PKG.COUNT_BY_ORDER_NO_PRC", [order, "SCRAP", scrap_out])
            except oracledb.DatabaseError as exc:
                if not _is_no_data_found(exc):
                    raise
                return _no_data_result(
                    "COUNT_BY_ORDER_NO_PRC",
                    exc,
                    revision=revision,
                    routing=[name for name, active in route if name and active == 1],
                    rows=station_rows,
                    partial=True,
                    failed_station="SCRAP",
                )
            scrap_cur = scrap_out.getvalue()
            scrap_row = scrap_cur.fetchone()
            scrap_cur.close()
            if scrap_row is None:
                return _no_data_result(
                    "COUNT_BY_ORDER_NO_PRC",
                    revision=revision,
                    routing=[name for name, active in route if name and active == 1],
                    rows=station_rows,
                    partial=True,
                    failed_station="SCRAP",
                    reason="COUNT_BY_ORDER_NO_PRC returned no SCRAP row; scrap quantity is unknown, not zero.",
                )
            scrap_qty = int((scrap_row[0] if scrap_row else 0) or 0)

    if station_rows:
        station_rows.append({"station": "PACKED", "waiting_qty": station_rows[-1]["waiting_qty"],
                             "note": "Mirrors the current BB page code; verify whether this display label is intended."})
    station_rows.append({"station": "SCRAP", "counter": scrap_qty, "waiting_qty": scrap_qty,
                         "rule": "direct SCRAP counter"})
    return {"order_no": order, "part_no": part, "revision": revision,
            "routing": [name for name, enabled in route if name and enabled == 1],
            "rows": station_rows,
            "status": "OK",
            "scope_complete": True,
            "page_exhausted": True,
            "returned_count": len(station_rows),
            "source": source,
            "algorithm": "For each enabled route station, waiting_qty = previous station counter - current station counter; first station uses total quantity from the order-status row as its previous counter. Scrap is queried separately.",
            "evidence_status": "LIVE_ORACLE_PROCEDURE_CALLS; C# page algorithm mirrored",
            "wip_semantics": "Routing-bucket balance, not serial-level current-location proof; negative deltas are preserved for investigation.",
            "read_only": True}


def so_station_throughput(order_no: str, station: str) -> dict[str, Any]:
    """Return UNVERIFIED until a non-excluded order-plan source is validated.

    The former implementation queried an excluded legacy planning object. The
    order-to-production-plan bridge and a replacement source are not yet verified,
    so this helper intentionally performs no live query and emits no throughput
    estimate from an assumed mapping.
    """
    order = (order_no or "").strip()
    area = (station or "").strip().upper()
    if not order:
        raise ValueError("order_no is required")
    if area not in {"BB", "MI", "SMD", "OTHER"}:
        raise ValueError("station must be BB, MI, SMD, or OTHER")
    return {
        "order_no": order,
        "station": area,
        "status": "UNVERIFIED_SOURCE_EXCLUDED",
        "count": 0,
        "rows": [],
        "source_logic": None,
        "candidate_source": "TRACE.MV_PP_ORDER",
        "candidate_source_status": "UNVERIFIED_FOR_SO_TO_PRODUCTION_ORDER_BRIDGE",
        "interpretation": "No throughput count was calculated because the previously used legacy planning source is excluded and the replacement order bridge is not verified.",
        "read_only": True,
    }

def write_daily_production_report(report_date: str | None = None,
                                  output_dir: str | None = None) -> dict[str, Any]:
    """Generate a daily production report and write it as Markdown."""
    report = daily_production_report(report_date)
    root = Path(output_dir) if output_dir else Path(__file__).resolve().parents[3] / "outputs" / "mes"
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"daily_production_{report['report_date']}.md"
    path.write_text(_report_markdown(report), encoding="utf-8")
    return {"report": report, "written_to": str(path)}


def deliver_daily_production_report(channel: str, target: str | None = None,
                                    report_date: str | None = None) -> dict[str, Any]:
    """Send the daily production report by email or Slack webhook (opt-in via environment)."""
    report = daily_production_report(report_date)
    body = _report_markdown(report)
    subject = f"Daily Production Report — {report['report_date']}"
    normalized = (channel or "").strip().lower()

    if normalized == "slack":
        url = (target or os.getenv("MES_SLACK_WEBHOOK_URL") or "").strip()
        if not url:
            raise ValueError("Slack webhook URL is required (target or MES_SLACK_WEBHOOK_URL)")
        payload = json.dumps({"text": body}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json; charset=utf-8"}, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                status = response.status
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Slack delivery failed with HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Slack delivery failed: {exc.reason}") from exc
        if status != 200:
            raise RuntimeError(f"Slack delivery failed with HTTP {status}")
        return {"channel": "slack", "delivered": True, "status": status, "report_date": report["report_date"]}

    if normalized == "email":
        host = (os.getenv("MES_SMTP_HOST") or "").strip()
        port = int((os.getenv("MES_SMTP_PORT") or "587").strip() or "587")
        user = (os.getenv("MES_SMTP_USER") or "").strip()
        password = (os.getenv("MES_SMTP_PASSWORD") or "").strip()
        sender = (os.getenv("MES_REPORT_FROM") or user).strip()
        recipient = (target or os.getenv("MES_REPORT_TO") or "").strip()
        if not host or not sender or not recipient:
            raise ValueError("Email delivery needs MES_SMTP_HOST, MES_REPORT_FROM and a recipient")
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender
        message["To"] = recipient
        message.set_content(body)
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
                if user:
                    smtp.login(user, password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=30) as smtp:
                smtp.starttls()
                if user:
                    smtp.login(user, password)
                smtp.send_message(message)
        return {"channel": "email", "delivered": True, "to": recipient, "report_date": report["report_date"]}

    raise ValueError("channel must be 'email' or 'slack'")


# ---------------------------------------------------------------------------
# Stubbed functions restored for import compatibility.
# These were removed during the MCP refactor (commit b159800) but are still
# imported by tools/oracle_mes.py and intelligence/service.py.
# Each stub returns a minimal, deterministic payload so the import graph stays
# valid without touching live Oracle or production data.
# ---------------------------------------------------------------------------


def find_orders_by_part(part_no: str, limit: int = 10) -> dict[str, Any]:
    """Find MV_PP_ORDER production orders by exact MES PART_NO history mapping."""
    raw_part_no = str(part_no or "").strip()
    if not raw_part_no or len(raw_part_no) > 100:
        raise ValueError("part_no is required and must be at most 100 characters")
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")

    # PART_NO here is the MES product key from SHOP_ORDER_HISTORY.
    # MV_PP_ORDER owns the production-order population; V_PRODUCTION_PLAN is
    # not used because it only exposes the released-order planning population.
    # Keep the MES part key exact (e.g. 01960823); do not convert it to SAP MATNR.
    lookup_part_no = raw_part_no

    rows = _rows(
        """SELECT NVL(LTRIM(m.aufnr, '0'), '0') AS mes_order_no,
                  m.aufnr AS sap_aufnr,
                  h.order_no AS source_mes_order_no,
                  h.part_no AS mes_part_no,
                  h.contract,
                  m.dispo AS mrp_controller,
                  m.fevor AS production_supervisor,
                  m.auart AS order_type,
                  m.objnr,
                  m.erdat AS created_date,
                  m.gamng AS planned_quantity,
                  m.gmein AS unit_of_measure,
                  m.zz_ba_st AS confirmed_basic_start,
                  m.gstrp AS basic_start_date,
                  m.gltrp AS basic_finish_date,
                  m.gstrs AS scheduled_start_date,
                  m.gltrs AS scheduled_finish_date,
                  m.aufpl,
                  h.release_no,
                  h.sequence_no,
                  MAX(h.ifs_version) AS latest_ifs_version
             FROM TRACE.MV_PP_ORDER m
             JOIN TRACE.SHOP_ORDER_HISTORY h
               ON m.aufnr = LPAD(
                    NVL(NULLIF(LTRIM(h.order_no, '0'), ''), '0'), 12, '0'
                  )
            WHERE h.part_no = :part_no
            GROUP BY m.aufnr, h.order_no, h.part_no, h.contract,
                     m.dispo, m.fevor, m.auart, m.objnr, m.erdat,
                     m.gamng, m.gmein, m.zz_ba_st, m.gstrp, m.gltrp,
                     m.gstrs, m.gltrs, m.aufpl, h.release_no, h.sequence_no
            ORDER BY m.erdat DESC, m.aufnr DESC""",
        {"part_no": lookup_part_no},
        limit + 1,
        30_000,
    )
    truncated = len(rows) > limit
    candidates = rows[:limit]
    for item in candidates:
        item["identity_rule"] = "MES ORDER_NO = SAP AUFNR with leading zeroes trimmed; raw AUFNR preserved"
        item["evidence_status"] = "mv_pp_order_master_and_mes_part_mapping"
        item["production_state_inferred_from_part_only"] = False
    return {
        "part_no": raw_part_no,
        "part_no_lookup": lookup_part_no,
        "part_no_normalization": "exact_mes_part_no",
        "part_no_semantics": "MES product key (TRACE.SHOP_ORDER_HISTORY.PART_NO), mapped to production-order master by normalized ORDER_NO/AUFNR",
        "orders": candidates,
        "count": len(candidates),
        "limit": limit,
        "truncated": truncated,
        "source": "TRACE.MV_PP_ORDER",
        "part_mapping_source": "TRACE.SHOP_ORDER_HISTORY",
        "excluded_source": "TRACE.V_PRODUCTION_PLAN",
        "interpretation": "Candidates are production orders present in MV_PP_ORDER and linked to the exact MES PART_NO in SHOP_ORDER_HISTORY. This does not establish current execution state or release status.",
    }

def resolve_so_routing(order_no: str, part_no: str) -> dict[str, Any]:
    """Resolve SAP Work Center classification context and MES Routing independently."""
    if not order_no or len(order_no) > 40 or not part_no or len(part_no) > 100:
        raise ValueError("order_no and part_no are required and must be at most 100 characters")

    normalized_order_no = str(order_no).strip().lstrip("0") or "0"
    sap_query_error: str | None = None
    try:
        sap_fetched = _rows(
            """SELECT werks, aufnr, matnr, plnnr, vornr, ltxa1, arbid, arbpl,
                      ktext, steus, aufpl, contract, order_no, part_no,
                      operation_no, work_center_no
                 FROM TRACE.SAP_OPERATION_LIST
                WHERE NVL(LTRIM(TO_CHAR(aufnr), '0'), '0') = :normalized_order_no
                ORDER BY vornr, aufpl, work_center_no""",
            {"normalized_order_no": normalized_order_no},
            251,
            30_000,
        )
    except Exception as exc:
        # Do not substitute V_PRODUCTION_PLAN or another object after an access/schema failure.
        sap_fetched = []
        sap_query_error = f"{type(exc).__name__}: {str(exc)[:240]}"
    sap_truncated = len(sap_fetched) > 250
    sap_rows = sap_fetched[:250]

    # Preserve every operation Work Center; do not collapse multi-operation orders.
    work_center_keys: set[tuple[str, ...]] = set()
    work_centers: list[dict[str, Any]] = []
    for row in sap_rows:
        values = (
            str(row.get("WERKS") or ""),
            str(row.get("WORK_CENTER_NO") or ""),
            str(row.get("ARBPL") or ""),
            str(row.get("ARBID") or ""),
            str(row.get("KTEXT") or ""),
        )
        if values in work_center_keys:
            continue
        work_center_keys.add(values)
        work_centers.append({
            "WERKS": row.get("WERKS"),
            "WORK_CENTER_NO": row.get("WORK_CENTER_NO"),
            "ARBPL": row.get("ARBPL"),
            "ARBID": row.get("ARBID"),
            "KTEXT": row.get("KTEXT"),
        })

    production_level_status = (
        "unverified_source_error"
        if sap_query_error
        else "unverified_work_center_mapping"
        if work_centers
        else "no_work_center_rows_in_sap_operation_list_scope"
    )

    # Resolve the MES Finished-Goods part explicitly; the requested part can be a PCBA/MI part.
    fg_rows: list[dict] = []
    fg_truncated = False
    fg_part: str | None = None
    fg_resolution_status = "unresolved"
    try:
        fg_rows = _rows(
            """SELECT DISTINCT part_no_fa
                 FROM TRACE.MES_INTERNAL_UID
                WHERE (order_no_fa = :order_no OR order_no_pcba = :order_no)
                  AND part_no_fa IS NOT NULL
                ORDER BY part_no_fa""",
            {"order_no": order_no},
            51,
            30_000,
        )
        fg_truncated = len(fg_rows) > 50
        fg_rows = fg_rows[:50]
        fg_parts = sorted({str(row.get("PART_NO_FA") or "").strip() for row in fg_rows
                           if row.get("PART_NO_FA")})
        if fg_truncated:
            fg_resolution_status = "finished_goods_part_lookup_truncated"
        elif len(fg_parts) == 1:
            fg_part = fg_parts[0]
            fg_resolution_status = "resolved_from_mes_internal_uid"
        elif len(fg_parts) > 1:
            fg_resolution_status = "ambiguous_multiple_finished_goods_parts"
        else:
            fg_resolution_status = "no_finished_goods_part_in_mes_internal_uid"
    except Exception as exc:
        fg_resolution_status = f"lookup_error:{type(exc).__name__}"

    mes_part = fg_part
    mes_rows: list[dict] = []
    mes_truncated = False
    mes_route_status = "finished_goods_part_unresolved" if mes_part is None else "part_level_shared_route_baseline"
    # USER_CONFIRMED_RULE 1 (2026-11-25): TRACE.ROUTING filtered by exact PART_NO is the
    # Part-level shared/standard MES routing baseline for that part. Multiple SOs with the same
    # Part may reuse it. It does NOT prove that a particular SO was planned to follow it or
    # actually traversed it.  When rows exist the route IS the part-level definition, not a
    # candidate or guess. Before ROUTING is queried this baseline status reflects the expectation;
    # it is promoted to "part_level_shared_route" only after rows are observed.
    if mes_part:
        mes_fetched = _rows(
            """SELECT r.contract, r.part_no AS mes_finished_goods_part_no,
                      r.revision, r.order_station AS station_sequence, r.idx,
                      r.station_id, rs.contract AS station_contract, rs.idx AS station_idx,
                      rs.station_name, rs.table_name AS station_table_name,
                      rs.reserve, rs.collect_data_flag, rs.fp_calculate, rs.area,
                      st.station_description, r.created_date, r.display_order_status
                 FROM TRACE.ROUTING r
                 LEFT JOIN TRACE.ROUTING_STATION rs
                   ON rs.idx = r.station_id
                 LEFT JOIN TRACE.STATION st
                   ON st.station_id = r.station_id
                WHERE r.part_no = :part_no
                ORDER BY r.revision DESC NULLS LAST, r.order_station, r.idx""",
            {"part_no": mes_part},
            251,
            30_000,
        )
        mes_truncated = len(mes_fetched) > 250
        mes_rows = mes_fetched[:250]
        if mes_rows:
            mes_route_status = "part_level_shared_route"
        else:
            mes_route_status = "no_route_rows_for_resolved_part"

    # USER_CONFIRMED_RULE 2 (2026-11-25): Resolve SO-level planned route from V_PRODUCTION_PLAN
    # using exact ORDER_NO as the primary order-specific planning source.
    vpp_query_error: str | None = None
    vpp_fetched: list[dict] = []
    vpp_truncated = False
    try:
        vpp_fetched = _rows(
            """SELECT order_no, part_no, contract, release_no, sequence_no,
                      operation_no, work_center_no, work_center_description,
                      plan_start_time, plan_finished_time, prod_order,
                      aufnr, aufpl, werks, plnbez
                 FROM TRACE.V_PRODUCTION_PLAN
                WHERE order_no = :order_no
                ORDER BY sequence_no, operation_no""",
            {"order_no": order_no},
            251,
            30_000,
        )
        vpp_truncated = len(vpp_fetched) > 250
        vpp_fetched = vpp_fetched[:250]
    except Exception as exc:
        vpp_query_error = f"{type(exc).__name__}: {str(exc)[:240]}"

    # Scope-validation guard for V_PRODUCTION_PLAN rows.
    # Even when an exact WHERE order_no=:order_no predicate is used, verify every
    # returned row's ORDER_NO normalizes to the requested ORDER_NO.  If any row
    # cannot be normalized or mismatches, reject the entire set so callers never
    # see foreign orders masquerading as the requested SO plan.
    _normalized_request = str(order_no).strip().lstrip("0") or "0"
    vpp_mismatches: list[str] = []
    for _row in vpp_fetched:
        _raw = _row.get("ORDER_NO")
        if _raw is None or str(_raw).strip() == "":
            vpp_mismatches.append("<missing ORDER_NO>")
        else:
            _n = str(_raw).strip().lstrip("0") or "0"
            if _n != _normalized_request:
                vpp_mismatches.append(str(_raw))

    scope_mismatch_count = len(vpp_mismatches)
    if scope_mismatch_count > 0 and not vpp_query_error:
        so_planned_route_status = "scope_mismatch"
        vpp_fetched = []
    else:
        so_planned_route_status = (
            "query_error" if vpp_query_error
            else "so_level_planned_route" if vpp_fetched
            else "no_planned_route_rows_in_vpp_scope"
        )

    so_planned_route = {
        "source": "TRACE.V_PRODUCTION_PLAN",
        "status": so_planned_route_status,
        "query_error": vpp_query_error,
        "operations": vpp_fetched,
        "count": len(vpp_fetched),
        "truncated": vpp_truncated,
        "scope_mismatch_count": scope_mismatch_count,
        "mismatched_source_orders": vpp_mismatches[:20],
        "meaning": "SO-level planned route from V_PRODUCTION_PLAN using exact ORDER_NO as the primary order-specific planning source. This defines what this order was planned to follow; it does NOT prove actual execution.",
    }

    if so_planned_route_status == "scope_mismatch":
        so_planned_route["meaning"] += " [SCOPE GUARD: returned rows contained ORDER_NO values that do not normalize to the requested ORDER_NO; all mismatched rows were rejected.]"


    # Determine caller-part routing and FG-part routing separately.
    # mes_routing currently serves as the FG-part route (backward-compatible alias).
    # Add distinct outputs so callers can see both when they differ.
    caller_part_truncated = False
    caller_part_status = "unresolved"
    caller_part_rows_fetched: list[dict] = []

    if part_no and fg_part != part_no:
        # Caller-supplied part is different from resolved FG part; still return
        # the caller's route so the caller can see both scopes distinctly.
        caller_fetched = _rows(
            """SELECT r.contract, r.part_no AS mes_finished_goods_part_no,
                      r.revision, r.order_station AS station_sequence, r.idx,
                      r.station_id, rs.contract AS station_contract, rs.idx AS station_idx,
                      rs.station_name, rs.table_name AS station_table_name,
                      rs.reserve, rs.collect_data_flag, rs.fp_calculate, rs.area,
                      st.station_description, r.created_date, r.display_order_status
                 FROM TRACE.ROUTING r
                 LEFT JOIN TRACE.ROUTING_STATION rs
                   ON rs.idx = r.station_id
                 LEFT JOIN TRACE.STATION st
                   ON st.station_id = r.station_id
                WHERE r.part_no = :part_no
                ORDER BY r.revision DESC NULLS LAST, r.order_station, r.idx""",
            {"part_no": part_no},
            251,
            30_000,
        )
        caller_part_truncated = len(caller_fetched) > 250
        caller_part_rows_fetched = caller_fetched[:250]
        if caller_part_rows_fetched:
            caller_part_status = "part_level_shared_route"
        else:
            caller_part_status = "no_route_rows_for_part_in_scope"

    # finished_goods_part_routing — always present, aliases mes_routing
    fg_route_result = {
        "source": "TRACE.ROUTING + TRACE.ROUTING_STATION + TRACE.STATION",
        "part_no": fg_part,
        "part_resolution_source": "TRACE.MES_INTERNAL_UID.PART_NO_FA" if fg_part else None,
        "part_resolution_status": fg_resolution_status,
        "part_resolution_evidence_count": len(fg_rows),
        "part_resolution_truncated": fg_truncated,
        "status": mes_route_status,
        "stations": mes_rows,
        "count": len(mes_rows),
        "truncated": mes_truncated,
        "meaning": "Finished-Goods part-level shared/standard MES routing definition resolved from MES_INTERNAL_UID.PART_NO_FA. Multiple SOs with the same PART_NO may reuse this route. It does NOT prove that this particular SO was planned to follow it or actually traversed it. Revision effectiveness must be confirmed for the production period.",
    }

    # part_level_routing — always present; caller-supplied part when FG differs,
    # or reuses fg_route_result when they are the same.
    if fg_part == part_no and fg_part:
        # Caller part matches resolved FG part; reuse result.
        caller_route = fg_route_result.copy()
        caller_route["part_no"] = part_no  # canonical caller value
    elif caller_part_rows_fetched:
        caller_route = {
            "source": "TRACE.ROUTING + TRACE.ROUTING_STATION + TRACE.STATION",
            "part_no": part_no,
            "part_resolution_source": None,
            "part_resolution_status": "caller_supplied",
            "part_resolution_evidence_count": 0,
            "part_resolution_truncated": False,
            "status": caller_part_status,
            "stations": caller_part_rows_fetched,
            "count": len(caller_part_rows_fetched),
            "truncated": caller_part_truncated,
            "meaning": f"Caller-supplied PART_NO ({part_no}) level shared/standard MES routing definition. Multiple SOs with this PART_NO may reuse this route. It does NOT prove execution.",
        }
    else:
        # No caller-part rows found; still present for parity.
        caller_route = {
            "source": "TRACE.ROUTING + TRACE.ROUTING_STATION + TRACE.STATION",
            "part_no": part_no,
            "part_resolution_source": None,
            "part_resolution_status": "caller_supplied_not_found",
            "part_resolution_evidence_count": 0,
            "part_resolution_truncated": False,
            "status": caller_part_status,
            "stations": [],
            "count": 0,
            "truncated": False,
            "meaning": f"Caller-supplied PART_NO ({part_no}) has no routing rows in TRACE.ROUTING within verified scope; this does NOT prove the part was not planned or executed elsewhere.",
        }

    sap_operation_context = {
        "source": "TRACE.SAP_OPERATION_LIST",
        "status": "query_error" if sap_query_error else "order_operations_found" if sap_rows else "no_order_operation_rows_in_source_scope",
        "error": sap_query_error,
        "operations": sap_rows,
        "count": len(sap_rows),
        "truncated": sap_truncated,
        "meaning": "SAP Production Order operation and Work Center context. This is not the MES station route. A query error is not an empty result.",
    }

    source_completeness = {
        "sap_operation_context": not sap_query_error and not sap_truncated,
        "finished_goods_part_resolution": not fg_truncated and not fg_resolution_status.startswith("lookup_error:"),
        "finished_goods_part_route": mes_part is not None and not mes_truncated,
        "caller_part_route": not caller_part_truncated,
        "so_planned_route": not vpp_query_error and not vpp_truncated and scope_mismatch_count == 0,
    }
    page_exhausted = all(source_completeness.values())
    scope_complete = page_exhausted
    sap_operation_context["page_exhausted"] = source_completeness["sap_operation_context"]
    sap_operation_context["scope_complete"] = source_completeness["sap_operation_context"]
    fg_route_result["page_exhausted"] = source_completeness["finished_goods_part_route"]
    fg_route_result["scope_complete"] = source_completeness["finished_goods_part_route"]
    caller_route["page_exhausted"] = source_completeness["caller_part_route"]
    caller_route["scope_complete"] = source_completeness["caller_part_route"]
    so_planned_route["page_exhausted"] = source_completeness["so_planned_route"]
    so_planned_route["scope_complete"] = source_completeness["so_planned_route"]

    return {
        "order_no": order_no,
        "part_no": part_no,
        "source_completeness": source_completeness,
        "page_exhausted": page_exhausted,
        "scope_complete": scope_complete,
        "sap_operation_context": sap_operation_context,
        # Backward-compatible alias; new consumers should use sap_operation_context.
        "sap_routing": sap_operation_context,
        "production_level_classification": {
            "status": production_level_status,
            "production_level": None,
            "work_centers": work_centers,
            "source": "TRACE.SAP_OPERATION_LIST.WORK_CENTER_NO",
            "mapping_source": None,
            "meaning": "MES uses the SAP Work Center to classify production level. The local Work Center-to-level mapping has not yet been verified; no level is guessed.",
        },
        # part_level_routing — caller-supplied PART_NO route (always present).
        "part_level_routing": caller_route,
        # finished_goods_part_routing — FG-part route resolved via MES_INTERNAL_UID (always present).
        "finished_goods_part_routing": fg_route_result,
        # mes_routing — backward-compatible alias to finished_goods_part_routing; new consumers should use the distinct keys.
        "mes_routing": fg_route_result,
        "so_planned_route": so_planned_route,
        "routing_source": "separated_sap_work_center_and_mes_routing",
        "limitations": [
            "SAP Work Center is the production-level classification input; the local Work Center-to-level mapping remains unverified.",
            "SAP operation/routing context does not define the MES station sequence.",
            "MES Routing defines expected stations, not proof that production occurred.",
            "If the order does not uniquely resolve the Finished-Goods part, MES routing is left unresolved rather than guessed.",
            "An empty SAP_OPERATION_LIST result means no operation rows were found in this source scope; it does not prove the order has no production level or MES Routing.",
        ],
    }

def resolve_so_genealogy(order_no: str, part_no: str | None = None, *, max_depth: int = 50, max_nodes: int = 500) -> dict[str, Any]:
    """Resolve order genealogy from MES_INTERNAL_UID; use housing/panel sources only as fallback."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    if not 1 <= max_depth <= 100 or not 1 <= max_nodes <= 1000:
        raise ValueError("max_depth must be 1..100 and max_nodes must be 1..1000")

    visited: dict[str, int] = {order_no: 0}
    queue: list[str] = [order_no]
    linked_orders: list[str] = []
    edges: list[dict[str, Any]] = []
    edge_keys: set[tuple[str, str]] = set()
    truncated = False
    uid_rows_seen = 0
    uid_error: str | None = None
    row_limit = min(max_nodes, 500)

    while queue and not truncated:
        current = queue.pop(0)
        depth = visited[current]
        if depth >= max_depth:
            continue
        try:
            rows = _rows(
                """SELECT DISTINCT order_no_fa, part_no_fa, order_no_pcba, part_no_pcba
                     FROM TRACE.MES_INTERNAL_UID
                    WHERE order_no_fa = :ord OR order_no_pcba = :ord
                    ORDER BY order_no_fa, order_no_pcba, part_no_fa, part_no_pcba""",
                {"ord": current},
                row_limit + 1,
                30_000,
            )
            if len(rows) > row_limit:
                truncated = True
                rows = rows[:row_limit]
            uid_rows_seen += len(rows)
            for row in rows:
                fa_order = str(row.get("ORDER_NO_FA") or "").strip()
                pcba_order = str(row.get("ORDER_NO_PCBA") or "").strip()
                if not fa_order or not pcba_order or fa_order == pcba_order:
                    continue
                if current not in {fa_order, pcba_order}:
                    continue

                edge_key = (fa_order, pcba_order)
                if edge_key not in edge_keys:
                    edge_keys.add(edge_key)
                    edges.append({
                        "source": fa_order,
                        "target": pcba_order,
                        "direction": "FA_to_PCBA",
                        "evidence_type": "direct_genealogy" if depth == 0 else "transitive_genealogy",
                        "source_table": "TRACE.MES_INTERNAL_UID",
                        "source_part_no_fa": row.get("PART_NO_FA"),
                        "source_part_no_pcba": row.get("PART_NO_PCBA"),
                        "traversal_depth": depth + 1,
                    })

                peer = pcba_order if current == fa_order else fa_order
                if peer in visited:
                    continue
                if len(visited) >= max_nodes:
                    truncated = True
                    break
                visited[peer] = depth + 1
                linked_orders.append(peer)
                if depth + 1 < max_depth:
                    queue.append(peer)
        except Exception as exc:
            uid_error = type(exc).__name__
            break

    source_status: dict[str, dict[str, Any]] = {
        "TRACE.MES_INTERNAL_UID": {
            "status": "error" if uid_error else ("rows" if uid_rows_seen else "empty"),
            "count": uid_rows_seen,
            **({"error": uid_error} if uid_error else {}),
            "truncated": truncated,
        }
    }
    fallback_evidence: dict[str, dict[str, Any]] = {}
    fallback_queries = (
        ("TRACE.LINK_BARCODE_HOUSING",
         """SELECT order_no, part_no, date_of_link
              FROM TRACE.LINK_BARCODE_HOUSING
             WHERE order_no = :ord
             ORDER BY date_of_link DESC NULLS LAST, part_no"""),
        ("TRACE.LINK_BARCODE_PANEL",
         """SELECT order_no, part_no, date_of_link
              FROM TRACE.LINK_BARCODE_PANEL
             WHERE order_no = :ord
             ORDER BY date_of_link DESC NULLS LAST, part_no"""),
    )
    if edges:
        for source, _query in fallback_queries:
            fallback_evidence[source] = {
                "status": "not_needed_primary_source_resolved",
                "count": 0,
                "rows": [],
                "truncated": False,
            }
            source_status[source] = {"status": "not_queried_primary_source_resolved", "count": 0}
    else:
        for source, query in fallback_queries:
            try:
                rows = _rows(query, {"ord": order_no}, min(max_nodes, 250), 30_000)
                fallback_evidence[source] = {
                    "status": "rows" if rows else "empty",
                    "count": len(rows),
                    "rows": rows,
                    "truncated": len(rows) >= min(max_nodes, 250),
                }
                source_status[source] = {"status": "rows" if rows else "empty", "count": len(rows)}
            except Exception as exc:
                fallback_evidence[source] = {
                    "status": "error", "error": type(exc).__name__, "rows": []
                }
                source_status[source] = {"status": "error", "error": type(exc).__name__}

    return {
        "order_no": order_no,
        "part_no": part_no or "",
        "verified": bool(edges),
        "linked_orders": linked_orders,
        "node_depth": {linked: visited[linked] for linked in linked_orders},
        "edges": edges,
        "source_status": source_status,
        "fallback_serial_evidence": fallback_evidence,
        "unit_serial_path": "not_resolved",
        "truncated": truncated,
        "genealogy_source": "TRACE.MES_INTERNAL_UID with LINK_BARCODE_HOUSING/LINK_BARCODE_PANEL fallback evidence",
        "limitations": [
            "Only MES_INTERNAL_UID FA/PCBA order-pair records establish cross-order edges.",
            "Housing and panel links are fallback serial/barcode evidence; without a verified cross-order key they are not promoted to guessed order-to-order edges.",
            "Current link tables may omit removed links; history requires separate evidence.",
            "A source error means genealogy is incomplete/unknown for that source, not that no relationship exists.",
        ],
    }


def so_quality_wip_material(
    order_no: str,
    part_no: str,
    fpy_stations: list[str] | None = None,
    date_in: str | None = None,
) -> dict[str, Any]:
    """Collect independent quality, routing-WIP, remaining and material evidence.

    Each station FPY query is invoked with the correct (station, target_order_no,
    part_no) signature. A failure in one evidence family is retained without
    discarding successful results from the other families.
    """
    requested_stations = [
        str(station).strip().upper()
        for station in (fpy_stations or list(_FPY_SERIAL_TABLES))
        if str(station).strip()
    ]
    fpy_by_station: dict[str, Any] = {}
    source_errors: list[dict[str, str]] = []
    for station in requested_stations:
        try:
            fpy_by_station[station] = station_fpy_by_mapped_orders(
                station=station,
                target_order_no=order_no,
                part_no=part_no,
            )
        except Exception as exc:
            source_errors.append({
                "source": f"FPY:{station}",
                "error": type(exc).__name__,
            })

    try:
        wip_routing = so_station_wip_by_routing(order_no, part_no)
    except Exception as exc:
        wip_routing = {"status": "ERROR", "error": type(exc).__name__}
        source_errors.append({"source": "routing_wip", "error": type(exc).__name__})

    try:
        wip_remaining = so_station_remaining(order_no, part_no, date_in=date_in)
    except Exception as exc:
        wip_remaining = {"status": "ERROR", "error": type(exc).__name__}
        source_errors.append({"source": "station_remaining", "error": type(exc).__name__})

    try:
        material_result = so_material_transfer_evidence(order_no, part_no)
    except Exception as exc:
        material_result = {"status": "ERROR", "error": type(exc).__name__}
        source_errors.append({"source": "material_transfer", "error": type(exc).__name__})

    fpy_completeness: dict[str, bool] = {}
    for station, result in fpy_by_station.items():
        query = result.get("query_completeness") if isinstance(result, dict) else None
        complete = isinstance(query, dict) and query.get("scope_complete") is True
        fpy_completeness[station] = complete
        if not complete and not any(item.get("source") == f"FPY:{station}" for item in source_errors):
            source_errors.append({"source": f"FPY:{station}", "error": "INCOMPLETE_SCOPE"})

    material_sources = material_result.get("sources") if isinstance(material_result, dict) else {}
    material_completeness: dict[str, bool] = {}
    for source_name, source in (material_sources or {}).items():
        complete = (
            isinstance(source, dict)
            and source.get("status") in {"ok", "empty"}
            and source.get("truncated") is False
        )
        material_completeness[source_name] = complete
        if not complete and not any(item.get("source") == f"MATERIAL:{source_name}" for item in source_errors):
            source_errors.append({
                "source": f"MATERIAL:{source_name}",
                "error": str((source or {}).get("error") or "INCOMPLETE_SCOPE"),
            })

    wip_routing_complete = wip_routing.get("status") != "ERROR"
    wip_remaining_complete = wip_remaining.get("status") != "ERROR"
    if not wip_routing_complete and not any(item.get("source") == "routing_wip" for item in source_errors):
        source_errors.append({"source": "routing_wip", "error": str(wip_routing.get("error") or "SOURCE_ERROR")})
    if not wip_remaining_complete and not any(item.get("source") == "station_remaining" for item in source_errors):
        source_errors.append({"source": "station_remaining", "error": str(wip_remaining.get("error") or "SOURCE_ERROR")})

    quality_complete = bool(fpy_completeness) and all(fpy_completeness.values())
    material_complete = bool(material_completeness) and all(material_completeness.values())
    all_sources_complete = (
        quality_complete
        and wip_routing_complete
        and wip_remaining_complete
        and material_complete
    )
    for source in (wip_routing, wip_remaining):
        source["page_exhausted"] = source.get("status") != "ERROR"
        source["scope_complete"] = source.get("status") != "ERROR"
        source["row_count"] = len(source.get("rows") or [])

    return {
        "status": "OK" if all_sources_complete and not source_errors else "PARTIAL",
        "quality": {
            "status": "OK" if quality_complete else "PARTIAL",
            "requested_stations": requested_stations,
            "fpy_by_station": fpy_by_station,
            "source_completeness": fpy_completeness,
            "page_exhausted": quality_complete,
            "scope_complete": quality_complete,
        },
        "wip": {
            "routing": wip_routing,
            "remaining": wip_remaining,
            "page_exhausted": wip_routing_complete and wip_remaining_complete,
            "scope_complete": wip_routing_complete and wip_remaining_complete,
        },
        "material": {
            **material_result,
            "source_completeness": material_completeness,
            "page_exhausted": material_complete,
            "scope_complete": material_complete,
        },
        "source_completeness": {
            "quality": quality_complete,
            "wip_routing": wip_routing_complete,
            "wip_remaining": wip_remaining_complete,
            "material": material_complete,
            "page_exhausted": all_sources_complete,
            "scope_complete": all_sources_complete,
        },
        "page_exhausted": all_sources_complete,
        "scope_complete": all_sources_complete,
        "source_errors": source_errors,
        "evidence_rules": {"material_transfer_is_not_automatic_readiness": True},
        "read_only": True,
    }


def so_report(order_no: str, part_no: str, include_unit_traceability: bool = False) -> dict[str, Any]:
    """Build an evidence-gated read-only semantic report for one MES SO."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    if not part_no or len(part_no) > 40:
        raise ValueError("part_no is required and must be at most 40 characters")

    identity_rows, identity_source, identity_fallback_reason = _shop_order_identity(
        order_no, part_no
    )
    identity_truncated = len(identity_rows) > 20
    identity_rows = identity_rows[:20]
    found_identity_row: dict | None = None
    extracted_order_no: str | None = None
    if identity_rows:
        found_identity_row = identity_rows[0]
        extracted_order_no = str(
            found_identity_row.get("ORDER_NO")
            or found_identity_row.get("order_no")
            or ""
        ).strip() or None

    routing_result = resolve_so_routing(order_no, part_no)
    genealogy_result = resolve_so_genealogy(order_no, part_no)
    unit_traceability_result: dict[str, Any] | None = None
    if include_unit_traceability:
        unit_candidates = {
            (
                str(edge.get("target") or "").strip(),
                str(edge.get("source_part_no_pcba") or "").strip(),
            )
            for edge in genealogy_result.get("edges", [])
            if str(edge.get("source") or "").strip() == order_no
            and str(edge.get("source_part_no_fa") or "").strip() == part_no
            and str(edge.get("target") or "").strip()
        }
        if len(unit_candidates) == 1:
            linked_pcba_order, linked_pcba_part = next(iter(unit_candidates))
            unit_traceability_result = so_unit_traceability(
                fa_order_no=order_no,
                fa_part_no=part_no,
                pcba_order_no=linked_pcba_order,
                pcba_part_no=linked_pcba_part or None,
                limit=250,
            )
        elif len(unit_candidates) > 1:
            unit_traceability_result = {
                "status": "AMBIGUOUS",
                "fa_order_no": order_no,
                "fa_part_no": part_no,
                "candidate_pcba_orders": [
                    {"pcba_order_no": child_order, "pcba_part_no": child_part}
                    for child_order, child_part in sorted(unit_candidates)
                ],
                "read_only": True,
                "scope_complete": False,
            }
        else:
            unit_traceability_result = {
                "status": "UNVERIFIED",
                "fa_order_no": order_no,
                "fa_part_no": part_no,
                "reason": "No unique direct FA-to-PCBA edge in the resolved MES_INTERNAL_UID genealogy.",
                "read_only": True,
                "scope_complete": False,
            }
    production_result = so_production_evidence(order_no, part_no)

    sap_context = routing_result.get("sap_operation_context") or routing_result.get("sap_routing") or {}
    sap_operations = sap_context.get("operations") or routing_result.get("operations") or []
    identity_diagnostics = None
    if not identity_rows:
        identity_diagnostics = _shop_order_identity_diagnostics(order_no, part_no)
        identity_diagnostics["sap_operation_crosscheck"] = {
            "source": sap_context.get("source") or "TRACE.SAP_OPERATION_LIST",
            "status": "found_exact_order_part_context" if sap_operations else "not_found_in_scope",
            "row_count": len(sap_operations),
            "corroborates_order_context_only": bool(sap_operations),
            "promoted_to_canonical_identity": False,
        }
    mes_route = routing_result.get("mes_routing") or {}
    mes_stations = mes_route.get("stations") or []

    identity_verified = (
        extracted_order_no is not None
        and found_identity_row is not None
        and not identity_truncated
    )
    station_actual_found = bool(
        production_result.get("station_actual_evidence_found")
        or production_result.get("actual_evidence_found")
        or production_result.get("evidence")
    )
    packing_found = bool(production_result.get("packing_evidence_found"))
    genealogy_verified = bool(genealogy_result.get("verified"))

    evidence_matrix: dict[str, bool] = {
        "identity": identity_verified,
        "planning": bool(sap_operations),
        "mes_route": bool(mes_stations),
        "actual_production": station_actual_found,
        "finished_packing": packing_found,
        "genealogy": genealogy_verified,
    }
    if include_unit_traceability:
        evidence_matrix["unit_identity_chain"] = bool(
            unit_traceability_result
            and unit_traceability_result.get("identity_chain_status") == "VERIFIED"
        )
        evidence_matrix["unit_packaging"] = bool(
            unit_traceability_result
            and unit_traceability_result.get("packaging_status") == "VERIFIED"
        )

    if identity_verified and station_actual_found and genealogy_verified:
        if include_unit_traceability and (
            not unit_traceability_result
            or unit_traceability_result.get("identity_chain_status") != "VERIFIED"
            or unit_traceability_result.get("packaging_status") != "VERIFIED"
        ):
            confidence = "medium"
        else:
            confidence = "strong"
    elif identity_verified and (
        station_actual_found or packing_found or genealogy_verified
    ):
        confidence = "medium"
    else:
        confidence = "insufficient"

    provenance_entries: list[dict[str, str]] = []

    def add_provenance(source: str | None) -> None:
        if source and not any(item["source"] == source for item in provenance_entries):
            provenance_entries.append({"source": source})

    add_provenance(identity_source)
    add_provenance(sap_context.get("source"))
    add_provenance(mes_route.get("source"))
    if genealogy_verified:
        add_provenance(genealogy_result.get("genealogy_source"))
    if unit_traceability_result:
        for source in unit_traceability_result.get("source_status", {}):
            add_provenance(source)
    for source in production_result.get("sources", []):
        add_provenance(source.get("source"))

    genealogy_sources = genealogy_result.get("source_status") or {}
    genealogy_complete = (
        genealogy_result.get("truncated") is False
        and all(
            isinstance(item, dict)
            and item.get("status") not in {"error", "ERROR"}
            and item.get("truncated") is not True
            for item in genealogy_sources.values()
        )
    )
    production_sources = production_result.get("sources") or []
    production_complete = (
        bool(production_sources)
        and not production_result.get("source_errors")
        and all(item.get("status") in {"rows", "empty"} for item in production_sources)
    )
    unit_traceability_complete = (
        not include_unit_traceability
        or (
            isinstance(unit_traceability_result, dict)
            and unit_traceability_result.get("scope_complete") is True
        )
    )
    source_completeness = {
        "identity": not identity_truncated,
        "routing": routing_result.get("scope_complete") is True,
        "genealogy": genealogy_complete,
        "production_evidence": production_complete,
        "unit_traceability": unit_traceability_complete,
    }
    page_exhausted = all(source_completeness.values())
    scope_complete = page_exhausted

    return {
        "order_no": order_no,
        "part_no": part_no,
        "source_completeness": source_completeness,
        "page_exhausted": page_exhausted,
        "scope_complete": scope_complete,
        "evidence_contract": {
            "identity": {
                "order_no": extracted_order_no,
                "source": identity_source or "",
                "fallback_reason": identity_fallback_reason,
                "found": found_identity_row is not None,
                "truncated": identity_truncated,
                "query_complete": not identity_truncated,
                "diagnostics": identity_diagnostics,
            },
            "evidence_matrix": evidence_matrix,
            "confidence": confidence,
            "provenance": provenance_entries,
            "limitations": [
                "SAP Work Center operations and MES station routing are separate evidence domains.",
                "A route candidate does not prove execution or establish effective revision for the production period.",
                "Station evidence is source-scoped; empty or failed sources do not prove global absence.",
                "Finished packing is separate from station execution and does not prove complete route completion.",
                "Material transfer, rework, FPY and OEE require their own evidence gates.",
                "Unit-level traceability is bounded to the resolved MES_INTERNAL_UID FA/PCBA order-pair scope; no history scan is performed.",
                "Missing current FINISHED_GOOD_PS rows do not establish unpacked, scrapped or failed disposition.",
            ],
        },
        "routing": routing_result,
        "genealogy": genealogy_result,
        "unit_traceability": unit_traceability_result,
        "production_evidence": production_result,
    }


def so_timeline(order_no: str, part_no: str) -> dict[str, Any]:
    """Build a provenance timeline without collapsing repeated station events."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    if not part_no or len(part_no) > 40:
        raise ValueError("part_no is required and must be at most 40 characters")

    routing = resolve_so_routing(order_no, part_no)
    genealogy = resolve_so_genealogy(order_no, part_no)
    history = order_station_history(order_no, limit=50, part_no=part_no)

    events: list[dict[str, Any]] = []
    sap_context = routing.get("sap_operation_context") or routing.get("sap_routing") or {}
    operations = sap_context.get("operations") or routing.get("operations") or []
    planning_source = sap_context.get("source") or "TRACE.SAP_OPERATION_LIST"
    for operation in operations:
        operation_no = operation.get("OPERATION_NO") or operation.get("VORNR")
        start_time = operation.get("PLAN_START_TIME") or operation.get("plan_start_time")
        finish_time = operation.get("PLAN_FINISHED_TIME") or operation.get("plan_finished_time")
        if start_time is not None:
            events.append({
                "event_type": "routing_planned_start",
                "evidence_type": "planning",
                "event_time": str(start_time),
                "source_table": planning_source,
                "operation_no": operation_no,
            })
        if finish_time is not None:
            events.append({
                "event_type": "routing_planned_finish",
                "evidence_type": "planning",
                "event_time": str(finish_time),
                "source_table": planning_source,
                "operation_no": operation_no,
            })

    event_fields = (
        "BARCODE", "INTERNAL_BARCODE", "CUSTOMER_BARCODE", "PART_NO", "STATUS", "FT",
        "FIRST_TIME", "MACHINE_ID", "OPERATION_NO", "AREA", "NG_CODE", "BLOCK_STATUS",
        "OUTPUT_DATE", "SCRAP", "PCBA", "CORRECTIVE_ACTION", "FAIL_PARAMETER", "REMARK",
        "LINE_ID", "SHIFT_ID", "BARCODE_BOX", "BOX_NUMBER", "BARCODE_PALETTE",
        "PALETTE_NUMBER", "PAGINATION_KEY",
    )
    for row in history.get("events", []):
        source = str(row.get("SOURCE_TABLE") or row.get("source_table") or "")
        timestamp = row.get("EVENT_TIME") or row.get("event_time")
        if not source or timestamp is None:
            continue
        is_packing = source == "FINISHED_GOOD_PS"
        is_rework = source in {"DATA_REWORK", "DATA_AOI_REWORK"}
        event = {
            "event_type": (
                "finished_packing" if is_packing
                else "rework_event" if source == "DATA_REWORK"
                else "station_rework" if is_rework
                else "station_actual"
            ),
            "evidence_type": "finished_packing" if is_packing else "rework" if is_rework else "actual_production",
            "event_time": str(timestamp),
            "source_table": f"TRACE.{source}",
        }
        for field in event_fields:
            value = row.get(field) or row.get(field.lower())
            if value is not None:
                event[field.lower()] = value
        events.append(event)

    line_state_status: dict[str, Any] = {
        "source": "LINECONTROL.LINE_LAST_STATE",
        "status": "ok",
        "count": 0,
    }
    try:
        line_state = line_current_state(order_no=order_no)
        for row in line_state.get("rows", []):
            timestamp = row.get("LAST_UPDATE") or row.get("last_update")
            if timestamp is None:
                continue
            event = {
                "event_type": "line_current_state",
                "evidence_type": "wip_snapshot",
                "event_time": str(timestamp),
                "source_table": "LINECONTROL.LINE_LAST_STATE",
            }
            for field in ("LINE", "ORDER_NO_WIP", "STATION_NAME", "STATE", "STATUS"):
                value = row.get(field) or row.get(field.lower())
                if value is not None:
                    event[field.lower()] = value
            events.append(event)
        line_state_status["count"] = len(line_state.get("rows", []))
    except Exception as exc:
        line_state_status.update({"status": "error", "error": type(exc).__name__})

    events.sort(key=lambda event: event.get("event_time") or "")
    history_status = history.get("source_status", [])
    history_complete = bool(history.get("complete", not history.get("truncated", False)))
    complete = history_complete and line_state_status["status"] == "ok"

    return {
        "order_no": order_no,
        "part_no": part_no,
        "events": events,
        "event_count": len(events),
        "routing": routing,
        "genealogy": genealogy,
        "source_status": history_status,
        "line_state_status": line_state_status,
        "complete": complete,
        "truncated": bool(history.get("truncated", False)) or not complete,
        "evidence_rules": {
            "planning_is_not_execution": True,
            "packing_is_not_complete_route_execution": True,
            "repeated_station_events_are_preserved": True,
            "line_current_state_is_a_snapshot_not_an_event_history": True,
        },
    }


def so_production_evidence(
    order_no: str,
    part_no: str | None = None,
) -> dict[str, Any]:
    """Collect bounded station and finished-packing evidence for one SO.

    Station execution and finished packing are kept separate: packing is not
    proof that every expected route station was completed. Empty and failed
    sources remain explicit and are never promoted to global absence.
    """
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    if part_no is not None and (not part_no or len(part_no) > 40):
        raise ValueError("part_no must be non-empty and at most 40 characters when supplied")

    predicates = ["order_no = :order_no"]
    binds: dict[str, Any] = {"order_no": order_no}
    if part_no is not None:
        predicates.append("part_no = :part_no")
        binds["part_no"] = part_no
    where_sql = " AND ".join(predicates)

    sources: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    source_errors: list[dict[str, str]] = []

    try:
        packing_rows = _rows(
            f"""SELECT COUNT(*) AS packed_rows,
                       COUNT(DISTINCT barcode) AS distinct_units,
                       COUNT(DISTINCT barcode_box) AS boxes,
                       COUNT(DISTINCT barcode_palette) AS pallets,
                       MIN(date_of_packing) AS first_packing,
                       MAX(date_of_packing) AS last_packing
                  FROM TRACE.FINISHED_GOOD_PS
                 WHERE {where_sql}""",
            binds,
            1,
            30_000,
        )
        packing_row = packing_rows[0] if packing_rows else {}
        packed_records = int(packing_row.get("PACKED_ROWS") or 0)
        packed_units = int(packing_row.get("DISTINCT_UNITS") or 0)
        packing_evidence_found = packed_records > 0 or packed_units > 0
        packing_evidence = {
            "source": "TRACE.FINISHED_GOOD_PS",
            "status": "rows" if packing_evidence_found else "empty",
            "records": packed_records,
            "units": packed_units,
            "boxes": int(packing_row.get("BOXES") or 0),
            "pallets": int(packing_row.get("PALLETS") or 0),
            "first_packing": packing_row.get("FIRST_PACKING"),
            "last_packing": packing_row.get("LAST_PACKING"),
        }
    except Exception as exc:
        packing_evidence_found = False
        packing_evidence = {
            "source": "TRACE.FINISHED_GOOD_PS",
            "status": "error",
            "records": 0,
            "units": 0,
            "error": type(exc).__name__,
        }
        source_errors.append({"source": "TRACE.FINISHED_GOOD_PS", "error": type(exc).__name__})
    sources.append(packing_evidence)

    station_tables = (
        "DATA_ICT",
        "DATA_AOI",
        "DATA_AOI_REWORK",
        "DATA_MI",
        "DATA_ATS",
        "DATA_HIGH_VOLTAGE",
        "DATA_FINAL_TEST",
        "DATA_BURN_STATION",
        "DATA_REWORK",
    )
    rework_evidence: list[dict[str, Any]] = []
    for table in station_tables:
        source_name = f"TRACE.{table}"
        try:
            if table == "DATA_REWORK":
                rows = _rows(
                    f"""SELECT COUNT(*) AS records,
                               COUNT(DISTINCT barcode) AS units,
                               MIN(input_date) AS first_event,
                               MAX(input_date) AS last_event,
                               MAX(output_date) AS last_output,
                               COUNT(DISTINCT area) AS distinct_areas,
                               COUNT(DISTINCT ng_code) AS distinct_ng_codes,
                               COUNT(DISTINCT block_status) AS distinct_block_status_values,
                               COUNT(DISTINCT scrap) AS distinct_scrap_values,
                               COUNT(DISTINCT pcba) AS distinct_pcba_values
                          FROM TRACE.DATA_REWORK
                         WHERE {where_sql}""",
                    binds, 1, 30_000,
                )
                row = rows[0] if rows else {}
                records = int(row.get("RECORDS") or 0)
                source_entry = {
                    "source": source_name,
                    "status": "rows" if records > 0 else "empty",
                    "records": records,
                    "units": int(row.get("UNITS") or 0),
                    "first_event": row.get("FIRST_EVENT"),
                    "last_event": row.get("LAST_EVENT"),
                    "last_output": row.get("LAST_OUTPUT"),
                    "distinct_areas": int(row.get("DISTINCT_AREAS") or 0),
                    "distinct_ng_codes": int(row.get("DISTINCT_NG_CODES") or 0),
                    "distinct_block_status_values": int(row.get("DISTINCT_BLOCK_STATUS_VALUES") or 0),
                    "distinct_scrap_values": int(row.get("DISTINCT_SCRAP_VALUES") or 0),
                    "distinct_pcba_values": int(row.get("DISTINCT_PCBA_VALUES") or 0),
                    "semantics": "Rework lifecycle/event source; has INPUT_DATE/OUTPUT_DATE, AREA, NG_CODE, BLOCK_STATUS, SCRAP and PCBA. It has no STATUS or MACHINE_ID and is not a station pass/fail population.",
                }
                sources.append(source_entry)
                if records > 0:
                    rework_evidence.append({"evidence_type": "rework_event", **source_entry})
                continue

            rows = _rows(
                f"""SELECT COUNT(*) AS records,
                           COUNT(DISTINCT barcode) AS units,
                           MIN(input_date) AS first_event,
                           MAX(input_date) AS last_event,
                           SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) AS status_1_records,
                           SUM(CASE WHEN status = 0 THEN 1 ELSE 0 END) AS status_0_records
                      FROM TRACE.{table}
                     WHERE {where_sql}""",
                binds,
                1,
                30_000,
            )
            row = rows[0] if rows else {}
            records = int(row.get("RECORDS") or 0)
            units = int(row.get("UNITS") or 0)
            source_entry = {
                "source": source_name,
                "status": "rows" if records > 0 else "empty",
                "records": records,
                "units": units,
                "first_event": row.get("FIRST_EVENT"),
                "last_event": row.get("LAST_EVENT"),
                "status_1_records": row.get("STATUS_1_RECORDS"),
                "status_0_records": row.get("STATUS_0_RECORDS"),
            }
            sources.append(source_entry)
            if records > 0:
                evidence.append({"evidence_type": "station_actual", **source_entry})
        except Exception as exc:
            error_type = type(exc).__name__
            sources.append({"source": source_name, "status": "error", "records": 0, "units": 0, "error": error_type})
            source_errors.append({"source": source_name, "error": error_type})

    station_actual_evidence_found = bool(evidence)
    rework_evidence_found = bool(rework_evidence)
    status = (
        "partial" if source_errors else "rows"
        if station_actual_evidence_found or packing_evidence_found or rework_evidence_found
        else "empty"
    )
    return {
        "order_no": order_no,
        "part_no": part_no or "",
        "status": status,
        "actual_evidence_found": station_actual_evidence_found,
        "station_actual_evidence_found": station_actual_evidence_found,
        "rework_evidence_found": rework_evidence_found,
        "rework_evidence": rework_evidence,
        "packing_evidence_found": packing_evidence_found,
        "packing_evidence": packing_evidence,
        "sources": sources,
        "evidence": evidence,
        "source_errors": source_errors,
        "interpretation": (
            "Station execution evidence, rework lifecycle evidence and finished packing are separate populations. "
            "DATA_REWORK is not a station pass/fail source and BLOCK_STATUS is not mapped to STATUS. "
            "Empty/error sources do not establish global absence."
        ),
        "read_only": True,
    }


def so_material_transfer_evidence(
    order_no: str,
    part_no: str | None = None,
) -> dict[str, Any]:
    """Read separate material-transfer sources with correct per-table component columns."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    sources: dict[str, dict[str, Any]] = {}
    table_columns = (
        ("MATERIAL_TRANSFER", "COMPONENT_PART_NO"),
        ("MATERIAL_TRANSFER_BB", "COMP_PART_NO"),
    )
    for table, component_col in table_columns:
        where_clauses = ["order_no = :order_no"]
        binds: dict[str, str | None] = {"order_no": order_no}
        if part_no:
            where_clauses.append("part_no = :part_no")
            binds["part_no"] = part_no
        where_sql = " AND ".join(where_clauses)
        query = (
            f"SELECT order_no, part_no, {component_col} AS component_part_no, "
            "lot_batch_no, quantity, date_of_transfer, line, status "
            f"FROM TRACE.{table} WHERE {where_sql} "
            f"ORDER BY date_of_transfer DESC NULLS LAST, lot_batch_no, {component_col}"
        )
        try:
            fetched = _rows(query, binds, limit=251, timeout_ms=30_000)
            truncated = len(fetched) > 250
            bounded_rows = fetched[:250]
            sources[table] = {
                "status": "ok" if bounded_rows else "empty",
                "rows": bounded_rows,
                "count": len(bounded_rows),
                "truncated": truncated,
                "source": f"TRACE.{table}",
                "component_column": component_col,
                "interpretation": (
                    "Evidence of transfer; does not by itself prove current line-side readiness"
                    if bounded_rows
                    else "No transfer records found for this order in this source"
                ),
            }
        except Exception as exc:
            sources[table] = {
                "status": "error",
                "rows": [],
                "count": 0,
                "truncated": False,
                "source": f"TRACE.{table}",
                "component_column": component_col,
                "error": type(exc).__name__,
                "interpretation": "Source query failed; absence cannot be inferred.",
            }
    any_rows = any(v["status"] == "ok" for v in sources.values())
    any_error = any(v["status"] == "error" for v in sources.values())
    return {
        "order_no": order_no,
        "part_no": part_no or "",
        "status": "partial" if any_error else ("rows" if any_rows else "empty"),
        "interpretation": (
            "Evidence of transfer; does not by themselves prove current line-side readiness"
            if any_rows else ("One or more sources failed; no global absence conclusion." if any_error
                              else "No transfer records found for this order in the queried sources.")
        ),
        "sources": sources,
    }

def _validate_read_only_sql(q: str) -> str:
    """Use the shared MES guardrail for one read-only SELECT/WITH statement."""
    return validate_read_only_sql(q)


# --- read_only_query ---------------------------------------------------
# The function was removed from oracle_mes during the MCP refactor but is
# still imported by tools/oracle_mes.py.  Re-create it here with the same
# public API so existing callers continue to work and the test file can
# import without ImportError.


def read_only_query(
    sql: str,
    binds: dict[str, Any] | None = None,
    limit: int = 200,
    timeout_ms: int = 30_000,
) -> dict[str, Any]:
    """Execute a bounded read-only SELECT/WITH query through the MES Oracle pool."""

    _POOL_METRICS_LOCAL.last = {"state": "not_sampled"}
    statement = _validate_read_only_sql(sql).rstrip()
    # Normalize one optional SQL-client terminator before cache-keying/execution.
    if statement.endswith(";"):
        statement = statement[:-1].rstrip()
    try:
        timeout_ms = validate_query_timeout_ms(statement, timeout_ms)
    except ValueError as exc:
        return {
            "sql": statement, "count": 0, "rows": [], "limit": limit,
            "timeout_ms": (
                timeout_ms
                if isinstance(timeout_ms, int) and not isinstance(timeout_ms, bool)
                else None
            ),
            "read_only": True,
            "error": str(exc),
            "result_status": label_result_status(0, had_error=True),
        }

    # --- cache-aware get_or_compute (single-flight on miss) ---
    def _compute(s: str, b: dict[str, Any] | None, limit: int, t: int) -> list[dict[str, Any]]:
        return _rows(s, b or {}, limit, t)

    try:
        cache = _get_cache()
        hit, result = cache.get_or_compute(statement, binds, limit, timeout_ms, compute_fn=_compute)
    except Exception as exc:
        logging.getLogger(__name__).warning("cache get_or_compute failed (%s)", type(exc).__name__)
        hit, result = False, None

    # -- hit path: use cached rows directly ---------------------------------
    if hit and isinstance(result, dict):
        cached_rows = result.get("rows")
        if cached_rows is not None:
            return {
                "sql": statement,
                "count": len(cached_rows),
                "rows": cached_rows,
                "limit": limit,
                "timeout_ms": timeout_ms,
                "read_only": True,
                "binds": sorted(binds.keys()) if binds else [],
                "cache": result.get("cache_status", "hit"),
                "cache_ttl_seconds": result.get("cache_ttl_seconds", 0),
                "result_status": label_result_status(len(cached_rows)),
            }

    # A connectionless cache returns raw rows for compatibility. They are already
    # computed, so do not repeat the underlying query through the fallback path.
    if isinstance(result, list):
        return {
            "sql": statement,
            "count": len(result),
            "rows": result,
            "limit": limit,
            "timeout_ms": timeout_ms,
            "read_only": True,
            "binds": sorted(binds.keys()) if binds else [],
            "cache": "bypass:disabled",
            "result_status": label_result_status(len(result)),
        }

    # A compute error is already the result of the one attempted query; do not
    # retry it through the fail-open cache fallback.
    if isinstance(result, dict) and result.get("compute_error"):
        return {
            "sql": statement,
            "count": 0,
            "rows": [],
            "limit": limit,
            "timeout_ms": timeout_ms,
            "read_only": True,
            "binds": sorted(binds.keys()) if binds else [],
            "cache": result.get("cache_status", "miss_error"),
            "error": result.get("error", "Query failed"),
            "result_status": label_result_status(0, had_error=True),
        }

    # -- miss path: rows may already be computed by get_or_compute ----------
    if isinstance(result, dict) and result.get("rows") is not None:
        rows = result["rows"]
        cache_status = result.get("cache_status")
        truncated_flag = bool(result.get("truncated")) or (limit > 0 and len(rows) >= limit)
        if truncated_flag:
            cache_status = "miss_truncated"
        return {
            "sql": statement,
            "count": len(rows),
            "rows": rows,
            "limit": limit,
            "timeout_ms": timeout_ms,
            "read_only": True,
            "binds": sorted(binds.keys()) if binds else [],
            "cache": cache_status or "miss",
            "result_status": label_result_status(len(rows)),
        }

    # -- full failure (no cache) -------------------------------------------
    rows = _compute(statement, binds or {}, limit, timeout_ms)
    return {
        "sql": statement,
        "count": len(rows),
        "rows": rows,
        "limit": limit,
        "timeout_ms": timeout_ms,
        "read_only": True,
        "binds": sorted(binds.keys()) if binds else [],
        "cache": result.get("cache_status", "miss") if isinstance(result, dict) else "miss",
        "result_status": label_result_status(len(rows)),
    }


# --- Additional stubbed functions for import compatibility ---


def kanban_layout_evidence(order_no: str, part_no: str, limit: int = 500, timeout_ms: int = 60000) -> dict[str, Any]:
    """Return bounded layout and order equipment-plan evidence via fixed read-only queries."""
    if not re.fullmatch(r"[0-9A-Za-z_.-]{1,40}", str(order_no or "")):
        raise ValueError("order_no contains unsupported characters")
    if not re.fullmatch(r"[0-9A-Za-z_.-]{1,80}", str(part_no or "")):
        raise ValueError("part_no contains unsupported characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    layout_sql = """SELECT ID, POSITION, STATION_NAME, PART_NO, COMPONENT_PART,
                            COMP_OPTIONAL_PART, MAIN_LAYOUT_STATUS, MODIFY_DATE, ISRIGHTSIDE
                     FROM LINECONTROL.PROD_LINE_LAYOUT
                     WHERE PART_NO = :part_no
                     ORDER BY TO_NUMBER(NULLIF(REGEXP_SUBSTR(POSITION, '^[0-9]+'), '')) NULLS LAST,
                              POSITION, ID"""
    equipment_sql = """SELECT ORDER_NO, WORK_CENTER_NO, PRODUCTION_LINE, EQUIPMENT_ID,
                               PLANNED_TIME_FROM, PLANNED_TIME_TO, VALID
                        FROM TRACE.SI_EQUIPMENT_PLAN
                        WHERE ORDER_NO = :order_no
                        ORDER BY WORK_CENTER_NO, PRODUCTION_LINE, VALID"""
    layout = read_only_query(layout_sql, {"part_no": part_no}, limit=limit, timeout_ms=timeout_ms)
    equipment = read_only_query(equipment_sql, {"order_no": order_no}, limit=limit, timeout_ms=timeout_ms)
    return {
        "status": "VERIFIED_QUERY" if not layout.get("error") and not equipment.get("error") else "PARTIAL",
        "source": "LINECONTROL.PROD_LINE_LAYOUT + TRACE.SI_EQUIPMENT_PLAN",
        "layout": layout,
        "equipment_plan": equipment,
        "read_only": True,
        "note": "Layout and active equipment assignments are candidate destination evidence only; this does not prove staging, fulfillment, or material readiness.",
    }


def line_current_state(
    order_no: str | None = None,
    line: str | None = None,
    part_no: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    schema = _schema('LINECONTROL')
    table = _table('LINECONTROL', 'LINE_LAST_STATE')
    clauses: list[str] = []
    binds: dict[str, Any] = {}
    if order_no is not None:
        clauses.append("ORDER_NO = :order_no")
        binds['order_no'] = order_no
    if line is not None:
        clauses.append("LINE = :line")
        binds['line'] = line
    if part_no is not None:
        clauses.append("PART_NO = :part_no")
        binds['part_no'] = part_no
    sql = f"SELECT * FROM {schema}.{table}"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    rows = _rows(sql, binds, limit)
    page_exhausted = len(rows) < limit
    return {
        "order_no": order_no or "",
        "line": line or "",
        "part_no": part_no or "",
        "rows": rows,
        "row_count": len(rows), "limit": limit,
        "page_exhausted": page_exhausted, "scope_complete": page_exhausted,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "source": "LINECONTROL.LINE_LAST_STATE",
        "note": "ORDER_NO and ORDER_NO_WIP are distinct and are not collapsed; this is a current-state snapshot, not a historical quality population.",
    }


def line_events(
    line_id: int | None = None,
    order_id: int | None = None,
    operation_no: int | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    schema = _schema('LINECONTROL')
    table = _table('LINECONTROL', 'V_LINE_EVENTS_DETAIL')
    clauses: list[str] = []
    binds: dict[str, Any] = {}
    if line_id is not None:
        clauses.append("LINE_ID = :line_id")
        binds['line_id'] = line_id
    if order_id is not None:
        clauses.append("ORDER_ID = :order_id")
        binds['order_id'] = order_id
    if operation_no is not None:
        clauses.append("OPERATION_NO = :operation_no")
        binds['operation_no'] = operation_no
    sql = f"SELECT * FROM {schema}.{table}"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    rows = _rows(sql, binds, limit)
    page_exhausted = len(rows) < limit
    return {
        "line_id": line_id, "order_id": order_id, "operation_no": operation_no,
        "rows": rows, "row_count": len(rows), "limit": limit,
        "page_exhausted": page_exhausted, "scope_complete": page_exhausted,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "order_id_semantics": "numeric ORDER_ID is a Line Control bridge identifier, not a shop order number.",
    }


def line_output(
    line_id: int | None = None,
    order_id: int | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    schema = _schema('LINECONTROL')
    table = _table('LINECONTROL', 'V_LINE_OUTPUT')
    clauses: list[str] = []
    binds: dict[str, Any] = {}
    if line_id is not None:
        clauses.append("LINE_ID = :line_id")
        binds['line_id'] = line_id
    if order_id is not None:
        clauses.append("ORDER_ID = :order_id")
        binds['order_id'] = order_id
    sql = f"SELECT * FROM {schema}.{table}"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    rows = _rows(sql, binds, limit)
    page_exhausted = len(rows) < limit
    return {
        "line_id": line_id, "order_id": order_id, "rows": rows,
        "row_count": len(rows), "limit": limit,
        "page_exhausted": page_exhausted, "scope_complete": page_exhausted,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "time_scope": "undated PPH observations; V_LINE_OUTPUT does not expose a validated date/time interval",
        "source": "LINECONTROL.V_LINE_OUTPUT",
    }


def result_data_blob_sample(
    order_no: str | None = None,
    barcode: str | None = None,
    part_no: str | None = None,
    max_bytes: int = 16384,
) -> dict[str, Any]:
    """Return a bounded raw ICT BLOB prefix for one exact order/part/barcode."""
    filters = {
        "order_no": str(order_no or ""),
        "barcode": str(barcode or ""),
        "part_no": str(part_no or ""),
    }
    missing = [key for key, value in filters.items() if not value.strip()]
    if missing:
        raise ValueError(f"Exact BLOB sampling requires: {', '.join(missing)}")
    if any(value != value.strip() for value in filters.values()):
        raise ValueError("Exact BLOB filters must not contain surrounding whitespace")
    if len(filters["order_no"]) > 100 or len(filters["part_no"]) > 100:
        raise ValueError("order_no and part_no must be at most 100 characters")
    if len(filters["barcode"]) > 50:
        raise ValueError("barcode must be at most 50 characters")
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1 <= max_bytes <= 16_384:
        raise ValueError("max_bytes must be an integer between 1 and 16384")

    chunk_size = 1_800
    chunk_count = (max_bytes + chunk_size - 1) // chunk_size
    chunk_selects = []
    binds: dict[str, Any] = dict(filters)
    for chunk_index in range(chunk_count):
        chunk_length = min(chunk_size, max_bytes - chunk_index * chunk_size)
        chunk_offset = 1 + chunk_index * chunk_size
        chunk_selects.append(
            "RAWTOHEX(DBMS_LOB.SUBSTR(result_data, "
            f":chunk_length_{chunk_index}, :chunk_offset_{chunk_index})) "
            f"AS raw_hex_{chunk_index}"
        )
        binds[f"chunk_length_{chunk_index}"] = chunk_length
        binds[f"chunk_offset_{chunk_index}"] = chunk_offset
    sql = (
        "SELECT order_no, part_no, barcode, input_date, machine_id, idx, status, first_time, "
        "JSON_VALUE(result_data, '$.boardName') AS board_name, "
        "JSON_VALUE(result_data, '$.ver') AS program_version, "
        "DBMS_LOB.GETLENGTH(result_data) AS size_bytes, "
        + ", ".join(chunk_selects)
        + " FROM TRACE.DATA_ICT WHERE order_no = :order_no "
        "AND part_no = :part_no AND barcode = :barcode "
        "AND result_data IS NOT NULL "
        "ORDER BY input_date DESC NULLS LAST, idx DESC FETCH FIRST 1 ROWS ONLY"
    )
    rows = _rows(sql, binds, 1, timeout_ms=30_000)
    if not rows:
        return {
            "found": False,
            **filters,
            "source": "TRACE.DATA_ICT.RESULT_DATA",
            "size_bytes": None,
            "returned_bytes": 0,
            "max_bytes": max_bytes,
            "truncated": False,
            "utf8_valid": None,
            "raw_base64": "",
            "utf8_preview": "",
            "selection_basis": "exact ORDER_NO + PART_NO + BARCODE; non-null RESULT_DATA",
        }

    row = rows[0]
    raw_hex = "".join(
        str(row.get(f"RAW_HEX_{chunk_index}") or "")
        for chunk_index in range(chunk_count)
    )
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise RuntimeError("Oracle returned an invalid RAWTOHEX BLOB prefix") from exc
    size_bytes = int(row.get("SIZE_BYTES") or 0)
    if len(raw) > max_bytes or len(raw) > size_bytes:
        raise RuntimeError("Oracle returned a BLOB prefix larger than its requested/source size")
    try:
        preview = raw.decode("utf-8")
        utf8_valid = True
    except UnicodeDecodeError:
        preview = raw.decode("utf-8", errors="replace")
        utf8_valid = False

    return {
        "found": True,
        "order_no": row.get("ORDER_NO") or filters["order_no"],
        "part_no": row.get("PART_NO") or filters["part_no"],
        "barcode": row.get("BARCODE") or filters["barcode"],
        "input_date": row.get("INPUT_DATE"),
        "machine_id": row.get("MACHINE_ID"),
        "idx": row.get("IDX"),
        "status": row.get("STATUS"),
        "first_time": row.get("FIRST_TIME"),
        "board_name": row.get("BOARD_NAME"),
        "program_version": row.get("PROGRAM_VERSION"),
        "source": "TRACE.DATA_ICT.RESULT_DATA",
        "size_bytes": size_bytes,
        "returned_bytes": len(raw),
        "max_bytes": max_bytes,
        "truncated": size_bytes > len(raw),
        "utf8_valid": utf8_valid,
        "raw_base64": base64.b64encode(raw).decode("ascii"),
        "utf8_preview": preview,
        "selection_basis": "latest INPUT_DATE then IDX within exact ORDER_NO + PART_NO + BARCODE",
    }


def ict_unit_test_evidence(
    order_no: str,
    part_no: str,
    barcode: str,
    limit: int = 10,
    include_test_steps: bool = True,
    include_raw_payload: bool = False,
) -> dict[str, Any]:
    """Return exact-barcode ICT attempt history and parsed RESULT_DATA evidence."""
    filters = {
        "order_no": str(order_no or ""),
        "part_no": str(part_no or ""),
        "barcode": str(barcode or ""),
    }
    missing = [key for key, value in filters.items() if not value.strip()]
    if missing:
        raise ValueError(f"Exact ICT evidence requires: {', '.join(missing)}")
    if any(value != value.strip() for value in filters.values()):
        raise ValueError("Exact ICT filters must not contain surrounding whitespace")
    if len(filters["order_no"]) > 100 or len(filters["part_no"]) > 100:
        raise ValueError("order_no and part_no must be at most 100 characters")
    if len(filters["barcode"]) > 50:
        raise ValueError("barcode must be at most 50 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ValueError("limit must be an integer between 1 and 50")
    if not isinstance(include_test_steps, bool) or not isinstance(include_raw_payload, bool):
        raise ValueError("include_test_steps and include_raw_payload must be booleans")

    mapping_sql_template = """SELECT DISTINCT internal_uid, external_uid,
                                      order_no_fa, part_no_fa, order_no_pcba, part_no_pcba
                               FROM TRACE.MES_INTERNAL_UID
                              WHERE {barcode_column} = :barcode
                                AND ((order_no_fa = :order_no AND part_no_fa = :part_no)
                                  OR (order_no_pcba = :order_no AND part_no_pcba = :part_no))
                              ORDER BY order_no_fa, part_no_fa, order_no_pcba, part_no_pcba"""
    mapping_source = "INTERNAL_UID"
    mapping_rows = _rows(
        mapping_sql_template.format(barcode_column="internal_uid"),
        filters,
        3,
        timeout_ms=30_000,
    )
    if not mapping_rows:
        mapping_source = "EXTERNAL_UID"
        mapping_rows = _rows(
            mapping_sql_template.format(barcode_column="external_uid"),
            filters,
            3,
            timeout_ms=30_000,
        )
    linked_pcba_pairs = {
        (str(row.get("ORDER_NO_PCBA") or ""), str(row.get("PART_NO_PCBA") or ""))
        for row in mapping_rows
        if row.get("ORDER_NO_PCBA") and row.get("PART_NO_PCBA")
    }
    resolved_internal_uids = {
        str(row.get("INTERNAL_UID") or "")
        for row in mapping_rows
        if row.get("INTERNAL_UID")
    }
    if len(linked_pcba_pairs) > 1 or len(resolved_internal_uids) > 1:
        return {
            "status": "AMBIGUOUS_IDENTITY",
            **filters,
            "identity_resolution": {
                "status": "AMBIGUOUS",
                "source": f"TRACE.MES_INTERNAL_UID.{mapping_source}",
                "candidate_pcba_pairs": [
                    {"order_no": order, "part_no": part}
                    for order, part in sorted(linked_pcba_pairs)
                ],
            },
            "attempts": [],
            "read_only": True,
        }
    ict_barcode = next(iter(resolved_internal_uids), filters["barcode"])
    if linked_pcba_pairs:
        ict_order_no, ict_part_no = next(iter(linked_pcba_pairs))
        identity_status = "LINKED_PCBA_RESOLVED"
    else:
        ict_order_no, ict_part_no = filters["order_no"], filters["part_no"]
        identity_status = (
            "UID_RESOLVED_DIRECT_ORDER" if resolved_internal_uids else "DIRECT_EXACT_SCOPE"
        )

    query_filters = {
        "order_no": ict_order_no,
        "part_no": ict_part_no,
        "barcode": ict_barcode,
    }
    binds = {**query_filters, "row_limit": limit + 1}
    sql = """SELECT * FROM (
                 SELECT order_no, part_no, barcode, input_date, machine_id,
                        idx, status, first_time, result_data
                   FROM TRACE.DATA_ICT
                  WHERE order_no = :order_no
                    AND part_no = :part_no
                    AND barcode = :barcode
                  ORDER BY input_date ASC NULLS FIRST, idx ASC
             )
             WHERE ROWNUM <= :row_limit"""
    rows = _rows(sql, binds, limit + 1, timeout_ms=30_000)
    has_more = len(rows) > limit
    selected = rows[:limit]
    attempts = []
    parsed_runs = []
    parse_errors = []
    event_rows = []

    for row in selected:
        metadata = {
            "order_no": row.get("ORDER_NO") or query_filters["order_no"],
            "part_no": row.get("PART_NO") or query_filters["part_no"],
            "barcode": row.get("BARCODE") or query_filters["barcode"],
            "input_date": row.get("INPUT_DATE"),
            "machine_id": row.get("MACHINE_ID"),
            "idx": row.get("IDX"),
            "status": row.get("STATUS"),
            "first_time": row.get("FIRST_TIME"),
        }
        result_data = row.get("RESULT_DATA")
        parsed = None
        parse_status = "NOT_AVAILABLE"
        if isinstance(result_data, dict) and "_blob" in result_data:
            parse_status = str(result_data["_blob"].get("reason") or "BLOB_NOT_DECODABLE")
        elif isinstance(result_data, (dict, str, bytes)):
            try:
                parsed = parse_ict_result_data(result_data, row_metadata=metadata)
                parse_status = "PARSED"
                parsed_runs.append(parsed)
            except (ValueError, TypeError) as exc:
                parse_status = "PARSE_ERROR"
                parse_errors.append({"idx": metadata["idx"], "error_type": type(exc).__name__})

        failure_analysis = analyze_ict_failure(parsed) if parsed is not None else None
        attempt = {
            **metadata,
            "board_name": parsed["program"]["board_name"] if parsed else None,
            "program_version": parsed["program"]["program_version"] if parsed else None,
            "payload_barcode_match": parsed["identity"]["barcode_match"] if parsed else None,
            "payload_parse_status": parse_status,
            "test_step_count": parsed["counts"]["test_step_count"] if parsed else None,
            "open_fail_count": parsed["counts"]["open_fail_count"] if parsed else None,
            "failure_analysis": failure_analysis,
        }
        if parsed is not None:
            if include_test_steps:
                attempt["test_steps"] = parsed["test_steps"]
            attempt["open_failures"] = parsed["open_failures"]
            if include_raw_payload:
                attempt["raw_payload"] = parsed["raw_payload"]
                attempt["raw_json"] = parsed["raw_json"]
        attempts.append(attempt)
        event_rows.append(metadata)

    unit_report = build_ict_unit_attempt_report(event_rows)
    catalog = build_ict_program_catalog(parsed_runs)
    all_parsed = len(parsed_runs) == len(selected)
    identity_mismatches = [
        attempt["idx"] for attempt in attempts
        if attempt["payload_parse_status"] == "PARSED"
        and attempt["payload_barcode_match"] is not True
    ]
    ordering_complete = unit_report["status"] == "VERIFIED"
    complete = (
        not has_more and all_parsed and not parse_errors
        and not identity_mismatches and ordering_complete
    )
    return {
        "status": (
            "NOT_FOUND" if not selected else
            "VERIFIED" if complete else
            "PARTIAL"
        ),
        **filters,
        "ict_order_no": query_filters["order_no"],
        "ict_part_no": query_filters["part_no"],
        "identity_resolution": {
            "status": identity_status,
            "source": f"TRACE.MES_INTERNAL_UID.{mapping_source}",
            "mapping_rows": len(mapping_rows),
            "ict_order_no": query_filters["order_no"],
            "ict_part_no": query_filters["part_no"],
            "requested_barcode": filters["barcode"],
            "ict_barcode": query_filters["barcode"],
            "resolved_internal_uid": query_filters["barcode"] if resolved_internal_uids else None,
        },
        "ict_barcode": query_filters["barcode"],
        "source": "TRACE.DATA_ICT",
        "payload_source": "TRACE.DATA_ICT.RESULT_DATA",
        "attempt_count": len(selected),
        "has_more": has_more,
        "page_exhausted": not has_more,
        "scope_complete": not has_more,
        "limit": limit,
        "parsed_attempt_count": len(parsed_runs),
        "parse_errors": parse_errors,
        "identity_mismatch_attempt_idxs": identity_mismatches,
        "attempt_ordering_complete": ordering_complete,
        "attempt_ordering": unit_report["units"][0] if unit_report["units"] else None,
        "attempts": attempts,
        "program_catalog": catalog,
        "semantics": {
            "status": "RAW_ONLY; no global STATUS mapping is applied",
            "first_time": "RAW_ONLY; FIRST_TIME is preserved from source",
            "measurements": "RAW_ONLY; units and markers are not normalized",
            "open_fail_body": "RAW_ONLY; leading token/step relation is an unverified candidate",
        },
        "read_only": True,
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }


def result_data_blob_samples(

    table_name: str,
    sample_size: int = 10,
    max_bytes: int = 16384,
) -> list[dict[str, Any]]:
    return []


def line_timeline(
    line_description: str,
    limit: int = 100,
    date_from: str | datetime.datetime | None = None,
    date_to: str | datetime.datetime | None = None,
    after_start_event: str | datetime.datetime | None = None,
    after_id: int | None = None,
) -> dict[str, Any]:
    """Read line-state intervals with stable keyset pagination and optional overlap window."""
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    if (date_from is None) != (date_to is None):
        raise ValueError("date_from and date_to must be supplied together")
    if (after_start_event is None) != (after_id is None):
        raise ValueError("after_start_event and after_id must be supplied together")
    if after_id is not None and (isinstance(after_id, bool) or int(after_id) < 0):
        raise ValueError("after_id must be a non-negative integer")
    schema = _schema("LINECONTROL")
    table = _table("LINECONTROL", "V_TIMELINE_BY_LINE")

    def _parse_local(value: str | datetime.datetime) -> datetime.datetime:
        parsed = value if isinstance(value, datetime.datetime) else datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            raise ValueError("line timeline timestamps must be local timezone-naive values")
        return parsed.replace(tzinfo=None)

    window_start = _parse_local(date_from) if date_from is not None else None
    window_end = _parse_local(date_to) if date_to is not None else None
    cursor_start = _parse_local(after_start_event) if after_start_event is not None else None
    if window_start is not None and window_end is not None and window_end <= window_start:
        raise ValueError("date_to must be later than date_from")

    cursor_expr = "NVL(start_event, TIMESTAMP '0001-01-01 00:00:00')"
    predicates = ["line_description = :line_description"]
    binds: dict[str, Any] = {"line_description": line_description}
    if window_start is not None and window_end is not None:
        predicates.extend((
            "start_event < TO_TIMESTAMP(:window_end, 'YYYY-MM-DD HH24:MI:SS.FF6')",
            "(end_event IS NULL OR end_event > TO_TIMESTAMP(:window_start, 'YYYY-MM-DD HH24:MI:SS.FF6'))",
        ))
        binds["window_start"] = window_start.strftime("%Y-%m-%d %H:%M:%S.%f")
        binds["window_end"] = window_end.strftime("%Y-%m-%d %H:%M:%S.%f")
    if cursor_start is not None:
        predicates.append(
            f"({cursor_expr} < TO_TIMESTAMP(:after_start_event, 'YYYY-MM-DD HH24:MI:SS.FF6') "
            f"OR ({cursor_expr} = TO_TIMESTAMP(:after_start_event, 'YYYY-MM-DD HH24:MI:SS.FF6') "
            "AND id < :after_id))"
        )
        binds["after_start_event"] = cursor_start.strftime("%Y-%m-%d %H:%M:%S.%f")
        binds["after_id"] = int(after_id)

    select_columns = (
        "id, line_description, line_status_id, description_en, color, dx_color, "
        "start_event, end_event, diff, "
        f"{cursor_expr} AS cursor_start_event"
    )
    if window_start is not None and window_end is not None:
        select_columns += (
            ", GREATEST(start_event, TO_TIMESTAMP(:window_start, 'YYYY-MM-DD HH24:MI:SS.FF6')) AS overlap_start"
            ", LEAST(NVL(end_event, TO_TIMESTAMP(:window_end, 'YYYY-MM-DD HH24:MI:SS.FF6')),"
            " TO_TIMESTAMP(:window_end, 'YYYY-MM-DD HH24:MI:SS.FF6')) AS overlap_end"
        )
    sql = (
        f"SELECT {select_columns} FROM {schema}.{table} "
        f"WHERE {' AND '.join(predicates)} "
        f"ORDER BY {cursor_expr} DESC, id DESC"
    )
    fetched = _rows(sql, binds, limit + 1, timeout_ms=30_000)
    has_more = len(fetched) > limit
    rows = fetched[:limit]
    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = {
            "after_start_event": last.get("CURSOR_START_EVENT") or last.get("cursor_start_event"),
            "after_id": int(last.get("ID") if last.get("ID") is not None else last.get("id")),
        }

    if window_start is not None and window_end is not None:
        for row in rows:
            start_value = row.get("OVERLAP_START") or row.get("overlap_start")
            end_value = row.get("OVERLAP_END") or row.get("overlap_end")
            if isinstance(start_value, datetime.date) and not isinstance(start_value, datetime.datetime):
                start_value = datetime.datetime.combine(start_value, datetime.time.min)
            if isinstance(end_value, datetime.date) and not isinstance(end_value, datetime.datetime):
                end_value = datetime.datetime.combine(end_value, datetime.time.min)
            if isinstance(start_value, str):
                start_value = datetime.datetime.fromisoformat(start_value)
            if isinstance(end_value, str):
                end_value = datetime.datetime.fromisoformat(end_value)
            if isinstance(start_value, datetime.datetime) and isinstance(end_value, datetime.datetime):
                row["OVERLAP_SECONDS"] = max(0.0, (end_value - start_value).total_seconds())
            else:
                row["OVERLAP_SECONDS"] = None

    page_exhausted = not has_more
    return {
        "line_description": line_description,
        "rows": rows,
        "row_count": len(rows),
        "limit": limit,
        "page_exhausted": page_exhausted,
        "scope_complete": page_exhausted,
        "has_more": has_more,
        "next_cursor": next_cursor,
        "cursor_key_unique": True,
        "after_start_event": cursor_start.isoformat(sep=" ") if cursor_start else None,
        "after_id": int(after_id) if after_id is not None else None,
        "window_start": window_start.isoformat(sep=" ") if window_start else None,
        "window_end": window_end.isoformat(sep=" ") if window_end else None,
        "window_seconds": (window_end - window_start).total_seconds() if window_start and window_end else None,
        "interval_overlap_applied": bool(window_start and window_end),
        "observed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "source": "LINECONTROL.V_TIMELINE_BY_LINE",
        "note": "State intervals are clipped to the requested window. Calendar-window productive share is not official planned-time availability until the shift calendar and planned downtime rules are validated.",
    }
# ALL_INDEXES queries (lines 6050-6100)
# Need to see them to identify which ones have OWNER = :t_owner



# ---------------------------------------------------------------------------
# Fixed-purpose metadata-only tool: TRACE.SHOP_ORDER_HISTORY
# ---------------------------------------------------------------------------
# UQ-004: oracle_mes_table_access_metadata — zero-arg, fixed-target tool
# ---------------------------------------------------------------------------

# Private closed key mapping for the nine allowed dictionary queries.

_TABLE_ACCESS_ROW_LIMIT = 100
_TABLE_ACCESS_FETCH_LIMIT = _TABLE_ACCESS_ROW_LIMIT + 1

_TABLE_ACCESS_SQL: tuple[tuple[str, str], ...] = (
    (
        "ALL_OBJECTS",
        "\n".join([
            "SELECT OWNER, OBJECT_NAME, OBJECT_TYPE",
            "FROM ALL_OBJECTS",
            "WHERE OWNER = :t_owner AND OBJECT_NAME = :t_table",
            "ORDER BY OBJECT_TYPE FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_TABLES",
        "\n".join([
            "SELECT OWNER, TABLE_NAME, PARTITIONED, NUM_ROWS, BLOCKS, LAST_ANALYZED, TEMPORARY, IOT_TYPE, CLUSTER_NAME",
            "FROM ALL_TABLES",
            "WHERE OWNER = :t_owner AND TABLE_NAME = :t_table",
            "ORDER BY TABLE_NAME FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_PART_TABLES",
        "\n".join([
            "SELECT OWNER, TABLE_NAME, PARTITIONING_TYPE, SUBPARTITIONING_TYPE, PARTITION_COUNT, DEF_TABLESPACE_NAME",
            "FROM ALL_PART_TABLES",
            "WHERE OWNER = :t_owner AND TABLE_NAME = :t_table",
            "ORDER BY TABLE_NAME FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_PART_KEY_COLUMNS",
        "\n".join([
            "SELECT OWNER, NAME, OBJECT_TYPE, COLUMN_NAME, COLUMN_POSITION",
            "FROM ALL_PART_KEY_COLUMNS",
            "WHERE OWNER = :t_owner AND NAME = :t_table AND OBJECT_TYPE = 'TABLE'",
            "ORDER BY COLUMN_POSITION FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_INDEXES",
        "\n".join([
            "SELECT OWNER, INDEX_NAME, INDEX_TYPE, TABLE_OWNER, TABLE_NAME,",
            "UNIQUENESS, STATUS, BLEVEL, LEAF_BLOCKS, DISTINCT_KEYS,",
            "NUM_ROWS, CLUSTERING_FACTOR, FUNCIDX_STATUS, VISIBILITY, COMPRESSION",
            "FROM ALL_INDEXES",
            "WHERE TABLE_OWNER = :t_owner AND TABLE_NAME = :t_table",
            "ORDER BY INDEX_NAME FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_IND_COLUMNS",
        "\n".join([
            "SELECT INDEX_OWNER, INDEX_NAME, TABLE_OWNER, TABLE_NAME,",
            "COLUMN_NAME, COLUMN_POSITION, COLUMN_LENGTH, CHAR_LENGTH, DESCEND",
            "FROM ALL_IND_COLUMNS",
            "WHERE TABLE_OWNER = :t_owner AND TABLE_NAME = :t_table",
            "ORDER BY INDEX_NAME, COLUMN_POSITION FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_IND_EXPRESSIONS",
        "\n".join([
            "SELECT INDEX_OWNER, INDEX_NAME, TABLE_OWNER, TABLE_NAME,",
            "COLUMN_EXPRESSION, COLUMN_POSITION",
            "FROM ALL_IND_EXPRESSIONS",
            "WHERE TABLE_OWNER = :t_owner AND TABLE_NAME = :t_table",
            "ORDER BY INDEX_NAME, COLUMN_POSITION FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_CONSTRAINTS",
        "\n".join([
            "SELECT OWNER, CONSTRAINT_NAME, CONSTRAINT_TYPE, TABLE_NAME,",
            "R_OWNER, R_CONSTRAINT_NAME, DELETE_RULE, STATUS, DEFERRABLE,",
            "DEFERRED, VALIDATED, GENERATED, BAD, RELY, LAST_CHANGE,",
            "INDEX_OWNER, INDEX_NAME, INVALID, VIEW_RELATED",
            "FROM ALL_CONSTRAINTS",
            "WHERE OWNER = :t_owner AND TABLE_NAME = :t_table",
            "ORDER BY CONSTRAINT_TYPE, CONSTRAINT_NAME FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
    (
        "ALL_CONS_COLUMNS",
        "\n".join([
            "SELECT OWNER, CONSTRAINT_NAME, TABLE_NAME, COLUMN_NAME, POSITION",
            "FROM ALL_CONS_COLUMNS",
            "WHERE OWNER = :t_owner AND TABLE_NAME = :t_table",
            "ORDER BY CONSTRAINT_NAME, POSITION FETCH NEXT 101 ROWS ONLY",
        ]),
    ),
)

_TABLE_ACCESS_BINDS: dict[str, str] = {
    "t_owner": "TRACE",
    "t_table": "SHOP_ORDER_HISTORY",
}


def table_access_metadata() -> dict[str, Any]:
    # Fixed-target metadata only; one sentinel row detects truncation at the 100-row response cap.
    result: dict[str, Any] = {
        "owner": "TRACE",
        "table": "SHOP_ORDER_HISTORY",
        "page_limit": _TABLE_ACCESS_ROW_LIMIT,
        "metadata_sources": [],
        "errors": [],
        "scope_complete": False,
        "truncated": False,
    }
    has_metadata = False
    has_any_error = False
    has_any_truncation = False

    for source_name, sql in _TABLE_ACCESS_SQL:
        try:
            fetched_rows = _rows(
                sql,
                _TABLE_ACCESS_BINDS,
                limit=_TABLE_ACCESS_FETCH_LIMIT,
                timeout_ms=30_000,
            ) or []
        except Exception as exc:  # noqa: BLE001
            has_any_error = True
            result["errors"].append({
                "source": source_name,
                "error": type(exc).__name__,
                "message": str(exc)[:240],
            })
            result["metadata_sources"].append({
                "source": source_name,
                "status": "ERROR",
                "row_count": 0,
                "fetched_count": 0,
                "page_limit": _TABLE_ACCESS_ROW_LIMIT,
                "has_more": False,
                "scope_complete": False,
                "rows": [],
            })
            continue

        has_more = len(fetched_rows) > _TABLE_ACCESS_ROW_LIMIT
        rows = fetched_rows[:_TABLE_ACCESS_ROW_LIMIT]
        has_metadata = has_metadata or bool(rows)
        has_any_truncation = has_any_truncation or has_more
        result["metadata_sources"].append({
            "source": source_name,
            "status": "TRUNCATED" if has_more else ("OK" if rows else "EMPTY"),
            "row_count": len(rows),
            "fetched_count": len(fetched_rows),
            "page_limit": _TABLE_ACCESS_ROW_LIMIT,
            "has_more": has_more,
            "scope_complete": not has_more,
            "rows": rows,
        })

    result["scope_complete"] = not has_any_error and not has_any_truncation
    result["truncated"] = has_any_truncation
    result["completeness"] = "COMPLETE" if result["scope_complete"] else "PARTIAL"
    if has_any_error:
        result["status"] = "PARTIAL_ERROR"
    elif has_any_truncation:
        result["status"] = "TRUNCATED"
    elif has_metadata:
        result["status"] = "OK"
    else:
        result["status"] = "NO_METADATA_ROWS"
    return result
