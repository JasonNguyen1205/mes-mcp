---
name: mes-reporting
description: Reusable MES/MOM report orchestration with request interpretation, source routing, evidence gates, completeness/reconciliation, and standardized output templates.
version: 4
---

## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.

This directive supersedes every older instruction that pauses live S/4, defaults SAP research to Elasticsearch mining, or treats the 2026-11-30 PPDS exception as the only permitted live scope.

- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.


## CURRENT USER INSTRUCTION OVERRIDE — 2026-11-27

Current SAP facts MUST use live SAP S/4 read-only queries through authenticated Local Cline MCP → unified MES MCP. Discover unclear schema from live DDIC first. Never use ES mining as fallback; use it only for explicitly requested snapshot/history analysis. MES reads remain on the approved read-only route.

Material Readiness is a pre-production gate during order preparation. If reliable MES evidence confirms an order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor staging, fulfillment, consumption and discrepancies. Released-but-not-running is not Running.

## Historical SAP/S4 access note — 2026-11-25 (superseded)

- User instruction re-enables live SAP S/4HANA and `@S4` queries across MES Anything through authenticated Local Cline MCP fixed-purpose tools. Use `mes_intelligence_report` with `live_s4_enabled=true` only for exact-order `production_order`/`technical_process`; use `sap_material_readiness_evidence` for one exact AUFNR (optional exact plant, max 200 RESB rows); use `oracle_mes_read_only_query` for additional verified, allowlisted SELECT/WITH queries.
- Keep production read-only. No direct Oracle/SQL*Plus/SAP/HANA clients, tnsping, DB shells, direct Elasticsearch or alternate transports. No DML/DDL, writes, MV refreshes, service/configuration/secret changes, restart or deployment without separate authorization.
- `sap_query_mined_data` remains for indexed snapshots; `mes_rag_search` is curated knowledge only; `sap_order_material_staging_readiness` is separate MES staging, not SAP MR readiness. Distinguish all provenance classes. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.




# MES/MOM Reporting Skill — Shared Report Workflow

## Purpose

Provide a deterministic, reusable reporting capability for all agents working on MES/MOM domain questions. No agent should duplicate report-building rules in prompts; use this skill's workflow contract instead.

## When to Use

- SO/order status or research requests
- Part/material readiness checks
- Barcode (customer/internal/pallet/box) lookups
- Line state, station throughput, shift production reports
- Any combination of the above with cross-source correlation
- Material Readiness investigations (pre-release)
- The six governed report families: Traceability, Production Order, Production Health, Efficiency/OEE, Technical/Process, Continuous Improvement

## Workflow Contract

### Step 1 — Request Interpretation

Classify the incoming question into a typed `ReportRequest`:

1. Determine `entity_type` from the question scope:
   - Contains an SO/order number → `SO_ORDER`
   - Mentions part/material but no order → `PART_MATERIAL`
   - Contains barcode patterns → `CUSTOMER_BARCODE` or `INTERNAL_BARCODE`
   - References a production line → `LINE`
   - References a station/process → `STATION_PROCESS`
   - Asks about shift/daily output → `SHIFT`
2. Normalize filters using the canonical name mapping in `src/mes_mcp/reports/contracts.py`. Never invent filter names; use the exposed mapping or preserve as raw.
3. Select `report_kind` when the request matches one of the six governed families. Preserve exact entity/filter values. Live S/4 is globally re-enabled, but the report contract still requires `live_s4_enabled=true` for an applicable exact SO-scoped `production_order` or `technical_process` report. Set it when live SAP evidence is required; do not ask the user to re-authorize. Keep the fixed-purpose report allowlist and exact order scope.

### Step 2 — Source / Role Routing

Route per source profile from `contracts.SourceProfile`:

| Profile | Access | Tools | Notes |
|---------|--------|-------|-------|
| LIVE_MES | Allowed | `oracle_mes_read_only_query` via MES MCP semantic tools | Primary evidence for shop-floor data |
| INDEXED_SAP_ES | Allowed | `sap_query_mined_data` (Elasticsearch mining) | **EXCLUSIVELY indexed ES.** Never grant live MES or live S4 access to this role. |
| GENERAL_SAP_REF | Allowed | RAG documents, knowledge search, documentation | Context only; never current facts |
| LIVE_S4 | ALLOWED WITH REPORT-LEVEL OPT-IN | `mes_intelligence_report` (`production_order` / `technical_process`) and `sap_material_readiness_evidence` | Exact order scope; report-level opt-in for report families; the standalone reader is one AUFNR, optional plant, max 200 RESB rows. |

Role-based notes:
- **ES monitor** gets INDEXED_SAP_ES + GENERAL_SAP_REF only. It does NOT get live MES MCP or SAP @S4 access.
- **MES orchestrator** may route LIVE_MES + INDEXED_SAP_ES + GENERAL_SAP_REF and, when needed, LIVE_S4 under the explicit project authorization and report-level exact-order guardrails.
- **General SAP reference** gets GENERAL_SAP_REF only (no live data).

### Step 3 — Tool Invocation Sequence

Use the registered `mes_intelligence_report` MCP tool as the runtime entry point. For a governed report pass `report_kind`, `filters`, and any supported date/shift fields. When the task requires current SAP state and is an exact SO-scoped `production_order` or `technical_process` report, set `live_s4_enabled=true`; the user has already authorized live read-only S/4 access project-wide. For order-only Material Readiness evidence, use `sap_material_readiness_evidence` with one exact AUFNR, optional exact plant and limit<=200. Use `sap_order_material_staging_readiness` only for separate MES staging context. Use `sap_query_mined_data` for indexed snapshots and historical mining, and `mes_rag_search` for curated knowledge only. Additional SQL uses `oracle_mes_read_only_query` under the verified metadata/allowlist contract. Never use direct MES MCP HTTP or arbitrary tool forwarding.

The six report kinds are `traceability`, `production_order`, `production_health`, `efficiency_oee`, `technical_process`, and `continuous_improvement`. The lower-level `build_report_request()`, `plan_report_chain()`, `execute_report_chain()` and `assemble_report_result()` remain available for focused tests and internal adapters.


#### Unit-level traceability tool routing (2026-11-25)

- For FA SO + Part No traceability, use oracle_mes_so_unit_traceability when the active MES MCP server advertises that tool.
- For structured Traceability reports, call oracle_mes_so_report with include_unit_traceability=true (the report runtime sets this automatically). The report reuses its already-resolved FA→PCBA edge and nests the unit matrix under semantic_order_report.result.unit_traceability, avoiding a duplicate order-resolution query. Supply fa_order_no, fa_part_no, and linked pcba_order_no / pcba_part_no when known. If PCBA order is omitted, the tool must resolve exactly one direct FA→PCBA edge or return AMBIGUOUS / UNVERIFIED; never choose a candidate silently.
- The tool returns unit-level rows and source envelopes for MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING, and current FINISHED_GOOD_PS. Exact joins are PCB_BARCODE = INTERNAL_UID, FRIWO_BARCODE = INTERNAL_UID, CUSTOMER_BARCODE = EXTERNAL_UID, and current FG INTERNAL_BARCODE = INTERNAL_UID plus BARCODE = EXTERNAL_UID.
- Preserve every barcode verbatim, full BARCODE_BOX / BARCODE_PALETTE values, timestamps, source row counts, truncation and completeness flags. A missing current FG row is NOT_FOUND_IN_CURRENT_FINISHED_GOOD_PS; it is not proof of unpacked, scrapped or failed disposition.\n- When nested unit_traceability is PARTIAL, UNVERIFIED, AMBIGUOUS, ERROR or NOT_FOUND_IN_EXACT_UID_SCOPE, classify the semantic report source as PARTIAL and the overall report AT_RISK if other evidence is complete. A complete page is not complete genealogy; keep confidence at medium unless both identity chain and packaging are VERIFIED.
- Do not scan FINISHED_GOOD_PS_HISTORY unless a selective approved access path is verified. Do not use a broad OR join across INTERNAL_UID, EXTERNAL_UID and CUSTOMER_UID; separate exact key lookups avoid the unindexed EXTERNAL_UID scan.
- The user confirmed on 2026-12-02 that MES_INTERNAL_UID.CURRENT_LOCATION has not been updated upstream. Treat it as stale/non-maintained metadata and never as actual current station/WIP location; use exact per-unit timestamped station timelines.
- Runtime activation was verified on 2026-11-25 after user-authorized restart: health_check=OK, MES MCP v0.3.0, and both unit-traceability/report tools were invoked through authenticated Local Cline MCP. Recheck the live descriptor after any later deployment/restart.
- Unit traceability uses keyset pagination on exact INTERNAL_UID ordering. First call omits after_internal_uid; continue only when continuation.safe_to_continue=true, passing next_after_internal_uid unchanged. Keep each page raw rows and cursor. A terminal continuation page sets page_exhausted=true but scope_complete=false; the caller must reconcile all pages before declaring the SO population complete.
- Linked source rows (Panel, Housing, current Finished Good) have a separate 1000-row safety cap per UID page. A saturated or failed linked source blocks UID continuation; never advance the cursor while linked source rows may have been omitted. limit controls UID rows (1–250), not linked source row count.
- After collecting and reconciling the exact UID pages, use `oracle_mes_so_unit_station_evidence` for up to 500 exact internal UIDs when the active MCP runtime advertises it. Supply both exact FA/PCBA order-part pairs. Preserve per-source INPUT_DATE/IDX checkpoints and per-UID event rows; a failed station source makes the evidence PARTIAL. This adapter is code/test validated only until runtime activation and a read-only smoke test are separately authorized.
- For approved canonical knowledge changes, use Local Cline MCP `knowledge_sync_trigger` with the exact source SHA-256 and user/admin approval reference. Do not publish candidate learning or invoke direct AnythingLLM/Qdrant APIs. Completion requires the event to reach COMPLETED and the manifest to prove exact-source retrieval.


### ICT attempt and test-step analysis (2026-11-25)

- When a request includes exact SO + Part No + unit barcode, Traceability and Technical/Process report plans include `oracle_mes_ict_unit_test_evidence`.
- The tool accepts an exact MES internal UID or customer barcode. It first performs an exact `INTERNAL_UID` lookup, then a separate exact `EXTERNAL_UID` lookup only if needed; it does not use a broad OR join. It resolves the FA↔PCBA pair and queries the linked ICT order/part. Ambiguous identity mappings fail closed.
- Preserve every attempt in `INPUT_DATE`, then `IDX` order. Never use "ever PASS" as latest disposition.
- Keep `STATUS`, `FIRST_TIME`, `openFail` count, test-step raw strings and latest status as separate facts. The parser scopes observed dictionaries by `boardName + ver`.
- No global STATUS mapping, engineering-unit conversion, `*****`/Skip interpretation or openFail grammar is assumed. When the raw header contains Step and Part No., the parser extracts only the first two body tokens as candidates; even exact step + partsN matches remain unverified until validated across programs. Keep openFailBody separate from ictResultDetail.measV because sampled raw values can differ.
- If the query hits its row limit, a payload fails parsing, the payload barcode mismatches, or event ordering is incomplete, report PARTIAL and preserve the exact reason. Do not claim all attempts were retrieved.
- The 353-UID FA/PCBA export report contains 480 event metadata rows but not full RESULT_DATA payloads. It is not evidence that all test-step arrays have been parsed. Use the exact-barcode tool for full per-attempt payloads after runtime activation. Real sample corpus and catalog findings are documented in outputs/mes-learning/ict-parser-samples/ICT_PARSER_REAL_DATA_VALIDATION_2026-11-25.md.

### Step 4 — Evidence Gates

Before declaring any report evidence:

1. **Schema verification**: Verify MCP schema, column names, types and relationships before joins. Never guess columns.
2. **Source-specific evidence requirement**: Current MES facts come from live unified MES MCP queries; current SAP facts may come from approved live S/4 queries when required, while indexed ES is a distinct historical/snapshot source with its own freshness/coverage. RAG is context only, never production truth.
3. **Pagination completeness**: Distinguish page size from total count. An empty result is NOT FOUND IN SCOPE, not zero activity.
4. **Cross-source reconciliation**: Run `_build_reconciliation_checks()` to verify aggregate vs detail, barcode preservation, PCS vs boxes/pallets.
5. **Evidence status labels**: VERIFIED (rows present + page exhausted), PARTIAL (partial results), NOT_FOUND (empty result in exact scope), ERROR (query/runtime failure), UNVERIFIED (no result yet), BLOCKED (unresolvable dependency).
6. **Confidence scoring**: Compute 0.0-1.0 from verified source count and page exhaustion.

### Step 5 — Completeness & Reconciliation

For every report, verify these invariants:

- **Aggregate vs detail**: Total quantities match across aggregate/detail grains
- **Barcode preservation**: All physical identifiers preserved intact (leading/trailing chars)
- **PCS vs boxes/pallets**: Quantity reconciliation across packaging types
- **Event counts vs distinct units**: Unit-level data consistency
- **Source completeness at reported grain**: Each source reports only what its scope covers

### Step 6 — Output Template

Use this structure for every report output:

```markdown
# Report: [objective]

**Status:** COMPLETE | READY_FOR_RELEASE | AT_RISK | UNVERIFIED | INCOMPLETE | SHORTAGE
**Confidence:** 0.0–1.0 score
**Reported at:** [observation timestamp]

## Filters Applied
| Filter | Value |
|--------|-------|
| order_no | ... |

## Evidence Sources
| Profile | Status | Source/Tool | Row Count | Page Exhausted |
|---------|--------|-------------|-----------|----------------|
| LIVE_MES | VERIFIED | oracle_mes_so_timeline | 15 | true |
| INDEXED_SAP_ES | GAP | sap_query_mined_data | 0 | false |

## Reconciliation Checks
| Category | Status | Details |
|----------|--------|---------|
| AGGREGATE_DETAIL | PASS | ... |
| FULL_BARCODE_PRESERVATION | PASS | ... |

## Key Findings
[Verified facts with source references]

## Uncertainties
[What is unverified, partial, or scoped-gap]

## Next Actions
[Validation steps needed, if any]
```

## Report status semantics

- `COMPLETE` means the requested report scope is evidence-complete. It does not mean a production order is authorized for release.
- `READY_FOR_RELEASE` is reserved for a fully reconciled Material Readiness decision after demand, supply, QM, UOM, allocation and need-date gates are verified.
- `SHORTAGE` is allowed only after the complete Material Readiness supply calculation proves demand exceeds confirmed eligible supply.
- `AT_RISK`, `UNVERIFIED`, `INCOMPLETE` preserve gaps and source failures.

## Runtime coverage and known limitations (2026-11-20)

- Traceability, Production Order, Production Health, Efficiency/OEE, Technical/Process and Continuous Improvement have registered runtime plans and MCP handler adapters.
- oracle_mes_so_unit_traceability and the extended oracle_mes_internal_barcode_traceability are active in the MES MCP runtime. The keyset-pagination signature was activated by a second user-authorized service restart on 2026-11-25; page 1 and page 2 were both invoked successfully through authenticated Local Cline MCP. The structured report still embeds one bounded page and exposes its continuation metadata; use the standalone tool to retrieve and reconcile all pages when full SO population coverage is required.
- Exact-key standalone adapters are registered for customer barcode (`oracle_mes_customer_barcode_ict_failures` — housing-link resolution + ICT first-fail only), internal UID (`oracle_mes_internal_barcode_traceability`), SAP HU Box (`oracle_mes_box_traceability`) and SAP HU Pallet (`oracle_mes_pallet_traceability`). Current packing tools query `FINISHED_GOOD_PS`; they do not reconstruct unpack/cancel history.
- `oracle_mes_so_unit_station_evidence` was live-smoked on 2026-11-26 for FA SO 1030247 / Part 20003377 and PCBA SO 1030248 / Part 20007381 with all 353 exact Internal UIDs. It returned `QUERY_COMPLETE`, 1,138 events, 353 per-UID records, 0 unmatched UIDs, 0 zero-event UIDs, and all nine source queries complete with no truncation. Source counts: DATA_ICT 480 (353 UIDs, 3 pages), DATA_HIGH_VOLTAGE 359 (353 UIDs, 2 pages), DATA_FINAL_TEST 299 (270 UIDs, 2 pages). DATA_AOI, DATA_AOI_REWORK, DATA_MI, DATA_ATS, DATA_BURN_STATION and DATA_REWORK were complete-empty in this exact scope only. Every UID had 2–8 events. Preserve raw STATUS; no PASS/FAIL or disposition mapping.
- For the 97 UIDs NOT_FOUND in current FINISHED_GOOD_PS by exact key, the latest returned station event was from DATA_HIGH_VOLTAGE for 83 and DATA_FINAL_TEST for 14. This is only the latest observed event, not a current physical station or disposition claim.
- Full raw events: `outputs/mes-learning/MES_SO_UNIT_STATION_EVIDENCE_1030247_1030248_2026-11-26.json`; per-UID packing/station reconciliation: `outputs/mes-learning/MES_SO_UNIT_PACKING_STATION_RECONCILIATION_1030247_1030248_2026-11-26.json`.
- Box/Pallet pagination contract (source change 2026-11-26; MES MCP process started at 16:33 after the code change, but exact tool-level pagination runtime smoke remains UNVERIFIED as of 2026-11-27): both tools accept `after_barcode`. They first verify exact-scope `COUNT(*) == COUNT(DISTINCT BARCODE)` before permitting a BARCODE keyset cursor. When `has_more=true`, pass the exact returned `next_after_barcode` to the next call. Accumulate pages and stop only when `page_exhausted=true`; if `cursor_key_unique=false`, count validation fails, or no safe cursor is returned, keep the result PARTIAL and do not invent an offset. The response exposes `reported_total_count`, page counts, cursor and completeness flags.
- Exact pallet `00000020000000098254` audit: 256 rows, 256 distinct CUSTOMER_BARCODE values, 256 distinct INTERNAL_BARCODE values, 18 boxes. Query-level keyset validation using `ORDER BY BARCODE` returned 250 + 6 rows and reached page exhaustion. Full evidence is saved at `outputs/mes-learning/PALLET_TRACEABILITY_00000020000000098254_COMPLETE_2026-11-26.json`. The new connector keyset implementation is unit-tested but not live until the MES MCP service is reloaded.
- Customer barcode `9675954026294012396` live smoke resolved one housing mapping but the old runtime query returned `DatabaseError` because its implementation used FA order/part from LINK_BARCODE_HOUSING for ICT. The corrected code resolves `MES_INTERNAL_UID.ORDER_NO_PCBA/PART_NO_PCBA` first. A separate approved read-only query on exact PCBA 1030248/20007381 returned 2 DATA_ICT attempts, one matching raw `STATUS=0 AND FIRST_TIME=1`. The MES MCP process started at 2026-11-26 16:33 after the corrected source changes. However, the high-level report-router route and standalone exact tool still require independent live smoke as of 2026-11-27; generic exact-key SQL verification is not report-router acceptance.
- The high-level `mes_intelligence_report` planner now has code/test routes for these four exact identifier scopes. The MES MCP process started at 16:33 on 2026-11-26 after the relevant code changes. However, the high-level exact-identifier report routes were not independently smoke-tested by 2026-11-27. Treat planner runtime acceptance as UNVERIFIED; use only standalone tools whose live descriptors and exact calls are confirmed.
- 2026-11-26 live report smoke: OEE for Line Control line 6 / Assembly 2 / order_id 1030870 returned four PPH observations; the state row's LAST_UPDATE is 2026-11-22 09:02:23.730. Availability and aligned quality denominators remain UNVERIFIED; performance is PARTIAL; OEE stays null. Continuous Improvement for Part 01899400 / ATE returned 10 candidate orders and 14 observations, status CANDIDATE_TREND; no rule promotion. Use filters object keys `line_id`, `order_id`, `line` for OEE and `part_no`, `station` for CI.
- OEE is never inferred from PPH fields alone. Availability, Performance and Quality must each have validated source semantics; otherwise OEE remains null.
- `oracle_mes_ict_unit_test_evidence` is active and runtime-verified (2026-11-25) for exact SO + Part No + full barcode. It resolves exact FA↔PCBA UID mapping through `TRACE.MES_INTERNAL_UID`, parses each bounded ICT `RESULT_DATA` attempt, and preserves raw test-step/openFail values. Live smoke tests passed for 15.0310/v4.0.0, 20.0310/v1.0.0 and 15.5743/v1.0.0. Do not treat the older 16-KB prefix sampler as a complete payload when truncated.
- Continuous Improvement keeps FPY separate per SO and machine; at least three independent orders with non-zero station denominators are required. Rule promotion remains pending counterexample review.
- Material Readiness remains a separate decision workflow; a COMPLETE standard report must never be interpreted as READY_FOR_RELEASE.

## What NOT to Do

- Do not build reports by composing long prompt rules in agent instructions. Use this workflow contract.
- Do not infer live facts from RAG alone — always cross-reference with live MES MCP data.
- Use LIVE_S4 only when required by the evidence plan and within the approved fixed-purpose/report-level scope. Do not enable it for broad scans, arbitrary SQL or legacy SAP wrappers. The project-level user authorization does not bypass object allowlists, read-only validation or the general MCP query contract.
- Do not treat empty query results as zero activity; label as NOT FOUND IN SCOPE.
- Do not duplicate the orchestration workflow in Cline skills or agent definitions. Reference this skill instead.
- Do not grant INDEXED_SAP_ES role live MES or live S4 access.

## Dependencies

- `src/mes_mcp/reports/contracts.py` — typed request/result models
- `src/mes_mcp/reports/orchestrator.py` — deterministic planning and result assembly
- `src/mes_mcp/reports/execution.py` — fail-closed runtime dispatch
- `src/mes_mcp/reports/runtime.py` — six report-family adapters and source envelopes
- `docs/reports/ARCHITECTURE.md` — full architecture documentation
- `tests/test_reports_contracts.py` + `tests/test_reports_orchestrator.py` — contract tests (45 tests passing)


## Step 7 — Canonical knowledge and automatic downstream sync

When report work produces a reusable finding, record it with evidence/provenance in the canonical domain RAG and follow the shared policy at rag/mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md. After evidence validation and approval for promotion, automatically trigger the configured AnythingLLM publishing workflow in the same work cycle; do not wait for a separate sync request. Verify the source/version manifest, embedding/index completion and exact-source retrieval from the configured Qdrant-backed collection. Never publish unapproved drafts, hypotheses, restricted content or volatile production facts. If the approved non-secret authentication path or workflow is unavailable, record BLOCKED and hand off; never inspect stored secrets or bypass authentication.\n
- Runtime verification addendum (2026-11-25): the ICT evidence tool is active. For Traceability reports with an exact barcode, retrieve parsed attempts from `metadata.evidence_payloads.ict_unit_test_evidence.result`; the execution-chain step summary alone intentionally contains only a compact summary. Distinguish the nested ICT source status from the overall report status, which may remain AT_RISK due to other source gates.


### Complete-cohort ICT payload retrieval — validated 2026-11-25

- For a request covering every unit in an SO + Part No cohort, first enumerate the complete exact UID population and its ICT event metadata; do not assume the event export includes RESULT_DATA.
- Retrieve full RESULT_DATA separately for each exact internal UID barcode through oracle_mes_ict_unit_test_evidence, passing the exact FA SO + Part No + full barcode. Set include_test_steps=true and use a bounded limit that covers the per-unit history; verify has_more=false / page_exhausted=true.
- Reconcile every UID's returned attempt count to the event-export attempt count, verify every parsed payload barcode equals the requested internal UID, and verify per-unit attempt ordering. The cohort is complete only when all UID scopes pass these checks; otherwise preserve explicit PARTIAL / NOT_COLLECTED / COLLECTION_ERROR status.
- Store complete per-unit parsed attempts in durable UID-keyed JSON artifacts and keep a compact 353-row index for report use. Preserve all test-step raw fields and openFail records; do not truncate physical barcode identifiers.
- Validated cohort: FA SO 1030247 / Part 20003377 -> PCBA SO 1030248 / Part 20007381, 353 UIDs, 480/480 attempts, 228,960 test-step rows and 280 openFail rows. Evidence is under outputs/mes-learning/ict-parser-samples/cohort-1030247/ and the consolidated MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json/.csv.
- Observed raw STATUS distribution in this cohort is {0:126, 1:354}; all 353 latest raw STATUS values are 1. These are raw source values only, not a validated PASS/FAIL mapping. FIRST_TIME is also raw-only. No product disposition is inferred.
- This cohort validates one board/version family (15.5743-02-01 / 1.0.0). The other observed families were validated in separate samples; do not assume they apply to this cohort or promote the sample catalog as an approved program master.


## Latest ICT and report runtime contract — 2026-11-25

The runtime-registered `oracle_mes_ict_unit_test_evidence` returns exact-barcode ordered attempt history with parsed raw RESULT_DATA. The FA 1030247 / Part 20003377 ↔ PCBA 1030248 / Part 20007381 cohort is complete: 353/353 UIDs, 480/480 attempts, 228,960 detail rows, 280 openFail rows, no parser errors or barcode mismatches. Preserve raw STATUS/FIRST_TIME, all identifiers and raw measurement/limit/openFail strings; never infer PASS/FAIL, units, markers or final disposition. Current FG matches are 256/353; the remaining 97 are disposition-unresolved. See the 2026-11-26 agent handoff under mes-anything/knowledge/agent-briefings.

Report-family smoke on 2026-11-25: Traceability, Production Order, Production Health and Technical/Process executed but all returned AT_RISK. Efficiency/OEE and Continuous Improvement did not return parseable JSON under the supplied args and remain BLOCKED/SCHEMA NOT VERIFIED. Do not mark W6 complete until all six report families pass input/response contract, runtime and regression acceptance. A parseable report is not business acceptance.

Read the exact current handoff before new report-family work: `/home/jason_nguyen/mes-anything/knowledge/agent-briefings/MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-26.md`.


## Current execution addendum — 2026-11-27

Read /home/jason_nguyen/mes-anything/knowledge/MES_ANYTHING_DYNAMIC_MEMORY.md and /home/jason_nguyen/mes-anything/knowledge/agent-briefings/MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-27.md before new W0–W7 reporting work. The handoff supersedes older runtime/sample-size notes below where they conflict.

- Traceability latest bounded cohort: FA SO 1030247 / Part 20003377 ↔ PCBA SO 1030248 / Part 20007381; 353/353 panel→UID and 353/353 UID→customer identity links; 1,138 station events; 256 exact current FG pairs; 97 current-FG-unmatched UIDs with unresolved disposition; 18 Box IDs and one Pallet ID. Exact Pallet 00000020000000098254 has 256 unique Customer Barcodes and 256 unique Internal UIDs. Preserve all full identifiers and leading zeroes.
- Exact Customer Barcode, Internal UID, Box and Pallet live source queries were verified through the generic approved read-only query path on 2026-11-27. These do NOT prove high-level mes_intelligence_report planner routing. High-level exact-identifier report-router acceptance remains UNVERIFIED until each report kind/filter is invoked and reconciled through the active runtime. The current authenticated Local Cline MCP catalog exposes 38 tools but not mes_intelligence_report or report-specific tools; do not bypass with direct HTTP/alternate transport. Tool exposure/routing requires separate approval.
- MES MCP process restarted 2026-11-26 after exact-identifier code changes; do not describe those changes as still awaiting that prior reload. However, no end-to-end high-level report-router smoke was captured on 2026-11-27, so do not claim report acceptance. Standalone tool availability must be checked from the live descriptor.
- Station adapter oracle_mes_so_unit_station_evidence was live-smoked for all 353 exact UIDs: 1,138 events, nine source queries complete; six sources complete-empty only in this exact scope. Latest observed event is not a current physical station or disposition.
- Correct station dictionary join is TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX; bounded eight-Part result 78 rows, exhausted, no unmatched dictionary rows or duplicate route-row keys. Work Center-to-production-level mapping and SO-specific route effectivity remain UNVERIFIED.
- Historical 2026-10-03 DDL for TRACE.V_PRODUCTION_SCHEDULE_MI references DATA_ICT, PRODUCTION_PLAN_IFS and SAP_WORK_CENTER but no DATA_MI; QTY/FULLFILL/STATUS derive from ICT pass-count and packing/date logic. Treat as schedule/packing projection, not MI inspection evidence; current live view DDL is unverified. MI panel-to-UID identity is verified; MI inspection/acceptance remains UNVERIFIED because DATA_MI was empty in this exact cohort.
- Production Health / Assembly 2: use the user-confirmed explanation that production ceased but operator did not press Stop Line. This is not a DB audit event. Auto Stop is deferred. COMPLETE means evidence-scope completeness, not operational health.
- Material Readiness: overall ZP01 remains UNVERIFIED / BLOCKED_NOT_READY_FOR_RELEASE / SHORTAGE NOT PROVEN; miner paused. PO 4500021658/00010 is historical receipt, not current eligible supply in the checked scope. PO 4500095037/00010 has 800 ST remaining by EKET arithmetic due 2026-12-17, but no EKES confirmation for the remaining quantity, no direct order allocation, zero current stock in checked buckets, PR 372 ST vs PO 1,200 ST mismatch and unmapped release/QM codes. Treat it as FUTURE SUPPLY CANDIDATE — NOT YET ELIGIBLE / NOT ALLOCATED.
- DWH_PROD/local/@S4 metadata validator now uses VIEW_NAME for ALL_VIEWS, TABLE_NAME for table/column dictionaries and OBJECT_NAME for ALL_OBJECTS; CDHDR/CDPOS have narrow PO/PR change-history guardrails. These code/test changes are not loaded in the running MES MCP process. Do not query these sources until separate reload authorization and live smoke.
- Current regression: MES MCP 1,187 passed / 2 skipped; Local Cline MCP 511 passed; MES Anything targeted chatbot/knowledge-sync suite 209 passed / 8 subtests. Tests do not replace live report/business acceptance.



## Exact-entity report routing and complete packing pagination — 2026-11-27

- The authenticated Local Cline MCP bridge exposes the governed `mes_intelligence_report` tool as one exact, fixed-name MES MCP call; it does not expose arbitrary MES MCP tools. Use `report_kind` for the six report families, or `entity_type` for exact-entity lookups (`customer_barcode`, `internal_barcode`, `box`, `pallet`, `part_material`, `so_order`, `line`, `station_process`, `shift`). Do not pass both fields.
- SO-level Traceability, Production Order and Technical/Process reports require exact `order_no` + `part_no`. Box and Pallet entity lookups require the full exact `box` / `pallet` identifier. Customer/Internal Barcode lookups require the full exact barcode. Preserve leading zeroes and all identifier characters.
- Box/Pallet report handlers now traverse keyset pages sequentially, only when `cursor_key_unique=true` and the returned `next_after_barcode` strictly advances. Page size is at most 250 and the automatic report budget is 20 pages. The report reconciles returned rows, full-scope counts, distinct Customer Barcodes and distinct Internal Barcodes. Missing/unsafe cursors, count errors, duplicates, page-budget exhaustion or mismatched totals leave `scope_complete=false`; never present a partial page as the full pallet/box.
- This source implementation is code/test validated only until the running MES MCP and authenticated Local Cline services are reloaded and exact-identifier reports are smoke-tested through the authenticated Local Cline MCP route. Do not use direct HTTP/alternate transports as a substitute. Report runtime acceptance remains UNVERIFIED until that smoke test completes.


## Unified MES/MOM Agent Knowledge — 2026-11-27

Before any MES/MOM process, production-order, routing, genealogy, quality, packaging, Material Readiness, Line Control or report task, every agent and child agent MUST read:
- .cline/memory/mes-mom-unified-agent-brief-20261127.md
- .cline/skills/mes-mom-intelligence/SKILL.md
- rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md
- .cline/skills/mes-reporting/SKILL.md for report work

The unified brief consolidates order identity/date rules, panel/UID/customer barcode distinctions, Box/Pallet identity, many-to-many genealogy, route-layer boundaries, station/ICT semantics, current-FG versus historical disposition, Line Control freshness, FPY/OEE gates, Material Readiness lifecycle and evidence/pagination rules. It is subordinate to detailed canonical domain documents where they provide narrower verified rules.

**Latest user instruction (2026-12-02):** use live SAP S/4 for current SAP facts through authenticated Local Cline MCP → unified MES MCP. Discover unclear structure from live DDIC first. Do not use SAP ES mining as a fallback; use only for explicitly requested snapshot/history analysis. Keep MES read-only access on the approved authenticated Local Cline MCP → unified MES MCP route.

**Material Readiness lifecycle rule (user-confirmed):** check readiness during production-order preparation before production starts. If reliable MES execution evidence shows the order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor staging, fulfillment, consumption and discrepancies. Released-but-not-running is not Running.

Completed demonstration report: outputs/mes-mom-reports/2026-11-27/traceability/SO_1030247_PART_20003377_COMPLETED_TRACEABILITY_REPORT.md. The report artifact is complete; its business disposition remains PARTIAL/AT_RISK because 97 of 353 linked units were not found in current FINISHED_GOOD_PS by exact keys and their disposition is unresolved.

Historical policy marker (superseded by the current project pause): Current SAP/S4 access rule — live read-only access re-enabled (2026-11-25). This dated project-wide re-enablement is not a blanket authorization for live S/4 queries; follow the latest user instruction and any narrowly scoped exception only.


## Project language standard

All project-authored content, task instructions, reports, comments and reusable knowledge MUST be written in English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required, with an English explanation.
