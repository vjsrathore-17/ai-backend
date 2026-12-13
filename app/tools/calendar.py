import calendar
from datetime import datetime, timedelta

def get_current_datetime(date_format="%Y-%m-%d %H:%M:%S"):
    if not date_format:
        raise ValueError("Date Format Required")
    return datetime.now().strftime(date_format)


def add_duration_to_datetime(
    datetime_str, duration, unit="days", input_format=None, output_format="%Y-%m-%d %H:%M:%S"
):
    """Shift a date by a duration; a negative duration goes back in time."""
    if input_format:
        start = datetime.strptime(datetime_str, input_format)
    else:
        start = datetime.fromisoformat(datetime_str)

    if unit in ("seconds", "minutes", "hours", "days", "weeks"):
        result = start + timedelta(**{unit: duration})
    elif unit in ("months", "years"):
        if duration != int(duration):
            raise ValueError(f"Duration in {unit} must be a whole number")
        months = int(duration) * (12 if unit == "years" else 1)
        year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
        month += 1
        # Jan 31 + 1 month has no Feb 31, so stop at the last day of the month.
        day = min(start.day, calendar.monthrange(year, month)[1])
        result = start.replace(year=year, month=month, day=day)
    else:
        raise ValueError(f"Unsupported unit: {unit}")

    return result.strftime(output_format)
