from __future__ import annotations

from typing import Any

from ..bundles import ToolBundle
from ..intelligence.models import IntelligenceRequest
from ..intelligence.service import MESIntelligenceService
from ..models.library import ToolDescriptor
from ..reports.contracts import ReportEntityType, ReportKind
from ..reports.runtime import MESMOMReportService
from .oracle_mes import _mes_rag_search


def build_intelligence_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="mes_intelligence_report",
            namespace="mes_intelligence",
            description=(
                "High-level MES Intelligence orchestration, governed MES/MOM report families including indexed PPDS history, and exact-entity "
                "lookups for customer/internal barcode, Box, Pallet, Part, Line and Shift. Read-only; SAP evidence defaults to indexed Elasticsearch. Live S/4 is available only "
                "through the fixed-purpose RESB reader on explicit per-report opt-in for exact SO-scoped Production Order "
                "or Technical/Process reports; arbitrary live S/4 SQL is not exposed by this report."
            ),
            tags=["mes", "intelligence", "semantic", "evidence", "orchestration", "report"],
        ),
    )

    def register(server, settings, library) -> None:
        @server.tool(
            name="mes_intelligence_report",
            description=(
                "Run the P7 MES Intelligence semantic workflow, a governed MES/MOM report, or an exact-entity "
                "lookup. For a structured report, set report_kind to traceability, production_order, production_health, "
                "efficiency_oee, technical_process, continuous_improvement, or ppds_history. PPDS history reports require "
                "an exact snapshot_id plus at least one exact order_no, material_no, or raw category filter. "
                "For exact barcode/Box/Pallet/Part/Line/Shift "
                "lookups, set entity_type and pass exact filters. All source calls are read-only. "
                "For this governed report, "
                "live_s4_enabled defaults false and must be set true only for an exact SO-scoped Production Order "
                "or Technical/Process report; this enables only the fixed-purpose RESB reader through the unified "
                "oracle_mes_read_only_query path, never arbitrary SQL."
            ),
        )
        def mes_intelligence_report(
            question: str,
            order_no: str | None = None,
            part_no: str | None = None,
            serial: str | None = None,
            station: str | None = None,
            report_kind: str | None = None,
            entity_type: str | None = None,
            filters: dict[str, str] | None = None,
            date_from: str | None = None,
            date_to: str | None = None,
            shift: str | None = None,
            live_s4_enabled: bool = False,
        ) -> dict[str, Any]:
            if report_kind is not None and entity_type is not None:
                raise ValueError("report_kind and entity_type are mutually exclusive")
            if report_kind is None and entity_type is None and filters:
                raise ValueError("filters require an explicit entity_type when report_kind is not set")
            if report_kind is not None:
                report_filters = dict(filters or {})
                for key, value in (
                    ("order_no", order_no), ("part_no", part_no),
                    ("internal_barcode", serial), ("station", station),
                ):
                    if value and key not in report_filters:
                        report_filters[key] = value
                kind = ReportKind(report_kind)
                if kind == ReportKind.PPDS_HISTORY:
                    knowledge_context = []
                else:
                    knowledge = _mes_rag_search(
                        f"{kind.value} {question} " + " ".join(f"{k} {v}" for k, v in report_filters.items()),
                        limit=12,
                    )
                    knowledge_context = [
                        {"source": item["source"], "section": item["section"], "score": item["score"], "text": item["text"]}
                        for item in knowledge["results"]
                    ]
                return MESMOMReportService().execute(
                    report_kind=kind,
                    objective=question,
                    filters=report_filters,
                    date_from=date_from,
                    date_to=date_to,
                    shift=shift,
                    knowledge_context=knowledge_context,
                    live_s4_enabled=live_s4_enabled,
                )

            if entity_type is not None:
                entity = ReportEntityType(entity_type)
                entity_filters = dict(filters or {})
                for key, value in (
                    ("order_no", order_no), ("part_no", part_no),
                    ("internal_barcode", serial), ("station", station),
                ):
                    if value and key not in entity_filters:
                        entity_filters[key] = value
                knowledge_context: list[dict[str, Any]] = []
                if entity not in (ReportEntityType.INTERNAL_BARCODE, ReportEntityType.BOX, ReportEntityType.PALLET):
                    knowledge = _mes_rag_search(
                        f"{entity.value} {question} " + " ".join(f"{k} {v}" for k, v in entity_filters.items()),
                        limit=12,
                    )
                    knowledge_context = [
                        {"source": item["source"], "section": item["section"], "score": item["score"], "text": item["text"]}
                        for item in knowledge["results"]
                    ]
                return MESMOMReportService().execute_entity(
                    entity_type=entity,
                    objective=question,
                    filters=entity_filters,
                    date_from=date_from,
                    date_to=date_to,
                    shift=shift,
                    knowledge_context=knowledge_context,
                )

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
