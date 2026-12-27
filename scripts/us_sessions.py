"""US core equity sessions. See docs/daily-prices.md for dated NYSE notices."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


NEW_YORK = ZoneInfo("America/New_York")
# Observed closures, including the January 9, 2025 national day of mourning.
CLOSED = {
    2024: "0101 0115 0219 0329 0527 0619 0704 0902 1128 1225".split(),
    2025: "0101 0109 0120 0217 0418 0526 0619 0704 0901 1127 1225".split(),
    2026: "0101 0119 0216 0403 0525 0619 0703 0907 1126 1225".split(),
    2027: "0101 0118 0215 0326 0531 0618 0705 0906 1125 1224".split(),
    2028: "0117 0221 0414 0529 0619 0704 0904 1123 1225".split(),
}
EARLY = {
    "2024-07-03", "2024-11-29", "2024-12-24",
    "2025-07-03", "2025-11-28", "2025-12-24",
    "2026-11-27", "2026-12-24", "2027-11-26", "2028-07-03", "2028-11-24",
}


def close_time(day):
    return datetime.combine(day, time(13 if str(day) in EARLY else 16), NEW_YORK)


def scheduled_sessions(start: date, end: date):
    """Scheduled core sessions, including future dates within calendar coverage."""
    day = start
    while day <= end:
        if day.year not in CLOSED:
            raise ValueError("US session calendar covers 2024 through 2028")
        if day.weekday() < 5 and day.strftime("%m%d") not in CLOSED[day.year]:
            yield day
        day += timedelta(days=1)


def sessions(start: date, as_of: date, cutoff: datetime):
    if cutoff.utcoffset() is None or not start <= as_of <= cutoff.astimezone(NEW_YORK).date():
        raise ValueError("expected start <= as-of <= New York collection date")
    days = [str(day) for day in scheduled_sessions(start, as_of) if close_time(day) <= cutoff]
    if not days:
        raise ValueError("no completed US sessions in requested window")
    return days
