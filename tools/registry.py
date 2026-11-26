"""Dynamic tool registry and requirement-driven tool selector."""

from __future__ import annotations

import re
from typing import Any

from tools.base import BaseTool, ToolResult
from tools.calculator import CalculatorTool
from tools.csv_lookup import CSVLookupTool
from tools.current_date import CurrentDateTool
from tools.weather import WeatherTool


class ToolRegistry:
    """Central registry of available ForgeAI tools."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}
        self.register(CSVLookupTool())
        self.register(CalculatorTool())
        self.register(WeatherTool())
        self.register(CurrentDateTool())

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters_schema": tool.parameters_schema,
            }
            for tool in self._tools.values()
        ]

    def execute(self, name: str, allowed_tools: list[str] | None = None, **kwargs: Any) -> ToolResult:
        if allowed_tools is not None and name not in allowed_tools:
            return ToolResult(
                tool_name=name,
                ok=False,
                error=f"Tool '{name}' is not enabled for this agent.",
            )
        tool = self.get(name)
        if tool is None:
            return ToolResult(tool_name=name, ok=False, error=f"Unknown tool '{name}'.")
        return tool.run(**kwargs)


def select_tools_for_requirements(
    brief: str,
    topics: list[str],
    document_inventory: list[dict[str, Any]],
    tool_requirements: list[str] | None = None,
) -> tuple[list[str], dict[str, str]]:
    """
    Dynamically select ONLY relevant tools based on brief, requirements, and uploaded documents.
    Never attaches all tools blindly.
    """
    combined_text = " ".join([brief, *topics, *(tool_requirements or [])]).lower()
    extensions = {str(d.get("doc_type", "")).lower() for d in document_inventory}
    filenames = " ".join(str(d.get("filename", "")).lower() for d in document_inventory)
    columns = " ".join(
        col.lower() for d in document_inventory for col in (d.get("columns") or [])
    )

    selected: list[str] = []
    rationale: dict[str, str] = {}

    # 1. CSV Lookup: enabled only if CSV documents exist or structured catalogue search is required.
    has_csv = "csv" in extensions or ".csv" in filenames
    wants_catalogue = bool(re.search(r"\b(catalogue|catalog|inventory|sku|part\s*number|parts\s*list|spreadsheet|table)\b", combined_text))
    if has_csv:
        selected.append("csv_lookup")
        rationale["csv_lookup"] = "Included: CSV tabular documents are present in the corpus and require structured row lookup."
    elif wants_catalogue:
        rationale["csv_lookup"] = "Excluded: Catalogue/table lookup mentioned, but no CSV files were uploaded."
    else:
        rationale["csv_lookup"] = "Excluded: No CSV files or structured tabular catalogue lookup required."

    # 2. Calculator: enabled if pricing, cost, quantity, budget, threshold math, or explicit calculation is needed.
    wants_calc = bool(
        re.search(
            r"\b(price|cost|budget|quote|quotation|quantity|total|calculate|calculation|margin|discount|threshold|lead\s*time|unit\s*price|procurement|spare\s*parts)\b",
            combined_text + " " + columns,
        )
    )
    if wants_calc:
        selected.append("calculator")
        rationale["calculator"] = "Included: Domain involves quantities, pricing, thresholds, or cost/lead-time calculations."
    else:
        rationale["calculator"] = "Excluded: Requirements focus on policy/text interpretation without numerical computation."

    # 3. Current Date: enabled when schedules, holidays, deadlines, lead times, or time-sensitive eligibility are relevant.
    wants_date = bool(
        re.search(
            r"\b(holiday|calendar|schedule|deadline|notice\s*period|lead\s*time|delivery|today|current\s*date|annual|expiry|validity|attendance)\b",
            combined_text,
        )
    )
    if wants_date:
        selected.append("current_date")
        rationale["current_date"] = "Included: Queries may reference current dates, holiday schedules, deadlines, or lead times."
    else:
        rationale["current_date"] = "Excluded: No time-sensitive or calendar-date dependency detected."

    # 4. Weather (Open-Meteo): enabled ONLY when meteorological/weather/climate needs are explicitly requested.
    wants_weather = bool(
        re.search(r"\b(weather|forecast|temperature|rain|wind|storm|climate|meteorolog)\b", combined_text)
    )
    if wants_weather:
        selected.append("weather")
        rationale["weather"] = "Included: Business requirement explicitly mentions weather or meteorological forecasts."
    else:
        rationale["weather"] = "Excluded: No weather or meteorological capability requested in the brief."

    return selected, rationale


_DEFAULT_REGISTRY = ToolRegistry()


def get_tool_registry() -> ToolRegistry:
    return _DEFAULT_REGISTRY
