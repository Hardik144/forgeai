"""Current date and time utility tool."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tools.base import BaseTool, ToolResult


class CurrentDateTool(BaseTool):
    """Returns the actual current local and UTC date/time."""

    name = "current_date"
    description = "Return the current date, day of week, year, and UTC timestamp."
    parameters_schema = {}

    def run(self, **_: Any) -> ToolResult:
        local_now = datetime.now().astimezone()
        utc_now = datetime.now(timezone.utc)
        payload = {
            "local_date": local_now.strftime("%Y-%m-%d"),
            "local_datetime": local_now.isoformat(),
            "utc_datetime": utc_now.isoformat(),
            "weekday": local_now.strftime("%A"),
            "year": local_now.year,
        }
        return ToolResult(
            tool_name=self.name,
            ok=True,
            data=payload,
            summary=f"Current date is {payload['local_date']} ({payload['weekday']}).",
            source="system_clock",
        )
