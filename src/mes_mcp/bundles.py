from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastmcp import FastMCP

from .config import AppSettings
from .models.library import ToolDescriptor


@dataclass(frozen=True, slots=True)
class ToolBundle:
    name: str
    description: str
    tools: tuple[ToolDescriptor, ...]
    register: Callable[[FastMCP, AppSettings, "ToolLibrary"], None]

