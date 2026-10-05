# MES PASS/FAIL and FPY logic

Status: partially administrator-confirmed; official FPY grain and station-specific semantics remain validation gates.

## Confirmed rules
- In the relevant station datasets, STATUS=0 means FAIL and STATUS=1 means PASS.
- STATUS and first-time indicator are independent dimensions; never collapse them.
- For ICT, use DATA_ICT.FIRST_TIME, not FT.
- Raw event counts or grouped STATUS/FT counts are not official FPY.

## Required method before publishing FPY
- Validate each station's source table, unit identifier, attempt/sequence key, first-run field semantics, status mapping, and time scope.
- Define the denominator at the validated grain (normally eligible distinct unit serial × station × first attempt, subject to source-specific validation); document exclusions and coverage.
- Calculate first-pass success from eligible first attempts only. Do not treat a later PASS after a first FAIL as first-pass success.
- Keep retests, rework, final pass, and scrap/disposition in separate measures.
- Resolve serial-to-order scope through verified genealogy. Avoid N:N multiplication and report denominator coverage; never join only on part number.
- If first-attempt indicator is absent/ambiguous, duplicate events cannot be resolved, or unit identity is not validated, report raw counts and mark FPY NOT VERIFIED rather than inventing a formula.
- mapped_so scope reports each directly linked SO separately; do not pool. serial_scope uses only the supplied verified serial set and must state denominator and coverage.
## Required output
Report numerator, denominator, rate, station, SO/serial scope, time window, source, semantic validation status, retest/rework treatment, and exclusions. No official FPY claim until the station-specific logic is validated.
