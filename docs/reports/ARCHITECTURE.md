# MES/MOM Report Architecture — Source-Neutral Reporting Layer

**Version:** 1.1 (2026-11-20)
**Status:** Six report-family runtime dispatch implemented; evidence gaps and identifier/OEE limitations remain explicit.

## Overview

This module elevates MES/MOM agent reporting from prompt-only rules into shared, tested types and deterministic orchestration workflows. It supports arbitrary requested report scopes with source-specific permissions and evidence-grade reporting.

## Architecture Components

### 1. Contract Types (`contracts.py`)

**ReportRequest** — Source-neutral typed report request carrying all filters as first-class arguments:
- `objective` — Natural language description of the report scope
- `entity_type` — ReportEntityType enum (SO_ORDER, PART_MATERIAL, CUSTOMER_BARCODE, etc.)
- `filters` — Tuple of ReportFilter(name, value) carried into tool input_spec at every step
- `date_from`, `date_to`, `shift` — Temporal filters propagated to downstream steps
- `_source_policy` — Per-source permission rules (MES MCP, ES, SAP Ref, S4 deny-by-default)

**ReportResult** — Deterministic contract output with evidence-grade metadata:
- `status` — READY_FOR_RELEASE, AT_RISK, UNVERIFIED, INCOMPLETE, SHORTAGE
- `confidence` — 0.0-1.0 score based on VERIFIED source count and page exhaustion
- `source_results` — Per-source StatusResult (profile, EvidenceStatus, row_count, provenance)
- `reconciliation_checks` — Aggregate vs detail, PCS vs boxes/pallets, event counts vs distinct units
- `contradictions` — Cross-source conflicts with descriptions and resolution

**SourceProfile** enum — Immutable source identity:
- LIVE_MES — oracle_mes_read_only_query (Oracle TRACE/LINECONTROL)
- INDEXED_SAP_ES — Elasticsearch mining of SAPSR3 data
- GENERAL_SAP_REF — RAG / documentation / knowledge search
- LIVE_S4 — Disabled by default; exact SO-scoped report opt-in allows only the fixed-purpose `sap_order_component_requirements` reader
- UNCLASSIFIED — Unknown tool/source mapping; denied to every agent until explicitly classified

**EvidenceStatus** enum:
- VERIFIED — Rows present, page exhausted, and scope not explicitly incomplete
- PARTIAL — Rows present but pagination or scope completeness is unresolved
- NOT_FOUND — Empty result within exact queried scope; never proof of global absence
- ERROR — Query/runtime failed; not an empty business result
- UNVERIFIED — No result yet
- BLOCKED — Unresolvable dependency failure

SourceResult preserves returned row count separately from reported index totals,
plus scope completeness, page count, cursor presence, freshness class, query
observation time and source snapshot/index time. Missing timestamps remain null;
assembly time is not substituted for source observation time.

### 2. Orchestration Layer (`orchestrator.py`)

**plan_report_chain(request)** — Produces deterministic ChainPlan with:
- Steps generated per entity type (SO_ORDER needs routing+genealogy; LINE needs line state)
- Every filter carried into each step's input_spec as first-class tool arguments
- Source policy enforced with live S4 deny-by-default
- Optional ES monitor path for material transfer via indexed SAP ES

**assemble_report_result(request, chain)** — Converts chain execution to ReportResult:
- Populates SourceResult with objects_queried/predicates_used/verified_columns from step metadata
- Classifies evidence using StepStatus enum (not boolean gates)
- Builds reconciliation checks from raw_rows data
- Computes confidence score 0.0-1.0

### 3. Helper Functions (`contracts.py`)

**normalize_filter_name(raw_name)** — Maps user-facing filter names to canonical SQL predicate names:
- `order_no` → `ORDER_NO`
- `part_no` → `PART_NO`  
- `customer_barcode` → `CUSTOMER_BARCODE`
- `internal_barcode` / `internal uid` → `INTERNAL_BARCODE`
- `box` / `box_barcode` → `BARCODE_BOX`
- `pallet` / `pallet_barcode` → `BARCODE_PALETTE`
- `line_id` → `LINE_ID`; `order_id` → `LINECONTROL_ORDER_ID` (Line Control bridge identifier, not a MES SO alias)
- `station` → `STATION_CODE`; `process` → `PROCESS_CODE`

Exact identifier report routing is defined for customer barcode (housing-link → exact MES_INTERNAL_UID → linked PCBA order/part → raw ICT first-fail only), internal barcode (unit genealogy), box (current packing rows) and pallet (current unit/box membership). Box/pallet reports do not reconstruct unpack/cancel history. The exact-key planner changes are code/test complete but are not live until the MES MCP service loads the updated module.
Box and Pallet standalone adapters now expose bounded keyset continuation using `after_barcode`. Before allowing the cursor, the adapter checks exact-scope `COUNT(*) == COUNT(DISTINCT BARCODE)`; if uniqueness is not verified, it returns the page without a continuation cursor and keeps the scope incomplete when more rows exist. Continue with the exact `next_after_barcode` until `page_exhausted=true`, accumulating every page. The 2026-11-26 exact pallet audit for `00000020000000098254` found 256 rows, 256 distinct customer barcodes, 256 distinct internal barcodes and 18 boxes. This pagination code is tested but not live until an approved service reload.
- Unknown names preserved as `('raw', raw_name)` for exact-preservation

**build_source_policy(...)** — Builds coordinator source permissions:
- LIVE_MES=✓, INDEXED_SAP_ES=✓, GENERAL_SAP_REF=✓, LIVE_S4=✗ by default (explicit fixed-purpose SO opt-in only)
- `live_s4_enabled=true` is accepted only for exact SO-scoped Production Order/Technical Process reports; default remains false
- Per-agent least-privilege access is enforced by reports/agents.py

### 4. Reconciliation Checks

Implemented in `_build_reconciliation_checks(request, step_results)`:
- **AGGREGATE_DETAIL** — total_qty matches across aggregate/detail grains
- **FULL_BARCODE_PRESERVATION** — All physical identifiers preserved (leading/trailing chars intact)
- **PCS_VS_BOXES_PALLETS** — Quantity reconciliation across packaging types

## Key Fixes Applied in v1.0

| Defect | Fix |
|--------|-----|
| all_sources_verified blocked by GAP evidence | GAP now recognized as scoped gap, not blocker; requires at least one VERIFIED source |
| Filters only stored in metadata | Every filter carried into tool input_spec as first-class arguments |
| No INDEXED_SAP_ES role support | Added explicit mapping for sap_query_mined_data/sap_bom/sap_material to ES profile |
| Empty row_count = zero activity proof | Changed to GAP status; never proves global absence |
| Source profile misclassification | Only sap_query_mined_data maps to indexed SAP ES; sap_knowledge_search maps to general reference |
| Agent access not explicit in code | Added declarative AgentContract registry and fail-closed source/tool validator |
| Empty result vs runtime failure conflated | Added NOT_FOUND and ERROR evidence statuses |
| Index total vs retrieved rows ambiguous | SourceResult separates returned row count from reported total count |
| Missing objects_queried/predicates_used/verified_columns in SourceResult | Now populated from step result metadata during assemble_report_result |
| No reconciliation checks | Implemented aggregate/detail, barcode preservation, PCS vs boxes/pallets |

## Usage Example

```python
from src.mes_mcp.reports import (
    build_report_request,
    plan_report_chain,
    assemble_report_result,
    ReportEntityType,
)

# 1. Build request with arbitrary filters
request = build_report_request(
    objective="Material readiness check for order",
    entity_type=ReportEntityType.SO_ORDER,
    filters=[("order_no", "SO001"), ("part_no", "M123")],
    date_from=datetime(2026, 1, 1),
)

# 2. Plan execution chain (filters carried to every step)
chain = plan_report_chain(request)

# 3. Execute steps (tool calls happen here in real implementation)

# 4. Assemble result with full provenance and reconciliation
result = assemble_report_result(request, chain)
print(result.status)          # READY_FOR_RELEASE | AT_RISK | UNVERIFIED | INCOMPLETE
print(result.confidence)      # 0.0 - 1.0
print(result.reconciliation_checks)  # ReconciliationCheck[] with aggregate/detail results
```

## Source Policy Enforcement

| Source Profile | Default Status | Reason |
|---------------|----------------|--------|
| LIVE_MES | ✓ Allowed | Approved MCP tool |
| INDEXED_SAP_ES | ✓ Allowed | Approved ES query |
| GENERAL_SAP_REF | ✓ Allowed | RAG knowledge |
| LIVE_S4 | ✗ Denied by default | Explicit per-report opt-in; exact `sap_order_component_requirements` tool only |

The current report adapter allows LIVE_S4 only when `live_s4_enabled=true` is supplied on an exact SO-scoped Production Order or Technical/Process request. The tool is fixed-purpose, reads `SAPSR3.RESB@S4` plus the local MES order-date projection, requires client 500 and a normalized AUFNR, caps the reservation population at 200, and executes through the unified MES read-only query path. `sap_query`, direct database clients, arbitrary SQL, and other LIVE_S4 tools remain denied.

## Test Coverage

- Focused tests cover request building, validation, source policy, agent registry/tool isolation, filter normalization, 
  orchestrator chain planning, step-to-profile mapping, evidence classification, report status 
  computation, reconciliation checks, and confidence scoring
- Key verified behaviors: GAP evidence doesn't block verification, live S4 deny-by-default,
  filters carried to input_spec, barcode preservation checks

## Dependencies on Existing Architecture

- Reuses ChainPlan/ChainStep from `src/mes_mcp/orchestrator.py`
- Uses SourceScope from `src/mes_mcp/mining/contracts.py` for provenance
- Evidence types from `src/mes_mcp/models/evidence.py`
- Intelligence roles pattern (production_order.py) informs role-based source policy design

## Skill Integration

The reporting capability is packaged as a reusable Cline skill at `.cline/skills/mes-reporting/SKILL.md`. All agents and sub-agents MUST use this skill for MES/MOM report orchestration rather than duplicating report-building rules in prompts. The skill provides:

1. Request interpretation with typed entity/filter classification
2. Source/role routing with explicit INDEXED_SAP_ES isolation and fixed-purpose LIVE_S4 opt-in
3. Deterministic tool invocation sequence via `plan_report_chain` + `assemble_report_result`
4. Evidence gates and completeness/reconciliation invariants
5. Standardized output template for all reports

The skill is discoverable by the installed Cline runtime via `local-cline__skill_list` with workspace scope, and is registered in `skills-lock.json`. The MES MCP skill (`.cline/skills/mes-mcp/SKILL.md`) routes to it under "Skill routing".


## M1 Agent Contract Registry

The file src/mes_mcp/reports/agents.py contains the declarative logical-agent
registry. It records stable agent IDs, supported intents, allowed source
profiles, allowed tool patterns, required output fields and bounded execution
and page budgets. validate_agent_tool_access() fails closed for unknown agents,
mismatched source/tool pairs. LIVE_S4 is denied by default and permitted only for the coordinator, the exact `sap_order_component_requirements` tool and an explicitly opted-in exact SO report; UNCLASSIFIED remains denied.

This is an implemented code-level registry, not proof that each logical role
is independently deployed or runtime-dispatched. Runtime agent registration,
dispatch and integration tests remain a separate M1 gate.


## Evidence-grade reconciliation rules

Reconciliation is emitted only when an adapter supplies explicit same-scope
comparison evidence. Raw rows by themselves do not prove aggregate/detail
equality, barcode preservation, PCS allocation to boxes/pallets, or event/unit
reconciliation. Barcode checks compare source_value and reported_value verbatim;
whitespace, punctuation and leading zeros are significant. Missing paired
evidence means no reconciliation result is emitted, not PASS.

The report planner validates every planned tool/source pair against the
mes_orchestrator AgentContract before returning a ChainPlan. Failed and blocked
steps cannot be promoted to VERIFIED merely because partial result rows exist.


## Serialization and request validation

ReportResult.as_dict() serializes the complete request scope, source evidence,
provenance chain, reconciliation checks, contradictions and unresolved status.
Each SourceResult keeps retrieved row_count separate from the source-reported
total and preserves Elasticsearch total relation (eq/gte) when supplied.
Source observation time and indexed/source snapshot time are independent;
missing timestamps remain null.

Filter aliases use exact normalized matches. Unknown names remain raw rather
than being accidentally mapped by substring. Request validation rejects blank
filter values and inverted date windows. Legacy tuple filters remain accepted
for compatibility with existing callers.


## Runtime report dispatch — 2026-11-20

The existing `mes_intelligence_report` MCP tool now supports a structured `report_kind` mode. This preserves the public tool registry while adding a deterministic report path backed by the shared contracts. The runtime sequence is:

1. Interpret the selected report kind and exact filters into `ReportRequest`.
2. Retrieve relevant MES reporting knowledge context (context only; not current evidence).
3. Plan the report chain and validate every source/tool pair against the orchestrator AgentContract.
4. Execute only injected, registered read-only MES MCP handlers. SAP context defaults to `sap_query_mined_data` (indexed Elasticsearch). An explicit per-report opt-in may additionally call the single fixed-purpose `sap_order_component_requirements` handler for exact SO-scoped Production Order/Technical Process reports.
5. Preserve the complete source payload under `ReportResult.metadata.evidence_payloads`, alongside source status, row count, provenance and limitations.
6. Export full JSON plus Markdown and CSV artifacts with `scripts/render_mes_mom_reports.py`.

### Governed report kinds

| Report kind | Required scope | Runtime evidence | Important limitation |
|---|---|---|---|
| `traceability` | SO + Part No | `oracle_mes_so_report`, `oracle_mes_so_timeline` | Identity gates remain separate from timeline event presence |
| `production_order` | SO + Part No | SO report, routing, station remaining, routing WIP, quality/WIP/material, indexed SAP ES; optional `sap_order_component_requirements` live RESB reader | Live S/4 disabled by default; exact order only, max 200 RESB rows; Material Readiness remains UNVERIFIED without all supply gates |
| `production_health` | MES report date | Daily 06:00→06:00 production report; optional line state/timeline | FPY is not inferred without validated population and denominator |
| `efficiency_oee` | Line ID or Line Control order ID | Line output and optional line state | OEE remains null until availability, performance and quality are independently validated |
| `technical_process` | SO + Part No | Routing, production evidence, ICT failures, quality/WIP/material; optional fixed-purpose live RESB reader | BLOB sampler is a placeholder; root cause is hypotheses-only; live S/4 requires explicit opt-in |
| `continuous_improvement` | Part No + station | Bounded latest order population and per-SO station FPY | No cross-SO pooling; trend eligibility does not promote a rule |

### Status semantics

`COMPLETE` means the requested report scope is evidence-complete. It is not a production release decision. `READY_FOR_RELEASE` is reserved for a fully reconciled Material Readiness decision. `SHORTAGE` requires complete evidence that demand exceeds confirmed eligible supply.

### Fail-closed identifier coverage

Customer-barcode reporting currently exposes exact-scope ICT failure evidence only; it does not claim complete genealogy or packing traceability. Internal barcode, box and pallet exact-key report scopes are BLOCKED until verified query adapters exist. The current RESULT_DATA BLOB sampler is explicitly excluded because it returns placeholder fields.

### Full evidence retention

The runtime report result includes each executed step's full payload under `metadata.evidence_payloads`. This is required for complete serial/barcode outputs and auditability; `SourceResult` remains a concise provenance/status summary. The report exporter preserves raw JSON and produces full-grain CSV where applicable.
