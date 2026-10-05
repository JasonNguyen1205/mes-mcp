# MES reporting and evidence rules

Status: administrator-confirmed working rules, consolidated 2026-10-04. These rules govern reports and tool outputs.

## Output contract
- Present observed data, counts, timestamps, source objects, filters, and evidence status. Do not invent causal explanations or conclusions that the source does not establish.
- Every material claim should be traceable to a source query/object and scope. Include extraction time and filters for generated reports.
- Separate VERIFIED, CANDIDATE/INFERRED, NOT VERIFIED, and NOT FOUND IN THIS SCOPE. A scoped empty result is not proof that an event never occurred.
- Distinguish missing data, not-yet-queried data, unavailable source, and verified zero.
- Keep observed event counts separate from distinct units, final disposition, official KPI, and inferred quantity.
- Do not label order-quantity minus packed-quantity as scrap, shortage, loss, or WIP without supporting disposition records.
- Preserve source grain; do not silently deduplicate or aggregate.
## Required report structure
1. Scope: order(s), part, contract, time window, source systems/tables, extraction timestamp.
2. Observations: source-backed rows/counts with grain and filters.
3. Evidence status and limitations.
4. Open validation items; avoid unsupported narrative.
## Safety
Read-only Oracle by default. Do not expose credentials, employee identifiers, or raw sensitive payloads in RAG/report artifacts.
