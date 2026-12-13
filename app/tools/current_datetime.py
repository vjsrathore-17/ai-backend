from typing import Any, ClassVar

from app.tools.base import Tool
from app.tools.calendar import get_current_datetime

DEFAULT_FORMAT = "%Y-%m-%d %H:%M:%S"


class CurrentDateTimeTool(Tool):
    name = "get_current_datetime"
    description = (
        "Returns the current date and time on the server as text, formatted with a "
        "Python strftime format string. Use it whenever the answer depends on the "
        "current date or time, such as today's date, the day of the week or the time now."
    )
    input_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "date_format": {
                "type": "string",
                "description": (
                    "Python strftime format for the result, for example '%Y-%m-%d' for "
                    "the date only or '%H:%M' for the time only. Defaults to "
                    "'%Y-%m-%d %H:%M:%S'."
                ),
                "default": DEFAULT_FORMAT,
            },
        },
        "required": [],
    }

    def run(self, date_format: str = DEFAULT_FORMAT) -> str:
        return get_current_datetime(date_format)
