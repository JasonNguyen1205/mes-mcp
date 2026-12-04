---
is_current: false
category: historical_case_learning
event_date: "2026-10-14"
---

# Material Readiness Conversation Failure Learning — 2026-10-14

Status: case-specific learning promoted with explicit evidence limits.
Scope: AnythingLLM conversation for SO 1023944, turns recorded on 2026-10-14. This is one case; do not treat its component counts or current status as a general MES/SAP rule.

## Observed conversation evidence

- The answer reported 47 material-requirement rows and 37 distinct component part numbers for parent part 20003377. Treat these counts as observations from that conversation's tool response, not universal BOM cardinality.
- The answer reported zero in the issue-quantity fields across those 47 requirement rows.
- A local PO projection returned zero rows for one sampled component, 01053345. The later answer left 01841407 and 01053345 pending rather than completing the checks for all 37 components.
- No verified warehouse-stock result, order-specific PO allocation, goods-receipt result, quality usage decision, or confirmed line-side receipt was provided in the conversation.
- The conversation records no transactional tool execution. Material issue and line-layout assignment were correctly identified as unavailable through the read-only analysis path.
- The stored response included model-internal reasoning markup and raw physical-object naming. The public application must never render model reasoning or restricted historical ERP labels.

## Correct conclusion for this case

**Overall material readiness: UNVERIFIED.**

Verified within the conversation:
1. A tool response reported 47 requirement rows / 37 distinct component numbers.
2. Issue-quantity fields in that response were reported as zero.
3. One sampled local PO projection query returned zero rows.
4. The other requested component checks remained pending.
5. No write-capable action was performed.

Not established:
- Physical stock is zero.
- All 37 components lack procurement or order allocation.
- No material reached any MES staging or line-side location.
- The order is globally 0% ready.
- Production categorically cannot start based only on the issue-quantity projection.

A zero in an issue-quantity projection is evidence only for that field, source, order scope, and query time. It does not substitute for warehouse stock, PO allocation, goods receipt, quality release, transfer, or line-side receipt evidence. A zero-row projection is not proof that stock or procurement does not exist outside that projection.

## Required Material Readiness evidence chain

For each component, keep these states separate and source-attributed:

1. SAP order-component demand/reservation.
2. Purchase requisition and PO item/schedule.
3. Supplier confirmation quantity/date.
4. Goods receipt and reversals.
5. Unrestricted, blocked, quality, batch, and special stock where applicable.
6. Quality inspection lot and usage decision.
7. Material issue/transfer into MES.
8. Line-side receipt and the applicable Line Control location.

The readiness result must be READY, NOT READY, PARTIALLY VERIFIED, or UNVERIFIED only when the evidence contract for that result is satisfied. Never calculate a percentage without a defined component denominator, comparable quantity units, and an explicit rule for partial availability/substitutions. If one or more required sources are missing or failed, retain UNVERIFIED/PARTIALLY VERIFIED and list the exact gaps.

## Follow-up intent and multi-turn behavior

When the user repeats an action plan previously proposed by the assistant, interpret it as a request to continue unless there is strong evidence otherwise:
- Execute all authorized read-only checks that the tools support.
- Mark each requested item completed, partial, blocked, or not attempted.
- Do not repeat recommendations as though they were completed.
- Do not claim that a tool was called unless the tool invocation and result are in the evidence ledger.
- For transactional requests, explain the read-only boundary and provide the exact operational handoff without implying execution.

## Required citations and audit evidence

Each operational claim should reference the actual MCP tool, source alias, query timestamp, row count, and verification status. The response must not expose raw physical identifiers that contain restricted historical naming. Use neutral logical aliases such as “previous-ERP material allocation object”; preserve exact physical identifiers only in the internal query implementation where necessary.

## Regression cases derived from this conversation

- Zero issue quantity with missing stock/GR/QM/line-side sources must return UNVERIFIED, not a definitive global NOT READY or 0%.
- A zero-row local PO projection must not be described as proof that no PO or physical stock exists.
- Unchecked components must be labeled pending; never summarize all 37 as checked.
- User follow-up containing the prior action list must continue the workflow and track task status.
- No user-facing answer, source title/snippet, processing event, error, or history view may expose private reasoning or the restricted ERP label.
