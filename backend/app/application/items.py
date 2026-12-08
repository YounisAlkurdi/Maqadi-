"""Use cases for household shopping list items."""

import json
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from app.domain.entities import Item, ItemEvent, ItemSuggestion, Member
from app.domain.enums import Category, ItemSource, ItemStatus, MemberRole, Urgency
from app.domain.errors import DuplicateItemError, ForbiddenError, NotFoundError, ValidationError
from app.domain.normalize import normalize_ar
from app.domain.permissions import Action, can
from app.domain.ports import Clock, EventBus, ItemEventRepo, ItemRepo, MemberRepo

TRASH_RETENTION_DAYS = 30


def build_item_event(
    *,
    household_id: str,
    item_id: str | None,
    actor_member_id: str | None,
    event_type: str,
    payload: dict[str, object],
    created_at: datetime,
) -> ItemEvent:
    """Create a structured ItemEvent (never storing raw pasted text or tokens)."""
    return ItemEvent(
        id=str(uuid.uuid4()),
        household_id=household_id,
        item_id=item_id,
        actor_member_id=actor_member_id,
        event_type=event_type,
        payload_json=json.dumps(payload, ensure_ascii=False),
        created_at=created_at,
    )


_UNSET = object()

_STATUS_ORDER: dict[ItemStatus, int] = {
    ItemStatus.OPEN: 0,
    ItemStatus.CANCELLED: 1,
    ItemStatus.BOUGHT: 2,
}

_URGENCY_ORDER: dict[Urgency, int] = {
    Urgency.URGENT: 0,
    Urgency.NORMAL: 1,
}


def validate_item_name(name: str) -> str:
    trimmed = name.strip()
    if not (1 <= len(trimmed) <= 120):
        raise ValidationError("Item name must be between 1 and 120 characters")
    return trimmed


MAX_NOTE_LENGTH = 200


def validate_item_note(note: str | None) -> str | None:
    """Validate and trim an optional item note (max 200 chars on write)."""
    if note is None:
        return None
    trimmed = note.strip()
    if not trimmed:
        return None
    if len(trimmed) > MAX_NOTE_LENGTH:
        raise ValidationError(
            f"الملاحظة يجب أن لا تتجاوز {MAX_NOTE_LENGTH} حرف",
            code="note_too_long",
        )
    return trimmed


def sort_items(items: list[Item], sort_mode: str = "default") -> list[Item]:
    """Sort items: default (urgent first, created_at asc), oldest, or newest; bought at end."""
    if sort_mode == "newest":
        return sorted(
            items,
            key=lambda item: (
                _STATUS_ORDER.get(item.status, 9),
                -item.created_at.timestamp(),
            ),
        )
    if sort_mode == "oldest":
        return sorted(
            items,
            key=lambda item: (
                _STATUS_ORDER.get(item.status, 9),
                item.created_at,
            ),
        )
    return sorted(
        items,
        key=lambda item: (
            _STATUS_ORDER.get(item.status, 9),
            _URGENCY_ORDER.get(item.urgency, 9),
            item.created_at,
        ),
    )


def compute_items_etag(items: list[Item], sort_mode: str = "default") -> str:
    """Compute an HTTP ETag from item count, max(updated_at), and sort mode."""
    if not items:
        return f'"0:none:{sort_mode}"'
    max_updated = max(item.updated_at for item in items)
    return f'"{len(items)}:{max_updated.isoformat()}:{sort_mode}"'


@dataclass(frozen=True)
class ListItemsResult:
    items: list[Item]
    etag: str


async def _validate_household_assignee(
    member_repo: MemberRepo | None,
    household_id: str,
    assignee_member_id: str | None,
) -> str | None:
    if assignee_member_id is None:
        return None
    if member_repo is None:
        return assignee_member_id
    target = await member_repo.get_by_id(assignee_member_id)
    if target is None or target.household_id != household_id:
        raise NotFoundError("Member not found")
    return target.id


class ListItems:
    """List non-archived items for a household, sorted and tagged with an ETag."""

    def __init__(self, item_repo: ItemRepo) -> None:
        self._item_repo = item_repo

    async def execute(
        self,
        *,
        household_id: str,
        status: ItemStatus | None = None,
        sort: str = "default",
        assignee_filter: str = "all",
        actor_member_id: str | None = None,
    ) -> ListItemsResult:
        items = await self._item_repo.list_by_household(
            household_id,
            status=status,
            include_archived=False,
        )
        if assignee_filter == "mine" and actor_member_id is not None:
            items = [i for i in items if i.assigned_to_member_id == actor_member_id]
        elif assignee_filter == "unassigned":
            items = [i for i in items if i.assigned_to_member_id is None]
        sorted_items = sort_items(items, sort_mode=sort)
        etag_mode = f"{sort}:{assignee_filter}" if assignee_filter != "all" else sort
        return ListItemsResult(
            items=sorted_items,
            etag=compute_items_etag(sorted_items, sort_mode=etag_mode),
        )


class AddItem:
    """Add a new open item to the household list."""

    def __init__(
        self,
        item_repo: ItemRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
        member_repo: MemberRepo | None = None,
    ) -> None:
        self._item_repo = item_repo
        self._clock = clock
        self._event_bus = event_bus
        self._member_repo = member_repo

    async def execute(
        self,
        *,
        household_id: str,
        member_id: str,
        name: str,
        quantity_text: str | None = None,
        note: str | None = None,
        category: Category = Category.OTHER,
        urgency: Urgency = Urgency.NORMAL,
        source: ItemSource = ItemSource.MANUAL,
        assigned_to_member_id: str | None = None,
    ) -> Item:
        clean_name = validate_item_name(name)
        name_normalized = normalize_ar(clean_name)
        if not name_normalized:
            raise ValidationError("Item name cannot be empty")

        existing = await self._item_repo.find_open_by_normalized_name(household_id, name_normalized)
        if existing is not None:
            raise DuplicateItemError(
                "Item already exists in the open list",
                existing_item_id=existing.id,
            )

        clean_assignee = await _validate_household_assignee(
            self._member_repo, household_id, assigned_to_member_id
        )
        now = self._clock.now()
        item = Item(
            id=str(uuid.uuid4()),
            household_id=household_id,
            name=clean_name,
            name_normalized=name_normalized,
            quantity_text=quantity_text.strip()
            if quantity_text and quantity_text.strip()
            else None,
            note=validate_item_note(note),
            category=category,
            status=ItemStatus.OPEN,
            urgency=urgency,
            requested_by_member_id=member_id,
            added_by_member_id=member_id,
            assigned_to_member_id=clean_assignee,
            assigned_by_member_id=member_id if clean_assignee is not None else None,
            bought_by_member_id=None,
            source=source,
            created_at=now,
            updated_at=now,
        )
        event = build_item_event(
            household_id=household_id,
            item_id=item.id,
            actor_member_id=member_id,
            event_type="item.added",
            payload={"name": item.name, "source": item.source.value},
            created_at=now,
        )
        created = await self._item_repo.create(item, event=event)

        if self._event_bus is not None:
            await self._event_bus.publish(
                household_id,
                "item.created",
                {
                    "item_id": created.id,
                    "item_name": created.name,
                    "actor_member_id": member_id,
                },
            )

        return created


class UpdateItem:
    """Update editable fields of an existing household item."""

    def __init__(
        self,
        item_repo: ItemRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
        member_repo: MemberRepo | None = None,
    ) -> None:
        self._item_repo = item_repo
        self._clock = clock
        self._event_bus = event_bus
        self._member_repo = member_repo

    async def execute(
        self,
        *,
        household_id: str,
        actor: Member,
        item_id: str,
        name: str | object = _UNSET,
        quantity_text: str | None | object = _UNSET,
        note: str | None | object = _UNSET,
        category: Category | object = _UNSET,
        urgency: Urgency | object = _UNSET,
        assigned_to_member_id: str | None | object = _UNSET,
    ) -> Item:
        item = await self._item_repo.get_by_id(household_id, item_id)
        if item is None:
            raise NotFoundError("Item not found")
        if not can(actor, Action.EDIT_ITEM, item):
            raise ForbiddenError("هاد الإجراء لمدير البيت أو صاحب الطلب فقط")

        new_name = item.name
        new_normalized = item.name_normalized
        if name is not _UNSET:
            assert isinstance(name, str)
            new_name = validate_item_name(name)
            new_normalized = normalize_ar(new_name)
            if not new_normalized:
                raise ValidationError("Item name cannot be empty")
            if item.status == ItemStatus.OPEN and new_normalized != item.name_normalized:
                conflict = await self._item_repo.find_open_by_normalized_name(
                    household_id, new_normalized
                )
                if conflict is not None and conflict.id != item.id:
                    raise DuplicateItemError(
                        "Item already exists in the open list",
                        existing_item_id=conflict.id,
                    )

        new_quantity = item.quantity_text
        if quantity_text is not _UNSET:
            assert quantity_text is None or isinstance(quantity_text, str)
            new_quantity = (
                quantity_text.strip() if quantity_text and quantity_text.strip() else None
            )

        new_note = item.note
        if note is not _UNSET:
            assert note is None or isinstance(note, str)
            new_note = validate_item_note(note)

        new_category = item.category
        if category is not _UNSET:
            assert isinstance(category, Category)
            new_category = category

        new_urgency = item.urgency
        if urgency is not _UNSET:
            assert isinstance(urgency, Urgency)
            new_urgency = urgency

        new_assigned_to = item.assigned_to_member_id
        new_assigned_by = item.assigned_by_member_id
        if assigned_to_member_id is not _UNSET:
            assert assigned_to_member_id is None or isinstance(assigned_to_member_id, str)
            new_assigned_to = await _validate_household_assignee(
                self._member_repo, household_id, assigned_to_member_id
            )
            new_assigned_by = actor.id if new_assigned_to is not None else None

        now = self._clock.now()
        updated_item = replace(
            item,
            name=new_name,
            name_normalized=new_normalized,
            quantity_text=new_quantity,
            note=new_note,
            category=new_category,
            urgency=new_urgency,
            assigned_to_member_id=new_assigned_to,
            assigned_by_member_id=new_assigned_by,
            updated_at=now,
        )
        changes: dict[str, dict[str, object]] = {}
        if item.name != new_name:
            changes["name"] = {"old": item.name, "new": new_name}
        if item.quantity_text != new_quantity:
            changes["quantity_text"] = {"old": item.quantity_text, "new": new_quantity}
        if item.note != new_note:
            changes["note"] = {"old": item.note, "new": new_note}
        if item.category != new_category:
            changes["category"] = {"old": item.category.value, "new": new_category.value}
        if item.urgency != new_urgency:
            changes["urgency"] = {"old": item.urgency.value, "new": new_urgency.value}
        if item.assigned_to_member_id != new_assigned_to:
            changes["assigned_to_member_id"] = {
                "old": item.assigned_to_member_id,
                "new": new_assigned_to,
            }
        event = build_item_event(
            household_id=household_id,
            item_id=item.id,
            actor_member_id=actor.id,
            event_type="item.edited",
            payload={"name": new_name, "changes": changes},
            created_at=now,
        )
        saved = await self._item_repo.update(updated_item, event=event)

        if self._event_bus is not None:
            await self._event_bus.publish(household_id, "item.updated", {"item_id": saved.id})

        return saved


class AssignItem:
    """Assign an open item to a household member or clear its assignment."""

    def __init__(
        self,
        item_repo: ItemRepo,
        member_repo: MemberRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
    ) -> None:
        self._item_repo = item_repo
        self._member_repo = member_repo
        self._clock = clock
        self._event_bus = event_bus

    async def execute(
        self,
        *,
        household_id: str,
        item_id: str,
        actor: Member,
        assignee_member_id: str | None,
    ) -> Item:
        item = await self._item_repo.get_by_id(household_id, item_id)
        if item is None:
            raise NotFoundError("Item not found")
        if item.status != ItemStatus.OPEN:
            raise ValidationError("لا يمكن تعيين غرض غير مطلوب", code="item_not_open")

        now = self._clock.now()
        if assignee_member_id is None:
            if item.assigned_to_member_id is None:
                return item
            if not can(
                actor,
                Action.UNASSIGN_ITEM,
                item,
                assigner_id=item.assigned_by_member_id,
                assignee_id=item.assigned_to_member_id,
            ):
                raise ForbiddenError("لا يمكنك إلغاء تعيين هذا الغرض")
            updated = replace(
                item,
                assigned_to_member_id=None,
                assigned_by_member_id=None,
                updated_at=now,
            )
            event = build_item_event(
                household_id=household_id,
                item_id=item.id,
                actor_member_id=actor.id,
                event_type="item.unassigned",
                payload={"name": item.name, "previous_assignee_id": item.assigned_to_member_id},
                created_at=now,
            )
        else:
            target_id = await _validate_household_assignee(
                self._member_repo, household_id, assignee_member_id
            )
            if (
                item.assigned_to_member_id is not None
                and item.assigned_to_member_id != target_id
                and actor.role != MemberRole.ADMIN
                and not can(actor, Action.EDIT_ITEM, item)
            ):
                raise ForbiddenError("هذا الغرض معيّن لعضو آخر بالفعل")
            if not can(actor, Action.ASSIGN_ITEM, item, assignee_id=target_id):
                raise ForbiddenError("هاد الإجراء لمدير البيت أو صاحب الطلب فقط")
            updated = replace(
                item,
                assigned_to_member_id=target_id,
                assigned_by_member_id=actor.id,
                updated_at=now,
            )
            event = build_item_event(
                household_id=household_id,
                item_id=item.id,
                actor_member_id=actor.id,
                event_type="item.assigned",
                payload={"name": item.name, "assignee_id": target_id},
                created_at=now,
            )

        saved = await self._item_repo.update(updated, event=event)
        if self._event_bus is not None:
            await self._event_bus.publish(household_id, "item.updated", {"item_id": saved.id})
        return saved


class SetStatus:
    """Transition an item's status (open <-> bought, open <-> cancelled)."""

    def __init__(
        self,
        item_repo: ItemRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
    ) -> None:
        self._item_repo = item_repo
        self._clock = clock
        self._event_bus = event_bus

    async def execute(
        self,
        *,
        household_id: str,
        item_id: str,
        actor: Member,
        status: ItemStatus,
    ) -> Item:
        item = await self._item_repo.get_by_id(household_id, item_id)
        if item is None:
            raise NotFoundError("Item not found")

        if status == ItemStatus.BOUGHT:
            action = Action.MARK_BOUGHT
        elif status == ItemStatus.CANCELLED:
            action = Action.CANCEL_ITEM
        elif item.status == ItemStatus.BOUGHT and status == ItemStatus.OPEN:
            action = Action.UNDO_BOUGHT
        else:
            action = Action.CANCEL_ITEM

        if not can(actor, action, item):
            raise ForbiddenError("هاد الإجراء لمدير البيت أو صاحب الطلب فقط")

        now = self._clock.now()
        transitioned = item.transition_to(status, actor_member_id=actor.id, now=now)

        if transitioned.status == ItemStatus.OPEN:
            conflict = await self._item_repo.find_open_by_normalized_name(
                household_id, transitioned.name_normalized
            )
            if conflict is not None and conflict.id != transitioned.id:
                raise DuplicateItemError(
                    "Item already exists in the open list",
                    existing_item_id=conflict.id,
                )

        event_type = (
            "item.bought"
            if transitioned.status == ItemStatus.BOUGHT
            else ("item.unbought" if item.status == ItemStatus.BOUGHT else "item.cancelled")
        )
        event = build_item_event(
            household_id=household_id,
            item_id=transitioned.id,
            actor_member_id=actor.id,
            event_type=event_type,
            payload={"name": transitioned.name},
            created_at=now,
        )
        saved = await self._item_repo.update(transitioned, event=event)

        if self._event_bus is not None:
            await self._event_bus.publish(
                household_id,
                "item.updated",
                {
                    "item_id": saved.id,
                    "item_name": saved.name,
                    "status": saved.status.value,
                    "actor_member_id": actor.id,
                },
            )

        return saved


class ListRecentBought:
    """Return the most-recent bought items for a household (history view)."""

    def __init__(self, item_repo: ItemRepo) -> None:
        self._item_repo = item_repo

    async def execute(self, *, household_id: str, limit: int = 50) -> list[Item]:
        return await self._item_repo.list_recent_bought(household_id, limit)


class ArchiveBought:
    """Soft-archive bought items older than N hours."""

    def __init__(
        self,
        item_repo: ItemRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
    ) -> None:
        self._item_repo = item_repo
        self._clock = clock
        self._event_bus = event_bus

    async def execute(self, *, household_id: str, actor: Member, older_than_hours: int = 0) -> int:
        if not can(actor, Action.CLEAR_BOUGHT):
            raise ForbiddenError("هاد الإجراء لمدير البيت فقط")
        if older_than_hours < 0:
            raise ValidationError("older_than_hours must be non-negative")
        now = self._clock.now()
        cutoff = now - timedelta(hours=older_than_hours)
        count = await self._item_repo.archive_bought_before(household_id, cutoff, now)

        if count > 0 and self._event_bus is not None:
            await self._event_bus.publish(household_id, "item.updated", {"archived_count": count})

        return count


class GetSuggestions:
    """Return deduplicated item name suggestions for a household.

    Uses purchased history (most frequent first), falling back to a
    curated Arabic default list when the household has no history yet.
    """

    _DEFAULTS: list[str] = [
        "حليب",
        "خبز",
        "أرز",
        "زيت",
        "سكر",
        "بيض",
        "جبن",
        "دجاج",
        "لحم",
        "معجون أسنان",
        "شامبو",
        "صابون",
        "مناديل",
        "ماء",
        "عصير",
        "طماطم",
        "بصل",
        "ثوم",
        "جزر",
        "بطاطس",
        "تفاح",
        "موز",
        "برتقال",
        "زبادي",
        "زبدة",
        "كريم",
        "قهوة",
        "شاي",
        "بسكويت",
        "شوكولاتة",
    ]

    def __init__(self, item_repo: ItemRepo) -> None:
        self._item_repo = item_repo

    async def execute(self, *, household_id: str, limit: int = 50) -> list[str]:
        """Return up to `limit` name suggestions ordered by frequency."""
        history = await self._item_repo.list_recent_bought(household_id, limit=200)
        if not history:
            return self._DEFAULTS[:limit]

        freq: dict[str, int] = {}
        for item in history:
            key = item.name.strip()
            freq[key] = freq.get(key, 0) + 1

        sorted_names = sorted(freq, key=lambda n: freq[n], reverse=True)
        return sorted_names[:limit]

    async def search(self, *, household_id: str, q: str, limit: int = 5) -> list[ItemSuggestion]:
        """Search household history with Arabic normalization, ranked by frequency & recency."""
        norm_q = normalize_ar(q)
        if not norm_q:
            return []
        return await self._item_repo.search_suggestions(
            household_id, norm_q, limit=min(max(limit, 1), 5)
        )


class SoftDeleteItem:
    """Soft-delete an item (moves it to manager-only trash for 30 days)."""

    def __init__(
        self,
        item_repo: ItemRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
    ) -> None:
        self._item_repo = item_repo
        self._clock = clock
        self._event_bus = event_bus

    async def execute(self, *, household_id: str, item_id: str, actor: Member) -> Item:
        item = await self._item_repo.get_by_id(household_id, item_id)
        if item is None:
            raise NotFoundError("Item not found")
        if not can(actor, Action.DELETE_ITEM, item):
            raise ForbiddenError("هاد الإجراء لمدير البيت أو صاحب الطلب فقط")

        now = self._clock.now()
        event = build_item_event(
            household_id=household_id,
            item_id=item.id,
            actor_member_id=actor.id,
            event_type="item.deleted",
            payload={"name": item.name},
            created_at=now,
        )
        deleted = await self._item_repo.soft_delete(
            household_id,
            item_id,
            deleted_by_member_id=actor.id,
            now=now,
            event=event,
        )
        if deleted is None:
            raise NotFoundError("Item not found")

        if self._event_bus is not None:
            await self._event_bus.publish(household_id, "item.updated", {"item_id": deleted.id})
        return deleted


class RestoreItem:
    """Restore a soft-deleted item from trash (manager-only)."""

    def __init__(
        self,
        item_repo: ItemRepo,
        clock: Clock,
        event_bus: EventBus | None = None,
    ) -> None:
        self._item_repo = item_repo
        self._clock = clock
        self._event_bus = event_bus

    async def execute(self, *, household_id: str, item_id: str, actor: Member) -> Item:
        if not can(actor, Action.VIEW_TRASH_HISTORY):
            raise ForbiddenError("هاد الإجراء لمدير البيت فقط")

        item = await self._item_repo.get_by_id(household_id, item_id, include_deleted=True)
        if item is None or item.deleted_at is None:
            raise NotFoundError("Item not found")

        if item.status == ItemStatus.OPEN:
            conflict = await self._item_repo.find_open_by_normalized_name(
                household_id, item.name_normalized
            )
            if conflict is not None:
                raise DuplicateItemError(
                    "يوجد غرض مفتوح بنفس الاسم حالياً",
                    existing_item_id=conflict.id,
                )

        now = self._clock.now()
        event = build_item_event(
            household_id=household_id,
            item_id=item.id,
            actor_member_id=actor.id,
            event_type="item.restored",
            payload={"name": item.name},
            created_at=now,
        )
        restored = await self._item_repo.restore(household_id, item_id, now=now, event=event)
        if restored is None:
            raise NotFoundError("Item not found")

        if self._event_bus is not None:
            await self._event_bus.publish(household_id, "item.updated", {"item_id": restored.id})
        return restored


class PurgeExpiredTrash:
    """Permanently purge items soft-deleted more than TRASH_RETENTION_DAYS ago."""

    def __init__(self, item_repo: ItemRepo, clock: Clock) -> None:
        self._item_repo = item_repo
        self._clock = clock

    async def execute(self) -> int:
        cutoff = self._clock.now() - timedelta(days=TRASH_RETENTION_DAYS)
        return await self._item_repo.purge_deleted_before(cutoff)


class ListTrash:
    """List soft-deleted items for a household (manager-only)."""

    def __init__(self, item_repo: ItemRepo, clock: Clock) -> None:
        self._item_repo = item_repo
        self._clock = clock

    async def execute(self, *, household_id: str, actor: Member) -> list[Item]:
        if not can(actor, Action.VIEW_TRASH_HISTORY):
            raise ForbiddenError("هاد الإجراء لمدير البيت فقط")
        cutoff = self._clock.now() - timedelta(days=TRASH_RETENTION_DAYS)
        await self._item_repo.purge_deleted_before(cutoff)
        return await self._item_repo.list_trash(household_id)


class ListItemEvents:
    """List household activity events (manager-only, capped to last 100)."""

    def __init__(self, event_repo: ItemEventRepo) -> None:
        self._event_repo = event_repo

    async def execute(
        self,
        *,
        household_id: str,
        actor: Member,
        item_id: str | None = None,
        limit: int = 100,
    ) -> list[ItemEvent]:
        if not can(actor, Action.VIEW_TRASH_HISTORY):
            raise ForbiddenError("هاد الإجراء لمدير البيت فقط")
        return await self._event_repo.list_by_household(
            household_id,
            item_id=item_id,
            limit=min(max(limit, 1), 100),
        )
