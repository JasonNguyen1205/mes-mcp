# SAP Production-Order BOM Selection Evidence — 2026-12-15

## Evidence metadata

- Evidence class: live, read-only SAP S/4 query results plus existing immutable acceptance snapshot evidence.
- SAP client: `500`.
- Plant: `6730`.
- Orders: `1031364` (`AUFNR=000001031364`) and `1031102` (`AUFNR=000001031102`).
- Query route: authenticated Local Cline bridge using `local-cline__mes_read_only_query` only.
- No SAP writes, Oracle/SQL*Plus direct access, Elasticsearch writes, service restarts, worker activation, or timer changes were performed during this investigation.

## Production-order header evidence (AFKO)

Exact order-header query shape:

```sql
SELECT MANDT, AUFNR, GSTRP, GLTRP, PLNBEZ, STLNR, STLAL, STLAN, PAENR
FROM SAPSR3.AFKO@S4
WHERE MANDT = :MANDT AND AUFNR IN (:AUFNR1, :AUFNR2)
ORDER BY AUFNR
```

| Order | Material (`PLNBEZ`) | Start–finish | BOM (`STLNR`) | Alternative (`STLAL`) | Usage (`STLAN`) |
|---|---|---|---|---|---|
| 1031364 | 1899656 | 2027-01-01 – 2027-01-04 | 00004141 | 01 | 3 |
| 1031102 | 1848810 | 2026-10-24 – 2026-10-29 | 00002233 | 01 | 3 |

Both AFKO rows identify the same BOM/alternative/usage as the order-specific AFPO → production-version → MKAL → MAST selection path in the acceptance evidence.

## Change-master status evidence (AENR)

Exact equality-query shape:

```sql
SELECT MANDT, AENNR, AENST, DATUV, AETXT, AEGRU
FROM SAPSR3.AENR@S4
WHERE MANDT = :MANDT AND AENNR = :AENNR
ORDER BY AENNR
```

| Change number | AENST | DATUV | Observed use |
|---|---:|---|---|
| 005000000001 | 10 | 2022-12-01 | Development status; used by material-bearing selected BOM items in both orders |
| P004461268 | 02 | 2024-01-26 | Inactive status; used by material-bearing selected BOM items in order 1031364 |
| P004700866 | 02 | 2025-04-01 | Inactive status; used by material-bearing selected BOM items in order 1031102 |
| P004865299 | 02 | 2025-06-17 | Inactive status; used by material-bearing selected BOM items in order 1031102 |

The immutable acceptance report's T419S/T419T rows identify status 10 as `Development 1020/6730` (`AEFLG=X`, `DTFLG=X`) and status 02 as `Inactive` (`AEFLG` blank, `DTFLG=X`). Direct T419S/T419T probes in this investigation were rejected by source policy because the query required an AENNR filter; the customizing values above are therefore attributed to the immutable acceptance snapshot, not claimed as a fresh live read.

## RESB production-order component evidence

The bounded RESB query returned 32 rows across the two orders and exhausted the requested page. The query included the production-order and BOM lineage fields `AUFNR`, `WERKS`, `STLNR`, `STLAL`, `STLKN`, `STPOZ`, `AENNR`, `POSNR`, `MATNR`, `XLOEK`, and `ENMNG`.

| Order / selected BOM | AENNR | AENST | RESB rows | XLOEK | Issued rows |
|---|---|---:|---:|---|---:|
| 1031364 / 00004141 | 005000000001 | 10 | 4 | blank (active) | 0 |
| 1031364 / 00004141 | P004461268 | 02 | 3 | blank (active) | 0 |
| 1031102 / 00002233 | 005000000001 | 10 | 14 | X (historical) | included in total below |
| 1031102 / 00002233 | P004700866 | 02 | 4 | X (historical) | included in total below |
| 1031102 / 00002233 | P004865299 | 02 | 2 | X (historical) | included in total below |

For order 1031102, all 20 top-level BOM 00002233 RESB rows are marked `XLOEK=X`; 14 have `ENMNG>0`. These rows are historical/deleted reservations, but their exact BOM-item lineage remains evidence that the components were selected into the production order before later deletion/closure. Five additional RESB rows in the 25-row order scope belong to other BOM levels and are not counted as top-level BOM 00002233 items.

## STPO ↔ RESB reconciliation for order 1031102

Live STPO equality queries were executed separately for each AENNR and BOM 00002233:

- AENNR `005000000001`: 24 rows returned; 18 item-category `L` rows and 6 document-category `D` rows. Four superseded source rows have `ECN_TO` references to later change numbers. The effective STAS-selected item set in the immutable acceptance snapshot contains 20 rows for this AENNR: 14 material components and 6 document items.
- AENNR `P004700866`: 4 rows; all `POSTP=L`, `LKENZ` null, `VALID_TO=99991231`.
- AENNR `P004865299`: 2 rows; all `POSTP=L`, `LKENZ` null, `VALID_TO=99991231`.

The effective material-bearing STPO set for BOM 00002233 contains 20 rows: 14 for AENNR `005000000001`, 4 for `P004700866`, and 2 for `P004865299`. A deterministic comparison against the 20 top-level RESB rows matched **20/20** by `(STLKN, STPOZ, AENNR, POSNR, material number)`. There were zero STPO-only and zero RESB-only keys.

## Non-material BOM item example

A live exact-key STPO query for BOM 00004141 / AENNR `P004421159` returned one row:

- `STLKN=00000012`, `STPOZ=00000024`, `POSNR=0075`
- `POSTP=D`, `IDNRK=null`
- `DATUV=2024-01-01`, `VALID_TO=9999-12-31`, `LKENZ=null`

This is a document item, not a material-bearing component; no RESB material reservation is expected for it.

## STPO ↔ RESB reconciliation for order 1031364

Live STPO equality queries were executed for BOM 00004141 and AENNR `005000000001` / `P004461268`; the exact P004421159 document item was also queried by STLKN/STPOZ. The effective STAS-selected node set from the immutable acceptance snapshot contains 12 STPO rows: 7 material-bearing components and 5 document items. The 7 material-bearing rows consist of 4 components under AENNR `005000000001` (status 10) and 3 under `P004461268` (status 02).

The 7 material-bearing STPO rows matched the 7 top-level BOM 00004141 RESB rows **7/7** by `(STLKN, STPOZ, AENNR, POSNR, material number)`. There were zero STPO-only and zero RESB-only keys. All 7 RESB rows have `XLOEK` blank (active reservations). Document items have no `IDNRK` and correctly have no material reservation.

## Interpretation

1. In the observed SAP client 500 production orders, AENST 10 (`Development`) and AENST 02 (`Inactive`) are both present on BOM items selected into production-order component reservations.
2. T419S `AEFLG`/`DTFLG` and T419T labels are change-master maintenance/status metadata. They must not be treated as production BOM exclusion filters.
3. The correct order-scoped evidence chain is AFKO header assignment → alternative-specific STAS-selected nodes → effective STPO material items → RESB rows matched on order, plant, BOM, alternative, item node/counter, change number, item number, and material.
4. RESB `XLOEK=X` rows must be retained and labelled historical; deleting a reservation later does not erase evidence that the production order previously selected the component.
5. STPO document items without `IDNRK` do not require a material RESB row.
6. This finding is limited to the observed client/plant/orders. It does not establish a universal rule for every custom AENST status.

## Runner implementation

`scripts/material-readiness-mining/runner.py` now:

- Queries the exact AFKO order header and checks material, start date, BOM, alternative, and usage against the selected BOM path.
- Adds `STLNR`, `STLAL`, `STLKN`, `STPOZ`, `AENNR`, and `POSNR` to the bounded RESB projection.
- Reconciles effective material-bearing STPO items to RESB using the exact lineage keys; retains XLOEK rows as historical selection evidence and skips reservation expectations for document items without `IDNRK`.
- Bases `CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED` on AFKO/RESB/STPO evidence and source completeness, not on AENST labels or AEFLG.
- Emits `production_order_selection` evidence in JSON and Markdown reports.

Regression coverage includes both AENST 10 / `AEFLG=X` and AENST 02 / `AEFLG` blank, active and historical RESB rows, document items, missing RESB evidence, and AFKO BOM mismatch.

## Limitations and next verification

- Existing immutable reports and Elasticsearch snapshots were not rewritten. Their previously recorded status remains `PARTIAL` until a new acceptance run uses this runner implementation.
- The worker policy still requires all 11 pre-activation gates. No worker or timer was started in this phase.
- Canonical RAG promotion remains pending Project Owner direction; this file is working topic evidence.


## 2026-12-15 23:55 +07 — T419S/T419T query-policy clarification

The current source implementation permits bounded T419S reads only with bound MANDT+AENST and T419T reads only with bound MANDT+SPRAS+AENST. This is enforced in both sap_oracle.py and tools/sap.py and covered by test_sap_mcp.py. The current runner uses these exact primary-key filters through oracle_mes_read_only_query. The earlier note that T419S/T419T live probes require AENNR equality is stale for the current allowlist contract and should not be interpreted as a blanket prohibition on key-scoped status-table reads. This clarification does not certify DDIC field metadata or make status flags/labels a production-selection filter; exact AFKO/STPO/RESB reconciliation remains the production-order selection evidence.
