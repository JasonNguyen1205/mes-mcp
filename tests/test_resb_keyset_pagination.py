"""Independent functional checks for SAP RESB demand pagination."""
import sqlite3
from unittest.mock import patch

from mes_mcp.connectors.sap_oracle import order_component_requirements


def test_resb_pagination_preserves_all_rows_across_dates_and_null_need_dates():
    """The complete DDIC key survives page boundaries, including duplicate RSNUM/RSPOS."""
    source_rows = [
        ("500", "000001030275", "0000000101", "0001", "1", "000000000000100001", "6730", "2026-10-21", "", "", "", "", "", "673C", "", 2, 10, 0, "ST", "", ""),
        ("500", "000001030275", "0000000101", "0001", "2", "000000000000100001", "6730", "2026-10-21", "", "", "", "", "", "673C", "", 2, 5, 0, "ST", "", ""),
        ("500", "000001030275", "0000000102", "0001", "1", "000000000000100002", "6730", "2026-10-22", "", "", "", "", "", "673C", "", 3, 7, 1, "ST", "", ""),
        ("500", "000001030275", "0000000103", "0001", "1", "000000000000100001", "6730", None, "", "", "", "", "", "673C", "", 4, 9, 2, "ST", "", ""),
        ("500", "000001030275", "0000000104", "0001", "1", "000000000000100003", "6730", None, "", "", "", "", "", "673C", "", 5, 11, 1, "ST", "", ""),
    ]
    expected_keys = [
        (row[7], row[5], row[2], row[3], row[4])
        for row in sorted(
            source_rows,
            key=lambda row: (row[7] is None, row[7] or "", row[5], row[2], row[3], row[4]),
        )
    ]

    with sqlite3.connect(":memory:") as connection:
        connection.row_factory = sqlite3.Row
        connection.create_function("NVL", 2, lambda value, fallback: fallback if value is None else value)
        connection.create_function("GREATEST", 2, max)
        connection.execute(
            """CREATE TABLE RESB (
                MANDT TEXT, AUFNR TEXT, RSNUM TEXT, RSPOS TEXT, RSART TEXT, MATNR TEXT,
                WERKS TEXT, BDTER TEXT, EBELN TEXT, EBELP TEXT, BANFN TEXT,
                BNFPO TEXT, CHARG TEXT, LGORT TEXT, SOBKZ TEXT, PLNUM TEXT,
                BDMNG REAL, ENMNG REAL, MEINS TEXT, XLOEK TEXT, KZEAR TEXT
            )"""
        )
        connection.executemany(
            "INSERT INTO RESB VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            source_rows,
        )

        def execute_generated_sql(sql, binds, limit=None, timeout_ms=None):
            sqlite_sql = sql.replace("SAPSR3.RESB@S4", "RESB")
            rows = connection.execute(sqlite_sql, binds).fetchmany(limit)
            return [dict(row) for row in rows]

        with (
            patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=execute_generated_sql) as query,
        ):
            result = order_component_requirements("1030275", limit=2)

    actual_keys = [
        (row["NEED_DATE"], row["MATNR"], row["RSNUM"], row["RSPOS"], row["RSART"])
        for row in result["rows"]
    ]
    assert actual_keys == expected_keys
    assert result["pagination_complete"] is True
    assert result["truncated_or_limited"] is False
    assert result["raw_rows_returned"] == len(source_rows)
    assert result["returned"] == len(source_rows)
    assert result["pagination_pages"] == 3
    assert query.call_count == 3
    assert len({(row["RSNUM"], row["RSPOS"], row["RSART"]) for row in result["rows"]}) == len(source_rows)
    assert [row["OPEN_QTY"] for row in result["rows"]] == [10, 5, 6, 7, 10]
