# Production Report — Agent Memory
Status: preliminary; static application shell inspected 2026-10-02.

## Access
- URL: https://vn.mes.friwo.local:7096/
- Service IP: 10.100.10.83; direct HTTPS GET with Host header returned HTTP 200.
- Hostname resolution on FVN-ML-001 failed at investigation time; no /etc/hosts mapping was present.
- Root HTML title: "Manufacturing Execution System".
- Frontend is an Angular application; observed runtime/polyfills/main bundles and Syncfusion assets.
- Main bundle size observed: ~6.54 MB. Static route identifiers include:
  daily-report-factory-1..4, print-output-report, production-ps-output, production-ps2-output, factory-one-production-time, factory-two-production-time, f3-production-time, f4-production-time, production-daily-report.
- Bundle includes application route constants such as LIVE_DATA_TR_PATH, ICT_TESTING_PATH, LOGIN_PATH, SMD_VIEWER_PATH and report route identifiers; exact route paths and data contracts are not yet confirmed.

## Likely reporting domain — verify before use
- The names indicate daily production, print output, production plan/schedule output and factory production-time reporting.
- Related TRACE objects observed: OUTPUT_TIMELINE, PRODUCTION_PLAN*, V_PRODUCTION_PLAN*, V_PRODUCTION_SCHEDULE_MI, V_PRODUCTION_SCHEDULE_BB, V_FG_LINE_OUPUT, V_FINISHED_QTY and V_SMD_LINE_OUTPUT.
- These are candidate data sources only; no report-to-view mapping has been verified.

## Agent guidance
- Do not assume the app is public or that static route names imply user authorization.
- Use authenticated browser inspection to map each report screen to API calls and parameters.
- Record report timezone, shift boundary, date filters, factory mapping, aggregation grain, exclusions and refresh cadence.
- Validate any KPI against the underlying SQL/view and a known production order before using it.

## Not yet investigated
Authenticated navigation, report definitions, API endpoints, filters, export behavior, calculations, data freshness and access roles.


## Additional static route evidence
- Bundle defines LOGIN_PATH as "login" and DAILY_PRODUCTION as "daily-production"; DAILY_RP is "daily-rp". Other route constants include LIVE_DATA_PS_PATH, LIVE_DATA_TR_PATH, OEE_VIEWER_PATH, ICT_TESTING_PATH, SMD_VIEWER_PATH, INVENTORY_TRANSACTION and the production-time/report route constants listed above.
- These are route identifiers found in the downloaded bundle, not proof that each route is enabled for every role. No internal API endpoint mapping was confirmed from static inspection.
