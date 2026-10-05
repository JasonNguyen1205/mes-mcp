from __future__ import annotations

from dataclasses import dataclass

from .base import Connector


@dataclass(slots=True)
class OpcUaConnector(Connector):
    endpoint: str

    def ping(self) -> bool:
        return True

