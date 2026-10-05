# MES web "production daily report" — reference for report requirements (2026-10-03)

Source: `https://vn.mes.friwo.local:7096` (service IP 10.100.10.83:7096; the hostname does not resolve here, so it
was reached with an explicit `Host` header). Evidence: Angular production bundle `main.30ad267d0f6e5213.js` plus
live read-only HTTP GETs. Chrome DevTools could **not** render the page (`net::ERR_NAME_NOT_RESOLVED`; the browser
has no hosts entry and `/etc/hosts` is not writable here) — alternative evidence used instead.

## Route and component
- Route: `production-report-daily` → component `app-production-daily-report` (same component is also bound to
  route constant `production-daily-report`). Auth gate: `auth/login`.
- The screen is a dashboard: production time vs target, production revenue vs target, and per-station efficiency
  charts, with a detail modal table.

## Data endpoints (Angular `DailyReportService`)
- `GET /DailyReport/get-daily-report-factory-1?dateFrom&dateTo` — factory 1 daily output
- `GET /DailyReport/get-daily-report-factory-2?dateFrom&dateTo` — factory 2 daily output
- `GET /DailyReport/get-efficiency-for-station-f1?dateFrom&dateTo`, `...f2`, `...f2/all`, `...month-f1/{n}`
- `GET /DailyReport/get-month-all` — full output rows (works, returns 3,616 rows)
- `GET /DailyReport/get-for-sap-month-all` — SAP variant (returns `{}`)

## Report row model (from live `get-month-all`)
`PART_NO, ORDER_NO, QUANTITY, MACHINE_ID, FIRST_OUTPUT, LAST_OUTPUT, PRODUCTION_TIME (h), CYCLE_TIME (min),
DAY_GROUP, AREA, ALARM_STATUS, WORK_CENTER_NO, DAY_GROUP_IN_DATE, PRICE, WORK_WEEK, TARGET_KPI`

- **Output grain = per AREA (production stage) per DAY_GROUP**, quantity = `SUM(QUANTITY)`.
- AREAs seen: `SMD, SMD + THT, THT, MI, BB, ATS, VARNISH, POTTING, PRE-POTTING, Heat sink, Preforming, Tampo`.
- Factory split (from bundle chart labels):
  - **Factory 1**: MI · Varnish/ATS/Potting · BB · Cell Line · THT · SMD
  - **Factory 2**: Heatsink · Bobbin · Housing · Cable · Preforming · Tampo Printing
- Date filter = `dateFrom`/`dateTo`; the screen fetches 7 consecutive day windows plus a month-to-date series.

## Cross-check against MES base tables — 2026-10-02
| Stage (report) | App `get-month-all` | MES base table |
|---|---:|---|
| **BB** (box build/finished goods) | **12,501** | `FINISHED_GOOD_PS` 12,501 units (10 orders) ✅ exact |
| **SMD** | 14,612 (=`SUM(QUANTITY)`) | `SEMI_GOOD_SMD`: shift 06:00→06:00 = 14,662; calendar 00:00→24:00 = 14,562 |
| ATS | 3,808 | DATA_ATS stage (not yet reconciled) |
| VARNISH | 2,937 | DATA_VARNISH stage |
| POTTING | 2,152 | DATA_POTTING stage |

- BB matches exactly, so the app's daily "output" for finished goods = packed unit count, consistent with our
  `oracle_mes_daily_production_report`.
- SMD differs only by day-boundary choice (the app's `DAY_GROUP` falls between MES calendar and 06:00 shift).
  Confirm the app's exact day boundary before reconciling further.

## Observations / cautions
- **Info disclosure / server fault**: `get-daily-report-factory-1`, `-2`, `get-efficiency-for-station-f1` return
  **HTTP 400** with an ASP.NET `RuntimeBinderException` and a full stack trace that leaks the source path
  (`D:\GitLab\New_Mes_Report\mes_web_report\MesAngularCore\Controllers\DailyReportController.cs`). The API also
  answered without an auth token. Report these to the MES owners.
- **`DAY_GROUP` format is inconsistent** across areas: `DD-MON-YY` (e.g. `02-OCT-26`, 2,922 rows) vs `YYYYMMDD`
  (`20261002`, 694 rows). Any importer must normalise both.
- To fully mirror the web report, our MES MCP report should add per-AREA/stage output (SMD, THT, MI, BB, ATS,
  Varnish, Potting, Pre- potting, Heatsink, Preforming, Tampo), not only FG packing + SMT panels.