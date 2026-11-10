# MES MCP Goal-Driven Research Service

## Purpose
The service in `src/mes_mcp/services/research_service.py` stores research objectives, bounded SQL steps, results, follow-up planning, completion checks and audit events in SQLite. It delegates all SQL execution to the existing unified MES MCP read-only connector.

## Bounded auto-start execution
1. `mes_research_job_create` validates and stores an immutable objective, initial SQL plan and completion criteria. It returns `plan_preview` and a token identifying the saved plan for audit/compatibility purposes.
2. New jobs are automatically marked as authorized for their saved bounded read plan and start when the configured executor is enabled. A separate approval call is not part of the new-job flow.
3. `mes_research_job_approve` remains a compatibility endpoint for legacy clients and legacy job records; it is not a prerequisite for new jobs.
4. The job runs its bounded initial plan and may use the configured model runtime to propose follow-up steps under the same source allowlist, SELECT/WITH-only validation, binds, row limits, timeout limits and max-step budget.
5. Default `max_steps` is 12; each page is at most 200 rows and each query timeout is 5–60 seconds. These are service caps, not a guarantee that every source query is cheap. Jobs are serialized within one service instance to avoid overlapping reads.
6. A failed, rejected, timed-out, empty-inconclusive or UNVERIFIED result blocks job completion. Empty data is not proof of global absence. The model cannot bypass query validation.
7. Completion means configured machine-checkable criteria passed. Domain-specific gates such as Material Readiness still apply.

## Target selection for Material Readiness

The generic research-job runner does not implicitly choose a production order. For BSH-targeted MR, the required policy is: verify the customer relationship from authoritative customer/partner evidence, verify that the production order remains open/relevant, verify `TRACE.MV_PP_ORDER.GSTRP` (Basic Start Date), exhaust the eligible candidate scope, then select the nearest future start date with a stable order-key tie-breaker. Do not use order-number prefixes, identifier length, material similarity, or `TRACE.V_PRODUCTION_PLAN` alone as proof of BSH identity or target eligibility.

`select_nearest_future_order_for_customer(..., customer_name=...)` implements the pure, fail-closed selection step for candidate rows whose evidence has already been verified. Pass `customer_name` (for example, `BSH Home Appliances`); it returns no target if candidate scope is incomplete or required customer/status/date evidence is missing. The current `sap_material_readiness_order_discovery` tool is generic discovery only and now explicitly reports `UNVERIFIED_REQUIRED_EVIDENCE_NOT_IN_SOURCE` for target selection. The selector is **not yet wired end-to-end** to live customer/order-status metadata and query execution; do not describe the service as automatically selecting a BSH target until those source contracts are verified and the adapter is implemented.

## MCP tools
- `mes_research_job_create`: create and automatically start a bounded job when the configured executor is enabled.
- `mes_research_job_approve`: compatibility endpoint for legacy clients/job records; not required for new jobs.
- `mes_research_job_status` / `mes_research_job_result`: inspect progress and persisted results.
- `mes_research_job_resume`: resume a saved job after interruption under the same bounded guardrails.
- `mes_research_job_cancel`: cancel pending work.
- `mes_research_job_events`: retrieve a bounded audit trail.
- `mes_research_sap_metadata`: bounded metadata-only DDIC research.

## Runtime boundary
Execution and model-driven follow-up planning remain disabled unless MES_MCP_RESEARCH_EXECUTION_ENABLED=true is explicitly set in the approved service environment. No configuration was changed by this implementation, and the running MCP process must not be assumed to have loaded the updated tools. Enabling execution or restarting the service requires a separate approved rollout.

## Evidence integrity
Only approved SAP sources through the unified MES MCP read-only connector are eligible. Planner output is untrusted and is never executed without deterministic validation. Query errors, timeouts, truncation and incomplete pages must remain explicit in reports. A job's COMPLETED status never overrides MR evidence gates.
