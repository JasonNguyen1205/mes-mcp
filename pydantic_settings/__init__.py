from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class BaseSettings(BaseModel):
    """Minimal local compatibility shim for fastmcp's settings import."""

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)


def SettingsConfigDict(**kwargs: Any) -> dict[str, Any]:
    return dict(kwargs)

