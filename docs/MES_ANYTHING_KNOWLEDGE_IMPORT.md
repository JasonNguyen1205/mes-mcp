# MES Anything knowledge loaded into MES MCP

The curated import lives at [`../rag/mes-anything/README.md`](../rag/mes-anything/README.md). It contains consolidated MES, SAP, MES/SAP integration, Material Readiness rules, station `RESULT_DATA` learning, the current SO/AUFNR Admin Rule, and supplementary SAP SD–PP–MM RAG/agent/tool design extracted from the user-provided PDF.

**Precedence:** current Admin Rules supersede conflicting historical source notes. Imported knowledge is not a live-state snapshot. Current MES/SAP production claims require an authenticated unified MES MCP read-only query.

**Sync status (2026-10-18):** repository files were imported and both MES/SAP RAG indexes updated. The current Admin Rule is indexed in AnythingLLM workspace `mes-anything` / Qdrant collection `mes-anything`: 3 points, 1024 dimensions. Direct semantic vector queries for SO/AUFNR identity and `TRACE.MV_PP_ORDER` date semantics returned the Admin Rule. The Admin Rule is confirmed indexed. Ingestion of the supplementary PDF-derived document and the remaining consolidated/learning documents is a separate pending verification scope; do not infer success from file presence in the repository.

**Chat retest (2026-10-18):** authenticated calls to `/api/v1/workspace/mes-anything/chat` now return HTTP 200 without changing settings or restarting services. The SO/AUFNR identity query returned the Admin Rule as two sources and gave the correct answer. The production-date query returned HTTP 200 but **zero sources** and an incorrect knowledge-gap answer, so date-field retrieval is not reliable end-to-end. Workspace DB still reports `chatProvider=litellm`, while the container environment reports `LLM_PROVIDER=generic-openai` and empty `LITELLM_BASE_PATH`; logs include a LiteLLM missing-base-path/model-list 401 from initialization, although current workspace chat requests do reach the configured LiteLLM inference endpoint. Keep the provider mismatch documented; do not change provider settings without authorization. Hybrid outcome: chat generation and identity retrieval work for one test, but retrieval coverage and provider initialization are not fully healthy.


## MES/MOM process policy update — 2026-11-16

Canonical source: `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`. Shared Cline/project memory: `.cline/memory/mes-mom-admin-confirmed-rules-20261116.md`. This policy is linked from `rag/mes/RAG_INDEX.md` and `rag/mes-anything/README.md` and is mandatory for every logical agent/sub-agent. Local repository and RAG-source updates are complete; AnythingLLM/Qdrant and other external consumer ingestion/retrieval have not yet been verified and must not be claimed as synchronized.
