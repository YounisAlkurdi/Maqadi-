"""Domain ports (abstract interfaces) implemented by infrastructure adapters."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from app.domain.entities import (
    Household,
    Item,
    ItemEvent,
    ItemSuggestion,
    Member,
    PushSubscription,
    RecurringTemplate,
)
from app.domain.enums import Category, ItemStatus, MemberRole, Urgency


@dataclass(frozen=True)
class ExtractedItem:
    name: str
    quantity_text: str | None
    category: Category
    urgency: Urgency
    requested_by: str | None
    source_snippet: str
    confidence: float
    note: str | None = None


@dataclass(frozen=True)
class ExtractionResult:
    items: list[ExtractedItem]
    ignored: list[str]
    engine: Literal["llm", "rules"]


class ItemExtractor(Protocol):
    async def extract(self, text: str, known_members: list[str]) -> ExtractionResult: ...


class HouseholdRepo(Protocol):
    async def create(self, household: Household) -> Household: ...
    async def get_by_id(self, household_id: str) -> Household | None: ...
    async def get_by_invite_code(self, invite_code: str) -> Household | None: ...
    async def update_invite_code(self, household_id: str, new_code: str) -> Household: ...


class MemberRepo(Protocol):
    async def create(self, member: Member) -> Member: ...
    async def get_by_id(self, member_id: str) -> Member | None: ...
    async def get_by_token_hash(self, token_hash: str) -> Member | None: ...
    async def get_by_recovery_key_hash(self, recovery_key_hash: str) -> Member | None: ...
    async def list_by_household(self, household_id: str) -> list[Member]: ...
    async def update_token_and_color(
        self, member_id: str, token_hash: str, color: str
    ) -> Member: ...
    async def update_recovery_key_hash(
        self, household_id: str, member_id: str, recovery_key_hash: str
    ) -> Member | None: ...
    async def recover_member_session(
        self, member_id: str, new_token_hash: str, new_recovery_key_hash: str
    ) -> Member: ...
    async def update_role(
        self,
        household_id: str,
        member_id: str,
        role: MemberRole,
        *,
        event: ItemEvent | None = None,
    ) -> Member | None: ...
    async def delete(self, household_id: str, member_id: str) -> bool: ...


class ItemRepo(Protocol):
    async def create(self, item: Item, *, event: ItemEvent | None = None) -> Item: ...
    async def get_by_id(
        self, household_id: str, item_id: str, *, include_deleted: bool = False
    ) -> Item | None: ...
    async def find_open_by_normalized_name(
        self, household_id: str, name_normalized: str
    ) -> Item | None: ...
    async def list_by_household(
        self,
        household_id: str,
        *,
        status: ItemStatus | None = None,
        include_archived: bool = False,
    ) -> list[Item]: ...
    async def update(self, item: Item, *, event: ItemEvent | None = None) -> Item: ...
    async def soft_delete(
        self,
        household_id: str,
        item_id: str,
        *,
        deleted_by_member_id: str,
        now: datetime,
        event: ItemEvent | None = None,
    ) -> Item | None: ...
    async def restore(
        self,
        household_id: str,
        item_id: str,
        *,
        now: datetime,
        event: ItemEvent | None = None,
    ) -> Item | None: ...
    async def list_trash(self, household_id: str) -> list[Item]: ...
    async def purge_deleted_before(self, cutoff: datetime) -> int: ...
    async def archive_bought_before(
        self, household_id: str, cutoff: datetime, now: datetime
    ) -> int: ...
    async def list_recent_bought(self, household_id: str, limit: int) -> list[Item]: ...
    async def search_suggestions(
        self, household_id: str, query_normalized: str, *, limit: int = 5
    ) -> list[ItemSuggestion]: ...


class RecurringTemplateRepo(Protocol):
    async def create(self, template: RecurringTemplate) -> RecurringTemplate: ...
    async def get_by_id(self, household_id: str, template_id: str) -> RecurringTemplate | None: ...
    async def list_by_household(self, household_id: str) -> list[RecurringTemplate]: ...
    async def update(self, template: RecurringTemplate) -> RecurringTemplate: ...
    async def delete(self, household_id: str, template_id: str) -> bool: ...


class ItemEventRepo(Protocol):
    async def list_by_household(
        self,
        household_id: str,
        *,
        item_id: str | None = None,
        limit: int = 100,
    ) -> list[ItemEvent]: ...


class Clock(Protocol):
    def now(self) -> datetime: ...


class EventBus(Protocol):
    async def publish(
        self, household_id: str, event_type: str, payload: dict[str, Any]
    ) -> None: ...


class RateLimiter(Protocol):
    async def check(self, key: str) -> None: ...
    async def record_failure(self, key: str) -> None: ...
    async def reset(self, key: str) -> None: ...


class TicketSigner(Protocol):
    def issue(self, household_id: str, member_id: str) -> str: ...
    def verify_and_consume(self, ticket: str) -> tuple[str, str] | None: ...


class PushSubscriptionRepo(Protocol):
    async def upsert(self, subscription: PushSubscription) -> PushSubscription: ...
    async def delete_by_endpoint(
        self, household_id: str, member_id: str, endpoint: str
    ) -> bool: ...
    async def delete_by_id(self, subscription_id: str) -> None: ...
    async def list_by_household(self, household_id: str) -> list[PushSubscription]: ...


class PushNotifier(Protocol):
    async def send(
        self,
        subscription: PushSubscription,
        *,
        title: str,
        body: str,
        url: str = "/list.html",
    ) -> bool: ...
