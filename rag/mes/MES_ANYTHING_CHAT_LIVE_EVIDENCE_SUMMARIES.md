# MES Anything Chat Proxy — Live Evidence Summary Contract

Status: verified implementation note, 2026-10-15. This document records the chat proxy behavior and the regression evidence from the latest Material Readiness end-to-end check. It is not a live production-data snapshot.

## Implementation contract

- `chatbot-app/server.py` derives human-readable tool summaries from the raw MCP result payloads. It must not attempt to count demand/procurement rows or calculate UOM summaries from the compacted public evidence object because compaction removes nested detail.
- The public `live_evidence` payload remains compact. Raw MCP result payloads are used internally to generate summaries and are not substituted for the compact public evidence structure.
- `_prepare_live_evidence` pairs each result with its summary in original order. Duplicate tool names are valid and must not overwrite one another.
- `_usable_live_result` recognizes nested `component_demand`, `candidate_procurement`, and staging-readiness payloads, including nested component summaries. A nullable `error` field (`error: null`) does not itself mean the tool call failed.
- Readiness summaries use nested payload fields when available and retain part-number fallbacks from the top-level data, nested header/partial match, and material number. Counts of materials searched are distinct from procurement candidate rows returned.
- Public answers must continue to be sanitized before display. When the evidence set is incomplete, the response must explicitly retain a partial/unverified state rather than infer readiness from a successful tool call or a healthy endpoint.

## Latest regression verification

Run date: 2026-10-15 (Asia/Ho_Chi_Minh).

- Command: `python3 -m pytest -q test_chat_proxy_e2e.py`
- Result: 90 passed.
- `python3 -m py_compile server.py test_chat_proxy_e2e.py`: passed.
- Chrome headless end-to-end check against the chat proxy: response completed, stream endpoint returned HTTP 200, no browser JavaScript errors, and Send returned to enabled state.
- Chat proxy health and root routes returned HTTP 200. Health reported AnythingLLM connected, MES MCP available, and SAP link available.

## Material Readiness E2E example — historical verification only

Scope: SO `1023944`, part `20003377`, plant `6730`. These values describe the cited test run only and must not be reused as current state without a new authorized live query.

- Component-demand evidence: 47 rows.
- Procurement candidate evidence: 13 rows; 29 materials searched.
- Overall readiness: `UNVERIFIED`.
- MES line staging: `NOT_READY`; 3 ready, 24 in progress, 2 with no evidence.
- Quantity gaps by UOM: `ST` 13,676; `ST3` 11; `G` 4,800. The test output explicitly showed zero received for ST3 and G.
- Procurement allocation: `NOT_PROVEN_TO_PRODUCTION_ORDER`.
- Evidence completeness: `LIVE VERIFICATION PARTIAL`, because the timeline returned 100 rows from 200 fetched and the `DATA_REWORK` source reported a query error.

The sample is evidence that the response renderer preserves nested evidence and communicates limitations; it is not evidence that the order is currently ready or that all required sources succeeded.

## Safety and change boundaries

- Current operational claims still require a new live read-only MES MCP query and source/scope attribution.
- Do not use static RAG content, cached responses, or this historical example to assert present production state.
- Do not write production data, alter schemas or materialized views, refresh production views, or bypass the approved MES MCP route.
- Preserve the mandatory terminology rule: use only `previous ERP` for historical ERP references in public knowledge and output.
- Preserve the workspace's existing uncommitted files. The MES Anything workspace root is not a Git repository; do not initialize Git or claim Git status/diff verification.

## Files and responsibilities

- `chatbot-app/server.py`: raw-versus-compacted evidence handling, result usability checks, and summary rendering.
- `chatbot-app/test_chat_proxy_e2e.py`: regression coverage for nested MCP payloads, evidence gating, and public output.
- `chatbot-app/IMPLEMENTATION_PLAN.md`: implementation and verification history.
- `.cline/task/current.md`: append-only task history for the current work.
- `scripts/knowledge-sync/sync.py`: controlled synchronization of consolidated MES/SAP knowledge into the AnythingLLM workspace; use the configured sync workflow and verify the resulting workspace documents/retrieval.
