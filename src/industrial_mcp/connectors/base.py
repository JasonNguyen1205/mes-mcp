from __future__ import annotations

from abc import ABC, abstractmethod


class Connector(ABC):
    """Base interface for industrial integrations."""

    @abstractmethod
    def ping(self) -> bool:
        raise NotImplementedError

