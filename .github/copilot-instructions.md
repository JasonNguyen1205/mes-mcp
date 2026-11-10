# GitHub Copilot instructions for MES MCP and Material Readiness

## Source-of-truth and execution boundaries
- Treat MES MCP as the approved read-only route for live MES/SAP evidence. For SAP reads use the unified MES MCP oracle_mes_read_only_query path with SELECT/WITH only, verified columns, bound parameters, bounded time/page limits, deterministic ordering and keyset pagination.
- Never use direct Oracle clients, SQL*Plus, SAP GUI/client, DB shells, or alternate SAP query wrappers. Do not write production data, refresh materialized views, change credentials/configuration, deploy, or restart services unless separately authorized.
- Preserve all existing dirty/untracked work. Never reset, clean, stash-overwrite, or discard changes as a shortcut. Review git status before edits; use surgical changes and inspect the final diff.
- Keep live evidence, historical knowledge, hypotheses, query failures, scoped no-match results, and business verdicts distinct. TIMEOUT or NOT_FOUND_IN_SCOPE does not prove global absence.
- RAG and AnythingLLM are knowledge sources, not live production truth. Do not claim live verification unless the authorized tool actually returned usable evidence.

## Material Readiness
- Overall readiness must remain UNVERIFIED whenever any mandatory demand, effective BOM, UOM, eligible stock, GR/reversal, receipt-specific QM/usage decision, allocation, or need-date gate is unresolved. Do not issue READY_FOR_RELEASE or formal SHORTAGE from partial evidence.
- Normalize leading zeroes when comparing MES SO/ORDER_NO with SAP AUFNR, while preserving original keys. TRACE.MV_PP_ORDER is the confirmed source for GSTRP/GLTRP/GSTRS/GLTRS date milestones.
- Never infer procurement source from a material description alone. Verify plant MARC BESKZ and SOBSL plus production-order evidence. A phantom assembly is not a normal standalone output order and should not be sent to PR/PO checks merely because AFPO has no output row.
- For plant 6730, client 500, material 20002517 has SOBSL=50 / DUMPS=X / text “Phantom assembly”. BOM 00007195 is only a single-level candidate until STAS selection, change/effectivity, validity and parent-order BOM versus RESB are reconciled. Avoid double-counting because RESB may contain both the phantom and its child material.
- Material 20002518 is MARC BESKZ=E at plant 6730. Its batch 0000132074 has an EWM quant of 121 ST that reconciles to MATDOC +243 (101) -122 (261); paired 411 -122/+122 rows are quantity-neutral. This does not prove QM release, unrestricted stock, freshness, ownership or allocation.
- EWM identity: use MARA.SCM_MATID_GUID16 RAW16 directly against /SCWM/AQUA.MATID RAW16 and resolve client T000.LOGSYS before TMAPSTLOC. AQUA has warehouse-level grain and no LGORT column; a storage-location argument selects a warehouse mapping, not an exact quant-level LGORT filter.
- Verify every child material independently. Recurse into in-house production orders and their RESB components; route only confirmed externally procured branches to PR/PO evidence. Preserve UOM and never aggregate unlike units.
- Read rag/mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-28.md and rag/sap/SAP_MATERIAL_READINESS.md before continuing this case. Current verdict remains UNVERIFIED.

## Mining and knowledge promotion
- Mining service ingests bounded approved MES MCP source slices into Elasticsearch with source/scope, fingerprint, cursor, timestamps, counts and structured failures.
- Discovery tasks read ES-indexed data; they must not silently bypass ES with live SAP queries when the index is missing or stale. Report ES_UNAVAILABLE, NOT_FOUND_IN_INDEX_SCOPE, STALE, INCOMPLETE, QUERY_ERROR or TIMEOUT as pipeline states, not business verdicts.
- A successful HTTP health check does not prove ingestion. The latest recorded checkpoint showed ES HTTP 200 but no mining* indices and no separate SAP-to-ES miner process; continuous mining is NOT VERIFIED active. Do not claim otherwise or start/restart the service as part of knowledge work.
- Workers propose candidate rules; independently validate with multiple live cases, disconfirming examples and coverage before canonical RAG/AnythingLLM promotion. A single case remains case-specific.
- For AnythingLLM, update reviewed RAG source documents first, then use the repository knowledge-sync workflow and verify upload/embedding status. Do not claim sync completed without a successful manifest/API verification.
