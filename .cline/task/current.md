# Active Task Authority — MES MCP Release Stabilization (2026-10-17)

This task supersedes the completed Cycle 8 "Next Action" below; preserve the Cycle 8 record as history.

## User-authorized scope
- Stabilize and release the current dirty MES MCP worktree; fix demonstrated SQL Builder/guardrail regressions only as needed.
- Preserve all existing changes and secrets. No reset, clean, stash, checkout, revert, rebase, or broad refactor.
- Verify source/tool registration, run focused and full tests, review the diff, and check for accidental secret exposure.
- User explicitly authorizes commit and push of the validated MES MCP changes, updating the running unified MES MCP, and restarting services only where required after verification.
- No live production SQL is needed for this release task. No production writes, MV refreshes, secret changes, or unrelated deployments.
- SAP tools remain integrated in the unified MES MCP; do not restore a separate SAP MCP.
- Never query/use IFS-named objects, TRACE.COMPONENT_USED for Material Readiness, material-issue/staging/MI sources for the current readiness scope, or OEE-sourced RELEASE_NO/SEQUENCE_NO.
- Keep errors, empty responses, and inaccessible evidence appropriately UNVERIFIED. Do not claim RAG/AnythingLLM sync without a verified mechanism.

## Release gate
1. Repair demonstrated tests and validate source changes.
2. Review exact staged diff; exclude secrets and generated artifacts.
3. Commit/push only after tests pass and scope is reviewed.
4. Restart the unified MES MCP only if required to load code; verify process health and MCP tool registration after restart.
5. Preserve unrelated dirty work and report anything intentionally left uncommitted.

---

# Current Task: Material Readiness Knowledge-Discovery Cycle 2026-10-15

## Status
- [x] Phase 1 — Concurrency & State Inventory (checked previous checkpoint)
- [x] Phase 2a — Schema verification for V_PRODUCTION_PLAN, LINE_LAST_STATE, FINISHED_GOOD_PS
- [x] Phase 2b — Live queries via oracle_mes_read_only_query (verified tool calls)
- [x] Phase 2c — Bounded scoped queries on Cases A/B/C + holdout
- [x] Phase 2d — Component requirements for Case A
- [x] Phase 3a — Evidence synthesis (Cycle 8 report written with Admin Rule compliance)
- [ ] Phase 3b — RAG/memory/AnythingLLM sync (**BLOCKED**: no sync mechanism exists; invariant documented in AGENTS.md)
- [x] Phase 4 — Compliance verification (prohibited source removal, false causality correction)

## Cycle 8 Completion Summary

### Changes Made to Synthesis Document (`outputs/mes-learning/material-readiness-cycle8-synthesis-2026-10-15.md`)
1. **IFS table exclusion:** Finding 7 replaced — removed `IFS_SHOP_MATERIAL_ALLOC` table name; added Admin Rule 99-ifs-exclusion compliance notice for SAP component evidence
2. **QTY_ISSUED → UNVERIFIED:** All three cases updated in coverage matrix and per-case sections
3. **LINECONTROL causality qualified:** "Strictly Confirmed" → "Observed Pattern" with evidence qualifier; no independent causal verification
4. **Station remaining semantics clarified:** Empty procedure output = routing-dependent limitation, not production status signal
5. **SAP Components source note added** to Evidence Sources table

### Coverage Corrections Documented (`material-readiness-coverage-20261015T043000-corrections.md`)
- PART_NO mapping corrections (Case A: 20007347→20000712, Holdout C: 20007381→20000712)
- Packing units addition (9575 for Holdout C)
- **Unresolved:** Coverage JSON unchanged — each field requires independent live verification before safe application

### Compliance Verification
- `IFS_SHOP_MATERIAL_ALLOC` in synthesis: **0 matches** ✅
- `QTY_ISSUED=0` in synthesis: **0 matches** ✅
- Admin Rule 99-ifs-exclusion fully enforced ✅

## Known Issues / Blockers
1. **RAG ↔ Cline memory sync:** No synchronization mechanism exists (documented invariant per AGENTS.md). RAG retrieval is lexical only; no vector DB integration.
2. **AnythingLLM sync:** Not verified — no integration path identified in current architecture.
3. **Coverage JSON updates:** Pending independent live verification before safe application.

## Next Action
- Close Cycle 8 as complete (all synthesis and compliance work done)
- Document RAG/memory/AnythingLLM sync blockers for future implementation
