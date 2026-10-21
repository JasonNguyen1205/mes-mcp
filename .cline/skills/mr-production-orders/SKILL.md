---
name: mr-production-orders
description: Bounded Material Readiness production-order discovery and identity validation using verified MES/SAP sources.
version: 1
---

# MR Production-Order Discovery

## Purpose
Discover eligible production-order candidates and establish order identity and date evidence before BOM or supply analysis. This skill does not calculate readiness and does not itself authorize live mining.

## Required Admin Rules
- MES SO / ORDER_NO and SAP AUFNR are the same production-order identifier with formatting differences. Normalize leading zeroes for comparison only; preserve original values and source identifiers.
- Missing TRACE.SAP_SHOP_ORDERS bridge rows are not an identity blocker. Do not report identity as unverified solely because that bridge is absent.
- TRACE.MV_PP_ORDER is the confirmed production-order milestone source: GSTRP Basic Start, GLTRP Basic Finish, GSTRS Scheduled Start, GLTRS Scheduled Finish. Do not substitute unverified projections.
- Do not use OEE-sourced RELEASE_NO or SEQUENCE_NO as identity keys or fallbacks.
- Identity and material readiness are separate gates. Identifying an order does not prove complete component demand, allocation, stock, GR/QM release, UOM compatibility or need-date coverage.

## Safe discovery sequence
1. Read current Admin Rules and relevant MES/SAP RAG before designing queries.
2. Define order selection scope and exclusion rules explicitly. For current MR candidate discovery, follow the approved order-selection policy (ORDER_NO LIKE '102%' first, then '101%'; exclude exactly six-character values and '02%' values where specified).
3. Verify source columns and entity grain before joining. Preserve source values; normalize only for comparison.
4. Query the most recent eligible candidates using a verified timestamp or deterministic key and stable ordering. Do not use an arbitrary total row ceiling to declare the scope complete.
5. Use mr-schema-discovery for unverified fields and relationships. Use run_keyset_research only with a fetcher that applies verified keyset predicates and returns completeness metadata from the unified query tool.
6. Record candidate counts, exclusions, timestamps, source objects, predicates, cursor/checkpoint, and whether the defined scope was exhausted. A bounded first page is not a complete candidate inventory.
7. Validate each order's dates against TRACE.MV_PP_ORDER and preserve the four milestone mappings explicitly.
8. Keep identity, order status, component-demand completeness and readiness as separate result fields.

## Output contract
For each order, report original MES ORDER_NO/SO and SAP AUFNR, normalized comparison key, source provenance, selected timestamp, four date milestones, query scope, pagination/checkpoint status, row counts, exclusions, contradictions and missing evidence. Use VERIFIED_FOR_SCOPE, PARTIAL, UNVERIFIED or GAP/TIMEOUT as appropriate. Never infer READY or SHORTAGE from order identity or order dates.
