# MES RESULT_DATA BLOB Learning Record — 2026-10-09

> Knowledge status: evidence_validated for schema/sample observations; parser findings are analysis candidates, not production-certified defect taxonomy.
> Source path: controlled remote sampling through RDC → FVN-ML-001 → MES MCP → MES Oracle.
> Scope: `TRACE` tables containing `RESULT_DATA` as `BLOB`.

## 1. Verified schema inventory

A read-only metadata query against `TRACE` found **39 tables** with a column named `RESULT_DATA` whose Oracle type is `BLOB`.

The verified table inventory is:

- DATA_AOI
- DATA_AOI_REWORK
- DATA_ATE
- DATA_ATE_PRE_POTTING
- DATA_ATS
- DATA_BURN_STATION
- DATA_BUS_SIGNAL
- DATA_CABLE_DIMENSION_CHECK
- DATA_CHECK_CABLE
- DATA_CHECK_LED
- DATA_FAN_TEST
- DATA_FINAL_TEST
- DATA_FINAL_TEST_1
- DATA_FINAL_TEST_2
- DATA_FINAL_TEST_3
- DATA_FINAL_TEST_4
- DATA_FINAL_TEST_TRANSFORMER
- DATA_FREQUENCY
- DATA_FUNCTION_TEST
- DATA_HIGH_VOLTAGE
- DATA_ICT
- DATA_IC_UPLOADED_MEMORY
- DATA_LASER_MARKING
- DATA_LASER_TRIMMING
- DATA_LEAKAGE_CURRENT
- DATA_MI
- DATA_PCBA_HEIGHT_CHECK
- DATA_PIN_CHECK
- DATA_POTTING
- DATA_PRE_ATS_1
- DATA_SCREWING
- DATA_THT
- DATA_UPLOADED_MEMORY
- DATA_VACUUM_TEST
- DATA_VARNISH
- DATA_VISUAL_INSPECTION
- DATA_WELDING
- FINISHED_PRE_POTTING_PS
- V_LAST_ONE_HOUR_FROM_POTTING

All 39 verified tables also expose the common sampling fields `ORDER_NO`, `BARCODE`, `PART_NO`, `STATUS`, `INPUT_DATE`, and `MACHINE_ID`. Some tables additionally expose `FIRST_TIME`.

## 2. Controlled sample design

Sampling was performed through the MES MCP read-only path. For each table, the sampler attempted up to **100 distinct SOs**, selecting one latest BLOB row per SO after a controlled random SO selection.

Exploration filters intentionally excluded:

- `ORDER_NO` = null/blank/`0`
- order numbers shorter than 7 characters
- order numbers beginning with `02`

The sample is **not a statistically representative production-quality Pareto**. It is a controlled engineering sample for learning BLOB formats and testing defect-extraction logic.

Across the 39 tables, **1,556 SO-level samples** were actually available under these rules.

Tables with fewer than 100 samples are genuine low-volume/available-sample observations for this query scope, not padded or duplicated samples.

## 3. RESULT_DATA format observations

`RESULT_DATA` is not a single serialization format.

Verified examples include:

1. Plain-text ICT reports in `DATA_ICT`.
2. Tab-delimited plain-text ATE results in `DATA_ATE`.
3. JSON test results in `DATA_ATS`.
4. JSON step/measurement test results in `DATA_FINAL_TEST`.
5. Compact JSON key/value results in `DATA_FINAL_TEST_1`, `DATA_FINAL_TEST_2`, `DATA_FINAL_TEST_3`, and `DATA_FINAL_TEST_4`.
6. Numeric measurement JSON in `DATA_PIN_CHECK`, `DATA_FREQUENCY`, and `DATA_POTTING`.
7. Very large JSON/image-bearing payloads in `DATA_VISUAL_INSPECTION`.
8. Empty/zero-byte BLOBs can exist; for example one sampled `DATA_UPLOADED_MEMORY` row had `blob_size_bytes = 0`.
9. Some payloads may be valid UTF-8 while others are binary/non-UTF-8; therefore UTF-8 decoding must be treated as a capability, not a guarantee.

The previously verified ICT example had a **509-byte** BLOB containing a plain-text report with pane results and component failures. It was UTF-8 valid but not JSON.

## 4. Defect extraction rules learned from the sample

Do not use `STATUS = 0` as a universal defect definition.

Evidence shows both directions of failure:

- Some rows with `STATUS = 0` contain no explicit defect information.
- Some payloads contain explicit `Fail`, `sResult=False`, `mResult=False`, or defect fields that are more informative than the row-level status.

The current experimental parser therefore separates:

- test-level failure (`tResult`, explicit `SN ... Fail`)
- step-level failure (`sResult=False`)
- measurement-level failure (`mResult=False`)
- explicit station-specific named failure (`ICD Fail`, `ECJ Fail`, `Short Fail`)
- AOI/Flex defective location/feature markers (`@LocationDefective`, `@FeatureDefective`)
- numeric out-of-range measurements where limits are explicitly present

A BLOB containing a defect string is still **payload evidence**, not automatically a certified MES defect code.

## 5. Engineering sample findings

### DATA_ATS — 100 SO sample

Observed 21 SOs with `tResult`/step failure evidence at parser level. The strongest recurring step-level signal was `ATS Test` failure (21 SOs in the experimental parser).

Measurement-level candidates observed included:

- `CV_LOAD_OCP`: 3 SOs
- `UPower_GND1`: 2 SOs
- `V_BATT_54V6_MEAS`: 1 SO
- `Meas_Current4A5`: 1 SO

The parser can also see individual step labels such as `OVP,OCP,V_REG Trim`, `Startup and Firmware Check`, and `U-trim`, but the station-specific taxonomy is not yet certified.

### DATA_FINAL_TEST — 100 SO sample

Observed step/test failure evidence in the sample:

- step failure evidence: 13 SOs
- overall test-result failure evidence: 3 SOs
- `LeakageTest` step failure: 2 SOs
- `HiPotTest` step failure: 1 SO
- `UCh03A` measurement failure: 1 SO

This demonstrates that overall test result and individual failed steps must remain separate dimensions.

### DATA_ATE — 100 SO sample

Observed explicit `SN ... Fail` payload evidence in 9 SOs under the refined parser.

### DATA_ATE_PRE_POTTING — 100 SO sample

Observed explicit `SN ... Fail` payload evidence in 5 SOs.

### DATA_ICT — 100 SO sample

Observed 7 SOs with named defect evidence in the refined parser:

- `ICD Fail`: 4 SOs
- `ECJ Fail`: 2 SOs
- `Short Fail`: 2 SOs

These are payload-level named defect candidates and should be preserved verbatim during further learning before mapping to a normalized defect taxonomy.

### DATA_FINAL_TEST_1 — 100 SO sample

Observed 3 SOs with `Status=Fail` and 1 SO with `Fan Check: Channel 1.1 = FAIL` in the payload.

### DATA_AOI — 100 SO sample

Observed 4 SOs with explicit AOI/Flex/rework defect markers. Examples included `False Fail`, `@LocationDefective=F`, and defective feature/location markers. Because the payload may describe rework/false-fail handling, these must not be treated as ordinary production defects without station semantics.

### DATA_PIN_CHECK — 22 SO sample

Two SOs had explicit measurement out-of-range evidence:

- SO `1013013`: `PointRight = 0.729 mm`, `LowLimit = 0.75 mm`
- SO `1013836`: `PointRight = 0.733 mm`, `LowLimit = 0.75 mm`

This proves defect extraction cannot rely only on textual `FAIL` markers; explicit limits and measured values can encode the failure.

### DATA_HIGH_VOLTAGE — 100 SO sample

A sample payload contained:

`0|01,ACW,HI-LIMIT T,0.89,2.351,2.202,0.3`

This is a candidate limit-condition signal, but the semantics of each token are not yet validated. Do not classify it as a specific HV defect code yet.

## 6. Current top defect signals from the engineering sample

The following are the most useful current engineering signals, ranked by SO count within the relevant 100-SO station samples:

1. `DATA_ATS` step/test failure — 21/100 SOs
2. `DATA_FINAL_TEST` step failure — 13/100 SOs
3. `DATA_ATE` explicit test failure — 9/100 SOs
4. `DATA_ATE_PRE_POTTING` explicit test failure — 5/100 SOs
5. `DATA_ICT` `ICD Fail` — 4/100 SOs
6. `DATA_FINAL_TEST_1` `Status=Fail` — 3/100 SOs
7. `DATA_ATS` `CV_LOAD_OCP` measurement failure — 3/100 SOs
8. `DATA_ICT` `ECJ Fail` — 2/100 SOs
9. `DATA_ICT` `Short Fail` — 2/100 SOs
10. `DATA_ATS` `UPower_GND1` measurement failure — 2/100 SOs

These values are **engineering-sample frequencies**, not site-wide defect rates.

## 7. Anti-patterns confirmed by evidence

Do not:

- infer defect solely from `STATUS = 0`
- infer FPY solely from a pass/fail payload without first defining the station's first-pass semantics
- collapse step failure, measurement failure, and overall test failure into one defect field
- normalize `ICD`, `ECJ`, `Short`, or AOI false-fail labels into a common business defect code without evidence
- assume all `RESULT_DATA` payloads are JSON
- assume UTF-8 is always valid
- assume a BLOB row is a unique unit or unique SO without checking the table's grain
- interpret a single 100-SO sample as a production Pareto

## 8. Recommended next learning step

Build station-specific parsers with explicit contracts:

`station/table → payload format → result fields → step fields → measurement fields → defect evidence → normalized candidate taxonomy → confidence`

The parser output should preserve the original payload evidence alongside any normalized label.

Before promoting a normalized defect taxonomy, validate it against larger samples and station-specific business semantics.

## 9. Provenance

- Live metadata discovery: `TRACE` data dictionary via `oracle_mes_read_only_query` through MES MCP.
- Live BLOB sampling: `oracle_mes_result_data_blob_samples` through MES MCP.
- Controlled remote execution host: `FVN-ML-001` via RDC.
- Engineering sample working set: `/tmp/mes_blob_logic_20261009/` on `FVN-ML-001`.
- Summary files generated during the controlled session: `summary.json`, `defect_summary_v2.json` under the working set above.

## 10. Knowledge boundary

This record documents what was observed in the controlled sample and what the experimental parser inferred from payload structure. It does **not** establish official station defect codes, FPY policy, quality disposition policy, or causal relationships.
