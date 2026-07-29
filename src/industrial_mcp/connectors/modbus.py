from __future__ import annotations

from dataclasses import dataclass

from .base import Connector


@dataclass(slots=True)
class ModbusConnector(Connector):
    host: str
    port: int = 502

    def ping(self) -> bool:
        return True

