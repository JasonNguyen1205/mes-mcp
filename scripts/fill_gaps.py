#!/usr/bin/env python3
import asyncio, json, sys, subprocess, re

async def run_query(p, sql):
    req = {"jsonrpc":"2.0","id":99,"method":"tools/call","params":{"name":"oracle_mes_read_only_query","arguments":{"sql":sql}}}
    p.stdin.write((json.dumps(req)+"\n").encode())
    await p.stdin.drain()
    # Use decoder to parse NDJSON properly
    decoder = json.JSONDecoder()
    text, _ = decoder.raw_decode((await p.stdout.read(100000)).decode("utf-8", errors="replace"))
    content = text.get("result",{}).get("content",[])
    return content[0].get("text","") if isinstance(text, dict) and content else ""

async def main():
    p = await asyncio.create_subprocess_exec(
        "/home/jason_nguyen/mes-mcp/.venv/bin/python3", "-m", "mes_mcp",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=subprocess.DEVNULL,
        cwd="/home/jason_nguyen/mes-mcp"
    )
    p.stdin.write((json.dumps({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"g","version":"1"}}})+"\n").encode())
    await p.stdin.drain()
    await p.stdout.readline()
    p.stdin.write((json.dumps({"jsonrpc":"2.0","id":2,"method":"notifications/initialized","params":{}})+"\n").encode())
    await p.stdin.drain()
    await p.stdout.readline()

    print("="*80+"\nFOLLOW-UP: SO 1030552 / PART 01858980\n"+"="*80)

    print("\n--- COUNTS ---")
    cqls = [
        ("data_ats","SELECT COUNT(*) FROM TRACE.data_ats WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
        ("link_barcode_housing","SELECT COUNT(*) FROM TRACE.link_barcode_housing WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
        ("data_customer_report","SELECT COUNT(*) FROM TRACE.data_customer_report WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
        ("finished_good_ps","SELECT COUNT(*) FROM TRACE.finished_good_ps WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
        ("finished_good_ps_history","SELECT COUNT(*) FROM TRACE.finished_good_ps_history WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
        ("data_rework","SELECT COUNT(*) FROM TRACE.data_rework WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
        ("data_ict","SELECT COUNT(*) FROM TRACE.data_ict WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
        ("link_order_pcb","SELECT COUNT(*) FROM TRACE.link_order_pcb WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980'))"),
    ]
    for name, sql in cqls:
        r = await run_query(p, sql)
        m = re.search(r'"COUNT\(\*\)\":\s*(\d+)', r)
        print(f"  {name}: {m.group(1) if m else 'N/A'} rows")

    print("\n--- COLUMN DISCOVERY ---")
    for tbl in ["DATA_CUSTOMER_REPORT", "DATA_REWORK", "LINK_BARCODE_HOUSING"]:
        r = await run_query(p, f"SELECT column_name FROM TRACE.all_tab_columns WHERE table_name='{tbl}' ORDER BY column_id")
        cols = re.findall(r'"column_name":\s*"([^"]+)"', r)
        print(f"  {tbl}: {cols}")

    print("\n--- MES_INTERNAL_UID ---")
    r = await run_query(p, "SELECT 1 FROM mes_internal_uid WHERE ROWNUM=1")
    if "ORA-00942" in r:
        print("  Not found (not a valid table/view)")
    else:
        r2 = await run_query(p, "SELECT column_name FROM user_tab_columns WHERE table_name='MES_INTERNAL_UID' ORDER BY column_id")
        cols = re.findall(r'"column_name":\s*"([^"]+)"', r2)
        print(f"  Columns: {cols}")

    print("\n--- DATA_ICT SAMPLE ---")
    r = await run_query(p, "SELECT * FROM (SELECT * FROM TRACE.data_ict WHERE order_no='1030552' AND (part_no IN ('1858977','1858980') OR part_no IN ('01858977','01858980')) ORDER BY input_date DESC) WHERE ROWNUM<=5")
    if '[]' not in r and "ORA" not in r:
        print(r[:2000])
    else:
        print(f"  {'error' if 'ORA' in r else 'no rows'}: {r[:300]}")

    print("\n--- STIUHL TABLES ---")
    for t in ["STIUHL_SERIAL_NUMBER", "STIUHL_SERIAL_EXPORT"]:
        r = await run_query(p, f"SELECT 1 FROM {t} WHERE ROWNUM=1")
        print(f"  {t}: {'Does not exist (0 rows)' if 'ORA-00942' in r else 'Found'}")

    p.stdin.write((json.dumps({"jsonrpc":"2.0","id":99,"method":"shutdown","params":{}})+"\n").encode())
    await p.stdin.drain()
    await p.stdout.readline()
    await p.kill()

asyncio.run(main())
