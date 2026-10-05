from __future__ import annotations

from pydantic import BaseModel, Field

from .common import ServerInfo
from .library import LibraryManifest


class HealthCheckResult(BaseModel):
    status: str = Field(description="Overall health status.")
    service: ServerInfo = Field(description="Server identity.")
    library: LibraryManifest = Field(description="Tool library manifest.")
    transport: str = Field(description="Configured transport.")
