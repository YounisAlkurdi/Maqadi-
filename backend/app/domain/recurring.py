"""Pure domain due-date calculation for recurring item templates (stdlib + domain only)."""

import calendar
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.entities import RecurringTemplate
from app.domain.enums import Cadence

try:
    AMMAN_TZ: ZoneInfo | timezone = ZoneInfo("Asia/Amman")
except ZoneInfoNotFoundError:
    # Jordan is permanently UTC+3 (fallback for Windows environments without tzdata).
    AMMAN_TZ = timezone(timedelta(hours=3))


def today_amman(now_utc: datetime) -> date:
    """Convert a timezone-aware UTC datetime to a local date in Asia/Amman."""
    return now_utc.astimezone(AMMAN_TZ).date()


def is_template_due(template: RecurringTemplate, today: date) -> bool:
    """Return True if `template` is active and due on `today` (Asia/Amman)."""
    if not template.active:
        return False

    last_date = today_amman(template.last_applied_at) if template.last_applied_at else None
    if last_date is not None and last_date >= today:
        return False

    if template.cadence == Cadence.WEEKLY:
        wd = template.day_of_week if template.day_of_week is not None else 0
        if last_date is None:
            return today.weekday() == wd
        return (today - last_date).days >= 7

    if template.cadence == Cadence.BIWEEKLY:
        wd = template.day_of_week if template.day_of_week is not None else 0
        if last_date is None:
            return today.weekday() == wd
        return (today - last_date).days >= 14

    if template.cadence == Cadence.MONTHLY:
        dom = template.day_of_month if template.day_of_month is not None else 1
        _, month_days = calendar.monthrange(today.year, today.month)
        target_day = min(max(dom, 1), month_days)
        scheduled = date(today.year, today.month, target_day)
        if last_date is None:
            return today == scheduled
        return today >= scheduled and (last_date.year, last_date.month) < (today.year, today.month)

    return False
