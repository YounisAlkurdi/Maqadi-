"""Use cases for recurring item templates (no background cron/worker)."""

import uuid
from dataclasses import replace

from app.application.items import build_item_event, validate_item_name, validate_item_note
from app.domain.entities import Item, Member, RecurringTemplate
from app.domain.enums import Cadence, Category, ItemSource, ItemStatus, Urgency
from app.domain.errors import ForbiddenError, NotFoundError, ValidationError
from app.domain.normalize import normalize_ar
from app.domain.permissions import Action, can
from app.domain.ports import Clock, EventBus, ItemRepo, RecurringTemplateRepo
from app.domain.recurring import is_template_due, today_amman

_UNSET = object()


def _validate_schedule(
    cadence: Cadence, day_of_week: int | None, day_of_month: int | None
) -> tuple[int | None, int | None]:
    if cadence in (Cadence.WEEKLY, Cadence.BIWEEKLY):
        wd = 0 if day_of_week is None else day_of_week
        if not (0 <= wd <= 6):
            raise ValidationError("يوم الأسبوع يجب أن يكون بين 0 و 6")
        return wd, None
    dom = 1 if day_of_month is None else day_of_month
    if not (1 <= dom <= 31):
        raise ValidationError("يوم الشهر يجب أن يكون بين 1 و 31")
    return None, dom


class ListRecurringTemplates:
    """List all recurring templates for a household."""

    def __init__(self, template_repo: RecurringTemplateRepo) -> None:
        self._template_repo = template_repo

    async def execute(self, *, household_id: str) -> list[RecurringTemplate]:
        return await self._template_repo.list_by_household(household_id)


class CreateRecurringTemplate:
    """Create a recurring item template."""

    def __init__(self, template_repo: RecurringTemplateRepo, clock: Clock) -> None:
        self._template_repo = template_repo
        self._clock = clock

    async def execute(
        self,
        *,
        household_id: str,
        actor: Member,
        name: str,
        quantity_text: str | None = None,
        note: str | None = None,
        category: Category = Category.OTHER,
        cadence: Cadence = Cadence.WEEKLY,
        day_of_week: int | None = None,
        day_of_month: int | None = None,
    ) -> RecurringTemplate:
        if not can(actor, Action.MANAGE_RECURRING):
            raise ForbiddenError("لا تملك صلاحية إدارة الأغراض المتكررة")
        clean_name = validate_item_name(name)
        norm = normalize_ar(clean_name)
        if not norm:
            raise ValidationError("Item name cannot be empty")
        wd, dom = _validate_schedule(cadence, day_of_week, day_of_month)
        now = self._clock.now()
        tpl = RecurringTemplate(
            id=str(uuid.uuid4()),
            household_id=household_id,
            name=clean_name,
            name_normalized=norm,
            quantity_text=quantity_text.strip()
            if quantity_text and quantity_text.strip()
            else None,
            note=validate_item_note(note),
            category=category,
            cadence=cadence,
            day_of_week=wd,
            day_of_month=dom,
            active=True,
            last_applied_at=None,
            created_by_member_id=actor.id,
            created_at=now,
        )
        return await self._template_repo.create(tpl)


class UpdateRecurringTemplate:
    """Update or pause/resume a recurring item template."""

    def __init__(self, template_repo: RecurringTemplateRepo) -> None:
        self._template_repo = template_repo

    async def execute(
        self,
        *,
        household_id: str,
        actor: Member,
        template_id: str,
        name: str | object = _UNSET,
        quantity_text: str | None | object = _UNSET,
        note: str | None | object = _UNSET,
        category: Category | object = _UNSET,
        cadence: Cadence | object = _UNSET,
        day_of_week: int | None | object = _UNSET,
        day_of_month: int | None | object = _UNSET,
        active: bool | object = _UNSET,
    ) -> RecurringTemplate:
        if not can(actor, Action.MANAGE_RECURRING):
            raise ForbiddenError("لا تملك صلاحية إدارة الأغراض المتكررة")
        existing = await self._template_repo.get_by_id(household_id, template_id)
        if existing is None:
            raise NotFoundError("Template not found")

        new_name = existing.name
        new_norm = existing.name_normalized
        if name is not _UNSET:
            assert isinstance(name, str)
            new_name = validate_item_name(name)
            new_norm = normalize_ar(new_name)
            if not new_norm:
                raise ValidationError("Item name cannot be empty")

        new_qty = existing.quantity_text
        if quantity_text is not _UNSET:
            assert quantity_text is None or isinstance(quantity_text, str)
            new_qty = quantity_text.strip() if quantity_text and quantity_text.strip() else None

        new_note = existing.note
        if note is not _UNSET:
            assert note is None or isinstance(note, str)
            new_note = validate_item_note(note)

        new_cat = existing.category if category is _UNSET else category
        assert isinstance(new_cat, Category)
        new_cadence = existing.cadence if cadence is _UNSET else cadence
        assert isinstance(new_cadence, Cadence)
        raw_wd = existing.day_of_week if day_of_week is _UNSET else day_of_week
        raw_dom = existing.day_of_month if day_of_month is _UNSET else day_of_month
        wd, dom = _validate_schedule(
            new_cadence,
            raw_wd if isinstance(raw_wd, int) else None,
            raw_dom if isinstance(raw_dom, int) else None,
        )
        new_active = existing.active if active is _UNSET else bool(active)

        updated = replace(
            existing,
            name=new_name,
            name_normalized=new_norm,
            quantity_text=new_qty,
            note=new_note,
            category=new_cat,
            cadence=new_cadence,
            day_of_week=wd,
            day_of_month=dom,
            active=new_active,
        )
        return await self._template_repo.update(updated)


class DeleteRecurringTemplate:
    """Delete a recurring template."""

    def __init__(self, template_repo: RecurringTemplateRepo) -> None:
        self._template_repo = template_repo

    async def execute(self, *, household_id: str, actor: Member, template_id: str) -> None:
        if not can(actor, Action.MANAGE_RECURRING):
            raise ForbiddenError("لا تملك صلاحية إدارة الأغراض المتكررة")
        deleted = await self._template_repo.delete(household_id, template_id)
        if not deleted:
            raise NotFoundError("Template not found")


class ListDueRecurringTemplates:
    """Return due templates whose item is not already open in the household list."""

    def __init__(
        self,
        template_repo: RecurringTemplateRepo,
        item_repo: ItemRepo,
        clock: Clock,
    ) -> None:
        self._template_repo = template_repo
        self._item_repo = item_repo
        self._clock = clock

    async def execute(self, *, household_id: str) -> list[RecurringTemplate]:
        templates = await self._template_repo.list_by_household(household_id)
        if not templates:
            return []
        open_items = await self._item_repo.list_by_household(household_id, status=ItemStatus.OPEN)
        open_norms = {i.name_normalized for i in open_items}
        today = today_amman(self._clock.now())
        return [
            tpl
            for tpl in templates
            if tpl.name_normalized not in open_norms and is_template_due(tpl, today)
        ]


class ApplyRecurringTemplates:
    """Add user-confirmed due templates to the household shopping list."""

    def __init__(
        self,
        template_repo: RecurringTemplateRepo,
        item_repo: ItemRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
    ) -> None:
        self._template_repo = template_repo
        self._item_repo = item_repo
        self._clock = clock
        self._event_bus = event_bus

    async def execute(
        self,
        *,
        household_id: str,
        actor: Member,
        template_ids: list[str],
    ) -> list[Item]:
        if not can(actor, Action.MANAGE_RECURRING):
            raise ForbiddenError("لا تملك صلاحية إضافة الأغراض المتكررة")
        now = self._clock.now()
        created_items: list[Item] = []

        for tid in template_ids:
            tpl = await self._template_repo.get_by_id(household_id, tid)
            if tpl is None:
                continue
            existing = await self._item_repo.find_open_by_normalized_name(
                household_id, tpl.name_normalized
            )
            if existing is None:
                new_item = Item(
                    id=str(uuid.uuid4()),
                    household_id=household_id,
                    name=tpl.name,
                    name_normalized=tpl.name_normalized,
                    quantity_text=tpl.quantity_text,
                    note=tpl.note,
                    category=tpl.category,
                    status=ItemStatus.OPEN,
                    urgency=Urgency.NORMAL,
                    requested_by_member_id=actor.id,
                    added_by_member_id=actor.id,
                    bought_by_member_id=None,
                    source=ItemSource.MANUAL,
                    created_at=now,
                    updated_at=now,
                )
                ev = build_item_event(
                    household_id=household_id,
                    item_id=new_item.id,
                    actor_member_id=actor.id,
                    event_type="item.added",
                    payload={"name": new_item.name, "source": "recurring"},
                    created_at=now,
                )
                created_items.append(await self._item_repo.create(new_item, event=ev))
            await self._template_repo.update(replace(tpl, last_applied_at=now))

        if created_items and self._event_bus is not None:
            await self._event_bus.publish(
                household_id,
                "item.created",
                {"count": len(created_items), "actor_member_id": actor.id},
            )
        return created_items
