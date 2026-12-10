from __future__ import annotations

from pydantic import BaseModel, Field

from ..bundles import ToolBundle
from ..config import AppSettings
from ..models.library import ToolDescriptor
from ..tool_metadata import register_tool


class TraceabilityQuery(BaseModel):
    lot_number: str = Field(description="Lot or batch identifier.")
    material_code: str | None = Field(
        default=None, description="Optional material or SKU code."
    )


class TraceabilityRecord(BaseModel):
    lot_number: str = Field(description="Lot or batch identifier.")
    station: str = Field(description="Station or machine name.")
    timestamp: str = Field(description="ISO 8601 event timestamp.")


def build_traceability_stub(query: TraceabilityQuery) -> list[TraceabilityRecord]:
    """Placeholder for future traceability data access."""

    return [
        TraceabilityRecord(
            lot_number=query.lot_number,
            station="unconfigured",
            timestamp="1970-01-01T00:00:00Z",
        )
    ]


def build_traceability_bundle() -> ToolBundle:
    tools = (
        ToolDescriptor(
            name="preview_traceability",
            namespace="traceability",
            description="Return a stub traceability record for a lot number.",
            tags=["traceability", "mes", "industrial"],
        ),
    )

    def register(server, settings: AppSettings, library) -> None:
        @register_tool(server,
            name="preview_traceability",
            description="Return a stub traceability record for a lot number.",
        )
        def preview_traceability(
            lot_number: str,
            material_code: str | None = None,
        ) -> list[dict[str, str | None]]:
            query = TraceabilityQuery(
                lot_number=lot_number,
                material_code=material_code,
            )
            return [record.model_dump() for record in build_traceability_stub(query)]

    return ToolBundle(
        name="traceability",
        description="Traceability preview tools.",
        tools=tools,
        register=register,
    )
