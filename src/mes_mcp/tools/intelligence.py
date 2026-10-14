from __future__ import annotations

from typing import Any

from ..bundles import ToolBundle
from ..intelligence.models import IntelligenceRequest
from ..intelligence.service import MESIntelligenceService
from ..models.library import ToolDescriptor


def build_intelligence_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="mes_intelligence_report",
            namespace="mes_intelligence",
            description=(
                "High-level deterministic MES Intelligence orchestration. Resolves intent/entities, "
                "builds an evidence plan, calls existing read-only MES semantic capabilities, and returns "
                "provenance plus explicit uncertainty. Never treats PART_NO or planning alone as production proof."
            ),
            tags=["mes", "intelligence", "semantic", "evidence", "orchestration", "report"],
        ),
    )

    def register(server, settings, library) -> None:
        @server.tool(
            name="mes_intelligence_report",
            description=(
                "Run the P7 MES Intelligence semantic workflow. Provide a natural-language question and "
                "optional order_no, part_no, serial, or station hints. The workflow is deterministic and read-only."
            ),
        )
        def mes_intelligence_report(
            question: str,
            order_no: str | None = None,
            part_no: str | None = None,
            serial: str | None = None,
            station: str | None = None,
        ) -> dict[str, Any]:
            request = IntelligenceRequest(
                question=question,
                order_no=order_no,
                part_no=part_no,
                serial=serial,
                station=station,
            )
            return MESIntelligenceService().execute(request).as_dict()

    return ToolBundle(
        name="mes_intelligence",
        description="P7 semantic orchestration and evidence-backed MES Intelligence reports.",
        tools=tools,
        register=register,
    )
