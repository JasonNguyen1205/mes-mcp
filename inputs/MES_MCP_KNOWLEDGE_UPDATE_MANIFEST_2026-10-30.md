# MES MCP Knowledge/Workflow Update Manifest

**Date:** 2026-10-30  
**Update package:** SAP metadata catalogue + Material Readiness ES discovery workflow v2.0

## New source artifacts

- `SAP_Metadata_Catalogue_Baseline_2026-10-30.xlsx`
- `SAP_Metadata_Catalogue_Baseline_2026-10-30.json`
- `SAP_Metadata_Catalogue_README_2026-10-30.md`

## Proposed repository integration targets

| Target | Update |
|---|---|
| `rag/sap/SAP_METADATA_CATALOGUE.md` | Publish catalogue source, table inventory, field semantics, evidence labels and version |
| `rag/sap/SAP_METADATA_RELATIONSHIP_CATALOGUE.md` | Publish candidate/verified relationship register and validation evidence |
| `rag/sap/MATERIAL_READINESS_ES_DISCOVERY_WORKFLOW.md` | Adopt workflow v2.0 for catalogue-driven ES-only discovery |
| `rag/sap/RAG_INDEX.md` | Add links to the two catalogue documents and workflow |
| `.cline/skills/mr-schema-discovery/SKILL.md` | Require catalogue-first metadata validation and relationship evidence |
| `.cline/skills/material-readiness/SKILL.md` | Require ES-only MR discovery, completeness, deterministic pagination and status gates |
| `.cline/task/current.md` | Track metadata verification, ES tool schema, index coverage, relationship validation and MR discovery |

## Integration safety

This package is a proposed knowledge update, not a claim that the remote repository has already been modified. Before applying it:
1. Reconnect to FVN-ML-001 and inspect `git status --short`.
2. Read the current target files and merge changes; do not replace whole files blindly.
3. Preserve all modified and untracked files.
4. Add the catalogue and workflow as new files first.
5. Update indexes and skill instructions with small, reviewable patches.
6. Run catalogue consistency checks, relevant tests, lint/format checks and `git diff --check`.
7. Confirm the ES tool schema and provenance before discovery.
8. Keep all business-data discovery on Elasticsearch through the registered MES MCP tool.
9. Record each promoted assertion in the Learning Cycle.

## Explicit pending work

- Live SAP DDIC metadata validation.
- Full deployed-key and grain verification, especially MATDOC.
- Registered `sap_query_mined_data` schema/provenance confirmation.
- Elasticsearch index inventory, freshness and mining completeness.
- Candidate relationship validation and cardinality evidence.
- Production-order Material Readiness discovery.
- Review and promotion into trusted SAP/MES RAG.
