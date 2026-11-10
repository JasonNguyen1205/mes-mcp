# MES Anything → MES MCP knowledge import

This directory holds curated, human-readable knowledge artifacts imported from `/home/jason_nguyen/mes-anything`. The source workspace is not a Git repository. Source files were copied without overwriting existing MES MCP files.

## Contents
- ../mes/MES_SAP_ORDER_IDENTITY_ROUTING_GENEALOGY_RULES_2026-10-19.md — user-confirmed order identity, routing separation, genealogy priority and material-transfer contracts; implementation and live-verification state are labeled explicitly.

- `ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md` — current user-confirmed Admin Rule; authoritative for order identity and production-order date milestones.
- `MES_INTELLIGENCE.md` — promoted MES consolidated knowledge generated 2026-10-15.
- `MES_SAP_INTEGRATION.md` — promoted MES/SAP integration knowledge generated 2026-10-15.
- `SAP_INTELLIGENCE.md` — promoted SAP consolidated knowledge generated 2026-10-15.
- `MATERIAL_READINESS_RULES.md` — Material Readiness learning rules from mes-anything.
- `MR_CROSS_TOOL_LEARNINGS_2026-10-29.md` — dated SO 1029568 mining, phantom-BOM/RESB discrepancy, bounded MATDOC evidence, and ES verification gap; operational verdict remains UNVERIFIED.
- `MES_RESULT_DATA_BLOB_LEARNING_20261009.md` — historical engineering sample of station `RESULT_DATA` payloads. Its sample frequencies are not site-wide defect rates or current production status.
- `SD_PP_MM_RAG_AGENTS_AND_TOOLS.md` — supplementary, source-labeled SAP SD–PP–MM RAG/agent/tool architecture extracted from the user-provided four-page PDF on 2026-10-18; proposed tools and example data are not claimed as live or deployed.

## Precedence and safe use

1. Current MES MCP Admin Rules and the Admin Rule above take precedence over older imported conclusions. In particular, older bridge-required SO/AUFNR guidance is superseded.
2. Imported consolidated documents are preserved as source knowledge with provenance; they are not proof of current live system state. Revalidate live claims through the approved authenticated unified MES MCP `oracle_mes_read_only_query` path.
3. Keep verified facts, hypotheses, historical samples, and unresolved questions distinct. Never promote a candidate mapping or a single learning sample into a canonical rule without validation.
4. Keep existing readiness exclusions and evidence gates in force. Identity does not establish component demand, plant/allocation, stock, GR/reversals, QM usage decision, UOM, or need-date coverage.
5. **AnythingLLM vector status (2026-10-18):** the current Admin Rule is attached to workspace `mes-anything` and indexed in Qdrant collection `mes-anything` as 3 points with 1024-dimensional vectors. Direct Ollama-embedding + Qdrant retrieval returned the Admin Rule for both identity/bridge and production-date queries. The Admin Rule was indexed in the verified run. The supplementary PDF-derived document and other consolidated/learning documents are being tracked as a separate ingestion scope and must not be considered indexed until individual workspace/vector verification succeeds.
6. The AnythingLLM workspace chat endpoint was not verified end-to-end: the workspace is configured with `chatProvider=litellm`, while the runtime environment selects `generic-openai` and has no `LITELLM_BASE_PATH`; API chat mode returned HTTP 500. This does not invalidate the independently verified Qdrant vector retrieval, but the LLM answer path remains unresolved.
