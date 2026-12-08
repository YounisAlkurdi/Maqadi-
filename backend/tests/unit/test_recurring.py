"""Unit tests for pure domain recurring due calculation (Asia/Amman + month boundaries)."""

from datetime import UTC, date, datetime

from app.domain.entities import RecurringTemplate
from app.domain.enums import Cadence, Category
from app.domain.recurring import is_template_due, today_amman


def _tpl(
    *,
    cadence: Cadence,
    day_of_week: int | None = None,
    day_of_month: int | None = None,
    active: bool = True,
    last_applied_at: datetime | None = None,
) -> RecurringTemplate:
    return RecurringTemplate(
        id="tpl-1",
        household_id="hh-1",
        name="حليب",
        name_normalized="حليب",
        quantity_text=None,
        note=None,
        category=Category.DAIRY_EGGS,
        cadence=cadence,
        day_of_week=day_of_week,
        day_of_month=day_of_month,
        active=active,
        last_applied_at=last_applied_at,
        created_by_member_id="m-1",
        created_at=datetime(2026, 1, 1, 10, 0, tzinfo=UTC),
    )


def test_weekly_and_biweekly_due_and_amman_timezone() -> None:
    # 2026-12-09 is Wednesday (weekday == 2)
    wed = date(2026, 12, 9)
    assert is_template_due(_tpl(cadence=Cadence.WEEKLY, day_of_week=2), wed)
    assert not is_template_due(_tpl(cadence=Cadence.WEEKLY, day_of_week=1), wed)
    assert not is_template_due(_tpl(cadence=Cadence.WEEKLY, day_of_week=2, active=False), wed)

    # 2026-12-08T22:00:00Z is 2026-12-09 01:00 in Asia/Amman -> already applied today!
    applied_today_amman = datetime(2026, 12, 8, 22, 0, tzinfo=UTC)
    assert today_amman(applied_today_amman) == wed
    assert not is_template_due(
        _tpl(cadence=Cadence.WEEKLY, day_of_week=2, last_applied_at=applied_today_amman),
        wed,
    )

    # Weekly applied 7 days ago is due; biweekly applied 7 days ago is not, 14 days ago is due.
    seven_days_ago = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    fourteen_days_ago = datetime(2026, 11, 25, 10, 0, tzinfo=UTC)
    assert is_template_due(
        _tpl(cadence=Cadence.WEEKLY, day_of_week=2, last_applied_at=seven_days_ago),
        wed,
    )
    assert not is_template_due(
        _tpl(cadence=Cadence.BIWEEKLY, day_of_week=2, last_applied_at=seven_days_ago),
        wed,
    )
    assert is_template_due(
        _tpl(cadence=Cadence.BIWEEKLY, day_of_week=2, last_applied_at=fourteen_days_ago),
        wed,
    )


def test_monthly_due_handles_month_boundaries() -> None:
    tpl_31 = _tpl(cadence=Cadence.MONTHLY, day_of_month=31)
    # Non-leap Feb 2026 -> clamped to 28
    assert is_template_due(tpl_31, date(2026, 2, 28))
    assert not is_template_due(tpl_31, date(2026, 2, 27))
    # Leap Feb 2024 -> clamped to 29
    assert is_template_due(tpl_31, date(2024, 2, 29))
    assert not is_template_due(tpl_31, date(2024, 2, 28))
    # April -> clamped to 30
    assert is_template_due(tpl_31, date(2026, 4, 30))

    # Applied in Jan -> due in Feb on 28th
    jan_applied = datetime(2026, 1, 31, 10, 0, tzinfo=UTC)
    assert is_template_due(
        _tpl(cadence=Cadence.MONTHLY, day_of_month=31, last_applied_at=jan_applied),
        date(2026, 2, 28),
    )
