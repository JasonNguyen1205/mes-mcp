#!/usr/bin/env python3
import asyncio, json, sys

SQLS = {
    "data_ats": "SELECT * FROM TRACE.data_ats WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY input_date DESC FETCH FIRST 5 ONLY",
    "link_barcode_housing": "SELECT * FROM TRACE.link_barcode_housing WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_link DESC FETCH FIRST 5 ONLY",
    "data_customer_report": "SELECT * FROM TRACE.data_customer_report WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_pack DESC FETCH FIRST 5 ONLY",
    "finished_good_ps": "SELECT * FROM TRACE.finished_good_ps WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_packing DESC FETCH FIRST 5 ONLY",
    "finished_good_ps_history": "SELECT * FROM TRACE.finished_good_ps_history WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_packing DESC FETCH FIRST 5 ONLY",
    "data_rework": "SELECT * FROM TRACE.data_rework WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_rework DESC FETCH FIRST 5 ONLY",
    "stiuhl_serial_number": "SELECT * FROM TRACE.stiuhl_serial_number WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY date_of_creation DESC FETCH FIRST 5 ONLY",
    "stiuhl_serial_export": "SELECT * FROM TRACE.stiuhl_serial_export WHERE productionorderno = '1030552' AND (stihtmATERIALnumber IN ('1858977','1858980') OR stihtmATERIALnumber IN ('01858977','01858980')) ORDER BY GROUPID DESC FETCH FIRST 5 ONLY",
    "data_ict": "SELECT * FROM TRACE.data_ict WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY input_date DESC FETCH FIRST 5 ONLY",
    "link_order_pcb": "SELECT * FROM TRACE.link_order_pcb WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY link_date DESC FETCH FIRST 5 ONLY",
}

COUNT_SQLS = {
    "data_ats": "SELECT COUNT(*) FROM TRACE.data_ats WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "link_barcode_housing": "SELECT COUNT(*) FROM TRACE.link_barcode_housing WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "data_customer_report": "SELECT COUNT(*) FROM TRACE.data_customer_report WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "finished_good_ps": "SELECT COUNT(*) FROM TRACE.finished_good_ps WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "finished_good_ps_history": "SELECT COUNT(*) FROM TRACE.finished_good_ps_history WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "data_rework": "SELECT COUNT(*) FROM TRACE.data_rework WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "stiuhl_serial_number": "SELECT COUNT(*) FROM TRACE.stiuhl_serial_number WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "stiuhl_serial_export": "SELECT COUNT(*) FROM TRACE.stiuhl_serial_export WHERE productionorderno = '1030552' AND (stihtmATERIALnumber IN ('1858977','1858980') OR stihtmATERIALnumber IN ('01858977','01858980'))",
    "data_ict": "SELECT COUNT(*) FROM TRACE.data_ict WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
    "link_order_pcb": "SELECT COUNT(*) FROM TRACE.link_order_pcb WHERE order_no = '1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))",
}

def dump_result(name, result):
    r = str(result)
    if any(k in r for k in ["0 rows", "No data found", "NO DATA FOUND"]):
        print(f"{name}: 0 rows found")
    else:
        print(r[:2500])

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
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        cwd="/home/jason_nguyen/mes-mcp"
    )
    await send_req(proc, 1, "initialize", {"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"query-script","version":"1.0"}})
    await send_req(proc, 2, "notifications/initialized", {})
    print("="*80)
    print("SO 1030552 / PART 01858980 - TRACE SCHEMA QUERY RESULTS")
    print("="*80)
    for name, sql in SQLS.items():
        print(f"\n--- TABLE: {name} ---")
        try:
            result = await call_tool(proc, sql)
            dump_result(name, result)
        except Exception as e:
            print(f"{name}: ERROR - {e}")

    mid_sql = "SELECT * FROM TRACE.mes_internal_uid WHERE (order_no_smd='1030552' OR order_no_tht='1030552' OR order_no_pcba='1030552' OR order_no_fa='1030552') AND part_no IN ('1858977','1858980','01858977','01858980')"
    print("\n--- TABLE: mes_internal_uid ---")
    try:
        result = await call_tool(proc, mid_sql)
        dump_result("mes_internal_uid", result)
    except Exception as e:
        print(f"mes_internal_uid: ERROR - {e}")

    print(f"\n{'='*80}\nROW COUNTS")
    for name, sql in COUNT_SQLS.items():
        try:
            result = await call_tool(proc, sql)
            print(f"{name}: {result[:200]}")
        except Exception as e:
            print(f"{name}: ERROR - {e}")
    try:
        result = await call_tool(proc, "SELECT COUNT(*) FROM TRACE.mes_internal_uid WHERE (order_no_smd='1030552' OR order_no_tht='1030552' OR order_no_pcba='1030552' OR order_no_fa='1030552') AND part_no IN ('1858977','1858980','01858977','01858980')")
        print(f"mes_internal_uid: {result[:200]}")
    except Exception as e:
        print(f"mes_internal_uid COUNT: ERROR - {e}")

    await send_req(proc, 99, "shutdown", {})
    await send_req(proc, 100, "exit", {})
    proc.kill()

asyncio.run(main())
