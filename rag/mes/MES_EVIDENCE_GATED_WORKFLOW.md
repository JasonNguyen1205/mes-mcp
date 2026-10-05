# MES Evidence-Gated Analysis and Reporting Workflow

Status: mandatory agent workflow, administrator-directed 2026-10-04.

## Non-negotiable source roles
- Curated MES/SAP RAG documents are mandatory knowledge references for MES business interpretation: schema meaning, key relationships, routing rules, station semantics, genealogy, material movement, rework, KPI definitions and reporting caveats.
- Live Oracle MES is the authority for current operational facts, records, quantities, timestamps, status and report figures.
- Never substitute a RAG snapshot, prior report, cached export or remembered result for a live Oracle query.
- A retrieved document is guidance, not proof that a current SO has a matching record. Validate the applicable relationship and scope in Oracle.

## Native MES MCP orchestration (replaces retired Cline workflow)
- Use the domain-specific composite tool when available; for SO station balance use oracle_mes_so_station_remaining.
- The composite tool itself must retrieve applicable RAG passages first, then execute the live Oracle procedure/query and return both evidence sets in one result.
- Do not depend on Cline prompts, Cline task workflow files, or agent memory to enforce retrieval.
- Generic analysis still follows the required workflow below; if no composite tool exists, call mes_rag_search before any Oracle query.

## Required workflow — do not skip steps
1. Classify the request and identify relevant domains (order identity, MES routing, serial genealogy, material, station events, quality/FPY, rework, packing, fulfillment, SAP linkage).
2. Call `mes_rag_search` for each material domain before designing queries. Search using domain terms plus the specific concept; do not rely on one broad query.
3. Record retrieved document filename, section heading and the rule/definition used. If no relevant document is retrieved, inspect the relevant curated file directly or report the knowledge gap; do not silently proceed as if documented.
4. Build the Oracle query plan from those rules. State required keys, grain, scope, exclusions and deduplication before calculating.
5. Query live Oracle read-only for every current fact and figure. Preserve source object, filters, query scope and extraction time.
6. Reconcile the evidence: distinguish documented rule, live observation, interpretation and unresolved gap. RAG cannot validate a current fact; Oracle rows alone cannot define undocumented business semantics.
7. Validate every material conclusion against both applicable knowledge evidence and live Oracle evidence. If either is missing, downgrade the claim (PARTIAL / NOT VERIFIED) or block the KPI/conclusion.
8. Generate the report with an Evidence & Sources section. Include knowledge source + section, Oracle source object + scope, status and limitations per material conclusion.

## Evidence gate
A report is complete only when:
- Relevant RAG retrieval is recorded, or each missing domain is explicitly marked as a documentation gap.
- All operational figures have live Oracle provenance.
- Each business interpretation has an applicable documented rule or is explicitly marked unverified.
- Empty results are labeled NOT FOUND IN THIS SCOPE, never as proof of global absence.
- Candidate route/join mappings are not promoted to verified without live validation.
- KPI labels (especially FPY) are used only when the station-specific definition, first-run/retest treatment, grain and denominator are supported. Otherwise report raw counts/rates as indicators, not official FPY.
- Report states extraction time, filters, evidence status and open validation items.

## SO report retrieval checklist
For an SO report, retrieve and consult at minimum:
- `MES_CORE_LOGIC.md`, `MES_DATABASE_CATALOG.md`: core entities, keys and query constraints.
- `MES_ROUTING_AND_STATION_LOGIC.md`: MES routing authority and station event interpretation.
- `SERIAL_GENEALOGY.md` and `SO_GENEALOGY_RULES.md`: serial/order mapping and N:N safeguards.
- `FPY_PASS_FAIL_LOGIC.md`: station-specific pass/first-time logic and KPI caveats.
- `MATERIAL_EXPORT_LOGIC.md`: material event grain and limits of transfer evidence.
- `REPORTING_EVIDENCE_RULES.md`: report structure, evidence labels and scope.
- Add `../sap/SAP_SHIPMENT_TRACEABILITY.md`, `SO_STATION_THROUGHPUT.md`, or rework-specific references when the report includes those domains.

The SO-specific snapshot `ORDER_1023944_ANALYSIS.md` may guide discovery only; re-query Oracle and do not cite it as current evidence.

## Failure behavior
If RAG is unavailable, return a partial result with the missing knowledge domains identified. If Oracle is unavailable, do not present current operational figures as verified. Never claim a retrieval or validation step occurred unless tool output supports it.

## SO WIP state from BB ShopOrderStatus (2026-10-04)
For per-route station waiting buckets, use native `oracle_mes_so_wip_by_routing(order_no, part_no)`, which mirrors repository code: current SO revision → enabled MES route → per-station `COUNT_BY_ORDER_NO_PRC` → adjacent counter deltas → separate SCRAP count. Keep raw counters and route order in evidence. Do not substitute `oracle_mes_so_station_remaining` or throughput. This is aggregate routing-bucket WIP, not serial-level location. Inspect live Oracle procedure source before explaining counter inclusion/exclusion semantics. See `SO_WIP_ROUTING_DELTA.md`.
