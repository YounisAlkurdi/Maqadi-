"""SQLAlchemy repository implementations mapping ORM rows to domain entities."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.entities import (
    Household,
    Item,
    ItemEvent,
    ItemSuggestion,
    Member,
    PushSubscription,
    RecurringTemplate,
)
from app.domain.enums import Cadence, Category, ItemSource, ItemStatus, MemberRole, Urgency
from app.domain.errors import DuplicateItemError, NotFoundError
from app.infrastructure.models import (
    HouseholdORM,
    ItemEventORM,
    ItemORM,
    MemberORM,
    MemberTokenORM,
    PushSubscriptionORM,
    RecurringTemplateORM,
)

MAX_HOUSEHOLD_EVENTS = 5000


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _ensure_utc_opt(dt: datetime | None) -> datetime | None:
    return _ensure_utc(dt) if dt is not None else None


def _to_household(row: HouseholdORM) -> Household:
    return Household(
        id=row.id,
        name=row.name,
        invite_code=row.invite_code,
        created_at=_ensure_utc(row.created_at),
    )


def _to_member(row: MemberORM) -> Member:
    return Member(
        id=row.id,
        household_id=row.household_id,
        display_name=row.display_name,
        color=row.color,
        token_hash=row.token_hash,
        created_at=_ensure_utc(row.created_at),
        role=MemberRole(row.role),
        recovery_key_hash=row.recovery_key_hash,
    )


def _to_item(row: ItemORM) -> Item:
    return Item(
        id=row.id,
        household_id=row.household_id,
        name=row.name,
        name_normalized=row.name_normalized,
        quantity_text=row.quantity_text,
        note=row.note,
        category=Category(row.category),
        status=ItemStatus(row.status),
        urgency=Urgency(row.urgency),
        requested_by_member_id=row.requested_by_member_id,
        added_by_member_id=row.added_by_member_id,
        assigned_to_member_id=row.assigned_to_member_id,
        assigned_by_member_id=row.assigned_by_member_id,
        bought_by_member_id=row.bought_by_member_id,
        source=ItemSource(row.source),
        created_at=_ensure_utc(row.created_at),
        updated_at=_ensure_utc(row.updated_at),
        bought_at=_ensure_utc_opt(row.bought_at),
        archived_at=_ensure_utc_opt(row.archived_at),
        deleted_at=_ensure_utc_opt(row.deleted_at),
        deleted_by_member_id=row.deleted_by_member_id,
    )


def _to_item_event(row: ItemEventORM) -> ItemEvent:
    return ItemEvent(
        id=row.id,
        household_id=row.household_id,
        item_id=row.item_id,
        actor_member_id=row.actor_member_id,
        event_type=row.event_type,
        payload_json=row.payload_json,
        created_at=_ensure_utc(row.created_at),
    )


async def _add_event_in_session(session: AsyncSession, event: ItemEvent | None) -> None:
    if event is None:
        return
    session.add(
        ItemEventORM(
            id=event.id,
            household_id=event.household_id,
            item_id=event.item_id,
            actor_member_id=event.actor_member_id,
            event_type=event.event_type,
            payload_json=event.payload_json,
            created_at=_ensure_utc(event.created_at),
        )
    )
    await session.flush()
    old_ids = (
        (
            await session.execute(
                select(ItemEventORM.id)
                .where(ItemEventORM.household_id == event.household_id)
                .order_by(ItemEventORM.created_at.desc(), ItemEventORM.id.desc())
                .offset(MAX_HOUSEHOLD_EVENTS)
            )
        )
        .scalars()
        .all()
    )
    if old_ids:
        await session.execute(delete(ItemEventORM).where(ItemEventORM.id.in_(old_ids)))


class SqlHouseholdRepo:
    """SQLAlchemy implementation of HouseholdRepo."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create(self, household: Household) -> Household:
        row = HouseholdORM(
            id=household.id,
            name=household.name,
            invite_code=household.invite_code,
            created_at=_ensure_utc(household.created_at),
        )
        async with self._session_factory() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_household(row)

    async def get_by_id(self, household_id: str) -> Household | None:
        async with self._session_factory() as session:
            row = await session.get(HouseholdORM, household_id)
            return _to_household(row) if row is not None else None

    async def get_by_invite_code(self, invite_code: str) -> Household | None:
        async with self._session_factory() as session:
            stmt = select(HouseholdORM).where(HouseholdORM.invite_code == invite_code)
            row = (await session.execute(stmt)).scalar_one_or_none()
            return _to_household(row) if row is not None else None

    async def update_invite_code(self, household_id: str, new_code: str) -> Household:
        async with self._session_factory() as session:
            row = await session.get(HouseholdORM, household_id)
            if row is None:
                raise NotFoundError("Household not found")
            row.invite_code = new_code
            await session.commit()
            await session.refresh(row)
            return _to_household(row)


class SqlMemberRepo:
    """SQLAlchemy implementation of MemberRepo."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create(self, member: Member) -> Member:
        row = MemberORM(
            id=member.id,
            household_id=member.household_id,
            display_name=member.display_name,
            color=member.color,
            token_hash=member.token_hash,
            recovery_key_hash=member.recovery_key_hash,
            role=member.role.value,
            created_at=_ensure_utc(member.created_at),
        )
        async with self._session_factory() as session:
            session.add(row)
            session.add(
                MemberTokenORM(
                    id=str(uuid.uuid4()),
                    member_id=member.id,
                    token_hash=member.token_hash,
                    created_at=_ensure_utc(member.created_at),
                )
            )
            await session.commit()
            await session.refresh(row)
            return _to_member(row)

    async def get_by_id(self, member_id: str) -> Member | None:
        async with self._session_factory() as session:
            row = await session.get(MemberORM, member_id)
            return _to_member(row) if row is not None else None

    async def get_by_token_hash(self, token_hash: str) -> Member | None:
        async with self._session_factory() as session:
            stmt = (
                select(MemberORM)
                .join(MemberTokenORM, MemberTokenORM.member_id == MemberORM.id)
                .where(MemberTokenORM.token_hash == token_hash)
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                fallback = select(MemberORM).where(MemberORM.token_hash == token_hash)
                row = (await session.execute(fallback)).scalar_one_or_none()
            return _to_member(row) if row is not None else None

    async def get_by_recovery_key_hash(self, recovery_key_hash: str) -> Member | None:
        async with self._session_factory() as session:
            stmt = select(MemberORM).where(MemberORM.recovery_key_hash == recovery_key_hash)
            row = (await session.execute(stmt)).scalar_one_or_none()
            return _to_member(row) if row is not None else None

    async def list_by_household(self, household_id: str) -> list[Member]:
        async with self._session_factory() as session:
            stmt = (
                select(MemberORM)
                .where(MemberORM.household_id == household_id)
                .order_by(MemberORM.created_at.asc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_member(row) for row in rows]

    async def update_token_and_color(self, member_id: str, token_hash: str, color: str) -> Member:
        async with self._session_factory() as session:
            row = await session.get(MemberORM, member_id)
            if row is None:
                raise NotFoundError("Member not found")
            row.token_hash = token_hash
            row.color = color
            await session.commit()
            await session.refresh(row)
            return _to_member(row)

    async def update_recovery_key_hash(
        self, household_id: str, member_id: str, recovery_key_hash: str
    ) -> Member | None:
        async with self._session_factory() as session:
            stmt = select(MemberORM).where(
                MemberORM.id == member_id,
                MemberORM.household_id == household_id,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            row.recovery_key_hash = recovery_key_hash
            await session.commit()
            await session.refresh(row)
            return _to_member(row)

    async def recover_member_session(
        self, member_id: str, new_token_hash: str, new_recovery_key_hash: str
    ) -> Member:
        async with self._session_factory() as session:
            row = await session.get(MemberORM, member_id)
            if row is None:
                raise NotFoundError("Member not found")
            session.add(
                MemberTokenORM(
                    id=str(uuid.uuid4()),
                    member_id=member_id,
                    token_hash=new_token_hash,
                    created_at=datetime.now(UTC),
                )
            )
            row.recovery_key_hash = new_recovery_key_hash
            await session.commit()
            await session.refresh(row)
            return _to_member(row)

    async def update_role(
        self,
        household_id: str,
        member_id: str,
        role: MemberRole,
        *,
        event: ItemEvent | None = None,
    ) -> Member | None:
        async with self._session_factory() as session:
            stmt = select(MemberORM).where(
                MemberORM.id == member_id,
                MemberORM.household_id == household_id,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            row.role = role.value
            await _add_event_in_session(session, event)
            await session.commit()
            await session.refresh(row)
            return _to_member(row)

    async def delete(self, household_id: str, member_id: str) -> bool:
        async with self._session_factory() as session:
            stmt = select(MemberORM).where(
                MemberORM.id == member_id,
                MemberORM.household_id == household_id,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return False
            await session.execute(
                update(ItemORM)
                .where(
                    ItemORM.household_id == household_id,
                    ItemORM.assigned_to_member_id == member_id,
                )
                .values(assigned_to_member_id=None, assigned_by_member_id=None)
            )
            await session.execute(
                update(ItemORM)
                .where(
                    ItemORM.household_id == household_id,
                    ItemORM.assigned_by_member_id == member_id,
                )
                .values(assigned_by_member_id=None)
            )
            await session.delete(row)
            await session.commit()
            return True


class SqlItemRepo:
    """SQLAlchemy implementation of ItemRepo."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create(self, item: Item, *, event: ItemEvent | None = None) -> Item:
        row = ItemORM(
            id=item.id,
            household_id=item.household_id,
            name=item.name,
            name_normalized=item.name_normalized,
            quantity_text=item.quantity_text,
            note=item.note,
            category=item.category.value,
            status=item.status.value,
            urgency=item.urgency.value,
            requested_by_member_id=item.requested_by_member_id,
            added_by_member_id=item.added_by_member_id,
            assigned_to_member_id=item.assigned_to_member_id,
            assigned_by_member_id=item.assigned_by_member_id,
            bought_by_member_id=item.bought_by_member_id,
            source=item.source.value,
            created_at=_ensure_utc(item.created_at),
            updated_at=_ensure_utc(item.updated_at),
            bought_at=_ensure_utc_opt(item.bought_at),
            archived_at=_ensure_utc_opt(item.archived_at),
            deleted_at=_ensure_utc_opt(item.deleted_at),
            deleted_by_member_id=item.deleted_by_member_id,
        )
        async with self._session_factory() as session:
            session.add(row)
            await _add_event_in_session(session, event)
            try:
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                if "ix_items_open_unique" in str(exc) or "UNIQUE constraint failed" in str(exc):
                    raise DuplicateItemError() from exc
                raise
            await session.refresh(row)
            return _to_item(row)

    async def get_by_id(
        self, household_id: str, item_id: str, *, include_deleted: bool = False
    ) -> Item | None:
        async with self._session_factory() as session:
            stmt = select(ItemORM).where(
                ItemORM.id == item_id,
                ItemORM.household_id == household_id,
            )
            if not include_deleted:
                stmt = stmt.where(ItemORM.deleted_at.is_(None))
            row = (await session.execute(stmt)).scalar_one_or_none()
            return _to_item(row) if row is not None else None

    async def find_open_by_normalized_name(
        self, household_id: str, name_normalized: str
    ) -> Item | None:
        async with self._session_factory() as session:
            stmt = select(ItemORM).where(
                ItemORM.household_id == household_id,
                ItemORM.name_normalized == name_normalized,
                ItemORM.status == ItemStatus.OPEN.value,
                ItemORM.archived_at.is_(None),
                ItemORM.deleted_at.is_(None),
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            return _to_item(row) if row is not None else None

    async def list_by_household(
        self,
        household_id: str,
        *,
        status: ItemStatus | None = None,
        include_archived: bool = False,
    ) -> list[Item]:
        async with self._session_factory() as session:
            stmt = select(ItemORM).where(
                ItemORM.household_id == household_id,
                ItemORM.deleted_at.is_(None),
            )
            if status is not None:
                stmt = stmt.where(ItemORM.status == status.value)
            if not include_archived:
                stmt = stmt.where(ItemORM.archived_at.is_(None))
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_item(row) for row in rows]

    async def update(self, item: Item, *, event: ItemEvent | None = None) -> Item:
        async with self._session_factory() as session:
            stmt = select(ItemORM).where(
                ItemORM.id == item.id,
                ItemORM.household_id == item.household_id,
                ItemORM.deleted_at.is_(None),
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                raise NotFoundError("Item not found")

            row.name = item.name
            row.name_normalized = item.name_normalized
            row.quantity_text = item.quantity_text
            row.note = item.note
            row.category = item.category.value
            row.status = item.status.value
            row.urgency = item.urgency.value
            row.requested_by_member_id = item.requested_by_member_id
            row.assigned_to_member_id = item.assigned_to_member_id
            row.assigned_by_member_id = item.assigned_by_member_id
            row.bought_by_member_id = item.bought_by_member_id
            row.source = item.source.value
            row.updated_at = _ensure_utc(item.updated_at)
            row.bought_at = _ensure_utc_opt(item.bought_at)
            row.archived_at = _ensure_utc_opt(item.archived_at)

            await _add_event_in_session(session, event)
            try:
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                if "ix_items_open_unique" in str(exc) or "UNIQUE constraint failed" in str(exc):
                    raise DuplicateItemError() from exc
                raise
            await session.refresh(row)
            return _to_item(row)

    async def soft_delete(
        self,
        household_id: str,
        item_id: str,
        *,
        deleted_by_member_id: str,
        now: datetime,
        event: ItemEvent | None = None,
    ) -> Item | None:
        async with self._session_factory() as session:
            stmt = select(ItemORM).where(
                ItemORM.id == item_id,
                ItemORM.household_id == household_id,
                ItemORM.deleted_at.is_(None),
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            ts = _ensure_utc(now)
            row.deleted_at = ts
            row.deleted_by_member_id = deleted_by_member_id
            row.updated_at = ts
            await _add_event_in_session(session, event)
            await session.commit()
            await session.refresh(row)
            return _to_item(row)

    async def restore(
        self,
        household_id: str,
        item_id: str,
        *,
        now: datetime,
        event: ItemEvent | None = None,
    ) -> Item | None:
        async with self._session_factory() as session:
            stmt = select(ItemORM).where(
                ItemORM.id == item_id,
                ItemORM.household_id == household_id,
                ItemORM.deleted_at.is_not(None),
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            row.deleted_at = None
            row.deleted_by_member_id = None
            row.updated_at = _ensure_utc(now)
            await _add_event_in_session(session, event)
            try:
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                if "ix_items_open_unique" in str(exc) or "UNIQUE constraint failed" in str(exc):
                    raise DuplicateItemError("يوجد غرض مفتوح بنفس الاسم حالياً") from exc
                raise
            await session.refresh(row)
            return _to_item(row)

    async def list_trash(self, household_id: str) -> list[Item]:
        async with self._session_factory() as session:
            stmt = (
                select(ItemORM)
                .where(
                    ItemORM.household_id == household_id,
                    ItemORM.deleted_at.is_not(None),
                )
                .order_by(ItemORM.deleted_at.desc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_item(row) for row in rows]

    async def purge_deleted_before(self, cutoff: datetime) -> int:
        async with self._session_factory() as session:
            stmt = delete(ItemORM).where(
                ItemORM.deleted_at.is_not(None),
                ItemORM.deleted_at < _ensure_utc(cutoff),
            )
            result = await session.execute(stmt)
            await session.commit()
            return int(result.rowcount or 0)

    async def archive_bought_before(
        self, household_id: str, cutoff: datetime, now: datetime
    ) -> int:
        async with self._session_factory() as session:
            stmt = (
                update(ItemORM)
                .where(
                    ItemORM.household_id == household_id,
                    ItemORM.status == ItemStatus.BOUGHT.value,
                    ItemORM.archived_at.is_(None),
                    ItemORM.deleted_at.is_(None),
                    ItemORM.bought_at.is_not(None),
                    ItemORM.bought_at <= _ensure_utc(cutoff),
                )
                .values(archived_at=_ensure_utc(now), updated_at=_ensure_utc(now))
            )
            result = await session.execute(stmt)
            await session.commit()
            return int(result.rowcount or 0)

    async def list_recent_bought(self, household_id: str, limit: int) -> list[Item]:
        async with self._session_factory() as session:
            stmt = (
                select(ItemORM)
                .where(
                    ItemORM.household_id == household_id,
                    ItemORM.status == ItemStatus.BOUGHT.value,
                    ItemORM.deleted_at.is_(None),
                )
                .order_by(ItemORM.bought_at.desc())
                .limit(limit)
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_item(row) for row in rows]

    async def search_suggestions(
        self, household_id: str, query_normalized: str, *, limit: int = 5
    ) -> list[ItemSuggestion]:
        async with self._session_factory() as session:
            stmt = select(
                ItemORM.name,
                ItemORM.name_normalized,
                ItemORM.category,
                ItemORM.quantity_text,
                ItemORM.note,
                ItemORM.status,
                ItemORM.bought_at,
                ItemORM.created_at,
            ).where(
                ItemORM.household_id == household_id,
                ItemORM.deleted_at.is_(None),
            )
            if query_normalized:
                stmt = stmt.where(ItemORM.name_normalized.contains(query_normalized))
            rows = (await session.execute(stmt)).all()

        grouped: dict[str, dict[str, object]] = {}
        for name, norm, category, qty, note, status_val, bought_at, created_at in rows:
            ts = _ensure_utc(bought_at if bought_at is not None else created_at)
            bought_inc = 1 if status_val == ItemStatus.BOUGHT.value else 0
            entry = grouped.get(norm)
            if entry is None:
                grouped[norm] = {
                    "freq": bought_inc,
                    "last_at": ts,
                    "name": name,
                    "category": category,
                    "quantity_text": qty,
                    "note": note,
                }
            else:
                entry["freq"] = int(entry["freq"]) + bought_inc  # type: ignore[arg-type]
                if ts >= entry["last_at"]:  # type: ignore[operator]
                    entry["last_at"] = ts
                    entry["name"] = name
                    entry["category"] = category
                    entry["quantity_text"] = qty
                    entry["note"] = note

        ranked = sorted(
            grouped.values(),
            key=lambda e: (int(e["freq"]), e["last_at"]),  # type: ignore[arg-type]
            reverse=True,
        )[:limit]
        return [
            ItemSuggestion(
                name=str(e["name"]),
                category=Category(str(e["category"])),
                quantity_text=e["quantity_text"] if isinstance(e["quantity_text"], str) else None,
                note=e["note"] if isinstance(e["note"], str) else None,
            )
            for e in ranked
        ]


def _to_recurring_template(row: RecurringTemplateORM) -> RecurringTemplate:
    return RecurringTemplate(
        id=row.id,
        household_id=row.household_id,
        name=row.name,
        name_normalized=row.name_normalized,
        quantity_text=row.quantity_text,
        note=row.note,
        category=Category(row.category),
        cadence=Cadence(row.cadence),
        day_of_week=row.day_of_week,
        day_of_month=row.day_of_month,
        active=bool(row.active),
        last_applied_at=_ensure_utc_opt(row.last_applied_at),
        created_by_member_id=row.created_by_member_id,
        created_at=_ensure_utc(row.created_at),
    )


class SqlRecurringTemplateRepo:
    """SQLAlchemy implementation of RecurringTemplateRepo."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create(self, template: RecurringTemplate) -> RecurringTemplate:
        row = RecurringTemplateORM(
            id=template.id,
            household_id=template.household_id,
            name=template.name,
            name_normalized=template.name_normalized,
            quantity_text=template.quantity_text,
            note=template.note,
            category=template.category.value,
            cadence=template.cadence.value,
            day_of_week=template.day_of_week,
            day_of_month=template.day_of_month,
            active=template.active,
            last_applied_at=_ensure_utc_opt(template.last_applied_at),
            created_by_member_id=template.created_by_member_id,
            created_at=_ensure_utc(template.created_at),
        )
        async with self._session_factory() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_recurring_template(row)

    async def get_by_id(self, household_id: str, template_id: str) -> RecurringTemplate | None:
        async with self._session_factory() as session:
            stmt = select(RecurringTemplateORM).where(
                RecurringTemplateORM.id == template_id,
                RecurringTemplateORM.household_id == household_id,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            return _to_recurring_template(row) if row is not None else None

    async def list_by_household(self, household_id: str) -> list[RecurringTemplate]:
        async with self._session_factory() as session:
            stmt = (
                select(RecurringTemplateORM)
                .where(RecurringTemplateORM.household_id == household_id)
                .order_by(RecurringTemplateORM.created_at.desc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_recurring_template(row) for row in rows]

    async def update(self, template: RecurringTemplate) -> RecurringTemplate:
        async with self._session_factory() as session:
            stmt = select(RecurringTemplateORM).where(
                RecurringTemplateORM.id == template.id,
                RecurringTemplateORM.household_id == template.household_id,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                raise NotFoundError("Template not found")
            row.name = template.name
            row.name_normalized = template.name_normalized
            row.quantity_text = template.quantity_text
            row.note = template.note
            row.category = template.category.value
            row.cadence = template.cadence.value
            row.day_of_week = template.day_of_week
            row.day_of_month = template.day_of_month
            row.active = template.active
            row.last_applied_at = _ensure_utc_opt(template.last_applied_at)
            await session.commit()
            await session.refresh(row)
            return _to_recurring_template(row)

    async def delete(self, household_id: str, template_id: str) -> bool:
        async with self._session_factory() as session:
            stmt = delete(RecurringTemplateORM).where(
                RecurringTemplateORM.id == template_id,
                RecurringTemplateORM.household_id == household_id,
            )
            result = await session.execute(stmt)
            await session.commit()
            return int(result.rowcount or 0) > 0


class SqlItemEventRepo:
    """SQLAlchemy implementation of ItemEventRepo."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def list_by_household(
        self,
        household_id: str,
        *,
        item_id: str | None = None,
        limit: int = 100,
    ) -> list[ItemEvent]:
        async with self._session_factory() as session:
            stmt = select(ItemEventORM).where(ItemEventORM.household_id == household_id)
            if item_id is not None:
                stmt = stmt.where(ItemEventORM.item_id == item_id)
            stmt = stmt.order_by(ItemEventORM.created_at.desc(), ItemEventORM.id.desc()).limit(
                limit
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_item_event(row) for row in rows]


def _to_push_subscription(row: PushSubscriptionORM) -> PushSubscription:
    return PushSubscription(
        id=row.id,
        household_id=row.household_id,
        member_id=row.member_id,
        endpoint=row.endpoint,
        p256dh=row.p256dh,
        auth=row.auth,
        created_at=_ensure_utc(row.created_at),
    )


class SqlPushSubscriptionRepo:
    """SQLAlchemy implementation of PushSubscriptionRepo."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def upsert(self, subscription: PushSubscription) -> PushSubscription:
        async with self._session_factory() as session:
            stmt = select(PushSubscriptionORM).where(
                PushSubscriptionORM.endpoint == subscription.endpoint
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is not None:
                row.household_id = subscription.household_id
                row.member_id = subscription.member_id
                row.p256dh = subscription.p256dh
                row.auth = subscription.auth
                await session.commit()
                await session.refresh(row)
                return _to_push_subscription(row)

            new_row = PushSubscriptionORM(
                id=subscription.id,
                household_id=subscription.household_id,
                member_id=subscription.member_id,
                endpoint=subscription.endpoint,
                p256dh=subscription.p256dh,
                auth=subscription.auth,
                created_at=_ensure_utc(subscription.created_at),
            )
            session.add(new_row)
            await session.commit()
            await session.refresh(new_row)
            return _to_push_subscription(new_row)

    async def delete_by_endpoint(self, household_id: str, member_id: str, endpoint: str) -> bool:
        async with self._session_factory() as session:
            stmt = delete(PushSubscriptionORM).where(
                PushSubscriptionORM.household_id == household_id,
                PushSubscriptionORM.member_id == member_id,
                PushSubscriptionORM.endpoint == endpoint,
            )
            result = await session.execute(stmt)
            await session.commit()
            return int(result.rowcount or 0) > 0

    async def delete_by_id(self, subscription_id: str) -> None:
        async with self._session_factory() as session:
            stmt = delete(PushSubscriptionORM).where(PushSubscriptionORM.id == subscription_id)
            await session.execute(stmt)
            await session.commit()

    async def list_by_household(self, household_id: str) -> list[PushSubscription]:
        async with self._session_factory() as session:
            stmt = select(PushSubscriptionORM).where(
                PushSubscriptionORM.household_id == household_id
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_push_subscription(row) for row in rows]
