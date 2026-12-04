# PPDS History Refresh 2026-12-01

## Objective
Fresh PPDS History refresh for ALL current SAP production orders (MANDT=500, GSTRP 2026-12-07..13).

## Status
- [x] Read reference docs and contracts
- [x] Re-select cohort: MANDT=500, AFKO.GSTRP 20261207..20261213 = 180 orders
- [x] Cohort matches Nov 30 baseline (180/180)
- [x] DDIC scan: ZTB_PPDS_HISTORY = 135 verified columns, all present
- [x] Create output directories
- [ ] Query PPDS history per order via oracle_mes_read_only_query
- [ ] Write progress.json, raw evidence, checkpoints, summary report

## Cohort
- 180 orders from MANDT=500, GSTRP 2026-12-07 to 2026-12-13 inclusive
- All plants (all WERKS values)
- Matches Nov 30 cohort exactly

## Previous Baseline (Nov 30)
- 180 orders, 148,899 rows, 840 pages, page_size=200
- Zero failures, four empty orders: 000001026708, 000001031018, 000006001223, 000006001309

## Next Action
Execute PPDS pagination for all 180 orders using oracle_mes_read_only_query.
