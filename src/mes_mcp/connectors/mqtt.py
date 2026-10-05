from __future__ import annotations

from dataclasses import dataclass

from .base import Connector


@dataclass(slots=True)
class MqttConnector(Connector):
    broker: str
    port: int = 1883

    def ping(self) -> bool:
        return True

