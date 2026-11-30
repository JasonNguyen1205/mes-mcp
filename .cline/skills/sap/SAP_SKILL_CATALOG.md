# SAP Skills Catalog for MES MCP

This catalog indexes installed SAP-related skills on FVN-ML-001 and project SAP references. It does not copy or modify the installed skill sources.

**Installed SAP skill files indexed:** 41.

## Mandatory authority boundary

- For live SAP/MES production data, the MES MCP Admin Rules override every generic SAP skill: use only `mes-mcp__oracle_mes_read_only_query` with read-only `SELECT`/`WITH`, verified columns, bounded predicates/pages, explicit timeout, and auditable output.
- Do not use SAP/HANA CLI, SAP clients, direct Oracle clients, SQL*Plus, DB shells, `sap_query`, or any alternate query path to access production. Generic SAP skills are reference/development guidance, not permission to connect to production.
- Do not modify production data, service configuration, credentials, or deployed systems while researching.
- Normalize `AUFNR` by trimming leading zeroes for comparison/display. Preserve the original SAP identifier where required for joins or SAP operations.
- A skill document or RAG reference is not proof of live schema, deployed tool availability, or current production state.

## Installed SAP skill index

The paths below are local to FVN-ML-001. Read only the relevant `SKILL.md` and linked references for the task.

- **sap-abap** — `/home/jason_nguyen/.agents/skills/sap-abap/SKILL.md`
- **sap-abap-cds** — `/home/jason_nguyen/.agents/skills/sap-abap-cds/SKILL.md`
- **sap-ai-core** — `/home/jason_nguyen/.agents/skills/sap-ai-core/SKILL.md`
- **sap-api-policy** — `/home/jason_nguyen/.agents/skills/sap-api-policy/SKILL.md`
- **sap-api-style** — `/home/jason_nguyen/.agents/skills/sap-api-style/SKILL.md`
- **sap-browser-automation** — `/home/jason_nguyen/.agents/skills/sap-browser-automation/SKILL.md`
- **sap-btp-best-practices** — `/home/jason_nguyen/.agents/skills/sap-btp-best-practices/SKILL.md`
- **sap-btp-build-work-zone-advanced** — `/home/jason_nguyen/.agents/skills/sap-btp-build-work-zone-advanced/SKILL.md`
- **sap-btp-business-application-studio** — `/home/jason_nguyen/.agents/skills/sap-btp-business-application-studio/SKILL.md`
- **sap-btp-cias** — `/home/jason_nguyen/.agents/skills/sap-btp-cias/SKILL.md`
- **sap-btp-cloud-identity-services** — `/home/jason_nguyen/.agents/skills/sap-btp-cloud-identity-services/SKILL.md`
- **sap-btp-cloud-logging** — `/home/jason_nguyen/.agents/skills/sap-btp-cloud-logging/SKILL.md`
- **sap-btp-cloud-platform** — `/home/jason_nguyen/.agents/skills/sap-btp-cloud-platform/SKILL.md`
- **sap-btp-cloud-transport-management** — `/home/jason_nguyen/.agents/skills/sap-btp-cloud-transport-management/SKILL.md`
- **sap-btp-connectivity** — `/home/jason_nguyen/.agents/skills/sap-btp-connectivity/SKILL.md`
- **sap-btp-developer-guide** — `/home/jason_nguyen/.agents/skills/sap-btp-developer-guide/SKILL.md`
- **sap-btp-integration-suite** — `/home/jason_nguyen/.agents/skills/sap-btp-integration-suite/SKILL.md`
- **sap-btp-intelligent-situation-automation** — `/home/jason_nguyen/.agents/skills/sap-btp-intelligent-situation-automation/SKILL.md`
- **sap-btp-job-scheduling** — `/home/jason_nguyen/.agents/skills/sap-btp-job-scheduling/SKILL.md`
- **sap-btp-master-data-integration** — `/home/jason_nguyen/.agents/skills/sap-btp-master-data-integration/SKILL.md`
- **sap-btp-service-manager** — `/home/jason_nguyen/.agents/skills/sap-btp-service-manager/SKILL.md`
- **sap-bw-query** — `/home/jason_nguyen/.agents/skills/sap-bw-query/SKILL.md`
- **sap-cap-capire** — `/home/jason_nguyen/.agents/skills/sap-cap-capire/SKILL.md`
- **sap-cloud-sdk-ai** — `/home/jason_nguyen/.agents/skills/sap-cloud-sdk-ai/SKILL.md`
- **sap-cloud-sdk-ai-python** — `/home/jason_nguyen/.agents/skills/sap-cloud-sdk-ai-python/SKILL.md`
- **sap-datasphere** — `/home/jason_nguyen/.agents/skills/sap-datasphere/SKILL.md`
- **sap-dependency-security** — `/home/jason_nguyen/.agents/skills/sap-dependency-security/SKILL.md`
- **sap-fiori-add-visual-filter** — `/home/jason_nguyen/.agents/skills/sap-fiori-add-visual-filter/SKILL.md`
- **sap-fiori-tools** — `/home/jason_nguyen/.agents/skills/sap-fiori-tools/SKILL.md`
- **sap-hana-cli** — `/home/jason_nguyen/.agents/skills/sap-hana-cli/SKILL.md`
- **sap-hana-cloud-data-intelligence** — `/home/jason_nguyen/.agents/skills/sap-hana-cloud-data-intelligence/SKILL.md`
- **sap-hana-ml** — `/home/jason_nguyen/.agents/skills/sap-hana-ml/SKILL.md`
- **sap-rpt1** — `/home/jason_nguyen/.agents/skills/sap-rpt1/SKILL.md`
- **sap-sac-custom-widget** — `/home/jason_nguyen/.agents/skills/sap-sac-custom-widget/SKILL.md`
- **sap-sac-planning** — `/home/jason_nguyen/.agents/skills/sap-sac-planning/SKILL.md`
- **sap-sac-scripting** — `/home/jason_nguyen/.agents/skills/sap-sac-scripting/SKILL.md`
- **sap-sac-test-automation** — `/home/jason_nguyen/.agents/skills/sap-sac-test-automation/SKILL.md`
- **sap-sqlscript** — `/home/jason_nguyen/.agents/skills/sap-sqlscript/SKILL.md`
- **sapui5** — `/home/jason_nguyen/.agents/skills/sapui5/SKILL.md`
- **sapui5-cli** — `/home/jason_nguyen/.agents/skills/sapui5-cli/SKILL.md`
- **sapui5-linter** — `/home/jason_nguyen/.agents/skills/sapui5-linter/SKILL.md`

## Project SAP knowledge sources

These project references are the starting point for SAP/MES domain knowledge. Their contents are project documentation, not live verification:

- `rag/sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md`
- `rag/sap/MATERIAL_READINESS_CONSOLIDATED_2026-10-09.md`
- `rag/sap/MATERIAL_READINESS_CROSS_PROJECT_CONSOLIDATION_2026-10-12.md`
- `rag/sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md`
- `rag/sap/MES_MCP_LITELLM_AUTH_AND_MATERIAL_READINESS_TODO_2026-10-17.md`
- `rag/sap/RAG_INDEX.md`
- `rag/sap/SAP_CUSTOM_PO_TABLES.md`
- `rag/sap/SAP_HANA_REMOTE_ACCESS_REFERENCE.md`
- `rag/sap/SAP_MATERIAL_READINESS.md`
- `rag/sap/SAP_QUERY_VALIDATION_LEDGER_2026-10-17.md`
- `rag/sap/SAP_S4.md`
- `rag/sap/SAP_S4_TABLE_FIELD_REFERENCE.md`
- `rag/sap/SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md`
- `rag/sap/SAP_SHIPMENT_TRACEABILITY.md`
- `rag/sap/SAP_SQL_QUERY_CORRECTIONS.md`
- `rag/sap/SAP_UOM_SEMANTICS.md`
- `rag/sap/production_material_readiness_sap_mining_2026-10-03.md`

## Existing semantic MCP tools

- `sap_object_columns` and `sap_object_inventory` — schema/object discovery.
- `sap_order_component_requirements` — SAP production-order component demand.
- `sap_verify_reference_schema` — live DDIC field check for named reference objects.
- `sap_bom_structure_evidence` — schema-gated single-level MAST/STPO evidence, not a validated multi-level explosion.
- `sap_material_document_evidence` — schema-gated MATDOC evidence using material/plant/date bounds.
- `sap_order_shortage_evidence_check` — RESB demand plus MARD stock evidence, not CO24/ATP.
- `sap_bom_assignments` — BOM assignment candidates from MAST; not multi-level expansion.
- `sap_material_stock` — raw MARD stock-category evidence; not a readiness conclusion.
- `sap_material_procurement_evidence` and `sap_material_readiness_evidence` — bounded evidence snapshots.
- `oracle_mes_read_only_query` — canonical read-only query path for additional bounded, schema-verified SAP/MES SQL.

The source reference also proposes multi-level BOM explosion, document-flow tracing, and CO24-like shortage analysis. These are not claimed as implemented: BOM joins/validity and document/shortage semantics require independent schema and behavior verification first.

## Recommended routing

- S/4HANA production orders, BOM, procurement, material documents, stock and material readiness: start with `rag/sap/SAP_S4.md`, `rag/sap/SAP_S4_TABLE_FIELD_REFERENCE.md`, `rag/sap/SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md`, and `.cline/skills/material-readiness/SKILL.md`.
- Live data queries: follow `.cline/skills/mes-mcp/SKILL.md` and `.cline/skills/oracle/SKILL.md`; use only the approved unified MES MCP query tool.
- ABAP/CDS development: `sap-abap`, `sap-abap-cds`.
- SAP HANA/SQLScript development references: `sap-hana-cli`, `sap-sqlscript`, `sap-hana-ml`; do not use CLI tools for live production reads.
- CAP, Cloud SDK, BTP, integration, connectivity, identity and job scheduling: select the corresponding cataloged skill.
- Fiori/UI5: `sap-fiori-tools`, `sap-fiori-add-visual-filter`, `sapui5`, `sapui5-cli`, `sapui5-linter`.
- APIs, BW, Datasphere, Analytics Cloud, AI Core, browser automation and dependency security: use the specifically named skill when the task matches.

Installed skill files are not bundled into this project; another machine must have the same skill paths or install the relevant skills. Do not claim Cline runtime auto-discovery until it has been verified.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.
