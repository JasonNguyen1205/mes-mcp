> **Runtime correction — 2026-12-08:** The October 22 query-tool checkpoint below is historical. Current bridge exposure and tool-name distinction are recorded in docs/operations/PROJECT_POLICY_RUNTIME_SYNC_2026-12-08.md.

# MES Intelligence Roadmap

## North Star

Build MES Intelligence, not merely MES MCP.

MES MCP is the unified evidence/data access application. Its MES and SAP domain tool groups provide distinct source semantics without creating separate MCP server boundaries. MES Intelligence is the product layer that understands MES semantics, builds an evidence graph, reasons over verified evidence, exposes provenance and uncertainty, and continuously learns missing MES knowledge.

## Target Architecture

User/Agent
→ MES Intelligence
→ Intent + MES Knowledge + Evidence Engine + Reasoning + Confidence/Contradiction
→ Unified MES MCP (MES domain tools + SAP domain tools) / Line Control
→ MES Oracle / SAP S4 via DB link / Line Control APIs
→ Production reality

## Delivery Phases

### P0 — Foundation / Evidence Contract
- Stabilize Python environment and test execution.
- Define canonical evidence/domain contracts.
- Preserve current semantic tools and evidence-gating rules.
- Establish validation and regression gates.

Acceptance:
- Full MES test suite runs in project venv.
- Compile/lint/type checks pass where configured.
- Evidence contracts are explicit and tested.
- Existing semantic behavior remains intact.

### P0 — Evidence Engine
- Introduce domain models for ProductionOrder, ProductionIdentity, RoutingEvidence, GenealogyEvidence, UnitEvidence, StationEvidence, FinishedEvidence, MaterialEvidence, EvidenceMatrix, ProductionStatus.
- Centralize evidence normalization/provenance.
- Keep source-specific Oracle queries in connectors/tools.

Acceptance:
- Semantic tools return normalized evidence.
- Every SO report has an Evidence Matrix and provenance.
- No PART_NO-only production conclusion.

### P0 — Genealogy / Unit Graph
- Expand SO → child SO → Unit Serial → material/station relationships.
- Prevent fan-out and duplicate evidence.
- Distinguish direct-order and genealogy-derived evidence.

Acceptance:
- Multi-hop genealogy can be resolved without inventing relationships.
- Unit-level station/test evidence can be attached to the correct SO.

### P0 — Line Control Intelligence
- Map Line Control API semantics to Oracle/MES evidence.
- Implement native line state, event, timeline, order-line, output, layout and material-fulfillment capabilities.
- Keep physical layout distinct from routing.

Acceptance:
- Given SO/line/operation, system can explain current state, events, timeline and output with provenance.

### P0 — Production Timeline Engine
- Build a unified SO timeline from routing, genealogy, unit/station events, tests, rework, line control and finished/packing evidence.
- Preserve source/provenance and uncertainty per event.

Acceptance:
SO → Routing → Genealogy → Units → Operations → Station timeline → Tests → Rework → FPY → WIP → Materials → Finished/Packing.

### P1 — Quality / WIP / Material Intelligence
- Normalize FPY evidence.
- Separate routing WIP, station WIP, serial location and material readiness.
- Explain blockers and discrepancies.

### P1 — Learning Cycle
- Detect weak/unknown semantics.
- Investigate Oracle/API/repository evidence.
- Validate new knowledge.
- Produce controlled RAG/domain artifacts.
- Link learned knowledge to semantic capabilities.

### P1/P2 — MES Intelligence Agent
- Planner → knowledge retrieval → semantic evidence tools → evidence graph → reasoning → contradiction/confidence → report.
- LLM reasons over evidence; it does not define production truth.

## v1.0 Acceptance Test

A user can ask for analysis of an SO, Part No, Serial or Line in natural language. MES Intelligence identifies the MES entities, retrieves verified evidence through MES/SAP/Line Control, builds a production graph/timeline, reasons over it, reports uncertainty, and returns a provenance-backed MES Intelligence Report.

## Backlog — MR-001: Close Material Readiness evidence gates for target production demand

- **Priority:** P1 — Must have before any READY/SHORTAGE verdict or canonical knowledge promotion.
- **Status:** In progress; production Material Readiness remains **UNVERIFIED**.
- **Objective:** Produce one provenance-backed, independently reviewable Material Readiness evidence matrix for the existing target scope, closing or explicitly documenting the outstanding receipt, QM, lifecycle, allocation, and need-date gates without repeating the stalled aggregate supply pipeline.
- **Scope (single task):**
  1. Reconcile the 14 captured receipt document/year/item keys against the appropriate valuated GR-blocked-stock representation and the complete scoped receipt/reversal lifecycle; do not infer blocked stock from zero MCHB buckets or double-count MDOC/MDOC_CP representations.
  2. Resolve current-receipt QM applicability, inspection-lot/usage-decision evidence, and resulting stock-posting semantics; treat zero-row QALS/QAMB results as scope-limited evidence, not proof that inspection is unnecessary.
  3. Validate representative receipt/reversal cases and preserve exact document/item keys.
  4. Reconcile eligible external and in-house supply against production-order component demand, including verified allocation/pegging, compatible UOM, BOM/production-version effectivity, confirmed output, and supply available by the need date.
  5. Record source, query scope, pagination/completeness, quantity semantics, contradictions, and unresolved gates in a checkpointed evidence matrix.
- **Execution constraints:** Inspect existing evidence first; use only the authenticated unified MES MCP read-only query path and previously approved query scopes; verify columns before joining; use bounded deterministic pagination/checkpoints; do not repeat stalled aggregate queries; do not use direct database clients or substitute query wrappers. Preserve dirty work and secrets. No production writes, configuration/secret changes, service restarts, deployment, commit, or push as part of this task.
- **Acceptance criteria:**
  - All 14 target receipt keys are accounted for, with receipt/reversal/stock reconciliation either supported by evidence or explicitly marked unresolved.
  - QM applicability and release are classified only from verified local semantics and source evidence.
  - Supply is counted only when source, eligibility, quantity/UOM, allocation, and need-date conditions are evidenced; in-house supply requires confirmed output, not merely a candidate order.
  - Every data pull reports exact scope and completeness; query errors, timeouts, and incomplete pages are never interpreted as zero business rows.
  - Regression tests and `git diff --check` pass for any implementation changes; existing worktree changes remain preserved.
  - Final verdict remains **UNVERIFIED** unless every required gate is closed; canonical knowledge promotion stays on hold until representative cases and exceptions pass review.
- **Planning note:** Execute as one tracked backlog item with small, checkpointed subtasks during implementation; do not split it into parallel live-query workers.
- **2026-10-22 checkpoint:** EKPO keyset pagination is implemented. Offline tests: 76 passed; full suite: 304 passed; compileall and `git diff --check` passed. MATDOC reconciliation is blocked because `oracle_mes_read_only_query` is not exposed in the authenticated Local Cline tool catalog. No alternate query path was used; MR remains **UNVERIFIED**.
