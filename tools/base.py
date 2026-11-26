"""Base abstractions for ForgeAI tools."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """Normalized execution output returned by any ForgeAI tool."""

    tool_name: str
    ok: bool
    data: Any = None
    summary: str = ""
    error: str = ""
    source: str = ""


class BaseTool(ABC):
    """Abstract base class for pluggable ForgeAI tools."""

    name: str
    description: str
    parameters_schema: dict[str, Any] = {}

    @abstractmethod
    def run(self, **kwargs: Any) -> ToolResult:
        """Execute the tool with validated arguments."""
        raise NotImplementedError
