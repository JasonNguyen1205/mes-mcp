from __future__ import annotations

from typing import Any

from ..bundles import ToolBundle
from ..models.library import ToolDescriptor
from ..workers import (
    KanbanEvidenceWorker,
    MESIntelligenceWorker,
    MESLearningWorker,
    MaterialReadinessWorker,
)
from ..workers.collectors import (
    KanbanEvidenceCollector,
    KanbanLayoutEvidenceCollector,
    MaterialReadinessEvidenceCollector,
)
from ..workers.store import WorkerRunStore, execute_persisted


def build_workers_bundle() -> ToolBundle:
    descriptors = (
        ToolDescriptor(
            name="mes_intelligence_worker",
            namespace="mes_workers",
            description=(
                "Run governed MES semantic intelligence with evidence graph, contradictions, "
                "coverage and confidence; read-only. Optional request_id enables durable "
                "idempotent replay."
            ),
            tags=["mes", "intelligence", "worker"],
        ),
        ToolDescriptor(
            name="kanban_evidence_worker",
            namespace="mes_workers",
            description=(
                "Validate supplied complete MES demand/layout evidence and build review-only "
                "Kanban candidates; never creates cards or fulfills materials. Optional "
                "request_id enables durable idempotent replay."
            ),
            tags=["mes", "kanban", "evidence", "worker"],
        ),
        ToolDescriptor(
            name="mes_learning_worker",
            namespace="mes_workers",
            description=(
                "Prepare evidence-backed MES learning candidates/questions; requires human "
                "approval and never auto-promotes canonical knowledge. Optional request_id "
                "enables durable idempotent replay."
            ),
            tags=["mes", "learning", "worker"],
        ),
        ToolDescriptor(
            name="material_readiness_worker",
            namespace="mes_workers",
            description=(
                "Evaluate material readiness from a supplied complete evidence packet; no live "
                "SAP/MES queries and no production writes. Optional request_id enables durable "
                "idempotent replay."
            ),
            tags=["mes", "material-readiness", "worker"],
        ),
        ToolDescriptor(
            name="kanban_evidence_collector",
            namespace="mes_workers",
            description=(
                "Collect exact-order SAP RESB component demand and MES Line Control layout/"
                "equipment evidence through fixed-purpose Local Cline bridges via LiteLLM. "
                "Prepares worker input but leaves destination mapping UNVERIFIED."
            ),
            tags=["mes", "kanban", "sap", "evidence", "read-only"],
        ),
        ToolDescriptor(
            name="kanban_layout_evidence_collector",
            namespace="mes_workers",
            description=(
                "Collect bounded MES Line Control layout and order equipment-plan evidence "
                "through the authenticated Local Cline bridge via LiteLLM. Does not infer "
                "destination mappings or create Kanban cards."
            ),
            tags=["mes", "kanban", "layout", "evidence", "read-only"],
        ),
        ToolDescriptor(
            name="material_readiness_evidence_collector",
            namespace="mes_workers",
            description=(
                "Collect bounded exact-order SAP RESB demand and candidate-procurement evidence "
                "through the authenticated Local Cline bridge via LiteLLM. This is evidence "
                "collection only; it never declares material READY or SHORTAGE."
            ),
            tags=["mes", "material-readiness", "sap", "evidence", "read-only"],
        ),
    )

    def register(server, settings, library) -> None:
        is_test_environment = getattr(settings, "environment", "") == "test"
        run_store = WorkerRunStore(ephemeral=is_test_environment)
        if is_test_environment:
            def disabled_test_bridge(tool_name, arguments):
                raise RuntimeError("live fixed-purpose bridge calls are disabled in tests")

            readiness_collector = MaterialReadinessEvidenceCollector(
                caller=disabled_test_bridge
            )
            kanban_layout_collector = KanbanLayoutEvidenceCollector(
                caller=disabled_test_bridge
            )
            kanban_collector = KanbanEvidenceCollector(caller=disabled_test_bridge)
        else:
            readiness_collector = MaterialReadinessEvidenceCollector()
            kanban_layout_collector = KanbanLayoutEvidenceCollector()
            kanban_collector = KanbanEvidenceCollector()

        @server.tool(name="mes_intelligence_worker", description=descriptors[0].description)
        def mes_intelligence_worker(
            question: str,
            order_no: str | None = None,
            part_no: str | None = None,
            serial: str | None = None,
            station: str | None = None,
            request_id: str | None = None,
        ) -> dict[str, Any]:
            request = {
                "question": question,
                "order_no": order_no,
                "part_no": part_no,
                "serial": serial,
                "station": station,
            }
            return execute_persisted(
                run_store,
                worker="mes_intelligence",
                request_id=request_id,
                request=request,
                execute=lambda: MESIntelligenceWorker().run(**request),
            )

        @server.tool(name="kanban_evidence_worker", description=descriptors[1].description)
        def kanban_evidence_worker(
            order_identity: dict[str, Any],
            source_evidence: dict[str, Any],
            material_requirements: list[dict[str, Any]],
            request_id: str | None = None,
        ) -> dict[str, Any]:
            request = {
                "order_identity": order_identity,
                "source_evidence": source_evidence,
                "material_requirements": material_requirements,
            }
            return execute_persisted(
                run_store,
                worker="kanban_evidence",
                request_id=request_id,
                request=request,
                execute=lambda: KanbanEvidenceWorker().run(**request),
            )

        @server.tool(name="mes_learning_worker", description=descriptors[2].description)
        def mes_learning_worker(
            topic: str,
            evidence: list[dict[str, Any]],
            observation: str | None = None,
            confidence: str = "medium",
            why_it_matters: str | None = None,
            proposed_knowledge_target: str | None = None,
            case_ids: list[str] | None = None,
            counterexample_present: bool = False,
            request_id: str | None = None,
        ) -> dict[str, Any]:
            request = {
                "topic": topic,
                "evidence": evidence,
                "observation": observation,
                "confidence": confidence,
                "why_it_matters": why_it_matters,
                "proposed_knowledge_target": proposed_knowledge_target,
                "case_ids": case_ids,
                "counterexample_present": counterexample_present,
            }
            return execute_persisted(
                run_store,
                worker="mes_learning",
                request_id=request_id,
                request=request,
                execute=lambda: MESLearningWorker().run(**request),
            )

        @server.tool(name="material_readiness_worker", description=descriptors[3].description)
        def material_readiness_worker(
            order_no: str,
            material_no: str,
            demand_qty: float | None,
            eligible_supply_qty: float | None,
            uom: str | None,
            need_date_covered: bool | None,
            available_qty: float | None = None,
            allocated_qty: float | None = None,
            issued_qty: float | None = None,
            gates: dict[str, dict[str, Any]] | None = None,
            request_id: str | None = None,
        ) -> dict[str, Any]:
            request = {
                "order_no": order_no,
                "material_no": material_no,
                "demand_qty": demand_qty,
                "eligible_supply_qty": eligible_supply_qty,
                "uom": uom,
                "need_date_covered": need_date_covered,
                "available_qty": available_qty,
                "allocated_qty": allocated_qty,
                "issued_qty": issued_qty,
                "gates": gates or {},
            }
            return execute_persisted(
                run_store,
                worker="material_readiness",
                request_id=request_id,
                request=request,
                execute=lambda: MaterialReadinessWorker().run(**request),
            )

        @server.tool(
            name="kanban_evidence_collector",
            description=descriptors[4].description,
        )
        def kanban_evidence_collector(
            contract: str,
            order_no: str,
            part_no: str,
            plant: str | None = None,
            release_no: str | None = None,
            sequence_no: str | None = None,
            demand_limit: int = 200,
            layout_limit: int = 500,
            request_id: str | None = None,
        ) -> dict[str, Any]:
            request = {
                "contract": contract,
                "order_no": order_no,
                "part_no": part_no,
                "plant": plant,
                "release_no": release_no,
                "sequence_no": sequence_no,
                "demand_limit": demand_limit,
                "layout_limit": layout_limit,
            }
            return execute_persisted(
                run_store,
                worker="kanban_evidence_collector",
                request_id=request_id,
                request=request,
                execute=lambda: kanban_collector.collect(**request),
                execute_checkpointed=lambda record: kanban_collector.collect(
                    **request, checkpoint=record
                ),
            )

        @server.tool(
            name="kanban_layout_evidence_collector",
            description=descriptors[5].description,
        )
        def kanban_layout_evidence_collector(
            order_no: str,
            part_no: str,
            limit: int = 500,
            request_id: str | None = None,
        ) -> dict[str, Any]:
            request = {"order_no": order_no, "part_no": part_no, "limit": limit}
            return execute_persisted(
                run_store,
                worker="kanban_layout_evidence_collector",
                request_id=request_id,
                request=request,
                execute=lambda: kanban_layout_collector.collect(**request),
                execute_checkpointed=lambda record: kanban_layout_collector.collect(
                    **request, checkpoint=record
                ),
            )

        @server.tool(
            name="material_readiness_evidence_collector",
            description=descriptors[6].description,
        )
        def material_readiness_evidence_collector(
            order_no: str,
            plant: str | None = None,
            limit: int = 200,
            request_id: str | None = None,
        ) -> dict[str, Any]:
            request = {"order_no": order_no, "plant": plant, "limit": limit}
            return execute_persisted(
                run_store,
                worker="material_readiness_evidence_collector",
                request_id=request_id,
                request=request,
                execute=lambda: readiness_collector.collect(**request),
                execute_checkpointed=lambda record: readiness_collector.collect(
                    **request, checkpoint=record
                ),
            )

    return ToolBundle(
        name="mes_workers",
        description=(
            "Four governed MES/MOM workers for intelligence, Kanban evidence, learning and "
            "material readiness, plus combined Kanban, Kanban layout and Material Readiness collectors."
        ),
        tools=descriptors,
        register=register,
    )
