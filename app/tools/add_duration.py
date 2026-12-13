from typing import Any, ClassVar

from app.tools.base import Tool
from app.tools.calendar import add_duration_to_datetime

DEFAULT_FORMAT = "%Y-%m-%d %H:%M:%S"
UNITS = ["seconds", "minutes", "hours", "days", "weeks", "months", "years"]


class AddDurationTool(Tool):
    name = "add_duration_to_datetime"
    description = (
        "Adds a duration to a date or datetime and returns the result. Use a negative "
        "duration to subtract. Use it for any date arithmetic, such as the date 90 days "
        "from now or 3 months ago. If the starting point is today or now, call "
        "get_current_datetime first."
    )
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "datetime_str": {
                "type": "string",
                "description": (
                    "Starting date, in ISO format such as '2026-03-15' or "
                    "'2026-03-15 14:30:00', unless input_format is given."
                ),
            },
            "duration": {
                "type": "number",
                "description": (
                    "How much to add; negative to subtract. Must be a whole number "
                    "for months and years."
                ),
            },
            "unit": {"type": "string", "enum": UNITS, "default": "days"},
            "input_format": {
                "type": "string",
                "description": "Python strptime format of datetime_str, only if it is not ISO.",
            },
            "output_format": {
                "type": "string",
                "description": (
                    "Python strftime format for the result. Use '%A, %Y-%m-%d' to get "
                    "the day of the week too."
                ),
                "default": DEFAULT_FORMAT,
            },
        },
        "required": ["datetime_str", "duration"],
    }

    def run(
        self,
        datetime_str: str,
        duration: float,
        unit: str = "days",
        input_format: str | None = None,
        output_format: str = DEFAULT_FORMAT,
    ) -> str:
        return add_duration_to_datetime(datetime_str, duration, unit, input_format, output_format)
