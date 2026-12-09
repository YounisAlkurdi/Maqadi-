"""Pydantic request and response schemas for the HTTP API."""

from datetime import datetime

from pydantic import BaseModel

from app.domain.entities import (
    Household,
    Item,
    ItemEvent,
    ItemSuggestion,
    Member,
    RecurringTemplate,
)
from app.domain.enums import Cadence, Category, ItemSource, ItemStatus, MemberRole, Urgency


class ErrorDetail(BaseModel):
    code: str
    message: str
    existing_item_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HouseholdOut(BaseModel):
    id: str
    name: str
    invite_code: str
    created_at: datetime

    @classmethod
    def from_domain(cls, household: Household) -> "HouseholdOut":
        return cls(
            id=household.id,
            name=household.name,
            invite_code=household.invite_code,
            created_at=household.created_at,
        )


class MemberOut(BaseModel):
    id: str
    household_id: str
    display_name: str
    color: str
    role: MemberRole
    created_at: datetime

    @classmethod
    def from_domain(cls, member: Member) -> "MemberOut":
        return cls(
            id=member.id,
            household_id=member.household_id,
            display_name=member.display_name,
            color=member.color,
            role=member.role,
            created_at=member.created_at,
        )


class CreateHouseholdRequest(BaseModel):
    household_name: str
    display_name: str
    color: str


class CreateHouseholdResponse(BaseModel):
    household: HouseholdOut
    member: MemberOut
    member_token: str
    invite_code: str
    recovery_key: str


class JoinHouseholdRequest(BaseModel):
    invite_code: str
    display_name: str
    color: str


class JoinHouseholdResponse(BaseModel):
    household: HouseholdOut
    member: MemberOut
    member_token: str
    recovery_key: str


class RecoverSessionRequest(BaseModel):
    recovery_key: str


class RecoverSessionResponse(BaseModel):
    household: HouseholdOut
    member: MemberOut
    member_token: str
    recovery_key: str


class RecoveryKeyResponse(BaseModel):
    recovery_key: str


class RotateInviteResponse(BaseModel):
    invite_code: str


class ChangeRoleRequest(BaseModel):
    role: MemberRole


class MeResponse(BaseModel):
    member: MemberOut
    household: HouseholdOut
    members: list[MemberOut]


class ItemOut(BaseModel):
    id: str
    household_id: str
    name: str
    name_normalized: str
    quantity_text: str | None
    note: str | None
    category: Category
    status: ItemStatus
    urgency: Urgency
    requested_by_member_id: str | None
    added_by_member_id: str | None = None
    assigned_to_member_id: str | None = None
    assigned_by_member_id: str | None = None
    bought_by_member_id: str | None
    source: ItemSource
    created_at: datetime
    updated_at: datetime
    bought_at: datetime | None
    deleted_at: datetime | None = None
    deleted_by_member_id: str | None = None

    @classmethod
    def from_domain(cls, item: Item) -> "ItemOut":
        return cls(
            id=item.id,
            household_id=item.household_id,
            name=item.name,
            name_normalized=item.name_normalized,
            quantity_text=item.quantity_text,
            note=item.note,
            category=item.category,
            status=item.status,
            urgency=item.urgency,
            requested_by_member_id=item.requested_by_member_id,
            added_by_member_id=item.added_by_member_id,
            assigned_to_member_id=item.assigned_to_member_id,
            assigned_by_member_id=item.assigned_by_member_id,
            bought_by_member_id=item.bought_by_member_id,
            source=item.source,
            created_at=item.created_at,
            updated_at=item.updated_at,
            bought_at=item.bought_at,
            deleted_at=item.deleted_at,
            deleted_by_member_id=item.deleted_by_member_id,
        )


class ItemEventOut(BaseModel):
    id: str
    household_id: str
    item_id: str | None
    actor_member_id: str | None
    event_type: str
    payload_json: str
    created_at: datetime

    @classmethod
    def from_domain(cls, ev: ItemEvent) -> "ItemEventOut":
        return cls(
            id=ev.id,
            household_id=ev.household_id,
            item_id=ev.item_id,
            actor_member_id=ev.actor_member_id,
            event_type=ev.event_type,
            payload_json=ev.payload_json,
            created_at=ev.created_at,
        )


class TrashListResponse(BaseModel):
    items: list[ItemOut]


class ItemEventListResponse(BaseModel):
    events: list[ItemEventOut]


class SuggestionOut(BaseModel):
    name: str
    category: Category
    quantity_text: str | None = None
    note: str | None = None

    @classmethod
    def from_domain(cls, s: ItemSuggestion) -> "SuggestionOut":
        return cls(
            name=s.name,
            category=s.category,
            quantity_text=s.quantity_text,
            note=s.note,
        )


class RecurringTemplateOut(BaseModel):
    id: str
    household_id: str
    name: str
    quantity_text: str | None
    note: str | None
    category: Category
    cadence: Cadence
    day_of_week: int | None
    day_of_month: int | None
    active: bool
    last_applied_at: datetime | None
    created_at: datetime

    @classmethod
    def from_domain(cls, tpl: RecurringTemplate) -> "RecurringTemplateOut":
        return cls(
            id=tpl.id,
            household_id=tpl.household_id,
            name=tpl.name,
            quantity_text=tpl.quantity_text,
            note=tpl.note,
            category=tpl.category,
            cadence=tpl.cadence,
            day_of_week=tpl.day_of_week,
            day_of_month=tpl.day_of_month,
            active=tpl.active,
            last_applied_at=tpl.last_applied_at,
            created_at=tpl.created_at,
        )


class RecurringListResponse(BaseModel):
    templates: list[RecurringTemplateOut]


class CreateRecurringRequest(BaseModel):
    name: str
    quantity_text: str | None = None
    note: str | None = None
    category: Category = Category.OTHER
    cadence: Cadence = Cadence.WEEKLY
    day_of_week: int | None = None
    day_of_month: int | None = None


class UpdateRecurringRequest(BaseModel):
    name: str | None = None
    quantity_text: str | None = None
    note: str | None = None
    category: Category | None = None
    cadence: Cadence | None = None
    day_of_week: int | None = None
    day_of_month: int | None = None
    active: bool | None = None


class ApplyRecurringRequest(BaseModel):
    template_ids: list[str]


class ApplyRecurringResponse(BaseModel):
    items: list[ItemOut]


class ListItemsResponse(BaseModel):
    items: list[ItemOut]


class ItemHistoryResponse(BaseModel):
    items: list[ItemOut]


class CreateItemRequest(BaseModel):
    name: str
    quantity_text: str | None = None
    note: str | None = None
    category: Category = Category.OTHER
    urgency: Urgency = Urgency.NORMAL
    assigned_to_member_id: str | None = None


class UpdateItemRequest(BaseModel):
    name: str | None = None
    quantity_text: str | None = None
    note: str | None = None
    category: Category | None = None
    urgency: Urgency | None = None
    assigned_to_member_id: str | None = None


class AssignItemRequest(BaseModel):
    member_id: str | None = None


class SetStatusRequest(BaseModel):
    status: ItemStatus


class ClearBoughtRequest(BaseModel):
    older_than_hours: int = 0


class ClearBoughtResponse(BaseModel):
    archived_count: int


class PastePreviewRequest(BaseModel):
    text: str


class PreviewItemOut(BaseModel):
    name: str
    quantity_text: str | None
    note: str | None = None
    category: Category
    urgency: Urgency
    requested_by: str | None
    source_snippet: str
    confidence: float
    merge_with_item_id: str | None


class PastePreviewResponse(BaseModel):
    items: list[PreviewItemOut]
    ignored: list[str]
    engine: str


class ConfirmItemIn(BaseModel):
    name: str
    quantity_text: str | None = None
    note: str | None = None
    category: Category = Category.OTHER
    urgency: Urgency = Urgency.NORMAL
    requested_by: str | None = None
    merge_with_item_id: str | None = None
    assigned_to_member_id: str | None = None


class PasteConfirmRequest(BaseModel):
    items: list[ConfirmItemIn]


class PasteConfirmResponse(BaseModel):
    items: list[ItemOut]


class PushVapidKeyResponse(BaseModel):
    configured: bool
    public_key: str | None = None


class PushSubscriptionKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscribeRequest(BaseModel):
    endpoint: str
    keys: PushSubscriptionKeys


class PushSubscribeResponse(BaseModel):
    subscribed: bool


class PushUnsubscribeRequest(BaseModel):
    endpoint: str


class PushUnsubscribeResponse(BaseModel):
    unsubscribed: bool


class PushTestResponse(BaseModel):
    sent_count: int
