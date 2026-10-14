#!/usr/bin/env python3
import asyncio, json, sys

SOS = [
    {"so": "1030552", "part": "01858980"},
    {"so": "1029786", "part": "01858977"},
    {"so": "1029798", "part": "01858977"},
    {"so": "1029656", "part": "01858980"},
]

TABLES = [
    ("gsing_serial_id", "order_no", "date_of_generator"),
    ("data_ats", "order_no", "input_date"),
    ("mes_internal_uid_special", None, None),
    ("data_rework", "order_no", "date_of_rework"),
    ("link_barcode_housing", "order_no", "date_of_link"),
    ("data_customer_report", "order_no", "date_of_pack"),
    ("v_history_test_results", None, None),
    ("finished_good_ps", "order_no", "date_of_packing"),
    ("finished_good_ps_history", "order_no", "date_of_packing"),
    ("stiuhl_serial_number", "order_no", "date_of_creation"),
    ("stiuhl_serial_export", "productionorderno", "groupid"),
    ("data_ict", "order_no", "input_date"),
    ("link_order_pcb_special", None, None),
]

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

def fmt_result(text):
    s = str(text).strip()
    if any(k in s for k in ["0 rows", "No data found", "NO DATA FOUND"]):
        return "(no rows)"
    return s[:3500]

async def query_table(proc, so_num, part_no, tname, order_col, date_col):
    upper = tname.upper()

    # Check table exists
    try:
        r = await call_tool(proc, f"SELECT COUNT(*) FROM user_tables WHERE table_name='{upper}'")
        if str(r).strip() == "0":
            return None, "(table not found)"
    except:
        return None, "(table check error)"

    p1 = part_no.lstrip("0")
    part_cond = f"part_no IN ('{part_no}','{p1}')"

    # Handle special tables
    if tname == "mes_internal_uid_special":
        where = f"(order_no_smd='{so_num}' OR order_no_tht='{so_num}' OR order_no_pcba='{so_num}' OR order_no_fa='{so_num}') AND part_no IN ('{part_no}','{p1}')"
    elif tname == "stiuhl_serial_export":
        where = f"productionorderno='{so_num}' AND STIHTMATERIALNUMBER IN ('{part_no}','{p1}')"
    elif tname == "link_order_pcb_special":
        where = f"(order_no='{so_num}' OR child_order_no='{so_num}') AND ({part_cond})"
    elif tname == "v_history_test_results":
        # This is a view - try different column names
        try:
            r = await call_tool(proc, f"SELECT COUNT(*) FROM user_views WHERE view_name='{upper}'")
            if str(r).strip() == "0":
                return None, "(view not found)"
        except:
            pass
        where = f"order_no = '{so_num}'"
    else:
        where = f"{order_col}='{so_num}' AND ({part_cond})"

    # COUNT query
    count_sql = f"SELECT COUNT(*) FROM TRACE.{upper} WHERE {where}"
    try:
        cnt = await call_tool(proc, count_sql)
        count_str = str(cnt).strip()
    except Exception as e:
        return None, f"(count error: {e})"

    # SAMPLE query
    if tname == "v_history_test_results":
        try:
            samp_sql = f"SELECT BARCODE, INTERNAL_BARCODE FROM TRACE.{upper} WHERE order_no='{so_num}' FETCH FIRST 3 ONLY"
            smp = await call_tool(proc, samp_sql)
        except:
            try:
                samp_sql = f"SELECT * FROM TRACE.{upper} WHERE rownum<=1 FETCH FIRST 1 ONLY"
                smp = await call_tool(proc, samp_sql)
            except:
                return count_str, "(sample error - view column names unknown)"
    elif date_col and tname not in ("stiuhl_serial_export", "link_order_pcb_special"):
        try:
            samp_sql = f"SELECT * FROM TRACE.{upper} WHERE {where} ORDER BY {date_col} DESC FETCH FIRST 3 ONLY"
            smp = await call_tool(proc, samp_sql)
        except:
            samp_sql = f"SELECT * FROM TRACE.{upper} WHERE {where} AND ROWNUM<=3"
            smp = await call_tool(proc, samp_sql)
    elif tname == "stiuhl_serial_export":
        try:
            samp_sql = f"SELECT * FROM TRACE.{upper} WHERE productionorderno='{so_num}' AND STIHTMATERIALNUMBER IN ('{part_no}','{p1}') ORDER BY GROUPID DESC FETCH FIRST 3 ONLY"
            smp = await call_tool(proc, samp_sql)
        except:
            samp_sql = f"SELECT * FROM TRACE.{upper} WHERE productionorderno='{so_num}' AND ROWNUM<=3"
            smp = await call_tool(proc, samp_sql)
    elif tname == "link_order_pcb_special":
        try:
            samp_sql = f"SELECT * FROM TRACE.{upper} WHERE (order_no='{so_num}' OR child_order_no='{so_num}') AND ({part_cond}) ORDER BY link_date DESC FETCH FIRST 3 ONLY"
            smp = await call_tool(proc, samp_sql)
        except:
            samp_sql = f"SELECT * FROM TRACE.{upper} WHERE (order_no='{so_num}' OR child_order_no='{so_num}') AND ROWNUM<=3"
            smp = await call_tool(proc, samp_sql)
    else:
        try:
            samp_sql = f"SELECT * FROM TRACE.{upper} WHERE {where} AND ROWNUM<=3"
            smp = await call_tool(proc, samp_sql)
        except Exception as e:
            return count_str, f"(sample error: {e})"

    return count_str, fmt_result(smp)

async def main():
    proc = await asyncio.create_subprocess_exec(
        "/home/jason_nguyen/mes-mcp/.venv/bin/python3", "-m", "mes_mcp",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        cwd="/home/jason_nguyen/mes-mcp"
    )
    await send_req(proc, 1, "initialize", {"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"query-all-sos-v2"}})
    await send_req(proc, 2, "notifications/initialized", {})

    for so_info in SOS:
        so_num = so_info["so"]
        part_no = so_info["part"]
        print("\n" + "=" * 100)
        print(f"SO {so_num} | PART {part_no}")
        print("=" * 100)

        for tname, order_col, date_col in TABLES:
            display_name = tname.replace("_special", "")
            count_val, sample_val = await query_table(proc, so_num, part_no, tname, order_col, date_col)

            print(f"\n--- {display_name} ---")
            if count_val is None:
                print(f"  COUNT: N/A ({sample_val})")
            else:
                print(f"  COUNT: {count_val}")
            print(f"  SAMPLE: {sample_val}")

    await send_req(proc, 99, "shutdown", {})
    await send_req(proc, 100, "exit", {})
    proc.kill()

asyncio.run(main())
