# Current Task: Material Readiness Knowledge-Discovery Cycle 11

## Status
- [x] Phase 1 — Schema verification (TRACE.MV_MATERIAL_ISSUE_SMT, LINECONTROL.LINE_LAST_STATE, FINISHED_GOOD_PS)
- [x] Phase 2a — Live queries for G1 (SMT_ISSUED_NO_WIP generalization): 7 cases confirmed
- [x] Phase 2b — Live queries for G2 (Packing-without-Routing survey): 3 cases + new variant discovered
- [x] Phase 2c — Live queries for G3 (Routing-LineControl divergence): quantified 1/11
- [x] Phase 2d — Live queries for G4 (MV_MATERIAL_ISSUE general gap): CONFIRMED GAP
- [x] Phase 3a — Evidence synthesis (Cycle 11 report written)
- [x] Phase 3b — RAG/memory sync completed
- [x] Phase 4 — Compliance verification (Admin Rules enforced throughout)

## Cycle 11 Completion Summary

### Knowledge Gaps Addressed
| Gap | Result | Rule ID |
|-----|--------|---------|
| G1: SMT_ISSUED_NO_WIP generalization | 7 cases (up from 2) | Rule 11.1 (HIGH confidence) |
| G2: Packing-without-Routing population | 3 cases + new variant | Rule 11.2 (CANDIDATE) |
| G3: Routing-LineControl divergence | 1/11 active orders diverge | Rule 11.3 (MEDIUM) |
| G4: MV_MATERIAL_ISSUE general gap | CONFIRMED GAP: 0 rows | Rule 11.5 (HIGH) |

### New Rules Established (Cycle 11)
- **Rule 11.1:** SMT_ISSUED_NO_WIP robust across 7 independent orders — upgrade to HIGH confidence
- **Rule 11.2:** PACKED_W_GENERAL_ISSUE_NO_ROUTING — distinct pattern variant (single case, needs ≥2 more)
- **Rule 11.3:** Routing-Presence Divergence Indicator — 1/11 LINECONTROL-active orders lack VPP routing
- **Rule 11.4:** resolve_so_routing inconsistency — tool returns empty for ORDER_NOs found in VPP
- **Rule 11.5:** MV_MATERIAL_ISSUE general gap confirmed — all material-issue evidence requires SMT scope

### Sync Status
- ✅ RAG: `rag/sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md` — Cycle 11 appended (240 lines)
- ✅ Cline workspace memory: manifest hash f1ac20c8 updated with Cycle 11 notes
- ⚠️ AnythingLLM MES Anything: no integration confirmed (persistent blocker across all cycles)

### Blockers Carried Forward
| Blocker | Impact | Status |
|---------|--------|--------|
| SAP SR3@S4 DB link DOWN | No AMBIGUOUS_ORDER_MAPPING or procurement evidence | ACTIVE |
| GROUP BY on large views timeout | Scope limited to per-order binds | PARTIAL (workaround effective) |
| MV_MATERIAL_ISSUE general gap | Non-SMT material-issue evidence unavailable for readiness calculations | VERIFIED GAP |

### Next Steps
1. Add ≥2 more cases for PACKED_W_GENERAL_ISSUE_NO_ROUTING before rule promotion
2. Restore SAP SR3@S4 connectivity for procurement/AMBIGUOUS_ORDER_MAPPING investigation
3. Broad test of resolve_so_routing across 20+ ORDER_NOs to confirm inconsistency scope
4. Investigate MV_MATERIAL_ISSUE gap root cause (view definition or data loading)

## Admin Rules Compliance
- ✅ No IFS-named tables queried
- ✅ OEE RELEASE_NO/SEQUENCE_NO excluded
- ✅ Production data read-only via oracle_mes_read_only_query only
- ✅ All queries bounded (binds, timeouts, ROWNUM/FETCH FIRST)
- ✅ No GROUP BY on views >9K rows (tool limitation documented)
- ✅ Empty query results labeled UNVERIFIED per scope
- ✅ Dirty worktrees preserved
- ✅ No production writes, DDL, MV refresh, secrets/config changes

*Cycle 11 complete. All synthesis and compliance work done.*

## Release Stabilization Addendum — 2026-10-17
- SQL Builder defects corrected: scalar binds, verified filter/order columns, deterministic ordering, source scope/evidence forwarding, IFS hard rejection, and current SAPSR3 allowlist-gap policy.
- Material Readiness implementation now uses SAP production-order demand and candidate procurement only; material-issue, staging, fulfillment and MI sources are excluded from this readiness path. Older issue/staging findings remain historical audit context only.
- Guardrails enforce the same source-family exclusions when `scope=MATERIAL_READINESS`.
- Validation: full repository suite 192 passed; focused SAP/SQL-builder/read-only/smoke suite 77 passed; `compileall` and `git diff --check` passed.
- Commit `6c8d1d2` pushed to `origin/main`; earlier local commit `c87b7d1` was pushed with it. `scripts/material_readiness_random_so_job.py` remains uncommitted and unexecuted because it launches the MCP via local stdio rather than the approved authenticated Local Cline workflow.
- Remaining: restart and verify only `mes-mcp-http.service` if the current service requires the new code; do not restart Local Cline MCP or claim AnythingLLM/vector sync without evidence.
