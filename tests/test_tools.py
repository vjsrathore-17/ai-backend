import re

import pytest

from app.llm.types import ToolCall
from app.tools.add_duration import AddDurationTool
from app.tools.current_datetime import CurrentDateTimeTool
from app.tools.registry import ToolRegistry


def test_datetime_tool_uses_requested_format():
    assert re.fullmatch(r"\d{4}", CurrentDateTimeTool().run(date_format="%Y"))


def test_datetime_tool_default_format():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", CurrentDateTimeTool().run())


def test_spec_matches_tool():
    spec = CurrentDateTimeTool().spec()
    assert spec.name == "get_current_datetime"
    assert spec.input_schema["properties"]["date_format"]["type"] == "string"
    assert spec.input_schema["required"] == []


def test_registry_executes_tool():
    registry = ToolRegistry([CurrentDateTimeTool()])
    result = registry.execute(ToolCall("t1", "get_current_datetime", {"date_format": "%Y"}))
    assert result.tool_call_id == "t1" and not result.is_error and len(result.content) == 4


def test_registry_reports_unknown_tool_as_error():
    result = ToolRegistry().execute(ToolCall("t1", "nope", {}))
    assert result.is_error and "Unknown tool" in result.content


def test_registry_reports_tool_failure_as_error():
    registry = ToolRegistry([CurrentDateTimeTool()])
    result = registry.execute(ToolCall("t1", "get_current_datetime", {"date_format": ""}))
    assert result.is_error and "Date Format Required" in result.content


def test_registry_rejects_duplicate_names():
    with pytest.raises(ValueError):
        ToolRegistry([CurrentDateTimeTool(), CurrentDateTimeTool()])


@pytest.mark.parametrize(
    ("start", "duration", "unit", "expected"),
    [
        ("2026-03-15", 10, "days", "2026-03-25 00:00:00"),
        ("2026-03-15 23:00:00", 2, "hours", "2026-03-16 01:00:00"),
        ("2026-03-15", -2, "weeks", "2026-03-01 00:00:00"),
        ("2026-01-31", 1, "months", "2026-02-28 00:00:00"),
        ("2026-01-15", -1, "months", "2025-12-15 00:00:00"),
        ("2024-02-29", 1, "years", "2025-02-28 00:00:00"),
    ],
)
def test_add_duration(start, duration, unit, expected):
    assert AddDurationTool().run(start, duration, unit) == expected


def test_add_duration_custom_formats():
    result = AddDurationTool().run("15/03/2026", 1, input_format="%d/%m/%Y", output_format="%A, %Y-%m-%d")
    assert result == "Monday, 2026-03-16"


@pytest.mark.parametrize(
    "arguments",
    [
        {"datetime_str": "2026-03-15", "duration": 1.5, "unit": "months"},
        {"datetime_str": "2026-03-15", "duration": 1, "unit": "fortnights"},
        {"datetime_str": "not a date", "duration": 1},
    ],
)
def test_add_duration_bad_input_is_an_error_result(arguments):
    registry = ToolRegistry([AddDurationTool()])
    assert registry.execute(ToolCall("t1", "add_duration_to_datetime", arguments)).is_error

