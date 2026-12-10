---
name: mr-production-orders
description: Bounded Material Readiness production-order discovery and identity validation using verified MES/SAP sources.
version: 1
---

## Current SAP authorization — active read-only access (2026-12-05)

Live SAP S/4 read-only and DDIC/catalog metadata access is enabled for task-relevant evidence through authenticated Local Cline MCP → unified MES MCP. This permission does not authorize production writes, DDL/DML, allowlist bypass, direct database or alternate transports, service/configuration/credential changes, or deployment. Material Readiness worker activation is separately authorized on 2026-12-06 subject to independently verified pre-activation gates in .cline/topics/material-readiness-worker-policy-20261206/current.md; authorization does not mean the worker is active.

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
2. Define order selection from the business question. For customer-targeted work, first establish the customer-to-product/order relationship from verified source fields, then select orders by verified order status and nearest relevant production milestone. Do not apply blanket order-number prefix or length exclusions. Any exclusion must be justified by verified source semantics and recorded explicitly.
3. Verify source columns and entity grain before joining. Preserve source values; normalize only for comparison.
4. Query the most recent eligible candidates using a verified timestamp or deterministic key and stable ordering. Do not use an arbitrary total row ceiling to declare the scope complete.
5. Use mr-schema-discovery for unverified fields and relationships. Use run_keyset_research only with a fetcher that applies verified keyset predicates and returns completeness metadata from the unified query tool.
6. Record candidate counts, exclusions, timestamps, source objects, predicates, cursor/checkpoint, and whether the defined scope was exhausted. A bounded first page is not a complete candidate inventory.
7. Validate each order's dates against TRACE.MV_PP_ORDER and preserve the four milestone mappings explicitly.
8. Keep identity, order status, component-demand completeness and readiness as separate result fields.

## Customer-targeted nearest upcoming order workflow

1. Start with the confirmed local production-order milestone source `TRACE.MV_PP_ORDER`: `GSTRP` = Basic Start, `GLTRP` = Basic Finish, `GSTRS` = Scheduled Start, `GLTRS` = Scheduled Finish. For “soonest from now”, filter to future/relevant start dates and order by the earliest applicable start milestone, then a stable unique order key. Do not assume a number prefix identifies a customer or an active order.
2. Establish the finished-product material and order item from a source whose fields have been verified (commonly SAP `AFPO` keyed by `AUFNR`/item). Check the order is still relevant using verified status/deletion/closure evidence; a future date alone does not prove it is open.
3. Resolve customer identity through an evidenced business relationship. A candidate path is production order item `AFPO.KDAUF/KDPOS` → sales-order header/item `VBAK/VBAP` → customer master `KNA1`, with `VBPA` partner roles considered when the user's “customer” means a ship-to/payer/other partner rather than sold-to. Verify columns, client, key domains, and join cardinality before using this path. Do not join on material number alone or call a product BSH merely because its material resembles a known product.
4. Confirm the BSH match using the authoritative customer identifier/name and partner function in returned evidence. Then select one eligible order with the nearest future verified start date; retain the full original `AUFNR`, material, plant, dates, customer evidence, and query timestamps.
5. Run Material Readiness only after candidate identity is established. Keep order selection separate from demand completeness, BOM effectivity, eligible stock, in-house output/allocation, procurement/GR/reversals, QM disposition, UOM, and supply-by-need-date checks.
6. If any join path/column or query result is unverified, report the blocker and request approval for the exact bounded metadata/business query rather than guessing. All live reads must use unified `oracle_mes_read_only_query`; no direct database route or fixed-purpose substitute.

## Output contract
For each order, report original MES ORDER_NO/SO and SAP AUFNR, normalized comparison key, source provenance, selected timestamp, four date milestones, query scope, pagination/checkpoint status, row counts, exclusions, contradictions and missing evidence. Use VERIFIED_FOR_SCOPE, PARTIAL, UNVERIFIED or GAP/TIMEOUT as appropriate. Never infer READY or SHORTAGE from order identity or order dates.


## Canonical SAP Work Center / MES Routing policy (2026-11-16)

Read and follow `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for every task involving production-order level, SAP Work Centers, SAP operations/routing, MES Routing or station execution. The rule is: SAP Work Center classifies the MES production level; SAP operation/routing context is separate; MES Routing defines the MES station sequence; actual execution requires independent station/unit evidence. Do not infer mappings or collapse multiple Work Centers. `V_PRODUCTION_PLAN` is not the sole classification source, an empty result proves nothing beyond that query scope, and `PRODUCTION_PLAN_IFS` is not an approved fallback. Schema-only `SAP_OPERATION_LIST` verification does not prove business rows or a local Work Center-to-level mapping.


## SAP business-object access policy

SAP business-row queries require explicit membership in the approved SAP_OBJECTS allowlist or the approved namespaced-object set. Syntactic validity and metadata visibility do not grant business-row access. Metadata-only candidates remain separate. Unknown objects are rejected; do not widen allowlists to complete a task. Material Readiness worker/miner activation was explicitly authorized on 2026-12-06, subject to all 11 pre-activation gates in `.cline/topics/material-readiness-worker-policy-20261206/current.md`; check live systemd state and do not infer activation from authorization. This worker boundary does not restrict coordinator-led live SAP S/4 read-only queries, which are mandatory for current SAP facts; use only authenticated Local Cline MCP -> unified MES MCP oracle_mes_read_only_query with verified metadata, approved allowlists, SELECT/WITH, binds, bounded pagination and timeouts. Keep live S/4 evidence distinct from indexed ES snapshots.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.
