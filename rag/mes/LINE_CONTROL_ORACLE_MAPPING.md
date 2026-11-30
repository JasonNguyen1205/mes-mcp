# LINE CONTROL ORACLE MAPPING

## Status

Validated against the live LINECONTROL Oracle dictionary on 2026-10-05. The mapping below is source-backed for object/column structure. It does not claim undocumented server-side API transition semantics.

## Current-state bridge

Authoritative current line/order state source:
- `LINECONTROL.LINE_LAST_STATE`

Relevant fields:
- ORDER_NO
- OPERATION_NO
- PART_NO
- PART_DESCRIPTION
- REVISED_QTY_DUE
- PRODUCED_QTY
- DEPARTMENT
- WORK_CENTER_DESCRIPTION
- LINE
- STATE
- FPY
- QTY_STAFF
- QTY_FP
- QTY_PASS
- QTY_FAIL
- PPH_ACTUAL
- PPH_TARGET
- LAST_UPDATE
- ORDER_NO_WIP

Rules:
- ORDER_NO is the current Line Control order bridge.
- ORDER_NO_WIP is a separate WIP field and must not be collapsed into ORDER_NO.
- A zero-row result means no current-state row was found in LINE_LAST_STATE; it does not prove the SO never ran.

## Event history

Source:
- `LINECONTROL.LINE_EVENTS`
- `LINECONTROL.LINE_STATE` for state descriptions.

LINE_EVENTS fields include:
- ID
- ORDER_ID
- LINE_ID
- STATE_ID
- QTY_STAFF
- QTY_FP
- QTY_PASS
- QTY_FAIL
- SHIFT_ID
- START_EVENT
- END_EVENT
- MACH_RUN_FACTOR_MIN_BY_SO
- TARGET_PPH
- OPERATION_NO

Rules:
- ORDER_ID is NUMBER in Line Control.
- ORDER_ID is a Line Control numeric bridge and must not be assumed equal to canonical TRACE.ORDER_NO without a verified mapping.
- QTY_FP/QTY_PASS/QTY_FAIL are Line Control event quantities; they are not automatically the enterprise FPY definition.

## Timeline

Source:
- `LINECONTROL.V_TIMELINE_BY_LINE`

Fields include:
- ID
- LINE_DESCRIPTION
- LINE_STATUS_ID
- DESCRIPTION_EN
- COLOR
- DX_COLOR
- START_EVENT
- END_EVENT
- DIFF

Rule:
- This is line-state history. It is not by itself proof that a specific SO executed.

## Output / PPH

Source:
- `LINECONTROL.V_LINE_OUTPUT`

Fields:
- LINE_ID
- LINE_DESC
- ORDER_ID
- ACTUAL_PCS_PER_HOUR
- TARGET_PCS_PER_HOUR
- START_EVENT
- STATION

Rule:
- PPH is a Line Control operational observation. Do not silently substitute it for canonical MES throughput.

## Routing bridge

Source:
- `LINECONTROL.V_PRODUCTION_PLAN`

Relevant fields include:
- LINE_ID
- LINE_DESCRIPTION
- DEPARTMENT
- WORK_CENTER_NO
- WORK_CENTER_DESCRIPTION
- CONTRACT
- ORDER_NO
- RELEASE_NO
- SEQUENCE_NO
- OPERATION_NO
- PART_NO
- REVISED_QTY_DUE
- PLAN_START_TIME
- PLAN_FINISHED_TIME
- PROD_ORDER
- PERCENT_DONE
- MATERIAL_STATE
- AUFNR
- AUFPL

This confirms an order/operation/line planning bridge exists in Line Control. It remains planning evidence, not execution evidence.

## Not yet promoted to authoritative semantic capability

- API server transition rules for WriteNewEvent/FinishEvent.
- Exact ORDER_ID -> TRACE.ORDER_NO mapping for every population.
- Physical layout endpoint semantics beyond the table/view inventory.
- API material fulfillment response mapping to canonical material ledger.

These remain explicit learning gaps.

## MES Intelligence use

For a question such as "Where is SO X on the production line?":

SO identity
→ MES routing
→ LINECONTROL current state by ORDER_NO
→ LINE_EVENTS / timeline where a verified line context exists
→ output/PPH
→ material readiness from material-specific sources when needed.

Line Control alone must not establish complete production genealogy, FPY, or material shortage.
