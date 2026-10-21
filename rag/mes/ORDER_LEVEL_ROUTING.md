# Order-Level Routing Resolution

## Authoritative entry point

For Order No level routing identification, prefer `TRACE.V_PRODUCTION_PLAN` as the primary MES production-plan entry point. Do not start from `TRACE.ROUTING WHERE PART_NO = ...` and treat that result as the routing of a specific Order No.

## Live-verified V_PRODUCTION_PLAN fields

Live Oracle dictionary metadata verified that `TRACE.V_PRODUCTION_PLAN` contains these routing/order-relevant fields:

- `ORDER_NO`
- `PART_NO`
- `CONTRACT`
- `RELEASE_NO`
- `SEQUENCE_NO`
- `OPERATION_NO`
- `WORK_CENTER_NO`
- `WORK_CENTER_DESCRIPTION`
- `previous-ERP logical object`
- `PLAN_START_TIME`
- `PLAN_FINISHED_TIME`
- `PROD_ORDER`
- `AUFNR`
- `AUFPL`
- `WERKS`
- `PLNBEZ`

`AUFNR` is the SAP production-order identifier and `AUFPL` is the SAP routing/operation-list identifier exposed by the production-plan view. `OPERATION_NO` and work-center fields provide order-plan operation context directly in the view.

## Resolution rule

Use this order-level path:

```text
ORDER_NO
  -> TRACE.V_PRODUCTION_PLAN
  -> AUFNR + AUFPL / OPERATION_NO / WORK_CENTER_NO
  -> SAP operation/routing context
  -> MES routing comparison
```

`previous-ERP production-plan object` remains a lower-level verification/fallback source. Existing live evidence verifies `previous-ERP production-plan object.AUFNR + AUFPL` against `SAP_OPERATION_LIST` and `SAP_SHOP_ORDERS`, but this does not make `previous-ERP production-plan object` the preferred user-facing entry point when `V_PRODUCTION_PLAN` provides the order-level context.

## MES routing vs SAP routing

Keep the two routing domains separate:

1. **Production-plan/SAP routing:** identify the operations associated with the specific Order No through `V_PRODUCTION_PLAN` and its `AUFNR/AUFPL` context.
2. **MES routing:** use the applicable MES routing/revision to determine MES station sequence. A `TRACE.ROUTING` result keyed only by `PART_NO` is a part/revision-level candidate unless an order-specific effective snapshot is verified.
3. Compare the two domains explicitly; never silently substitute SAP routing for MES routing or vice versa.

## Evidence rule for production stages

After routing is identified, production evidence must still be resolved through verified SO genealogy/link tables or directly through verified Unit Serial populations. A direct `DATA_* WHERE ORDER_NO = target_so` query is only direct-order evidence and must not be treated as complete genealogy/production evidence.

Do not use `PART_NO` alone to establish an Order No relationship. Preserve `CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO` where those dimensions are available.

## Current verified relationship context

- `FINISHED_GOOD_PS.ORDER_NO -> V_PRODUCTION_PLAN.ORDER_NO`: 10/10 orders matched in a prior bounded production-output review.
- `V_PRODUCTION_PLAN` is connected in the current schema dependency graph to `PRODUCTION_PLAN_LINES`, `PRODUCTION_PLAN_SMT`, `LINE`, `MODEL_PROPERTIES`, `SI_PPH`, and `V_PRODUCTION_PLAN_DWH`.
- `V_PRODUCTION_PLAN_DWH` is connected to `SAP_OPERATION_LIST`, `SAP_SHOP_ORDERS`, and `SAP_WORK_CENTER`.
- Existing evidence also verifies `previous-ERP production-plan object.AUFNR + AUFPL` against both `SAP_OPERATION_LIST` and `SAP_SHOP_ORDERS`; use this as supporting verification when required.

## Guardrails

- Never infer order-specific routing from `PART_NO` alone.
- Never treat a part-level `TRACE.ROUTING` candidate as the effective routing of an SO without an order-specific bridge/snapshot.
- Do not collapse SAP routing and MES routing into one route.
- Do not use routing alone as production evidence; resolve genealogy/serial scope before querying station/test evidence.
- Live Oracle data is authoritative for current facts; RAG documents define interpretation and workflow only.

## Admin correction — 2026-10-19

- Keep SAP production-order operation context and MES station routing in separate outputs.
- SAP context comes from TRACE.V_PRODUCTION_PLAN through AUFNR / AUFPL and operation/work-center fields.
- MES station routing is keyed to the Final Assembly / Finished-Goods part and includes TRACE.ROUTING joined to TRACE.ROUTING_STATION; use MES_INTERNAL_UID.ORDER_NO_FA / PART_NO_FA to resolve the FG part when available. Do not silently use an MI/PCBA input part as the FG route.
- TRACE.V_PRODUCTION_PLAN is the primary production-plan view. A history fallback is allowed only after a successful empty result, never after a query error.
- This correction is user-confirmed policy. Current effective route revision and live order-specific joins still require evidence.
