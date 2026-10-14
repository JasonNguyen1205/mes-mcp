# MES Test Data Semantics — Evidence-Gated Reference

Status: partial; physical structure observations are not a universal product routing contract.

## Scope and source interpretation
- The station datasets DATA_ICT, DATA_ATS, and DATA_ATE represent different test-event sources. Their presence does not mean every product or order must visit all three stations.
- Expected stations must be derived from the effective MES routing for the target SO/part/revision and production period. Compare that route with observed station events as separate evidence layers.
- Resolve FA, MI/PCBA, and SMT order relationships through verified genealogy; the relationships can be many-to-many. Do not pool linked orders without stating the verified scope.

## Observed structure
- Dictionary observations recorded 19 columns for DATA_ICT, 19 for DATA_ATS, and 21 for DATA_ATE. Treat counts as dated schema observations and revalidate after schema changes.
- RESULT_DATA is a station result payload. ATE RESULT_DATA was observed in a tab-separated representation in the reviewed sample. Do not generalize that serialization to ICT or ATS without direct payload inspection.
- ATE includes HEADER_REV and FT in the observed schema. Header revision values vary; no direct mapping to the MES software-version label is established.
- STATUS and first-attempt flags are separate dimensions. For the reviewed station datasets, STATUS=0 means FAIL and STATUS=1 means PASS.
- For ICT, use DATA_ICT.FIRST_TIME for first-attempt semantics; do not substitute FT. Validate field meaning and attempt identity separately for ATS and ATE before calculating metrics.
- Barcode overlap between station tables is not sufficient to prove station sequence, route applicability, or a valid one-to-one event join.

## FPY, retest, and rework
- Raw PASS/FAIL counts, FT/FIRST_TIME counts, final pass, retest, rework, scrap, and official FPY are distinct measures.
- Calculate FPY only after validating station source, unit identity, attempt key, first-attempt semantics, denominator grain, time window, exclusions, and order/serial genealogy.
- A later PASS after an initial FAIL is not first-pass success.
- If event identity, first-attempt meaning, or denominator coverage is unresolved, report raw counts and mark FPY NOT VERIFIED.

## Required analysis output
For each target order, preserve:
1. Effective MES routing and route revision/validity evidence.
2. Expected stations versus observed station events.
3. Source order, part, serial/barcode, station, source timestamp, result/status, attempt/first-run flag, and rework linkage where available.
4. Evidence tier and gaps for each source; do not interpret missing or timed-out rows as proof that no event occurred.
5. Station-level FPY only where the validated denominator and numerator are reproducible.

## Open validation items
- Reconfirm live column contracts for all three datasets when schema freshness matters.
- Directly validate ICT and ATS RESULT_DATA payload format before describing encoding or fields.
- Validate ATS/ATE first-attempt semantics and attempt identity independently of ICT.
- Do not infer a universal station chain from one order, one product, or barcode overlap samples.
