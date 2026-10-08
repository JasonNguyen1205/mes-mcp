# Line Control API — Production-line process semantics

Status: repository-derived knowledge, reviewed 2026-10-05.

## Provenance
Primary repository: JasonNguyen1205/LineControlApp (private), branch `main`.
LineControlApI repository was also checked; its current `master` tree contains only a minimal README, so implementation semantics are taken from LineControlApp plus existing live Oracle LINECONTROL validation. Do not treat absent LineControlApI implementation as evidence that an API does not exist at runtime.

## Process model
Line Control represents production-line execution as a combination of:
- Line identity: `LineId`, `LineDescription`, department, client IP/name.
- Current/last line state: `LINE_LAST_STATE` / `LineLastState`.
- Event history: `LINE_EVENTS` / `LineEvents`.
- Timeline: `V_TIMELINE` / `V_TIMELINE_BY_LINE`.
- Order/operation context: `OrderId/OrderNo` + `OperationNo`.
- Output and quality: quantity first-pass, pass, fail, target PPH and actual PPH/FPY.
- Physical line layout: station position/name, tooling, work instruction, equipment/machine metadata.
- Material fulfillment: `MaterialFullfill/GetMaterialFullfill/{orderNo}`.

## Client API endpoints observed in LineService
- `GET api/ProductionLine/LineDetailsByClientIp/{clientIp}` resolves a line from client IP.
- `GET api/LineEvents/OutputByHour/{lineId}` returns hourly line output.
- `GET api/Timeline/TimelineEventsAsync/{lineDescription}` returns the line timeline.
- `GET api/Timeline/LineStatesAsync` returns available line states.
- `GET api/LineEvents/LastEventOfLine/{lineId}` returns the latest event for a line.
- `GET api/LineEvents/GetLastStateOfLine/{lineDescription}` returns current/last line state.
- `GET api/LineState/GetLineStatesAsync/{stateId}` resolves states related to a state id.
- `GET api/LineStatus/GetProductionLineLayout?line={line}` returns production-line layout.
- `GET api/LineEvents/EventByOrderId/{orderNo}` returns events for an order.
- `GET api/LineEvents/EventsByEventIdAndOrderId/{orderId}/{lineId}/ASC|DESC` returns order/line event history in requested order.
- `GET api/LineEvents/EventsByEventIdAndOrderId/{orderId}/{lineId}/1803` is called by the client as a special retrieval variant; its semantic meaning is not established by repository evidence and must not be guessed.
- `POST api/LineEvents/UpdateCurrentEvent` updates the current event.
- `POST api/LineEvents/WriteNewEvent` creates a new line event.
- `POST api/LineEvents/FinishEvent/{lineId}/{eventId}/{qtyFirstPass},{qtyPass}/{qtyFail}/{newTimeStamp}` finishes an event and records quantities/timestamp.
- `POST api/LineEvents/InsertActualLineState` writes an actual line state.
- `GET api/MaterialFullfill/GetMaterialFullfill/{orderNo}` returns material/kanban fulfillment data.

## Event semantics
LineEvents fields used by the client:
`Id`, `OrderId`, `OperationNo`, `LineId`, `StateId`, `QtyStaff`, `QtyFp`, `QtyPass`, `QtyFail`, `ShiftId`, `StartEvent`, `EndEvent`, `MachRunFactorMinBySo`, `TargetPph`.
The client converts BasicValues -> LineEvents and explicitly preserves order, operation, quantities, state, start/end event, shift, first-pass quantity, cycle-time-by-SO and target PPH.

When an event is finished, the client calls FinishEvent with line id, event id, first-pass quantity, pass quantity, fail quantity and a new timestamp. This indicates the event lifecycle is start/current -> finish, but the exact server-side state transition rules are not fully proven by the client alone.

## Current state semantics
LineLastState fields include:
`OrderNo`, `OperationNo`, `PartNo`, `PartDescription`, `QtyDue`, `QtyProduced`, `Department`, `WorkCenterDescription`, `ProductionLine`, `LineState`, `Fpy`, `QtyStaff`, `QtyFirstPass`, `QtyPass`, `QtyFail`, `PartsPerHourActual`, `PartsPerHourTarget`, `StatusColor`, `OrderNoWip`, `LastUpdate`.
The client updates last state from BasicValues and sets `LastUpdate=DateTime.Now`.
`OrderNoWip` is a distinct field. Do not collapse it into the main order number.

## Timeline semantics
The client requests `TimelineEventsAsync/{lineDescription}` and binds the result as `VTimeLine`; the existing MES RAG records that `V_TIMELINE_BY_LINE` exposes start/end timestamps and a DIFF interval.
For MES analysis, use timeline data to reconstruct line state/event intervals, but validate null end times, overlaps and boundary behavior against live SQL before deriving downtime or utilization.

## Order / line relationship
The client uses `OrderId` and `OrderNo` as production context, and event queries can be scoped by order and line. Existing live Oracle validation confirms:
- `LINE_EVENTS.LINE_ID -> TRACE.LINE.LINE_ID` is strongly mapped but has 40 orphan event rows.
- `LINE_EVENTS.STATE_ID -> LINE_STATE.ID` is fully mapped.
- `LINE_EVENTS.ORDER_ID` is numeric and must be normalized before comparing to TRACE order identifiers.
- Existing broad validation found only partial overlap from `TO_CHAR(LINE_EVENTS.ORDER_ID)` to `TRACE.SHOP_ORDER_HISTORY.ORDER_NO`; therefore do not assume every LINE_EVENTS.ORDER_ID is a canonical TRACE SO number.

## Production-plan / routing / layout
Line layout is separate from order routing. `GetProductionLineLayout?line={line}` returns station layout information.
The client model includes station position/name, tooling, work instruction, equipment and machine-related fields.
Existing LINECONTROL MView logic also joins current line state order+part context to `PROD_LINE_LAYOUT` by `PART_NO`, and to `TRACE.SI_EQUIPMENT_PLAN` by order + work-center. This describes line/layout context, not proof that a specific unit executed every station.

MES order routing remains authoritative for the SO route. Use `TRACE.V_PRODUCTION_PLAN` for order-specific routing, then use Line Control event/layout data as execution/context evidence.

## Hourly output and PPH
The client retrieves hourly output by line and groups output by order. Its output handler:
- separates the selected order's hourly rows from other orders;
- excludes an in-progress current-hour row in one special case;
- counts only rows with actual PPH >= target PPH / 5 toward elapsed productive hours;
- computes actual PPH as accumulated actual quantity / counted hours;
- estimates remaining production time from target quantity minus actual quantity divided by actual PPH.
This is application behavior, not yet a validated canonical MES KPI definition. Do not reuse the `target/5` threshold or remaining-time formula as an authoritative enterprise KPI without live server-side/source validation.

## FPY and quality
The client carries `QtyFirstPass`, `QtyPass`, `QtyFail` and `Fpy` at last-state level and first-pass/pass/fail at event level. Exact FPY denominator/formula remains a separate MES quality rule and must be sourced from the dedicated FPY knowledge and live data. Do not calculate FPY merely from LineLastState field names when station-specific semantics differ.

## Material fulfillment / Kanban
`KanbanService.GetKanbanInfo(orderNo)` calls `api/MaterialFullfill/GetMaterialFullfill/{orderNo}`.
Returned cards are post-processed with:
`Consumption = Finish_QTY * Qpa`.
The UI then derives stock/demand warning logic by grouping on `COMPONENT_PART_NO`, comparing delivery, revised quantity due, consumption and safety quantity. For component descriptions beginning with one of `W,L,C,F,R,K,D,B`, the UI normalizes several numeric fields and computes stock as delivery minus consumption.
This is UI warning/fulfillment behavior, not a substitute for the canonical material movement ledger.

## MES MCP interpretation rules
1. To explain “where is the SO on the line?”, combine: SO identity -> MES routing -> verified Line Control order/line events -> current LINE_LAST_STATE -> layout context -> material fulfillment when material readiness is relevant.
2. To explain “what station should it be at?”, use the SO's MES routing first; Line Control layout gives physical station context and events give observed execution evidence.
3. To explain “what happened on the line?”, prefer event history/timeline and preserve start/end timestamps and operation/line identity.
4. To explain “is the order currently running?”, do not infer from planning or layout alone; require current-state/event evidence and live freshness.
5. To explain “why is production waiting?”, distinguish station execution, WIP/remaining quantity and material fulfillment. Material shortage evidence must come from material-specific sources; line state alone is insufficient.
6. Never expose employee identifiers or work-instruction content in broad summaries unless specifically authorized and required.

## Evidence status
Repository-derived endpoint/model behavior is high-confidence as client behavior. Server-side API semantics, exact database SQL behind each endpoint, state transition rules, and canonical KPI formulas require live Oracle/source verification before promotion to authoritative business rules.
