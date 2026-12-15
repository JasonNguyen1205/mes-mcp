---
is_current: false
category: historical_candidate_relationship_register
event_date: "2026-10-30"
---

# SAP Relationship Catalogue — Candidate Register

**Version:** 0.1.0
**Date:** 2026-10-30
**Status:** Candidate hypotheses only; none are verified by this document.

## Evidence rule

These paths are discovery candidates, not confirmed joins. Validate exact field names, client handling, object grain, cardinality, coverage, time/effectivity filters and exceptions against approved metadata and Elasticsearch-indexed evidence. Do not infer allocation from material-number equality.

| ID | Candidate path | Intended business meaning | Key validation requirements |
|---|---|---|---|
| MR-REL-001 | AUFK/AFKO → RESB | Production order to component demand/reservations | Verify order reference fields, client, reservation item grain, deletion/final-issue semantics, quantity/UOM |
| MR-REL-002 | RESB → EBAN | Component demand to purchase requisition | Do not assume direct join; verify PR references/account assignment, partial coverage and order specificity |
| MR-REL-003 | EBAN → EKPO/EKKO | PR to PO | Verify BANFN/BNFPO and conversion cardinality; handle partial/multiple PO conversion |
| MR-REL-004 | EKPO → EKET | PO item to schedule lines | Verify EBELN/EBELP, schedule-line key, delivery date, confirmations, open quantity and deletion/completion flags |
| MR-REL-005 | EKPO/EKET → EKBE/MATDOC | Procurement to goods movements | Verify PO item reference, material document/year/item, movement types, reversals, returns and duplicate/fan-out behavior |
| MR-REL-006 | MATDOC → MARD/MCHB/MARC | Movement evidence to stock context | Reconciliation relationship, not necessarily direct FK; verify stock category, special stock, batch, plant/SLoc, UOM and snapshot |
| MR-REL-007 | MATDOC/batch → QALS | Receipt to inspection lot | Verify inspection origin and receipt document reference; batch/material match alone is insufficient |
| MR-REL-008 | QALS → QAVE/QAMB | Inspection lot to usage decision/material-document linkage | Verify lot identity, usage decision, posting/follow-up actions and actual stock release |
| MR-REL-009 | MAST → STKO/STAS/STPO | Material/plant BOM assignment to header, alternatives and items | Verify BOM category/usage/alternative, internal BOM number, node, effectivity, ECM, deletion, phantom and production version |

## Relationship record template

For each candidate, record:

- `relationship_id`, `catalogue_version`, `status`, `evidence_class`
- `source_object`, `target_object`
- `source_key_fields`, `target_key_fields`, `client_scope`
- `source_grain`, `target_grain`
- `expected_cardinality`, `observed_cardinality`
- `join_predicate`, `scope_filters`, `effective_date_rule`
- `source_index`, `target_index`, `snapshot_time`, `index_freshness`
- `total_hits`, `page_count`, `page_size`, `cursor_definition`, `pagination_complete`
- `matched_rows`, `unmatched_source_rows`, `unmatched_target_rows`
- `duplicate_key_counts`, `null_key_counts`, `fanout_checks`
- `positive_examples`, `negative_examples`, `exceptions`
- `confidence`, `reviewer`, `validated_at`, `learning_state`

Classify each relationship as `CANDIDATE`, `METADATA_SUPPORTED`, `ES_EVIDENCE_VALIDATED`, `APPROVED`, or `REJECTED`. Do not label a relationship verified from field names alone.

## Promotion conditions

A relationship can move to `ES_EVIDENCE_VALIDATED` only after:
1. Live metadata supports the object and exact fields.
2. Source and target grains are documented.
3. The full relevant scope is paginated without arbitrary discovery caps.
4. Joins are performed before page limiting at the correct grain, or an equivalent keyset strategy is demonstrated.
5. Counts reconcile across pages and grouped totals.
6. Cardinality, fan-out and unmatched records are measured.
7. The relationship is tested across multiple representative production orders where applicable.
8. The result is reviewed and promoted through the Learning Cycle.

Missing ES rows mean “not found in this index/scope/snapshot,” not proof that the relationship or business event does not exist.
