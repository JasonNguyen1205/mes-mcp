from __future__ import annotations

from pydantic import BaseModel, Field


class ServerInfo(BaseModel):
    name: str = Field(description="Server name.")
    version: str = Field(description="Server version.")
    environment: str = Field(description="Runtime environment name.")
    library_name: str = Field(description="Tool library name.")
    library_namespace: str = Field(description="Tool library namespace.")


class ErrorResponse(BaseModel):
    code: str = Field(description="Machine-readable error code.")
    message: str = Field(description="Human-readable error message.")
