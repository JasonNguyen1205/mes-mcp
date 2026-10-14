# MES Intelligence Implementation Plan

## Execution Rules

1. Work against /home/jason_nguyen/mes-mcp on main without discarding existing user changes.
2. No destructive reset/checkout/clean operations.
3. Do not invent MES semantics when evidence is absent.
4. Planning/routing does not prove execution.
5. PART_NO alone does not prove production.
6. Zero rows means not found in that source, not proof of absence.
7. Every intelligence conclusion must retain evidence provenance.
8. Live production Oracle access is read-only during intelligence work.
9. Each phase must finish with tests/compile and a short implementation record.

## Phase 0 — Stabilize Foundation
Tasks:
- Add pytest to the project development/test dependency path without changing runtime dependencies unnecessarily.
- Ensure .venv can run the complete test suite.
- Run compileall and full pytest.
- Inspect current semantic tests and preserve existing behavior.
- Add a validation script/command that can be reused by later phases.
- Record baseline and unresolved blockers.

Exit criteria:
- .venv pytest works.
- Full test suite passes, or every failure is explicitly classified as pre-existing/environmental.
- compileall passes.
- No legacy Industrial MCP/FCoder architecture is reintroduced.

## Phase 1 — Evidence Engine
Tasks:
- Inspect current oracle_mes models/tools and existing RAG contracts.
- Introduce a small domain package under src/mes_mcp/domain or equivalent existing architecture location.
- Define typed evidence contracts and provenance.
- Add EvidenceMatrix and production status semantics.
- Refactor semantic tools incrementally to emit normalized evidence while retaining backward-compatible tool responses where practical.
- Add focused unit tests.

Exit criteria:
- Evidence contracts are typed and tested.
- SO report can construct a normalized EvidenceMatrix.
- Direct vs genealogy-derived evidence remains distinguishable.

## Phase 2 — Genealogy / Unit Graph
Tasks:
- Inventory existing LINK_ORDER_* and Unit Serial relationships.
- Extend resolver from direct LINK_ORDER_PCB to verified multi-hop graph traversal.
- Add cycle/fan-out protection.
- Attach station/test evidence at Unit level before rolling up to SO.
- Add graph-focused tests using mocked evidence.

Exit criteria:
- Multi-hop genealogy is deterministic and provenance-backed.
- No unsupported relationship is inferred.

## Phase 3 — Line Control Intelligence
Tasks:
- Map Line Control client/API semantics to current MES Oracle sources.
- Identify authoritative tables/views/procedures for line identity, state, events, timeline, output/FPY/PPH, order context and material fulfillment.
- Implement native semantic tools.
- Add source/provenance metadata.
- Keep physical layout separate from routing.

Exit criteria:
- SO/line queries can return state/events/timeline/output with evidence.
- Unknown API semantics remain explicitly marked unknown.

## Phase 4 — Timeline
Tasks:
- Implement oracle_mes_so_timeline.
- Merge routing, genealogy, unit/station, tests, rework, line control and finished/packing events.
- Normalize event time and source.
- Detect overlaps/gaps without inventing missing events.

Exit criteria:
- End-to-end SO timeline is queryable and provenance-backed.

## Phase 5 — Quality / WIP / Material
Tasks:
- Implement evidence-backed FPY calculation.
- Model WIP dimensions separately.
- Integrate material fulfillment and blocker semantics.
- Add discrepancy detection.

Exit criteria:
- Reports explain why an SO is running, WIP, blocked, reworked or complete, with evidence.

## Phase 6 — Learning Cycle
Tasks:
- Turn current learning scaffold into an executable candidate/question workflow.
- Store candidate, source evidence, validation state and resulting artifact.
- Add promotion rules for RAG/domain knowledge.
- Prevent unvalidated knowledge from becoming authoritative.

Exit criteria:
- A known semantic gap can be investigated and promoted through a controlled learning cycle.

## Phase 7 — MES Intelligence Agent
Tasks:
- Build orchestration around evidence engine rather than raw SQL.
- Add intent/entity extraction, tool planning, evidence graph assembly, contradiction checks and confidence.
- Integrate with current Chat API/LiteLLM/Cline path.

Exit criteria:
- Natural-language MES questions produce evidence-backed intelligence reports.

## Execution Status — 2026-10-05

### Completed
- Phase 0 — Foundation: COMPLETE. Project venv now includes pytest as a dev dependency; full suite passes and compileall passes.
- Phase 1 — Evidence Engine foundation: COMPLETE. Typed evidence contracts and provenance-backed SO report contract added without removing the legacy response fields.
- Phase 2 — Genealogy / Unit Graph foundation: COMPLETE. Bounded multi-hop verified ORDER-level graph over LINK_ORDER_PCB added with depth/node guards. Unit Serial remains explicitly unresolved where live evidence is insufficient.
- Phase 3 — Line Control Intelligence foundation: CORE COMPLETE. Live LINECONTROL dictionary mapping completed; native current-state, events, timeline and output tools added. Layout, material fulfillment API semantics and ORDER_ID canonical mapping remain learning gaps.
- Phase 4 — Production Timeline foundation: CORE COMPLETE. `oracle_mes_so_timeline` now merges order routing, verified genealogy, bounded station/test/rework evidence, Line Control current state and finished/packing evidence with per-event source/evidence type. Timeline remains explicitly bounded and reports source errors/truncation.
- Phase 5 — Quality/WIP/Material foundation: CORE COMPLETE. `oracle_mes_so_quality_wip_material` now combines station-scoped FPY evidence, routing WIP, procedure-based station remaining and material-transfer evidence while explicitly separating their semantics. `oracle_mes_so_material_transfer` exposes transfer evidence independently.
- Phase 6 — Learning Cycle: COMPLETE. Learning runs now enforce evidence-backed validation, explicit approval before promotion, path-safe RAG promotion and separation of runtime artifacts from curated knowledge. First live cycle validated the material-transfer schema contract and promoted it to `rag/mes/MATERIAL_TRANSFER_SCHEMA.md`.

### Current validation
- MES pytest: 87 passed (including the P7 orchestration tests).
- MES compileall: passed.
- `git diff --check`: passed.
- P6 learning-cycle tests cover evidence requirements, validation gates, approval, rejection, path-safe promotion and runtime artifact separation.
- Live Oracle dictionary verification confirmed the P5 material-transfer schema contract; the resulting learning candidate was validated, approved and promoted to `rag/mes/MATERIAL_TRANSFER_SCHEMA.md`.
- Legacy user changes preserved.
- No Industrial MCP/FCoder dependency was reintroduced.
- Live check for SO 1028893 against LINECONTROL.LINE_LAST_STATE returned zero rows; this is reported as not found in that source, not as proof that the SO never ran.
- Live `oracle_mes_so_timeline(1028893, 20003377)` completed successfully; its result contained bounded station/packing evidence and explicit Line Control/genealogy gaps.

### P7 orchestration slice — 2026-10-06
- Added a deterministic MES Intelligence service under `src/mes_mcp/intelligence/` with explicit intent, entity, evidence-plan and result contracts.
- Added one high-level `mes_intelligence_report` MCP tool under the `mes_intelligence` bundle.
- Supported intents: order report/status, find orders by part, routing, genealogy, production timeline, and quality/WIP/material.
- Entity resolution is deterministic and refuses to infer an SO from PART_NO alone.
- The orchestration layer reuses existing read-only MES semantic connectors and returns provenance plus explicit uncertainty.
- Focused P7 tests: 10 passed; compileall and git diff --check passed.
- Evidence Graph + Contradiction Detection slice: IMPLEMENTED. Added typed evidence nodes/edges, deterministic contradiction contracts, required-evidence coverage and confidence classification; missing/zero-row sources are not treated as contradictions. `mes_intelligence_report` now exposes `evidence_graph`, `contradictions`, `coverage`, and `confidence` while retaining existing fields.
- Remaining P7 work: richer serial-level resolution and integration of model-assisted intent understanding without allowing the model to become the production-data authority.

### Next execution
1. Extend P7 with richer serial-level resolution and evidence-graph temporal correlation.
2. Add model-assisted intent understanding only as a planner/normalizer; keep deterministic MES evidence as the authority.
3. Continue learning-cycle investigations for unresolved Line Control ORDER_ID mapping, layout lifecycle and material-fulfillment API semantics; do not promote them without live evidence.

## Immediate Execution Order

Phase 0 → Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5 → Phase 6 → Phase 7.

Do not optimize model size/context or add another MCP server while P0 evidence foundations are incomplete.


## AI Runtime Baseline — Integrated

The MES Intelligence model runtime baseline is now part of the project configuration contract:

- Primary provider: LiteLLM local gateway.
- Gateway: http://127.0.0.1:4000/v1.
- Model alias: agent.
- Backend: Ollama qwen3.6:35b-255k.
- Context: 262144 tokens.
- Max output: 16384 tokens.
- Temperature: 0.1.
- Top-p: 0.9.
- Thinking profile: high at the Cline execution layer.
- Gateway timeout: 600 seconds.
- Direct Ollama is disabled by default in MES MCP so application code does not silently bypass the gateway.

The configuration is implemented through AppSettings -> ModelProviderProfile -> model runtime. See docs/AI_RUNTIME_CONFIGURATION.md for the operational contract and verification evidence.
