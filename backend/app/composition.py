"""Composition root: wires concrete infrastructure adapters to application ports."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI

from app.application.households import (
    ChangeMemberRole,
    CreateHousehold,
    DeleteSelf,
    GetMe,
    JoinHousehold,
    RecoverSession,
    RemoveMember,
    RotateInviteCode,
    RotateRecoveryKey,
)
from app.application.items import (
    AddItem,
    ArchiveBought,
    AssignItem,
    GetSuggestions,
    ListItemEvents,
    ListItems,
    ListRecentBought,
    ListTrash,
    PurgeExpiredTrash,
    RestoreItem,
    SetStatus,
    SoftDeleteItem,
    UpdateItem,
)
from app.application.paste_import import ConfirmPaste, PreviewPaste
from app.application.push import (
    NotifyHousehold,
    PushEventBus,
    SubscribePush,
    UnsubscribePush,
)
from app.application.recurring import (
    ApplyRecurringTemplates,
    CreateRecurringTemplate,
    DeleteRecurringTemplate,
    ListDueRecurringTemplates,
    ListRecurringTemplates,
    UpdateRecurringTemplate,
)
from app.config import Settings
from app.infrastructure.clock import SystemClock
from app.infrastructure.db import create_db_engine, create_session_factory
from app.infrastructure.extractors.chain import ChainExtractor
from app.infrastructure.extractors.llm import LLMItemExtractor
from app.infrastructure.extractors.rules import RuleBasedExtractor
from app.infrastructure.migrations import run_migrations
from app.infrastructure.push import WebPushNotifier
from app.infrastructure.rate_limit import InMemoryRateLimiter
from app.infrastructure.repos import (
    SqlHouseholdRepo,
    SqlItemEventRepo,
    SqlItemRepo,
    SqlMemberRepo,
    SqlPushSubscriptionRepo,
    SqlRecurringTemplateRepo,
)


@dataclass
class AppContainer:
    household_repo: SqlHouseholdRepo
    member_repo: SqlMemberRepo
    item_repo: SqlItemRepo
    item_event_repo: SqlItemEventRepo
    recurring_repo: SqlRecurringTemplateRepo
    push_subscription_repo: SqlPushSubscriptionRepo
    push_notifier: WebPushNotifier
    vapid_public_key: str
    clock: SystemClock
    rate_limiter: InMemoryRateLimiter
    create_household: CreateHousehold
    join_household: JoinHousehold
    rotate_invite_code: RotateInviteCode
    get_me: GetMe
    remove_member: RemoveMember
    change_member_role: ChangeMemberRole
    delete_self: DeleteSelf
    rotate_recovery_key: RotateRecoveryKey
    recover_session: RecoverSession
    list_items: ListItems
    add_item: AddItem
    update_item: UpdateItem
    assign_item: AssignItem
    set_status: SetStatus
    soft_delete_item: SoftDeleteItem
    restore_item: RestoreItem
    list_trash: ListTrash
    list_item_events: ListItemEvents
    purge_expired_trash: PurgeExpiredTrash
    archive_bought: ArchiveBought
    list_recent_bought: ListRecentBought
    get_suggestions: GetSuggestions
    list_recurring: ListRecurringTemplates
    create_recurring: CreateRecurringTemplate
    update_recurring: UpdateRecurringTemplate
    delete_recurring: DeleteRecurringTemplate
    list_due_recurring: ListDueRecurringTemplates
    apply_recurring: ApplyRecurringTemplates
    preview_paste: PreviewPaste
    confirm_paste: ConfirmPaste
    subscribe_push: SubscribePush
    unsubscribe_push: UnsubscribePush
    notify_household: NotifyHousehold


def build_container(settings: Settings) -> tuple[AppContainer, object]:
    """Instantiate infrastructure adapters and wire application use cases."""
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    household_repo = SqlHouseholdRepo(session_factory)
    member_repo = SqlMemberRepo(session_factory)
    item_repo = SqlItemRepo(session_factory)
    item_event_repo = SqlItemEventRepo(session_factory)
    recurring_repo = SqlRecurringTemplateRepo(session_factory)
    push_subscription_repo = SqlPushSubscriptionRepo(session_factory)
    push_notifier = WebPushNotifier(
        vapid_private_key=settings.vapid_private_key,
        vapid_subject=settings.vapid_subject,
    )
    notify_household = NotifyHousehold(push_subscription_repo, push_notifier)
    push_event_bus = PushEventBus(notify_household)
    clock = SystemClock()
    rate_limiter = InMemoryRateLimiter(clock)
    rules_extractor = RuleBasedExtractor()
    llm_extractor = (
        LLMItemExtractor(
            provider=settings.llm_provider,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        if settings.llm_provider.lower().strip() != "none" and settings.llm_api_key
        else None
    )
    extractor = ChainExtractor(primary=llm_extractor, fallback=rules_extractor)

    container = AppContainer(
        household_repo=household_repo,
        member_repo=member_repo,
        item_repo=item_repo,
        item_event_repo=item_event_repo,
        recurring_repo=recurring_repo,
        push_subscription_repo=push_subscription_repo,
        push_notifier=push_notifier,
        vapid_public_key=settings.vapid_public_key.strip(),
        clock=clock,
        rate_limiter=rate_limiter,
        create_household=CreateHousehold(household_repo, member_repo, clock),
        join_household=JoinHousehold(household_repo, member_repo, rate_limiter, clock),
        rotate_invite_code=RotateInviteCode(household_repo),
        get_me=GetMe(member_repo),
        remove_member=RemoveMember(member_repo),
        change_member_role=ChangeMemberRole(member_repo, clock),
        delete_self=DeleteSelf(member_repo),
        rotate_recovery_key=RotateRecoveryKey(member_repo),
        recover_session=RecoverSession(household_repo, member_repo, rate_limiter),
        list_items=ListItems(item_repo),
        add_item=AddItem(item_repo, clock, event_bus=push_event_bus, member_repo=member_repo),
        update_item=UpdateItem(item_repo, clock, member_repo=member_repo),
        assign_item=AssignItem(item_repo, member_repo, clock, event_bus=push_event_bus),
        set_status=SetStatus(item_repo, clock, event_bus=push_event_bus),
        soft_delete_item=SoftDeleteItem(item_repo, clock, event_bus=push_event_bus),
        restore_item=RestoreItem(item_repo, clock, event_bus=push_event_bus),
        list_trash=ListTrash(item_repo, clock),
        list_item_events=ListItemEvents(item_event_repo),
        purge_expired_trash=PurgeExpiredTrash(item_repo, clock),
        archive_bought=ArchiveBought(item_repo, clock),
        list_recent_bought=ListRecentBought(item_repo),
        get_suggestions=GetSuggestions(item_repo),
        list_recurring=ListRecurringTemplates(recurring_repo),
        create_recurring=CreateRecurringTemplate(recurring_repo, clock),
        update_recurring=UpdateRecurringTemplate(recurring_repo),
        delete_recurring=DeleteRecurringTemplate(recurring_repo),
        list_due_recurring=ListDueRecurringTemplates(recurring_repo, item_repo, clock),
        apply_recurring=ApplyRecurringTemplates(
            recurring_repo, item_repo, clock, event_bus=push_event_bus
        ),
        preview_paste=PreviewPaste(
            extractor, item_repo, member_repo, max_paste_chars=settings.max_paste_chars
        ),
        confirm_paste=ConfirmPaste(item_repo, member_repo, clock, event_bus=push_event_bus),
        subscribe_push=SubscribePush(push_subscription_repo, clock),
        unsubscribe_push=UnsubscribePush(push_subscription_repo),
        notify_household=notify_household,
    )
    return container, engine


def create_lifespan(settings: Settings):
    """Create FastAPI lifespan handler that initializes and disposes the DB engine."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container, engine = build_container(settings)
        await run_migrations(
            engine,
            database_url=settings.database_url,
            app_env=settings.app_env,
            backup_confirmed=settings.migration_backup_confirmed,
        )
        await container.purge_expired_trash.execute()
        app.state.container = container
        app.state.db_engine = engine
        try:
            yield
        finally:
            await engine.dispose()

    return lifespan
