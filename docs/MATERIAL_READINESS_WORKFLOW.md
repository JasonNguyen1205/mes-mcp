# Material Readiness Evidence Workflow

Use the existing MCP tool sap_material_readiness_evidence with a MES Shop Order (order_no) and an optional fallback plant. This is a read-only evidence workflow; it does not write production data or start a background job.

## Workflow output

- so_calculation.complete: whether the normalized SO/AUFNR identifier and RESB demand result are verified and not truncated. SO and AUFNR are the same production-order identifier; no bridge lookup is required.
- candidate_procurement.material_key_mapping: normalized SAP material keys mapped to original component codes. All discovered keys are included; procurement reads are grouped into batches of 100 keys.
- candidate_procurement.batch_count, coverage_complete, truncated_or_limited, and errors report procurement query coverage. A batch returning 500 rows is marked truncated because the per-request safety cap was reached. A failed batch stops further collection and is surfaced as incomplete.
- workflow_checklist provides demand, plant, component-key and procurement coverage status, blockers and next actions. Identity normalization is not a bridge-coverage gate.
- overall_material_readiness and procurement_readiness remain UNVERIFIED. This is not a binary READY/NOT READY decision.

## Interpretation and limitations

VERIFIED applies only to the explicitly named evidence segment; it does not prove end-to-end material readiness. Missing rows are not proof of zero demand or shortage. Resolve every incomplete demand query or procurement batch before interpreting coverage as complete. Confirmed production-order date milestones come from `TRACE.MV_PP_ORDER` (`GSTRP`, `GLTRP`, `GSTRS`, `GLTRS`); do not substitute dates from `TRACE.SAP_SHOP_ORDERS`. This workflow intentionally excludes MES material issue, staging, fulfillment and MI sources. It does not prove stock eligibility, GR/reversal reconciliation, QM usage decision, UOM consistency, supply-by-need-date or PO allocation to a production order. Never interpret WANTEDDATE as ETA or infer PO allocation from material number alone.

## Safety

Every request remains bounded by the unified MES read-only query path, the per-request 500-row cap and timeout controls. This workflow does not remove those safety limits and does not schedule recurring/background checks.
