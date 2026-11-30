# MES/MOM Process Learning and Reporting Enablement

**Date:** 2026-11-16  
**Workspace:** `/home/jason_nguyen/mes-mcp`  
**Execution mode:** DIRECT_RDC  
**Learning state:** `draft` for the process catalogue and six report contracts; administrator-confirmed rules remain the authoritative approved source.

## 1. Scope and authority

This cycle consolidated MES/MOM process knowledge, mapped six report contracts to the existing unified MES MCP tool registry, improved offline regression coverage, updated agent entry points, and verified the MES MCP lexical RAG retrieval path.

Authority order:
1. `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md` and the matching administrator memory are the confirmed local business semantics.
2. `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` is authoritative for production-level, SAP operation, MES routing and actual execution separation.
3. The process catalogue and report contracts in this learning directory are candidate/design artifacts, not approved canonical business rules.
4. Registered code descriptors prove code registration only. They do not prove live production rows, semantics, coverage or runtime activation.

Candidate learning artifacts are intentionally kept under `docs/learning/`, outside canonical `rag/mes/`, until independent validation and approval. The RAG index contains pointers only.

## 2. Process catalogue

Created `MES_MOM_PROCESS_CATALOGUE_2026-11-16.md` (139 lines). It consolidates:
- production-level classification and the five separate evidence dimensions;
- unit genealogy, panel-vs-unit identity, customer barcode and HU levels;
- rework order classification after identifier normalization;
- routing/planning versus actual station execution;
- material readiness source boundaries and UOM/grain constraints;
- process evidence flow, verified-vs-candidate distinctions and governance.

It is explicitly marked CANDIDATE. No live production query was run to promote its plant-specific candidate mappings.

## 3. Six report contracts and code mapping

Created `MES_MOM_REPORT_CONTRACTS_2026-11-16.md` (308 lines). The six contracts are:
1. Traceability
2. Production Order
3. Production Health
4. Efficiency / OEE
5. Technical / Process Analysis
6. Continuous Improvement

A direct code audit built the actual descriptors from:
- `build_oracle_mes_bundle()`: 39 descriptors;
- `build_sap_bundle()`: 47 descriptors;
- `build_traceability_bundle()`: 1 descriptor.

Total: 87 registered descriptors across these three bundles. The six contracts reference 22 distinct tool names; all 22 matched actual descriptors. This validates code mapping, not live-data capability or production correctness.

### Findings and corrections

- `preview_traceability` is a registered legacy stub. Its implementation returns a fixed `unconfigured` station and epoch timestamp; it MUST NOT be treated as production traceability evidence.
- `oracle_mes_so_station_throughput` was documented by its descriptor as if it still returned credited quantities through a legacy procedure. The actual handler in `src/mes_mcp/connectors/oracle_mes.py` intentionally returns `UNVERIFIED_SOURCE_EXCLUDED` without a live query because the prior planning source is excluded and the replacement order bridge is not verified. The descriptor was corrected to match the handler.
- `oracle_mes_line_output` provides PPH observations; it does not by itself provide downtime or availability.
- Therefore OEE is not currently an executable verified report: availability, performance and quality denominators must all be independently verified at aligned line/station/order/time grain. OEE must remain null/UNVERIFIED otherwise.
- The report evidence gate `_validate_mes_report_evidence` checks that supplied source references exist. It does not prove the cited source semantically supports the claim; human/agent semantic review remains required.
- The contracts are DRAFT/CODE-MAPPED. Historical two-order checks inside the source document are dated snapshots, not current proof or generalized trend evidence.

## 4. Production-connected offline regression coverage

Replaced the former 400-line synthetic-only test suite with tests importing actual production modules:
- registered descriptor names vs the six contract mappings;
- fixed placeholder behavior of the traceability stub;
- station-throughput handler's explicit unverified result without a live query;
- report evidence gate pass/block behavior;
- production SAP AUFNR normalizer edge cases;
- MES MCP lexical RAG retrieval of the updated RAG index pointers.

Results from this cycle:
- `tests/test_mom_process_learning_enablement.py`: 17 passed.
- Full repository suite `uv run pytest -q`: 877 passed, 2 skipped in 48.54s.
- `tests/test_order_identity_routing_transfer_corrections.py tests/test_material_readiness_mes_execution_policy.py`: 34 passed, 1 skipped.
- `python -m compileall`: passed.
- `git diff --check`: passed.
- Ruff unavailable in the project environment (`No module named ruff`); lint remains not run.

These tests are offline code/contract tests. They do not establish Oracle SQL correctness, live production state, actual MES MCP server reload, AnythingLLM ingestion, Qdrant indexing or downstream runtime retrieval.

## 5. Agent and index pointers

Updated:
- `AGENTS.md` (Codex/ChatGPT project entry point);
- `.clinerules/01-rdc-first-execution.md` and `.cline/skills/mes-mcp/SKILL.md`;
- `.cline/skills/sap/SKILL.md`;
- `.github/copilot-instructions.md`;
- `.github/agents/mes.agent.md`;
- `rag/mes/RAG_INDEX.md`;
- `rag/mes-anything/README.md`;
- `docs/learning/README.md`.

RAG indexes point to the candidate learning artifacts without importing/promoting them into canonical RAG. The actual canonical administrator-confirmed rules remain separately indexed.

## 6. Safety and non-actions

- No live SQL or production-row query was executed.
- No production data was written or changed.
- No Material Readiness mining was started/resumed.
- No operator hold was changed.
- No service was restarted/reconfigured.
- No credentials/secrets, allowlists or production view definitions were changed.
- No deployment, commit or push was performed.
- Pre-existing dirty/untracked/deleted work was preserved.

## 7. Next evidence gate

Before promoting either learning artifact:
1. Validate process semantics across at least three independent live cases plus a counterexample/holdout where feasible, through approved read-only MCP paths.
2. Verify order identity, genealogy, routing, station execution and packing at their correct grains; do not infer from a part-only match.
3. Validate each report's source scope, completeness, timestamps, denominators and failure/empty-result semantics.
4. Keep OEE blocked until availability, performance and quality inputs are all verified.
5. Obtain human approval, then promote the approved version and perform consumer-specific ingestion plus exact-source retrieval verification.

Until then, process catalogue and report contracts remain CANDIDATE / DRAFT.
