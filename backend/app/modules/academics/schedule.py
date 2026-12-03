"""Planned release pace (SPEC FIX-25): one lesson per scheduled session since start_date."""

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

TASHKENT = ZoneInfo("Asia/Tashkent")


def _slots(schedule: list[dict[str, Any]]) -> list[tuple[int, time]]:
    return [(int(s["weekday"]), time.fromisoformat(str(s["start_time"]))) for s in schedule]


def sessions_held(
    schedule: list[dict[str, Any]],
    start_date: date,
    end_date: date | None,
    now: datetime | None = None,
) -> int:
    """Scheduled sessions that have started by `now` (local Tashkent time)."""
    slots = _slots(schedule)
    if not slots:
        return 0
    local_now = (now or datetime.now(TASHKENT)).astimezone(TASHKENT)
    today = local_now.date()
    last = min(today, end_date) if end_date else today
    if last < start_date:
        return 0

    per_weekday: dict[int, list[time]] = {}
    for weekday, start in slots:
        per_weekday.setdefault(weekday, []).append(start)

    # A group runs for months, so walking the days is cheap and easy to verify.
    now_time = local_now.time().replace(tzinfo=None)
    count = 0
    day = start_date
    while day <= last:
        for start in per_weekday.get(day.isoweekday(), ()):
            if day < today or start <= now_time:
                count += 1
        day += timedelta(days=1)
    return count


def schedule_to_json(slots: list[Any]) -> list[dict[str, Any]]:
    """Pydantic ScheduleSlot list -> JSONB-friendly dicts, sorted by weekday and time."""
    data = [
        {
            "weekday": s.weekday,
            "start_time": s.start_time.strftime("%H:%M"),
            "duration_minutes": s.duration_minutes,
        }
        for s in slots
    ]
    return sorted(data, key=lambda d: (d["weekday"], d["start_time"]))


def scheduled_dates(schedule: list[dict[str, Any]], first: date, last: date) -> list[date]:
    """Calendar days in [first, last] that have at least one scheduled session."""
    weekdays = {weekday for weekday, _ in _slots(schedule)}
    days: list[date] = []
    day = first
    while day <= last:
        if day.isoweekday() in weekdays:
            days.append(day)
        day += timedelta(days=1)
    return days
