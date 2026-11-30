# Project Language Migration Audit — 2026-11-30

## Scope

A bounded UTF-8 text scan was run across `mes-mcp`, `mes-anything`, and `local-cline-mcp`, excluding Git internals, virtual environments, Elasticsearch storage, model assets, vector caches, staging mirrors, and chat transcripts. The scan looked for Vietnamese diacritics; it is a triage aid, not a complete natural-language detector.

## Findings

- `mes-mcp`: 27 files contain Vietnamese-character matches in the bounded scan.
- `mes-anything`: 37 files contain Vietnamese-character matches in the bounded scan.
- `local-cline-mcp`: 0 files contain Vietnamese-character matches in the bounded scan.
- Several matches are immutable source-system values, imported source titles, customer/material descriptions, raw evidence, or user-authored conversation history. These are not project-authored prose and must not be silently rewritten.
- The scan does not establish that every remaining file is English; it only identifies a set of non-English candidates for review.

## Priority migration candidates

### Canonical documentation and reports

- `rag/mes/ORDER_1023944_ANALYSIS.md` — a Vietnamese supplementary section should be translated into English while preserving the original N:N genealogy and FPY rules.
- `rag/mes/MATERIAL_DATA_TERMINOLOGY.md` — contains a Vietnamese user-facing label. The new English-only standard supersedes the prior wording requirement; use the English label `Material information loaded into MES` in project-authored prose.
- `outputs/mes/daily_production_2026-10-02.md` — historical report body is authored in Vietnamese and should be translated without changing its source figures or evidence scope.
- `outputs/mes/SO_1023944_report_2026-10-04.md` — translate mixed Vietnamese/English headings and paragraphs without changing metrics or uncertainty labels.
- `outputs/mes/order-1031834-material-readiness-2026-11-09.md` — translate remaining Vietnamese field/status labels; preserve the historical evidence and `UNVERIFIED` conclusion.
- `README.md`, `rag/mes/RAG_INDEX.md`, and `outputs/mes-learning/20261009T-material-readiness-anythingllm-ingestion-log.md` — replace Vietnamese prose/labels with English where it is project-authored.

### Application source and tests

- `src/mes_mcp/connectors/oracle_mes.py` and `tests/test_oracle_mes_report.py` — historical production report title is Vietnamese; migrate together and retain regression coverage.
- `chatbot-app/server.py` — fallback error messages contain Vietnamese. Translate only if English-only product output is intended; do not change language behavior without checking the product requirement.
- `src/mes_mcp/intelligence/service.py` — contains Vietnamese intent terms. These are runtime language tokens, not explanatory prose; decide explicitly whether multilingual query support remains a product requirement before changing them.

## Immutable or source-derived content — preserve, do not translate in place

- Chat transcripts, user-provided text, imported document/PDF titles, third-party content, raw database/API payloads, material descriptions (`QPA`), external references, immutable evidence snapshots, and historical audit logs that quote exact prior tool responses. The historical 2026-10-09 terminology log retains the exact returned `display_label` as evidence; its surrounding prose remains English.
- For any such content included in a report or knowledge artifact, preserve the exact source value only when necessary and add an English explanation or normalized English presentation field. Do not alter the source capture or evidence hash.

## Completed in the 2026-11-30 migration pass

- Translated `rag/mes/ORDER_1023944_ANALYSIS.md` supplementary N:N and FPY workflow sections into English without changing their evidence rules.
- Standardized the canonical material-data label to `Material information loaded into MES` in `rag/mes/MATERIAL_DATA_TERMINOLOGY.md`, the MES RAG index, and the root README.
- Translated the historical daily production report and the mixed-language SO 1023944 report while preserving their figures, sources, and limitations.
- Translated remaining Vietnamese labels/prose in the historical SO 1031834 Material Readiness report.
- Changed the daily production report email subject to English and translated the terminology reference in the Material Readiness AnythingLLM ingestion log.
- Updated the chat-app implementation plan from bilingual UI to English-only UI, consistent with the new project language requirement.
- Translated the daily report generator output and its regression assertions to English. Translated the chatbot fallback error messages to English.
- Re-scanned the seven migrated documentation/report files; no Vietnamese diacritics remain in those files.
- Tests: MES report/contract/learning-sync set passed 65 tests; AnythingLLM chatbot proxy/session set passed 144 tests and 2 subtests.

## PPDS cohort knowledge promotion — 2026-12-01

- Added the final 180-order PPDS cohort result and strict interpretation boundaries to `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md`. This preserves the exact basic-start-date cohort, 36-column projection provenance, 840-page capture, 148,899-row result, 176 non-empty orders, four verified empty scopes, raw CATEGORY distribution and all snapshot/semantic limitations.
- Linked the cohort contract from `rag/sap/RAG_INDEX.md` so agents can retrieve it through the approved MES MCP RAG search path.
- Copied the identical language standard and shared agent workflow into `rag/mes/` and linked them from both MES and SAP RAG indexes, making the standards directly retrievable rather than relying only on cross-project link text.
- Added regression tests for exact policy-copy equality and PPDS cohort evidence/guardrails; the focused MES MCP language/PPDS test set passed 19 tests.
- Full publisher regeneration and AnythingLLM retrieval verification for these newly added RAG sources are currently in progress through the approved `run_publisher.py` wrapper.

## Cross-agent enforcement and validation — 2026-12-01

- Added repository-level language-policy tests in all three projects. MES MCP tests cover canonical authored documents, report email subject, the shared workflow, and all agent/skill/rule entrypoints. MES Anything tests cover the generator prompt, English-only UI plan, generated consolidated knowledge, and agent/skill entrypoints. Local Cline MCP tests cover root policy files and all skill/rule entrypoints.
- Policy references verified: 23 MES MCP agent/skill/rule Markdown entrypoints; 12 MES Anything agent/skill entrypoints; 3 Local Cline skill entrypoints and 2 Local Cline rule files, plus the root `AGENTS.md`.
- Test results: Local Cline full suite 530 passed; Local Cline language-policy tests 3 passed / 5 subtests passed. MES MCP workflow/report suite 65 passed; MES MCP report/language suite 16 passed; MES MCP language/agent coverage suite 5 passed. MES Anything publisher/knowledge suite 38 passed / 6 subtests passed; MES Anything language/agent coverage suite 3 passed / 12 subtests passed.
- The optional `tests/test_shared_knowledge.py` test module did not collect in this environment because `shared_knowledge` is not importable from the repository test path. It is not counted as passed and remains a separate test-environment issue.
- Authenticated Local Cline MCP runtime verification: `skill_list` returned 8 registered MES MCP skills; `skill_get` successfully retrieved all 8 and every returned skill body contained the mandatory English-only language-policy section. `mes-anything` and `local-cline-mcp` do not expose workspace skill registrations through this particular Local Cline skill registry; their repository entrypoints were verified statically and by repository tests instead.
- Updated `mes-anything/docs/chat-app-plan.md` to an English-only UI requirement, and updated `scripts/knowledge-sync/sync.py` so future generated prose must be English while preserving immutable source evidence and explicit runtime vocabulary.
- Full MES MCP test suite: `1211 passed, 2 skipped` in 50.20 seconds.
- Full MES Anything suite excluding the standalone HTTP integration module `tests/test_chat_proxy.py`: `284 passed, 23 subtests passed` in 20.34 seconds. Running the full suite without starting services produced 12 failures in `tests/test_chat_proxy.py`, all caused by `ConnectionRefusedError` to `127.0.0.1:3002`; these are environment-dependent HTTP integration tests, not assertion failures. The service was not started or restarted because service lifecycle changes are outside the approved scope.
- Approved publisher regeneration completed through `scripts/knowledge-sync/run_publisher.py` (not direct sync invocation): 87 source records, three consolidated documents regenerated, uploaded, document-verified and retrieval-verified. Manifest status is `completed`; MES, SAP and MES/SAP records each report `status=synced`, `document_verified=true`, and `retrieval_verified=true`.
- Generated `MES_INTELLIGENCE.md`, `SAP_INTELLIGENCE.md`, and `MES_SAP_INTEGRATION.md` contain the English-only standard, shared agent workflow, and PPDS cohort case study including the 148,899-row capture. A UTF-8 diacritic scan found zero Vietnamese-character candidate lines in all three generated documents.
- AnythingLLM logs confirm all three documents were processed and embedded in workspace `mes-anything` using BGE-M3/Qdrant. Qdrant emitted a client/server compatibility warning (client 1.18.0 vs server 1.20.2); vector insertion and document embedding completed successfully. No service/config changes were made.
- Normalized Markdown trailing whitespace in the verbatim policy/catalogue source metadata and generated consolidated documents. Re-published through `run_publisher.py --sync-only`: MES remained unchanged and retrieval-verified; SAP and MES/SAP integration were re-uploaded and retrieval-verified. Final manifest remains `completed` with 87 source records; all three consumers have `document_verified=true` and `retrieval_verified=true`. All three generated documents now have zero trailing-whitespace lines and zero Vietnamese-diacritic candidate lines. Repository-wide `git diff --check` passes in all three worktrees.
- The optional `anythingllm/staging/mes-mcp-curated` mirror was not refreshed. `select_mes_mcp_knowledge.py` intentionally selects from committed `origin/main` and never reads dirty worktree contents. The current changes remain uncommitted and no commit was authorized; do not bypass the selector or manually overwrite the staging mirror. Revisit after an explicitly authorized commit/branch update.

## Remaining review items

- `src/mes_mcp/intelligence/service.py` contains Vietnamese query-intent terms. These are runtime input vocabulary, not explanatory prose; preserve them to maintain Vietnamese query recognition while keeping identifiers, comments, and documentation English.
- `inputs/TRANSFER_STATUS.md`, imported source-title references, chat transcripts, SAP/MES material descriptions, QPA/source-system values, and raw JSON snapshots contain source-derived text. Preserve exact evidence; add English presentation fields or explanations rather than mutating raw payloads.
- `mes-anything/docs/chat-app-plan.md` contains an explicit bilingual UI requirement. Treat the Vietnamese strings in its localization table as approved product-localization resources only if that bilingual requirement remains active; keep all surrounding planning prose in English. If the product requirement is changed to English-only UI, update the plan and implementation together.
- `src/mes_mcp/intelligence/service.py` contains Vietnamese input-intent tokens. Preserve these only as an explicit multilingual input-support resource; keep surrounding code comments, identifiers, and documentation in English.
- Continue the scan across all text extensions and all project subdirectories; this bounded pass is not a proof that every file is English.

## Completion criteria

1. Translate project-authored prose in priority candidates and update dependent tests, indexes, and generated reports together.
2. Keep source-system payloads immutable; add English presentation fields rather than mutating raw values.
3. Review agent instructions, skills, prompts, code comments, UI copy, schemas, test names/messages, and generated knowledge for non-English authored prose.
4. Re-run the scan and record remaining exceptions with a reason and owner.
5. Do not claim full migration from a diacritic scan alone; inspect files and validate language context.
