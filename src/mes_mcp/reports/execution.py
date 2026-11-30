"""Fail-closed runtime dispatch for typed MES/MOM report chains.

The executor is source-neutral: callers inject the handlers exposed by the
registered MES MCP tool library. It never opens database or Elasticsearch
connections itself and never enables LIVE_S4.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Mapping

from ..orchestrator import ChainPlan, ChainStatus, ChainStep, ContextEnvelope, StepStatus
from .contracts import ReportRequest, ReportResult, SourceProfile
from .orchestrator import (
    _map_step_to_profile,
    assemble_report_result,
    plan_report_chain,
)
from .agents import validate_agent_tool_access


ToolHandler = Callable[..., dict[str, Any]]


def _tool_arguments(input_spec: Mapping[str, Any]) -> dict[str, Any]:
    """Translate report filter keys to the exact MCP handler argument names."""
    aliases = {
        "ORDER_NO": "order_no",
        "PART_NO": "part_no",
        "MATERIAL": "material_no",
        "CUSTOMER_BARCODE": "barcode",
        "INTERNAL_BARCODE": "barcode",
        "BARCODE_BOX": "box_barcode",
        "BARCODE_PALETTE": "pallet_barcode",
        "LINE": "line",
        "LINE_DESCRIPTION": "line",
        "LINE_ID": "line_id",
        "LINECONTROL_ORDER_ID": "order_id",
        "STATION": "station",
        "STATION_CODE": "station",
        "PROCESS_CODE": "process",
    }
    ignored = {"entity_type", "_raw_filters"}
    args: dict[str, Any] = {}
    for key, value in input_spec.items():
        if key in ignored or value is None:
            continue
        args[aliases.get(key, key)] = value
    return args


def _step_with(
    step: ChainStep,
    *,
    status: StepStatus,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> ChainStep:
    return replace(
        step,
        status=status,
        result=result,
        error=error,
        context_out=ContextEnvelope(
            evidence_refs=(step.tool_reference,) if result else (),
            provenance_chain=(step.step_id,) if result else (),
            read_only=True,
            confidence="unknown",
            uncertainty=(error,) if error else (),
        ),
    )


def execute_report_chain(
    request: ReportRequest,
    tool_handlers: Mapping[str, ToolHandler],
    *,
    plan: ChainPlan | None = None,
) -> tuple[ChainPlan, ReportResult]:
    """Execute a planned report using explicitly injected registered MCP handlers.

    Required steps fail closed when their handler is absent, their source/tool
    pair is not authorized, a dependency failed, or the handler raises. Optional
    missing handlers are recorded as SKIPPED. Handler output must be a mapping;
    query errors must remain errors and must not be encoded as empty rows.
    """
    chain = plan or plan_report_chain(request)
    if chain.metadata.get("agent_id", "mes_orchestrator") != "mes_orchestrator":
        raise PermissionError("Report chains must execute under mes_orchestrator policy")

    completed: set[str] = set()
    failed: set[str] = set()
    executed_steps: list[ChainStep] = []

    for step in chain.steps:
        dependency_failures = [dep for dep in step.dependencies if dep not in completed]
        if dependency_failures:
            if step.optional:
                updated = _step_with(step, status=StepStatus.SKIPPED)
            else:
                error = f"Dependencies not completed: {', '.join(dependency_failures)}"
                updated = _step_with(
                    step,
                    status=StepStatus.BLOCKED,
                    result={"row_count": 0, "page_exhausted": False, "scope_complete": False},
                    error=error,
                )
                failed.add(step.step_id)
            executed_steps.append(updated)
            continue

        profile = _map_step_to_profile(step.tool_reference)
        live_s4_denied = profile == SourceProfile.LIVE_S4 and not request.live_s4_enabled
        if live_s4_denied or profile == SourceProfile.UNCLASSIFIED or not validate_agent_tool_access(
            "mes_orchestrator", profile, step.tool_reference,
        ):
            error = f"Denied source/tool pair: {profile.value}:{step.tool_reference}"
            updated = _step_with(
                step,
                status=StepStatus.BLOCKED,
                result={"row_count": 0, "page_exhausted": False, "scope_complete": False},
                error=error,
            )
            failed.add(step.step_id)
            executed_steps.append(updated)
            continue

        handler = tool_handlers.get(step.tool_reference)
        if handler is None:
            if step.optional:
                updated = _step_with(step, status=StepStatus.SKIPPED)
            else:
                error = f"No registered handler injected for {step.tool_reference}"
                updated = _step_with(
                    step,
                    status=StepStatus.BLOCKED,
                    result={"row_count": 0, "page_exhausted": False, "scope_complete": False},
                    error=error,
                )
                failed.add(step.step_id)
            executed_steps.append(updated)
            continue

        try:
            result = handler(**_tool_arguments(step.input_spec))
            if not isinstance(result, dict):
                raise TypeError(
                    f"{step.tool_reference} returned {type(result).__name__}; expected dict"
                )
            source_status = str(result.get("status", "")).strip().upper()
            if source_status in {
                "ERROR", "FAILED", "BLOCKED", "TIMEOUT", "ES_ERROR",
                "ES_DISABLED", "MISSING_SCOPE", "INVALID_FILTERS",
            }:
                error = str(result.get("error") or result.get("message") or source_status)
                updated = _step_with(
                    step,
                    status=StepStatus.FAILED,
                    result=result,
                    error=error,
                )
                failed.add(step.step_id)
            else:
                updated = _step_with(step, status=StepStatus.COMPLETED, result=result)
                completed.add(step.step_id)
        except Exception as exc:  # preserve source failure as an evidence result
            error = f"{type(exc).__name__}: {exc}"
            updated = _step_with(
                step,
                status=StepStatus.FAILED,
                result={"row_count": 0, "page_exhausted": False, "scope_complete": False},
                error=error,
            )
            failed.add(step.step_id)
        executed_steps.append(updated)

    required_failures = {
        step.step_id for step in executed_steps
        if not step.optional and step.status in (StepStatus.FAILED, StepStatus.BLOCKED)
    }
    final_status = ChainStatus.FAILED if required_failures else ChainStatus.COMPLETED
    executed_chain = replace(
        chain,
        steps=tuple(executed_steps),
        status=final_status,
        current_step_index=len(executed_steps),
        metadata={
            **chain.metadata,
            "execution": "completed",
            "required_failure_step_ids": sorted(required_failures),
            "skipped_optional_step_ids": [
                step.step_id for step in executed_steps if step.optional and step.status == StepStatus.SKIPPED
            ],
        },
    )
    return executed_chain, assemble_report_result(request, executed_chain)
