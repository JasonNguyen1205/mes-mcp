---
name: mr-schema-discovery
description: Evidence-gated schema, column, key, and relationship discovery for Material Readiness through the unified MES MCP.
version: 1
---

# MR Schema Discovery

## Purpose
Establish verified source contracts for one bounded Material Readiness domain before authoring joins or readiness rules. This skill is discovery-only: metadata does not authorize business-row queries or establish readiness.

## Mandatory source policy
- Read the current Admin Rules and .cline/skills/mes-mcp/SKILL.md first.
- Live MES/SAP reads use only authenticated oracle_mes_read_only_query through the running unified MES MCP. Use SELECT/WITH, verified columns, bind variables, explicit timeout and bounded pages.
- Do not use direct Oracle clients, SQL*Plus, SAP clients, DB shells or sap_query wrappers. Do not write production data, refresh materialized views, change configuration, restart services or rotate secrets.
- Keep the user's existing worktree changes and source provenance intact.
- Do not start a mining cycle unless the user has explicitly authorized that cycle. Skill creation or test work is not permission to run live discovery.

## Discovery order
1. Read curated RAG first; label each claim PROJECT SOURCE, LIVE OBSERVATION, EXTERNAL REFERENCE or INFERENCE / OPEN.
2. State the domain, entity grain, bounded scope, intended joins and evidence question before querying.
3. Verify object presence, columns, data types, key flags and deterministic ordering using approved metadata tools.
4. Record owner/object, column, type, key evidence, source tool, observation time, filters, page/cursor, row count and any error.
5. Verify join keys independently on each side. Do not infer relationships from similar names or material-number equality alone.
6. For business rows, query only after the object and fields are approved. Do not apply a row limit before a join if that can hide matches.
7. Keep metadata completeness distinct from business-data completeness. Empty, denied, timeout, stale or truncated results remain inconclusive.

## Pagination and checkpoint contract
- Use src/mes_mcp/pagination.py::run_keyset_research for bounded page orchestration when the caller has a verified query-specific fetcher.
- cursor_columns must be verified, non-null, unique stable keys matching the query's deterministic ascending ORDER BY; the fetcher must apply a strict keyset predicate using the checkpoint's after_values.
- Keep filters and scope identical across pages. Each fetch is bounded by page_size; there is no global row/page ceiling for a defined research scope.
- Every page must include rows, an authoritative count, result_status, boolean page_may_be_incomplete, and boolean page_exhausted from the unified query tool. Full pages must remain potentially incomplete; only a verified short page may exhaust the defined query scope.
- Give each exact query scope a stable scope_id (prefer a hash of canonical SQL template, filters, source version and cursor definition). Persist KeysetCheckpoint.to_dict() through the caller's checkpoint store after each page; resume with KeysetCheckpoint.from_dict(). Checkpoints retain scope_id, cursor columns, cursor values, page count and row count; a different scope_id or cursor definition must be rejected.
- Errors, missing metadata, truncation, missing cursor keys, duplicate/non-advancing cursors or inconsistent ordering must stop the run without setting scope_complete.
- Scope completion means the exact documented query scope was exhausted, not that a whole SAP/MES domain is globally complete.

## Deliverables
Produce a schema coverage matrix with object, verified fields, candidate keys, confirmed joins, source/grain, query scope, pagination evidence, observation timestamp, status and open questions. Distinguish VERIFIED_FOR_SCOPE from candidate/inferred relationships. Do not proceed to BOM/supply/readiness conclusions while critical schema gates remain unverified.


## Catalogue-first SAP metadata discovery (2026-10-30)

- Read `rag/sap/SAP_METADATA_CATALOGUE.md` and `rag/sap/SAP_METADATA_RELATIONSHIP_CATALOGUE.md` before designing SAP/MR joins. Pin catalogue version 1.0.0 and retain the `WORKBOOK_SOURCE_ONLY` evidence label until approved metadata evidence upgrades it.
- Treat workbook key markers, check tables and reference fields as declarations/hypotheses, not proof of complete unique keys, foreign keys or business joins.
- Verify deployed object/field metadata, full key, client handling and row grain through the approved metadata-only workflow. For MATDOC, prove the full row key and stable cursor; never paginate on MANDT or an incomplete document-key subset.
- Candidate paths remain `CANDIDATE` until exact fields, grain, cardinality, nulls, duplicates, fan-out, coverage and scope are measured against indexed evidence. Record positive/negative examples and Learning Cycle state.
- Keep metadata validation separate from business-data discovery. MR business rows must be read from ES only through the exact registered `sap_query_mined_data` schema; if the registered tool contract or index provenance is unavailable, stop that branch rather than switching to Oracle/SAP/direct ES clients.
- Preserve deterministic pagination, complete grouped counts and the rule that missing/incomplete ES evidence is not proof of global absence.
