#!/usr/bin/env python3
import asyncio, json, sys, re, subprocess

SQLS = {
    "data_ats": "SELECT * FROM (SELECT * FROM TRACE.data_ats WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY input_date DESC) WHERE ROWNUM <= 5",
    "link_barcode_housing": "SELECT * FROM (SELECT * FROM TRACE.link_barcode_housing WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_link DESC) WHERE ROWNUM <= 5",
    "data_customer_report": "SELECT * FROM (SELECT * FROM TRACE.data_customer_report WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_pack DESC) WHERE ROWNUM <= 5",
    "finished_good_ps": "SELECT * FROM (SELECT * FROM TRACE.finished_good_ps WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_packing DESC) WHERE ROWNUM <= 5",
    "finished_good_ps_history": "SELECT * FROM (SELECT * FROM TRACE.finished_good_ps_history WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_packing DESC) WHERE ROWNUM <= 5",
    "data_rework": "SELECT * FROM (SELECT * FROM TRACE.data_rework WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_rework DESC) WHERE ROWNUM <= 5",
    "data_ict": "SELECT * FROM (SELECT * FROM TRACE.data_ict WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY input_date DESC) WHERE ROWNUM <= 5",
    "link_order_pcb": "SELECT * FROM (SELECT * FROM TRACE.link_order_pcb WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY link_date DESC) WHERE ROWNUM <= 5",
}

COUNT_SQLS = {
    "data_ats": "SELECT COUNT(*) FROM TRACE.data_ats WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "link_barcode_housing": "SELECT COUNT(*) FROM TRACE.link_barcode_housing WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "data_customer_report": "SELECT COUNT(*) FROM TRACE.data_customer_report WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "finished_good_ps": "SELECT COUNT(*) FROM TRACE.finished_good_ps WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "finished_good_ps_history": "SELECT COUNT(*) FROM TRACE.finished_good_ps_history WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "data_rework": "SELECT COUNT(*) FROM TRACE.data_rework WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "data_ict": "SELECT COUNT(*) FROM TRACE.data_ict WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "link_order_pcb": "SELECT COUNT(*) FROM TRACE.link_order_pcb WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
}

def get_count(result):
    m = re.search(r'"COUNT\(\*\)\":\s*(\d+)', result)
    return m.group(1) if m else "N/A"

async def call_tool(proc, sql):
    req = {"jsonrpc":"2.0","id":42,"method":"tools/call","params":{"name":"oracle_mes_read_only_query","arguments":{"sql":sql}}}
    proc.stdin.write((json.dumps(req)+"\n").encode())
    await proc.stdin.drain()
    raw = await proc.stdout.readline()
    resp = json.loads(raw)
    content = resp.get("result",{}).get("content",[])
    return content[0].get("text","(empty)") if content else "(empty)"

async def send_req(proc, msg_id, method, params):
    req = {"jsonrpc":"2.0","id":msg_id,"method":method,"params":params}
    proc.stdin.write((json.dumps(req)+"\n").encode())
    await proc.stdin.drain()
    return json.loads(await proc.stdout.readline())


async def main():
    proc = await asyncio.create_subprocess_exec(
        "/home/jason_nguyen/mes-mcp/.venv/bin/python3", "-m", "mes_mcp",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=subprocess.DEVNULL,
        cwd="/home/jason_nguyen/mes-mcp"
    )
    await send_req(proc, 1, "initialize", {"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"query-v2","version":"1.0"}})
    await send_req(proc, 2, "notifications/initialized", {})

    print("="*80)
    print("SO 1030552 / PART 01858980 - TRACE SCHEMA EVIDENCE REPORT")
    print("="*80)

    mid_cols_sql = "SELECT column_name FROM TRACE.all_tab_columns WHERE table_name = 'MES_INTERNAL_UID' ORDER BY column_id"
    mid_cols = await call_tool(proc, mid_cols_sql)
    print(f"\n--- TABLE: mes_internal_uid (column discovery) ---")
    col_matches = re.findall(r'"column_name":\s*"([^"]+)"', mid_cols)
    order_cols = [c for c in col_matches if 'ORDER' in c.upper() and 'NO' in c.upper()]
    part_cols = [c for c in col_matches if 'PART' in c.upper() or 'PART_NO' in c.upper()]
    print(f"Order columns: {order_cols}")
    print(f"Part columns: {part_cols}")

    mid_sql = "SELECT * FROM TRACE.mes_internal_uid WHERE (" + " OR ".join([c+"='1030552'" for c in order_cols]) + ") AND (" + " OR ".join([c+" IN ('1858977','1858980') OR "+c+" IN ('01858977','01858980')" for c in part_cols]) + ")"


    print(f"\n--- TABLE SAMPLE ROWS ---")
    for name, sql in SQLS.items():
        print(f"\n=== {name} ===")
        result = await call_tool(proc, sql)
        if "ORA-00942" in result:
            print("Table or view does not exist - 0 rows found")
        elif '"rows"' in result and '[]' not in result:
            print(result[:2500])
        else:
            rm = re.search(r'"COUNT\(\*\)\":\s*0', result) or re.search(r'"rows":\s*\[\]', result)
            if rm or "no data" in result.lower():
                print("0 rows found")
            else:
                print(result[:2500])

    print(f"\n=== mes_internal_uid ===")
    result = await call_tool(proc, mid_sql)
    if '"rows"' in result and '[]' not in result:
        print(result[:2500])
    else:
        print("0 rows found")

    print(f"\n{'='*80}\nROW COUNTS\n{'='*80}")
    for name, sql in COUNT_SQLS.items():
        result = await call_tool(proc, sql)
        cnt = get_count(result)
        print(f"{name}: {cnt} rows")

    mid_cnt_sql = "SELECT COUNT(*) FROM TRACE.mes_internal_uid WHERE (" + " OR ".join([c+"='1030552'" for c in order_cols]) + ") AND (" + " OR ".join([c+" IN ('1858977','1858980') OR "+c+" IN ('01858977','01858980')" for c in part_cols]) + ")"

    result = await call_tool(proc, mid_cnt_sql)
    cnt = get_count(result)
    print(f"mes_internal_uid: {cnt} rows")

    print(f"\n{'='*80}\nNON-STANDARD TABLES {'='*80}")
    for tbl in ["stiuhl_serial_number", "stiuhl_serial_export"]:
        r = await call_tool(proc, f"SELECT 1 FROM TRACE.{tbl} WHERE ROWNUM = 1")
        if "ORA-00942" in r:
            print(f"{tbl}: Table/view does not exist (0 rows)")

    await send_req(proc, 99, "shutdown", {})
    await send_req(proc, 100, "exit", {})
    proc.kill()

asyncio.run(main())
