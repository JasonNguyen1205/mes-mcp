# MES MCP Goal-Driven Research Service

## Purpose
The service in src/mes_mcp/services/research_service.py stores research objectives, bounded SQL steps, approvals, results, follow-up planning, completion checks and audit events in SQLite. It delegates all SQL execution to the existing unified MES MCP read-only connector.

## One-time approval
1. mes_research_job_create stores an immutable objective, initial SQL plan and completion criteria. It returns plan_preview and an approval_token hashing the job, objective, exact SQL/binds, limits, criteria and step budget.
2. Review plan_preview and call mes_research_job_approve(job_id, approval_token) once. A changed plan produces a different token and is rejected.
3. The approval applies only to that job. It does not grant global permission to future jobs, change production access policy, or authorize writes.
4. The approved job runs its bounded initial plan and may use the configured model runtime to propose follow-up steps without additional approvals. Each follow-up remains subject to the same source allowlist, SELECT/WITH-only validation, binds, row limits, timeout limits and max-step budget.
5. Default max_steps is 12; each page is at most 200 rows and each query timeout is 5–60 seconds. These limits are service caps, not a guarantee that every source query is cheap. Jobs are serialized within one service instance to avoid overlapping reads.
6. A failed, rejected, timed-out, empty-inconclusive or UNVERIFIED result blocks the job. Empty data is not proof of global absence. The model cannot bypass query validation.
7. Completion means configured machine-checkable criteria passed. Domain-specific gates such as Material Readiness still apply.

## Target selection for Material Readiness

The generic research-job runner does not implicitly choose a production order. For BSH-targeted MR, the required policy is: verify the customer relationship from authoritative customer/partner evidence, verify that the production order remains open/relevant, verify `TRACE.MV_PP_ORDER.GSTRP` (Basic Start Date), exhaust the eligible candidate scope, then select the nearest future start date with a stable order-key tie-breaker. Do not use order-number prefixes, identifier length, material similarity, or `TRACE.V_PRODUCTION_PLAN` alone as proof of BSH identity or target eligibility.

`select_nearest_future_order_for_customer(..., customer_name=...)` implements the pure, fail-closed selection step for candidate rows whose evidence has already been verified. Pass `customer_name` (for example, `BSH Home Appliances`); it returns no target if candidate scope is incomplete or required customer/status/date evidence is missing. The current `sap_material_readiness_order_discovery` tool is generic discovery only and now explicitly reports `UNVERIFIED_REQUIRED_EVIDENCE_NOT_IN_SOURCE` for target selection. The selector is **not yet wired end-to-end** to live customer/order-status metadata and query execution; do not describe the service as automatically selecting a BSH target until those source contracts are verified and the adapter is implemented.

## MCP tools
- mes_research_job_create: create job and inspect the initial plan.
- mes_research_job_approve: grant one-time approval for that immutable plan.
- mes_research_job_status / mes_research_job_result: inspect progress and persisted results.
- mes_research_job_resume: resume a previously approved job; it never grants approval.
- mes_research_job_cancel: cancel pending work.
- mes_research_job_events: retrieve a bounded audit trail.
- mes_research_sap_metadata: bounded metadata-only DDIC research.

## Runtime boundary
Execution and model-driven follow-up planning remain disabled unless MES_MCP_RESEARCH_EXECUTION_ENABLED=true is explicitly set in the approved service environment. No configuration was changed by this implementation, and the running MCP process must not be assumed to have loaded the updated tools. Enabling execution or restarting the service requires a separate approved rollout.

## Evidence integrity
Only approved SAP sources through the unified MES MCP read-only connector are eligible. Planner output is untrusted and is never executed without deterministic validation. Query errors, timeouts, truncation and incomplete pages must remain explicit in reports. A job's COMPLETED status never overrides MR evidence gates.
