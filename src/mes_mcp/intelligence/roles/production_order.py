"""Internal runtime role for Production Order evidence retrieval.

Wraps an injected (order_no, part_no) -> dict callable so that
MESIntelligenceService.execute() can dispatch the order_report branch
through a typed adapter without duplicating schema logic or registering
a new public tool.

The caller is responsible for all error handling; this role re-raises
unhandled exceptions intact.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    pass  # avoid circular imports at runtime


# Provenance tuple shared with service.py -- order_report branch.
# DO NOT modify; must remain identical to the literal in service.py.
_ORDER_REPORT_PROVENANCE: tuple[str, ...] = (
    "TRACE.MV_PP_ORDER",
    "TRACE.SHOP_ORDER_HISTORY",
    "TRACE.SAP_OPERATION_LIST",
    "TRACE.ROUTING",
    "TRACE.ROUTING_STATION",
    "TRACE.LINK_ORDER_PCB",
    "TRACE.DATA_*",
    "TRACE.FINISHED_GOOD_PS",
)


class ProductionOrderRole:
    """Adapter that invokes the injected report callable with validated args.

    Parameters are forwarded as-is; no validation or coercion is applied here.
    All uncertainty, coverage, and graph construction remains the service's
    responsibility.
    """

    role_id: str = "production_order"
    supports_intent: str = "order_report"
    provenance: tuple[str, ...] = _ORDER_REPORT_PROVENANCE

    def __init__(
        self,
        report: Callable[[str, str | None], dict[str, Any]],
    ) -> None:
        self._report = report  # type: ignore[type-arg]

    def invoke(self, order_no: str, part_no: str | None) -> dict[str, Any]:
        """Call the wrapped report callable and return raw data."""
        return self._report(order_no, part_no)
