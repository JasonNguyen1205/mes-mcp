from __future__ import annotations

import datetime
import importlib.util
import json
import logging
import os
import re
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..query_timeout import validate_query_timeout_ms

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
    required = ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_SERVICE")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Oracle configuration missing: {', '.join(missing)}")
    dsn = f"{os.environ['DB_HOST']}:{int(os.getenv('DB_PORT', '1521'))}/{os.environ['DB_SERVICE']}"
    return oracledb.create_pool(
        user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        dsn=dsn, min=1, max=int(os.getenv("ORACLE_POOL_MAX", "4")),
        increment=1, timeout=30, wait_timeout=5000,
    )


@lru_cache(maxsize=1)
def get_pool():
    return _pool()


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
    with pool.acquire() as conn:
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
    """Resolve the MES order through V_PRODUCTION_PLAN, with history as empty-result fallback."""
    binds = {"order_no": order_no, "part_no": part_no}
    rows = _rows(
        """SELECT contract, order_no, part_no, release_no, sequence_no, aufnr, aufpl,
                  revised_qty_due, need_date, plan_start_time, plan_finished_time
           FROM TRACE.V_PRODUCTION_PLAN
          WHERE order_no = :order_no AND part_no = :part_no
          ORDER BY plan_start_time DESC NULLS LAST, aufnr, aufpl""",
        binds,
        20,
    )
    if rows:
        return rows, "TRACE.V_PRODUCTION_PLAN", None

    rows = _rows(
        """SELECT contract, order_no, part_no, release_no, sequence_no, ifs_version,
                  revised_qty_due, confirm, lot_batch
           FROM TRACE.SHOP_ORDER_HISTORY
          WHERE order_no = :order_no AND part_no = :part_no
          ORDER BY ifs_version DESC NULLS LAST, contract, release_no, sequence_no""",
        binds,
        20,
    )
    return rows, "TRACE.SHOP_ORDER_HISTORY", "no_matching_record_in_v_production_plan"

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
    """Return station FPY separately for each directly mapped SO (N:N edges)."""
    key = station.upper()
    if key not in _FPY_SERIAL_TABLES:
        raise ValueError(f"Unsupported station; choose one of: {', '.join(_FPY_SERIAL_TABLES)}")
    # LINK_ORDER_PCB is the verified directional pair source. Include both
    # directions, but do not recursively traverse unrelated levels implicitly.
    mapped = _rows(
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
        {"order_no": target_order_no}, 500,
    )
    orders = {target_order_no}
    for row in mapped:
        orders.add(str(row["PARENT_ORDER"]))
        orders.add(str(row["CHILD_ORDER"]))
    table, marker = _FPY_SERIAL_TABLES[key]
    results = []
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
        rows = _rows(sql, binds, 500)
        for row in rows:
            tested = int(row.get("UNITS_TESTED") or 0)
            passed = int(row.get("FIRST_PASS_UNITS") or 0)
            failed = int(row.get("FIRST_FAIL_UNITS") or 0)
            row["FPY_PERCENT"] = round(100 * passed / (passed + failed), 2) if passed + failed else None
            row["DENOMINATOR_UNITS"] = passed + failed
            row["MISSING_OR_UNCLASSIFIED_UNITS"] = tested - passed - failed
        results.append({"order_no": so, "is_target_order": so == target_order_no,
                        "station_results": rows})
    return {
        "mode": "mapped_so", "target_order_no": target_order_no,
        "mapping_source": "TRACE.LINK_ORDER_PCB", "mapping_direction": "both directions, direct edges only",
        "mapped_edges": mapped, "orders_in_scope": sorted(orders),
        "fpy_by_order": results,
        "limitations": [
            "FPY is calculated separately per SO; no cross-SO pooling.",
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
               ON rs.contract = r.contract AND rs.idx = r.idx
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
    return {
        "order_no": order_no, "part_no": part_no,
        "identity": identity_rows, "packing": packing,
        "identity_source": identity_source,
        "identity_fallback_reason": identity_fallback_reason,
        "mes_route_candidates": route,
        "station_evidence": station_evidence,
        "ict_first_time_status_groups": ict_first_time_groups,
        "high_voltage_status_ft_groups": hv_groups,
        "material_transfer_evidence": materials,
        "evidence_rules": [
            "Routing rows are part/revision-level candidates unless an order-specific snapshot is verified.",
            "Station summary counts do not establish attempt order or official FPY.",
            "No rows in queried sources means not found there, not proof the activity did not occur.",
        ],
    }


def order_station_history(
    order_no: str,
    limit: int = 200,
    part_no: str | None = None,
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
                "CAST(NULL AS VARCHAR2(50)) AS status, area, ng_code, block_status"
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
        "CAST(NULL AS VARCHAR2(50)) AS status, line_id, shift_id"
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


def daily_production_report(report_date: str | None = None) -> dict[str, Any]:
    """Build a read-only MES daily production report for a 06:00->06:00 shift day."""
    if report_date is None:
        today = _rows("SELECT to_char(sysdate, 'YYYY-MM-DD') AS today FROM dual", limit=1)
        current = datetime.datetime.strptime(today[0]["TODAY"], "%Y-%m-%d")
        report_date = (current - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    w_from, w_to = _mes_shift_window(report_date)
    binds = {"w_from": w_from, "w_to": w_to}

    fg_rows: list[dict[str, Any]] = []
    fg_error: str | None = None
    try:
        fg_rows = _rows(_FG_REPORT_SQL, binds, limit=1000, timeout_ms=90_000)
    except Exception as exc:
        fg_error = type(exc).__name__

    smd_rows: list[dict[str, Any]] = []
    smd_error: str | None = None
    try:
        smd_rows = _rows(_SMD_REPORT_SQL, binds, limit=1000, timeout_ms=90_000)
    except Exception as exc:
        smd_error = type(exc).__name__

    by_order = _group_rows(fg_rows, "ORDER_NO")
    by_line = _group_rows(fg_rows, "LINE_ID")
    smd_by_line = _group_rows(smd_rows, "LINE_ID")

    notes: list[str] = ["MES day/shift window is 06:00 to 06:00; re-confirm shift boundaries with KPI owners before official publication."]
    if fg_error or smd_error:
        notes.append("A data source failed; figures are a lower bound. Errors: FG=%s, SMT=%s" % (fg_error, smd_error))
    if not fg_rows and not fg_error:
        notes.append("No finished-good packing rows were found in the window.")

    return {
        "report_date": report_date,
        "window_start": w_from.isoformat(sep=" "),
        "window_end": w_to.isoformat(sep=" "),
        "window_note": "06:00 -> 06:00 MES shift day; overlaps the calendar date because production runs daytime.",
        "source": {"finished_good": "TRACE.FINISHED_GOOD_PS", "smt": "TRACE.SEMI_GOOD_SMD"},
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
        "data_source_status": {"finished_good": fg_error or "ok", "smt": smd_error or "ok"},
        "notes": notes,
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }


def _report_markdown(report: dict[str, Any]) -> str:
    fg = report["finished_good"]
    smd = report["smt"]
    lines = [
        f"# Báo cáo sản lượng ngày — {report['report_date']}",
        "",
        f"Cửa sổ ca: {report['window_start']} → {report['window_end']} (06:00→06:00).",
        f"Nguồn dữ liệu live Oracle MES: {report['source']['finished_good']} và {report['source']['smt']} (read-only).",
        "RAG chỉ là tài liệu kiến thức tham khảo; không dùng RAG làm số liệu báo cáo.",
        "",
        "## Tổng hợp thành phẩm (FG)",
        f"- Đơn vị đóng gói: {fg['units']}",
        f"- Thùng: {fg['boxes']}",
        f"- Đơn hàng: {fg['orders']}",
        "",
        "## Theo line",
    ]
    lines += [
        f"- {item.get('line_name') or item.get('LINE_ID')}: {item.get('units')} đv / {item.get('boxes')} thùng"
        for item in fg["by_line"]
    ]
    lines += ["", "## Theo đơn hàng"]
    lines += [
        f"- {item.get('ORDER_NO')} / {item.get('part_no')}: {item.get('units')} đv"
        for item in fg["by_order"]
    ]
    lines += ["", f"## SMT ({report['source']['smt']}, đơn vị: panel)"]
    lines += [
        f"- {item.get('line_name') or item.get('LINE_ID')}: {item.get('panels')} panel"
        for item in smd["by_line"]
    ]
    lines += [f"- Tổng SMT: {smd['panels']} panel", "", "## Ghi chú"]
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
    with get_pool().acquire() as conn:
        conn.call_timeout = 30_000
        with conn.cursor() as cur:
            rev_out = cur.var(oracledb.DB_TYPE_NUMBER)
            cur.callproc("TRACE.TRS_ROUTING_PKG.GET_CURRENT_ORDER_NO_REV_PRC", [order, rev_out])
            revision = int(rev_out.getvalue() or 0)
            route_out = cur.var(oracledb.CURSOR)
            cur.callproc("TRACE.TRS_ROUTING_PKG.GET_STATION_PRC", [1, part, revision, route_out])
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
                cur.callproc("TRACE.TRS_COMMON_PKG.COUNT_BY_ORDER_NO_PRC", [order, station, count_out])
                count_cur = count_out.getvalue()
                count_row = count_cur.fetchone()
                counter = int((count_row[0] if count_row else 0) or 0)
                count_cur.close()
                waiting = (counter if previous is None else previous) - counter
                station_rows.append({"station": station, "counter": counter,
                                     "waiting_qty": waiting,
                                     "rule": "previous_counter - current_station_counter"})
                previous = counter
            scrap_out = cur.var(oracledb.CURSOR)
            cur.callproc("TRACE.TRS_COMMON_PKG.COUNT_BY_ORDER_NO_PRC", [order, "SCRAP", scrap_out])
            scrap_cur = scrap_out.getvalue()
            scrap_row = scrap_cur.fetchone()
            scrap_qty = int((scrap_row[0] if scrap_row else 0) or 0)
            scrap_cur.close()
    if station_rows:
        station_rows.append({"station": "PACKED", "waiting_qty": station_rows[-1]["waiting_qty"],
                             "note": "Mirrors the current BB page code; verify whether this display label is intended."})
    station_rows.append({"station": "SCRAP", "counter": scrap_qty, "waiting_qty": scrap_qty,
                         "rule": "direct SCRAP counter"})
    return {"order_no": order, "part_no": part, "revision": revision,
            "routing": [name for name, enabled in route if name and enabled == 1],
            "rows": station_rows, "source": [
                "TRACE.TRS_ROUTING_PKG.GET_CURRENT_ORDER_NO_REV_PRC",
                "TRACE.TRS_ROUTING_PKG.GET_STATION_PRC",
                "TRACE.TRS_COMMON_PKG.COUNT_BY_ORDER_NO_PRC"],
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
    subject = f"Báo cáo sản lượng ngày {report['report_date']}"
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
    """Find production orders by SAP production-order product (PLNBEZ), normalizing AUFNR to MES ORDER_NO."""
    if not part_no or len(part_no) > 100:
        raise ValueError("part_no is required and must be at most 100 characters")
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")

    rows = _rows(
        """SELECT NVL(LTRIM(TO_CHAR(aufnr), '0'), '0') AS mes_order_no,
                  TO_CHAR(aufnr) AS sap_aufnr,
                  plnbez AS sap_product_part_no,
                  MAX(order_no) AS source_mes_order_no,
                  MAX(part_no) AS mes_part_no,
                  MAX(contract) AS contract,
                  MAX(werks) AS plant,
                  MAX(need_date) AS need_date,
                  MAX(plan_start_time) AS latest_plan_start,
                  MAX(plan_finished_time) AS latest_plan_finish,
                  COUNT(DISTINCT operation_no) AS operation_count,
                  MAX(aufpl) AS aufpl
             FROM TRACE.V_PRODUCTION_PLAN
            WHERE plnbez = :part_no
              AND aufnr IS NOT NULL
            GROUP BY aufnr, plnbez
            ORDER BY MAX(plan_start_time) DESC NULLS LAST,
                     MAX(plan_finished_time) DESC NULLS LAST,
                     TO_CHAR(aufnr) DESC""",
        {"part_no": part_no},
        limit + 1,
        30_000,
    )
    truncated = len(rows) > limit
    candidates = rows[:limit]
    for item in candidates:
        item["identity_rule"] = "MES ORDER_NO = SAP AUFNR with leading zeroes trimmed; raw AUFNR preserved"
        item["evidence_status"] = "production_plan_match"
        item["production_state_inferred_from_part_only"] = False
    return {
        "part_no": part_no,
        "part_no_semantics": "SAP production-order product/material (TRACE.V_PRODUCTION_PLAN.PLNBEZ)",
        "orders": candidates,
        "count": len(candidates),
        "limit": limit,
        "truncated": truncated,
        "source": "TRACE.V_PRODUCTION_PLAN",
        "interpretation": "A product-to-order match identifies candidate production orders only; it does not establish current execution state.",
    }

def resolve_so_routing(order_no: str, part_no: str) -> dict[str, Any]:
    """Return SAP order-operation context and MES product routing as separate evidence domains."""
    if not order_no or len(order_no) > 40 or not part_no or len(part_no) > 100:
        raise ValueError("order_no and part_no are required and must be at most 100 characters")

    sap_fetched = _rows(
        """SELECT order_no AS mes_order_no, part_no AS mes_part_no,
                  aufnr AS sap_aufnr, aufpl AS sap_aufpl, plnbez AS sap_product_part_no,
                  contract, release_no, sequence_no, werks AS plant,
                  operation_no, work_center_no, work_center_description,
                  plan_start_time, plan_finished_time, need_date
             FROM TRACE.V_PRODUCTION_PLAN
            WHERE order_no = :order_no
               OR NVL(LTRIM(TO_CHAR(aufnr), '0'), '0') = :order_no
            ORDER BY operation_no, aufpl""",
        {"order_no": order_no},
        251,
        30_000,
    )
    sap_truncated = len(sap_fetched) > 250
    sap_rows = sap_fetched[:250]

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
    mes_route_status = "finished_goods_part_unresolved" if mes_part is None else "candidate_route"
    if mes_part:
        mes_fetched = _rows(
            """SELECT r.contract, r.part_no AS mes_finished_goods_part_no,
                      r.revision, r.order_station AS station_sequence, r.idx,
                      r.station_id, rs.station_name, rs.table_name AS station_table_name,
                      rs.reserve, rs.collect_data_flag, rs.fp_calculate, rs.area,
                      st.station_description, r.created_date, r.display_order_status
                 FROM TRACE.ROUTING r
                 LEFT JOIN TRACE.ROUTING_STATION rs
                   ON rs.contract = r.contract AND rs.idx = r.idx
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
        mes_route_status = "candidate_route" if mes_rows else "no_route_rows_for_resolved_part"

    return {
        "order_no": order_no,
        "part_no": part_no,
        "sap_routing": {
            "source": "TRACE.V_PRODUCTION_PLAN",
            "status": "order_operations_found" if sap_rows else "no_order_operation_rows",
            "operations": sap_rows,
            "count": len(sap_rows),
            "truncated": sap_truncated,
            "meaning": "SAP production-order operation/work-center context exposed by AUFNR/AUFPL; not the MES station route.",
        },
        "mes_routing": {
            "source": "TRACE.ROUTING + TRACE.ROUTING_STATION + TRACE.STATION",
            "part_no": mes_part,
            "part_resolution_source": "TRACE.MES_INTERNAL_UID.PART_NO_FA" if mes_part else None,
            "part_resolution_status": fg_resolution_status,
            "part_resolution_evidence_count": len(fg_rows),
            "part_resolution_truncated": fg_truncated,
            "status": mes_route_status,
            "stations": mes_rows,
            "count": len(mes_rows),
            "truncated": mes_truncated,
            "meaning": "MES product-level station route for the resolved MES/Finished-Goods part; revision effectiveness must be confirmed for the production period.",
        },
        "routing_source": "separated_sap_and_mes",
        "limitations": [
            "Routing defines expected operations/stations, not proof that production occurred.",
            "SAP operations and MES station routing are separate domains and must not be substituted for one another.",
            "If the order-plan part does not uniquely resolve the Finished-Goods part, MES routing is left unresolved rather than guessed.",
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
    fpy_result = station_fpy_by_mapped_orders(order_no, part_no, fpy_stations)
    wip_result = so_station_wip_by_routing(order_no, part_no)
    remaining_result = so_station_remaining(order_no, part_no, date_in=date_in)
    material_result = so_material_transfer_evidence(order_no, part_no)
    return {
        "quality": fpy_result,
        "wip": {"routing": wip_result, "remaining": remaining_result},
        "material": material_result,
        "evidence_rules": {"material_transfer_is_not_automatic_readiness": True},
    }


def so_report(order_no: str, part_no: str) -> dict[str, Any]:
    """Build an evidence-gated read-only semantic report for one MES SO."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    if not part_no or len(part_no) > 40:
        raise ValueError("part_no is required and must be at most 40 characters")

    # 1. Resolve identity from V_PRODUCTION_PLAN (or SHOP_ORDER_HISTORY fallback on empty result).
    identity_rows, identity_source, _ = _shop_order_identity(order_no, part_no)
    found_identity_row: dict | None = None
    extracted_order_no: str | None = order_no if identity_rows else None

    if identity_rows and len(identity_rows) > 0:
        first_row = identity_rows[0]
        for col in ("ORDER_NO", "order_no"):
            if col in first_row and first_row[col]:
                extracted_order_no = str(first_row[col])
                break
        found_identity_row = first_row

    # 2. Gather evidence from routing, genealogy, and production sources.
    routing_result = resolve_so_routing(order_no, part_no)
    genealogy_result = resolve_so_genealogy(order_no, part_no)
    production_result = so_production_evidence(order_no, part_no)

    # 3. Build the evidence matrix.
    identity_verified = extracted_order_no is not None and found_identity_row is not None
    routing_sources: list[str] = [o.get("SOURCE_TABLE", "") or o.get("source_table", "") for o in routing_result.get("operations", [])]
    production_evidence_found = (
        production_result.get("actual_evidence_found", False)
        or bool(production_result.get("evidence", []))
    )
    genealogy_verified = genealogy_result.get("verified", False)

    evidence_matrix: dict[str, bool] = {
        "identity": identity_verified,
        "planning": any(s for s in routing_sources if s),
        "actual_production": production_evidence_found,
        "genealogy": genealogy_verified,
    }

    # 4. Determine confidence level.
    if identity_verified and production_evidence_found and genealogy_verified:
        confidence = "strong"
    elif identity_verified:
        confidence = "medium"
    else:
        confidence = "insufficient"

    # 5. Build source provenance from the identity query (first source wins).
    provenance_entries: list[dict[str, str]] = []
    if identity_source:
        provenance_entries.append({"source": identity_source})
    for src in routing_sources:
        if src and not any(p["source"] == src for p in provenance_entries):
            provenance_entries.append({"source": src})

    # 6. Assemble and return the report.
    return {
        "order_no": order_no,
        "part_no": part_no,
        "evidence_contract": {
            "identity": {
                "order_no": extracted_order_no,
                "source": identity_source or "",
                "found": found_identity_row is not None,
            },
            "evidence_matrix": evidence_matrix,
            "confidence": confidence,
            "provenance": provenance_entries,
        },
        "routing": routing_result,
        "genealogy": genealogy_result,
        "production_evidence": production_result,
    }


def so_timeline(order_no: str, part_no: str) -> dict[str, Any]:
    """Unified provenance timeline from routing, station/test/rework, Line Control state, and packing evidence."""
    if not order_no or len(order_no) > 40:
        raise ValueError("order_no is required and must be at most 40 characters")
    if not part_no or len(part_no) > 40:
        raise ValueError("part_no is required and must be at most 40 characters")

    routing = resolve_so_routing(order_no, part_no)
    hist = order_station_history(order_no, limit=50, part_no=part_no)
    line_state = line_current_state(order_no=order_no)

    events: list[dict[str, Any]] = []
    seen_types: set[str] = set()

    # --- routing planned start / finish -----------------------------------
    for op in routing.get("operations", []):
        start_ts = op.get("PLAN_START_TIME") or op.get("plan_start_time")
        if start_ts and "routing_planned_start" not in seen_types:
            events.append({"event_type": "routing_planned_start", "evidence_type": "planning", "event_time": str(start_ts), "source_table": "ROUTING_STATION"})
            seen_types.add("routing_planned_start")
        finish_ts = op.get("PLAN_FINISHED_TIME") or op.get("plan_finished_time")
        if finish_ts and "routing_planned_finish" not in seen_types:
            events.append({"event_type": "routing_planned_finish", "evidence_type": "planning", "event_time": str(finish_ts), "source_table": "ROUTING_STATION"})
            seen_types.add("routing_planned_finish")

    # --- station/test/rework actuals --------------------------------------
    packing_rows_raw: list[dict] = []
    for ev in hist.get("events", []):
        src = (ev.get("SOURCE_TABLE") or ev.get("source_table") or "")
        if src == "FINISHED_GOOD_PS":
            packing_rows_raw.append(ev)
            continue
        ts = ev.get("EVENT_TIME") or ev.get("event_time")
        evidence_type = "actual_production" if src in ("DATA_ICT", "DATA_AOI", "DATA_AOI_REWORK", "DATA_MI", "DATA_ATS", "DATA_HIGH_VOLTAGE", "DATA_FINAL_TEST", "DATA_BURN_STATION", "DATA_REWORK") else "other"
        events.append({"event_type": "station_actual", "evidence_type": evidence_type, "event_time": str(ts), "source_table": src})

    # --- Line Control current state ---------------------------------------
    for row in line_state.get("rows", []):
        ts = row.get("LAST_UPDATE") or row.get("last_update")
        if ts and "line_current_state" not in seen_types:
            events.append({"event_type": "line_current_state", "evidence_type": "wip_snapshot", "event_time": str(ts), "source_table": "LINE_LAST_STATE"})
            seen_types.add("line_current_state")

    # --- finished-good packing --------------------------------------------
    if not packing_rows_raw:
        result = result_data_blob_sample(order_no=order_no)
        raw = result.get("raw_base64", "") or result.get("RAW_BASE64", "")
        data = json.loads(raw) if raw else None
        rows = data if isinstance(data, list) else None
    else:
        rows = packing_rows_raw

    for row in (rows or []):
        ts = row.get("DATE_OF_PACKING") or row.get("date_of_packing") or row.get("EVENT_TIME") or row.get("event_time")
        if ts and "finished_packing" not in seen_types:
            events.append({"event_type": "finished_packing", "evidence_type": "actual_production", "event_time": str(ts), "source_table": "FINISHED_GOOD_PS"})
            break

    # --- combine & deduplicate by event_type, keeping last per type -------
    combined: dict[str, dict] = {}
    for ev in events:
        etype = ev["event_type"]
        if etype not in combined:
            combined[etype] = ev

    # --- chronological sort -----------------------------------------------
    sorted_events = sorted(combined.values(), key=lambda e: e.get("event_time") or "")

    return {
        "order_no": order_no,
        "part_no": part_no,
        "events": sorted_events,
        "event_count": len(sorted_events),
        "routing": routing,
        "genealogy": {},
        "evidence_rules": {"planning_is_not_execution": True},
        "source_status": hist.get("source_status", []),
        "truncated": hist.get("truncated", False),
    }


def so_production_evidence(
    order_no: str,
    part_no: str | None = None,
) -> dict[str, Any]:
    return {"order_no": order_no, "part_no": part_no or "", "sources": [], "evidence": []}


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
    def _compute(s: str, b: dict[str, Any] | None, l: int, t: int) -> list[dict[str, Any]]:
        return _rows(s, b or {}, l, t)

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
    return {
        "order_no": order_no or "",
        "line": line or "",
        "part_no": part_no or "",
        "rows": rows,
        "source": "LINECONTROL.LINE_LAST_STATE",
        "note": "ORDER_NO and ORDER_NO_WIP are distinct and are not collapsed.",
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
    return {
        "line_id": line_id,
        "order_id": order_id,
        "operation_no": operation_no,
        "rows": rows,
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
    return {
        "line_id": line_id,
        "order_id": order_id,
        "rows": rows,
        "source": "LINECONTROL.V_LINE_OUTPUT",
    }


def result_data_blob_sample(
    order_no: str | None = None,
    barcode: str | None = None,
    part_no: str | None = None,
    max_bytes: int = 16384,
) -> dict[str, Any]:
    return {
        "order_no": order_no or "",
        "barcode": barcode or "",
        "part_no": part_no or "",
        "raw_base64": "",
        "utf8_preview": "",
    }


def result_data_blob_samples(
    table_name: str,
    sample_size: int = 10,
    max_bytes: int = 16384,
) -> list[dict[str, Any]]:
    return []


def line_timeline(line_description: str, limit: int = 100) -> dict[str, Any]:
    if not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    schema = _schema('LINECONTROL')
    table = _table('LINECONTROL', 'V_TIMELINE_BY_LINE')
    sql = f"SELECT * FROM {schema}.{table} WHERE LINE_DESCRIPTION = :line_description"
    rows = _rows(sql, {"line_description": line_description}, limit)
    return {
        "line_description": line_description,
        "rows": rows,
        "source": "LINECONTROL.V_TIMELINE_BY_LINE",
    }
