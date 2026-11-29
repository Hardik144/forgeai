"""Tests for Module 3 (Agent Generator) and Tool Registry (CSV, Calculator, Date, Weather)."""

from __future__ import annotations

from pathlib import Path
import pytest

from tools.calculator import CalculatorTool, SafeExpressionError, safe_calculate
from tools.csv_lookup import CSVLookupTool
from tools.current_date import CurrentDateTool
from tools.registry import get_tool_registry, select_tools_for_requirements
from tools.weather import WeatherTool


def test_weather_tool_validation_and_error_handling() -> None:
    wx = WeatherTool()
    bad = wx.run(location="")
    assert bad.ok is False
    # In offline sandbox or tiny timeout, WeatherTool returns clean ok=False error without crashing
    offline = wx.run(location="Singapore", timeout_seconds=0.001)
    assert offline.ok is False
    assert offline.error


def test_calculator_safety_and_math() -> None:
    assert safe_calculate("4 * 1450 + 200") == 6000.0
    assert safe_calculate("round(sqrt(16) + 2.5, 2)") == 6.5

    for unsafe in ["__import__('os').system('ls')", "open('/etc/passwd')", "2 ** 500", "10 / 0"]:
        with pytest.raises(SafeExpressionError):
            safe_calculate(unsafe)

    tool = CalculatorTool()
    ok_res = tool.run(expression="2 * 185")
    assert ok_res.ok is True
    assert ok_res.data["result"] == 370


def test_csv_lookup_and_current_date(tmp_path: Path) -> None:
    csv_path = tmp_path / "items.csv"
    csv_path.write_text("id,name,price\nA-10,Pump,500\nB-20,Seal,40\n", encoding="utf-8")

    csv_tool = CSVLookupTool()
    res = csv_tool.run(query="A-10", documents_dir=str(tmp_path))
    assert res.ok is True
    assert res.data["total_matches"] == 1
    assert res.data["matches"][0]["record"]["name"] == "Pump"

    date_res = CurrentDateTool().run()
    assert date_res.ok is True
    assert "local_date" in date_res.data


def test_dynamic_tool_selection_differs_by_domain() -> None:
    hr_tools, hr_why = select_tools_for_requirements(
        brief="HR assistant for leave and holiday policy questions.",
        topics=["leave policy", "holiday schedule"],
        document_inventory=[{"filename": "leave.pdf", "doc_type": "pdf", "columns": []}],
    )
    assert "csv_lookup" not in hr_tools
    assert "weather" not in hr_tools
    assert "current_date" in hr_tools
    assert "Excluded" in hr_why["weather"]

    proc_tools, _ = select_tools_for_requirements(
        brief="Procurement assistant for ship spare parts pricing and specifications.",
        topics=["spare parts", "unit price", "supplier"],
        document_inventory=[{"filename": "parts.csv", "doc_type": "csv", "columns": ["part_code", "unit_price_usd"]}],
    )
    assert "csv_lookup" in proc_tools
    assert "calculator" in proc_tools
    assert "weather" not in proc_tools

    # Registry enforces allowed_tools
    reg = get_tool_registry()
    blocked = reg.execute("weather", allowed_tools=proc_tools, location="Singapore")
    assert blocked.ok is False
