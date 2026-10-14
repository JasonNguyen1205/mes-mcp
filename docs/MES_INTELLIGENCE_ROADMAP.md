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
